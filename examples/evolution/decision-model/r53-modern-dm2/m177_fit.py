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

# Train/cal only; each choice has a single assistant letter + EOG, confirmed in native tokenization.
import subprocess,os,hashlib
import m154_runtime as rt
inp=pathlib.Path(sys.argv[4]);binary=inp/"capture"
def readset(root,split):
 meta=json.loads((inp/(split+"-meta.json")).read_text());d=rows(root)
 assert len(meta)==len(d)
 for x,m in zip(d,meta):
  assert x["id"]==m["id"] and x["n"]==2
  x.update(m);x["letterToken"]=int(x["target"][0])
  for k in ("x","z","ff","norm","logits","top","target"):x[k]=x[k][:1]
  x["n"]=1
 return d
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def native(name,split,adapterPath="-",scale=1):
 root=out/name;root.mkdir(parents=True,exist_ok=False);error=None
 with rt.lease() as initial:
  start=time.monotonic()
  with (root/"gpu.csv").open("w") as g,(root/"run.log").open("wb") as log:
   mon=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=g,stderr=subprocess.DEVNULL)
   try:subprocess.run([str(binary),str(model),str(inp/(split+".txt")),str(root/"raw"),str(adapterPath),str(scale)],stdout=log,stderr=subprocess.STDOUT,check=True,timeout=180)
   except Exception as e:error=repr(e)
   finally:rt.stop(mon)
  mem=[int(x) for x in (root/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(mem,default=initial["usedMiB"]);clean=rt.memory()["usedMiB"]<100
 result={"name":name,"split":split,"error":error,"peakMiB":peak,"headroomMiB":rt.headroom(initial,peak),"wallSeconds":time.monotonic()-start,"cleanUnload":clean,"adapterSHA256":None if adapterPath=="-" else sha(adapterPath),"scale":scale}
 result["pass"]=not error and clean and result["headroomMiB"]>=1024
 result["rawHashes"]={str(f.relative_to(root)):sha(f) for f in sorted((root/"raw").rglob("*")) if f.is_file()}
 rt.atomic(root/"receipt.json",result);print("NATIVE="+json.dumps({k:v for k,v in result.items() if k!="rawHashes"}),flush=True)
 assert result["pass"],error
 return readset(root/"raw",split),result
def logits(d,kind,A,B):
 if kind=="head":return d["logits"]+(d["norm"]@A.T)@B.T,d["top"]
 return replay(d["z"]+(d["x"]@A.T)@B.T)
def candidates(l,d):return l[0,tokenIDs[:len(d["choices"])]]
def objective(c,label):return F.cross_entropy(c[None],torch.tensor([label]))
def metrics(ds,kind=None,A=None,B=None):
 vals=[]
 with torch.no_grad():
  for d in ds:
   l,ids=logits(d,kind,A,B) if kind else (d["logits"],d["top"])
   c=candidates(l,d);label=d.get("label");v={"id":d["id"],"field":d["field"],"row":d["row"],"choice":d["choices"][int(c.argmax())],"scores":c.tolist()}
   if label is not None:
    other=torch.cat((c[:label],c[label+1:]));v.update(loss=float(objective(c,label)),margin=float(c[label]-other.max()),correct=int(c.argmax())==label)
   vals.append(v)
 r={"rows":vals}
 if "label" in ds[0]:
  r.update(loss=sum(x["loss"] for x in vals)/len(vals),margin=sum(x["margin"] for x in vals)/len(vals),correct=sum(x["correct"] for x in vals))
 return r
def parity(base,actual,kind,A,B):
 assert [d["id"] for d in base]==[d["id"] for d in actual]
 stats=[]
 with torch.no_grad():
  for d,a in zip(base,actual):
   assert d["letterToken"]==a["letterToken"];l,ids=logits(d,kind,A,B)
   e=err(l,a["logits"]);e["routeExact"]=bool(torch.equal(ids.sort().values,a["top"].sort().values));e["candidateMax"]=float((candidates(l,d)-candidates(a["logits"],a)).abs().max());e["id"]=d["id"]
   e["pass"]=e["max"]<=.2 and e["rms"]<=.03 and e["candidateMax"]<=.08 and e["routeExact"];stats.append(e)
 return {"pass":all(x["pass"] for x in stats),"max":max(x["max"] for x in stats),"candidateMax":max(x["candidateMax"] for x in stats),"rows":stats}
def zero_check(base,zero):
 assert [d["id"] for d in base]==[d["id"] for d in zero]
 es=[err(d["logits"],a["logits"])["max"] for d,a in zip(base,zero)]
 route=all(torch.equal(d["top"],a["top"]) for d,a in zip(base,zero))
 return {"max":max(es),"routeExact":route,"pass":max(es)<=1e-5 and route}
def summary(m):return {k:v for k,v in m.items() if k!="rows"}
if __name__=="__main__":
 assert not (inp/"dev-meta.json").exists()
 pins=rt.verified_assets(rt.M/"acquire-03.json",rt.R/"build-01.json");tech=rt.read(pathlib.Path("m158-attempt2-technical-receipt.json"));assert all(tech[k]==v for k,v in pins.items())
 train=readset(src/"train","train");cal=readset(src/"cal","cal")
 # Verify all four letter IDs from actual teacher forcing, with stable context and no collisions.
 tokenIDs=[]
 for label in range(4):
  seen={d["letterToken"] for d in train+cal if d["label"]==label};assert len(seen)==1,(label,seen);tokenIDs.append(seen.pop())
 assert len(set(tokenIDs))==4
 # Confirm IDs decode to exact ASCII choices, not whitespace or multi-token aliases.
 vocab=r.fields["tokenizer.ggml.tokens"];assert [vocab.contents(t) for t in tokenIDs]==list("ABCD")
 report={"schema":"dh-m177-margin-fit/v1","tokenIDs":tokenIDs,"pins":pins,"baseTrain":metrics(train),"baseCal":metrics(cal),"routes":{}}
 rt.atomic(out/"base.json",report);print("BASE="+json.dumps({"tokenIDs":tokenIDs,"train":summary(report["baseTrain"]),"cal":summary(report["baseCal"])}),flush=True)
 for kind,width,dim,name in [("head",2048,130560,"output.weight"),("internal",4096,2048,"blk.27.attn_output.weight")]:
  torch.manual_seed(177);A=torch.randn(4,width)*.01;B=torch.zeros(dim,4);folder=out/kind;folder.mkdir()
  route={"baseParityTrain":parity(train,train,kind,A,B),"baseParityCal":parity(cal,cal,kind,A,B),"steps":[],"acceptedSteps":0,"accepted":False}
  report["routes"][kind]=route
  if not route["baseParityTrain"]["pass"] or not route["baseParityCal"]["pass"]:continue
  best=report["baseTrain"]["loss"];final=None
  for step in range(1,4):
   a=A.detach().clone().requires_grad_(True);b=B.detach().clone().requires_grad_(True)
   for d in train:
    l,_=logits(d,kind,a,b);c=candidates(l,d);(objective(c,d["label"])/len(train)).backward()
   ga=a.grad.detach();gb=b.grad.detach();assert torch.isfinite(ga).all() and torch.isfinite(gb).all() and gb.norm()>0
   da=-.04*ga/ga.norm() if ga.norm()>0 else torch.zeros_like(ga);db=-.3*gb/gb.norm()
   aa=(A+da).detach();bb=(B+db).detach();path=folder/("step"+str(step)+".gguf");adapter(path,aa,bb,name)
   actual,rr=native(kind+"-step"+str(step),"train",path);nativeM=metrics(actual);predM=metrics(train,kind,aa,bb);pa=parity(train,actual,kind,aa,bb)
   accepted=pa["pass"] and nativeM["loss"]<best-1e-5
   item={"step":step,"gradA":float(ga.norm()),"gradB":float(gb.norm()),"nonzeroA":int(torch.count_nonzero(ga)),"nonzeroB":int(torch.count_nonzero(gb)),"deltaA":float(da.norm()),"deltaB":float(db.norm()),"native":nativeM,"predicted":predM,"parity":pa,"accepted":accepted,"nativeReceipt":rr["name"]+"/receipt.json","adapterSHA256":sha(path)}
   route["steps"].append(item);print("STEP="+json.dumps({"kind":kind,"step":step,"native":summary(nativeM),"predicted":summary(predM),"parity":pa["pass"],"max":pa["max"],"candidateMax":pa["candidateMax"],"gradA":item["gradA"],"gradB":item["gradB"],"accepted":accepted}),flush=True)
   rt.atomic(out/"fit-progress.json",report)
   if not accepted:break
   A,B=aa,bb;best=nativeM["loss"];route["acceptedSteps"]+=1;final=path
  if final is None:continue
  finalPath=folder/"adapter.gguf";finalPath.write_bytes(final.read_bytes());np.savez(folder/"factors.npz",A=A.numpy(),B=B.numpy())
  actual,rr=native(kind+"-cal","cal",finalPath);m=metrics(actual);pa=parity(cal,actual,kind,A,B)
  z,zr=native(kind+"-zero","cal",finalPath,0);zc=zero_check(cal,z)
  route.update(cal=m,calParity=pa,zero=zc,adapterSHA256=sha(finalPath),accepted=pa["pass"] and zc["pass"] and m["loss"]<=report["baseCal"]["loss"]+.02)
  print("FINAL="+json.dumps({"kind":kind,"steps":route["acceptedSteps"],"cal":summary(m),"parity":pa["pass"],"max":pa["max"],"zero":zc,"accepted":route["accepted"]}),flush=True)
  rt.atomic(out/"fit-progress.json",report)
 report["peakRSSMiB"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024;rt.atomic(out/"fit.json",report)
