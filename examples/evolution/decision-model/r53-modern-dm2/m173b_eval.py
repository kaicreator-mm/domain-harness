"""M173B matched unmerged stack evaluation; merged M173 candidate failed original parity gate. No reference."""
import argparse,json,pathlib,os,signal,subprocess,time,hashlib,urllib.request
import m154_runtime as rt
import m154_mc03 as mc
from m164_model_run import parse
from m173_common import messages

def schema(x):
 p={"conditionState":{"enum":["MISSING","SATISFIED","UNCERTAIN"]},"actionIntent":{"enum":["OBTAIN","VERIFY_FILE","RESOLVE_STATUS","ESCALATE"]}}
 return {"type":"object","properties":p,"required":list(p),"additionalProperties":False}
from m167b_eval import http
def screen(node,row,draft):
 expected={"MISSING":"OBTAIN","SATISFIED":"VERIFY_FILE","UNCERTAIN":"RESOLVE_STATUS"}
 mc.require(set(draft)=={"conditionState","actionIntent"} and draft["conditionState"] in expected and draft["actionIntent"] in set(expected.values())|{"ESCALATE"},"TYPED_SCHEMA")
 if draft["actionIntent"]!="ESCALATE" and expected[draft["conditionState"]]!=draft["actionIntent"]:
  return {"status":"INCONSISTENT_ACTION","publishable":False}
 return {"status":"SEMANTIC_REVIEW_REQUIRED","publishable":False,"actionIntent":draft["actionIntent"],"authority":"NONE","effects":0,"nativeRunIds":[r["runId"] for r in row["execution"]["receipts"]]}

def run(a):
 rows=rt.read(a.panel);ret=rt.read(a.retention);freeze=rt.read(a.freeze);fit=rt.read(a.fit);reload=rt.read(a.reload)
 mc.require(len(rows)==12 and len({x["family"] for x in rows})==2 and all(x["split"]=="dev" and "target" not in x for x in rows),"DEV")
 mc.require(len(ret)==4 and all("answer" not in x for x in ret),"RETENTION")
 mc.require(not (a.panel.parent/"m173-dev-reference.json").exists() and not (a.panel.parent/"m171-retention-reference.json").exists(),"NO_REFERENCE")
 mc.require(rt.file_sha(a.panel)==freeze["sha256"]["dev"],"PANEL_PIN")
 mc.require(fit["status"]=="ACTUAL_INTERNAL_SUBSPACE_FIT_RELOAD_PENDING" and reload["status"]=="ACTUAL_RELOAD_PARITY_PASS" and fit["adapterSHA256"]==reload["sourceFitAdapterSHA256"] and reload["stackManifestSHA256"]==rt.file_sha(a.new)==freeze["stackManifestSHA256"],"ADAPTER_PIN")
 mc.require(rt.file_sha(a.old)=="41effa140d35e7bb6302bde886fdb9de2d20b9872c71434db4a647bcfff14fb7","OLD_PIN")
 stack=rt.read(a.new);mc.require(len(stack["basis"])==16,"BASIS_COUNT");expected=[(a.new.parent/x["name"],float(x["scale"])) for x in stack["basis"] if x["scale"]!=0];mc.require(all(rt.file_sha(a.new.parent/x["name"])==x["sha256"] for x in stack["basis"]),"STACK_PIN");mc.require([x["scale"] for x in stack["basis"]]==fit["fit"]["scales"],"SCALE_PIN");pins=rt.verified_assets(a.acq,a.build);tech=rt.read(a.tech);mc.require(all(tech[k]==v for k,v in pins.items()),"TECH")
 import gguf,jinja2
 reader=gguf.GGUFReader(str(rt.MODEL));template=reader.fields["tokenizer.chat_template"].contents();bos=reader.fields["tokenizer.ggml.tokens"].contents(reader.fields["tokenizer.ggml.bos_token_id"].contents());tpl=jinja2.Environment(undefined=jinja2.Undefined).from_string(template)
 with rt.lease() as initial:
  out=a.out;out.mkdir(parents=True,exist_ok=False);start=time.monotonic();env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")};env.update(CUDA_VISIBLE_DEVICES="0",PATH=str(rt.TOOLCHAIN/"bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
  def deadline(*_):raise TimeoutError("M173_EVAL_BUDGET")
  oldsig=signal.signal(signal.SIGALRM,deadline);signal.alarm(240);actual=[];servers=[];error=None;monitor=server=None
  with (out/"gpu.csv").open("w") as csv:
   try:
    monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=csv,stderr=subprocess.DEVNULL)
    for route,adapter in (("base",None),("m171",a.old),("m173",a.new)):
     port=rt.port();cmd=rt.args_for(port)
     if route=="m173":
      for path,scale in expected:cmd+=["--lora-scaled",str(path)+":"+str(scale)]
     elif adapter:cmd+=["--lora-scaled",str(adapter)+":1"]
     mc.atomic(out/(route+"-args.json"),cmd);log=out/(route+".log")
     with log.open("wb") as f:
      server=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env)
      try:
       rt.health(server,port);adapters=http(port,"/lora-adapters");mc.require({(pathlib.Path(x["path"]).resolve(),float(x["scale"])) for x in adapters}==({(p.resolve(),s) for p,s in expected} if route=="m173" else {(adapter.resolve(),1.)} if adapter else set()),"ACTIVE_ADAPTER")
       for x in rows+ret:
        domain="execution" in x
        msg=messages(x) if domain else [{"role":"system","content":"Answer accurately and concisely. Return a JSON object with a string answer only."},{"role":"user","content":x["question"]}]
        sc=schema(x) if domain else {"type":"object","properties":{"answer":{"type":"string"}},"required":["answer"],"additionalProperties":False}
        prompt=tpl.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False);sr=http(port,"/apply-template",{"messages":msg,"chat_template_kwargs":{"enable_thinking":False}})["prompt"];local=http(port,"/tokenize",{"content":prompt,"add_special":False,"parse_special":True})["tokens"];tokens=http(port,"/tokenize",{"content":sr,"add_special":True,"parse_special":True})["tokens"]
        mc.require(prompt==bos+sr and local==tokens and local[0]==0 and local.count(0)==1,"TEMPLATE_TOKEN_PARITY")
        z=mc.chat(port,msg,192,sc);row={"id":x["id"],"route":route,"kind":"domain" if domain else "retention","messages":msg,"reply":z,"promptTokens":len(tokens),"tokenParity":True,"status":"INCOMPLETE"}
        mc.require(z["response"]["usage"]["prompt_tokens"]==len(tokens),"USAGE_PARITY")
        try:
         d=parse(mc.unpack(z["response"],192));row["draft"]=d
         if domain:
          v=screen(a.node,x,d);row.update(screen=v,status=v["status"])
         else:row["status"]="RETENTION_RESPONSE"
        except (ValueError,KeyError,TypeError) as e:row.update(status="INVALID",reason=str(e))
        actual.append(row);mc.atomic(out/"partial.json",actual)
      finally:rt.stop(server);server=None
     servers.append({"route":route,"adapters":adapters,"residency":rt.analyze_log(log.read_text(errors="replace")),"logSHA256":rt.file_sha(log)})
     mc.require(rt.memory()["usedMiB"]<100,"UNLOAD")
    mc.require(len(actual)==48,"CALL_BUDGET")
    for x in rows+ret:
     subset=[v for v in actual if v["id"]==x["id"]];mc.require(len(subset)==3 and len({v["reply"]["requestSha256"] for v in subset})==1,"MATCHED_REQUEST")
   except Exception as e:error=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);signal.signal(signal.SIGALRM,oldsig)
    if server is not None:rt.stop(server)
    if monitor is not None:rt.stop(monitor)
  samples=[int(x.strip()) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=rt.headroom(initial,peak);wall=time.monotonic()-start;clean=rt.memory()["usedMiB"]<100
  ok=not error and len(actual)==48 and len(servers)==3 and clean and margin>=1024 and wall<=240
  result={"schema":"dh-m173b-unmerged-eval/v1","status":"ACTUAL_MATCHED_COMPLETE" if ok else "ACTUAL_EVAL_NOT_PASS","gpuWallSeconds":wall,"initial":initial,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"cleanUnload":clean,**pins,"servers":servers,"actualModelCalls":len(actual),"newNativeCalls":0,"reusedDevNativeCalls":4,"effects":0,"rowsSha256":mc.atomic(out/"actual-rows.json",actual),"error":error,"heldout":"NOT_READ","qualification":"NOT_EVALUATED"}
  mc.atomic(out/"receipt.json",result);print(json.dumps(result),flush=True);return 0 if ok else 1
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for x in ("panel","retention","freeze","fit","reload","old","new","acq","build","tech","out"):p.add_argument("--"+x,type=pathlib.Path,required=True)
 p.add_argument("--node",required=True);raise SystemExit(run(p.parse_args()))
