"""Targeted E37 corrective experiment; preserve attempt01. No new build or fit."""
import hashlib,json,pathlib,re,signal,subprocess,time
import r54_a04_a05 as old
import r54_native_2b as rt
from r54_neutral_compile import ROWS,require
PREV=old.OUT
OUT=PREV.parent/"attempt-02"
WALL=120
def prior():
 q=json.loads((PREV/"receipt.json").read_bytes())
 require(rt.sha(PREV/"receipt.json")=="63840fe73d9b0f32c515a71ecbe2af656e5d4009f87d6445684b3ad06776caff","PRIOR_RECEIPT")
 require(q["status"]=="BLOCKED_ATTEMPT_REVIEW" and q["error"]=="ValueError: PERF_TOKEN_CONTRACT","PRIOR_STATUS")
 require(all(rt.sha(PREV/n)==v for n,v in q["files"].items()),"PRIOR_FILES")
 require(q["files"]["capture"]=="de1b1dadd4d411700efb7015bca7e42af3aa842e84638c6c4f02e268a69d0e2c","CAPTURE_BINARY")
 return q
def render_and_long():
 prt=rt.port();cmd=rt.args_for(prt)+["--no-prefill-assistant"];rt.save(OUT/"server-args.json",cmd)
 raw_native=json.loads((PREV/"native-tokens.json").read_bytes())
 native={};tails=[];manifest=[]
 with (OUT/"server.log").open("wb") as log:
  p=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT,env=old.env())
  try:
   rt.health(p,prt)
   for r in ROWS:
    rid=r["id"];prompt=(PREV/(rid+".prompt")).read_text();full=(PREV/(rid+".full")).read_text()
    require(full.endswith("\n") and full.startswith(prompt),"TRAILING_FORMAT")
    # Remove exactly the rendered final newline, not a guessed EOG token.
    trimmed=full[:-1];pt=old.tokenize(prt,prompt);ft=old.tokenize(prt,trimmed);raw=old.tokenize(prt,full)
    require(pt==raw_native[rid]["prompt"] and raw==raw_native[rid]["full"] and ft==raw[:-1] and ft[:len(pt)]==pt,"TRIM_TOKEN_PARITY")
    require(len(pt)<len(ft)-1 and len(ft)<=256,"TRIM_LENGTH")
    native[rid]={"prompt":pt,"full":ft};tails.append({"id":rid,"rawFullTokens":len(raw),"trimmedFullTokens":len(ft),"excludedFormattingToken":raw[-1],"lastSupervisedCandidate":ft[-1]})
    a=OUT/(rid+".prompt");b=OUT/(rid+".full");a.write_text(prompt);b.write_text(trimmed);manifest.extend([rid,str(a),str(b)])
   rt.save(OUT/"native-tokens.json",native);rt.save(OUT/"template-tail.json",tails);(OUT/"manifest.txt").write_text("\n".join(manifest)+"\n")
   # Check native count before generation; same performance gate, not relaxed.
   msg=[{"role":"user","content":("A neutral capacity check contains repeated ordinary text. "*240)+"\nWrite a numbered list of twelve ordinary colors, each on its own line."}]
   prompt=old.render(prt,msg,True);tokens=old.tokenize(prt,prompt)
   require(2048<=len(tokens)<=4032,"LONG_PREFLIGHT_TOKEN_COUNT")
   z,wall=old.request(prt,"/v1/chat/completions",{"messages":msg,"temperature":0,"seed":154,"max_tokens":64,"stream":False,"chat_template_kwargs":{"enable_thinking":False}})
   rt.save(OUT/"long.json",{"response":z,"wall":wall,"templateTokens":len(tokens),"templateSHA256":hashlib.sha256(prompt.encode()).hexdigest()})
   u=z["usage"];require(u["prompt_tokens"]==len(tokens) and 16<=u["completion_tokens"]<=64 and u["total_tokens"]<=4096,"PERF_TOKEN_CONTRACT")
   perf={"label":"long","usage":u,"wallSeconds":wall,"timings":z.get("timings")}
  finally:rt.stop(p)
 rt.idle()
 return native,perf,rt.audit(OUT/"server.log")
def capture_audit():
 s=(OUT/"capture.log").read_text(errors="replace")
 def buf(kind):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+kind+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 weights,kv=buf("model"),buf("KV")
 require(weights and all(n=="CUDA0" or v==0 for n,v in weights) and sum(v for n,v in weights if n=="CUDA0")*1048576>=rt.TENSOR_BYTES*.99,"CAPTURE_WEIGHTS")
 require(kv and all(n=="CUDA0" or v==0 for n,v in kv) and any(n=="CUDA0" and v>0 for n,v in kv),"CAPTURE_KV")
 require(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={"512"},"CAPTURE_CONTEXT")
 return {"weights":weights,"kv":kv,"context":512}
def main():
 prev=prior();pins=rt.assets();OUT.mkdir(exist_ok=False);old.OUT=OUT
 with rt.lease() as initial:
  t=time.monotonic();rt.save(OUT/"start.json",{"pins":pins,"initial":initial,"wallLimit":WALL,"priorReceiptSHA256":rt.sha(PREV/"receipt.json")})
  def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
  signal.signal(signal.SIGALRM,deadline);signal.alarm(WALL)
  err=None;perf=None;res=None;cap=None;capres=None
  with (OUT/"gpu.csv").open("w") as f:
   mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
   try:
    native,perf,res=render_and_long()
    cap=old.capture(PREV/"capture",native);capres=capture_audit()
   except Exception as e:err=type(e).__name__+": "+str(e)
   finally:signal.alarm(0);rt.stop(mon)
  wall=time.monotonic()-t;ss=[int(x) for x in (OUT/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(ss,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]))
  try:final=rt.idle()
  except Exception as e:final=None;err=err or str(e)
  ok=not err and perf is not None and cap is not None and capres is not None and final is not None and len(ss)>5 and margin>=1024 and wall<=WALL
  rec={"status":"TECH_PASS" if ok else "BLOCKED_ATTEMPT_REVIEW","gpuWallSeconds":wall,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"samples":len(ss),"perf":perf,"residency":res,"capture":cap,"captureResidency":capres,"error":err,"pins":pins,"files":{p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file()},"fit":"NOT_RUN","business":"NOT_RUN"}
  rt.save(OUT/"receipt.json",rec);print(json.dumps(rec),flush=True)
  return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
