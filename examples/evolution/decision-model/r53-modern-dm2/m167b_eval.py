"""M167 actual matched base/guidance/adapted dev comparison. References excluded."""
import argparse,json,pathlib,os,signal,subprocess,time,hashlib,urllib.request
import m154_runtime as rt
import m154_mc03 as mc
from m164_model_run import messages,host,parse,ADVICE
def http(port,path,body=None):
 op=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 req=urllib.request.Request("http://127.0.0.1:"+str(port)+path,data=None if body is None else mc.canon(body).encode(),headers={"Content-Type":"application/json"})
 with op.open(req,timeout=30) as r:
  mc.require(r.status==200,"HTTP "+path);return json.load(r)
def main(a):
 scope=rt.read(a.scope);term=rt.read(a.term);mc.require(term["status"]=="ACTUAL_DOMAIN_MULTITOKEN_HEAD_FIT_PASS_SEMANTIC_EVAL_PENDING","FIT_GATE")
 mc.require(rt.file_sha(a.adapter)==scope["model"]["adapterSHA256"]==term["adapter"]["sha256"],"ADAPTER_PIN")
 mc.require(not (a.panel.parent/"m166-dev-reference.json").exists(),"REFERENCE_LEAK")
 rows=rt.read(a.panel);old=rt.read(a.old)
 mc.require(len(rows)==len(old)==4 and len({x["family"] for x in rows})==2,"PANEL")
 mc.require(all(x["split"]=="dev" and "target" not in x for x in rows+old),"DEV_BOUNDARY")
 pins=rt.verified_assets(a.acq,a.build);tech=rt.read(a.tech);mc.require(tech["status"]=="TECH_PASS" and all(tech[k]==v for k,v in pins.items()),"TECH_PIN")
 # Real native call once per row, matched identical actual evidence across model routes.
 # Reuse the exact eight real native receipts from the stopped M167 attempt; no new calls.
 native=rt.read(a.native);ids=set()
 mc.require(len(native)==4,"REUSED_NATIVE_COUNT")
 for x,n in zip(rows,native):
  mc.require(x["id"]==n["id"] and x["notes"]==n["sourceNotes"],"NATIVE_ROW")
  h=n["execution"];prev=next(y for y in old if y["id"]==x["id"])["execution"]
  mc.require(h["status"]=="OBSERVED" and h["calls"]==2 and h["effects"]==0,"HOST")
  mc.require(h["projection"]["residualInput"]["evidence"]==prev["projection"]["residualInput"]["evidence"],"OBSERVED_PARITY")
  for v in h["receipts"]:
   mc.require(v["runId"] not in ids,"DUPLICATE_RUN");ids.add(v["runId"])
 mc.require(len(ids)==8,"REUSED_NATIVE_BUDGET")
 # Read actual GGUF template via installed pinned gguf-py; compare server rendering on every request.
 import gguf,jinja2
 reader=gguf.GGUFReader(str(rt.MODEL));template=reader.fields["tokenizer.chat_template"].contents()
 bos=reader.fields["tokenizer.ggml.tokens"].contents(reader.fields["tokenizer.ggml.bos_token_id"].contents())
 tpl=jinja2.Environment(undefined=jinja2.Undefined).from_string(template)
 render=rt.read(a.render)
 mc.require(hashlib.sha256(template.encode()).hexdigest()==render["templateSha256"],"TRAIN_TEMPLATE_PIN")
 with rt.lease() as initial:
  a.out.mkdir(parents=True,exist_ok=False);out=a.out;start=time.monotonic()
  mc.atomic(out/"native.json",native);mc.atomic(out/"start.json",{"attempt":1,"initial":initial,**pins})
  env={k:v for k,v in os.environ.items() if not k.startswith("LLAMA_ARG_")}
  env.update(CUDA_VISIBLE_DEVICES="0",PATH=str(rt.TOOLCHAIN/"bin")+":"+env["PATH"],LD_LIBRARY_PATH=str(rt.TOOLCHAIN/"lib")+":"+str(rt.TOOLCHAIN/"lib64"))
  def deadline(*_):raise TimeoutError("M167B_GPU_BUDGET")
  oldsig=signal.signal(signal.SIGALRM,deadline);signal.alarm(240);actual=[];servers=[];error=None;monitor=server=None
  with (out/"gpu.csv").open("w") as csv:
   try:
    monitor=subprocess.Popen(["nvidia-smi","--query-gpu=memory.used","--format=csv,noheader,nounits","-lms","100"],stdout=csv,stderr=subprocess.DEVNULL)
    for tag,routes in (("base",("D1","D2")),("adapted",("D3",))):
     port=rt.port();cmd=rt.args_for(port)
     if tag=="adapted":cmd+=["--lora-scaled",str(a.adapter)+":1"]
     mc.atomic(out/(tag+"-args.json"),cmd);log=out/(tag+".log")
     with log.open("wb") as f:
      server=subprocess.Popen(cmd,stdout=f,stderr=subprocess.STDOUT,env=env)
      try:
       rt.health(server,port);adapters=http(port,"/lora-adapters");mc.atomic(out/(tag+"-adapters.json"),adapters)
       mc.require(isinstance(adapters,list),"ADAPTER_LIST")
       if tag=="base":mc.require(len(adapters)==0,"BASE_HAS_ADAPTER")
       else:
        mc.require(len(adapters)==1 and float(adapters[0]["scale"])==1 and pathlib.Path(adapters[0]["path"]).resolve()==a.adapter.resolve(),"ACTIVE_ADAPTER")
       mc.require(rt.memory()["freeMiB"]>=1024,"HEADROOM")
       for route in routes:
        for x,n in zip(rows,native):
         h=n["execution"];p=n["proposal"];msg=messages(x,"D2" if route=="D3" else route,h["projection"])
         prompt=tpl.render(messages=msg,tools=None,bos_token=bos,add_generation_prompt=True,enable_thinking=False)
         sr=http(port,"/apply-template",{"messages":msg,"chat_template_kwargs":{"enable_thinking":False}})
         server_prompt=sr["prompt"]
         local_tokens=http(port,"/tokenize",{"content":prompt,"add_special":False,"parse_special":True})["tokens"]
         tokenized=http(port,"/tokenize",{"content":server_prompt,"add_special":True,"parse_special":True})["tokens"]
         parity=(prompt==bos+server_prompt and local_tokens==tokenized and local_tokens[0]==0 and local_tokens.count(0)==1)
         row={"id":x["id"],"route":route,"nativeReceiptRunIds":[v["runId"] for v in h["receipts"]],"adviceMessages":msg,"templateParity":parity,"templateTextRelation":"LOCAL_EXPLICIT_BOS_SERVER_AUTOMATIC_BOS","localTokenIdsSHA256":mc.sha(mc.canon(local_tokens).encode()),"serverTokenIdsSHA256":mc.sha(mc.canon(tokenized).encode()),"bosToken":local_tokens[0],"localPromptSHA256":mc.sha(prompt.encode()),"serverPromptSHA256":mc.sha(server_prompt.encode()),"promptTokens":len(tokenized),"modelCalls":0,"status":"INCOMPLETE"}
         if not parity:
          row.update(localPrompt=prompt,serverPrompt=server_prompt,status="TEMPLATE_MISMATCH");actual.append(row);mc.atomic(out/"partial.json",actual);raise ValueError("TEMPLATE_MISMATCH")
         z=mc.chat(port,msg,256,ADVICE);row.update(adviceReply=z,modelCalls=1)
         mc.require(z["response"]["usage"]["prompt_tokens"]==len(tokenized),"SERVER_TOKEN_PARITY")
         try:
          draft=parse(mc.unpack(z["response"],256));row["draft"]=draft;screen=host(a.node,x,p,draft,h["receipts"]);row["screen"]=screen;row["status"]=screen["status"]
         except (ValueError,KeyError,TypeError,AttributeError) as e:row.update(status="ADVICE_INVALID",reason=str(e))
         actual.append(row);mc.atomic(out/"partial.json",actual)
      finally:rt.stop(server);server=None
     data=log.read_text(errors="replace");res=rt.analyze_log(data)
     mc.require(rt.memory()["usedMiB"]<100,"UNLOAD")
     servers.append({"tag":tag,"adapters":adapters,"residency":res,"logSHA256":rt.file_sha(log)})
    mc.require(len(actual)==12 and sum(x["modelCalls"] for x in actual)==12,"MODEL_BUDGET")
    for x in rows:
     d2=next(y for y in actual if y["id"]==x["id"] and y["route"]=="D2");d3=next(y for y in actual if y["id"]==x["id"] and y["route"]=="D3")
     mc.require(d2["adviceMessages"]==d3["adviceMessages"] and d2["adviceReply"]["requestSha256"]==d3["adviceReply"]["requestSha256"],"MATCHED_D2_D3")
   except Exception as e:error=type(e).__name__+": "+str(e)
   finally:
    signal.alarm(0);signal.signal(signal.SIGALRM,oldsig)
    if server is not None:rt.stop(server)
    if monitor is not None:rt.stop(monitor)
  samples=[int(x.strip()) for x in (out/"gpu.csv").read_text().splitlines() if x.strip().isdigit()];peak=max(samples,default=initial["usedMiB"]);margin=rt.headroom(initial,peak);wall=time.monotonic()-start;clean=rt.memory()["usedMiB"]<100
  ok=not error and len(actual)==12 and len(servers)==2 and clean and margin>=1024 and wall<=240
  result={"schema":"dh-m167b-model-run/v1","status":"ACTUAL_MATCHED_DEV_COMPLETE_PENDING_SEMANTIC_REVIEW" if ok else "ACTUAL_RUN_NOT_PASS","attempt":1,"gpuWallSeconds":wall,"initial":initial,"peakMiB":peak,"headroomMiB":margin,"gpuSamples":len(samples),"cleanUnload":clean,**pins,"adapterSHA256":rt.file_sha(a.adapter),"servers":servers,"actualModelCalls":sum(x["modelCalls"] for x in actual),"actualNativeCalls":0,"reusedNativeCalls":len(ids),"effects":0,"rows":len(actual),"rowsSha256":mc.atomic(out/"actual-rows.json",actual),"nativeSha256":rt.file_sha(out/"native.json"),"error":error,"heldout":"NOT_READ","training":"NOT_RUN","qualification":"NOT_EVALUATED"}
  mc.atomic(out/"receipt.json",result);print(json.dumps(result),flush=True);return 0 if ok else 1
if __name__=="__main__":
 p=argparse.ArgumentParser()
 for x in ("scope","term","adapter","panel","old","native","render","acq","build","tech","out"):p.add_argument("--"+x,type=pathlib.Path,required=True)
 p.add_argument("--node",required=True);raise SystemExit(main(p.parse_args()))
