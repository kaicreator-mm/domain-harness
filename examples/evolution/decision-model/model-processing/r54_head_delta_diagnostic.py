"""E40 no-fit, CPU-only diagnostic using exact E39 native captures and frozen head.
Compares source-derived activation approximations, not actual CUDA kernel traces.
"""
import hashlib,json,pathlib,time,resource
import numpy as np
import gguf
from gguf.quants import dequantize
import r54_native_2b as rt
import r54_head_fit as head
from r54_neutral_compile import require
from mixed_quant_core import q8

P=rt.V/"r54-cpm2-a07-down/attempt-01"
OUT=P.parent/"diagnostic-01"
def quant32(x,mode):
 a=x.reshape(-1,32);peak=np.max(np.abs(a),axis=1,keepdims=True)
 if mode=="Q8_1_HALF":
  scale=peak/np.float32(127)
  t=np.divide(a,scale,out=np.zeros_like(a),where=scale!=0)
  d=scale.astype(np.float16).astype(np.float32)
 else:
  inv=np.divide(np.float32(127),peak,out=np.zeros_like(peak),where=peak!=0)
  t=a*inv;d=np.divide(np.float32(1),inv,out=np.zeros_like(inv),where=inv!=0)
 q=np.copysign(np.floor(np.abs(t)+np.float32(.5)),t).clip(-127,127).astype(np.int8)
 return (q.astype(np.float32)*d).reshape(x.shape),q.reshape(x.shape),d.reshape(len(x),-1)
def stats(a,b):
 d=(a-b).astype(np.float64);return {"max":float(np.abs(d).max()),"rms":float(np.sqrt(np.mean(d*d)))}
def metrics(z,f,p0,p1,y,tr,cal):
 n=(f-z).astype(np.float64);p=(p1-p0).astype(np.float64);nr=float(np.sqrt(np.mean(n*n)));pr=float(np.sqrt(np.mean(p*p)))
 rel=float(np.sqrt(np.mean((n-p)**2)))/max(nr,1e-15)
 cosine=float(np.sum(n*p)/(np.linalg.norm(n)*np.linalg.norm(p))) if nr and pr else 0.
 rows=[]
 for i in range(len(z)):
  a,b=n[i],p[i];r=float(np.linalg.norm(a))
  rows.append({"position":i,"nativeRMS":float(np.sqrt(np.mean(a*a))),"predRMS":float(np.sqrt(np.mean(b*b))),"relativeError":float(np.linalg.norm(a-b))/max(r,1e-15),"cosine":float(np.dot(a,b)/(r*np.linalg.norm(b))) if r and np.linalg.norm(b) else 0.})
 return {"baseAbsolute":stats(p0,z),"fittedAbsolute":stats(p1,f),"nativeDeltaRMS":nr,"predDeltaRMS":pr,"relativeDeltaError":rel,"deltaCosine":cosine,"trainCEDeltaPred":head.ce((z+(p1-p0))[tr],y[tr])-head.ce(z[tr],y[tr]),"calCEDeltaPred":head.ce((z+(p1-p0))[cal],y[cal])-head.ce(z[cal],y[cal]),"rows":rows}
def main():
 t=time.monotonic();require(rt.sha(P/"receipt.json")=="e4dddbc1ae050ee98693c77d4e6ef78195d4cc3921bd7e4339f79ca8c9287c1c","E39_RECEIPT")
 r=json.loads((P/"receipt.json").read_bytes());require(r["status"]=="BLOCKED_ATTEMPT_REVIEW" and all(rt.sha(P/n)==v for n,v in r["files"].items()),"E39_PINS")
 require(rt.sha(rt.MODEL)==rt.MODEL_SHA,"BASE_PIN");c=head.prep()
 h,z,y,tr,cal=head.load(P/"base",c);h1,z1,y1,_,_=head.load(P/"fitted",c);require(np.array_equal(y,y1),"TARGET_DRIFT")
 require(rt.sha(P/"base.bin")==rt.sha(P/"zero.bin") and rt.sha(P/"base-internal.bin")==rt.sha(P/"zero-internal.bin"),"ZERO_DRIFT")
 a=np.fromfile(P/"base-internal.bin",dtype="<f4").reshape(20,8192);b=np.fromfile(P/"fitted-internal.bin",dtype="<f4").reshape(20,8192)
 require(np.array_equal(a[:,:6144],b[:,:6144]),"PREFIX_DRIFT")
 rd=gguf.GGUFReader(str(rt.MODEL));ts={x.name:x for x in rd.tensors};w=ts["output.weight"];require(w.tensor_type.name=="Q6_K" and tuple(w.shape)==(2048,130560),"HEAD_SHAPE")
 norm=np.array(dequantize(ts["output_norm.weight"].data,ts["output_norm.weight"].tensor_type),dtype=np.float32).reshape(-1)
 def rms(v):return v/np.sqrt(np.mean(v*v,axis=1,keepdims=True)+1e-6)*norm
 factors=np.load(P/"factors.npz",allow_pickle=False);A,B=factors["A"],factors["B"]
 require(A.shape==(4,6144) and B.shape==(2048,4),"FACTOR_SHAPE")
 hr=rms(a[:,6144:]+(a[:,:6144]@A.T)@B.T)
 inputs={"FP32":(h,h1),"Q8_1_HALF":tuple(quant32(x,"Q8_1_HALF")[0] for x in (h,h1)),"Q8_1_D4":tuple(quant32(x,"Q8_1_D4")[0] for x in (h,h1)),"Q8_K":tuple((lambda d,q,s:(d*q).reshape(x.shape))(*q8(x,15)) for x in (h,h1)),"FP16_ACT":(h.astype(np.float16).astype(np.float32),h1.astype(np.float16).astype(np.float32))}
 inputs["Q8_1_D4_PREDICTED_HIDDEN"]=(quant32(rms(a[:,6144:]),"Q8_1_D4")[0],quant32(hr,"Q8_1_D4")[0])
 inputs["Q8_1_HALF_PREDICTED_HIDDEN"]=(quant32(rms(a[:,6144:]),"Q8_1_HALF")[0],quant32(hr,"Q8_1_HALF")[0])
 result={k:[np.empty_like(z),np.empty_like(z)] for k in inputs}
 # Same dequantized packed Q6_K rows, bounded tiling, no GPU, no fit.
 for i in range(0,130560,4096):
  W=np.array(dequantize(w.data[i:i+4096],w.tensor_type),dtype=np.float32,copy=True)
  for k,(x0,x1) in inputs.items():
   v=np.concatenate((x0,x1))@W.T
   result[k][0][:,i:i+len(W)]=v[:20];result[k][1][:,i:i+len(W)]=v[20:]
 rows={k:metrics(z,z1,*v,y,tr,cal) for k,v in result.items()}
 changes={}
 for mode in ("Q8_1_HALF","Q8_1_D4"):
  _,q0,d0=quant32(h,mode);_,q1,d1=quant32(h1,mode)
  changes[mode]={"changedIntegerCodes":int(np.count_nonzero(q0!=q1)),"changedScaleBlocks":int(np.count_nonzero(d0!=d1)),"totalCodes":q0.size,"totalScaleBlocks":d0.size}
 rec={"status":"ACTUAL_CAPTURE_DIAGNOSTIC_ONLY","modelSHA256":rt.MODEL_SHA,"sourceReceiptSHA256":rt.sha(P/"receipt.json"),"nativeCaptureHashes":{"base":rt.sha(P/"base.bin"),"fitted":rt.sha(P/"fitted.bin")},"hiddenChange":stats(h,h1),"predictedHiddenError":stats(hr,h1),"baseNormError":stats(rms(a[:,6144:]),h),"quantizationChanges":changes,"metrics":rows,"nativeTrainCEDelta":head.ce(z1[tr],y[tr])-head.ce(z[tr],y[tr]),"nativeCalCEDelta":head.ce(z1[cal],y[cal])-head.ce(z[cal],y[cal]),"wallSeconds":time.monotonic()-t,"peakRSSMiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,"newGPUAttempts":0,"fitUpdates":0,"qualification":"NOT_QUALIFIED","heldout":"NOT_READ","limits":"Dequantized head matrix products with source-derived activation scales, not native integer accumulation or exact CUDA dispatch trace. Predicted hidden modes isolate end-to-end reference sensitivity; measured hidden modes isolate head."}
 OUT.mkdir(exist_ok=False);rt.save(OUT/"diagnostic.json",rec)
 print(json.dumps({**rec,"metrics":{k:{n:v for n,v in a.items() if n!="rows"} for k,a in rows.items()}},separators=(",",":")),flush=True)
if __name__=="__main__":main()
