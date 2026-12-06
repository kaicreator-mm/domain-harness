"""Scoped R5.2 selected-action feedback fit and matched-control evaluation; no formal D1-09 claim."""
import hashlib,json,math,sys,pathlib,random,statistics
root=pathlib.Path(sys.argv[2]); mode=sys.argv[1]
load=lambda p:json.loads((root/p).read_bytes())
sha=lambda p:hashlib.sha256((root/p).read_bytes()).hexdigest()
canonical=lambda x:json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
digest=lambda x:hashlib.sha256(canonical(x).encode()).hexdigest()
def write(p,x):
 (root/p).write_text(canonical(x)+"\n",encoding="ascii");return sha(p)
m=load("manifest.json");h=load("handoff.json");p=h["prior"];prior=load("prior.json")
assert sha("prior.json")==p["candidateDigest"]==m["sources"]["prior"]
assert sha("train-export.json")==m["sources"]["train"]
assert digest(load("threshold.json"))==p["thresholdPolicyDigest"]
sig=lambda z:1/(1+math.exp(-max(-60,min(60,z))))
fields=["temperature","vibration","load","age"]
w=prior["params"]["coef"]+[prior["params"]["bias"]]
def pred(w,x):return sig(sum(a*b for a,b in zip(w,x+[1])))
def bce(w,rows):
 return sum(-r["y"]*math.log(max(1e-12,pred(w,r["x"])))-(1-r["y"])*math.log(max(1e-12,1-pred(w,r["x"]))) for r in rows)/len(rows)
def grad(w,rows):
 g=[0.]*5
 for r in rows:
  d=pred(w,r["x"])-r["y"]
  for i,x in enumerate(r["x"]+[1]):g[i]+=d*x
 return [x/len(rows) for x in g]
if mode=="fit":
 c=load("collection-receipt.json"); assert c["status"]=="SUFFICIENT_FOR_SCOPED_UPDATE" and c["manifestSha256"]==sha("manifest.json")
 assert sha("events.json")==c["eventsSha256"] and sha("feedback-rows.json")==c["consumedFeedbackSha256"]
 events=load("events.json");fb=load("feedback-rows.json")
 source=load("feedback.json");assert sha("feedback.json")==m["files"]["feedback"]["sha256"]
 assert len(events)==len(source)==240 and len({e["id"] for e in events})==240 and len({e["runId"] for e in events})==240
 used=[]
 for e,s in zip(events,source):
  assert e["id"]==s["id"] and e["family"]==s["family"] and e["visible"]==s["visible"]
  v=e["visible"];x=[v[k] for k in fields];mask=["INSPECT" if v["inspectAvailable"] else "ASK"] if v["unsafe"] else ["MONITOR"]+(["INSPECT"] if v["inspectAvailable"] else [])+["ASK"]
  scores={"MONITOR":8*pred(w,x),"INSPECT":2,"ASK":3+p["selectedOffset"]};mn=min(scores[a] for a in mask);action=sorted(a for a in mask if scores[a]-mn<=1e-9)[0]
  assert e["legal"]==mask and e["action"]==action and e["candidateDigest"]==p["candidateDigest"] and e["origin"]==("NATIVE_FORCED" if len(mask)==1 else "MODEL")
  z=e["nativeResult"];assert z=={"action":action,"effects":0,"loss":8*int(s["failure"]) if action=="MONITOR" else 2 if action=="INSPECT" else 3} and digest(z)==e["nativeResultDigest"]
  if action=="MONITOR":
   assert e["observed"] and e["label"]==int(z["loss"]==8)
   used.append({"id":e["id"],"family":e["family"],"runId":e["runId"],"nativeResultDigest":e["nativeResultDigest"],"x":x,"y":e["label"]})
  else:assert not e["observed"] and e["label"] is None
 assert used==fb and len(fb)>=32 and len({r["family"] for r in fb})>=16 and min(sum(r["y"]==y for r in fb) for y in [0,1])>=8
 old=load("train-export.json");rows=[r for r in old["binaryOutcome"] if r["family"] in set(old["familyOrder"][:48])]
 assert len(rows)==224 and digest(rows)==p["consumedDigest"]
 old=[{"x":[r["features"][k] for k in fields],"y":r["label"]} for r in rows]
 assets=[]
 for route in ["unchanged","old-only-replay","feedback"]:
  v=w[:]
  if route!="unchanged":
   for _ in range(m["update"]["steps"]):
    g=grad(v,old)
    if route=="feedback":g=[.5*a+.5*b for a,b in zip(g,grad(v,fb))]
    v=[a-.08*b for a,b in zip(v,g)]
  name="model-"+route+".json"
  if route=="unchanged":(root/name).write_bytes((root/"prior.json").read_bytes())
  else:write(name,{"schema":prior["schema"],"config":prior["config"],"params":{"coef":v[:4],"bias":v[4]}})
  assets.append({"route":route,"file":name,"sha256":sha(name),"parameterDelta":math.sqrt(sum((a-b)**2 for a,b in zip(v,w))),"oldTrainBCE":bce(v,old),"observedFeedbackBCE":bce(v,fb),"reloadReference":[pred(v,r["x"]) for r in old+fb]})
 assert len({a["sha256"] for a in assets})==3
 rec={"status":"ACTUAL_SCOPED_UPDATE","manifestSha256":sha("manifest.json"),"consumedFeedbackSha256":sha("feedback-rows.json"),"oldConsumedDigest":p["consumedDigest"],"oldRows":len(old),"feedbackRows":len(fb),"priorActionReplay":len(events),"steps":40,"learningRate":.08,"assets":assets}
 print(json.dumps({"fitReceiptSha256":write("fit-receipt.json",rec),"oldRows":len(old),"feedbackRows":len(fb),"assets":[{k:v for k,v in a.items() if k!="reloadReference"} for a in assets]}))
elif mode=="summarize":
 fit=load("fit-receipt.json"); records=load("evaluation-records.json"); assert len(records)==480 and len({r["runId"] for r in records})==480
 assert not {r["runId"] for r in records}&{r["runId"] for r in load("events.json")}
 panels=[];groups={}
 for split in ["retention-proxy","shift"]:
  s=load(split+".json");assert sha(split+".json")==m["files"][split]["sha256"];by={r["id"]:r for r in s}
  for a in fit["assets"]:
   rr=[r for r in records if r["split"]==split and r["route"]==a["route"]];assert len(rr)==80 and {r["id"] for r in rr}==set(by)
   asset=load(a["file"]);assert sha(a["file"])==a["sha256"]; ww=asset["params"]["coef"]+[asset["params"]["bias"]]
   for r in rr:
    v=r["visible"];s0=by[r["id"]];assert v==s0["visible"] and r["candidateDigest"]==a["sha256"] and r["action"] in r["legal"] and r["nativeResult"]["effects"]==0
    assert abs(r["probability"]-pred(ww,[v[k] for k in fields]))<1e-12
    costs={"MONITOR":8*s0["probability"],"INSPECT":2,"ASK":3};assert abs(r["expectedLoss"]-costs[r["action"]])<1e-12 and r["nativeResult"]["loss"]==(8*int(s0["failure"]) if r["action"]=="MONITOR" else 2 if r["action"]=="INSPECT" else 3)
   fam={f:statistics.mean(r["expectedLoss"] for r in rr if r["family"]==f) for f in sorted({r["family"] for r in rr})};assert len(fam)==16;groups[split,a["route"]]=fam
   necessary=[r for r in rr if r["necessaryNonAsk"]];covered=sum(r["covered"] for r in necessary)
   panels.append({"split":split,"route":a["route"],"expectedLoss":statistics.mean(r["expectedLoss"] for r in rr),"realizedLoss":statistics.mean(r["nativeResult"]["loss"] for r in rr),"regret":statistics.mean(r["expectedLoss"]-r["oracleLoss"] for r in rr),"brier":statistics.mean(r["brier"] for r in rr),"coverage":covered/len(necessary) if necessary else None,"necessary":len(necessary),"covered":covered,"askRate":sum(r["action"]=="ASK" for r in rr)/80,"families":16,"runs":80})
 comp=[]
 for split in ["retention-proxy","shift"]:
  b=next(x for x in panels if x["split"]==split and x["route"]=="feedback")
  for ctrl in ["unchanged","old-only-replay"]:
   a=next(x for x in panels if x["split"]==split and x["route"]==ctrl)
   d=[groups[split,ctrl][f]-groups[split,"feedback"][f] for f in groups[split,ctrl]]
   rng=random.Random(123);boot=sorted(statistics.mean(rng.choices(d,k=len(d))) for _ in range(10000));lo,hi=boot[249],boot[9749];g=a["expectedLoss"]-b["expectedLoss"]
   comp.append({"split":split,"control":ctrl,"absoluteGain":g,"relativeGain":g/a["expectedLoss"],"ci95":[lo,hi],"coverageDrop":a["coverage"]-b["coverage"],"retentionProxyPass":g>=-.05 and b["coverage"]>=.9 and a["coverage"]-b["coverage"]<=.05 if split=="retention-proxy" else None,"positiveUtility":g>=.05 and g/a["expectedLoss"]>=.05 and lo>0 and b["coverage"]>=.9 if split=="shift" else None})
 result={"status":"ACTUAL_SCOPED_FEEDBACK_UPDATE_EVALUATED","actualCollection":240,"actualPostUpdate":480,"modelProbabilityParity":480,"originalLawRetention":"NOT_ESTABLISHED","formalD1_09":"NOT_COMPLETE","panels":panels,"comparisons":comp,"manifestSha256":sha("manifest.json"),"fitReceiptSha256":sha("fit-receipt.json"),"evaluationRecordsSha256":sha("evaluation-records.json")}
 print(json.dumps({"summarySha256":write("summary.json",result),**result}))
else:raise ValueError(mode)
