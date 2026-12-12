import pathlib,json,sys,gguf,jinja2
from m173_common import messages
def prepare(model,train,cal,out):
 p=pathlib.Path(out);p.mkdir(exist_ok=True);r=gguf.GGUFReader(model);t=next(x for x in r.tensors if x.name=="blk.27.attn_output.weight");assert list(t.shape)==[4096,2048]
 tpl=r.fields["tokenizer.chat_template"].contents();bos=r.fields["tokenizer.ggml.tokens"].contents(r.fields["tokenizer.ggml.bos_token_id"].contents());j=jinja2.Environment(undefined=jinja2.Undefined).from_string(tpl)
 fam=set()
 for split,file,count in (("train",train,12),("cal",cal,6)):
  rows=json.loads(pathlib.Path(file).read_text());assert len(rows)==count and not fam&{x["family"] for x in rows};fam|={x["family"] for x in rows};manifest=[]
  for x in rows:
   assert x["split"]==split and x["execution"]["status"]=="OBSERVED" and x["execution"]["effects"]==0
   msg=messages(x);prompt=j.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False);target=json.dumps(x["target"],sort_keys=True,separators=(",",":"));full=j.render(messages=msg+[{"role":"assistant","content":target}],tools=None,bos_token=bos,add_generation_prompt=False,enable_thinking=False);assert full==prompt+target+"<|im_end|>\n"
   q=p/(x["id"]+".prompt");u=p/(x["id"]+".full");q.write_text(prompt);u.write_text(full[:-1]);manifest.extend([x["id"],str(q),str(u)])
  (p/(split+".txt")).write_text("\n".join(manifest)+"\n")

if __name__=="__main__":prepare(*sys.argv[1:])
