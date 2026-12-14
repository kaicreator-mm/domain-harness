"""M132 exact frozen Qwen internal LoRA fit. No dev/heldout reader."""
import argparse,collections,hashlib,json,pathlib,random,time
import torch
from safetensors.torch import save_file,load_file
from transformers import AutoTokenizer,AutoModelForCausalLM
from integrated_technical import prompt_for
from formal_dev_runner import load,sha,canon,MANIFEST_SHA,POLICY_SHA
from qwen_route import verify,REV
from internal_lora import install,restore
HERE=pathlib.Path(__file__).resolve().parent
RECIPE_BLOB="38e6e53d5f5a64ffc3baa54e42d69699128831ef"
def recipe():
 raw=(HERE/"m132-qwen-fit-recipe.json").read_bytes()
 assert hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()==RECIPE_BLOB
 r=json.loads(raw);assert r["baseRevision"]==REV and r["referenceSha256"]==MANIFEST_SHA and r["policySha256"]==POLICY_SHA
 return r,sha(raw)
def main():
 p=argparse.ArgumentParser();p.add_argument("--base",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
 r,rsha=recipe();man=load(HERE.parent/"r52-dm2-reference/m125-reference-manifest.json",MANIFEST_SHA);load(HERE.parent/"r52-dm2-reference/m125-threshold-policy.json",POLICY_SHA)
 assert r["trainSha256"]==man["compactTrain"]["sha256"]
 raw=(HERE/"m131-qwen-development-execution.json").read_bytes();assert hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()==r["prerequisiteBlob"]
 rows=load(HERE/"m113-compact-train.json",r["trainSha256"]);assert len(rows)==120 and len({x["family"] for x in rows})==32
 pins=verify(a.base);torch.manual_seed(r["seed"]);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats();start=time.monotonic();a.out.mkdir(parents=True,exist_ok=False)
 tok=AutoTokenizer.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False)
 lm=AutoModelForCausalLM.from_pretrained(str(a.base),local_files_only=True,trust_remote_code=False,dtype=torch.float16,attn_implementation="eager").to("cuda").eval().requires_grad_(False)
 assert sum(p.numel() for p in lm.parameters())==1720574976
 frozen=[(p,p._version) for p in lm.parameters()];params=install(lm,r["layer"],r["rank"]);assert sum(p.numel() for p in params.values())==r["parameters"]
 groups=[(x["stage"],x["completion"]["focus"]) for x in rows];freq=collections.Counter(groups);w=[len(rows)/(len(freq)*freq[g]) for g in groups]
 data=[];audit=[]
 for x in rows:
  task=prompt_for(x["prompt"],[]);chat=tok.apply_chat_template([{"role":"user","content":task}],tokenize=False,add_generation_prompt=True,enable_thinking=False);target=canon(x["completion"])
  p=tok.encode(chat,add_special_tokens=False);t=tok.encode(target,add_special_tokens=False);assert p and t and len(p)+len(t)<=512 and tok.decode(t,skip_special_tokens=False,clean_up_tokenization_spaces=False)==target
  data.append((torch.tensor([p+t],device="cuda"),len(p),torch.tensor(t,device="cuda")))
  audit.append({"id":x["id"],"promptSha256":sha(chat.encode()),"targetSha256":sha(target.encode()),"promptTokens":len(p),"targetTokens":len(t)})
 def logits(i):
  ids,n,t=data[i];h=lm.model(input_ids=ids,use_cache=False).last_hidden_state[0,n-1:-1];assert h.shape[0]==len(t);return lm.lm_head(h).float()
 def loss(i):return torch.nn.functional.cross_entropy(logits(i),data[i][2])
 def measure():
  with torch.no_grad():return sum(w[i]*float(loss(i)) for i in range(120))/120
 before=measure();print(json.dumps({"before":before,"parameters":r["parameters"]}),flush=True)
 opt=torch.optim.AdamW(list(params.values()),lr=r["lr"],weight_decay=0);rng=random.Random(r["seed"]);trace=[]
 for ep in range(r["epochs"]):
  order=list(range(120));rng.shuffle(order)
  for j in range(0,120,4):
   batch=order[j:j+4];opt.zero_grad(set_to_none=True);total=0.
   for i in batch:
    v=loss(i)*w[i]/4;assert torch.isfinite(v);total+=float(v.detach());v.backward()
   assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in params.values())
   grad=float(torch.nn.utils.clip_grad_norm_(list(params.values()),1.,error_if_nonfinite=True));assert grad>0;opt.step()
   assert all(torch.isfinite(p).all() for p in params.values())
   trace.append({"epoch":ep+1,"step":len(trace)+1,"ids":[rows[i]["id"] for i in batch],"loss":total,"gradientNorm":grad})
   if len(trace)%10==0:print(json.dumps(trace[-1]),flush=True)
 assert len(trace)==r["updates"] and all(p._version==v and p.grad is None for p,v in frozen)
 after=measure();path=a.out/"adapter.safetensors";save_file({k:p.detach().cpu().contiguous() for k,p in params.items()},str(path))
 def generate():
  ids=data[0][0][:,:data[0][1]]
  with torch.no_grad():
   for _ in range(8):ids=torch.cat((ids,lm(input_ids=ids,use_cache=False,logits_to_keep=1).logits[:,-1,:].argmax(-1,keepdim=True)),dim=1)
  return ids[0,-8:].tolist()
 with torch.no_grad():ref=logits(0).clone();gen=generate()
 with torch.no_grad():
  for p in params.values():p.zero_()
 restore(params,load_file(str(path)))
 with torch.no_grad():delta=float((logits(0)-ref).abs().max());assert delta==0 and gen==generate()
 report={"schema":"dh-r52-m132-qwen-fit/v1","status":"ACTUAL_FIT_RELOAD_PASS_NOT_QUALIFIED","recipeSha256":rsha,"recipeBlob":RECIPE_BLOB,"baseRevision":REV,"basePins":pins,"referenceSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"trainSha256":r["trainSha256"],"actualUpdates":len(trace),"rows":120,"exposures":240,"trainableParameters":r["parameters"],"lossBefore":before,"lossAfter":after,"reloadMaxAbs":delta,"generationReloadParity":True,"baseUnchanged":True,"adapterSha256":sha(path.read_bytes()),"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"loraSha256":sha((HERE/"internal_lora.py").read_bytes()),"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"trace":trace,"audit":audit,"heldout":"NOT_READ","calDevTraining":0}
 (a.out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps({k:v for k,v in report.items() if k not in ("trace","audit")}),flush=True)
if __name__=="__main__":main()
