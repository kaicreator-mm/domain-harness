"""Verify original Node24 vs Node22 overlap and paired family statistics; preserve historical receipts."""
import hashlib,json,sys,statistics,random
from pathlib import Path
old,new=map(Path,sys.argv[1:3])
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
a,b=load(old/"summary.json"),load(new/"summary.json")
assert sha(old/"summary.json")=="fea419061a0572ccbcf4d1cccc360a6bfccfbe7cc3774fabc08bbb06f9a4b1fd"
assert a["commonIdentity"]==b["commonIdentity"] and a["fitReceipts"]==b["fitReceipts"]
assert b["runtime"]["node"]=="v22.12.0" and b["actualFits"]==0
x,y=load(old/"workflow-receipts.json"),load(new/"workflow-receipts.json")
assert sha(old/"workflow-receipts.json")==a["rawReceiptSha256"] and sha(new/"workflow-receipts.json")==b["rawReceiptSha256"]
def key(r):return tuple(r[k] for k in ["scope","split","route","id"])
def semantic(r):
 z=r["actual"]
 return {**{k:v for k,v in r.items() if k!="actual"},"actual":{k:v for k,v in z.items() if k not in ["runId","workflowScopeId"]}}
lookup={key(r):r for r in y};assert len(lookup)==len(y)==1360
assert len({key(r) for r in x})==len(x)==1040
for r in x:assert semantic(r)==semantic(lookup[key(r)]),key(r)
assert len({r["actual"]["runId"] for r in y})==1360
comparisons=[]
for v in b["comparisons"]:
 rows=[r for r in y if r["split"]==v["split"] and r["route"] in (v["route"],v["control"])]
 fam={}
 for r in rows:fam.setdefault(r["family"],{}).setdefault(r["route"],[]).append(r["expected"])
 assert len(fam)==16 and all(set(z)=={v["route"],v["control"]} and all(len(t)==5 for t in z.values()) for z in fam.values())
 gains=[statistics.mean(z[v["control"]])-statistics.mean(z[v["route"]]) for k,z in sorted(fam.items())]
 assert abs(statistics.mean(gains)-v["gain"])<1e-12
 rng=random.Random(123);boot=sorted(statistics.mean(rng.choices(gains,k=16)) for _ in range(10000));ci=[boot[249],boot[9749]]
 comparisons.append({**v,"families":16,"ci95":ci,"positiveUtility":v["positivePointGate"] and ci[0]>0})
# Compare native and newly fitted control on frozen splits; no new selection from test.
control=[]
for split in ["dev","original","range","mechanism"]:
 rows=[r for r in y if r["split"]==split and r["route"] in ["native-pressure","fitted-pressure-cost"]]
 q={r["id"]:r for r in rows if r["route"]=="native-pressure"};w=[r for r in rows if r["route"]=="fitted-pressure-cost"]
 assert len(q)==len(w)==80
 control.append({"split":split,"sameAction":sum(r["actual"]["action"]==q[r["id"]]["actual"]["action"] for r in w),"rows":80,"meanExpectedDifference":statistics.mean(r["expected"]-q[r["id"]]["expected"] for r in w)})
z={"status":"NODE22_SCOPED_RUNTIME_REPLAY_AND_COMPARATOR_COMPLETE","oldSummarySha256":sha(old/"summary.json"),"newSummarySha256":sha(new/"summary.json"),"commonCoreIdentities":len(a["commonIdentity"]),"exactSemanticOverlap":1040,"newComparatorCalls":320,"actualCalls":1360,"runtime":b["runtime"],"selectedOnDev":b["selection"]["chosen"],"pairedBootstrap":{"seed":123,"samples":10000,"comparisons":comparisons,"positiveUtilityCount":sum(r["positiveUtility"] for r in comparisons)},"controlParity":control,"limits":["Retrospective supplement on frozen already evaluated test; no new blind holdout.","Node22.12 actual source-build runtime, not historical exact SDK representation.","No original old-law retention or product qualification."]}
(new/"parity-statistics.json").write_text(json.dumps(z,sort_keys=True,separators=(",",":"))+"\n");print(json.dumps(z))
