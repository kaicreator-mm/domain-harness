import pathlib,sys,os,json,csv,time,resource,hashlib
import numpy as np,gguf
from gguf.quants import dequantize
V=pathlib.Path.home()/".cache/domain-harness/v01110"
P=V/"r55-adapt04-capture-01"
OUT=pathlib.Path(sys.argv[1]);OUT.mkdir(parents=True,exist_ok=False)
sys.path.insert(0,str(V/"r54-g12-a04-a05/bundle-01"))
import r54_native_gemma_bos as rt
t=time.monotonic()
r=json.loads((P/"receipt.json").read_bytes())
assert r["status"]=="CAPTURE_RESOURCE_PASS_SIGNAL_PENDING" and all(rt.sha(P/k)==v for k,v in r["files"].items())
assert rt.sha(P/"receipt.json")=="ff3d218ac42617469f40e14b18d66f3ea39344c347de2a2220a21ac7b4d8a8b5"
assert rt.sha(P/"signal.json")=="097e3a7b7f147e39ce9c66caa922e70cf34da21df5fa3ddda5e3b26dbb56f9a9"
sig=json.loads((P/"signal.json").read_bytes());assert sig["status"]=="TRAIN_SIGNAL_PASS" and sig["positions"]==158 and sig["nonSaturatedInterior"]>=8 and sig["groupsWithSignal"]==2 and sig["nativeTokenParity"] and not sig["evaluationLabelsRead"]
assert rt.sha(rt.MODEL)==rt.MODEL_SHA
rd=gguf.GGUFReader(str(rt.MODEL)); ts={x.name:x for x in rd.tensors}
assert tuple(ts["blk.47.ffn_down.weight"].shape)==(15360,3840) and "output.weight" not in ts
eps=float(rd.fields["gemma4.attention.layer_norm_rms_epsilon"].contents()); cap=float(rd.fields["gemma4.final_logit_softcapping"].contents())
def weight(n):return np.asarray(dequantize(ts[n].data,ts[n].tensor_type),np.float32).reshape(-1)
w=weight("blk.47.post_ffw_norm.weight"); o=weight("output_norm.weight"); scale=weight("blk.47.layer_output_scale.weight")
raw=np.fromfile(P/"capture.bin",dtype="<f4").reshape(158,3840+262144)
h,z=raw[:,:3840],raw[:,3840:]
x,f,a,l=np.split(np.fromfile(P/"internal.bin",dtype="<f4").reshape(158,26880),[15360,19200,23040],axis=1)
rows=list(csv.DictReader((P/"capture.tsv").open(),delimiter="\t")); y=np.array([int(r["target"]) for r in rows]); tr=np.array([i for i,r in enumerate(rows) if r["row"].startswith("T")]); cal=np.array([],dtype=int)
assert len(tr)==158 and len(rows)==158 and not len(cal)
def norm(v,w):return v/np.sqrt(np.mean(v*v,axis=1,keepdims=True)+eps)*w
def back(g,v,w):
 q=g*w; inv=1/np.sqrt(np.mean(v*v,axis=1,keepdims=True)+eps)
 return q*inv-v*np.mean(q*v,axis=1,keepdims=True)*inv**3
def quant(v):
 return v.astype(np.float16).astype(np.float32)
def soft(p):return cap*np.tanh(p/cap)
def ce(z,y):
 a=z-z.max(1,keepdims=True);return float(np.mean(np.log(np.exp(a).sum(1))-a[np.arange(len(y)),y]))
assert np.max(np.abs((a+norm(f,w))*scale-l))<1e-4
T=ts["token_embd.weight"];assert T.tensor_type.name=="Q6_K"
W=np.empty((262144,3840),np.float32)
for i in range(0,len(W),2048):W[i:i+2048]=dequantize(T.data[i:i+2048],T.tensor_type).astype(np.float16).astype(np.float32)
baseq=quant(norm((a+norm(f,w))*scale,o))@W.T
base=soft(baseq)
base_rms=float(np.sqrt(np.mean((base-z)**2)));print("full vocab base RMS",base_rms,flush=True);assert base_rms<.001
rng=np.random.default_rng(391);A=(rng.standard_normal((4,15360))*.01).astype(np.float32);B=np.zeros((3840,4),np.float32);A0=A.copy()
def pred(ids):
 v=f[ids]+(x[ids]@A.T)@B.T; l2=(a[ids]+norm(v,w))*scale
 q=quant(norm(l2,o))@W.T
 return z[ids]+(soft(q)-base[ids]),v,l2,q
train0=ce(z[tr],y[tr]);curve=[];grad=[]
for i in range(8):
 p,v,l2,q=pred(tr); p=p-p.max(1,keepdims=True);p=np.exp(p);p/=p.sum(1,keepdims=True);p[np.arange(len(tr)),y[tr]]-=1;p/=len(tr)
 g=back(back((p*(1-np.tanh(q/cap)**2))@W,l2,o)*scale,v,w)
 ga=(g@B).T@x[tr];gb=g.T@(x[tr]@A.T)
 na,nb=float(np.linalg.norm(ga)),float(np.linalg.norm(gb));assert np.isfinite(ga).all() and np.isfinite(gb).all()
 A-=.002*ga/max(1,na);B-=.02*gb/max(1,nb)
 curve.append(ce(pred(tr)[0],y[tr]));grad.append([na,nb]);print("step",i+1,curve[-1],flush=True)
p,v,l2,q=pred(np.arange(158))
np.savez(OUT/"factors.npz",A=A,B=B)
np.savez(OUT/"prediction.npz",logits=p,ffn=v,layer=l2)
writer=gguf.GGUFWriter(OUT/"adapter.gguf","gemma4");writer.add_type("adapter");writer.add_string("adapter.type","lora");writer.add_float32("adapter.lora.alpha",4.)
writer.add_tensor("blk.47.ffn_down.weight.lora_a",A);writer.add_tensor("blk.47.ffn_down.weight.lora_b",B)
writer.write_header_to_file();writer.write_kv_data_to_file();writer.write_tensors_to_file();writer.close()
signal_rms=float(np.sqrt(np.mean((p-z)**2)))
ok=curve[-1]<train0 and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0 and signal_rms>=.001
rec=dict(status="CPU_FIT_PASS_NATIVE_PENDING" if ok else "CPU_FIT_NEGATIVE_NATIVE_NOT_ADMITTED",sourcePanelReceiptSHA256=rt.sha(P/"receipt.json"),sourceSignalSHA256=rt.sha(P/"signal.json"),parameters=A.size+B.size,updates=8,trainPositions=158,calPositions=0,trainCE=[train0,curve[-1]],calCE=None,curve=curve,gradientNorms=grad,deltaANorm=float(np.linalg.norm(A-A0)),deltaBNorm=float(np.linalg.norm(B)),fullVocab=262144,baseLogitRMS=base_rms,predictedDeltaRMS=signal_rms,wallSeconds=time.monotonic()-t,peakRSSMiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,baseSHA256=rt.sha(rt.MODEL),files={p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file() and p.name!="fit.log"},native="NOT_RUN",business="NOT_RUN",qualification="NOT_QUALIFIED",heldout="NOT_READ",evaluationLabelsRead=False,scope="ADAPT04_TRAIN_ONLY_BOUNDED_FIT",projection="DEQUANTIZED_Q6_K_ROUNDED_FP16_WEIGHT_AND_ACTIVATION_STE_F32_ACCUMULATION",priorFitAttempt="ZERO_UPDATES_BASE_LOGIT_PARITY_FAILURE")
assert rec["baseSHA256"]==rt.MODEL_SHA
rt.save(OUT/"fit.json",rec);print(json.dumps(rec),flush=True)
sys.exit(0 if ok else 1)

