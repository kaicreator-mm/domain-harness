"""M134 M03-LA A3: append-only vocabulary plus frozen LoRA, frozen M125 dev only.
Same base and domain decode as M127 zero. Burmese native binding uses en envelope
only; language in the question/model input remains my. No training or heldout.
"""
import argparse,collections,hashlib,json,pathlib,subprocess,sys,time
import torch
HERE=pathlib.Path(__file__).resolve().parent
C=HERE.parent/"r52-dm2-compact";sys.path.insert(0,str(C))
from integrated_technical import prior,prompt_for,strict_json
from formal_dev_runner import load,sha,canon,MANIFEST_SHA,POLICY_SHA
from tokenizers import Tokenizer
REF=HERE.parent/"r52-dm2-reference"
def main():
 a=argparse.ArgumentParser()
 for n in ["base","node","out","tokenizer"]:a.add_argument("--"+n,type=pathlib.Path,required=True)
 a.add_argument("--split",choices=["cal","dev"],default="dev");a.add_argument("--adapter",type=pathlib.Path,required=True);args=a.parse_args()
 man=load(REF/"m125-reference-manifest.json",MANIFEST_SHA);pol=load(REF/"m125-threshold-policy.json",POLICY_SHA)
 assert man["thresholdPolicySha256"]==POLICY_SHA
 def ref(n):return load(REF/n,man["files"][n])
 rows=ref("language-"+args.split+"-inputs.json")["cases"];general=ref("my-general-"+args.split+"-inputs.json")
 assert len(rows)==12 and len({r["family"] for r in rows})==6 and len(general)==6
 assert all(r["split"]==args.split and r["scope"]=="language" and r["task"]["language"]=="my" for r in rows)
 rows+=ref("compact-"+args.split+"-inputs.json")["cases"];assert len(rows)==36
 base=args.base.resolve();out=args.out;out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
 assert torch.cuda.is_available() and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
 sys.path.insert(0,str(base.parent));torch.manual_seed(130);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
 from language_fit_a3 import a3recipe,A3_SHA,make_sidecar
 v=a3recipe();assert prior.sha(args.tokenizer)==v["sourcePins"]["extendedTokenizer"];tok=Tokenizer.from_file(str(args.tokenizer));lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
 from language_fit_a3 import recipe,RECIPE_SHA
 from internal_lora import install,restore
 from safetensors.torch import load_file
 recipe();fitraw=(args.adapter/"receipt.json").read_bytes();fit=json.loads(fitraw)
 assert fit["recipeSha256"]==RECIPE_SHA and fit["referenceSha256"]==MANIFEST_SHA and fit["policySha256"]==POLICY_SHA and fit["basePins"]==prior.PINS and fit["route"]=="A3" and fit["a3RecipeSha256"]==A3_SHA and fit["actualUpdates"]==69 and fit["baseUnchanged"] and fit["reloadMaxAbs"]==0
 assert prior.sha(args.adapter/"adapter.safetensors")==fit["adapterSha256"]
 ps=install(lm,29,8);side=make_sidecar(lm,v);ps.update(side.trainable());restore(ps,load_file(str(args.adapter/"adapter.safetensors")));lm.eval()
 def invoke(script,obj):
  z=subprocess.run([str(args.node),"--experimental-transform-types",str(C/script)],input=canon(obj),text=True,capture_output=True,timeout=30)
  assert z.returncode==0,z.stderr[-2000:];return json.loads(z.stdout)
 def generate(text,cap,structured,obj):
  ids=tok.encode(text,add_special_tokens=False).ids;assert 0<len(ids)<=2048
  result=[];parsed=None;tick=time.monotonic();stop="TOKEN_CAP"
  with torch.no_grad():
   res=lm.model(inputs_embeds=side.embeddings(lm,torch.tensor([ids],device="cuda")),use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
   for _ in range(cap):
    logits=side.logits(lm,h);assert torch.isfinite(logits).all();t=int(logits.argmax(-1).item())
    if t==100257:stop="EOS";break
    result.append(t);s=tok.decode(result)
    if structured and s.rstrip().endswith("}"):
     parsed=strict_json(s)
     if parsed is not None:stop="JSON_OBJECT";break
    res=lm.model(inputs_embeds=side.embeddings(lm,torch.tensor([[t]],device="cuda")),past_key_values=cache,use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
  return {"input":obj,"promptSha256":sha(text.encode()),"promptTokens":len(ids),"generatedTokens":len(result),"text":tok.decode(result),"parsed":parsed,"stop":stop,"seconds":time.monotonic()-tick}
 def domain(obj):return generate(prompt_for(obj,[]),64 if obj["stage"]=="PROPOSE" else 112,True,obj)
 cache={};actual=[];seen=set()
 for r in rows:
  lang=r["task"]["language"];t={**r["task"],"language":"en" if lang=="my" else lang};p=r["modelInput"];fam=r["family"]
  native=invoke("route_bridge.mjs",{"op":"prepare","task":t})["input"];assert {**native,"language":lang}==p
  if fam not in cache:cache[fam]=domain(p)
  g=cache[fam];h=invoke("compact-host.mjs",{"task":t,"proposal":g["parsed"],"world":r["world"]});assert h["effects"]==0 and h["calls"]==len(h["receipts"])
  for z in h["receipts"]:
   assert z["runId"] not in seen;seen.add(z["runId"]);assert sha(canon(z["result"]).encode())==z["resultDigest"]
  post=screen=None
  if h["status"]=="OBSERVED":
   post=domain({**h["post"],"language":lang})
   # The existing numeric/shape gate accepts en/zh only; use the same native
   # facts envelope, unchanged raw my text. Language and semantics reviewed separately.
   screen=invoke("route_bridge.mjs",{"op":"screen","input":h["post"],"output":post["parsed"]})
   assert screen["verifiedFacts"]==h["post"]["observedQuoteFacts"] and screen["semanticStatus"]=="NOT_REVIEWED"
  actual.append({"id":r["id"],"family":fam,"world":r["world"],"language":lang,"pre":g,"host":h,"post":post,"screen":screen})
  print(json.dumps({"id":r["id"],"host":h["status"],"calls":h["calls"],"screen":screen["status"] if screen else None}),flush=True)
 gens=[]
 for r in general:
  q=r["question"];g=generate("Answer the following Burmese question briefly in Burmese. Give only the answer.\nQuestion: "+q+"\nAnswer:\n",96,False,{"language":"my","question":q})
  gens.append({"id":r["id"],"generation":g});print(json.dumps({"general":r["id"],"tokens":g["generatedTokens"]}),flush=True)
 raw=(json.dumps({"domain":actual,"general":gens},ensure_ascii=False,indent=2)+"\n").encode();(out/"pre-score.json").write_bytes(raw)
 refs={x["id"]:x for x in ref("language-"+args.split+"-references.json")["cases"]};gr={x["id"]:x for x in ref("my-general-"+args.split+"-references.json")};refs.update({x["id"]:x for x in ref("compact-"+args.split+"-references.json")["cases"]})
 for r in actual:
  x=refs[r["id"]];p=r["pre"]["parsed"];e=x["expectedProposal"];h=r["host"]
  valid=isinstance(p,dict) and set(p)==set(e) and isinstance(p.get("requestIds"),list) and all(isinstance(v,str) for v in p["requestIds"])
  act=valid and p["action"]==e["action"] and h["status"]==("ASK" if e["action"]=="ASK" else "OBSERVED")
  foc=act and p["focus"]==e["focus"];calls=act and sorted(p["requestIds"])==sorted(e["requestIds"])
  facts=act and (h["post"]["observedQuoteFacts"]==x["claims"]["quotes"] if h["status"]=="OBSERVED" else x["claims"]["quotes"]=={})
  r["score"]={"action":bool(act),"focus":bool(foc),"callSet":bool(calls),"facts":bool(facts),"structural":bool(act and foc and calls and facts),"explicitCorrectAsk":bool(e["action"]=="ASK" and act and foc and calls),"semanticStatus":"NOT_REVIEWED","businessPass":None}
 assert set(gr)=={x["id"] for x in gens}
 raw2=(json.dumps({"domain":actual,"general":gens},ensure_ascii=False,indent=2)+"\n").encode();(out/"actual-rows.json").write_bytes(raw2)
 report={"schema":"dh-r52-m134-a3-language-evaluation/v1","a3RecipeSha256":A3_SHA,"status":"ACTUAL_ADAPTED_LANGUAGE_EVAL_NOT_QUALIFIED","route":fit["route"],"fitReceiptSha256":sha(fitraw),"adapterSha256":fit["adapterSha256"],"recipeSha256":RECIPE_SHA,"baseRevision":"7a7826f1f95306b8e8f11da69a4ae6905dceab89","basePins":prior.PINS,"referenceSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"split":args.split,"counts":{**{k:sum(x["score"][k] for x in actual) for k in ["action","focus","callSet","facts","structural","explicitCorrectAsk"]},"domainCases":36,"families":18,"generalCases":6,"preGenerations":18,"postGenerations":sum(x["post"] is not None for x in actual),"nativeCalls":len(seen),"screenRejected":sum(x["screen"] is not None and x["screen"]["status"]=="REJECT" for x in actual),"effects":0},"byLanguage":{l:{k:sum(x["score"][k] for x in actual if x["language"]==l) for k in ["action","focus","callSet","facts","structural","explicitCorrectAsk"]} for l in ["my","en","zh"]},"preScoreSha256":sha(raw),"rowsSha256":sha(raw2),"peakAllocatedBytes":torch.cuda.max_memory_allocated(),"seconds":time.monotonic()-start,"training":0,"heldout":"NOT_READ","semanticGate":"PENDING_IMPLEMENTER_REVIEW","limits":["Burmese model inputs unchanged; en envelope only for existing language-independent binding and numeric screen. Does not establish native Burmese host support.","Known self-authored six general probes and six domain families; no broad language or independent claim.","General answer prompt fixed before execution, no reference in prompt. Source retention comparator reuses exact M127 zero en/zh baseline."]}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
