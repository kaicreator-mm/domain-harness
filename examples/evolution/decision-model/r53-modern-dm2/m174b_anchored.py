"""M174: frozen-prefix replay of last-block MoE with exact captured boundary.
CPU autograd against GGUF dequantized weights, NOT CUDA backprop.
Technical probes only; no M173 train/dev, business qualification, or model adoption.
"""
import sys,pathlib,json,time,resource
import numpy as np,torch,gguf
from gguf.quants import dequantize
from torch.nn import functional as F
torch.set_num_threads(4)
model,src,out=map(pathlib.Path,sys.argv[1:4]);out.mkdir(exist_ok=True)
r=gguf.GGUFReader(str(model));ts={t.name:t for t in r.tensors}
def wt(n,idx=None):
 t=ts[n]; a=t.data if idx is None else t.data[idx]
 return torch.from_numpy(np.array(dequantize(a,t.tensor_type),dtype=np.float32,copy=True))
def rms(x,w):return x*torch.rsqrt(x.square().mean(-1,keepdim=True)+1e-6)*w
def load(d,n,kind="f32"):
 s={x.split()[0]:list(map(int,x.split()[1:])) for x in (d/"shape.tsv").read_text().splitlines()}
 a=np.fromfile(d/(n+"."+kind),dtype=np.float32 if kind=="f32" else np.int32)
 if n in s:a=a.reshape(tuple(reversed(s[n]))).squeeze((0,1)) if s[n][2:]==[1,1] else a.reshape(tuple(reversed(s[n]))).squeeze(0)
 return torch.from_numpy(a.copy())
def err(a,b):
 d=(a-b).detach();return {"max":float(d.abs().max()),"rms":float(d.square().mean().sqrt())}
p="blk.27."
router=wt(p+"ffn_gate_inp.weight");bias=wt(p+"exp_probs_b.bias");norm=wt(p+"ffn_norm.weight");onorm=wt("output_norm.weight")
sg=wt(p+"ffn_gate_shexp.weight");su=wt(p+"ffn_up_shexp.weight");sd=wt(p+"ffn_down_shexp.weight");head=wt("output.weight")
assert head.shape==(130560,2048) and router.shape==(160,2048)
ds=[]
for d in [src/"0",src/"1"]:
 pos=load(d,"positions","i32").long();x=load(d,"attn_gated-27")[pos];z=load(d,"ffn_inp-27");top=load(d,"ffn_moe_topk-27","i32").reshape(2,16).long()
 ds.append(dict(x=x,z=z,top=top,ff=load(d,"ffn_out-27"),norm=load(d,"result_norm"),logits=load(d,"logits").reshape(2,-1),target=load(d,"target","i32").long()))
experts={}
def expert(e):
 if e not in experts:experts[e]=tuple(wt(p+"ffn_"+k+"_exps.weight",e) for k in ("gate","up","down"))
 return experts[e]
def replay(z):
 u=rms(z,norm);pr=(u@router.T).sigmoid();ids=(pr+bias).topk(16,dim=-1).indices
 w=pr.gather(1,ids);w=3.66*w/w.sum(-1,keepdim=True).clamp_min(6.103515625e-5)
 rows=[]
 for i in range(z.shape[0]):
  vs=[]
  for e in ids[i].tolist():
   g,v,d=expert(e);vs.append((F.silu(u[i]@g.T)*(u[i]@v.T))@d.T)
  rows.append((torch.stack(vs)*w[i,:,None]).sum(0))
 ff=torch.stack(rows)+(F.silu(u@sg.T)*(u@su.T))@sd.T
 h=rms(z+ff,onorm);return ff,h,h@head.T,ids
def ce(l,y):return F.cross_entropy(l,y)

# Anchored *surrogate*, not native parity at zero: test nonzero perturbations.
def predict(data,A,B):
 with torch.no_grad():
  f0,h0,_,_=replay(data["z"]);z=data["z"]+(data["x"]@A.T)@B.T
  f,h,_,ids=replay(z)
  h=rms(z+data["ff"]+(f-f0),onorm)
  base=rms(data["z"]+data["ff"],onorm)
  return data["logits"]+(h-base)@head.T,ids
def write_adapter(path,A,B):
 w=gguf.GGUFWriter(path,"minicpm5_moe");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",4.)
 w.add_tensor("blk.27.attn_output.weight.lora_a",np.ascontiguousarray(A.numpy(),dtype=np.float32))
 w.add_tensor("blk.27.attn_output.weight.lora_b",np.ascontiguousarray(B.numpy(),dtype=np.float32))
 w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
if sys.argv[4]=="prepare":
 torch.manual_seed(174);A=torch.randn(4,4096)*.01;B=torch.zeros(2048,4,requires_grad=True)
 d=ds[0];v=ce(replay(d["z"]+(d["x"]@A.T)@B.T)[2],d["target"]);v.backward();g=B.grad.detach()
 # Fixed signed perturbations around zero, no search, not fitted candidate.
 for label,sign in (("plus",1),("minus",-1)):
  b=sign*.2*g/g.norm();write_adapter(out/(label+".gguf"),A,b)
  for i,d in enumerate(ds):
   l,ids=predict(d,A,b);np.savez(out/f"{label}-{i}.npz",logits=l.numpy(),ids=ids.numpy())
 print("PROBE_ADAPTERS_PREPARED",flush=True)
elif sys.argv[4]=="compare":
 reports=[]
 for label in ("plus","minus"):
  for i,d in enumerate(ds):
   actual=out/label/str(i)
   a=load(actual,"logits").reshape(2,-1);ids=load(actual,"ffn_moe_topk-27","i32").reshape(2,16).long()
   pp=np.load(out/f"{label}-{i}.npz");pred=torch.from_numpy(pp["logits"]);pi=torch.from_numpy(pp["ids"])
   nd=(a-d["logits"]).flatten();pd=(pred-d["logits"]).flatten()
   nativeRMS=float(nd.square().mean().sqrt());relative=float((nd-pd).square().mean().sqrt())/max(nativeRMS,1e-12);cos=float(F.cosine_similarity(nd[None],pd[None]))
   c0=float(ce(d["logits"],d["target"]));nc=float(ce(a,d["target"]))-c0;pc=float(ce(pred,d["target"]))-c0
   ok=nativeRMS>=.02 and relative<=.25 and cos>=.95 and abs(nc-pc)<=.03 and (abs(nc)<=.01 or nc*pc>0) and torch.equal(ids.sort().values,pi.sort().values)
   reports.append({"probe":label,"sequence":i,"nativeDeltaRMS":nativeRMS,"relativeDeltaError":relative,"cosine":cos,"nativeCEDelta":nc,"predictedCEDelta":pc,"routingSetExact":bool(torch.equal(ids.sort().values,pi.sort().values)),"pass":bool(ok)})
 result={"schema":"dh-m174b-anchored-perturbation/v1","status":"SCOPED_PERTURBATION_PREDICTION_PASS" if all(x["pass"] for x in reports) else "PERTURBATION_GATE_FAIL","reports":reports,"allPass":all(x["pass"] for x in reports),"peakRSSMiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,"limits":"Anchored surrogate, not exact Q4 differentiable forward. Two technical sequences, no business fit or dev access. Original M174 parity failure unchanged."}
 (out/"receipt.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result),flush=True)
else:raise ValueError("mode")
