"""Generic canonical JSON input preparation; workflow adapter owns message and label construction."""
import pathlib,json,sys,gguf,jinja2
from semantic_recipe import alternatives
from recipe_admission import decide
def prepare(model,source,out,split,config):
 assert decide(config["scope"])["train"] and split in ("train","cal")
 p=pathlib.Path(out);p.mkdir(parents=True,exist_ok=True);r=gguf.GGUFReader(model)
 tpl=r.fields["tokenizer.chat_template"].contents();bos=r.fields["tokenizer.ggml.tokens"].contents(r.fields["tokenizer.ggml.bos_token_id"].contents());j=jinja2.Environment(undefined=jinja2.Undefined).from_string(tpl)
 rows=json.loads(pathlib.Path(source).read_text());assert len(rows)==config["counts"][split];manifest=[];meta=[]
 assert len({x["id"] for x in rows})==len(rows)
 for x in rows:
  assert x["split"]==split and x["effects"]==0 and x["sourceReceipt"] and x["pair"]
  assert x["id"] and all(c in "abcdefghijklmnopqrstuvwxyz0123456789-" for c in x["id"])
  msg=x["messages"];assert isinstance(msg,list) and [m["role"] for m in msg]==["system","user"]
  prompt=j.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False)
  q=p/(x["id"]+".prompt");q.write_text(prompt);ids=[]
  for i,d in enumerate(alternatives(x["target"],config["fields"])):
   id=x["id"]+"-b"+str(i);target=json.dumps(d,sort_keys=True,separators=(",",":"));full=j.render(messages=msg+[{"role":"assistant","content":target}],tools=None,bos_token=bos,add_generation_prompt=False,enable_thinking=False);assert full==prompt+target+"<|im_end|>\n"
   u=p/(id+".full");u.write_text(full[:-1]);manifest.extend([id,str(q),str(u)]);ids.append({"id":id,"value":d,"gold":i==0})
  meta.append({"id":x["id"],"target":x["target"],"pair":x["pair"],"branches":ids})
 (p/(split+".txt")).write_text("\n".join(manifest)+"\n");(p/(split+"-meta.json")).write_text(json.dumps(meta,indent=2)+"\n")
if __name__=="__main__":prepare(*sys.argv[1:5],json.loads(pathlib.Path(sys.argv[5]).read_text()))
