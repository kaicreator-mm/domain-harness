"""R5.4 CPM15 neutral CPU-only exact GGUF template and native vocabulary compiler.
No llama_context, generation, domain data, or fit. Historical A04 performance is separate.
"""
import json, pathlib, hashlib, sys, subprocess, os, copy
import gguf, jinja2
from r54_neutral_compile import ROWS, compile_rows, self_test
def sha(p):
 h=hashlib.sha256()
 with open(p,'rb') as f:
  for b in iter(lambda:f.read(8*1024*1024),b''):h.update(b)
 return h.hexdigest()
def require(ok,msg):
 if not ok:raise ValueError(msg)
def main():
 model,probe,out=map(pathlib.Path,sys.argv[1:4])
 require(model.stat().st_size==9115883936 and sha(model)=="658e7b698a9ad0a7bd061b9a676a48c5c6acc0cf8bb98e327d6b3c8b306cf523","MODEL_PIN")
 out.mkdir(parents=True,exist_ok=False)
 r=gguf.GGUFReader(model);f=r.fields
 template=f["tokenizer.chat_template"].contents()
 bos=f["tokenizer.ggml.tokens"].contents(f["tokenizer.ggml.bos_token_id"].contents())
 j=jinja2.Environment(undefined=jinja2.Undefined).from_string(template)
 paths=[];derivation=[]
 for row in ROWS:
  msg=[{"role":"user","content":row["user"]}]
  kw=dict(tools=None,bos_token=bos,enable_thinking=False)
  prompt=j.render(messages=msg,add_generation_prompt=True,**kw)
  hist=j.render(messages=msg+[{"role":"assistant","content":row["answer"]}],add_generation_prompt=False,**kw)
  require(hist==prompt+row["answer"]+"<|im_end|>\n","TEMPLATE_HISTORY")
  require(prompt.startswith(bos) and prompt.count(bos)==1,"BOS_RENDER")
  for name,s in [("prompt",prompt),("full",hist[:-1]),("history",hist)]:
   p=out/(row["id"]+"."+name);p.write_text(s);paths.append(p)
  derivation.append(dict(id=row["id"],promptSHA256=sha(paths[-3]),fullSHA256=sha(paths[-2]),historySHA256=sha(paths[-1])))
 # CUDA hidden, vocabulary-only; never creates a context or loads tensor weights.
 env={**os.environ,"CUDA_VISIBLE_DEVICES":""}
 z=subprocess.run([str(probe),str(model),*map(str,paths)],capture_output=True,text=True,timeout=45,env=env)
 (out/"native.log").write_text(z.stderr);(out/"tokens.log").write_text(z.stdout)
 require(z.returncode==0,"NATIVE_PROBE")
 lines=z.stdout.splitlines();header=lines[0].split()
 require(header==["VOCAB","130560","BOS","0","EOS","1"],"VOCAB_IDENTITY")
 eogs=set(map(int,lines[1].split()[1:]));require(1 in eogs,"NATIVE_EOG")
 raw={}
 for line in lines[2:]:
  x=line.split();require(x[0]=="TOK","TOKEN_LOG");raw[int(x[1])]=list(map(int,x[2:]))
 require(set(raw)==set(range(len(paths))),"TOKEN_COUNT")
 n={}
 for i,row in enumerate(ROWS):
  p,full,hist=(raw[3*i+k] for k in range(3))
  require(p[0]==full[0]==hist[0]==0 and p.count(0)==full.count(0)==1,"NATIVE_BOS")
  require(hist[:len(full)]==full and len(hist)==len(full)+1,"FORMATTING_TAIL")
  require(hist[-1] not in eogs,"FORMATTING_EOG")
  n[row["id"]]=dict(prompt=p,full=full)
  derivation[i].update(excludedFormattingToken=hist[-1],nativeEOG=full[-1],promptTokens=len(p),fullTokens=len(full))
 c=compile_rows(ROWS,n,eogs);checks=self_test()
 (out/"compiled.json").write_text(json.dumps(c,indent=2)+"\n")
 (out/"native-tokens.json").write_text(json.dumps(n,indent=2)+"\n")
 (out/"fixture-tests.json").write_text(json.dumps(checks,indent=2)+"\n")
 result=dict(status="TECH_PASS_SCOPED_NATIVE_VOCAB_COMPILER",modelSHA256=sha(model),templateSHA256=hashlib.sha256(template.encode()).hexdigest(),eogIds=sorted(eogs),bos=0,rows=len(ROWS),targets=c["targetCount"],trainTargets=sum(len(x["targets"]) for x in c["rows"] if x["split"]=="train"),calTargets=sum(len(x["targets"]) for x in c["rows"] if x["split"]=="cal"),fixtureChecks=len(checks["checks"]),derivation=derivation,files={p.name:sha(p) for p in sorted(out.iterdir())},nativeRender="GGUF_TEMPLATE_JINJA_RENDER_NOT_SERVER",nativeTokenizer="LLAMA_CPP_VOCAB_ONLY",gpu="NOT_RUN",fit="NOT_RUN",business="NOT_RUN",heldout="NOT_READ",qualification="NOT_QUALIFIED")
 (out/"receipt.json").write_text(json.dumps(result,indent=2)+"\n")
 print(json.dumps(result))
if __name__=="__main__":main()
