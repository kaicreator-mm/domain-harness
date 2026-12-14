"""M168 actual model-selected legal proposal -> native -> actual result consumption."""
import argparse,json,pathlib,os,signal,subprocess,time
import m154_runtime as rt
import m154_mc03 as mc
from m164_model_run import parse
def call(node,x):
 z=subprocess.run([node,str(pathlib.Path(__file__).parent/"m168-host.mjs")],input=mc.canon(x),capture_output=True,text=True,timeout=45,check=True)
 return json.loads(z.stdout)
def run(a):
 rows=rt.read(a.panel);scope=rt.read(a.scope)
 mc.require(len(rows)==6 and len({x["family"] for x in rows})==3 and not (a.panel.parent/"m168-reference.json").exists(),"PANEL")
 pins=rt.verified_assets(a.acq,a.build);tech=rt.read(a.tech);mc.require(tech["status"]=="TECH_PASS" and all(tech[k]==v for k,v in pins.items()),"TECH")
 with rt.lease() as initial:
  a.out.mkdir(parents=True,exist_ok=False);out=a.out;start=time.monotonic();port=rt.port();cmd=rt.args_for(port);mc.atomic(out/"args.json",cmd)
  env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")};env.update(CUDA_VISIBLE_DEVICES="0",PATH=str(rt.TOOLCHAIN/"bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
  def deadline(*_):raise TimeoutError("M168_GPU_BUDGET")
  old=signal.signal(signal.SIGALRM,deadline);signal.alarm(240);actual=[];ids=set();error=None;monitor=server=residency=None
  with (out/"gpu.csv").open("w") as csv,(out/"server.log").open("wb") as log:
   try:
    monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=csv,stderr=subprocess.DEVNULL)
    server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env);rt.health(server,port);residency=rt.analyze_log((out/"server.log").read_text(errors="replace"))
    for x in rows:
     task=x["task"];menu=call(a.node,{"op":"menu","task":task})["menu"]
     visible={"question":task["question"],"language":task["language"],"confirmedRequestIds":[q["id"] for q in task["requests"]],"legalChoices":menu}
     msg=[{"role":"system","content":"Choose exactly one legal read-only action based on the user's question. PROPOSE is a quote preview, not purchase or approval. ASK is only for a missing decision criterion. Select the requested subset, not extra requests; select the focus matching the question. Do not assume quote results. Return the choice code only in the JSON object."},{"role":"user","content":mc.canon(visible)}]
     schema={"type":"object","properties":{"choice":{"enum":[q["choice"] for q in menu]}},"required":["choice"],"additionalProperties":False}
     z=mc.chat(port,msg,64,schema);row={"id":x["id"],"proposalMessages":msg,"proposalReply":z,"modelCalls":1,"nativeCalls":0,"effects":0,"status":"INCOMPLETE"}
     try:reply=parse(mc.unpack(z["response"],64));row["selectionReply"]=reply
     except (ValueError,KeyError,TypeError) as e:row.update(status="PROPOSAL_INVALID",reason=str(e));actual.append(row);mc.atomic(out/"partial.json",actual);continue
     h=call(a.node,{"op":"execute","task":task,"reply":reply,"world":x["world"]});row["execution"]=h;row["effects"]=h["effects"]
     if h["status"]=="ASK":row.update(status="ASK",clarification="Which comparison criterion should be used?" if task["language"]=="en" else "请明确比较标准。");actual.append(row);mc.atomic(out/"partial.json",actual);continue
     if h["status"]!="OBSERVED":row.update(status="NATIVE_REJECT");actual.append(row);mc.atomic(out/"partial.json",actual);continue
     row["nativeCalls"]=h["calls"];mc.require(h["effects"]==0,"EFFECT")
     for v in h["receipts"]:mc.require(v["runId"] not in ids,"RUN_ID");ids.add(v["runId"])
     projection=h["projection"];visible=projection["visible"];qs=[e["requestId"] for e in visible["evidence"]]
     msg=[{"role":"system","content":"Use only the actual read-only quote evidence. For each selected request copy its verified preview status into outcomes; explain the useful next action in the requested language. Eligible preview permits review, not purchase or approval. For a rejected preview revise that request or budget before another preview. No numbers or currency in advice; native ledger supplies amounts."},{"role":"user","content":mc.canon(visible)}]
     schema={"type":"object","properties":{"outcomes":{"type":"array","items":{"type":"object","properties":{"requestId":{"enum":qs},"status":{"enum":["ELIGIBLE_PREVIEW","REJECTED_PREVIEW"]}},"required":["requestId","status"],"additionalProperties":False},"minItems":len(qs),"maxItems":len(qs)},"advice":{"type":"string"}},"required":["outcomes","advice"],"additionalProperties":False}
     z=mc.chat(port,msg,192,schema);row.update(adviceMessages=msg,adviceReply=z,modelCalls=2)
     try:
      draft=parse(mc.unpack(z["response"],192));row["draft"]=draft;screen=call(a.node,{"op":"screen","task":task,"reply":reply,"receipts":h["receipts"],"draft":draft});row.update(screen=screen,status=screen["status"])
     except (ValueError,KeyError,TypeError) as e:row.update(status="ADVICE_INVALID",reason=str(e))
     actual.append(row);mc.atomic(out/"partial.json",actual)
    mc.require(len(actual)==6 and sum(x["modelCalls"] for x in actual)<=12 and len(ids)<=12,"BUDGET")
   except Exception as e:error=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);signal.signal(signal.SIGALRM,old)
    if server is not None:rt.stop(server)
    if monitor is not None:rt.stop(monitor)
  samples=[int(x.strip()) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=rt.headroom(initial,peak);wall=time.monotonic()-start;clean=rt.memory()["usedMiB"]<100
  ok=not error and len(actual)==6 and clean and margin>=1024 and wall<=240
  result={"schema":"dh-m168-actual/v1","status":"ACTUAL_COMPLETE_PENDING_SEMANTIC_REVIEW" if ok else "ACTUAL_NOT_PASS","attempt":1,"gpuWallSeconds":wall,"initial":initial,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"cleanUnload":clean,"residency":residency,**pins,"actualModelCalls":sum(x["modelCalls"] for x in actual),"actualNativeCalls":len(ids),"effects":sum(x["effects"] for x in actual),"rowsSha256":mc.atomic(out/"actual-rows.json",actual),"error":error,"heldout":"NOT_READ","qualification":"NOT_EVALUATED"}
  mc.atomic(out/"receipt.json",result);print(json.dumps(result),flush=True);return 0 if ok else 1
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for x in ("scope","panel","acq","build","tech","out"):p.add_argument("--"+x,type=pathlib.Path,required=True)
 p.add_argument("--node",required=True);raise SystemExit(run(p.parse_args()))
