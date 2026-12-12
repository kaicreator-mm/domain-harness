import pathlib,sys,os,json,csv,time,resource,hashlib
import numpy as np,gguf
from gguf.quants import dequantize
V=pathlib.Path.home()/".cache/domain-harness/v01110"
P=V/"r54-g12-a06-panel/attempt-01"
OUT=pathlib.Path(__file__).resolve().parent
sys.path.insert(0,str(V/"r54-g12-a04-a05/bundle-01"))
import r54_native_gemma_bos as rt
t=time.monotonic()
r=json.loads((P/"receipt.json").read_bytes())
assert r["status"]=="TECH_PASS" and len(r["files"])==38 and all(rt.sha(P/k)==v for k,v in r["files"].items())
assert rt.sha(P/"receipt.json")=="ea1ecf57c28196312eec2752a9eefdf7d1c4ee33c78805a08e61a14e16209e37"
assert rt.sha(P/"signal.json")=="53b1395cc5670ee5fdd85f14b3e9aa2117353ab49777602a1ed05c05e1004a91"
sig=json.loads((P/"signal.json").read_bytes()); assert sig["status"]=="TRAIN_SIGNAL_PASS" and sig["nonSaturatedFirst"]==4 and sig["calLogitsReadForSelection"]==0
assert rt.sha(rt.MODEL)==rt.MODEL_SHA
assert rt.sha(V/"r54-g12-a06-preflight/diagnostic-01/diagnostic.json")=="079da2466f433c6a09cd643f4d85f36d8ac6df03e70f36440a7a5a14637603ca"
rd=gguf.GGUFReader(str(rt.MODEL)); ts={x.name:x for x in rd.tensors}
assert tuple(ts["blk.47.ffn_down.weight"].shape)==(15360,3840) and "output.weight" not in ts
eps=float(rd.fields["gemma4.attention.layer_norm_rms_epsilon"].contents()); cap=float(rd.fields["gemma4.final_logit_softcapping"].contents())
def weight(n):return np.asarray(dequantize(ts[n].data,ts[n].tensor_type),np.float32).reshape(-1)
w=weight("blk.47.post_ffw_norm.weight"); o=weight("output_norm.weight"); scale=weight("blk.47.layer_output_scale.weight")
raw=np.fromfile(P/"capture.bin",dtype="<f4").reshape(19,3840+262144)
h,z=raw[:,:3840],raw[:,3840:]
x,f,a,l=np.split(np.fromfile(P/"internal.bin",dtype="<f4").reshape(19,26880),[15360,19200,23040],axis=1)
rows=list(csv.DictReader((P/"capture.tsv").open(),delimiter="\t")); y=np.array([int(r["target"]) for r in rows]); tr=np.array([i for i,r in enumerate(rows) if r["row"].startswith("T")]); cal=np.array([i for i,r in enumerate(rows) if r["row"].startswith("C")])
assert len(tr)==12 and len(cal)==7 and not set(tr)&set(cal)
def norm(v,w):return v/np.sqrt(np.mean(v*v,axis=1,keepdims=True)+eps)*w
def back(g,v,w):
 q=g*w; inv=1/np.sqrt(np.mean(v*v,axis=1,keepdims=True)+eps)
 return q*inv-v*np.mean(q*v,axis=1,keepdims=True)*inv**3
def quant(v):
 u=v.reshape(-1,32); d=np.max(np.abs(u),axis=1,keepdims=True)/np.float32(127); q=np.divide(u,d,out=np.zeros_like(u),where=d!=0)
 return (np.copysign(np.floor(np.abs(q)+.5),q).clip(-127,127)*d).reshape(v.shape)
def soft(p):return cap*np.tanh(p/cap)
def ce(z,y):
 a=z-z.max(1,keepdims=True);return float(np.mean(np.log(np.exp(a).sum(1))-a[np.arange(len(y)),y]))
assert np.max(np.abs((a+norm(f,w))*scale-l))<1e-4
T=ts["token_embd.weight"];assert T.tensor_type.name=="Q6_K"
W=np.empty((262144,3840),np.float32)
for i in range(0,len(W),2048):W[i:i+2048]=dequantize(T.data[i:i+2048],T.tensor_type)
baseq=quant(norm((a+norm(f,w))*scale,o))@W.T
base=soft(baseq)
base_rms=float(np.sqrt(np.mean((base-z)**2)));assert base_rms<.001
rng=np.random.default_rng(391);A=(rng.standard_normal((4,15360))*.01).astype(np.float32);B=np.zeros((3840,4),np.float32);A0=A.copy()
def pred(ids):
 v=f[ids]+(x[ids]@A.T)@B.T; l2=(a[ids]+norm(v,w))*scale
 q=quant(norm(l2,o))@W.T
 return z[ids]+(soft(q)-base[ids]),v,l2,q
train0=ce(z[tr],y[tr]);cal0=ce(z[cal],y[cal]);curve=[];grad=[]
for i in range(8):
 p,v,l2,q=pred(tr); p=p-p.max(1,keepdims=True);p=np.exp(p);p/=p.sum(1,keepdims=True);p[np.arange(len(tr)),y[tr]]-=1;p/=len(tr)
 g=back(back((p*(1-np.tanh(q/cap)**2))@W,l2,o)*scale,v,w)
 ga=(g@B).T@x[tr];gb=g.T@(x[tr]@A.T)
 na,nb=float(np.linalg.norm(ga)),float(np.linalg.norm(gb));assert np.isfinite(ga).all() and np.isfinite(gb).all()
 A-=.002*ga/max(1,na);B-=.02*gb/max(1,nb)
 curve.append(ce(pred(tr)[0],y[tr]));grad.append([na,nb]);print("step",i+1,curve[-1],flush=True)
p,v,l2,q=pred(np.arange(19))
np.savez(OUT/"factors.npz",A=A,B=B)
np.savez(OUT/"prediction.npz",logits=p,ffn=v,layer=l2)
writer=gguf.GGUFWriter(OUT/"adapter.gguf","gemma4");writer.add_type("adapter");writer.add_string("adapter.type","lora");writer.add_float32("adapter.lora.alpha",4.)
writer.add_tensor("blk.47.ffn_down.weight.lora_a",A);writer.add_tensor("blk.47.ffn_down.weight.lora_b",B)
writer.write_header_to_file();writer.write_kv_data_to_file();writer.write_tensors_to_file();writer.close()
signal_rms=float(np.sqrt(np.mean((p-z)**2)))
ok=curve[-1]<train0 and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0 and signal_rms>=.001
rec=dict(status="CPU_FIT_PASS_NATIVE_PENDING" if ok else "CPU_FIT_NEGATIVE_NATIVE_NOT_ADMITTED",sourcePanelReceiptSHA256=rt.sha(P/"receipt.json"),sourceSignalSHA256=rt.sha(P/"signal.json"),parameters=A.size+B.size,updates=8,trainPositions=12,calPositions=7,trainCE=[train0,curve[-1]],calCE=[cal0,ce(p[cal],y[cal])],curve=curve,gradientNorms=grad,deltaANorm=float(np.linalg.norm(A-A0)),deltaBNorm=float(np.linalg.norm(B)),fullVocab=262144,baseLogitRMS=base_rms,predictedDeltaRMS=signal_rms,wallSeconds=time.monotonic()-t,peakRSSMiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,baseSHA256=rt.sha(rt.MODEL),files={p.name:rt.sha(p) for p in OUT.iterdir() if p.is_file() and p.name!="fit.log"},native="NOT_RUN",business="NOT_RUN",qualification="NOT_QUALIFIED",heldout="NOT_READ")
assert rec["baseSHA256"]==rt.MODEL_SHA
rt.save(OUT/"fit.json",rec);print(json.dumps(rec),flush=True)
sys.exit(0 if ok else 1)

