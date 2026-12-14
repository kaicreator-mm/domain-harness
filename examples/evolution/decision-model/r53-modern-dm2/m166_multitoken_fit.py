"""M166 frozen Q4 head-only assistant-token training. No dev input."""
import json,sys,pathlib,hashlib,csv
import numpy as np
import gguf
from m164_model_run import messages
RANK=4; UPDATES=96; BATCH=16
def sha(p):
 h=hashlib.sha256()
 with open(p,"rb") as f:
  for b in iter(lambda:f.read(1048576),b""):h.update(b)
 return h.hexdigest()
def save(p,x):pathlib.Path(p).write_text(json.dumps(x,ensure_ascii=False,indent=2)+"\n")
def render(model,train,cal,out):
 import jinja2
 p=pathlib.Path(out);reader=gguf.GGUFReader(model);template=reader.fields["tokenizer.chat_template"].contents()
 bos=reader.fields["tokenizer.ggml.tokens"].contents(reader.fields["tokenizer.ggml.bos_token_id"].contents())
 assert isinstance(bos,str) and bos
 tpl=jinja2.Environment(undefined=jinja2.Undefined).from_string(template)
 manifest=[];meta=[];families=set()
 for split,file,count in (("train",train,12),("cal",cal,4)):
  rows=json.loads(pathlib.Path(file).read_bytes());assert len(rows)==count
  current={x["family"] for x in rows};assert not current&families;families|=current
  for x in rows:
   assert x["split"]==split and x["execution"]["status"]=="OBSERVED" and x["execution"]["effects"]==0
   msg=messages(x,"D2",x["execution"]["projection"])
   prompt=tpl.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False)
   target=json.dumps(x["target"],ensure_ascii=False,sort_keys=True,separators=(",",":"))
   full=tpl.render(messages=msg+[{"role":"assistant","content":target}],tools=None,bos_token=bos,add_generation_prompt=False,enable_thinking=False)
   assert full==prompt+target+"<|im_end|>\n",(x["id"],repr(full[-50:]))
   full=full[:-1];q=p/(x["id"]+".prompt");t=p/(x["id"]+".full");q.write_text(prompt);t.write_text(full)
   manifest.extend([x["id"],str(q),str(t)]);meta.append({"id":x["id"],"split":split,"family":x["family"],"promptSha256":sha(q),"fullSha256":sha(t),"targetSha256":hashlib.sha256(target.encode()).hexdigest()})
 (p/"manifest.txt").write_text("\n".join(manifest)+"\n");save(p/"render.json",{"schema":"dh-m166-render/v1","templateSha256":hashlib.sha256(template.encode()).hexdigest(),"bos":bos,"rows":meta})
def load(prefix,renderfile):
 rows=list(csv.DictReader(open(str(prefix)+".tsv"),delimiter="\t"));assert 0<len(rows)<=2400
 meta=json.loads(pathlib.Path(renderfile).read_text());splits={x["id"]:x["split"] for x in meta["rows"]};assert set(x["row"] for x in rows)==set(splits)
 groups={}
 for x in rows:
  assert int(x["dim"])==2048 and int(x["vocab"])==130560
  groups.setdefault(x["row"],[]).append(x)
 for k,g in groups.items():
  start=int(g[0]["promptTokens"]);end=int(g[0]["sequenceTokens"])
  assert [int(x["position"]) for x in g]==list(range(start,end))
  assert all(int(x["promptTokens"])==start and int(x["sequenceTokens"])==end for x in g)
 shape=(len(rows),2048+130560);assert pathlib.Path(str(prefix)+".bin").stat().st_size==np.prod(shape)*4
 x=np.memmap(str(prefix)+".bin",dtype="<f4",mode="r",shape=shape)
 y=np.array([int(z["target"]) for z in rows]);assert np.all((y>=0)&(y<130560))
 tr=np.array([i for i,z in enumerate(rows) if splits[z["row"]]=="train"]);ca=np.array([i for i,z in enumerate(rows) if splits[z["row"]]=="cal"]);assert len(tr)>12 and len(ca)>4 and len(tr)+len(ca)==len(rows)
 return x,y,tr,ca,rows
def measure(x,y,idx,A=None,B=None):
 loss=0.
 for i in range(0,len(idx),BATCH):
  sel=idx[i:i+BATCH];h=x[sel,:2048];z=x[sel,2048:].copy()
  if A is not None:z+=(h@A.T)@B.T
  z-=z.max(axis=1,keepdims=True);loss+=float(np.sum(np.log(np.exp(z).sum(axis=1))-z[np.arange(len(sel)),y[sel]]))
 return loss/len(idx)
def fit(base,renderfile,out):
 x,y,tr,ca,rows=load(base,renderfile);rng=np.random.default_rng(166);A=(rng.standard_normal((RANK,2048))*.01).astype(np.float32);B=np.zeros((130560,RANK),np.float32);A0=A.copy()
 before=measure(x,y,tr);cal0=measure(x,y,ca);curve=[];order=rng.permutation(tr);offset=0
 for i in range(UPDATES):
  if offset+BATCH>len(order):order=rng.permutation(tr);offset=0
  sel=order[offset:offset+BATCH];offset+=BATCH;h=x[sel,:2048];z=x[sel,2048:].copy();u=h@A.T;z+=u@B.T
  z-=z.max(axis=1,keepdims=True);v=np.exp(z);v/=v.sum(axis=1,keepdims=True);v[np.arange(len(sel)),y[sel]]-=1;v/=len(sel)
  gB=v.T@u;gA=(v@B).T@h;assert np.isfinite(gA).all() and np.isfinite(gB).all()
  A-=.01*gA/max(1,float(np.linalg.norm(gA)));B-=.15*gB/max(1,float(np.linalg.norm(gB)))
  if (i+1)%24==0:curve.append({"step":i+1,"trainCE":measure(x,y,tr,A,B)})
 after=measure(x,y,tr,A,B);cal1=measure(x,y,ca,A,B)
 assert after<before and np.linalg.norm(A-A0)>0 and np.linalg.norm(B)>0
 p=pathlib.Path(out);np.savez(p/"weights.npz",A=A,B=B);w=gguf.GGUFWriter(p/"adapter.gguf","minicpm5_moe");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",float(RANK));w.add_tensor("output.weight.lora_a",A);w.add_tensor("output.weight.lora_b",B);w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
 result={"schema":"dh-m166-fit/v1","status":"ACTUAL_DOMAIN_HEAD_FIT","rank":RANK,"params":int(A.size+B.size),"updates":UPDATES,"batch":BATCH,"trainRows":12,"calRows":4,"trainTokens":len(tr),"calTokens":len(ca),"promptSupervisedTokens":0,"trainBaseCE":before,"trainAdaptedCE":after,"calBaseCE":cal0,"calAdaptedCE":cal1,"curve":curve,"deltaANorm":float(np.linalg.norm(A-A0)),"deltaBNorm":float(np.linalg.norm(B)),"adapterSHA256":sha(p/"adapter.gguf"),"captureSha256":sha(str(base)+".bin"),"metaSha256":sha(str(base)+".tsv"),"calSelection":False,"devRead":False}
 save(p/"fit.json",result);print(json.dumps(result),flush=True)
def check(base,reload,renderfile,out):
 x,y,tr,ca,rows=load(base,renderfile);x1,y1,tr1,ca1,rows1=load(reload,renderfile);assert rows==rows1 and np.array_equal(y,y1)
 p=pathlib.Path(out);w=np.load(p/"weights.npz");A=w["A"];B=w["B"];hidden=delta=err=ref=0.
 for j in range(0,len(y),BATCH):
  h=x[j:j+BATCH,:2048];z=x[j:j+BATCH,2048:];h1=x1[j:j+BATCH,:2048];z1=x1[j:j+BATCH,2048:];d=(h@A.T)@B.T
  hidden=max(hidden,float(np.max(np.abs(h-h1))));delta=max(delta,float(np.max(np.abs(z1-z))));err=max(err,float(np.max(np.abs(z+d-z1))));ref=max(ref,float(np.max(np.abs(d))))
 assert hidden<.02 and delta>.01 and err<max(.08,.02*ref),(hidden,delta,err,ref)
 result={"status":"ACTUAL_DOMAIN_ADAPTER_RELOAD_PASS","hiddenMaxAbs":hidden,"actualLogitDeltaMaxAbs":delta,"expectedLogitDeltaMaxAbs":ref,"maxAbsPredictedVsReloaded":err,"trainReloadCE":measure(x1,y,tr),"calReloadCE":measure(x1,y,ca),"adapterSHA256":sha(p/"adapter.gguf"),"quality":"NOT_EVALUATED"}
 assert result["trainReloadCE"]<measure(x,y,tr);save(p/"reload.json",result);print(json.dumps(result),flush=True)
if __name__=="__main__":globals()[sys.argv[1]](*sys.argv[2:])
