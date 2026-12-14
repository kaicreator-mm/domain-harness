"""Reusable frozen-backbone residual adapter fit; technical release only.
The formal release check occurs before loading any data or model.
"""
import argparse, pathlib, json, hashlib, importlib.util, sys, time
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file, load_file
from train_entry import encode_row, require_formal_release, canonical, sha
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("prior",HERE.parent/"r4-few-b"/"probe-r4-few-b.py")
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
class ResidualAdapter(torch.nn.Module):
 def __init__(self,width,rank):
  super().__init__();self.down=torch.nn.Linear(width,rank,bias=False);self.up=torch.nn.Linear(rank,width,bias=False);torch.nn.init.zeros_(self.up.weight)
 def forward(self,h):return h+self.up(self.down(h))
def cache_targets(lm,tok,rows,cap):
 cache=[];audit=[]
 for row in rows:
  e=encode_row(tok,row,cap);ids=torch.tensor([e["input_ids"]],device="cuda")
  with torch.no_grad():h=lm.model(input_ids=ids,use_cache=False).last_hidden_state[0,:-1].detach()
  labels=torch.tensor(e["labels"][1:],device="cuda");mask=labels!=-100
  assert mask.sum().item()==e["targetTokens"] and h.shape[0]==labels.numel()
  cache.append((h[mask].contiguous(),labels[mask].contiguous()))
  audit.append({"id":row["id"],"encodedSha256":sha(canonical(e).encode()),"targetTokens":e["targetTokens"]})
 return cache,audit
def fit(lm,tok,rows,plan,out):
 assert len(rows)>0 and len({r["id"] for r in rows})==len(rows)
 assert plan["rank"] in (2,4,8) and 1<=plan["steps"]<=64 and 1<=plan["batch"]<=8
 assert 0<plan["lr"]<=.01 and plan["maxTokens"]<=1024
 assert not any(p.requires_grad for p in lm.parameters())
 cache,audit=cache_targets(lm,tok,rows,plan["maxTokens"])
 width=cache[0][0].shape[-1];ad=ResidualAdapter(width,plan["rank"]).cuda();opt=torch.optim.AdamW(ad.parameters(),lr=plan["lr"],weight_decay=0)
 def loss(indices,adapter):
  hidden=torch.cat([cache[i][0] for i in indices]);labels=torch.cat([cache[i][1] for i in indices]);z=lm.lm_head(adapter(hidden)).float()
  return torch.nn.functional.cross_entropy(z,labels),z
 with torch.no_grad():before=float(loss(list(range(len(rows))),ad)[0])
 trace=[];initial=ad.up.weight.detach().clone()
 for step in range(plan["steps"]):
  indices=[(step*plan["batch"]+i)%len(rows) for i in range(min(plan["batch"],len(rows)))]
  opt.zero_grad(set_to_none=True);l,_=loss(indices,ad);assert torch.isfinite(l);l.backward()
  assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in ad.parameters())
  grad=float(torch.nn.utils.clip_grad_norm_(ad.parameters(),1.,error_if_nonfinite=True));assert grad>0
  opt.step();trace.append({"step":step+1,"ids":[rows[i]["id"] for i in indices],"loss":float(l.detach()),"gradientNorm":grad})
 assert not torch.equal(initial,ad.up.weight) and not any(p.grad is not None for p in lm.parameters())
 with torch.no_grad():after,z=loss(list(range(len(rows))),ad);z=z.detach().cpu()
 weights=out/"adapter.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in ad.state_dict().items()},str(weights))
 restored=ResidualAdapter(width,plan["rank"]).cuda();restored.load_state_dict(load_file(str(weights)),strict=True)
 with torch.no_grad():reloaded,rz=loss(list(range(len(rows))),restored)
 delta=float((z-rz.cpu()).abs().max());assert delta==0 and float(after)==float(reloaded)
 # Reuse exactly the same inference transform after reload, without claiming task quality.
 prompt=tok.encode("Technical check: Output:",add_special_tokens=False).ids
 def continuation(adapter):
  ids=list(prompt)
  with torch.no_grad():
   for _ in range(6):
    h=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=False).last_hidden_state[:,-1,:]
    ids.append(int(lm.lm_head(adapter(h)).argmax(-1).item()))
  return ids[len(prompt):]
 generated=continuation(ad);assert generated==continuation(restored)
 return {"plan":plan,"consumed":audit,"trace":trace,"actualUpdates":len(trace),"trainableParameters":sum(p.numel() for p in ad.parameters()),"lossBefore":before,"lossAfter":float(after),"reloadLoss":float(reloaded),"reloadMaxAbs":delta,"generationReloadParity":True,"generatedTokens":generated,"adapterSha256":prior.sha(weights)}
def main():
 a=argparse.ArgumentParser();a.add_argument("--formal",action="store_true");a.add_argument("--base",type=pathlib.Path);a.add_argument("--out",type=pathlib.Path);args=a.parse_args()
 if args.formal:require_formal_release();raise RuntimeError("FORMAL_RECIPE_NOT_IMPLEMENTED")
 assert args.base and args.out
 base=args.base.resolve();out=args.out;out.mkdir(parents=True,exist_ok=False)
 assert torch.cuda.is_available() and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
 # Fixed neutral synthetic sequences, not Catalog data or reference labels.
 rows=[{"id":"literal-"+str(i),"stage":stage,"prompt":{"stage":stage,"instruction":"Emit the specified neutral marker","marker":n},"completion":{"marker":n}} for i,(stage,n) in enumerate([("PROPOSE",17),("ADVISE",29),("PROPOSE",41),("ADVISE",53)])]
 plan={"rank":2,"steps":4,"batch":2,"lr":.005,"maxTokens":256,"seed":119,"objective":"OUTPUT_ONLY_FROZEN_BACKBONE_RESIDUAL"}
 torch.manual_seed(plan["seed"]);torch.set_num_threads(2);sys.path.insert(0,str(base.parent));torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 lm=prior.load(base);tok=Tokenizer.from_file(str(base/"tokenizer.json"))
 result=fit(lm,tok,rows,plan,out)
 report={"schema":"dh-r52-m119-fit-mechanism/v1","status":"ACTUAL_BATCHED_NEUTRAL_ADAPTER_FIT_RELOAD_PASS_NOT_DOMAIN_TRAINING","basePins":prior.PINS,"rowsSha256":sha(canonical(rows).encode()),"planSha256":sha(canonical(plan).encode()),"runnerSha256":prior.sha(pathlib.Path(__file__)),"actual":result,"gpu":torch.cuda.get_device_name(0),"torch":torch.__version__,"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"formalFit":0,"referenceAccess":"NONE","qualification":"NOT_QUALIFIED"}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
