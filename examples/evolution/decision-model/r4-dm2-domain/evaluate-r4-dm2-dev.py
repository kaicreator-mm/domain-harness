"""Development-only real native tool loop. Exact sealed dev inputs; no independent test."""
import argparse, pathlib, sys, json, time, subprocess, importlib.util, hashlib
from collections import Counter
import torch
from tokenizers import Tokenizer
from safetensors.torch import load_file
p=pathlib.Path(__file__).with_name("train-r4-dm2-full.py")
spec=importlib.util.spec_from_file_location("training",p);train=importlib.util.module_from_spec(spec);spec.loader.exec_module(train)
prior=train.prior
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"))
def main():
 a=argparse.ArgumentParser()
 for n in ["base","adapter","oracle","node","output"]:a.add_argument("--"+n,type=pathlib.Path,required=True)
 args=a.parse_args();base=args.base.resolve();out=args.output;out.mkdir(parents=True,exist_ok=False)
 assert all(prior.sha(base/k)==v for k,v in prior.PINS.items());sys.path.insert(0,str(base.parent))
 manifest=json.loads((args.oracle/"manifest.json").read_text())
 def read(p):
  assert p.startswith("L/validation/");f=args.oracle/p;assert prior.sha(f)==manifest["files"][p]["sha256"];return json.loads(f.read_text())
 inputs=read("L/validation/inputs.json");refs={r["id"]:r for r in read("L/validation/references.json")}
 assert len(inputs)==16
 tok=Tokenizer.from_file(str(base/"tokenizer.json"));torch.set_num_threads(2);lm=prior.load(base);adapter=train.Adapter().cuda();adapter.load_state_dict(load_file(str(args.adapter)),strict=True)
 def generate(obj,mod,cap):
  text="Catalog domain task. Return one JSON object.\nInput: "+canon(obj)+"\nOutput:\n";ids=tok.encode(text,add_special_tokens=False).ids
  with torch.no_grad():
   res=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values;result=[]
   parsed=None
   for i in range(cap):
    t=int(lm.lm_head(mod(h) if mod else h).argmax(-1).item())
    if t==100257:break
    result.append(t);s=tok.decode(result)
    if s.rstrip().endswith("}"):
     try:
      parsed=json.loads(s)
      if isinstance(parsed,dict):break
     except ValueError:pass
    res=lm.model(input_ids=torch.tensor([[t]],device="cuda"),past_key_values=cache,use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
  return {"text":tok.decode(result),"parsed":parsed,"tokens":len(result)}
 def call_host(id,p):
  data=canon({"id":id,"proposal":p})
  cmd=[str(args.node),"--experimental-sqlite","--experimental-transform-types",str(pathlib.Path(__file__).with_name("catalog-dev-host.mjs")),str(args.oracle)]
  z=subprocess.run(cmd,input=data,text=True,capture_output=True,timeout=30)
  if z.returncode:raise RuntimeError(z.stderr[-1000:])
  return json.loads(z.stdout)
 modes={};start=time.monotonic()
 for name,mod in [("base",None),("tuned",adapter)]:
  proposals={};rows=[]
  for row in inputs:
   id=row["id"];x=row["input"];ref=refs[id];key=canon(x)
   if key not in proposals:proposals[key]=generate({"stage":"PROPOSE","task":x,"eligibleTool":"catalog_preview"},mod,192)
   pre=proposals[key];p=pre["parsed"];host=call_host(id,p)
   # Reference used after proposal/host execution for scoring, not to choose calls.
   expected=ref["allowedCallSets"][0];actual=p.get("calls",[]) if p else []
   binding=sorted(map(canon,actual))==sorted(map(canon,expected)) if isinstance(actual,list) else False
   focus=p is not None and p.get("focus")==ref["claims"]["focus"]
   post=None
   if host["status"]=="OBSERVED":
    post=generate({"stage":"ADVISE","task":x,"observedQuoteFacts":host["observedQuoteFacts"]},mod,144)
   rowout={"id":id,"pre":pre,"host":host,"post":post,"exactCallSet":binding,"focusMatch":focus,"actualFactsMatch":host["observedQuoteFacts"]==ref["claims"]["quotes"],"postJson":bool(post and post["parsed"] and isinstance(post["parsed"].get("explanation"),str)),"semanticStatus":"NOT_INDEPENDENTLY_REVIEWED"}
   rows.append(rowout);print(json.dumps({"mode":name,"id":id,"host":host["status"],"calls":host["calls"],"exactCallSet":binding,"focus":focus,"postJson":rowout["postJson"],"elapsed":time.monotonic()-start},ensure_ascii=False),flush=True)
  modes[name]={"rows":rows,"counts":{"cases":len(rows),"proposalJson":sum(r["pre"]["parsed"] is not None for r in rows),"exactCallSet":sum(r["exactCallSet"] for r in rows),"focusMatch":sum(r["focusMatch"] for r in rows),"hostObserved":sum(r["host"]["status"]=="OBSERVED" for r in rows),"hostAsk":sum(r["host"]["status"]=="ASK" for r in rows),"hostReject":sum(r["host"]["status"]=="REJECT" for r in rows),"nativeCalls":sum(r["host"]["calls"] for r in rows),"actualFactsMatch":sum(r["actualFactsMatch"] for r in rows),"postJson":sum(r["postJson"] for r in rows),"effects":sum(r["host"]["effects"] for r in rows)}}
 report={"schema":"dh-r4-dm2-development-real-tool-screen/v1","status":"DEVELOPMENT_SCREEN_NOT_QUALIFIED","split":"validation","adapterSha256":prior.sha(args.adapter),"runnerSha256":prior.sha(pathlib.Path(__file__)),"hostSha256":prior.sha(pathlib.Path(__file__).with_name("catalog-dev-host.mjs")),"modes":modes,"seconds":time.monotonic()-start,"limitations":"Generated proposals checked by actual native Catalog guard and isolated authority; post generation not semantically qualified; same initial input cached across price variants; no independent test or final native baseline comparison.","independentTest":"NOT_READ_NOT_RUN"}
 (out/"receipt.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n");print(json.dumps({k:v["counts"] for k,v in modes.items()}),flush=True)
if __name__=="__main__":main()
