import pathlib,json,sys,gguf,jinja2
from m173_common import messages
VALUES={"actionIntent":["OBTAIN","VERIFY_FILE","RESOLVE_STATUS","ESCALATE"],"conditionState":["MISSING","SATISFIED","UNCERTAIN"]}
def prepare(model,source,out,split):
 p=pathlib.Path(out);p.mkdir(parents=True,exist_ok=True);r=gguf.GGUFReader(model)
 tpl=r.fields["tokenizer.chat_template"].contents();bos=r.fields["tokenizer.ggml.tokens"].contents(r.fields["tokenizer.ggml.bos_token_id"].contents());j=jinja2.Environment(undefined=jinja2.Undefined).from_string(tpl)
 rows=json.loads(pathlib.Path(source).read_text());assert len(rows)=={"train":12,"cal":6}[split]
 manifest=[];meta=[]
 for x in rows:
  assert x["split"]==split and x["execution"]["status"]=="OBSERVED" and x["execution"]["effects"]==0
  msg=messages(x);prompt=j.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False)
  q=p/(x["id"]+".prompt");q.write_text(prompt)
  choices=[x["target"]]
  for field,values in VALUES.items():
   for value in values:
    d={**x["target"],field:value}
    if d not in choices:choices.append(d)
  assert len(choices)==6
  ids=[]
  for i,d in enumerate(choices):
   id=x["id"]+"-b"+str(i);target=json.dumps(d,sort_keys=True,separators=(",",":"));full=j.render(messages=msg+[{"role":"assistant","content":target}],tools=None,bos_token=bos,add_generation_prompt=False,enable_thinking=False);assert full==prompt+target+"<|im_end|>\n"
   u=p/(id+".full");u.write_text(full[:-1]);manifest.extend([id,str(q),str(u)]);ids.append({"id":id,"value":d,"gold":i==0})
  meta.append({"id":x["id"],"target":x["target"],"branches":ids})
 (p/(split+".txt")).write_text("\n".join(manifest)+"\n");(p/(split+"-meta.json")).write_text(json.dumps(meta,indent=2)+"\n")
if __name__=="__main__":prepare(*sys.argv[1:])
