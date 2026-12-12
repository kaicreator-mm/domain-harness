"""M128: exact M127 first bounded domain fit. Reads only frozen TRAIN source."""
import argparse,collections,hashlib,json,pathlib,random,sys,time
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file,load_file
from integrated_technical import prior,prompt_for
from fit_runner import ResidualAdapter
from formal_dev_runner import load,sha,canon,MANIFEST_SHA,POLICY_SHA
HERE=pathlib.Path(__file__).resolve().parent
RECIPE_SHA="66a81fabe3935d1a6034a506a73c3e3ee9ea702bf5aed3fb3d6d3cd7005eddd8"
def load_recipe_rows():
 recipe=load(HERE/"m127-lr04b-recipe.json",RECIPE_SHA);man=load(HERE.parent/"r52-dm2-reference/m125-reference-manifest.json",MANIFEST_SHA)
 load(HERE.parent/"r52-dm2-reference/m125-threshold-policy.json",POLICY_SHA)
 receipt=HERE/"m127-development-reconciliation.json";raw=receipt.read_bytes()
 assert hashlib.sha1(b"blob "+str(len(raw)).encode()+bytes([0])+raw).hexdigest()==recipe["prerequisiteBlob"]
 assert recipe["referenceSha256"]==MANIFEST_SHA and recipe["policySha256"]==POLICY_SHA and man["thresholdPolicySha256"]==POLICY_SHA
 plan=recipe["recipe"];assert [plan[k] for k in ["rank","batch","epochs","updates","lr","seed","maxTokens"]]==[8,4,2,60,.001,127,256]
 rows=load(HERE/"m113-compact-train.json",recipe["train"]["sha256"]);assert len(rows)==120 and len({r["id"] for r in rows})==120 and len({r["family"] for r in rows})==32
 assert collections.Counter(r["stage"] for r in rows)=={"PROPOSE":64,"ADVISE":56}
 assert recipe["train"]["sha256"]==man["compactTrain"]["sha256"]
 return recipe,rows
def weighted_schedule(rows):
 groups=[(r["stage"],r["completion"]["focus"]) for r in rows];freq=collections.Counter(groups);weights=[len(rows)/(len(freq)*freq[g]) for g in groups];assert abs(sum(weights)-len(rows))<1e-9
 rng=random.Random(127);schedule=[]
 for epoch in range(2):
  order=list(range(len(rows)));rng.shuffle(order)
  for j in range(0,len(order),4):schedule.append((epoch+1,order[j:j+4]))
 assert len(schedule)==60
 return groups,freq,weights,schedule
def encode_exact(tok,r):
 prompt=prompt_for(r["prompt"],[]);target=canon(r["completion"]);x=tok.encode(prompt,add_special_tokens=False).ids;y=tok.encode(target,add_special_tokens=False).ids
 assert x and y and len(x)+len(y)<=256 and tok.decode(y,skip_special_tokens=False)==target
 return x,y,{"promptSha256":sha(prompt.encode()),"targetSha256":sha(target.encode()),"promptTokens":len(x),"targetTokens":len(y)}
def main():
 p=argparse.ArgumentParser();p.add_argument("--base",type=pathlib.Path,required=True);p.add_argument("--out",type=pathlib.Path,required=True);a=p.parse_args()
 recipe,rows=load_recipe_rows()
 base=a.base.resolve();assert torch.cuda.is_available() and recipe["base"]["pins"]==prior.PINS and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
 out=a.out;out.mkdir(parents=True,exist_ok=False);torch.manual_seed(127);torch.set_num_threads(2);sys.path.insert(0,str(base.parent));torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));lm=prior.load(base);assert not any(p.requires_grad for p in lm.parameters())
 versions={n:p._version for n,p in lm.named_parameters()}
 groups,freq,weights,schedule=weighted_schedule(rows)
 cache=[];audit=[]
 for i,r in enumerate(rows):
  x,y,encoded=encode_exact(tok,r)
  ids=torch.tensor([x+y],device="cuda")
  with torch.no_grad():h=lm.model(input_ids=ids,use_cache=False).last_hidden_state[0,len(x)-1:len(x)+len(y)-1].detach().contiguous()
  assert h.shape[0]==len(y)
  cache.append((h,torch.tensor(y,device="cuda")));audit.append({"id":r["id"],"group":list(groups[i]),"weight":weights[i],**encoded})
 ad=ResidualAdapter(cache[0][0].shape[-1],8).cuda();assert sum(p.numel() for p in ad.parameters())==24576
 opt=torch.optim.AdamW(ad.parameters(),lr=.001,weight_decay=0);initial=ad.up.weight.detach().clone()
 def logits(i,model):return lm.lm_head(model(cache[i][0])).float()
 def rowloss(i,model):return torch.nn.functional.cross_entropy(logits(i,model),cache[i][1])
 def measure(model):
  with torch.no_grad():return sum(weights[i]*float(rowloss(i,model)) for i in range(len(rows)))/len(rows)
 before=measure(ad);trace=[]
 for epoch,batch in schedule:
   opt.zero_grad(set_to_none=True);total=0.
   for i in batch:
    loss=rowloss(i,ad)*weights[i]/len(batch);assert torch.isfinite(loss);total+=float(loss.detach());loss.backward()
   assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in ad.parameters())
   grad=float(torch.nn.utils.clip_grad_norm_(ad.parameters(),1.,error_if_nonfinite=True));assert grad>0;opt.step()
   trace.append({"epoch":epoch,"step":len(trace)+1,"ids":[rows[i]["id"] for i in batch],"weightedLoss":total,"gradientNorm":grad})
   if len(trace)%30==0:print(json.dumps({"epoch":epoch,"updates":len(trace),"weightedLoss":measure(ad)}),flush=True)
 assert len(trace)==60 and not torch.equal(initial,ad.up.weight) and all(p.grad is None and p._version==versions[n] for n,p in lm.named_parameters())
 after=measure(ad);path=out/"adapter.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in ad.state_dict().items()},str(path))
 restored=ResidualAdapter(1536,8).cuda();restored.load_state_dict(load_file(str(path)),strict=True)
 delta=0.
 with torch.no_grad():
  for i in range(len(rows)):delta=max(delta,float((logits(i,ad)-logits(i,restored)).abs().max()))
 assert delta==0
 def gen(model):
  ids=tok.encode(prompt_for(rows[0]["prompt"],[]),add_special_tokens=False).ids
  with torch.no_grad():
   for _ in range(12):
    h=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=False).last_hidden_state[:,-1,:];ids.append(int(lm.lm_head(model(h)).argmax(-1).item()))
  return ids[-12:]
 assert gen(ad)==gen(restored)
 report={"schema":"dh-r52-m128-domain-fit/v1","status":"ACTUAL_FROZEN_RECIPE_FIT_RELOAD_PASS_NOT_QUALIFIED","recipeSha256":RECIPE_SHA,"referenceSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"trainSha256":recipe["train"]["sha256"],"basePins":prior.PINS,"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"adapterSha256":prior.sha(path),"actualUpdates":len(trace),"trainableParameters":24576,"rows":120,"epochs":2,"rowExposures":240,"groups":len(freq),"weightSum":sum(weights),"consumed":audit,"trace":trace,"lossBefore":before,"lossAfter":after,"reloadMaxAbs":delta,"generationReloadParity":True,"baseUnchanged":True,"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"gpu":torch.cuda.get_device_name(0),"heldout":"NOT_READ","calDevTraining":0,"qualification":"NOT_QUALIFIED"}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps({k:v for k,v in report.items() if k not in ["trace","consumed"]}),flush=True)
if __name__=="__main__":main()
