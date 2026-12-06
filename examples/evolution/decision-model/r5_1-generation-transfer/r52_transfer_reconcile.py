"""Read-only reconciliation of frozen transfer references and actual receipts.
No training, no new holdout access beyond existing R5.2 synthetic archives.
"""
import hashlib,json,random,statistics,sys,math
from pathlib import Path
root=Path(sys.argv[1]);out=Path(sys.argv[2]);assert not out.exists()
def raw(p):return (root/p).read_bytes()
def read(p):return json.loads(raw(p))
def sha(p):return hashlib.sha256(raw(p)).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def dig(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def close(a,b):return math.isclose(a,b,rel_tol=1e-12,abs_tol=1e-12)
base=read("transfer/summary.json");assert sha("transfer/summary.json")=="fea419061a0572ccbcf4d1cccc360a6bfccfbe7cc3774fabc08bbb06f9a4b1fd"
bridge=read("transfer/original-law-bridge-raw.json");bsummary=read("transfer/original-law-bridge-summary.json")
assert sha("transfer/original-law-bridge-raw.json")==bsummary["rawSha256"] and bsummary["semanticParity"]==80
assert sha("transfer/workflow-receipts.json")==base["rawReceiptSha256"]
q="transfer/queue/";qm=read(q+"reference-manifest.json");reg=read(q+"registration.json");tr=read(q+"train-export.json")
assert sha(q+"reference-manifest.json")=="ad2dbe55ad84e2f0be8804ac14516df49875bd1b3aeb6cc96723809bf0238bdb"
assert sha(q+"registration.json")==qm["registrationSha256"] and sha(q+"train-export.json")==qm["trainSha256"]
assert qm["scopeId"]==reg["scopeId"]==tr["scopeId"]
seen_ids=set();seen_families=set();seen_visible=set();splits={};total=0
for name,rows in [("train",tr["states"])]+[(s,read(q+s+".json")) for s in ("dev","original","range","mechanism")]:
 if name!="train":assert sha(q+name+".json")==qm["splits"][name]["sha256"]
 counts={};ids=set();vs=set()
 for z in rows:
  assert z["id"] not in ids;ids.add(z["id"]);counts[z["family"]]=counts.get(z["family"],0)+1;v=z["visible"];vs.add(dig(v))
  mask=["ADD_WORKER" if v["workerAvailable"] else "DEFER"] if v["overload"] else ["HOLD"]+(["ADD_WORKER"] if v["workerAvailable"] else [])+["DEFER"]
  assert set(z["costs"])==set(mask) and all(0<=x<=12.5 for x in z["costs"].values())
  if name!="train":assert set(z["realized"])==set(mask) and all(0<=x<=12.5 for x in z["realized"].values())
 assert len(rows)==(240 if name=="train" else 80) and len(counts)==(48 if name=="train" else 16) and set(counts.values())=={5}
 assert not (ids&seen_ids or set(counts)&seen_families or vs&seen_visible)
 seen_ids|=ids;seen_families|=set(counts);seen_visible|=vs;total+=len(rows)
 splits[name]={"rows":len(rows),"families":len(counts),"sha256":sha(q+("train-export.json" if name=="train" else name+".json"))}
assert total==560 and len(seen_families)==112 and len(seen_ids)==560
fits=[]
for i,(name,scope,cfg) in enumerate([("old-fit","old","config-48.json"),("queue-fit24","queue","config-24.json"),("queue-fit48","queue","config-48.json")]):
 d="transfer/"+name+"/";r=read(d+"receipt.json")
 assert r==base["fitReceipts"][i] and r["commonIdentity"]==base["commonIdentity"]==bsummary["commonIdentity"]
 assert sha(d+"model.json")==r["candidateDigest"] and sha("transfer/"+scope+"/"+cfg)==r["configSha256"]
 assert r["maxDelta"]<1e-9
 if scope=="queue":assert r["seal"]["referenceManifestSha256"]==sha(q+"reference-manifest.json") and r["seal"]["registrationSha256"]==sha(q+"registration.json")
 fits.append({"scopeId":r["scopeId"],"recipe":r["recipe"],"families":r["families"],"configSha256":r["configSha256"],"actualTrainingReceiptSha256":sha(d+"receipt.json"),"candidateDigest":r["candidateDigest"],"consumedDigest":r["consumedDigest"],"trainRows":r["rows"],"reloadRows":r["reloadCount"],"maxDelta":r["maxDelta"],"seal":r["seal"]})
rr=bridge["records"];assert len(rr)==80 and len({z["actual"]["runId"] for z in rr})==80
fam={}
for z in rr:
 fam.setdefault(z["family"],[]).append(z["controlExpectedLoss"]-z["expectedLoss"])
assert len(fam)==16 and all(len(v)==5 for v in fam.values())
d=[statistics.mean(v) for _,v in sorted(fam.items())];rng=random.Random(123);boot=sorted(statistics.mean(rng.choices(d,k=16)) for _ in range(10000));g=statistics.mean(d);assert close(g,bsummary["controlExpectedLoss"]-bsummary["expectedLoss"])
result={"schema":"r52-two-domain-transfer-reconciliation/v1","status":"ACTUAL_TWO_DOMAIN_COMMON_CORE_EVIDENCE_RECONCILED_SCOPE_LIMITS_RETAINED","sourceHead":"70442adc31a1690ae326424e263b05ace03ac069","sharedHistoricalCore":base["commonIdentity"],"fits":fits,"reusedActualFits":3,"reusedReloadRows":sum(r["reloadRows"] for r in fits),"queueReference":{"registrationSha256":qm["registrationSha256"],"manifestSha256":sha(q+"reference-manifest.json"),"splits":splits,"totalRows":total,"families":len(seen_families),"partitionDisjointChecks":["scenario ID","family","exact canonical visible state"],"nativeLegalCostRowsChecked":total,"source":"synthetic stochastic bounded queue cost","originalWitnessSubstitution":False},"oldReference":{"manifestSha256":bsummary["referenceManifestSha256"],"referenceType":"fresh exact conditional law from M102, already evaluated","newCommonSDKCalls":80,"semanticParity":80,"reusedPriorModelCalls":80,"reusedStrongControlCalls":80,"expectedLoss":bsummary["expectedLoss"],"strongDM0ExpectedLoss":bsummary["controlExpectedLoss"],"absoluteGain":g,"relativeGain":g/bsummary["controlExpectedLoss"],"familyCI95":[boot[249],boot[9749]],"coverage":bsummary["coverage"],"positiveUtility":False,"realizedLoss":bsummary["realizedLoss"],"controlRealizedLoss":bsummary["controlRealizedLoss"]},"queueComparisons":base["comparisons"],"historicalTransferRawSha256":base["rawReceiptSha256"],"bridgeRawSha256":bsummary["rawSha256"],"formalD1_11":"NOT_COMPLETE","limits":["Old and queue actual fit receipts have identical historical nine-file core; current generate.py and legal_queue_adapter.py subsequently generalized in M99, not represented as identical historical bytes.","Current actual common consumer and portable runtime retain exact historical identity; this bridge repeats known reference semantics, not new independent research.","Queue frozen scope contract explicitly scoped synthetic, not formal D1-11; no retrospective claim of formal pretraining receipt.","Original private family distribution not established; no original heldout or product Q access; no adoption or release.","Formal scope-stage field reconciliation and aggregate prerequisites remain; no further unchanged fit or proxy sweep justified."]}
out.write_text(canon(result)+"\n");print(canon({k:v for k,v in result.items() if k not in ("sharedHistoricalCore","fits","queueComparisons")}))
