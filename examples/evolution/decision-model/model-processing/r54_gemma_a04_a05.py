"""G12-A04/A05: real template/teacher forcing and last-block capture; no fitting."""
import csv,hashlib,json,os,pathlib,re,signal,subprocess,time,urllib.request,struct,math
import r54_native_gemma_bos as rt
from r54_gemma_compile import ROWS,compile_rows,digest,require,self_test
OUT=rt.V/"r54-g12-a04-a05/attempt-01"
PRIOR=rt.V/"r54-g12-a03/attempt-02"
WALL=180
D,V,INTERNAL=3840,262144,26880
def env():
 x={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
 x.update(CUDA_VISIBLE_DEVICES="0",LD_LIBRARY_PATH=str(rt.SERVER.parent)+":"+str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"));return x
def post(port,path,body):
 req=urllib.request.Request(f"http://127.0.0.1:{port}"+path,data=json.dumps(body).encode(),headers={"Content-Type":"application/json"})
 with rt.opener.open(req,timeout=20) as res:
  raw=res.read(2*1024*1024+1);require(len(raw)<=2*1024*1024,"HTTP_SIZE");return json.loads(raw)
def tokenize(port,s):
 bare=post(port,"/tokenize",{"content":s,"add_special":False,"parse_special":True})["tokens"]
 ids=post(port,"/tokenize",{"content":s,"add_special":True,"parse_special":True})["tokens"]
 require(ids==[2]+bare,"BOS");return ids
def render(port,m,gen):
 s=post(port,"/apply-template",{"messages":m,"add_generation_prompt":gen,"chat_template_kwargs":{"enable_thinking":False}})["prompt"]
 require(isinstance(s,str) and 0<len(s)<40000,"TEMPLATE");return s
def build():
 s=rt.R/"llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1";src=pathlib.Path(__file__).with_name("r54-gemma-capture.cpp");dst=OUT/"capture"
 cmd=["g++","-std=c++17","-O2","-I"+str(s/"include"),"-I"+str(s/"ggml/include"),str(src),"-L"+str(rt.SERVER.parent),"-Wl,-rpath,"+str(rt.SERVER.parent),"-lllama","-lggml","-lggml-base","-o",str(dst)]
 with (OUT/"build.log").open("wb") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=45,env=env())
 return dst
def templates():
 port=rt.port();cmd=rt.args_for(port)+["--no-prefill-assistant"];rt.save(OUT/"server-args.json",cmd);native={};tails=[];manifest=[]
 with (OUT/"server.log").open("wb") as f:
  p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env())
  try:
   rt.health(p,port)
   for row in ROWS:
    rid=row["id"];m=[{"role":"user","content":row["user"]}]
    prompt=render(port,m,True);history=render(port,m+[{"role":"assistant","content":row["answer"]}],False)
    (OUT/(rid+".history")).write_text(history)
    thought="<|channel>thought\n<channel|>"
    require(prompt.endswith(thought),"THOUGHT_PREFIX")
    base=prompt[:-len(thought)];require(history.startswith(base),"HISTORY_PREFIX")
    suffix=history[len(base):]
    require(suffix==row["answer"]+"<turn|>\n","HISTORY_SUFFIX")
    raw=prompt+suffix;full=raw[:-1]
    (OUT/(rid+".raw")).write_text(raw)
    pt,ft,rawids=tokenize(port,prompt),tokenize(port,full),tokenize(port,raw)
    require(ft[:len(pt)]==pt and rawids[:-1]==ft and len(ft)>len(pt)+1 and len(ft)<=256,"ASSISTANT_PREFIX_OR_TAIL")
    native[rid]={"prompt":pt,"full":ft};tails.append({"id":rid,"historySHA256":rt.sha(OUT/(rid+".history")),"rawSHA256":rt.sha(OUT/(rid+".raw")),"excludedFormattingToken":rawids[-1],"endCandidate":ft[-1],"promptTokens":len(pt),"fullTokens":len(ft)})
    a=OUT/(rid+".prompt");b=OUT/(rid+".full");a.write_text(prompt);b.write_text(full);manifest.extend([rid,str(a),str(b)])
   rt.save(OUT/"native-tokens.json",native);rt.save(OUT/"template-derivation.json",tails);(OUT/"manifest.txt").write_text("\n".join(manifest)+"\n")
  finally:rt.stop(p)
 rt.idle();return native,rt.audit(OUT/"server.log")
def capture(target,native):
 cmd=[str(target),str(rt.MODEL),str(OUT/"manifest.txt"),str(OUT/"capture.bin"),str(OUT/"capture.tsv"),str(OUT/"tokens.tsv"),"-","0",str(OUT/"internal.bin")]
 with (OUT/"capture.log").open("wb") as log:
  p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=env())
  try:require(p.wait(timeout=75)==0,"CAPTURE_EXIT")
  finally:rt.stop(p)
 rt.idle();seen={};eog=set()
 with (OUT/"tokens.tsv").open() as f:
  for r in csv.DictReader(f,delimiter="\t"):
   rid,seq,i,t,flag=r["row"],r["sequence"],int(r["index"]),int(r["token"]),int(r["eog"])
   require(rid in native and seq in ("prompt","full") and flag in (0,1),"TOKEN_TRACE")
   a=seen.setdefault(rid,{"prompt":[],"full":[]})[seq];require(i==len(a),"TOKEN_ORDER");a.append(t)
   if flag:eog.add(t)
 require(seen==native,"HTTP_CPP_TOKEN_MISMATCH")
 compiled=compile_rows(ROWS,seen,eog)
 expected=[(r["id"],t["position"]+1,r["promptTokens"],r["fullTokens"],t["target"],D,V) for r in compiled["rows"] for t in r["targets"]]
 with (OUT/"capture.tsv").open() as f:actual=[(r["row"],*(int(r[k]) for k in ("position","promptTokens","sequenceTokens","target","dim","vocab"))) for r in csv.DictReader(f,delimiter="\t")]
 require(actual==expected,"CAPTURE_ALIGNMENT")
 for n,width in [("capture.bin",D+V),("internal.bin",INTERNAL)]:
  path=OUT/n;require(path.stat().st_size==len(expected)*width*4,"CAPTURE_BYTES")
  with path.open("rb") as f:
   for raw in iter(lambda:f.read(1024*1024),b""):require(all(math.isfinite(x[0]) for x in struct.iter_unpack("<f",raw)),"CAPTURE_FINITE")
 s=(OUT/"capture.log").read_text(errors="replace");require(re.search(r"offloaded\s+49/49\s+layers to GPU",s),"CAPTURE_LAYERS")
 def buf(kind):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+kind+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 weights,kv=buf("model"),buf("KV")
 require(weights and all(n=="CUDA0" or v==0 for n,v in weights) and sum(v for n,v in weights if n=="CUDA0")*1048576>=rt.TENSOR_BYTES*.99,"CAPTURE_WEIGHTS")
 require(kv and all(n=="CUDA0" or v==0 for n,v in kv) and any(n=="CUDA0" and v>0 for n,v in kv),"CAPTURE_KV")
 require(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={"512"},"CAPTURE_CONTEXT")
 rt.save(OUT/"compiled.json",compiled)
 return {"rows":len(compiled["rows"]),"targets":len(expected),"trainTargets":sum(len(r["targets"]) for r in compiled["rows"] if r["split"]=="train"),"calTargets":sum(len(r["targets"]) for r in compiled["rows"] if r["split"]=="cal"),"eogIds":sorted(eog),"httpCppTokenParity":True,"compiledDigest":digest(compiled),"captureBytes":(OUT/"capture.bin").stat().st_size,"captureSHA256":rt.sha(OUT/"capture.bin"),"internalBytes":(OUT/"internal.bin").stat().st_size,"internalSHA256":rt.sha(OUT/"internal.bin"),"internalOrder":["ffn_geglu-47:15360","ffn_out-47:3840","attn_out-47:3840","l_out-47:3840"],"weights":weights,"kv":kv}
def main():
 require(rt.sha(PRIOR/"technical-receipt.json")=="0a5f2dad6a22bcf4feb0c4e647e271e5455f8deea2f46cea41344aef7142131e","E42_PIN")
 prior=json.loads((PRIOR/"technical-receipt.json").read_bytes());require(prior["status"]=="TECH_PASS" and len(prior["probes"])==2,"E42_STATUS")
 for x in prior["probes"]:require(rt.sha(PRIOR/f"probe-{x['index']}.json")==x["probeSha256"] and rt.sha(PRIOR/f"server-{x['index']}.log")==x["logSha256"],"E42_ARTIFACT")
 pins=rt.assets();tests=self_test();require(len(tests["checks"])==19,"FIXTURE_TESTS")
 OUT.mkdir(parents=True,exist_ok=False);rt.save(OUT/"fixture-tests.json",tests);target=build()
 with rt.lease() as initial:
  t=time.monotonic();rt.save(OUT/"start.json",{"pins":pins,"initial":initial,"wallLimit":WALL,"sourceDigest":digest(ROWS),"binarySHA256":rt.sha(target)})
  def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
  signal.signal(signal.SIGALRM,deadline);signal.alarm(WALL)
  err=None;res=None;cap=None
  with (OUT/"gpu.csv").open("w") as f:
   mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
   try:
    native,res=templates();cap=capture(target,native)
   except Exception as e:err=type(e).__name__+": "+str(e)
   finally:signal.alarm(0);rt.stop(mon)
  wall=time.monotonic()-t;ss=[int(x) for x in (OUT/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(ss,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]))
  try:final=rt.idle()
  except Exception as e:final=None;err=err or str(e)
  ok=not err and res is not None and cap is not None and margin>=1024 and final is not None and wall<=WALL and len(ss)>5
  rec={"status":"TECH_PASS" if ok else "BLOCKED_ATTEMPT_REVIEW","gpuWallSeconds":wall,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"samples":len(ss),"residency":res,"capture":cap,"error":err,"pins":pins,"priorPerfReceiptSHA256":rt.sha(PRIOR/"technical-receipt.json"),"fixtureChecks":19,"files":{p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file()},"fit":"NOT_RUN","business":"NOT_RUN"}
  rt.save(OUT/"receipt.json",rec);print(json.dumps(rec),flush=True);return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
