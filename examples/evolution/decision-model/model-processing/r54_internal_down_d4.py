"""E39 real Dense FFN-down adapter using captured frozen native boundaries.
CPU analytical STE gradient, anchored Q8_1 D4 forward, actual native reload required.
"""
import json, pathlib, subprocess, signal, time, re
import numpy as np
import gguf
from gguf.quants import dequantize
import r54_native_2b as rt
import r54_head_fit as head
from r54_neutral_compile import require
from r54_head_delta_diagnostic import quant32

ORIG=rt.V/"r54-cpm2-a07-down/attempt-01"
OUT=ORIG.parent/"attempt-02"
PREV=head.PREV
WALL=120
def build():
 s=rt.R/"llama.cpp-e18d1b21505423004e48b85403e3c699407e97c1";src=pathlib.Path(__file__).with_name("r54-internal-down.cpp");target=OUT/"probe"
 cmd=["g++","-std=c++17","-O2","-I"+str(s/"include"),"-I"+str(s/"ggml/include"),str(src),"-L"+str(rt.SERVER.parent),"-Wl,-rpath,"+str(rt.SERVER.parent),"-lllama","-lggml","-lggml-base","-o",str(target)]
 with (OUT/"build.log").open("wb") as f:subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=45,env=head.env())
 return target
def probe(target,name,adapter,scale,c):
 prefix=OUT/name;log=OUT/(name+".log")
 cmd=[str(target),str(rt.MODEL),str(PREV/"manifest.txt"),str(prefix.with_suffix(".bin")),str(prefix.with_suffix(".tsv")),str(OUT/(name+"-tokens.tsv")),str(adapter),str(scale),str(OUT/(name+"-internal.bin"))]
 with log.open("wb") as f:
  p=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=head.env())
  try:require(p.wait(timeout=50)==0,"PROBE_EXIT_"+name)
  finally:rt.stop(p)
 rt.idle();require(rt.sha(OUT/(name+"-tokens.tsv"))==rt.sha(PREV/"tokens.tsv"),"TOKEN_DRIFT")
 s=log.read_text(errors="replace")
 require(re.search(r"offloaded\s+43/43\s+layers to GPU",s),"LAYERS")
 def buf(kind):return [(n,float(v)) for n,v in re.findall(r"(\S+)\s+"+kind+r" buffer size\s*=\s*([\d.]+)\s*MiB",s)]
 w,k=buf("model"),buf("KV")
 require(w and all(n=="CUDA0" or v==0 for n,v in w) and sum(v for n,v in w if n=="CUDA0")*1048576>=rt.TENSOR_BYTES*.99,"WEIGHTS")
 require(k and all(n=="CUDA0" or v==0 for n,v in k) and any(n=="CUDA0" and v>0 for n,v in k),"KV")
 require(set(re.findall(r"llama_context:\s*n_ctx\s*=\s*(\d+)",s))=={"512"},"CTX")
 h,z,y,tr,cal=head.load(prefix,c);raw=OUT/(name+"-internal.bin")
 require(raw.stat().st_size==20*8192*4,"INTERNAL_BYTES")
 a=np.fromfile(raw,dtype="<f4").reshape(20,8192)
 require(np.isfinite(a).all(),"INTERNAL_FINITE")
 return a[:,:6144].copy(),a[:,6144:].copy(),h,z,y,tr,cal,{"weights":w,"kv":k}
def rms(x,w):
 return x/np.sqrt(np.mean(x*x,axis=1,keepdims=True)+1e-6)*w
def fit(base):
 x,l,h,z,y,tr,cal,_=base
 reader=gguf.GGUFReader(str(rt.MODEL));ts={t.name:t for t in reader.tensors}
 require(tuple(ts["blk.41.ffn_down.weight"].shape)==(6144,2048),"TARGET_GEOMETRY")
 require(str(ts["blk.41.ffn_down.weight"].tensor_type.name)=="Q6_K","TARGET_QUANT")
 w=np.array(dequantize(ts["output_norm.weight"].data,ts["output_norm.weight"].tensor_type),dtype=np.float32).reshape(-1)
 W=np.array(dequantize(ts["output.weight"].data,ts["output.weight"].tensor_type),dtype=np.float32,copy=True)
 require(w.shape==(2048,) and W.shape==(130560,2048),"HEAD_SHAPE")
 normerr=float(np.max(np.abs(rms(l,w)-h)));require(normerr<.01,"BASE_NORM_PARITY")
 # Use actual native base logits plus reference delta, not absolute dequantized logits.
 # Differentiate final normalization and FP32 head only; target input is frozen native activation.
 rng=np.random.default_rng(391);A=(rng.standard_normal((4,6144))*.01).astype(np.float32);B=np.zeros((2048,4),np.float32);A0=A.copy()
 def pred(ids):
  d=(x[ids]@A.T)@B.T;v=l[ids]+d
  return z[ids]+(quant32(rms(v,w),"Q8_1_D4")[0]-quant32(rms(l[ids],w),"Q8_1_D4")[0])@W.T,v
 train0=head.ce(z[tr],y[tr]);cal0=head.ce(z[cal],y[cal]);curve=[];grad=[]
 t=time.monotonic()
 for _ in range(8):
  logits,v=pred(tr);p=logits-logits.max(1,keepdims=True);p=np.exp(p);p/=p.sum(1,keepdims=True);p[np.arange(len(tr)),y[tr]]-=1;p/=len(tr)
  q=(p@W)*w;inv=1/np.sqrt(np.mean(v*v,axis=1,keepdims=True)+1e-6)
  g=q*inv-v*np.mean(q*v,axis=1,keepdims=True)*inv**3
  ga=(g@B).T@x[tr];gb=g.T@(x[tr]@A.T)
  na,nb=float(np.linalg.norm(ga)),float(np.linalg.norm(gb));require(np.isfinite(ga).all() and np.isfinite(gb).all(),"GRADIENT")
  grad.append([na,nb]);A-=.002*ga/max(1,na);B-=.02*gb/max(1,nb)
  curve.append(head.ce(pred(tr)[0],y[tr]))
 logits,v=pred(np.arange(20))
 require(np.isfinite(logits).all() and curve[-1]<train0 and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0,"FIT_NO_GAIN")
 np.savez(OUT/"factors.npz",A=A,B=B)
 out=OUT/"adapter.gguf";writer=gguf.GGUFWriter(out,"llama");writer.add_type("adapter");writer.add_string("adapter.type","lora");writer.add_float32("adapter.lora.alpha",4.)
 for n,a in (("lora_a",A),("lora_b",B)):writer.add_tensor("blk.41.ffn_down.weight."+n,a)
 writer.write_header_to_file();writer.write_kv_data_to_file();writer.write_tensors_to_file();writer.close()
 rec={"status":"ACTUAL_INTERNAL_CPU_D4_STE_GRADIENT","parameters":A.size+B.size,"updates":8,"trainPositions":len(tr),"calPositions":len(cal),"trainCE":[train0,curve[-1]],"calCE":[cal0,head.ce(logits[cal],y[cal])],"curve":curve,"gradientNorms":grad,"deltaANorm":float(np.linalg.norm(A-A0)),"deltaBNorm":float(np.linalg.norm(B)),"baseNormMaxAbs":normerr,"adapterSHA256":rt.sha(out),"fitSeconds":time.monotonic()-t}
 rt.save(OUT/"fit.json",rec)
 return rec,logits,v
def compare(base,zero,fitted,pred,v):
 x,l,h,z,y,tr,cal,_=base;X,L,H,Z,Y,*_=fitted
 require(all(np.array_equal(a,b) for a,b in zip(base[:5],zero[:5])),"ZERO_NOT_EXACT")
 require(np.array_equal(x,X) and np.array_equal(y,Y),"FROZEN_PREFIX_OR_TARGET_DRIFT")
 nd=Z-z;pd=pred-z;nr=float(np.sqrt(np.mean(nd*nd)));pr=float(np.sqrt(np.mean(pd*pd)));rel=float(np.sqrt(np.mean((nd-pd)**2)))/max(nr,1e-12)
 cosine=float(np.sum(nd*pd)/(np.linalg.norm(nd)*np.linalg.norm(pd))) if nr and pr else 0.
 r={"zeroExact":True,"frozenSwiGLUExact":True,"nativeDeltaRMS":nr,"predDeltaRMS":pr,"relativeDeltaError":rel,"deltaCosine":cosine,"residualDeltaMaxError":float(np.max(np.abs(L-v))),"nativeTrainCE":[head.ce(z[tr],y[tr]),head.ce(Z[tr],y[tr])],"nativeCalCE":[head.ce(z[cal],y[cal]),head.ce(Z[cal],y[cal])]}
 rt.save(OUT/"parity.json",r)
 require(nr>=.001 and rel<=.25 and cosine>=.95 and r["residualDeltaMaxError"]<=.05 and r["nativeTrainCE"][1]<r["nativeTrainCE"][0],"NATIVE_INTERNAL_PARITY_OR_GAIN")
 return r
def main():
 pins=rt.assets();c=head.prep();require(rt.sha(ORIG/"receipt.json")=="e4dddbc1ae050ee98693c77d4e6ef78195d4cc3921bd7e4339f79ca8c9287c1c","ORIG_PIN");prior=json.loads((ORIG/"receipt.json").read_bytes());require(all(rt.sha(ORIG/n)==v for n,v in prior["files"].items()),"ORIG_FILES");require(rt.sha(ORIG.parent/"diagnostic-01/diagnostic.json")=="837a8b79b568d4e2830ff9bff8118153b5d2ba4354a24a46534106a6d74d6667","DIAGNOSTIC_PIN");target=ORIG/"probe";require(rt.sha(target)=="7ec5959abdaf744d99ee2a162a59041c6b61f9bb6f665389180b4191757111a5","PROBE_PIN");OUT.mkdir(parents=True,exist_ok=False)
 err=None;fitrec=None;parity=None;initial=None;final=None;peak=None;margin=None;wall=0.;samples=[]
 try:
  with rt.lease() as initial:
   t=time.monotonic();rt.save(OUT/"start.json",{"pins":pins,"initial":initial,"wallLimit":WALL,"probeSHA256":rt.sha(target)})
   def deadline(*_):raise TimeoutError("GPU_WALL_LIMIT")
   signal.signal(signal.SIGALRM,deadline);signal.alarm(WALL)
   with (OUT/"gpu.csv").open("w") as f:
    mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=f,stderr=subprocess.DEVNULL)
    try:
     h,z,y,tr,cal=head.load(ORIG/"base",c);arr=np.fromfile(ORIG/"base-internal.bin",dtype="<f4").reshape(20,8192);base=(arr[:,:6144].copy(),arr[:,6144:].copy(),h,z,y,tr,cal,{"reused":"E39 exact base capture"});require(rt.sha(ORIG/"base.bin")==rt.sha(PREV/"capture.bin"),"BASE_CAPTURE_DRIFT")
     fitrec,pred,v=fit(base)
     zero=probe(target,"zero",OUT/"adapter.gguf",0,c);fitted=probe(target,"fitted",OUT/"adapter.gguf",1,c)
     parity=compare(base,zero,fitted,pred,v)
    except Exception as e:err=type(e).__name__+": "+str(e)
    finally:signal.alarm(0);rt.stop(mon)
   samples=[int(x) for x in (OUT/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=min(initial["totalMiB"]-peak,initial["freeMiB"]-max(0,peak-initial["usedMiB"]));wall=time.monotonic()-t
   try:final=rt.idle()
   except Exception as e:err=err or str(e)
 except Exception as e:err=err or type(e).__name__+": "+str(e)
 after=rt.sha(rt.MODEL);require(after==rt.MODEL_SHA,"BASE_MUTATION")
 ok=not err and fitrec is not None and parity is not None and margin>=1024 and wall<=WALL and final is not None and len(samples)>5
 rec={"status":"TECH_PASS" if ok else "BLOCKED_ATTEMPT_REVIEW","fit":fitrec,"nativeParity":parity,"gpuLeaseSeconds":wall,"initial":initial,"final":final,"peakMiB":peak,"headroomMiB":margin,"samples":len(samples),"error":err,"pins":pins,"baseSHAAfter":after,"files":{p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file()},"business":"NOT_RUN","qualification":"NOT_QUALIFIED","heldout":"NOT_READ"}
 rt.save(OUT/"receipt.json",rec);print(json.dumps(rec),flush=True);return 0 if ok else 1
if __name__=="__main__":raise SystemExit(main())
