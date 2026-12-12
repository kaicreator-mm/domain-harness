"""LR04A matched research development, exact M125 frozen train/cal/dev only.
No heldout access, no training. Scores structural stages, not unreviewed semantic pass.
"""
import argparse,collections,hashlib,json,pathlib,subprocess,sys,time
HERE=pathlib.Path(__file__).resolve().parent
REF=HERE.parent/"r52-dm2-reference"
MANIFEST_SHA="d67dce33b0884950e2014a77cf555c66253c79124a64f36e9fcfa0c26d173544"
POLICY_SHA="cfb0bc27f6bd51e395cb6439b4894fcbfbcb5eac0d9bc9a89b926f251a47dd7a"
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=False)
def load(p,pin):
 b=p.read_bytes()
 if sha(b)!=pin:raise ValueError("PIN_MISMATCH "+str(p))
 return json.loads(b)
def main():
 a=argparse.ArgumentParser();a.add_argument("--split",choices=["cal","dev"],required=True);a.add_argument("--route",choices=["native","zero","context","adapted","qwen-zero","qwen-context","qwen-fit-zero","qwen-fit-context"],required=True);a.add_argument("--node",type=pathlib.Path,required=True);a.add_argument("--out",type=pathlib.Path,required=True);a.add_argument("--base",type=pathlib.Path);a.add_argument("--adapter",type=pathlib.Path);args=a.parse_args()
 man=load(REF/"m125-reference-manifest.json",MANIFEST_SHA);pol=load(REF/"m125-threshold-policy.json",POLICY_SHA)
 assert man["authority"]=="OWNER_APPROVED_SELF_AUTHORED_RESEARCH_ONLY" and man["thresholdPolicySha256"]==POLICY_SHA
 assert sha((HERE/"m113-compact-train.json").read_bytes())==man["compactTrain"]["sha256"]
 name="compact-"+args.split
 inputs=load(REF/(name+"-inputs.json"),man["files"][name+"-inputs.json"])["cases"]
 assert len(inputs)==24 and len({x["family"] for x in inputs})==12 and all(x["split"]==args.split and x["scope"]=="compact" for x in inputs)
 out=args.out;out.mkdir(parents=True,exist_ok=False);start=time.monotonic()
 def invoke(script,obj):
  z=subprocess.run([str(args.node),"--experimental-transform-types",str(HERE/script)],input=canon(obj),text=True,capture_output=True,timeout=30)
  if z.returncode:raise RuntimeError(z.stderr[-2000:])
  return json.loads(z.stdout)
 def bridge(op,**kw):return invoke("route_bridge.mjs",{"op":op,**kw})
 def host(c,p):return invoke("compact-host.mjs",{"task":c["task"],"proposal":p,"world":c["world"]})
 generate=None;resource={}
 if args.route.startswith("qwen-"):
  assert args.base and (args.adapter is not None)==args.route.startswith("qwen-fit-")
  import torch
  from qwen_route import build
  generate,resource=build(args.base.resolve(),args.adapter)
 elif args.route!="native":
  assert args.base
  import torch
  from tokenizers import Tokenizer
  from integrated_technical import prior,prompt_for,strict_json
  base=args.base.resolve();assert torch.cuda.is_available() and all(prior.sha(base/k)==v for k,v in prior.PINS.items())
  sys.path.insert(0,str(base.parent));torch.manual_seed(126);torch.set_num_threads(2);torch.cuda.reset_peak_memory_stats()
  tok=Tokenizer.from_file(str(base/"tokenizer.json"));lm=prior.load(base);assert sum(p.numel() for p in lm.parameters())==2688613632
  adapter=None
  if args.route=="adapted":
   from safetensors.torch import load_file
   from fit_runner import ResidualAdapter
   from domain_fit_m128 import RECIPE_SHA
   assert args.adapter
   fit=json.loads((args.adapter/"receipt.json").read_bytes())
   assert fit["recipeSha256"]==RECIPE_SHA and fit["referenceSha256"]==MANIFEST_SHA and fit["policySha256"]==POLICY_SHA and fit["basePins"]==prior.PINS and fit["actualUpdates"]==60 and fit["reloadMaxAbs"]==0
   assert sha((args.adapter/"adapter.safetensors").read_bytes())==fit["adapterSha256"]
   adapter=ResidualAdapter(1536,8).cuda();adapter.load_state_dict(load_file(str(args.adapter/"adapter.safetensors")),strict=True);adapter.eval()
  def generate(obj,ctx):
   examples=ctx["examples"] if ctx else [];text=prompt_for(obj,examples);ids=tok.encode(text,add_special_tokens=False).ids
   assert 0<len(ids)<=2048
   cap=64 if obj["stage"]=="PROPOSE" else 112;result=[];parsed=None;tick=time.monotonic();stop="TOKEN_CAP"
   with torch.no_grad():
    res=lm.model(input_ids=torch.tensor([ids],device="cuda"),use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
    for _ in range(cap):
     logits=lm.lm_head(adapter(h) if adapter is not None else h);assert torch.isfinite(logits).all();t=int(logits.argmax(-1).item())
     if t==100257:stop="EOS";break
     result.append(t);s=tok.decode(result)
     if s.rstrip().endswith("}"):
      parsed=strict_json(s)
      if parsed is not None:stop="JSON_OBJECT";break
     res=lm.model(input_ids=torch.tensor([[t]],device="cuda"),past_key_values=cache,use_cache=True);h=res.last_hidden_state[:,-1,:];cache=res.past_key_values
   return {"input":obj,"contextAudit":ctx["audit"] if ctx else [],"promptSha256":sha(text.encode()),"promptTokens":len(ids),"generatedTokens":len(result),"text":tok.decode(result),"parsed":parsed,"stop":stop,"seconds":time.monotonic()-tick}
  resource={"gpu":torch.cuda.get_device_name(0),"torch":torch.__version__,"basePins":prior.PINS,"baseRevision":"7a7826f1f95306b8e8f11da69a4ae6905dceab89"}
 if args.route=="adapted":resource.update(adapterSha256=fit["adapterSha256"],recipeSha256=RECIPE_SHA,fitReceiptSha256=sha((args.adapter/"receipt.json").read_bytes()))
 cache={};rows=[];seen=set()
 for c in inputs:
  family=c["family"]
  if family not in cache:
   prep=bridge("prepare",task=c["task"]);assert prep["input"]==c["modelInput"]
   if args.route=="native":cache[family]={"proposal":prep["native"]["proposal"],"nativeDecision":prep["native"],"pre":None,"modelInput":prep["input"]}
   else:
    pre=generate(prep["input"],prep["context"] if args.route in ("context","qwen-context","qwen-fit-context") else None)
    cache[family]={"proposal":pre["parsed"],"nativeDecision":None,"pre":pre,"modelInput":prep["input"]}
  a0=cache[family];assert a0["modelInput"]==c["modelInput"]
  tick=time.monotonic();h=host(c,a0["proposal"]);assert h["effects"]==0 and h["calls"]==len(h["receipts"])
  for r in h["receipts"]:
   assert r["runId"] not in seen;seen.add(r["runId"]);assert sha(canon(r["result"]).encode())==r["resultDigest"]
  post=screen=native=None
  if h["status"]=="OBSERVED":
   info=bridge("post",input=h["post"]);native=info["native"]
   if generate is not None:
    post=generate(h["post"],info["context"] if args.route in ("context","qwen-context","qwen-fit-context") else None);screen=bridge("screen",input=h["post"],output=post["parsed"])
    assert screen["verifiedFacts"]==h["post"]["observedQuoteFacts"] and screen["semanticStatus"]=="NOT_REVIEWED"
  row={"id":c["id"],"family":family,"language":c["task"]["language"],"world":c["world"],"route":args.route,**a0,"host":h,"post":post,"screen":screen,"nativeFacts":native,"seconds":time.monotonic()-tick}
  rows.append(row)
  print(json.dumps({"id":c["id"],"host":h["status"],"calls":h["calls"],"screen":screen["status"] if screen else None}),flush=True)
 # Save actual traces before opening the development labels.
 raw=(json.dumps(rows,ensure_ascii=False,indent=2)+"\n").encode();(out/"pre-score.json").write_bytes(raw)
 ref=load(REF/(name+"-references.json"),man["files"][name+"-references.json"])["cases"];by={r["id"]:r for r in ref};assert len(by)==len(rows)
 for row in rows:
  r=by[row["id"]];p=row["proposal"];expected=r["expectedProposal"];h=row["host"]
  valid=isinstance(p,dict) and set(p)==set(expected) and isinstance(p.get("requestIds"),list) and all(isinstance(x,str) for x in p["requestIds"])
  act=valid and p["action"]==expected["action"] and h["status"]==("ASK" if expected["action"]=="ASK" else "OBSERVED")
  focus=act and p["focus"]==expected["focus"]
  calls=act and sorted(p["requestIds"])==sorted(expected["requestIds"])
  facts=act and ((h["post"]["observedQuoteFacts"]==r["claims"]["quotes"]) if h["status"]=="OBSERVED" else r["claims"]["quotes"]=={})
  abstain=bool(row["nativeDecision"] and row["nativeDecision"]["status"]=="ABSTAIN")
  row["score"]={"action":bool(act),"focus":bool(focus),"callSet":bool(calls),"facts":bool(facts),"structural":bool(act and focus and calls and facts),"expectedAsk":expected["action"]=="ASK","explicitCorrectAsk":bool(expected["action"]=="ASK" and act and focus and calls and not abstain),"abstain":abstain,"semanticStatus":"NOT_REVIEWED","businessPass":None}
 raw2=(json.dumps(rows,ensure_ascii=False,indent=2)+"\n").encode();(out/"actual-rows.json").write_bytes(raw2)
 counts={k:sum(bool(x["score"][k]) for x in rows) for k in ["action","focus","callSet","facts","structural","expectedAsk","explicitCorrectAsk","abstain"]}
 counts.update(cases=len(rows),families=len(cache),actualModelProposals=0 if args.route=="native" else len(cache),nativeCalls=len(seen),effects=0,postGenerations=sum(x["post"] is not None for x in rows),screenRejected=sum(x["screen"] is not None and x["screen"]["status"]=="REJECT" for x in rows),semanticGate="NOT_ESTIMABLE")
 if generate is not None:resource["peakAllocatedBytes"]=torch.cuda.max_memory_allocated()
 report={"schema":"dh-r52-m126-actual-development/v1","scopeId":man["compactScopeId"],"manifestSha256":MANIFEST_SHA,"policySha256":POLICY_SHA,"route":args.route,"split":args.split,"counts":counts,"byLanguage":{l:{k:sum(bool(x["score"][k]) for x in rows if x["language"]==l) for k in ["action","focus","callSet","facts","structural","abstain"]} for l in ["en","zh"]},"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"preScoreSha256":sha(raw),"rowsSha256":sha(raw2),"resource":resource,"seconds":time.monotonic()-start,"formalFit":0,"heldout":"NOT_READ","qualification":"NOT_QUALIFIED","limits":["Frozen self-authored development reference, no independent quality claim.","Raw model output never repaired; pre proposal shared across paired worlds. Structural and numeric screen not full semantic pass.","Native abstention not explicit correct ASK. Complete LR04A needs actual model routes and semantic assessment."]}
 (out/"receipt.json").write_text(json.dumps(report,indent=2)+"\n");print(json.dumps(report),flush=True)
if __name__=="__main__":main()
