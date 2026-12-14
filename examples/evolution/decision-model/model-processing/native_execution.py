"""C01 shared execution interface: exact frozen neutral dispatch, real SM70 backend.
No acquisition/training or business authority. All architecture-specific facts are profile data.
"""
import contextlib, fcntl, hashlib, json, os, pathlib, re, signal, socket, subprocess, sys, time, urllib.request
from m154_runtime import file_sha as sha, lease, idle, headroom, stop, atomic as save
HOME=pathlib.Path.home()
V=HOME/".cache/domain-harness/v01110"
TOOLCHAIN=HOME/".cache/mt-pruning/r20-r1/conda"
HERE=pathlib.Path(__file__).resolve().parent
def require(x,why):
 if not x:raise ValueError(why)
def read(p):return json.loads(p.read_bytes())
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode()
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()
def inside(root,path):
 q=(root/path).resolve();require(q.is_relative_to(root.resolve()),"PATH_ESCAPE");return q
class NoRedirect(urllib.request.HTTPRedirectHandler):
 def redirect_request(self,*a,**k):return None
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
def post(port,path,body):
 raw=canonical(body);q=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=raw,headers={"Content-Type":"application/json"})
 with opener.open(q,timeout=15) as f:
  b=f.read(2*1024*1024+1);require(len(b)<=2*1024*1024,"HTTP_SIZE")
 return json.loads(b)
def audit(s,p,ctx,parallel):
 layers=re.findall(r"offloaded\s+(\d+)/(\d+)\s+layers to GPU",s)
 require(layers and all(x==(str(p["layers"]),str(p["layers"])) for x in layers),"LAYERS")
 def buf(k):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+k+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 weights,kv,compute=buf("model"),buf("KV"),buf("compute")
 require(weights and all(n=="CUDA0" or v==0 for n,v in weights),"HOST_WEIGHTS")
 require(kv and all(n=="CUDA0" or v==0 for n,v in kv) and any(n=="CUDA0" and v>0 for n,v in kv),"KV")
 gpu=sum(v for n,v in weights if n=="CUDA0")
 require(gpu*1048576>=p["tensorBytes"]*.99,"WEIGHT_CENSUS")
 require(any(n=="CUDA0" and v>0 for n,v in compute),"COMPUTE")
 require(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={str(ctx)} and set(re.findall(r"llama_context:\s*n_seq_max\s*=\s*(\d+)",s))=={str(parallel)},"CONTEXT")
 hybrid=re.findall(r"creating\s+(non-SWA|SWA) KV cache, size = (\d+) cells",s)
 if p["hybridKV"]:require({k for k,v in hybrid}=={"non-SWA","SWA"},"HYBRID_KV")
 return {"layers":layers,"modelMiB":gpu,"kv":kv,"compute":compute,"hybridKV":hybrid}
class Registry:
 def __init__(self,cfg,portfolio):
  require(cfg["schema"]=="dh-native-execution-profiles/v1","CONFIG")
  self.runtime=cfg["runtime"];self.profiles={}
  old={p["id"]:p for p in portfolio["profiles"]}
  for p in cfg["profiles"]:
   require(p["id"] not in self.profiles and p["id"] in old and p["identity"]==old[p["id"]]["identity"] and p["backend"]=="llama-server-sm70/v1" and p["qualification"]=="NOT_QUALIFIED","PROFILE")
   require(p["layers"]>0 and p["tensorBytes"]>0 and p["bos"]>=0 and type(p["autoBos"]) is bool,"GEOMETRY")
   self.profiles[p["id"]]=p
 def resolve(self,id):
  require(id in self.profiles,"UNKNOWN_MODEL");return self.profiles[id]
def admit(d,reg,cfg,portfolio):
 require(d["schema"]=="dh-r54-e61-correction/v1" and d["status"]=="CONTROLLER_CURRENT_BOUNDED_TECHNICAL_DISPATCH" and d["mode"]=="NEUTRAL_INTERFACE_ONLY","DISPATCH")
 require(d["configSHA256"]==digest(cfg) and d["portfolioSHA256"]==digest(portfolio),"DISPATCH_PIN")
 require(len(d["modelIds"])==len(set(d["modelIds"])) and d["modelIds"] and all(reg.resolve(i) for i in d["modelIds"]),"MODELS")
 b=d["budget"];require(b=={"gpuAttempts":1,"gpuWallSeconds":120,"serverLoads":len(d["modelIds"]),"generationCalls":len(d["modelIds"]),"maxTokensPerCall":64,"newFitUpdates":0,"downloadBytes":0,"builds":0},"BUDGET")
 require(d["request"]=={"messages":[{"role":"user","content":"Return a JSON object with one field named status and value ready. Do not add explanation."}],"temperature":0,"seed":154,"max_tokens":64,"stream":False,"chat_template_kwargs":{"enable_thinking":False}},"NEUTRAL_REQUEST")
 return b
def verify(reg,ids):
 r=inside(V,reg.runtime["relativeDir"]);server=inside(r,reg.runtime["server"]);link=r/"linkage-01.json";build=r/"build-01.json"
 require(sha(r/"source.tar.gz")==reg.runtime["archiveSHA256"] and sha(build)==reg.runtime["buildSHA256"],"BUILD_PIN")
 l=read(link);b=read(build);env={**os.environ,"LD_LIBRARY_PATH":str(TOOLCHAIN/"lib")+":"+str(TOOLCHAIN/"lib64")}
 actual=subprocess.check_output(["ldd",str(server)],env=env,text=True,timeout=20);libs=l["librarySha256"]
 require("not found" not in actual and len(libs)==reg.runtime["libraries"] and set(re.findall(r"=>\s+(/\S+)\s+\(",actual))==set(libs) and all(sha(pathlib.Path(k))==v for k,v in libs.items()),"LINKAGE")
 result={}
 for id in ids:
  p=reg.resolve(id);i=p["identity"];m=inside(V,p["path"])
  require(m.stat().st_size==i["bytes"] and sha(m)==i["modelSHA256"],"MODEL_PIN:"+id)
  require(sha(server)==i["serverSHA256"] and sha(link)==i["linkageReceiptSHA256"] and b["sourceCommit"]==i["runtimeCommit"] and l["serverSha256"]==i["serverSHA256"],"RUNTIME_PIN")
  result[id]={"model":str(m),"server":str(server),"identity":i}
 return result
def health(proc,port):
 for _ in range(35):
  require(proc.poll() is None,"SERVER_EXIT")
  try:
   with opener.open(f"http://127.0.0.1:{port}/health",timeout=1) as f:
    if json.load(f).get("status")=="ok":return
  except (OSError,ValueError):pass
  time.sleep(.5)
 raise TimeoutError("HEALTH")
def token_contract(auto,bare,bos,auto_bos):
 require(isinstance(auto,list) and isinstance(bare,list) and all(type(x) is int for x in auto+bare) and type(auto_bos) is bool and auto==( [bos]+bare if auto_bos else bare ) and auto[0]==bos and auto.count(bos)==1,"BOS")
def validate_response(z,ids,budget,ctx):
 u=z["usage"];a,b=u["prompt_tokens"],u["completion_tokens"]
 require(type(a)==type(b)==int and a==len(ids) and 0<b<=budget and a+b<=ctx,"TOKENS")
 ch=z["choices"];require(len(ch)==1 and isinstance(ch[0]["message"]["content"],str) and ch[0]["message"]["content"].strip(),"CONTENT")
 return u,ch[0]["message"]["content"]
class NativeSession:
 def __init__(self,p,asset,runtime,out,request):
  self.p=p;self.asset=asset;self.r=runtime;self.out=out;self.request=request;self.calls=0
 def execute(self):
  with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
  cmd=[self.asset["server"],"-m",self.asset["model"],"--host","127.0.0.1","--port",str(port),"--alias",self.p["id"],"--no-ui","--device","CUDA0","--split-mode","none","--gpu-layers","all","--fit","off","--load-mode","none","--lazy-mode","off","--override-tensor",r"^token_embd\.weight$=CUDA0","--no-host","--ctx-size",str(self.r["context"]),"--parallel",str(self.r["parallel"]),"--cache-type-k","f16","--cache-type-v","f16","--flash-attn","off","--no-context-shift","--reasoning","off","--threads","4","--log-verbosity","4"]
  self.out.mkdir();save(self.out/"args.json",cmd);save(self.out/"request.json",self.request)
  env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")};env.update(CUDA_VISIBLE_DEVICES="0",LD_LIBRARY_PATH=str(TOOLCHAIN/"lib")+":"+str(TOOLCHAIN/"lib64"))
  start=time.monotonic();log=self.out/"server.log"
  with log.open("wb") as f:
   proc=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env)
   try:
    health(proc,port);load=time.monotonic()-start
    rendered=post(port,"/apply-template",{"messages":self.request["messages"],"add_generation_prompt":True,"chat_template_kwargs":self.request["chat_template_kwargs"]})["prompt"]
    bare=post(port,"/tokenize",{"content":rendered,"add_special":False,"parse_special":True})["tokens"]
    auto=post(port,"/tokenize",{"content":rendered,"add_special":True,"parse_special":True})["tokens"]
    save(self.out/"template.json",{"rendered":rendered,"bare":bare,"auto":auto});token_contract(auto,bare,self.p["bos"],self.p["autoBos"])
    current=log.read_text(errors="replace");require(set(re.findall(r"tokenizer\.ggml\.add_bos_token\s+bool\s*=\s*(true|false)",current))=={str(self.p["autoBos"]).lower()},"BOS_METADATA")
    require(len(auto)+self.request["max_tokens"]<=self.r["context"],"CONTEXT_BUDGET")
    require(self.calls==0,"CALL_BUDGET");self.calls+=1;st=time.monotonic();z=post(port,"/v1/chat/completions",self.request);wall=time.monotonic()-st
    save(self.out/"response.json",z);u,content=validate_response(z,auto,self.request["max_tokens"],self.r["context"])
   finally:stop(proc)
  a=audit(log.read_text(errors="replace"),self.p,self.r["context"],self.r["parallel"]);end=idle()
  try:json_shape=json.loads(content)=={"status":"ready"}
  except ValueError:json_shape=False
  return {"modelId":self.p["id"],"identity":self.p["identity"],"status":"ACTUAL_NATIVE_CALL_PASS","calls":self.calls,"usage":u,"content":content,"neutralJSONShape":json_shape,"quality":"NOT_ASSESSED","loadSeconds":load,"generationSeconds":wall,"residency":a,"postUnload":end}
def main():
 cfg=read(HERE/"native-execution-profiles.json");portfolio=read(HERE/"model-profiles.json");d=read(HERE/"execution-correction-dispatch.json");reg=Registry(cfg,portfolio);b=admit(d,reg,cfg,portfolio)
 out=V/"r54-e61-common-execution-correction";require(not out.exists(),"ATTEMPT_EXISTS");out.mkdir();save(out/"dispatch.json",d)
 rows=[];err=None;assets={};consumed=0;wall=0;peak=None;margin=None;final=None;initial=None;session=None
 try:
  assets=verify(reg,d["modelIds"]);save(out/"verified-assets.json",assets)
  with lease() as initial:
   consumed=1;start=time.monotonic();save(out/"start.json",initial)
   def deadline(*_):raise TimeoutError("GPU_WALL")
   signal.signal(signal.SIGALRM,deadline);signal.alarm(b["gpuWallSeconds"])
   with (out/"gpu.csv").open("w") as f:
    mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
    try:
     for id in d["modelIds"]:
      session=NativeSession(reg.resolve(id),assets[id],reg.runtime,out/id,d["request"]);rows.append(session.execute());session=None
    except Exception as e:err=type(e).__name__+": "+str(e)
    finally:signal.alarm(0);stop(mon)
   wall=time.monotonic()-start;samples=[int(x) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=0);margin=headroom(initial,peak);final=idle()
   require(len(samples)>5 and margin>=1024 and wall<=b["gpuWallSeconds"],"RESOURCE_GATE")
 except Exception as e:err=err or type(e).__name__+": "+str(e)
 after={}
 if consumed:
  for id,a in assets.items():
   after[id]=sha(pathlib.Path(a["model"]))
   if after[id]!=a["identity"]["modelSHA256"]:err="BASE_DRIFT:"+id
 files={str(p.relative_to(out)):sha(p) for p in out.rglob("*") if p.is_file()}
 ok=not err and len(rows)==len(d["modelIds"]) and consumed==1 and final is not None
 receipt={"status":"PASS_SCOPED_ACTUAL_COMMON_NATIVE_EXECUTION" if ok else "BLOCKED_ATTEMPT_REVIEW","error":err,"rows":rows,"gpuAttemptsConsumed":consumed,"actualCalls":sum(x["calls"] for x in rows)+(session.calls if session else 0),"gpuWallSeconds":wall,"peakMiB":peak,"headroomMiB":margin,"initial":initial,"final":final,"baseAfter":after,"files":files,"fitUpdates":0,"business":"NOT_RUN","heldout":"NOT_READ","qualification":"NOT_QUALIFIED"}
 save(out/"receipt.json",receipt);print(json.dumps(receipt),flush=True);return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
