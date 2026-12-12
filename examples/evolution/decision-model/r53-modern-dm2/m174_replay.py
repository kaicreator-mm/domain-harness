"""M174: frozen-prefix replay of last-block MoE with exact captured boundary.
CPU autograd against GGUF dequantized weights, NOT CUDA backprop.
Technical probes only; no M173 train/dev, business qualification, or model adoption.
"""
import sys,pathlib,json,time,resource
import numpy as np,torch,gguf
from gguf.quants import dequantize
from torch.nn import functional as F
torch.set_num_threads(4)
model,src,out=map(pathlib.Path,sys.argv[1:4]);out.mkdir(exist_ok=False)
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
report={"schema":"dh-m174-replay/v1","backend":"CPU torch float32; V100 captured quantized boundary","thresholds":{"logitMax":.2,"logitRMS":.03,"ceAbs":.02,"routingSetExact":True},"parity":[]}
for data in ds:
 with torch.no_grad():ff,h,l,ids=replay(data["z"])
 m={"ff":err(ff,data["ff"]),"norm":err(h,data["norm"]),"logits":err(l,data["logits"]),"nativeCE":float(ce(data["logits"],data["target"])),"replayCE":float(ce(l,data["target"])),"routingSetExact":bool(torch.equal(ids.sort().values,data["top"].sort().values))}
 m["pass"]=m["logits"]["max"]<=.2 and m["logits"]["rms"]<=.03 and abs(m["nativeCE"]-m["replayCE"])<=.02 and m["routingSetExact"];report["parity"].append(m)
report["parityPass"]=all(x["pass"] for x in report["parity"])
# Actual autograd technical gradient probe, no deployable fit if parity fails.
torch.manual_seed(174);A=torch.nn.Parameter(torch.randn(4,4096)*.01);B=torch.nn.Parameter(torch.zeros(2048,4));data=ds[0]
def loss():return ce(replay(data["z"]+(data["x"]@A.T)@B.T)[2],data["target"])
v=loss();v.backward();g=B.grad.detach().clone();idx=np.unravel_index(int(g.abs().argmax()),tuple(g.shape));eps=.001
with torch.no_grad():
 B[idx]+=eps;plus=float(loss());B[idx]-=2*eps;minus=float(loss());B[idx]+=eps
fd=(plus-minus)/(2*eps);report["gradient"]={"loss":float(v.detach()),"nonzero":int(torch.count_nonzero(g)),"norm":float(g.norm()),"maxCoordinate":list(map(int,idx)),"analytic":float(g[idx]),"finiteDifference":fd,"absError":abs(fd-float(g[idx]))}
report["gradient"]["pass"]=bool(torch.isfinite(g).all()) and float(g.norm())>0 and abs(fd-float(g[idx]))<=max(.002,.05*abs(float(g[idx])))
report["expertsDequantized"]=len(experts);report["peakRSSMiB"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
report["status"]="TECHNICAL_PARITY_AND_GRADIENT_PASS" if report["parityPass"] and report["gradient"]["pass"] else "TECHNICAL_GATE_FAIL_NO_FIT"
(out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
