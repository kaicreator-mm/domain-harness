"""Output-head low-rank adaptation from real frozen-body states and full-vocabulary logits."""
import json,sys,pathlib,hashlib
import numpy as np
import gguf
def sha(p):return hashlib.sha256(pathlib.Path(p).read_bytes()).hexdigest()
def load(base):
 p=pathlib.Path(base); m=np.loadtxt(str(p)+".tsv",delimiter="\t",skiprows=1,dtype=np.int64)
 assert m.shape==(6,4) and np.all(m[:,0]==2048) and np.all(m[:,1]==130560)
 x=np.fromfile(str(p)+".bin",dtype="<f4").reshape(6,2048+130560)
 assert np.isfinite(x).all()
 return x[:,:2048],x[:,2048:],m[:,2]
def ce(z,y):
 z=z-z.max(axis=1,keepdims=True);return float(np.mean(np.log(np.exp(z).sum(axis=1))-z[np.arange(len(y)),y]))
def train(base,out):
 H,Z,Y=load(base);H,Z,Y=H[:4],Z[:4],Y[:4];r=4; rng=np.random.default_rng(165)
 A=(rng.standard_normal((r,H.shape[1]))*.01).astype(np.float32); B=np.zeros((Z.shape[1],r),dtype=np.float32);A0=A.copy()
 before=ce(Z,Y); steps=[]
 # Full-vocabulary teacher-forced CE; exact frozen logits plus BA hidden-state delta.
 for i in range(12):
  u=H@A.T;L=Z+u@B.T;v=L-L.max(axis=1,keepdims=True);P=np.exp(v);P/=P.sum(axis=1,keepdims=True);P[np.arange(len(Y)),Y]-=1;P/=len(Y)
  gB=P.T@u;gA=(P@B).T@H
  assert np.isfinite(gA).all() and np.isfinite(gB).all()
  # global per-tensor gradient clipping; bounded SGD.
  A-=.01*gA/max(1,float(np.linalg.norm(gA)));B-=.15*gB/max(1,float(np.linalg.norm(gB)))
  steps.append(ce(Z+(H@A.T)@B.T,Y))
 assert steps[-1]<before and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0
 out=pathlib.Path(out);np.savez(out/"weights.npz",A=A,B=B)
 w=gguf.GGUFWriter(out/"adapter.gguf","minicpm5_moe");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",float(r))
 w.add_tensor("output.weight.lora_a",A);w.add_tensor("output.weight.lora_b",B);w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
 receipt={"status":"ACTUAL_HEAD_SGD_UPDATE","rank":r,"params":int(A.size+B.size),"updates":12,"trainingRows":4,"technicalProbeRows":2,"initialCE":before,"finalCE":steps[-1],"curve":steps,"deltaANorm":float(np.linalg.norm(A-A0)),"deltaBNorm":float(np.linalg.norm(B)),"adapterSHA256":sha(out/"adapter.gguf"),"weightsSHA256":sha(out/"weights.npz")}
 (out/"fit.json").write_text(json.dumps(receipt,indent=2)+"\n");print(json.dumps(receipt),flush=True)
def check(base,reload,out):
 H,Z,Y=load(base);H1,Z1,Y1=load(reload);assert np.array_equal(Y,Y1)
 p=pathlib.Path(out);w=np.load(p/"weights.npz");expected=Z+(H@w["A"].T)@w["B"].T
 hidden=float(np.max(np.abs(H-H1)));delta=float(np.max(np.abs(Z1-Z)));error=float(np.max(np.abs(expected-Z1)));ref=float(np.max(np.abs(expected-Z)))
 # Re-loading same fixed runtime should retain hidden states and approximately match F32 head delta.
 assert hidden<.02 and delta>.01 and error<max(.08,.02*ref),(hidden,delta,error,ref)
 result={"status":"ACTUAL_ADAPTER_RELOAD_PARITY_PASS","hiddenMaxAbs":hidden,"actualLogitDeltaMaxAbs":delta,"expectedLogitDeltaMaxAbs":ref,"maxAbsPredictedVsReloaded":error,"trainBaseCE":ce(Z[:4],Y[:4]),"trainReloadCE":ce(Z1[:4],Y[:4]),"technicalProbeBaseCE":ce(Z[4:],Y[4:]),"technicalProbeReloadCE":ce(Z1[4:],Y[4:]),"adapterSHA256":sha(p/"adapter.gguf"),"quality":"NOT_EVALUATED"}
 assert result["trainReloadCE"]<result["trainBaseCE"]
 (p/"reload.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result),flush=True)
if __name__=="__main__":
 if sys.argv[1]=="fit":train(*sys.argv[2:])
 else:check(*sys.argv[2:])
