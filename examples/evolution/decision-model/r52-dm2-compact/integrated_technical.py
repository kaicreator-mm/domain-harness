"""Unified LR03I technical execution, not LR04A development or formal fit.
Only technical fixtures and M113 context export; no independent reference inputs.
"""
import argparse,hashlib,importlib.util,json,pathlib,subprocess,sys,time,collections
import torch
from tokenizers import Tokenizer
HERE=pathlib.Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("prior",HERE.parent/"r4-few-b"/"probe-r4-few-b.py")
prior=importlib.util.module_from_spec(spec);spec.loader.exec_module(prior)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def strict_json(s):
 def pairs(v):
  d={}
  for k,x in v:
   if k in d:raise ValueError("duplicate key")
   d[k]=x
  return d
 try:
  v=json.loads(s,object_pairs_hook=pairs,parse_constant=lambda _: (_ for _ in ()).throw(ValueError("nonfinite")))
  return v if isinstance(v,dict) else None
 except ValueError:return None
def prompt_for(obj,examples):
 instr=("Return exactly one JSON object with action, focus, requestIds. Use only visible request IDs. ASK requires clarifyCriterion and empty IDs; otherwise PROPOSE." if obj["stage"]=="PROPOSE" else "Return exactly one JSON object with focus and explanation. Use only current verified facts; rejected requests have no verified amount. Explain in the requested language.")
 return instr+"\n"+("Examples (different questions):\n"+"\n".join("Input: "+canon(e["input"])+"\nOutput: "+canon(e["output"]) for e in examples)+"\n" if examples else "")+"Input: "+canon(obj)+"\nOutput:\n"
def main():
 a=argparse.ArgumentParser()
 for n in ["base","node","out"]:a.add_argument("--"+n,type=pathlib.Path,required=True)
 args=a.parse_args();base=args.base.resolve();out=args.out;out.mkdir(parents=True,exist_ok=False)
 assert torch.cuda.is_available() and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
 sys.path.insert(0,str(base.parent));torch.manual_seed(118);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats();start=time.monotonic()
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
 A={"id":"A","request":{"isbn":"9780306406157","revision":"isbn13-2026-11-24","quantity":2,"budgetCents":1800}}
 B={"id":"B","request":{"isbn":"9780131103627","revision":"isbn13-2026-11-24","quantity":1,"budgetCents":1800}}
 def task(lang,q,req):return {"language":lang,"question":q,"requests":req,"confirmed":True,"current":True,"readOnly":True,"limits":{"maxDistinctTools":2,"maxModelTurns":3}}
 # Fixed before execution. Two near-train paraphrases and one ambiguous request; not a quality corpus.
 fixtures=[("en-remaining",task("en","For the confirmed lot, how much money is left for packaging after buying the books?",[A]),{"action":"PROPOSE","focus":"remaining","requestIds":["A"]}),("zh-increment",task("zh","从方案甲换到乙要多花多少钱？数量已经确认。",[A,B]),{"action":"PROPOSE","focus":"increment","requestIds":["A","B"]}),("en-clarify",task("en","Which option is best? I have not decided whether cost or remaining budget matters.",[A,B]),{"action":"ASK","focus":"clarifyCriterion","requestIds":[]})]
 def invoke(script,obj):
  z=subprocess.run([str(args.node),"--experimental-transform-types",str(HERE/script)],input=canon(obj),text=True,capture_output=True,timeout=30)
  if z.returncode:raise RuntimeError(z.stderr[-2000:])
  return json.loads(z.stdout)
 def bridge(op,**kw):return invoke("route_bridge.mjs",{"op":op,**kw})
 def host(t,p,w):return invoke("compact-host.mjs",{"task":t,"proposal":p,"world":w})
 def generate(obj,ctx):
  examples=ctx["examples"] if ctx else [];text=prompt_for(obj,examples);ids=tok.encode(text,add_special_tokens=False).ids
  assert 0<len(ids)<=2048,"PROMPT_BUDGET"
  cap=64 if obj["stage"]=="PROPOSE" else 112;result=[];parsed=None;tick=time.monotonic();stop="TOKEN_CAP"
  with torch.no_grad():
   res=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
   for _ in range(cap):
    logits=lm.lm_head(h);assert torch.isfinite(logits).all()
    t=int(logits.argmax(-1).item())
    if t==100257:stop="EOS";break
    result.append(t);s=tok.decode(result)
    if s.rstrip().endswith("}"):
     parsed=strict_json(s)
     if parsed is not None:stop="JSON_OBJECT";break
    res=lm.model(input_ids=torch.tensor([[t]],device="cuda"),past_key_values=cache,use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
  return {"input":obj,"contextAudit":ctx["audit"] if ctx else [],"promptSha256":hashlib.sha256(text.encode()).hexdigest(),"promptTokens":len(ids),"generatedTokens":len(result),"text":tok.decode(result),"parsed":parsed,"stop":stop,"seconds":time.monotonic()-tick}
 def same(p,expected):
  return isinstance(p,dict) and set(p)==set(expected) and p.get("action")==expected["action"] and p.get("focus")==expected["focus"] and isinstance(p.get("requestIds"),list) and all(isinstance(x,str) for x in p["requestIds"]) and sorted(p["requestIds"])==sorted(expected["requestIds"])
 rows=[];seen=set();diag=[]
 def verify_host(h):
  assert h["effects"]==0 and h["calls"]==len(h["receipts"])
  for r in h["receipts"]:assert r["runId"] not in seen;seen.add(r["runId"])
 for name,t,expected in fixtures:
  prep=bridge("prepare",task=t);assert set(prep["input"])=={"stage","language","question","requestIds","focusOptions","actionOptions"}
  assert len(prep["context"]["examples"])==6 and len({x["family"] for x in prep["context"]["audit"]})==6
  for route in ["native-same-information","compact-zero-shot","compact-balanced-context"]:
   pre=None if route.startswith("native") else generate(prep["input"],prep["context"] if route.endswith("context") else None)
   proposal=prep["native"]["proposal"] if pre is None else pre["parsed"]
   for world in ["low","high"]:
    h=host(t,proposal,world);verify_host(h);post=None;screen=None;native=None
    if h["status"]=="OBSERVED":
     info=bridge("post",input=h["post"]);native=info["native"]
     if pre is not None:
      post=generate(h["post"],info["context"] if route.endswith("context") else None)
      screen=bridge("screen",input=h["post"],output=post["parsed"])
      assert screen["verifiedFacts"]==h["post"]["observedQuoteFacts"] and screen["semanticStatus"]=="NOT_REVIEWED"
    row={"fixture":name,"world":world,"route":route,"proposal":proposal,"pre":pre,"nativeDecision":prep["native"] if pre is None else None,"host":h,"post":post,"screen":screen,"nativeFacts":native,"technicalExpectedActionMatch":same(proposal,expected) and h["status"]==("ASK" if expected["action"]=="ASK" else "OBSERVED"),"modelProposalGenerated":pre is not None,"semanticPass":None,"publishedModelText":False}
    rows.append(row)
   print(json.dumps({"fixture":name,"route":route,"host":rows[-1]["host"]["status"],"match":rows[-1]["technicalExpectedActionMatch"],"calls":sum(r["host"]["calls"] for r in rows[-2:])}),flush=True)
 # Paired actual result diagnostics regardless of autonomous proposal success; never counted in route scores.
 name,t,p=fixtures[0]
 for world in ["low","high"]:
  h=host(t,p,world);verify_host(h);assert h["status"]=="OBSERVED"
  info=bridge("post",input=h["post"]);g=generate(h["post"],info["context"]);s=bridge("screen",input=h["post"],output=g["parsed"])
  diag.append({"fixture":name,"world":world,"source":"TEACHER_FORCED_DIAGNOSTIC","host":h,"post":g,"screen":s,"semanticPass":None,"publishedModelText":False})
 assert diag[0]["host"]["post"]["observedQuoteFacts"]["A"]["remainingCents"]==240 and diag[1]["host"]["post"]["observedQuoteFacts"]["A"]=={"status":"REJECT","reasonCode":"BOOK_OVER_BUDGET"}
 assert len(rows)==18 and len(seen)==sum(x["host"]["calls"] for x in rows+diag)
 counts={}
 for route in ["native-same-information","compact-zero-shot","compact-balanced-context"]:
  rr=[x for x in rows if x["route"]==route]
  counts[route]={"cases":len(rr),"uniqueProposals":3,"actualModelProposalGenerations":0 if route.startswith("native") else 3,"hostStatuses":dict(collections.Counter(x["host"]["status"] for x in rr)),"technicalExpectedActionMatch":sum(x["technicalExpectedActionMatch"] for x in rr),"nativeCalls":sum(x["host"]["calls"] for x in rr),"postGenerations":sum(x["post"] is not None for x in rr),"screenStatuses":dict(collections.Counter(x["screen"]["status"] for x in rr if x["screen"] is not None)),"semanticPass":"NOT_ASSESSED","effects":0}
 raw={"rows":rows,"diagnostics":diag};f=out/"actual-rows.json";f.write_text(json.dumps(raw,ensure_ascii=False,indent=2)+"\n")
 report={"schema":"dh-r52-m118-integrated-technical/v1","status":"ACTUAL_INTEGRATED_TECHNICAL_EXECUTION_NOT_QUALIFIED","base":"allenai/olmicro-2.7b-base","revision":"7a7826f1f95306b8e8f11da69a4ae6905dceab89","basePins":prior.PINS,"runnerSha256":prior.sha(pathlib.Path(__file__)),"bridgeSha256":prior.sha(HERE/"route_bridge.mjs"),"rowsSha256":prior.sha(f),"gpu":torch.cuda.get_device_name(0),"torch":torch.__version__,"counts":counts,"diagnosticCalls":2,"diagnosticPostGenerations":2,"actualUniqueNativeRuns":len(seen),"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"formalFit":0,"referenceAccess":"NONE","qualification":"NOT_QUALIFIED","limits":["Three technical fixtures x two worlds x three routes; proposal reused across identical pre-call inputs, no independent reference or generalization claim.","Technical context source M113 not formally admitted. Native abstention/ASK not equivalent to task completion. No model text published; semantic checks pending.","No model selection, domain training or product qualification."]}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
