"""Exact frozen DM0 asset and matched family comparison on the existing P07 proxy/shift."""
import hashlib,json,math,random,statistics,sys
from pathlib import Path
root=Path(sys.argv[1])
def load(n):return json.loads((root/n).read_bytes())
def sha(n):return hashlib.sha256((root/n).read_bytes()).hexdigest()
def canonical(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(x):return hashlib.sha256(canonical(x).encode()).hexdigest()
h=load("handoff.json");m=load("manifest.json");s=load("summary.json");e=load("frozen-control-execution.json")
assert sha("historical-control-assets.json")==e["assetSourceSha256"]=="35706f767668194c3c2080363797f0f03bfa0cb742fb7eef37b12a767f1338c4"
a=next(x for x in load("historical-control-assets.json") if x["name"]=="interaction-logistic" and x["families"]==48)
assert digest(a)=="eec12114944b2b56ae2382ed033f8c224acd3af4f8997b609aa1dd4ab2e8b81c"
assert a["rows"]==224 and h["prior"]["strongDM0"]["name"]==a["name"] and h["prior"]["strongDM0"]["families"]==48
assert sha("summary.json")=="85d0c38f3befa1a29517aa48be9c8a9d8973f00ccd88166649eb6904a88247e9"
assert sha("manifest.json")==e["manifestSha256"]==s["manifestSha256"]
assert sha("frozen-control-receipts.json")==e["recordsSha256"]
assert sha("evaluation-records.json")==s["evaluationRecordsSha256"]
old=load("evaluation-records.json");new=load("frozen-control-receipts.json")
assert len(old)==480 and len(new)==160 and len({x["runId"] for x in old+new})==640
def close(a,b):return math.isclose(a,b,abs_tol=1e-12,rel_tol=1e-12)
panels=[];comp=[]
for split in ("retention-proxy","shift"):
 assert sha(split+".json")==m["files"][split]["sha256"]
 refs={z["id"]:z for z in load(split+".json")}
 rs=[z for z in new if z["split"]==split];assert len(rs)==80 and len({z["id"] for z in rs})==80 and set(refs)=={z["id"] for z in rs}
 for z in rs:
  ref=refs[z["id"]];v=ref["visible"];assert v==z["visible"] and ref["family"]==z["family"]
  x=[v[k] for k in ("temperature","vibration","load","age")];x += [x[0]*x[2],x[3]*x[1]]
  p=1/(1+math.exp(-sum(c*t for c,t in zip(a["params"]["coef"],x))-a["params"]["bias"]))
  assert close(p,z["probability"])
  mask=["INSPECT" if v["inspectAvailable"] else "ASK"] if v["unsafe"] else ["MONITOR"]+(["INSPECT"] if v["inspectAvailable"] else [])+["ASK"]
  assert mask==z["legal"]
  sc={k:{"MONITOR":8*p,"INSPECT":2,"ASK":3}[k] for k in mask}
  action=mask[0] if len(mask)==1 else sorted(k for k in mask if sc[k]-min(sc.values())<=1e-9)[0]
  assert action==z["action"] and z["policyCalls"]==int(len(mask)>1) and z["nativeCalls"]==1
  result={"action":action,"effects":0,"loss":8*int(ref["failure"]) if action=="MONITOR" else 2 if action=="INSPECT" else 3}
  assert result==z["nativeResult"] and digest(result)==z["nativeResultDigest"]
  cost={"MONITOR":8*ref["probability"],"INSPECT":2,"ASK":3}
  assert close(cost[action],z["expectedLoss"]) and close(min(cost[k] for k in mask),z["oracleLoss"])
  assert z["necessaryNonAsk"]==(len(mask)>1 and min(cost[k] for k in mask)<3-1e-9)
 def stats(rr):
  n=[z for z in rr if z["necessaryNonAsk"]]
  return {"expectedLoss":statistics.mean(z["expectedLoss"] for z in rr),"realizedLoss":statistics.mean(z["nativeResult"]["loss"] for z in rr),"regret":statistics.mean(z["expectedLoss"]-z["oracleLoss"] for z in rr),"brier":statistics.mean(z["brier"] for z in rr),"coverage":sum(z["covered"] for z in n)/len(n),"necessary":len(n),"families":len({z["family"] for z in rr}),"runs":len(rr)}
 base=stats(rs);panels.append({"split":split,"route":"interaction-logistic",**base})
 for route in ("unchanged","old-only-replay","feedback"):
  rr=[z for z in old if z["split"]==split and z["route"]==route];assert len(rr)==80 and {z["id"] for z in rr}==set(refs)
  st=stats(rr);pr=next(z for z in s["panels"] if z["split"]==split and z["route"]==route)
  assert all(close(st[k],pr[k]) for k in st)
  by={z["id"]:z for z in rr};families={}
  for z in rs:
   w=by[z["id"]];assert z["family"]==w["family"] and z["visible"]==w["visible"]
   families.setdefault(z["family"],[]).append(z["expectedLoss"]-w["expectedLoss"])
  assert len(families)==16 and all(len(v)==5 for v in families.values())
  gains=[statistics.mean(v) for k,v in sorted(families.items())]
  g=statistics.mean(gains);assert close(g,base["expectedLoss"]-st["expectedLoss"])
  rng=random.Random(123);boot=sorted(statistics.mean(rng.choices(gains,k=16)) for _ in range(10000));ci=[boot[249],boot[9749]]
  comp.append({"split":split,"route":route,"control":"interaction-logistic","controlExpectedLoss":base["expectedLoss"],"modelExpectedLoss":st["expectedLoss"],"absoluteGain":g,"relativeGain":g/base["expectedLoss"],"ci95":ci,"controlRealizedLoss":base["realizedLoss"],"modelRealizedLoss":st["realizedLoss"],"actionParity":sum(z["action"]==by[z["id"]]["action"] for z in rs),"coverage":st["coverage"],"positiveUtility":g>=.05 and g/base["expectedLoss"]>=.05 and ci[0]>0 and st["coverage"]>=.9 and base["coverage"]>=.9})
z={"status":"ACTUAL_EXACT_HISTORICAL_DM0_CONTEXTUAL_SUPPLEMENT","actualNewWorkflowCalls":160,"reusedModelWorkflowCalls":480,"independentPolicyChecks":160,"controlAssetCanonicalSha256":digest(a),"controlSourceSha256":e["assetSourceSha256"],"controlSourceCommit":"73e952ebc0705fdb3d1472095900bd8700a57981","referenceManifestSha256":e["manifestSha256"],"priorSummarySha256":sha("summary.json"),"rawReceiptsSha256":e["recordsSha256"],"panels":panels,"comparisons":comp,"positiveUtilityCount":sum(x["positiveUtility"] for x in comp),"originalLawRetention":"NOT_ESTABLISHED","formalD1_09":"NOT_COMPLETE","limits":["Retrospective contextual comparison on already evaluated frozen synthetic proxy/shift, not new blind research or formal original-law retention.","Exact historical 48-family strong DM0 asset and selected offset 0; no refitting or selection on evaluated data.","No product Q or adoption. Original mechanism generator not located in published reference tree; no old heldout accessed."]}
(root/"frozen-control-summary.json").write_text(canonical(z)+"\n");print(canonical(z))
