"""R5.4 neutral native template/performance and frozen-head capture, single bounded attempt."""
import csv, hashlib, json, os, pathlib, re, signal, subprocess, time, urllib.request
import r54_native_2b as rt
from r54_neutral_compile import ROWS, compile_rows, digest, require
OUT=rt.V/"r54-cpm2-a04-a05/attempt-01"
WALL=180
def request(port,path,body):
 raw=json.dumps(body,separators=(",",":")).encode()
 req=urllib.request.Request("http://127.0.0.1:"+str(port)+path,data=raw,headers={"Content-Type":"application/json"})
 t=time.monotonic()
 with rt.opener.open(req,timeout=35) as f:
  data=f.read(2*1024*1024+1);require(len(data)<=2*1024*1024,"HTTP_SIZE")
 return json.loads(data),time.monotonic()-t
def render(port,msg,gen):
 z,_=request(port,"/apply-template",{"messages":msg,"add_generation_prompt":gen,"chat_template_kwargs":{"enable_thinking":False}})
 p=z["prompt"];require(isinstance(p,str) and 0<len(p)<40000,"TEMPLATE")
 return p
def tokenize(port,p):
 z,_=request(port,"/tokenize",{"content":p,"add_special":False,"parse_special":True})
 return z["tokens"]
def env():
 x={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
 x.update(CUDA_VISIBLE_DEVICES="0",LD_LIBRARY_PATH=str(rt.SERVER.parent)+":"+str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
 return x
def compile_capture():
 s=rt.R/"llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1"
 source=pathlib.Path(__file__).with_name("r54-neutral-capture.cpp")
 target=OUT/"capture"
 cmd=["g++","-std=c++17","-O2","-I"+str(s/"include"),"-I"+str(s/"ggml/include"),str(source),"-L"+str(rt.SERVER.parent),"-Wl,-rpath,"+str(rt.SERVER.parent),"-lllama","-lggml","-lggml-base","-o",str(target)]
 with (OUT/"build.log").open("wb") as log:
  subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=45,env=env())
 return target
def render_and_bench():
 prt=rt.port();cmd=rt.args_for(prt)+["--no-prefill-assistant"];rt.save(OUT/"server-args.json",cmd)
 native={};perf=[];manifest=[]
 with (OUT/"server.log").open("wb") as log:
  p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env())
  try:
   rt.health(p,prt)
   for r in ROWS:
    msg=[{"role":"user","content":r["user"]}]
    prompt=render(prt,msg,True)
    full=render(prt,msg+[{"role":"assistant","content":r["answer"]}],False)
    pt,ft=tokenize(prt,prompt),tokenize(prt,full)
    require(full.startswith(prompt) and ft[:len(pt)]==pt,"NATIVE_PREFIX")
    require(len(pt)<len(ft)-1 and len(ft)<=256,"NATIVE_LENGTH")
    native[r["id"]]={"prompt":pt,"full":ft}
    a=OUT/(r["id"]+".prompt");b=OUT/(r["id"]+".full")
    a.write_text(prompt,encoding="utf-8");b.write_text(full,encoding="utf-8");manifest.extend([r["id"],str(a),str(b)])
   rt.save(OUT/"native-tokens.json",native);(OUT/"manifest.txt").write_text("\n".join(manifest)+"\n")
   for label,text in [("short","Write a numbered list of twelve ordinary colors, each on its own line."),("long",("A neutral capacity check contains repeated ordinary text. "*220)+"\nWrite a numbered list of twelve ordinary colors, each on its own line.")]:
    msg=[{"role":"user","content":text}]
    prompt=render(prt,msg,True);tokens=tokenize(prt,prompt)
    z,wall=request(prt,"/v1/chat/completions",{"messages":msg,"temperature":0,"seed":154,"max_tokens":64,"stream":False,"chat_template_kwargs":{"enable_thinking":False}})
    rt.save(OUT/(label+".json"),{"response":z,"wall":wall,"templateTokens":len(tokens),"templateSHA256":hashlib.sha256(prompt.encode()).hexdigest()})
    u=z["usage"];require(u["prompt_tokens"]==len(tokens) and 16<=u["completion_tokens"]<=64 and u["total_tokens"]<=4096 and (label!="long" or u["prompt_tokens"]>=2048),"PERF_TOKEN_CONTRACT")
    perf.append({"label":label,"usage":u,"wallSeconds":wall,"timings":z.get("timings")})
  finally:rt.stop(p)
 rt.idle()
 return native,perf,rt.audit(OUT/"server.log")
def capture(target,native):
 cmd=[str(target),str(rt.MODEL),str(OUT/"manifest.txt"),str(OUT/"capture.bin"),str(OUT/"capture.tsv"),str(OUT/"tokens.tsv")]
 with (OUT/"capture.log").open("wb") as log:
  p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env())
  try:require(p.wait(timeout=70)==0,"CAPTURE_EXIT")
  finally:rt.stop(p)
 rt.idle()
 seen={};eog=set()
 with (OUT/"tokens.tsv").open() as f:
  for row in csv.DictReader(f,delimiter="\t"):
   rid,seq,i,t,flag=row["row"],row["sequence"],int(row["index"]),int(row["token"]),int(row["eog"])
   require(rid in native and seq in ("prompt","full") and flag in (0,1),"TOKEN_TRACE")
   dest=seen.setdefault(rid,{"prompt":[],"full":[]})[seq];require(i==len(dest),"TOKEN_ORDER");dest.append(t)
   if flag:eog.add(t)
 require(seen==native,"HTTP_CPP_TOKEN_MISMATCH")
 compiled=compile_rows(ROWS,seen,eog)
 expected=[(r["id"],t["position"]+1,r["promptTokens"],r["fullTokens"],t["target"],2048,130560) for r in compiled["rows"] for t in r["targets"]]
 with (OUT/"capture.tsv").open() as f:
  actual=[(r["row"],*(int(r[k]) for k in ("position","promptTokens","sequenceTokens","target","dim","vocab"))) for r in csv.DictReader(f,delimiter="\t")]
 require(actual==expected,"CAPTURE_ALIGNMENT")
 require((OUT/"capture.bin").stat().st_size==len(expected)*(2048+130560)*4,"CAPTURE_BYTES")
 s=(OUT/"capture.log").read_text(errors="replace");require(re.search(r"offloaded\s+43/43\s+layers to GPU",s),"CAPTURE_RESIDENCY")
 rt.save(OUT/"compiled.json",compiled)
 return {"rows":len(compiled["rows"]),"targets":len(expected),"trainTargets":sum(len(r["targets"]) for r in compiled["rows"] if r["split"]=="train"),"calTargets":sum(len(r["targets"]) for r in compiled["rows"] if r["split"]=="cal"),"eogIds":sorted(eog),"httpCppTokenParity":True,"compiledDigest":digest(compiled),"captureBytes":(OUT/"capture.bin").stat().st_size,"captureSHA256":rt.sha(OUT/"capture.bin")}
def main():
 pins=rt.assets()
 OUT.mkdir(parents=True,exist_ok=False)
 target=compile_capture()
 with rt.lease() as initial:
  start=time.monotonic();rt.save(OUT/"start.json",{"pins":pins,"initial":initial,"wallLimit":WALL,"sourceDigest":digest(ROWS),"captureBinarySHA256":rt.sha(target)})
  def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
  signal.signal(signal.SIGALRM,deadline);signal.alarm(WALL)
  err=None;perf=[];res=None;cap=None
  with (OUT/"gpu.csv").open("w") as f:
   mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
   try:
    native,perf,res=render_and_bench()
    cap=capture(target,native)
   except Exception as e:err=type(e).__name__+": "+str(e)
   finally:signal.alarm(0);rt.stop(mon)
  wall=time.monotonic()-start;samples=[int(x) for x in (OUT/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]))
  try:final=rt.idle()
  except Exception as e:final=None;err=err or str(e)
  ok=not err and len(perf)==2 and cap is not None and margin>=1024 and final is not None and wall<=WALL and len(samples)>5
  rec={"status":"TECH_PASS" if ok else "BLOCKED_ATTEMPT_REVIEW","gpuWallSeconds":wall,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"samples":len(samples),"perf":perf,"residency":res,"capture":cap,"error":err,"pins":pins,"files":{p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file()},"fit":"NOT_RUN","business":"NOT_RUN"}
  rt.save(OUT/"receipt.json",rec);print(json.dumps(rec),flush=True)
  return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
