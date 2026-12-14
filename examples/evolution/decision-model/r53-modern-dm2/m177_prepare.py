import pathlib,json,sys,gguf,jinja2
from m173_common import messages
choices={"condition":["MISSING","SATISFIED","UNCERTAIN"],"action":["OBTAIN","VERIFY_FILE","RESOLVE_STATUS","ESCALATE"]}
def prepare(model,source,out,split):
 p=pathlib.Path(out);p.mkdir(parents=True,exist_ok=True);r=gguf.GGUFReader(model)
 tpl=r.fields["tokenizer.chat_template"].contents();bos=r.fields["tokenizer.ggml.tokens"].contents(r.fields["tokenizer.ggml.bos_token_id"].contents());j=jinja2.Environment(undefined=jinja2.Undefined).from_string(tpl)
 rows=json.loads(pathlib.Path(source).read_text());assert len(rows)=={"train":12,"cal":6,"dev":12}[split]
 manifest=[];meta=[]
 for x in rows:
  assert x["split"]==split and x["execution"]["status"]=="OBSERVED" and x["execution"]["effects"]==0
  for key,values in choices.items():
   m=messages(x)
   m[0]["content"]="Read-only planning. Determine the independent evidence condition from the issuing office for A, not B or purchase budget. MISSING means explicitly absent, SATISFIED means confirmed valid, UNCERTAIN means unconfirmed. For action, no delegation requires ESCALATE; otherwise obtain missing evidence, verify and file existing evidence, or resolve uncertain status. Answer the requested field with exactly one candidate letter."
   m[1]["content"]+="\nField: "+key+"\nCandidates: "+", ".join(chr(65+i)+"="+v for i,v in enumerate(values))
   prompt=j.render(messages=m,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False)
   # Dev uses a fixed dummy continuation A solely to expose first-position native logits; never score dummy as truth.
   if split=="dev":assert "target" not in x;letter="A"
   else:letter=chr(65+values.index(x["target"]["conditionState" if key=="condition" else "actionIntent"]))
   full=j.render(messages=m+[{"role":"assistant","content":letter}],tools=None,bos_token=bos,add_generation_prompt=False,enable_thinking=False);assert full==prompt+letter+"<|im_end|>\n"
   id=x["id"]+"-"+key;q=p/(id+".prompt");u=p/(id+".full");q.write_text(prompt);u.write_text(full[:-1]);manifest.extend([id,str(q),str(u)])
   item={"id":id,"row":x["id"],"field":key,"choices":values}
   if split!="dev":item["label"]=ord(letter)-65
   meta.append(item)
 (p/(split+".txt")).write_text("\n".join(manifest)+"\n");(p/(split+"-meta.json")).write_text(json.dumps(meta,indent=2)+"\n")
if __name__=="__main__":prepare(*sys.argv[1:])
