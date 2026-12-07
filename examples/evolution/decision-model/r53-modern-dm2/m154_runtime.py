"""Bounded MC01 single-V100 technical validation. Run only after complete artifact/build receipts."""
import argparse, contextlib, fcntl, hashlib, json, os, pathlib, re, signal, socket, subprocess, time
import urllib.request
from m154_mc03 import MODEL_SHA, UPSTREAM, atomic, chat, require
V=pathlib.Path.home()/".cache/domain-harness/v01110"
M=V/"m153-minicpm5-q4"
R=V/"m154-minicpm5-runtime"
MODEL=M/"MiniCPM5-15B-A2.5B-Q4_K_M.gguf"
SERVER=R/"build-sm70/bin/llama-server"
TOOLCHAIN=pathlib.Path.home()/".cache/mt-pruning/r20-r1/conda"
MODEL_BYTES=9115883936
TENSOR_BYTES=MODEL_BYTES-5150240
ARCHIVE_SHA="7fdf56c296e71e322b09c77b79f7d6a74ad7ada96ed3785a0f35377b8204916b"
def file_sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(8*1024*1024),b""):h.update(b)
 return h.hexdigest()
def read(p):return json.loads(p.read_bytes())
def verified_assets(acq,build):
 a,b=read(acq),read(build)
 require(a.get("status")=="FULL_WEIGHT_SHA_VERIFIED" and a.get("fullWeightVerified") is True and a.get("expectedSha256")==MODEL_SHA,"FULL_WEIGHT_RECEIPT")
 require(a.get("persistedBytes")==MODEL_BYTES and a.get("prefixSha256")==MODEL_SHA,"WEIGHT_RECEIPT_PARITY")
 require(a.get("cumulativeDownloadBytes",0)<=20000000000 and a.get("downloadAttemptsConsumed",0)<=3 and a.get("cumulativeDownloadWallSeconds",0)<=7200,"DOWNLOAD_BUDGET")
 require(MODEL.stat().st_size==MODEL_BYTES and file_sha(MODEL)==MODEL_SHA,"MODEL_PIN")
 require(b.get("status")=="BUILD_PASS_STATIC_ONLY" and b.get("exitCode")==0 and b.get("sourceCommit")==UPSTREAM and b.get("arch")=="70","BUILD_RECEIPT")
 require(b.get("sourceArchiveSha256")==ARCHIVE_SHA and file_sha(R/"source.tar.gz")==ARCHIVE_SHA,"SOURCE_PIN")
 binary_sha=file_sha(SERVER);require(binary_sha==b["artifacts"]["build-sm70/bin/llama-server"],"BINARY_PIN")
 linkage=R/"linkage-01.json";l=read(linkage)
 require(file_sha(linkage)=="e7bd050a6d486f2d325777ba2ce85356fbae6df624dee4f7917b9ea7a1ada75b","LINKAGE_RECEIPT_PIN")
 require(l["status"]=="STATIC_RUNTIME_PRECHECK_PASS" and l["serverSha256"]==binary_sha and l["buildReceiptSha256"]==file_sha(build),"LINKAGE_BUILD_PIN")
 libs=l["librarySha256"];require(len(libs)==22,"LINKAGE_COUNT")
 env={**os.environ,"LD_LIBRARY_PATH":str(TOOLCHAIN/"lib")+":"+str(TOOLCHAIN/"lib64")}
 actual=subprocess.check_output(["ldd",str(SERVER)],env=env,text=True,timeout=30)
 paths=set(re.findall(r"=>\s+(/\S+)\s+\(",actual));require("not found" not in actual and paths==set(libs),"LINKAGE_PATH_DRIFT")
 require(all(file_sha(pathlib.Path(path))==expected for path,expected in libs.items()),"LINKAGE_CONTENT_DRIFT")
 return {"modelSha256":MODEL_SHA,"runtimeCommit":UPSTREAM,"serverSha256":binary_sha,"sourceArchiveSha256":ARCHIVE_SHA,"acquisitionReceiptSha256":file_sha(acq),"buildReceiptSha256":file_sha(build),"linkageReceiptSha256":file_sha(linkage)}
def args_for(port):
 return [str(SERVER),"-m",str(MODEL),"--host","127.0.0.1","--port",str(port),"--alias","m154-minicpm5-q4","--no-ui",
  "--device","CUDA0","--split-mode","none","--gpu-layers","all","--fit","off","--load-mode","none","--lazy-mode","off",
  "--override-tensor",r"^token_embd\.weight$=CUDA0","--no-host","--ctx-size","4096","--parallel","1",
  "--cache-type-k","f16","--cache-type-v","f16","--flash-attn","off","--no-context-shift","--reasoning","off","--threads","4","--log-verbosity","4"]
def analyze_log(s):
 layers=re.findall(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU",s)
 weights=[(name,float(size)) for name,size in re.findall(r"(\S+)\s+model buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 kv=[(name,float(size)) for name,size in re.findall(r"(\S+)\s+KV buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 gpu=sum(size for name,size in weights if name=="CUDA0")
 bad=[(name,size) for name,size in weights if name!="CUDA0" and size>0]
 kv_bad=[(name,size) for name,size in kv if name!="CUDA0" and size>0]
 # No host model-weight buffers, full layers, and GPU allocation census consistent with real GGUF bytes.
 require(layers and all(x==("29","29") for x in layers),"NOT_ALL_MODEL_LAYERS_GPU")
 require(weights and not bad and gpu*1048576>=TENSOR_BYTES*.99,"MODEL_WEIGHT_RESIDENCY")
 require(kv and not kv_bad and any(name=="CUDA0" and size>0 for name,size in kv),"KV_RESIDENCY")
 return {"offloadedLayers":layers,"modelBuffersMiB":weights,"kvBuffersMiB":kv,"gpuModelMiB":gpu,"fullGpuWeights":True}
def memory():
 s=subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total,memory.used,memory.free","--format=csv,noheader,nounits"],text=True,timeout=10).strip().splitlines()
 require(len(s)==1,"SINGLE_DEVICE")
 name,total,used,free=[x.strip() for x in s[0].split(",")]
 require("V100" in name,"V100_REQUIRED")
 return {"name":name,"totalMiB":int(total),"usedMiB":int(used),"freeMiB":int(free)}
def headroom(initial,peak):
 # Respect driver-reserved capacity and actual pre-load available memory.
 return min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]))
def idle():
 p=subprocess.check_output(["nvidia-smi","--query-compute-apps=pid","--format=csv,noheader,nounits"],text=True,timeout=10)
 require(not any(x.strip().isdigit() for x in p.splitlines()),"GPU_BUSY")
 m=memory();require(m["usedMiB"]<100,"GPU_BUSY_MEMORY");return m
@contextlib.contextmanager
def lease():
 with contextlib.ExitStack() as s:
  for path in [pathlib.Path.home()/".cache/v100-shared-lease/lease.lock",pathlib.Path.home()/".cache/domain-harness/v100-smoke.lock"]:
   f=s.enter_context(path.open("a"));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  yield idle()
def stop(p):
 if p.poll() is None:
  p.terminate()
  try:p.wait(timeout=15)
  except subprocess.TimeoutExpired:p.kill();p.wait(timeout=10)
def port():
 with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
def health(p,portnum):
 op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 for _ in range(180):
  require(p.poll() is None,"SERVER_EXIT_BEFORE_HEALTH")
  try:
   with op.open("http://127.0.0.1:"+str(portnum)+"/health",timeout=2) as r:
    if r.status==200 and json.load(r).get("status")=="ok":return
  except (OSError,ValueError):pass
  time.sleep(1)
 raise TimeoutError("SERVER_HEALTH_TIMEOUT")
def run_probe(out,index,long):
 prt=port();cmd=args_for(prt);atomic(out/f"args-{index}.json",cmd)
 env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
 env["CUDA_VISIBLE_DEVICES"]="0";env["PATH"]=str(TOOLCHAIN/"bin")+":"+env["PATH"]
 env["LD_LIBRARY_PATH"]=str(TOOLCHAIN/"lib")+":"+str(TOOLCHAIN/"lib64")
 log=out/f"server-{index}.log";begin=time.monotonic()
 with log.open("wb") as f:
  p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env)
  try:
   health(p,prt);load_seconds=time.monotonic()-begin
   # Technical input only, no panel data or semantic evaluation.
   text="Return a short response confirming this technical text-generation test."
   if long:text=("A technical capacity check uses repeated neutral sentences with no external actions. "*190)+"\n"+text
   z=chat(prt,[{"role":"user","content":text}],64)
   ch=z["response"]["choices"][0];u=z["response"]["usage"]
   require(isinstance(ch["message"]["content"],str) and bool(ch["message"]["content"].strip()),"EMPTY_GENERATION")
   require(type(u["prompt_tokens"]) is int and type(u["completion_tokens"]) is int and 0<u["completion_tokens"]<=64 and u["prompt_tokens"]+u["completion_tokens"]<=4096,"PROBE_TOKEN_BUDGET")
   if long:require(u["prompt_tokens"]>=2048,"LONG_PROBE_NOT_REPRESENTATIVE")
   atomic(out/f"probe-{index}.json",z)
  finally:stop(p)
 data=analyze_log(log.read_text(errors="replace"))
 return {"index":index,"loadSeconds":load_seconds,"usage":u,"generationSeconds":z["seconds"],"timings":z["response"].get("timings"),"logSha256":file_sha(log),"probeSha256":file_sha(out/f"probe-{index}.json"),"residency":data}
def validate(acq,build,out,attempt,remaining_seconds):
 require(attempt in (1,2,3) and 0<remaining_seconds<=3600,"GPU_BUDGET")
 pins=verified_assets(acq,build) # hash before obtaining GPU lease
 with lease() as initial:
  out.mkdir(parents=True,exist_ok=False);start=time.monotonic();atomic(out/"start.json",{"attempt":attempt,"remainingGPUSeconds":remaining_seconds,"initial":initial,**pins})
  def deadline(*a):raise TimeoutError("GPU_WALL_BUDGET")
  old=signal.signal(signal.SIGALRM,deadline);signal.alarm(remaining_seconds)
  probes=[];error=None;csv=out/"gpu.csv"
  with csv.open("w") as f:
   monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
   try:
    probes.append(run_probe(out,1,False));require(memory()["usedMiB"]<100,"UNLOAD_NOT_CLEAN")
    probes.append(run_probe(out,2,True))
   except Exception as e:error=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);signal.signal(signal.SIGALRM,old);stop(monitor)
  samples=[int(x.strip()) for x in csv.read_text().splitlines() if x.strip().isdigit()]
  peak=max(samples,default=initial["usedMiB"]);margin=headroom(initial,peak);wall=time.monotonic()-start
  passed=not error and len(probes)==2 and len(samples)>5 and margin>=1024 and wall<=remaining_seconds and memory()["usedMiB"]<100
  rec={**pins,"schema":"dh-m154-mc01-technical/v1","status":"TECH_PASS" if passed else "TECH_NOT_PASS_REVIEW_BUDGET","attempt":attempt,"gpuWallSeconds":wall,"initial":initial,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"gpuCsvSha256":file_sha(csv),"context":4096,"parallel":1,"fullGpuWeights":passed and all(x["residency"]["fullGpuWeights"] for x in probes),"reloadPass":len(probes)==2,"probes":probes,"error":error,"qualification":"NOT_EVALUATED","businessEvaluation":"NOT_RUN"}
  atomic(out/"technical-receipt.json",rec);print(json.dumps(rec),flush=True)
  return 0 if passed else 1
if __name__=="__main__":
 a=argparse.ArgumentParser();a.add_argument("--acquisition-receipt",type=pathlib.Path,required=True);a.add_argument("--build-receipt",type=pathlib.Path,required=True);a.add_argument("--out",type=pathlib.Path,required=True);a.add_argument("--attempt",type=int,required=True);a.add_argument("--remaining-gpu-seconds",type=int,required=True);x=a.parse_args()
 raise SystemExit(validate(x.acquisition_receipt,x.build_receipt,x.out,x.attempt,x.remaining_gpu_seconds))
