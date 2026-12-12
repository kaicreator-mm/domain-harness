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
 u=v.reshape(-1,32); d=np.max(np.abs(u),axis=1,keepdims=True)/np.float32(127); q=np.divide(u,d,out=np.zeros_like(u),where=d!=0)
 return (np.copysign(np.floor(np.abs(q)+.5),q).clip(-127,127)*d).reshape(v.shape)
def soft(p):return cap*np.tanh(p/cap)
def ce(z,y):
 a=z-z.max(1,keepdims=True);return float(np.mean(np.log(np.exp(a).sum(1))-a[np.arange(len(y)),y]))
assert np.max(np.abs((a+norm(f,w))*scale-l))<1e-4

T=ts["token_embd.weight"];assert T.tensor_type.name=="Q6_K"
n=norm((a+norm(f,w))*scale,o)
print("hidden reconstructed RMS",float(np.sqrt(np.mean((n-h)**2))),flush=True)
ids=np.array([0,19,39,59,79,99,119,139,157])
# Actual logits sampled at evenly spaced vocabulary IDs, plus all target IDs.
cols=np.unique(np.concatenate([np.arange(0,262144,31),y]))
W=np.asarray(dequantize(T.data[cols],T.tensor_type),np.float32)
expected=z[np.ix_(ids,cols)]
for label,act in [("Q8_0",quant(n[ids])),("F32",n[ids]),("F16",n[ids].astype(np.float16).astype(np.float32)),("CAPTURE_H",h[ids]),("CAPTURE_H_Q8",quant(h[ids]))]:
 for wt,mat in [("F32",W),("F16",W.astype(np.float16).astype(np.float32))]:
  d=soft(act@mat.T)-expected
  print(label,wt,"RMS",float(np.sqrt(np.mean(d*d))),"rowRMS",np.sqrt(np.mean(d*d,axis=1)).tolist(),flush=True)
print("target ids",ids.tolist(),"sample vocab",len(cols),flush=True)
