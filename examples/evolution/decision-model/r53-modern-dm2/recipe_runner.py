import sys,pathlib,json,time,resource
from semantic_recipe import selection,branch_scores,branch_objective,centered_change,train_gate,cal_gate
from recipe_contract import validate_config,verify_panels,require,sha as file_sha
import m154_runtime as rt
import numpy as np,torch,gguf
from gguf.quants import dequantize
from torch.nn import functional as F
torch.set_num_threads(4)
model,src,out=map(pathlib.Path,sys.argv[1:4]);inp=pathlib.Path(sys.argv[4]);binary=inp/"capture"
config=validate_config(json.loads(pathlib.Path(sys.argv[5]).read_text()));verify_panels(inp,config)
require(model.resolve()==rt.MODEL.resolve(),"MODEL_PATH_PIN")
pins=rt.verified_assets(rt.M/"acquire-03.json",rt.R/"build-01.json");tech=rt.read(pathlib.Path("m158-attempt2-technical-receipt.json"));require(all(tech[k]==v for k,v in pins.items()),"RUNTIME_PIN")
base_receipt=rt.read(src/"receipt.json");require(base_receipt["status"]=="PASS" and base_receipt["captureSHA256"]==config["captureSHA256"] and all(base_receipt[k]==v for k,v in pins.items()),"BASE_RECEIPT")
if config["mode"]=="TRAIN":require(base_receipt["trainCalHashes"]=={s:config["splitPins"][s]["inputSHA256"] for s in ("train","cal")},"BASE_PANEL_PIN")
else:require(file_sha(src/"receipt.json")==config["historicalReceiptSHA256"],"HISTORICAL_RECEIPT_PIN")
require(bool(base_receipt["artifacts"]) and all(file_sha(src/f)==h for f,h in base_receipt["artifacts"].items()),"BASE_RAW_HASHES")
out.mkdir(exist_ok=True)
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

# Train/cal only; native canonical JSON semantic branches.
import subprocess,os,hashlib


def readset(root,split):
 meta=json.loads((inp/(split+"-meta.json")).read_text());raw={x["id"]:x for x in rows(root)}
 result=[]
 for m in meta:
  branches=[{**raw.pop(b["id"]),**b} for b in m["branches"]]
  groups,layout=selection(m,{b["id"]:b["target"].tolist() for b in branches})
  for b in branches:
   spec=layout[b["id"]];b["fullN"]=b["n"];b["originalTarget"]=b["target"].tolist()
   for key in ("x","z","ff","norm","logits","top","target"):b[key]=b[key][spec["keep"]]
   b["spans"]=spec["spans"];b["n"]=spec["n"]
  result.append({"id":m["id"],"branches":branches,"groups":groups,"pair":m["pair"]})
 assert not raw
 return result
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

scores_for=branch_scores
def forward(row,kind=None,A=None,B=None):
 return {b["id"]:logits(b,kind,A,B)[0] if kind else b["logits"] for b in row["branches"]}
objective=branch_objective
def metric(ds,kind=None,A=None,B=None):
 vals=[]
 with torch.no_grad():
  for row in ds:
   l=forward(row,kind,A,B);s=scores_for(row,l);fields={}
   for k,v in s.items():fields[k]={"scores":v.tolist(),"correct":int(v.argmax())==0,"margin":float(v[0]-v[1:].max()),"loss":float(F.cross_entropy(v[None],torch.zeros(1,dtype=torch.long)))}
   gold=row["branches"][0];vals.append({"id":row["id"],"pair":row["pair"],"fields":fields,"joint":all(f["correct"] for f in fields.values()),"goldCE":float(ce(l[gold["id"]],gold["target"]))/gold["n"]})
 pairs={}
 for x in vals:pairs.setdefault(x["pair"],[]).append(x["joint"])
 assert all(len(v)==config["pairSize"] for v in pairs.values())
 fields=[f for x in vals for f in x["fields"].values()]
 return {"rows":vals,"loss":sum(f["loss"] for f in fields)/len(fields),"margin":sum(f["margin"] for f in fields)/len(fields),"correct":sum(f["correct"] for f in fields),"joint":sum(x["joint"] for x in vals),"paired":sum(all(v) for v in pairs.values()),"goldCE":sum(x["goldCE"] for x in vals)/len(vals)}
def summary(m):return {k:v for k,v in m.items() if k!="rows"}
change=centered_change
def parity(base,actual,kind,A,B):
 assert len(base)==len(actual)
 stats=[]
 with torch.no_grad():
  for d,a in zip(base,actual):
   assert d["id"]==a["id"] and len(d["branches"])==len(a["branches"]);ls={};ns={}
   for b,c in zip(d["branches"],a["branches"]):
    assert b["id"]==c["id"] and torch.equal(b["target"],c["target"]) and b["spans"]==c["spans"]
    l,ids=logits(b,kind,A,B);ls[b["id"]]=l;ns[b["id"]]=c["logits"]
    e=err(l,c["logits"]);e["routeExact"]=bool(torch.equal(ids.sort().values,c["top"].sort().values));e["id"]=b["id"];stats.append(e)
   p=scores_for(d,ls);q=scores_for(a,ns);delta=max(float((p[k]-q[k]).abs().max()) for k in p)
   stats[-1]["branchScoreMax"]=delta
 return {"pass":all(x["max"]<=.2 and x["rms"]<=.03 and x["routeExact"] and x.get("branchScoreMax",0)<=.08 for x in stats),"max":max(x["max"] for x in stats),"branchScoreMax":max(x.get("branchScoreMax",0) for x in stats),"rows":stats}
def zero_check(base,zero):
 es=[];route=True
 for d,a in zip(base,zero):
  assert d["id"]==a["id"]
  for b,c in zip(d["branches"],a["branches"]):
   es.append(err(b["logits"],c["logits"])["max"]);route=route and torch.equal(b["top"],c["top"])
 return {"max":max(es),"routeExact":route,"pass":max(es)<=1e-5 and route}
gate=train_gate
if __name__=="__main__":
 require(config["mode"]=="TRAIN","REPLAY_ONLY_NO_FIT")
 assert not (inp/"dev-meta.json").exists() and not (inp/"dev.json").exists()
 train=readset(src/"train","train");cal=readset(src/"cal","cal");assert len(train)==config["counts"]["train"] and len(cal)==config["counts"]["cal"]
 spans={s:[{"id":x["id"],"branches":[{k:b[k] for k in ("id","value","originalTarget","spans","fullN","n")} for b in x["branches"]]} for x in ds] for s,ds in (("train",train),("cal",cal))}
 rt.atomic(out/"spans.json",spans)
 report={"schema":"dh-reusable-json-branch-fit/v1","pins":pins,"baseTrain":metric(train),"baseCal":metric(cal),"routes":{}}
 rt.atomic(out/"base.json",report);print("BASE="+json.dumps({"train":summary(report["baseTrain"]),"cal":summary(report["baseCal"]),"branchCount":sum(len(x["branches"]) for x in train+cal),"selectedTokens":sum(b["n"] for x in train+cal for b in x["branches"])}),flush=True)
 for routeName,kind,width,dim,name in [("head-ce","head",2048,130560,"output.weight"),("head","head",2048,130560,"output.weight"),("internal","internal",4096,2048,"blk.27.attn_output.weight")]:
  torch.manual_seed(config["seed"]);A=torch.randn(4,width)*.01;B=torch.zeros(dim,4);folder=out/routeName;folder.mkdir()
  route={"baseParityTrain":parity(train,train,kind,A,B),"baseParityCal":parity(cal,cal,kind,A,B),"steps":[],"acceptedSteps":0,"accepted":False};report["routes"][routeName]=route
  if not route["baseParityTrain"]["pass"] or not route["baseParityCal"]["pass"]:continue
  prev=report["baseTrain"];final=None
  for step in range(1,config["steps"]+1):
   a=A.detach().clone().requires_grad_(True);b=B.detach().clone().requires_grad_(True)
   for row in train:
    if routeName=="head-ce":
     g=row["branches"][0];l,_=logits(g,kind,a,b);loss=ce(l,g["target"])/g["n"]
    else:loss=objective(scores_for(row,forward(row,kind,a,b)))
    (loss/len(train)).backward()
   ga=a.grad.detach();gb=b.grad.detach();assert torch.isfinite(ga).all() and torch.isfinite(gb).all() and gb.norm()>0
   da=-config["aStep"]*ga/ga.norm() if ga.norm()>0 else torch.zeros_like(ga);db=-config["bStep"]*gb/gb.norm()
   accepted=False
   for trial,factor in enumerate(config["backtracking"],1):
    aa=(A+factor*da).detach();bb=(B+factor*db).detach();tag=routeName+"-s"+str(step)+"-t"+str(trial)
    pm=metric(train,kind,aa,bb);pc=change(prev,pm);item={"step":step,"trial":trial,"factor":factor,"gradA":float(ga.norm()),"gradB":float(gb.norm()),"predicted":summary(pm),"predictedChange":pc,"accepted":False}
    if pc["rms"]>.75 or pc["max"]>2.:
     item["reason"]="PREDICTED_TRUST_REGION";route["steps"].append(item);print("TRIAL="+json.dumps({"kind":routeName,**item}),flush=True);continue
    path=folder/(tag+".gguf");adapter(path,aa,bb,name)
    actual,rr=native(tag,"train",path);nm=metric(actual);pa=parity(train,actual,kind,aa,bb);nc=change(prev,nm);accepted=pa["pass"] and nc["rms"]<=.75 and nc["max"]<=2 and gate(prev,nm)
    item.update(native=summary(nm),nativeChange=nc,parity=pa,accepted=accepted,reason="ACCEPT" if accepted else "NATIVE_GATE",nativeReceipt=rr["name"]+"/receipt.json",adapterSHA256=sha(path))
    route["steps"].append(item);print("TRIAL="+json.dumps({"kind":routeName,**{k:v for k,v in item.items() if k!="parity"},"parity":pa["pass"],"parityMax":pa["max"],"branchScoreMax":pa["branchScoreMax"]}),flush=True);rt.atomic(out/"fit-progress.json",report)
    if accepted:A,B=aa,bb;prev=nm;route["acceptedSteps"]+=1;final=path;break
   if not accepted:break
  if final is None:continue
  finalPath=folder/"adapter.gguf";finalPath.write_bytes(final.read_bytes());np.savez(folder/"factors.npz",A=A.numpy(),B=B.numpy())
  actual,rr=native(routeName+"-cal","cal",finalPath);m=metric(actual);pa=parity(cal,actual,kind,A,B)
  z,zr=native(routeName+"-zero","cal",finalPath,0);zc=zero_check(cal,z);bc=report["baseCal"]
  cg=cal_gate(bc,m)
  route.update(cal=m,calParity=pa,zero=zc,adapterSHA256=sha(finalPath),calGate=cg,accepted=pa["pass"] and zc["pass"] and cg)
  print("FINAL="+json.dumps({"kind":routeName,"steps":route["acceptedSteps"],"cal":summary(m),"calGate":cg,"parity":pa["pass"],"zero":zc,"accepted":route["accepted"]}),flush=True);rt.atomic(out/"fit-progress.json",report)
 report["peakRSSMiB"]=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024;rt.atomic(out/"fit.json",report)
