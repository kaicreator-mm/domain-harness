"""LR03I technical compact adapter mechanism only. No oracle or model-quality gate.
Actual generated proposals are never repaired. Teacher-forced diagnostic is separately identified.
"""
import argparse,hashlib,importlib.util,json,pathlib,subprocess,sys,time,gc
import torch
from tokenizers import Tokenizer
from safetensors.torch import save_file,load_file
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("prior",HERE.parent/"r4-few-b"/"probe-r4-few-b.py")
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def main():
 a=argparse.ArgumentParser()
 for n in ["base","node","out"]:a.add_argument("--"+n,type=pathlib.Path,required=True)
 args=a.parse_args();base=args.base.resolve();out=args.out;out.mkdir(parents=True,exist_ok=False)
 assert torch.cuda.is_available() and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
 sys.path.insert(0,str(base.parent));torch.manual_seed(116);torch.set_num_threads(2)
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
 focus=["remaining","increment","largerRemaining","feasibility","budgetBoundary","clarifyCriterion"]
 A={"id":"A","request":{"isbn":"9780306406157","revision":"isbn13-2026-11-24","quantity":2,"budgetCents":1800}}
 B={"id":"B","request":{"isbn":"9780131103627","revision":"isbn13-2026-11-24","quantity":1,"budgetCents":1800}}
 def task(lang,question,requests):
  return {"language":lang,"question":question,"requests":requests,"confirmed":True,"current":True,"readOnly":True,"limits":{"maxDistinctTools":2,"maxModelTurns":3}}
 tasks=[task("en","How much of the confirmed A budget remains after the purchase?",[A]),task("zh","比较已确认的 A 和 B 的可行性。",[A,B])]
 def projection(t):
  return {"stage":"PROPOSE","language":t["language"],"question":t["question"],"requestIds":[x["id"] for x in t["requests"]],"focusOptions":focus,"actionOptions":["ASK","PROPOSE"]}
 def host(t,p,world):
  z=subprocess.run([str(args.node),"--experimental-transform-types",str(HERE/"compact-host.mjs")],input=canon({"task":t,"proposal":p,"world":world}),text=True,capture_output=True,timeout=30)
  if z.returncode:raise RuntimeError(z.stderr[-2000:])
  return json.loads(z.stdout)
 def generate(obj,route,cap):
  if obj["stage"]=="PROPOSE":
   instruction="Return one JSON object with action, focus, requestIds. Use only visible IDs. ASK has empty IDs and clarifyCriterion."
   example='\nExample: {"stage":"PROPOSE","language":"en","question":"Clarify the comparison criterion","requestIds":["X","Y"]} -> {"action":"ASK","focus":"clarifyCriterion","requestIds":[]}'
  else:
   instruction="Return one JSON object with focus and explanation. Use observedQuoteFacts only. Rejected quotes have no amount. Explain in requested language."
   example='\nExample: {"stage":"ADVISE","language":"en","focus":"remaining","observedQuoteFacts":{"X":{"status":"COMPLETE","totalCents":300,"remainingCents":200}}} -> {"focus":"remaining","explanation":"200 cents remain."}'
  text=instruction+(example if route=="fixture-context" else "")+"\nInput: "+canon(obj)+"\nOutput:\n"
  ids=tok.encode(text,add_special_tokens=False).ids;result=[];parsed=None;tick=time.monotonic()
  with torch.no_grad():
   res=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
   for i in range(cap):
    logits=lm.lm_head(h);assert torch.isfinite(logits).all()
    t=int(logits.argmax(-1).item())
    if t==100257:break
    result.append(t);s=tok.decode(result)
    if s.rstrip().endswith("}"):
     try:
      parsed=json.loads(s)
      if isinstance(parsed,dict):break
     except ValueError:pass
    res=lm.model(input_ids=torch.tensor([[t]],device="cuda"),past_key_values=cache,use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
  return {"promptDigest":hashlib.sha256(text.encode()).hexdigest(),"input":obj,"route":route,"text":tok.decode(result),"parsed":parsed,"promptTokens":len(ids),"generatedTokens":len(result),"seconds":time.monotonic()-tick}
 rows=[];allruns=set();neg=[]
 def count(h):
  assert h["effects"]==0
  for r in h["receipts"]:
   assert r["runId"] not in allruns;allruns.add(r["runId"])
 for route in ["compact-zero-shot","fixture-context"]:
  for i,t in enumerate(tasks):
   pre=generate(projection(t),route,48);h=host(t,pre["parsed"],"low");count(h)
   post=generate(h["post"],route,48) if h["status"]=="OBSERVED" else None
   rows.append({"source":"ACTUAL_MODEL_PROPOSAL","fixture":i,"pre":pre,"host":h,"post":post})
   print(json.dumps({"route":route,"fixture":i,"host":h["status"],"calls":h["calls"],"tokens":pre["generatedTokens"]}),flush=True)
 # Explicit teacher-forced technical diagnostic of real returned facts, no model-proposal credit.
 p={"action":"PROPOSE","focus":"remaining","requestIds":["A"]}
 for world in ["low","high"]:
  h=host(tasks[0],p,world);count(h);assert h["status"]=="OBSERVED"
  post=generate(h["post"],"compact-zero-shot",48)
  rows.append({"source":"TEACHER_FORCED_DIAGNOSTIC","world":world,"host":h,"post":post})
 diag=rows[-2:];assert diag[0]["host"]["post"]["observedQuoteFacts"]["A"]["remainingCents"]==240
 assert diag[1]["host"]["post"]["observedQuoteFacts"]["A"]=={"status":"REJECT","reasonCode":"BOOK_OVER_BUDGET"}
 for name,p in [("invented",{"action":"PROPOSE","focus":"remaining","requestIds":["Z"]}),("rawArgs",{"action":"PROPOSE","focus":"remaining","requestIds":["A"],"args":A["request"]}),("askWithCall",{"action":"ASK","focus":"clarifyCriterion","requestIds":["A"]})]:
  h=host(tasks[0],p,"low");assert h["status"]=="REJECT" and h["calls"]==0 and h["effects"]==0;neg.append(name)
 # Prior norm mechanism is reused rather than repeating old domain training. Fresh literal adapter test only:
 # one rank-2 residual over final hidden state, neutral literal target, not a Catalog label.
 class Adapter(torch.nn.Module):
  def __init__(self):
   super().__init__();self.down=torch.nn.Linear(1536,2,bias=False);self.up=torch.nn.Linear(2,1536,bias=False);torch.nn.init.zeros_(self.up.weight)
  def forward(self,h):return h+self.up(self.down(h))
 ad=Adapter().cuda();opt=torch.optim.AdamW(ad.parameters(),lr=.01,weight_decay=0)
 prompt=tok.encode("Technical fixture: emit literal JSON. Output: ",add_special_tokens=False).ids
 target=tok.encode('{"marker":17}',add_special_tokens=False).ids
 ids=torch.tensor([prompt+target],device="cuda")
 with torch.no_grad():hidden=lm.model(input_ids=ids,use_cache=False).last_hidden_state[:,len(prompt)-1:-1,:].detach()
 def loss(m):
  z=lm.lm_head(m(hidden)).float();return torch.nn.functional.cross_entropy(z.reshape(-1,z.shape[-1]),ids[:,len(prompt):].reshape(-1)),z
 before,_=loss(ad);assert torch.isfinite(before);initial=ad.up.weight.detach().clone();before.backward()
 assert all(p.grad is not None and torch.isfinite(p.grad).all() for p in ad.parameters()) and ad.up.weight.grad.abs().sum()>0
 opt.step();assert not torch.equal(initial,ad.up.weight)
 with torch.no_grad():after,ref=loss(ad)
 path=out/"literal-adapter.safetensors";save_file({k:v.detach().cpu().contiguous() for k,v in ad.state_dict().items()},str(path))
 re=Adapter().cuda();re.load_state_dict(load_file(str(path)),strict=True)
 with torch.no_grad():reload,actual=loss(re)
 assert torch.equal(ref,actual)
 data=out/"actual-rows.json";data.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+"\n")
 report={"schema":"dh-r52-lr03i-compact-technical/v1","status":"ACTUAL_MODEL_NATIVE_HOST_AND_LITERAL_ADAPTER_MECHANISM_PASS_NOT_QUALIFIED","base": "allenai/olmicro-2.7b-base","revision":"7a7826f1f95306b8e8f11da69a4ae6905dceab89","basePins":prior.PINS,"torch":torch.__version__,"gpu":torch.cuda.get_device_name(0),"runnerSha256":prior.sha(pathlib.Path(__file__)),"hostSha256":prior.sha(HERE/"compact-host.mjs"),"actualRowsSha256":prior.sha(data),"literalAdapterSha256":prior.sha(path),"modelProposalCases":4,"modelProposalObserved":sum(x["source"]=="ACTUAL_MODEL_PROPOSAL" and x["host"]["status"]=="OBSERVED" for x in rows),"modelProposalNativeCalls":sum(x["host"]["calls"] for x in rows if x["source"]=="ACTUAL_MODEL_PROPOSAL"),"teacherForcedDiagnosticCalls":2,"actualNativeCalls":len(allruns),"postGenerations":sum(x["post"] is not None for x in rows),"negativeRejected":neg,"effects":0,"literalMechanism":{"actualUpdates":1,"parameters":sum(p.numel() for p in ad.parameters()),"lossBefore":float(before.detach()),"lossAfter":float(after),"reloadLoss":float(reload),"reloadMaxAbs":float((ref-actual).abs().max())},"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"formalDomainFits":0,"referenceAccess":"NONE","qualification":"NOT_QUALIFIED","limits":["Synthetic technical fixtures only; no reference, cal/dev/test or formal fit.","Teacher-forced post generations are not successful autonomous proposals or semantic evaluation.","Literal rank-2 update is mechanism only, not a domain adapter candidate. No selection or adoption."]}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
