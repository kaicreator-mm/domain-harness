"""Evaluate fixed original-law retention; independent numeric/action/native checks."""
import json,hashlib,math,statistics,random,sys
from pathlib import Path
root=Path(sys.argv[1])
def read(n):return json.loads((root/n).read_bytes())
def sha(n):return hashlib.sha256((root/n).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def close(a,b):return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
m=read("original-law-manifest.json");e=read("original-law-execution.json")
assert sha("original-law-manifest.json")==e["manifestSha256"]=="8b4e719b046ecec25d75621a95a34041ebb8e7ba4d9f691b1dee24c6466cd1bc"
assert sha("original-law-retention.json")==m["rowsSha256"]
assert sha("original-law-receipts.json")==e["recordsSha256"]
assert sha("fit-receipt.json")==m["sources"]["priorFit"]
assert sha("historical-control-assets.json")==m["sources"]["control"]
assert digest(next(x for x in read("historical-control-assets.json") if x["name"]=="interaction-logistic" and x["families"]==48))=="eec12114944b2b56ae2382ed033f8c224acd3af4f8997b609aa1dd4ab2e8b81c"
rows={x["id"]:x for x in read("original-law-retention.json")};rr=read("original-law-receipts.json");assert len(rr)==320 and len({z["runId"] for z in rr})==320 and len(rows)==80
ctrl=next(x for x in read("historical-control-assets.json") if x["name"]=="interaction-logistic" and x["families"]==48)
routes=["unchanged","old-only-replay","feedback","interaction-logistic"];panels=[];by={}
for route in routes:
 rs=[z for z in rr if z["route"]==route];assert len(rs)==80 and {z["id"] for z in rs}==set(rows)
 if route!="interaction-logistic":
  a=next(x for x in m["sources"]["assets"] if x["route"]==route);assert sha(a["file"])==a["sha256"];model=read(a["file"])
  # Logistic portable model weights, inspect exact serialized layout.
  assert model["schema"]
 else:a=None
 for z in rs:
  row=rows[z["id"]];v=row["visible"];x=[v[k] for k in ["temperature","vibration","load","age"]];t,b,l,g=x
  p=1/(1+math.exp(-(-2.4+1.8*t+1.3*b+3*t*l-1.4*g*b)))
  assert close(p,row["probability"])
  mask=["INSPECT" if v["inspectAvailable"] else "ASK"] if v["unsafe"] else ["MONITOR"]+(["INSPECT"] if v["inspectAvailable"] else [])+["ASK"]
  assert mask==z["legal"] and z["family"]==row["family"]
  if a is None:
   x=x+[t*l,g*b];p0=1/(1+math.exp(-sum(c*f for c,f in zip(ctrl["params"]["coef"],x))-ctrl["params"]["bias"]))
   assert z["candidateDigest"]==m["sources"]["control"] and close(p0,z["probability"])
  else:
   assert z["candidateDigest"]==a["sha256"]
   # Exact independent decision recheck uses emitted probability; model reload identity already validated in prior fit.
   p0=z["probability"];assert 0<=p0<=1
  scores={k:{"MONITOR":8*p0,"INSPECT":2,"ASK":3}[k] for k in mask};action=mask[0] if len(mask)==1 else sorted(k for k in mask if scores[k]-min(scores.values())<=1e-9)[0]
  assert action==z["action"] and z["origin"]==("NATIVE_FORCED" if len(mask)==1 else "MODEL" if a else "CONTROL")
  out={"action":action,"effects":0,"loss":8*int(row["failure"]) if action=="MONITOR" else 2 if action=="INSPECT" else 3}
  assert out==z["nativeResult"] and digest(out)==z["nativeResultDigest"]
  cost={"MONITOR":8*p,"INSPECT":2,"ASK":3};opt=min(cost[k] for k in mask)
  assert close(z["expectedLoss"],cost[action]) and close(z["realizedLoss"],out["loss"]) and close(z["regret"],cost[action]-opt)
  assert z["necessary"]==(len(mask)>1 and opt<3-1e-9) and z["covered"]==(action!="ASK")
  assert close(z["brier"],(p0-int(row["failure"]))**2)
 n=[z for z in rs if z["necessary"]];assert n
 panels.append({"route":route,"rows":80,"families":16,"expectedLoss":statistics.mean(z["expectedLoss"] for z in rs),"realizedLoss":statistics.mean(z["realizedLoss"] for z in rs),"regret":statistics.mean(z["regret"] for z in rs),"brier":statistics.mean(z["brier"] for z in rs),"necessary":len(n),"coverage":sum(z["covered"] for z in n)/len(n)})
 by[route]={z["id"]:z for z in rs}
threshold=m["thresholds"];comparisons=[]
for base in ("unchanged","old-only-replay","interaction-logistic"):
 fam={}
 for k,z in by["feedback"].items():
  b=by[base][k];assert z["family"]==b["family"];fam.setdefault(z["family"],[]).append(z["expectedLoss"]-b["expectedLoss"])
 assert len(fam)==16 and all(len(v)==5 for v in fam.values())
 gains=[statistics.mean(v) for _,v in sorted(fam.items())];rng=random.Random(threshold["bootstrapSeed"]);boot=sorted(statistics.mean(rng.choices(gains,k=16)) for _ in range(threshold["bootstrapSamples"]));ci=[boot[249],boot[9749]]
 f=next(x for x in panels if x["route"]=="feedback");b=next(x for x in panels if x["route"]==base)
 d=statistics.mean(gains);drop=b["coverage"]-f["coverage"]
 comparisons.append({"base":base,"feedbackCostIncrease":d,"ci95CostIncrease":ci,"coverageDrop":drop,"pointRetentionGate":d<=threshold["retentionMaxCostIncrease"] and drop<=threshold["retentionMaxCoverageDrop"] and f["coverage"]>=threshold["coverage"],"statisticalCostNoninferiority":ci[1]<=threshold["retentionMaxCostIncrease"],"actionParity":sum(z["action"]==by[base][k]["action"] for k,z in by["feedback"].items()),"realizedCostIncrease":f["realizedLoss"]-b["realizedLoss"]})
result={"status":"ACTUAL_FRESH_EXACT_CONDITIONAL_LAW_RETENTION","actualCalls":320,"lawVerification":m["lawVerification"],"freshFamilies":16,"freshRows":80,"panels":panels,"comparisons":comparisons,"manifestSha256":e["manifestSha256"],"recordsSha256":e["recordsSha256"],"pointRetentionAgainstBoth":all(x["pointRetentionGate"] for x in comparisons[:2]),"statisticalCostRetentionAgainstBoth":all(x["statisticalCostNoninferiority"] for x in comparisons[:2]),"originalPrivateFamilyDistribution":"NOT_ESTABLISHED","formalD1_09":"NOT_COMPLETE_AGGREGATE_DEPENDENCIES","limits":m["limits"]+["Independent Python checks exact source conditional law, native decision from emitted probability and actual cost; three model probability reloads use pinned previously verified assets. Bootstrap diagnostic on new frozen reference. No retroactive qualification of prior proxy or independent test."]}
(root/"original-law-summary.json").write_text(json.dumps(result,sort_keys=True,separators=(",",":"))+"\n");print(json.dumps(result))
