"""Managed MC03 launch under the same exact MC01 runtime and cumulative lease budget."""
import argparse,json,pathlib,os,signal,subprocess,time,math
import m154_runtime as rt
import m154_mc03 as mc
def budget(prior,attempt,remaining):
 # prior is a contiguous list of durable terminal GPU receipts, not caller-estimated time.
 mc.require(type(attempt) is int and 1<=attempt<=3 and len(prior)==attempt-1,"ATTEMPT_SEQUENCE")
 used=0.
 for i,x in enumerate(prior,1):
  w=x.get("gpuWallSeconds")
  mc.require(x.get("attempt")==i and type(w) in (int,float) and math.isfinite(w) and w>0,"PRIOR_RECEIPT")
  used+=w
 mc.require(type(remaining) is int and 0<remaining<=3600-used,"CUMULATIVE_GPU_BUDGET")
 return used
def admit(tech,pins,prior,attempt,remaining):
 used=budget(prior,attempt,remaining)
 mc.require(prior and prior[-1]==tech,"LATEST_TECH_REQUIRED")
 mc.require(tech.get("schema")=="dh-m154-mc01-technical/v1" and tech.get("status")=="TECH_PASS","ACTUAL_TECH_PASS_REQUIRED")
 for k,v in pins.items():mc.require(tech.get(k)==v,"EXACT_TECH_PIN:"+k)
 mc.require(tech.get("fullGpuWeights") is True and tech.get("reloadPass") is True and tech.get("context")==4096 and tech.get("parallel")==1 and tech.get("headroomMiB",0)>=1024,"TECH_RESOURCE_GATE")
 return used
def run(acq,build,prior_paths,node,panel,out,attempt,remaining):
 pins=rt.verified_assets(acq,build);prior=[rt.read(p) for p in prior_paths]
 mc.require(bool(prior),"TECH_REQUIRED")
 tech=prior[-1];used=admit(tech,pins,prior,attempt,remaining);mc.read_panel(panel)
 with rt.lease() as initial:
  out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
  mc.atomic(out/"start.json",{"attempt":attempt,"priorGpuWallSeconds":used,"priorReceiptSha256":[rt.file_sha(p) for p in prior_paths],"remainingGPUSeconds":remaining,"initial":initial,**pins})
  prt=rt.port();cmd=rt.args_for(prt);mc.atomic(out/"args.json",cmd)
  env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
  env.update(CUDA_VISIBLE_DEVICES="0",PATH=str(rt.TOOLCHAIN/"bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
  def deadline(*a):raise TimeoutError("MC03_GPU_WALL_BUDGET")
  old=signal.signal(signal.SIGALRM,deadline);signal.alarm(remaining)
  error=rec=residency=None
  with (out/"gpu.csv").open("w") as csv,(out/"server.log").open("wb") as log:
   monitor=server=None
   try:
    monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=csv,stderr=subprocess.DEVNULL)
    server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env)
    rt.health(server,prt);residency=rt.analyze_log((out/"server.log").read_text(errors="replace"))
    mc.require(rt.memory()["freeMiB"]>=1024,"HEADROOM_BEFORE_EVAL")
    rec=mc.evaluate(prt,node,panel,out/"dev",tech)
   except Exception as e:error=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);signal.signal(signal.SIGALRM,old)
    if server is not None:rt.stop(server)
    if monitor is not None:rt.stop(monitor)
  samples=[int(x.strip()) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()]
  peak=max(samples,default=initial["usedMiB"]);headroom=rt.headroom(initial,peak);clean=rt.memory()["usedMiB"]<100;wall=time.monotonic()-start
  ok=not error and rec is not None and rec["cases"]==16 and rec["modelCalls"]<=24 and rec["actualNativeCalls"]<=32 and rec["effects"]==0 and len(samples)>5 and headroom>=1024 and clean and used+wall<=3600
  result={"schema":"dh-m155-mc03-run/v1","status":"ACTUAL_DEV_COMPLETE_PENDING_SEMANTIC_REVIEW" if ok else "BLOCKED_OR_RESOURCE_FAIL_NO_QUALITY_CREDIT","attempt":attempt,"gpuWallSeconds":wall,"cumulativeGpuWallSeconds":used+wall,"priorReceiptSha256":[rt.file_sha(p) for p in prior_paths],**pins,"initial":initial,"peakMiB":peak,"headroomMiB":headroom,"gpuSamples":len(samples),"gpuCsvSha256":rt.file_sha(out/"gpu.csv"),"serverLogSha256":rt.file_sha(out/"server.log"),"residency":residency,"cleanUnload":clean,"evaluation":rec,"error":error,"heldout":"NOT_READ","qualification":"NOT_EVALUATED"}
  mc.atomic(out/"mc03-run-receipt.json",result);print(json.dumps(result),flush=True);return 0 if ok else 1
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for a in ("acquisition-receipt","build-receipt","panel","out"):p.add_argument("--"+a,type=pathlib.Path,required=True)
 p.add_argument("--prior-receipt",type=pathlib.Path,action="append",required=True);p.add_argument("--node",required=True);p.add_argument("--attempt",type=int,required=True);p.add_argument("--remaining-gpu-seconds",type=int,required=True);a=p.parse_args()
 raise SystemExit(run(a.acquisition_receipt,a.build_receipt,a.prior_receipt,a.node,a.panel,a.out,a.attempt,a.remaining_gpu_seconds))
