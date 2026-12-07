"""M170 matched actual direct/factorized domain reasoning. No reference labels."""
import argparse,json,pathlib,os,signal,subprocess,time
import m154_runtime as rt
import m154_mc03 as mc
from m164_model_run import parse,host
def call(node,x):
 z=subprocess.run([node,str(pathlib.Path(__file__).parent/"m170-host.mjs")],input=mc.canon(x),capture_output=True,text=True,timeout=30,check=True)
 return json.loads(z.stdout)
def run(a):
 rows=rt.read(a.panel);mc.require(len(rows)==8 and len({x["family"] for x in rows})==4 and not (a.panel.parent/"m170-reference.json").exists(),"PANEL")
 pins=rt.verified_assets(a.acq,a.build);tech=rt.read(a.tech);mc.require(tech["status"]=="TECH_PASS" and all(tech[k]==v for k,v in pins.items()),"TECH")
 a.out.mkdir(parents=True,exist_ok=False);out=a.out;native=[];ids=set()
 for x in rows:
  p={"action":"PROPOSE","focus":"feasibility","requestIds":["A","B"]}
  h=host(a.node,x,p);mc.require(h["status"]=="OBSERVED" and h["calls"]==2 and h["effects"]==0,"NATIVE")
  for q in h["receipts"]:mc.require(q["runId"] not in ids,"DUPLICATE");ids.add(q["runId"])
  native.append({"id":x["id"],"execution":h});mc.atomic(out/"native.json",native)
 mc.require(len(ids)==16,"NATIVE_BUDGET")
 with rt.lease() as initial:
  start=time.monotonic();port=rt.port();cmd=rt.args_for(port);mc.atomic(out/"args.json",cmd)
  env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")};env.update(CUDA_VISIBLE_DEVICES="0",PATH=str(rt.TOOLCHAIN/"bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
  def deadline(*_):raise TimeoutError("M170_GPU_BUDGET")
  old=signal.signal(signal.SIGALRM,deadline);signal.alarm(240);actual=[];error=None;monitor=server=residency=None
  with (out/"gpu.csv").open("w") as csv,(out/"server.log").open("wb") as log:
   try:
    monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=csv,stderr=subprocess.DEVNULL)
    server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env);rt.health(server,port);residency=rt.analyze_log((out/"server.log").read_text(errors="replace"))
    for x,n in zip(rows,native):
     receipts=n["execution"]["receipts"];v=call(a.node,{"op":"input","row":x,"receipts":receipts})["visible"];src=[q["id"] for q in x["notes"]]
     common="Read-only Catalog planning. A/甲 and B/乙 are separate titles. Quote preview establishes budget eligibility, never downstream authorization. Correct the draft using the actual relevant rule and observation, distinguish missing from satisfied authorization, identify the accountable role and action. Revise rejected requests or budgets before another preview; independent eligible requests can enter budget review only. Do not invent permission or numbers. Use requested language."
     for route in ("D","F"):
      if route=="D":
       props={"implication":{"type":"string"},"conditionalNextStep":{"type":"string"},"evidenceIds":{"type":"array","items":{"enum":src},"minItems":2,"maxItems":2}}
       instruction="Return implication and conditional next step, each under 400 characters, covering both budget outcomes and required remediation plus target-specific downstream evidence and role. evidenceIds must identify the relevant rule and observation."
      else:
       props={"target":{"enum":["A","B"]},"ruleSource":{"enum":src},"observationSource":{"enum":src},"conditionState":{"enum":["MISSING","SATISFIED","UNCERTAIN"]},"owner":{"enum":x["roles"]},"action":{"type":"string"}}
       instruction="Return target title, relevant ruleSource and observationSource, conditionState for independent authorization, accountable owner and specific conditional action under 250 characters. Native host will render both budget outcomes and required budget remediation. Do not assume that a quote grants authorization."
      schema={"type":"object","properties":props,"required":list(props),"additionalProperties":False}
      msg=[{"role":"system","content":common+" "+instruction},{"role":"user","content":mc.canon(v)}]
      z=mc.chat(port,msg,256,schema);row={"id":x["id"],"route":route,"messages":msg,"reply":z,"modelCalls":1,"nativeRunIds":[q["runId"] for q in receipts],"status":"INCOMPLETE"}
      try:
       draft=parse(mc.unpack(z["response"],256));row["draft"]=draft;screen=call(a.node,{"op":"direct" if route=="D" else "relation","row":x,"receipts":receipts,"draft":draft});row.update(screen=screen,status=screen["status"])
      except (ValueError,KeyError,TypeError) as e:row.update(status="INVALID",reason=str(e))
      actual.append(row);mc.atomic(out/"partial.json",actual)
    mc.require(len(actual)==16,"MODEL_BUDGET")
   except Exception as e:error=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);signal.signal(signal.SIGALRM,old)
    if server is not None:rt.stop(server)
    if monitor is not None:rt.stop(monitor)
  samples=[int(x.strip()) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=rt.headroom(initial,peak);wall=time.monotonic()-start;clean=rt.memory()["usedMiB"]<100
  ok=not error and len(actual)==16 and clean and margin>=1024 and wall<=240
  result={"schema":"dh-m170-actual/v1","status":"ACTUAL_COMPLETE_PENDING_SEMANTIC_REVIEW" if ok else "ACTUAL_NOT_PASS","gpuWallSeconds":wall,"initial":initial,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"cleanUnload":clean,"residency":residency,**pins,"actualModelCalls":len(actual),"actualNativeCalls":len(ids),"effects":0,"nativeSha256":rt.file_sha(out/"native.json"),"rowsSha256":mc.atomic(out/"actual-rows.json",actual),"error":error,"heldout":"NOT_READ","qualification":"NOT_EVALUATED"}
  mc.atomic(out/"receipt.json",result);print(json.dumps(result),flush=True);return 0 if ok else 1
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for x in ("panel","acq","build","tech","out"):p.add_argument("--"+x,type=pathlib.Path,required=True)
 p.add_argument("--node",required=True);raise SystemExit(run(p.parse_args()))
