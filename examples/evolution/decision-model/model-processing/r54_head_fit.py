"""E38 actual frozen native hidden/logit head adaptation; no base tensor mutation."""
import csv, hashlib, json, os, pathlib, re, signal, subprocess, time
import numpy as np
import gguf
import r54_native_2b as rt
from r54_neutral_compile import digest, ROWS, require

PREV=rt.V/"r54-cpm2-a04-a05/attempt-02"
OUT=rt.V/"r54-cpm2-a06-a08/attempt-01"
D,V,RANK=2048,130560,4
WALL=120
def load(prefix, compiled):
 expected=[(r["id"],t["position"]+1,r["promptTokens"],r["fullTokens"],t["target"],D,V) for r in compiled["rows"] for t in r["targets"]]
 with prefix.with_suffix(".tsv").open() as f:
  actual=[(r["row"],*(int(r[k]) for k in ("position","promptTokens","sequenceTokens","target","dim","vocab"))) for r in csv.DictReader(f,delimiter="\t")]
 require(actual==expected,"CAPTURE_ALIGNMENT")
 p=prefix.with_suffix(".bin");require(p.stat().st_size==20*(D+V)*4,"CAPTURE_SIZE")
 x=np.fromfile(p,dtype="<f4").reshape(20,D+V);require(np.isfinite(x).all(),"CAPTURE_FINITE")
 y=np.array([v[4] for v in expected]);train=np.array([i for i,row in enumerate(expected) if row[0] in compiled["trainIds"]]);cal=np.array([i for i,row in enumerate(expected) if row[0] in compiled["calIds"]])
 require(len(train)==13 and len(cal)==7 and not set(train)&set(cal),"SPLIT")
 return x[:,:D].copy(),x[:,D:].copy(),y,train,cal
def ce(z,y):
 x=z-z.max(1,keepdims=True)
 return float(np.mean(np.log(np.exp(x).sum(1))-x[np.arange(len(y)),y]))
def prep():
 require(rt.sha(PREV/"receipt.json")=="fe1c6cf2efe9298fab30d1a1b64b99d03233f0dbb03eae98baf5982296ea59b1","CAPTURE_RECEIPT_PIN")
 r=json.loads((PREV/"receipt.json").read_bytes());require(r["status"]=="TECH_PASS" and all(rt.sha(PREV/n)==h for n,h in r["files"].items()),"CAPTURE_ARTIFACT_PINS")
 c=json.loads((PREV/"compiled.json").read_bytes());require(digest(c)=="31336ebb9d049d124767610109dc87636de72a6b164a35906681fca704d70d70" and c["sourceDigest"]==digest(ROWS),"COMPILED_PIN")
 require(rt.sha(PREV/"capture.bin")=="d5dc3deee0e9219e0ee07f02ecd606a35c5ae419de1b3f3a8f69176142ba3947","CAPTURE_PIN")
 return c
def fit(h,z,y,tr,cal):
 # Inherited M165 bounded SGD, use all 13 train positions, never calibration.
 H,Z,Y=h[tr],z[tr],y[tr];rng=np.random.default_rng(165)
 A=(rng.standard_normal((RANK,D))*.01).astype(np.float32);B=np.zeros((V,RANK),np.float32);A0=A.copy()
 initial=ce(Z,Y);cal0=ce(z[cal],y[cal]);curve=[];grad=[]
 t=time.monotonic()
 for i in range(12):
  U=H@A.T;L=Z+U@B.T;P=L-L.max(1,keepdims=True);P=np.exp(P);P/=P.sum(1,keepdims=True);P[np.arange(len(Y)),Y]-=1;P/=len(Y)
  gB=P.T@U;gA=(P@B).T@H
  require(np.isfinite(gA).all() and np.isfinite(gB).all(),"FINITE_GRAD")
  na=float(np.linalg.norm(gA));nb=float(np.linalg.norm(gB));grad.append([na,nb])
  A-=.01*gA/max(1,na);B-=.15*gB/max(1,nb)
  curve.append(ce(Z+(H@A.T)@B.T,Y))
 pred=z+(h@A.T)@B.T
 require(np.isfinite(pred).all() and curve[-1]<initial and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0,"FIT_NO_GAIN")
 np.savez(OUT/"weights.npz",A=A,B=B)
 w=gguf.GGUFWriter(OUT/"adapter.gguf","llama");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",float(RANK))
 w.add_tensor("output.weight.lora_a",A);w.add_tensor("output.weight.lora_b",B);w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
 receipt={"status":"ACTUAL_HEAD_SGD_UPDATE","params":A.size+B.size,"rank":RANK,"updates":12,"trainPositions":len(tr),"calPositions":len(cal),"initialCE":initial,"finalCE":curve[-1],"calBefore":cal0,"calAfter":ce(pred[cal],y[cal]),"curve":curve,"gradientNorms":grad,"deltaANorm":float(np.linalg.norm(A-A0)),"deltaBNorm":float(np.linalg.norm(B)),"adapterSHA256":rt.sha(OUT/"adapter.gguf"),"weightsSHA256":rt.sha(OUT/"weights.npz"),"cpuFitSeconds":time.monotonic()-t}
 rt.save(OUT/"fit.json",receipt)
 return receipt,pred
def env():
 x={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
 x.update(CUDA_VISIBLE_DEVICES="0",LD_LIBRARY_PATH=str(rt.SERVER.parent)+":"+str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
 return x
def build():
 s=rt.R/"llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1";src=pathlib.Path(__file__).with_name("r54-head-reload.cpp");target=OUT/"reload"
 cmd=["g++","-std=c++17","-O2","-I"+str(s/"include"),"-I"+str(s/"ggml/include"),str(src),"-L"+str(rt.SERVER.parent),"-Wl,-rpath,"+str(rt.SERVER.parent),"-lllama","-lggml","-lggml-base","-o",str(target)]
 with (OUT/"build.log").open("wb") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=45,env=env())
 return target
def reload(target,scale,c):
 name="zero" if scale==0 else "fitted";prefix=OUT/name;log=OUT/(name+".log")
 cmd=[str(target),str(rt.MODEL),str(PREV/"manifest.txt"),str(prefix.with_suffix(".bin")),str(prefix.with_suffix(".tsv")),str(OUT/(name+"-tokens.tsv")),str(OUT/"adapter.gguf"),str(scale)]
 with log.open("wb") as f:
  p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env())
  try:require(p.wait(timeout=55)==0,"RELOAD_EXIT_"+name)
  finally:rt.stop(p)
 rt.idle()
 require(rt.sha(OUT/(name+"-tokens.tsv"))==rt.sha(PREV/"tokens.tsv"),"NATIVE_TOKEN_DRIFT")
 s=log.read_text(errors="replace")
 require(re.search(r"offloaded\s+43/43\s+layers to GPU",s),"LAYERS")
 def buf(kind):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+kind+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 weights,kv=buf("model"),buf("KV")
 require(weights and all(n=="CUDA0" or v==0 for n,v in weights) and sum(v for n,v in weights if n=="CUDA0")*1048576>=rt.TENSOR_BYTES*.99,"WEIGHTS")
 require(kv and all(n=="CUDA0" or v==0 for n,v in kv) and any(n=="CUDA0" and v>0 for n,v in kv),"KV")
 require(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={"512"},"CTX")
 H,Z,Y,_,_=load(prefix,c)
 return H,Z,Y,{"weights":weights,"kv":kv,"scale":scale,"logSHA256":rt.sha(log)}
def main():
 pins=rt.assets();c=prep();h,z,y,tr,cal=load(PREV/"capture",c)
 OUT.mkdir(parents=True,exist_ok=False);target=build()
 fitrec,pred=fit(h,z,y,tr,cal)
 # CPU fit is completed before lease acquisition. A busy GPU is a partial result.
 err=None;checks=None;initial=None;final=None;peak=None;margin=None;wall=0.;samples=[]
 try:
  with rt.lease() as initial:
   t=time.monotonic();rt.save(OUT/"start.json",{"pins":pins,"initial":initial,"wallLimit":WALL,"fit":fitrec,"binarySHA256":rt.sha(target)})
   def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
   signal.signal(signal.SIGALRM,deadline);signal.alarm(WALL)
   with (OUT/"gpu.csv").open("w") as f:
    mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
    try:
     h0,z0,y0,r0=reload(target,0,c);h1,z1,y1,r1=reload(target,1,c)
     require(np.array_equal(y,y0) and np.array_equal(y,y1),"TARGET_DRIFT")
     hz=float(np.max(np.abs(h-h0)));zz=float(np.max(np.abs(z-z0)));hf=float(np.max(np.abs(h-h1)));delta=float(np.max(np.abs(z1-z)));ref=float(np.max(np.abs(pred-z)));error=float(np.max(np.abs(pred-z1)))
     checks={"zeroHiddenMaxAbs":hz,"zeroLogitMaxAbs":zz,"fittedHiddenMaxAbs":hf,"actualLogitDeltaMaxAbs":delta,"expectedLogitDeltaMaxAbs":ref,"predictedReloadMaxAbs":error,"nativeTrainBefore":ce(z[tr],y[tr]),"nativeTrainAfter":ce(z1[tr],y[tr]),"nativeCalBefore":ce(z[cal],y[cal]),"nativeCalAfter":ce(z1[cal],y[cal]),"zeroResidency":r0,"fittedResidency":r1}
     rt.save(OUT/"parity.json",checks)
     require(hz<.02 and zz<.08 and hf<.02 and delta>.01 and error<max(.08,.02*ref) and checks["nativeTrainAfter"]<checks["nativeTrainBefore"],"NATIVE_PARITY_OR_GAIN")
    except Exception as e:err=type(e).__name__+": "+str(e)
    finally:signal.alarm(0);rt.stop(mon)
   samples=[int(x) for x in (OUT/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]));wall=time.monotonic()-t
   try:final=rt.idle()
   except Exception as e:err=err or str(e)
 except Exception as e:err=err or type(e).__name__+": "+str(e)
 baseAfter=rt.sha(rt.MODEL);require(baseAfter==rt.MODEL_SHA,"BASE_MUTATION")
 ok=not err and checks is not None and margin>=1024 and wall<=WALL and final is not None and len(samples)>5
 rec={"status":"TECH_PASS" if ok else "BLOCKED_ATTEMPT_REVIEW","fit":fitrec,"nativeParity":checks,"gpuWallSeconds":wall,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"samples":len(samples),"error":err,"pins":pins,"baseSHAAfter":baseAfter,"files":{p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file()},"business":"NOT_RUN","qualification":"NOT_QUALIFIED","heldout":"NOT_READ"}
 rt.save(OUT/"receipt.json",rec);print(json.dumps(rec),flush=True)
 return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
