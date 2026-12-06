"""Compare actual replay to frozen historical cal/dev metrics, not historical raw receipt bytes."""
import json,sys,pathlib,hashlib,importlib.util,math
root,out,lock=map(pathlib.Path,sys.argv[1:])
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
h=load(lock); execution=load(out/"execution.json")
assert sha(root/"evaluate.py")=="3d3061c11314154ac53b15652eab4a61a0f61735b22528f337260cf77bee688d"
spec=importlib.util.spec_from_file_location("ev",root/"evaluate.py");ev=importlib.util.module_from_spec(spec);spec.loader.exec_module(ev)
def equal(a,b):
 if isinstance(a,bool) or isinstance(b,bool):return a==b and type(a)==type(b)
 if isinstance(a,(int,float)) and isinstance(b,(int,float)):return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
 if isinstance(a,dict) and isinstance(b,dict):return a.keys()==b.keys() and all(equal(a[k],b[k]) for k in a)
 return a==b
result=[]; ids=set()
for p in h["panels"]:
 file=out/(p["split"]+"__"+p["route"]+".json");x=load(file)
 meta=next(q for q in execution["panels"] if q["split"]==p["split"] and q["route"]==p["route"])
 assert sha(file)==meta["sha256"] and x["candidateDigest"]==p["candidateDigest"]
 for rec in x["records"]:
  for f in ["actualSDKResult","actualReversedSDKResult"]:
   z=rec[f];assert z["runId"] not in ids;ids.add(z["runId"])
 v=ev.evaluate("relation-candidate",p["split"],x["records"])
 cmp={k:v[k] for k in p["metrics"]}
 assert equal(cmp,p["metrics"]), (p["route"],p["split"],cmp,p["metrics"])
 result.append({"route":p["route"],"split":p["split"],"candidateDigest":p["candidateDigest"],"runtimeRepresentationDigest":x["runtimeRepresentationDigest"],"historicalMetricsMatched":True,"historicalRawReceiptBytesVerified":False,"rawReceiptSha256":sha(file),"metrics":v})
assert len(ids)==400 and len(result)==4
comparisons=[]
for split in ["cal","dev"]:
 m=next(x["metrics"] for x in result if x["split"]==split and x["route"]=="cost-mlp");d=next(x["metrics"] for x in result if x["split"]==split and x["route"]=="train-relation-frequency-native-cost")
 g=d["expectedMean"]-m["expectedMean"];comparisons.append({"split":split,"modelExpected":m["expectedMean"],"dm0Expected":d["expectedMean"],"relativeGain":g/d["expectedMean"],"modelRealized":m["counts"]["realized"]/50,"dm0Realized":d["counts"]["realized"]/50,"gainGate":m["panelPass"] and g>=.05 and g/d["expectedMean"]>=.05})
s={"status":"ACTUAL_SOURCE_BUILD_CAL_DEV_REPLAY_METRIC_PARITY","actualSDKCalls":400,"baseTrajectories":200,"reverseTrajectories":200,"historicalPanelsMatched":4,"originalRawReceiptBytesVerified":0,"targetRuntimeMatched":False,"qualification":"NOT_QUALIFIED","comparisons":comparisons,"panels":result}
(out/"evaluation-summary.json").write_text(json.dumps(s,separators=(",",":"))+"\n")
print(json.dumps({k:v for k,v in s.items() if k!="panels"}))
