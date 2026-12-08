"""R5.4 G12-A03 neutral actual runtime only. Bounded single attempt.
Reuses M154 lease/flags/probe design and E28 trace rules. No domain data, no fit.
"""
import contextlib, fcntl, hashlib, json, os, pathlib, re, signal, socket, subprocess, time
import urllib.request

V=pathlib.Path.home()/".cache/domain-harness/v01110"
R=V/"m154-minicpm5-runtime"
MODEL=V/"tm02-dense-acquisition/gemma-4-12b/gemma-4-12b-it-qat-q4_0.gguf"
SERVER=R/"build-sm70/bin/llama-server"
TOOLCHAIN=pathlib.Path.home()/".cache/mt-pruning/r20-r1/conda"
OUT=V/"r54-g12-a03/attempt-02"
MODEL_SHA="93567e57a8fe10b23569b9d9ec38cd005deedf71e29477c421a4b83f418a538b"
MODEL_BYTES=6975879296
TENSOR_BYTES=6960054464
DIR_SHA="5a28aa34ca5fb7e9eefedbbe258614eef08088002f0dc3ddad424e0ad1ce391f"
SERVER_SHA="b01c68df73e1d48b63e8f03c8ce161e47a256fff505ecf68909ba0be91a5f147"
ARCHIVE_SHA="7fdf56c296e71e322b09c77b79f7d6a74ad7ada96ed3785a0f35377b8204916b"
LINK_SHA="e7bd050a6d486f2d325777ba2ce85356fbae6df624dee4f7917b9ea7a1ada75b"
WALL=180
def require(ok,msg):
 if not ok:raise ValueError(msg)
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(8*1024*1024),b""):h.update(b)
 return h.hexdigest()
def save(p,obj):
 tmp=p.with_suffix(p.suffix+".tmp")
 with tmp.open("w") as f:
  json.dump(obj,f,indent=2);f.write("\n");f.flush();os.fsync(f.fileno())
 tmp.replace(p)
def assets():
 require(MODEL.stat().st_size==MODEL_BYTES and sha(MODEL)==MODEL_SHA,"MODEL_PIN")
 require(sha(SERVER)==SERVER_SHA and sha(R/"source.tar.gz")==ARCHIVE_SHA,"RUNTIME_PIN")
 linkage=R/"linkage-01.json";require(sha(linkage)==LINK_SHA,"LINKAGE_PIN")
 l=json.loads(linkage.read_bytes());libs=l["librarySha256"]
 require(len(libs)==22 and l["serverSha256"]==SERVER_SHA,"LINKAGE_RECEIPT")
 env={**os.environ,"LD_LIBRARY_PATH":str(TOOLCHAIN/"lib")+":"+str(TOOLCHAIN/"lib64")}
 paths=set(re.findall(r"=>\s+(/\S+)\s+\(",subprocess.check_output(["ldd",str(SERVER)],env=env,text=True,timeout=20)))
 require(paths==set(libs) and all(sha(pathlib.Path(p))==v for p,v in libs.items()),"LINKAGE_DRIFT")
 return {"modelSha256":MODEL_SHA,"modelBytes":MODEL_BYTES,"directorySha256":DIR_SHA,"directorySource":"E26 actual inventory; whole file rehash matches","serverSha256":SERVER_SHA,"sourceArchiveSha256":ARCHIVE_SHA,"linkageReceiptSha256":LINK_SHA,"libraries":22}
def memory():
 rows=subprocess.check_output(["nvidia-smi","--query-gpu=name,memory.total,memory.used,memory.free","--format=csv,noheader,nounits"],text=True,timeout=10).strip().splitlines()
 require(len(rows)==1,"SINGLE_DEVICE")
 name,total,used,free=[x.strip() for x in rows[0].split(",")]
 require("V100" in name and int(total)==16384,"DEVICE")
 return {"name":name,"totalMiB":int(total),"usedMiB":int(used),"freeMiB":int(free)}
def idle():
 p=subprocess.check_output(["nvidia-smi","--query-compute-apps=pid","--format=csv,noheader,nounits"],text=True,timeout=10)
 m=memory();require(not any(x.strip().isdigit() for x in p.splitlines()) and m["usedMiB"]<100,"GPU_BUSY")
 return m
@contextlib.contextmanager
def lease():
 with contextlib.ExitStack() as s:
  for path in [pathlib.Path.home()/".cache/v100-shared-lease/lease.lock",pathlib.Path.home()/".cache/domain-harness/v100-smoke.lock"]:
   f=s.enter_context(path.open("a"));fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
  yield idle()
def stop(p):
 if p.poll() is None:
  p.terminate()
  try:p.wait(timeout=10)
  except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)
def port():
 with socket.socket() as s:s.bind(("127.0.0.1",0));return s.getsockname()[1]
def args_for(p):
 return [str(SERVER),"-m",str(MODEL),"--host","127.0.0.1","--port",str(p),"--alias","r54-g12","--no-ui",
 "--device","CUDA0","--split-mode","none","--gpu-layers","all","--fit","off","--load-mode","none","--lazy-mode","off",
 "--override-tensor",r"^token_embd\.weight$=CUDA0","--no-host","--ctx-size","4096","--parallel","1","--cache-type-k","f16","--cache-type-v","f16","--flash-attn","off","--no-context-shift","--reasoning","off","--threads","4","--log-verbosity","4"]
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def health(p,prt):
 for _ in range(35):
  require(p.poll() is None,"SERVER_EXIT_BEFORE_HEALTH")
  try:
   with opener.open(f"http://127.0.0.1:{prt}/health",timeout=1) as r:
    if r.status==200 and json.load(r).get("status")=="ok":return
  except (OSError,ValueError):pass
  time.sleep(.5)
 raise TimeoutError("HEALTH")
def audit(log):
 s=log.read_text(errors="replace")
 layers=re.findall(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU",s)
 require(layers and all(x==("49","49") for x in layers),"LAYER_RESIDENCY")
 def buf(kind):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+kind+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 weights,kv,compute=buf("model"),buf("KV"),buf("compute")
 require(weights and all(n=="CUDA0" or v==0 for n,v in weights),"HOST_WEIGHTS")
 require(kv and all(n=="CUDA0" or v==0 for n,v in kv) and any(n=="CUDA0" and v>0 for n,v in kv),"KV_RESIDENCY")
 gpu=sum(v for n,v in weights if n=="CUDA0")
 require(gpu*1048576>=TENSOR_BYTES*.99,"WEIGHT_CENSUS")
 require(any(n=="CUDA0" and v>0 for n,v in compute),"GPU_COMPUTE")
 require(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={"4096"} and set(re.findall(r"llama_context:\s*n_seq_max\s*=\s*(\d+)",s))=={"1"},"CONTEXT")
 swa=re.findall(r"creating\s+(non-SWA|SWA) KV cache, size = (\d+) cells",s)
 require({k for k,v in swa}=={"non-SWA","SWA"},"HYBRID_KV_CENSUS")
 return {"hybridCacheCells":swa,"offloadedLayers":layers,"modelBuffersMiB":weights,"kvBuffersMiB":kv,"computeBuffersMiB":compute,"gpuModelMiB":gpu,"context":4096,"parallel":1}
def probe(i,long):
 prt=port();cmd=args_for(prt);save(OUT/f"args-{i}.json",cmd)
 env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
 env.update(CUDA_VISIBLE_DEVICES="0",PATH=str(TOOLCHAIN/"bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(TOOLCHAIN/"lib")+":"+str(TOOLCHAIN/"lib64"))
 log=OUT/f"server-{i}.log";t=time.monotonic()
 with log.open("wb") as f:
  p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env)
  try:
   health(p,prt);load=time.monotonic()-t
   text="Write a numbered list of twelve ordinary colors, each on its own line."
   if long:text=("A technical capacity check uses repeated neutral sentences with no external actions. "*240)+"\n"+text
   body={"messages":[{"role":"user","content":text}],"temperature":0,"seed":154,"max_tokens":64,"stream":False,"chat_template_kwargs":{"enable_thinking":False}}
   def post(path,obj):
    req=urllib.request.Request(f"http://127.0.0.1:{prt}"+path,data=json.dumps(obj).encode(),headers={"Content-Type":"application/json"})
    with opener.open(req,timeout=15) as res:return json.load(res)
   rendered=post("/apply-template",{"messages":body["messages"],"add_generation_prompt":True,"chat_template_kwargs":{"enable_thinking":False}})["prompt"]
   bare=post("/tokenize",{"content":rendered,"add_special":False,"parse_special":True})["tokens"]
   ids=post("/tokenize",{"content":rendered,"add_special":True,"parse_special":True})["tokens"]
   require(ids==[2]+bare,"GEMMA_NATIVE_BOS_CONTRACT")
   require(0<len(ids)<=4032 and (not long or len(ids)>=2048),"NATIVE_TOKEN_PREFLIGHT")
   save(OUT/f"template-{i}.json",{"rendered":rendered,"tokens":ids,"bareTokens":bare,"specialTokenPolicy":"NATIVE_ADD_SPECIAL_TRUE_EXACT_BOS_2"})
   raw=json.dumps(body,separators=(",",":")).encode()
   req=urllib.request.Request(f"http://127.0.0.1:{prt}/v1/chat/completions",data=raw,headers={"Content-Type":"application/json"})
   st=time.monotonic()
   with opener.open(req,timeout=45) as res:
    response=res.read(2*1024*1024+1);require(len(response)<=2*1024*1024,"RESPONSE_LIMIT")
   wall=time.monotonic()-st;z=json.loads(response);u=z["usage"];a,b=u["prompt_tokens"],u["completion_tokens"]
   save(OUT/f"probe-{i}.json",{"response":z,"requestSha256":hashlib.sha256(raw).hexdigest(),"responseSha256":hashlib.sha256(response).hexdigest(),"seconds":wall})
   require(type(a)==type(b)==int and a==len(ids) and 0<b<=64 and a+b<=4096 and (not long or a>=2048),"TOKEN_BUDGET")
   require(bool(z["choices"][0]["message"]["content"].strip()),"EMPTY_GENERATION")
  finally:stop(p)
 res=audit(log);end=idle()
 return {"index":i,"loadSeconds":load,"usage":u,"generationSeconds":wall,"timings":z.get("timings"),"residency":res,"logSha256":sha(log),"probeSha256":sha(OUT/f"probe-{i}.json"),"postUnload":end}
def main():
 require(not OUT.exists(),"ATTEMPT_ALREADY_EXISTS")
 prior=OUT.parent/"attempt-01"
 require(sha(prior/"technical-receipt.json")=="60f1141fe27c19e9bd0d0c9e5a95b522382d5c233832a5af4d218dbe86607070","PRIOR_RECEIPT")
 require(sha(prior/"probe-1.json")=="cd21d15d7593eb02323676ac1a3cffc7eca3a7e9be89efeeca5ece8f346971e8","PRIOR_PROBE")
 pins=assets()
 with lease() as initial:
  OUT.mkdir(parents=True,exist_ok=False)
  start=time.monotonic();save(OUT/"start.json",{"attempt":2,"attemptWallLimit":WALL,"initial":initial,**pins})
  def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
  signal.signal(signal.SIGALRM,deadline);signal.alarm(WALL)
  probes=[];err=None;csv=OUT/"gpu.csv"
  with csv.open("w") as f:
   mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
   try:
    probes.append(probe(1,False));probes.append(probe(2,True))
   except Exception as e:err=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);stop(mon)
  samples=[int(x) for x in csv.read_text().splitlines() if x.strip().isdigit()]
  peak=max(samples,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]));wall=time.monotonic()-start
  try:final=idle()
  except Exception as e:final=None;err=err or str(e)
  ok=not err and len(probes)==2 and len(samples)>5 and margin>=1024 and wall<=WALL and final is not None
  rec={"schema":"dh-r54-g12-a03/v1","status":"TECH_PASS" if ok else "BLOCKED_ATTEMPT_REVIEW","attempt":2,"gpuWallSeconds":wall,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"gpuCsvSha256":sha(csv),"probes":probes,"error":err,**pins,"business":"NOT_RUN","fit":"NOT_RUN","qualification":"NOT_QUALIFIED","heldout":"NOT_READ"}
  save(OUT/"technical-receipt.json",rec);print(json.dumps(rec),flush=True)
  return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
