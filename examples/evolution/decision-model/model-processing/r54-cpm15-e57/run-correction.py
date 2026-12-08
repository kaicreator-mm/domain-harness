"""E57 targeted CPM15 A04/A06/A08 closure: no new fit or generation.
Use exact historical M158 performance and M165 fitted/native reload, E52 compiler.
Actual server template/token parity and M165 adapter scale-zero capture only.
"""
import os, pathlib, json, subprocess, signal, time, hashlib, urllib.request, re
import m154_runtime as rt
from r54_neutral_compile import ROWS
V=rt.V
PREV=V/"r54-cpm15-e57"/"attempt-01"
OUT=V/"r54-cpm15-e57"/"attempt-02"
OLD=V/"m165-head/attempt-1"
VOC=V/"r54-cpm15-vocab/attempt-01"
S=rt.R/"llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1"
HERE=pathlib.Path(__file__).resolve().parent
sha=rt.file_sha
require=rt.require
def read(p):return json.loads(p.read_bytes())
def save(p,x):rt.atomic(p,x)
def env():
 e={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
 e.update(CUDA_VISIBLE_DEVICES="0",LD_LIBRARY_PATH=str(rt.SERVER.parent)+":"+str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
 return e
def request(port,path,body):
 b=json.dumps(body,separators=(",",":")).encode()
 q=urllib.request.Request("http://127.0.0.1:"+str(port)+path,data=b,headers={"Content-Type":"application/json"})
 op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 with op.open(q,timeout=15) as f:
  z=f.read(2*1024*1024+1);require(len(z)<=2*1024*1024,"HTTP_SIZE")
 return json.loads(z)
def render(port,msg,gen):
 return request(port,"/apply-template",{"messages":msg,"add_generation_prompt":gen,"chat_template_kwargs":{"enable_thinking":False}})["prompt"]
def tokens(port,p,auto):
 return request(port,"/tokenize",{"content":p,"add_special":auto,"parse_special":True})["tokens"]
def verify():
 p=rt.verified_assets(rt.M/"acquire-03.json",rt.R/"build-01.json")
 require(p["serverSha256"]=="b01c68df73e1d48b63e8f03c8ce161e47a256fff505ecf68909ba0be91a5f147","SERVER")
 require(p["acquisitionReceiptSha256"]=="fb2dfa981908f050d619827871066b62b00251055e4c3d76e3bb9ddc1e758d47" and p["buildReceiptSha256"]=="e247cb93b0f2f2cbea90c667a67dcfa176e252998687e4de5937ee4131cf150b","RECEIPTS")
 prior=read(HERE/"m165-terminal.json")["execution"]["receipt"]
 require(prior["status"]=="TECH_PASS" and all(sha(OLD/k)==v for k,v in prior["artifactSha256"].items()),"M165_ARTIFACTS")
 require(sha(VOC/"receipt.json")=="4e9efe1d04c4e1c0940a2898996c2e2f877cd12156998dd9f315399bec068088","E52_RECEIPT")
 v=read(VOC/"receipt.json");require(all(sha(VOC/k)==x for k,x in v["files"].items()),"E52_ARTIFACTS")
 h=read(HERE/"m158-attempt2-technical-receipt.json");require(h["status"]=="TECH_PASS" and all(h[k]==p[k] for k in p),"M158_PINS")
 require(sha(S/"src/models/minicpm5-moe.cpp")=="bd38e09c10863307ba4cc4a2daee5e85eaab7df56ee0c517d469f8c1b2a3ca58","MODEL_SOURCE")
 return p,prior,h,v
def server(h,v):
 port=rt.port();cmd=rt.args_for(port)+["--no-prefill-assistant"];save(OUT/"server-args.json",cmd)
 old=read(VOC/"native-tokens.json");observed=[];perf=[]
 with (OUT/"server.log").open("wb") as log:
  p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env())
  try:
   rt.health(p,port)
   for row in ROWS:
    rid=row["id"];msg=[{"role":"user","content":row["user"]}]
    prompt=render(port,msg,True);hist=render(port,msg+[{"role":"assistant","content":row["answer"]}],False)
    expectedPrompt=(VOC/(rid+".prompt")).read_text();expectedHistory=(VOC/(rid+".history")).read_text()
    save(OUT/(rid+".raw-render.json"),{"prompt":prompt,"history":hist,"explicitPrompt":expectedPrompt,"explicitHistory":expectedHistory})
    require(expectedPrompt.startswith("<s>") and expectedHistory.startswith("<s>"),"EXPLICIT_BOS")
    require(prompt==expectedPrompt[3:] and hist==expectedHistory[3:],"BOS_ONLY_BYTE_DIFFERENCE:"+rid)
    pt,ft,ht=tokens(port,prompt,True),tokens(port,hist[:-1],True),tokens(port,hist,True)
    bareP,bareF,bareH=tokens(port,prompt,False),tokens(port,hist[:-1],False),tokens(port,hist,False)
    save(OUT/(rid+".raw-tokens.json"),{"autoPrompt":pt,"autoFull":ft,"autoHistory":ht,"barePrompt":bareP,"bareFull":bareF,"bareHistory":bareH})
    require(pt==old[rid]["prompt"] and ft==old[rid]["full"] and ht==ft+[220] and ft[-1]==130073,"HTTP_CPP_TOKEN_PARITY:"+rid)
    require(pt==[0]+bareP and ft==[0]+bareF and ht==[0]+bareH and pt.count(0)==1 and ft.count(0)==1,"AUTO_BOS_EXACT:"+rid)
    observed.append({"id":rid,"prompt":pt,"full":ft,"history":ht,"barePrompt":bareP,"bareFull":bareF,"bareHistory":bareH})
   text="Return a short response confirming this technical text-generation test."
   for i,q in enumerate([text,("A technical capacity check uses repeated neutral sentences with no external actions. "*190)+"\n"+text]):
    prompt=render(port,[{"role":"user","content":q}],True);t=tokens(port,prompt,True)
    save(OUT/("perf-"+str(i)+".raw.json"),{"prompt":prompt,"tokens":t})
    require(len(t)==h["probes"][i]["usage"]["prompt_tokens"],"HISTORICAL_PERF_TOKEN_COUNT")
    perf.append({"promptTokens":len(t),"templateSHA256":hashlib.sha256(prompt.encode()).hexdigest(),"historicalTimings":h["probes"][i]["timings"],"historicalGenerationSeconds":h["probes"][i]["generationSeconds"]})
  finally:rt.stop(p)
 rt.idle();save(OUT/"server-parity.json",observed);save(OUT/"historical-perf-join.json",perf)
 return {"rows":len(observed),"byteAndTokenParity":True,"nativeEOG":130073,"perf":perf,"residency":rt.analyze_log((OUT/"server.log").read_text(errors="replace"))}
def zero(prior):
 cmd=[str(PREV/"probe"),str(rt.MODEL),str(HERE/"m165-head-technical.tsv"),str(OUT/"zero.bin"),str(OUT/"zero.tsv"),str(OLD/"adapter.gguf")];save(OUT/"zero-args.json",cmd)
 with (OUT/"zero.log").open("wb") as log:
  p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env())
  try:require(p.wait(timeout=45)==0,"ZERO_CAPTURE")
  finally:rt.stop(p)
 rt.idle()
 res=rt.analyze_log((OUT/"zero.log").read_text(errors="replace"))
 base=sha(OLD/"base.bin");z=sha(OUT/"zero.bin");meta=sha(OUT/"zero.tsv")
 require(z==base and meta==sha(OLD/"base.tsv"),"ZERO_SCALE_EXACT")
 require(sha(OLD/"adapter.gguf")==prior["artifactSha256"]["adapter.gguf"],"ADAPTER_DRIFT")
 return {"rows":6,"scale":0,"zeroExact":True,"baseSHA256":base,"zeroSHA256":z,"metaSHA256":meta,"adapterSHA256":sha(OLD/"adapter.gguf"),"historicalFit":prior["fit"],"historicalScaleOne":prior["reload"],"residency":res}
def main():
 require(not OUT.exists(),"ATTEMPT_ALREADY_EXISTS")
 pins,prior,h,v=verify()
 OUT.mkdir(parents=True,exist_ok=False)
 p=read(PREV/"receipt.json")
 require(sha(PREV/"receipt.json")=="4a4dcdbd39fc0809a3b0a0b5082f69f155df57d91f37e413dc5aec7675e1b7ee" and p["error"]=="ValueError: TEMPLATE_BYTE_PARITY:T01","PRIOR")
 require(all(sha(PREV/k)==v for k,v in p["files"].items()) and sha(PREV/"probe")=="db62de64124242d9835c383f0890c60629dd9babb7ab9b732dcf982a726608e4","REUSE_PROBE")
 require(sha(S/"common/chat.cpp")=="d48cb80799e544df95bdb7465e19f96af2d280c454623b367ac8a722ad38d3db","BOS_SOURCE")
 save(OUT/"reuse.json",{"priorReceiptSHA256":sha(PREV/"receipt.json"),"probeSHA256":sha(PREV/"probe"),"chatSourceSHA256":sha(S/"common/chat.cpp")})
 with rt.lease() as initial:
  start=time.monotonic();save(OUT/"start.json",{"pins":pins,"initial":initial,"wallLimit":120})
  def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
  signal.signal(signal.SIGALRM,deadline);signal.alarm(120)
  a=b=None;err=None
  with (OUT/"gpu.csv").open("w") as f:
   mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
   try:a=server(h,v)
   except Exception as e:err="A04:"+type(e).__name__+": "+str(e)
   try:
    require(time.monotonic()-start<60,"REMAINING_WALL")
    rt.idle();b=zero(prior)
   except Exception as e:err=(err+"; " if err else "")+"A06/A08:"+type(e).__name__+": "+str(e)
   finally:signal.alarm(0);rt.stop(mon)
  wall=time.monotonic()-start;samples=[int(x) for x in (OUT/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=rt.headroom(initial,peak)
  try:final=rt.idle()
  except Exception as e:final=None;err=err or str(e)
 ok=not err and a and b and final is not None and len(samples)>5 and margin>=1024 and wall<=120
 after=sha(rt.MODEL);require(after==pins["modelSha256"],"BASE_MUTATION")
 result={"status":"TECH_PASS_SCOPED" if ok else "BLOCKED_ATTEMPT_REVIEW","error":err,"pins":pins,"baseSHAAfter":after,"server":a,"zero":b,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"gpuWallSeconds":wall,"samples":len(samples),"files":{p.name:sha(p) for p in OUT.iterdir() if p.is_file()},"newFit":0,"newGeneration":0,"business":"NOT_RUN","heldout":"NOT_READ","qualification":"NOT_QUALIFIED"}
 save(OUT/"receipt.json",result);print(json.dumps(result),flush=True);return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
