import pathlib,json,sys,hashlib
import numpy as np
import gguf,jinja2
from m173_common import messages
def make_directions():
 rng=np.random.default_rng(173)
 return (rng.standard_normal((16,4096))/64).astype(np.float32),(rng.standard_normal((2048,16))*.025).astype(np.float32)
def merge_factors(A,B,c):
 assert A.shape==(16,4096) and B.shape==(2048,16) and c.shape==(16,) and np.isfinite(c).all() and np.max(np.abs(c))<=3
 return A,np.ascontiguousarray(B*c)
def write_adapter(path,A,B,rank):
 w=gguf.GGUFWriter(path,"minicpm5_moe");w.add_type("adapter");w.add_string("adapter.type","lora");w.add_float32("adapter.lora.alpha",float(rank));w.add_tensor("blk.27.attn_output.weight.lora_a",np.ascontiguousarray(A,dtype=np.float32));w.add_tensor("blk.27.attn_output.weight.lora_b",np.ascontiguousarray(B,dtype=np.float32));w.write_header_to_file();w.write_kv_data_to_file();w.write_tensors_to_file();w.close()
def prepare(model,train,cal,out):
 p=pathlib.Path(out);r=gguf.GGUFReader(model);t=next(x for x in r.tensors if x.name=="blk.27.attn_output.weight");assert list(t.shape)==[4096,2048]
 tpl=r.fields["tokenizer.chat_template"].contents();bos=r.fields["tokenizer.ggml.tokens"].contents(r.fields["tokenizer.ggml.bos_token_id"].contents());j=jinja2.Environment(undefined=jinja2.Undefined).from_string(tpl)
 fam=set()
 for split,file,count in (("train",train,18),("cal",cal,6)):
  rows=json.loads(pathlib.Path(file).read_text());assert len(rows)==count and not fam&{x["family"] for x in rows};fam|={x["family"] for x in rows};manifest=[]
  for x in rows:
   assert x["split"]==split and x["execution"]["status"]=="OBSERVED" and x["execution"]["effects"]==0
   msg=messages(x);prompt=j.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False);target=json.dumps(x["target"],sort_keys=True,separators=(",",":"));full=j.render(messages=msg+[{"role":"assistant","content":target}],tools=None,bos_token=bos,add_generation_prompt=False,enable_thinking=False);assert full==prompt+target+"<|im_end|>\n"
   q=p/(x["id"]+".prompt");u=p/(x["id"]+".full");q.write_text(prompt);u.write_text(full[:-1]);manifest.extend([x["id"],str(q),str(u)])
  (p/(split+".txt")).write_text("\n".join(manifest)+"\n")
 A,B=make_directions();np.savez(p/"directions.npz",A=A,B=B)
 for i in range(16):write_adapter(p/f"basis{i}.gguf",A[i:i+1],B[:,i:i+1],1)
def merge(out,fit):
 p=pathlib.Path(out);x=json.loads(pathlib.Path(fit).read_text());w=np.load(p/"directions.npz");c=np.array(x["scales"],dtype=np.float32);assert x["trainCE"]<x["baseTrainCE"] and np.any(c!=0),"NO_GAIN"
 A,B=merge_factors(w["A"],w["B"],c);write_adapter(p/"adapter.gguf",A,B,16);print("ADAPTER_SHA256="+hashlib.sha256((p/"adapter.gguf").read_bytes()).hexdigest(),flush=True)
if __name__=="__main__":globals()[sys.argv[1]](*sys.argv[2:])
