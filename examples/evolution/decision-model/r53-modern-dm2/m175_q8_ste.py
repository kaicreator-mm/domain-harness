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

# Source-derived activation quantization: CUDA quantize_q8_1, QK=32.
# This emulates MMVQ dequantized product, not an exact CUDA integer accumulator.
def q8(x):
 shape=x.shape;v=x.reshape(*shape[:-1],-1,32);scale=v.abs().amax(-1,keepdim=True)/127
 q=(v/scale.clamp_min(1e-30)).abs().add(.5).floor()*(v.sign())
 y=(q.clamp(-127,127)*scale.half().float()).reshape(shape)
 return x+(y-x).detach() # STE: identity backward, quantized forward
def mm(x,w,mode):return (q8(x) if mode=="q8_ste" else x)@w.T
def replay(z,mode):
 u=rms(z,norm);pr=(u@router.T).sigmoid();ids=(pr+bias).topk(16,dim=-1).indices
 w=pr.gather(1,ids);w=3.66*w/w.sum(-1,keepdim=True).clamp_min(6.103515625e-5)
 rows=[]
 for i in range(z.shape[0]):
  vs=[]
  for e in ids[i].tolist():
   g,v,d=expert(e);vs.append(mm(F.silu(mm(u[i],g,mode))*mm(u[i],v,mode),d,mode))
  rows.append((torch.stack(vs)*w[i,:,None]).sum(0))
 ff=torch.stack(rows)+mm(F.silu(mm(u,sg,mode))*mm(u,su,mode),sd,mode)
 h=rms(z+ff,onorm);return ff,h,mm(h,head,mode),ids
def ce(l,y):return F.cross_entropy(l,y)
def parity(data,mode):
 with torch.no_grad():
  ff,h,l,ids=replay(data["z"],mode);head_only=mm(data["norm"],head,mode)
  norm_only=rms(data["z"]+data["ff"],onorm)
  return {"ffn":err(ff,data["ff"]),"norm":err(h,data["norm"]),"isolatedNativeNorm":err(norm_only,data["norm"]),"isolatedHead":err(head_only,data["logits"]),"logits":err(l,data["logits"]),"nativeCE":float(ce(data["logits"],data["target"])),"replayCE":float(ce(l,data["target"])),"routingSetExact":bool(torch.equal(ids.sort().values,data["top"].sort().values))}
def pred(data,A,B,mode):
 with torch.no_grad():
  z=data["z"]+(data["x"]@A.T)@B.T
  return replay(z,mode)
def adapter(path,A,B):
 w=gguf.GGUFWriter(path,"minicpm5_moe");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",4.)
 w.add_tensor("blk.27.attn_output.weight.lora_a",np.ascontiguousarray(A.numpy(),dtype=np.float32));w.add_tensor("blk.27.attn_output.weight.lora_b",np.ascontiguousarray(B.numpy(),dtype=np.float32));w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
def measure_delta(native,predicted):
 nd=native.flatten();pd=predicted.flatten();n=float(nd.square().mean().sqrt())
 return {"nativeRMS":n,"relativeError":float((nd-pd).square().mean().sqrt())/max(n,1e-12),"cosine":float(F.cosine_similarity(nd[None],pd[None]))}
modes=("fp32","q8_ste")
if sys.argv[4]=="prepare":
 report={m:[parity(d,m) for d in ds] for m in modes}
 for m,rows in report.items():
  for x in rows:x["pass"]=x["logits"]["max"]<=.2 and x["logits"]["rms"]<=.03 and abs(x["nativeCE"]-x["replayCE"])<=.02 and x["routingSetExact"]
 torch.manual_seed(175);A=torch.randn(4,4096)*.01;B=torch.zeros(2048,4,requires_grad=True);d=ds[0]
 loss=ce(replay(d["z"]+(d["x"]@A.T)@B.T,"q8_ste")[2],d["target"]);loss.backward();g=B.grad.detach()
 assert torch.isfinite(g).all() and g.norm()>0
 for label,sign in (("plus",1),("minus",-1)):
  b=sign*.2*g/g.norm();adapter(out/(label+".gguf"),A,b)
  for i,d in enumerate(ds):
   for mode in modes:
    f,h,l,ids=pred(d,A,b,mode)
    f0,h0,l0,_=pred(d,A,torch.zeros_like(b),mode)
    np.savez(out/f"{mode}-{label}-{i}.npz",logit_delta=(l-l0).numpy(),ff_delta=(f-f0).numpy(),norm_delta=(h-h0).numpy(),ids=ids.numpy())
 result={"schema":"dh-m175-prepare/v1","parity":report,"steGradient":{"nonzero":int(torch.count_nonzero(g)),"norm":float(g.norm()),"note":"STE surrogate gradient, no finite-difference exact gradient claim"},"peakRSSMiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024}
 (out/"prepare.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result),flush=True)
elif sys.argv[4]=="compare":
 rows=[];repeat=[]
 for i,d in enumerate(ds):
  a=out/"repeat"/str(i)
  repeat.append({"sequence":i,"logits":err(load(a,"logits").reshape(2,-1),d["logits"]),"ffn":err(load(a,"ffn_out-27"),d["ff"]),"norm":err(load(a,"result_norm"),d["norm"]),"routeExact":bool(torch.equal(load(a,"ffn_moe_topk-27","i32").reshape(2,16).long(),d["top"]))})
 for label in ("plus","minus"):
  for i,d in enumerate(ds):
   a=out/label/str(i);native=load(a,"logits").reshape(2,-1);nf=load(a,"ffn_out-27");nh=load(a,"result_norm");nz=load(a,"ffn_inp-27");ids=load(a,"ffn_moe_topk-27","i32").reshape(2,16).long()
   # Boundary substitution is diagnostic only; not a deployable prediction.
   for mode in modes:
    panel=np.load(out/f"{mode}-{label}-{i}.npz");ld=torch.from_numpy(panel["logit_delta"]);native_delta=native-d["logits"]
    c0=float(ce(d["logits"],d["target"]));nc=float(ce(native,d["target"]))-c0;pc=float(ce(d["logits"]+ld,d["target"]))-c0
    e=measure_delta(native_delta,ld);route=bool(torch.equal(ids.sort().values,torch.from_numpy(panel["ids"]).sort().values))
    with torch.no_grad():
     head_delta=mm(nh,head,mode)-mm(d["norm"],head,mode)
     ff,h,l,_=replay(nz,mode);f0,_,_,_=replay(d["z"],mode)
    row={"mode":mode,"probe":label,"sequence":i,"logitDelta":e,"ffnDelta":measure_delta(nf-d["ff"],torch.from_numpy(panel["ff_delta"])),"normDelta":measure_delta(nh-d["norm"],torch.from_numpy(panel["norm_delta"])),"isolatedNativeInputFFNDelta":measure_delta(nf-d["ff"],ff-f0),"isolatedNativeNormHeadDelta":measure_delta(native_delta,head_delta),"nativeCEDelta":nc,"predictedCEDelta":pc,"routingSetExact":route}
    row["pass"]=e["nativeRMS"]>=.02 and e["relativeError"]<=.25 and e["cosine"]>=.95 and abs(nc-pc)<=.03 and (abs(nc)<=.01 or nc*pc>0) and route;rows.append(row)
 result={"schema":"dh-m175-quantization-aware-delta/v1","repeat":repeat,"repeatPass":all(x["logits"]["max"]<=1e-5 and x["routeExact"] for x in repeat),"rows":rows,"passed":{m:sum(x["pass"] for x in rows if x["mode"]==m) for m in modes},"peakRSSMiB":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,"limits":"Fresh neutral technical sequences only; seq0 sets probe direction, seq1 different sequence. No optimizer or business fit. CPU STE approximation, not native derivative; boundary substitution diagnostic only."}
 (out/"receipt.json").write_text(json.dumps(result,indent=2)+"\n");print(json.dumps(result),flush=True)
else:raise ValueError("mode")
