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
def err(a,b):
 d=(a-b).detach();return {"max":float(d.abs().max()),"rms":float(d.square().mean().sqrt())}
p="blk.27."
router=wt(p+"ffn_gate_inp.weight");bias=wt(p+"exp_probs_b.bias");norm=wt(p+"ffn_norm.weight");onorm=wt("output_norm.weight")
sg=wt(p+"ffn_gate_shexp.weight");su=wt(p+"ffn_up_shexp.weight");sd=wt(p+"ffn_down_shexp.weight");head=wt("output.weight")
assert head.shape==(130560,2048) and router.shape==(160,2048)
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

def rows(root):
 out=[]
 for line in (root/"rows.tsv").read_text().splitlines():
  name,n,prompt=line.split("\t");n=int(n);d=root/name
  def f(k,w):return torch.from_numpy(np.fromfile(d/(k+".f32"),np.float32).reshape(n,w).copy())
  def i(k,w):return torch.from_numpy(np.fromfile(d/(k+".i32"),np.int32).reshape(-1,w).copy()).long()
  g=i("geometry",1).flatten();assert g[0]==1 and g.max()<=2 and g.sum()==n and n>0
  out.append(dict(id=name,x=f("x",4096),z=f("z",2048),ff=f("ff",2048),norm=f("norm",2048),logits=f("logits",130560),top=i("top",16),target=i("target",1).flatten(),n=n))
 return out
def replay(z):
 u=rms(z,norm);pr=(u@router.T).sigmoid();ids=(pr+bias).topk(16,dim=-1).indices
 w=pr.gather(1,ids);w=3.66*w/w.sum(-1,keepdim=True).clamp_min(6.103515625e-5)
 # Group by actual expert to reuse the same dequantized weights across tokens.
 ff=torch.zeros_like(z)
 for e in ids.unique().tolist():
  loc=(ids==e).nonzero();ix=loc[:,0];j=loc[:,1];g,v,d=expert(e);a=u[ix]
  value=mm(F.silu(mm(a,g,"q8_ste"))*mm(a,v,"q8_ste"),d,"q8_ste")
  ff=ff.index_add(0,ix,value*w[ix,j,None])
 ff=ff+mm(F.silu(mm(u,sg,"q8_ste"))*mm(u,su,"q8_ste"),sd,"q8_ste")
 h=rms(z+ff,onorm);return mm(h,head,"q8_ste"),ids
def ce(l,y):return F.cross_entropy(l,y,reduction="sum")
def adapter(path,A,B,name):
 w=gguf.GGUFWriter(path,"minicpm5_moe");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",4.)
 w.add_tensor(name+".lora_a",np.ascontiguousarray(A.detach().numpy(),dtype=np.float32));w.add_tensor(name+".lora_b",np.ascontiguousarray(B.detach().numpy(),dtype=np.float32));w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
def evaluate(data,kind,A,B,save=None):
 n=0;actual=0.;predict=0.;stats=[]
 with torch.no_grad():
  for d in data:
   if kind=="internal":l,ids=replay(d["z"]+(d["x"]@A.T)@B.T)
   else:l=d["logits"]+(d["norm"]@A.T)@B.T;ids=d["top"]
   n+=d["n"];actual+=float(ce(d["logits"],d["target"]));predict+=float(ce(l,d["target"]))
   e=err(l,d["logits"]);e["ceAbs"]=abs(float(ce(l,d["target"])-ce(d["logits"],d["target"])))/d["n"];e["routeExact"]=bool(torch.equal(ids.sort().values,d["top"].sort().values));stats.append({"id":d["id"],**e})
   if save is not None:np.savez(save/(d["id"]+".npz"),logits=l.numpy(),ids=ids.numpy())
 return {"tokens":n,"nativeCE":actual/n,"replayCE":predict/n,"rows":stats}
def admission(s):return all(x["max"]<=.2 and x["rms"]<=.03 and x["ceAbs"]<=.02 and x["routeExact"] for x in s["rows"])
if sys.argv[4]=="fit":
 train=rows(src/"train");cal=rows(src/"cal");assert len(train)==12 and len(cal)==6
 assert not (src/"dev").exists()
 torch.manual_seed(176)
 zA=torch.randn(4,4096)*.01;zB=torch.zeros(2048,4)
 baseTrain=evaluate(train,"internal",zA,zB);baseCal=evaluate(cal,"internal",zA,zB)
 report={"schema":"dh-m176-fit/v1","baseTrain":baseTrain,"baseCal":baseCal,"internalAdmission":admission(baseTrain) and admission(baseCal),"routes":{}}
 (out/"geometry.json").write_text(json.dumps(report,indent=2)+"\n");print("GEOMETRY="+json.dumps({k:v for k,v in report.items() if k!="routes"}),flush=True)
 for kind,width,dim,name in [("head",2048,130560,"output.weight"),("internal",4096,2048,"blk.27.attn_output.weight")]:
  if kind=="internal" and not report["internalAdmission"]:continue
  torch.manual_seed(176);A=torch.randn(4,width)*.01;B=torch.zeros(dim,4,requires_grad=True);N=sum(d["n"] for d in train)
  for d in train:
   if kind=="internal":l,_=replay(d["z"]+(d["x"]@A.T)@B.T)
   else:l=d["logits"]+(d["norm"]@A.T)@B.T
   (ce(l,d["target"])/N).backward()
  grad=B.grad.detach().clone();assert torch.isfinite(grad).all() and grad.norm()>0
  # Fixed normalized single update, no calibration or dev optimization.
  new=(-.2*grad/grad.norm()).detach();assert new.norm()<=.200001
  folder=out/kind;folder.mkdir();adapter(folder/"adapter.gguf",A,new,name)
  np.savez(folder/"factors.npz",A=A.numpy(),B=new.numpy())
  (folder/"train").mkdir();(folder/"cal").mkdir()
  tr=evaluate(train,kind,A,new,folder/"train");ca=evaluate(cal,kind,A,new,folder/"cal")
  report["routes"][kind]={"updates":1,"gradNorm":float(grad.norm()),"nonzeroGradient":int(torch.count_nonzero(grad)),"updateNorm":float(new.norm()),"train":{k:v for k,v in tr.items() if k!="rows"},"cal":{k:v for k,v in ca.items() if k!="rows"}}
  print("FIT_ROUTE="+json.dumps({kind:report["routes"][kind]}),flush=True)
 report["peakRSSMiB"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024
 (out/"fit.json").write_text(json.dumps(report,indent=2)+"\n")
elif sys.argv[4]=="score":
 report=json.loads((out/"fit.json").read_text());rout={}
 for kind,fit in report["routes"].items():
  parts={}
  for split in ("train","cal"):
   data=rows(src/split);actual=rows(out/kind/("native-"+split));assert [d["id"] for d in data]==[d["id"] for d in actual]
   n=0;base=adapt=pred=0.;stats=[]
   for d,a in zip(data,actual):
    q=np.load(out/kind/split/(d["id"]+".npz"));l=torch.from_numpy(q["logits"]);ids=torch.from_numpy(q["ids"])
    assert torch.equal(d["target"],a["target"]);n+=d["n"];base+=float(ce(d["logits"],d["target"]));adapt+=float(ce(a["logits"],a["target"]));pred+=float(ce(l,d["target"]))
    e=err(l,a["logits"]);e["ceAbs"]=abs(float(ce(l,d["target"])-ce(a["logits"],a["target"])))/d["n"];e["routeExact"]=bool(torch.equal(ids.sort().values,a["top"].sort().values));stats.append({"id":d["id"],**e})
   parts[split]={"tokens":n,"baseCE":base/n,"adaptedCE":adapt/n,"predictedCE":pred/n,"rows":stats,"parityPass":all(x["max"]<=.2 and x["rms"]<=.03 and x["ceAbs"]<=.02 and x["routeExact"] for x in stats)}
  rout[kind]={"parts":parts,"accepted":parts["train"]["parityPass"] and parts["cal"]["parityPass"] and parts["train"]["adaptedCE"]<parts["train"]["baseCE"] and parts["cal"]["adaptedCE"]<=parts["cal"]["baseCE"]+.02}
 result={"schema":"dh-m176-native-reload/v1","routes":rout,"limit":"One normalized B update; A fixed. No qualification."};(out/"score.json").write_text(json.dumps(result,indent=2)+"\n");print("SCORE="+json.dumps(result),flush=True)
else:raise ValueError("mode")
