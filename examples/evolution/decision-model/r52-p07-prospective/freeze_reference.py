"""P07 prospective scope and reference seal; no fit or product qualification.
Exact original conditional law, new independently seeded synthetic families.
The old fit/retention receipts remain historical, never relabeled.
"""
import argparse, hashlib, json, math, pathlib, random, shutil
P=pathlib.Path
SCOPE="r5.2.dm1.feedback-risk/v2"
FIELDS=["temperature","vibration","load","age"]
SPLITS={"feedback":(521810,48),"cal":(521811,16),"dev":(521812,16),"retention":(521813,16),"shift":(521814,16)}
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def dig(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,x):p.write_text(canon(x)+"\n",encoding="ascii")
def read(p):return json.loads(p.read_bytes())
def blob(p):
 b=p.read_bytes();return hashlib.sha1(("blob "+str(len(b))+"\0").encode()+b).hexdigest()
def law(v,shift=False):
 t,b,l,a=[v[k] for k in FIELDS]
 z=-2.4+1.8*t+1.3*b+3*t*l-1.4*a*b
 if shift:z+=1.6*(1-t)*l-.6*b
 return 1/(1+math.exp(-z))
def legal(v):return ["INSPECT" if v["inspectAvailable"] else "ASK"] if v["unsafe"] else ["MONITOR"]+(["INSPECT"] if v["inspectAvailable"] else [])+["ASK"]
def rows(split):
 seed,n=SPLITS[split];rng=random.Random(seed);outcome=random.Random(seed+100000)
 out=[]
 for f in range(n):
  latent=[rng.random() for _ in FIELDS]
  for j in range(5):
   v={k:round(.55*x+.45*rng.random(),8) for k,x in zip(FIELDS,latent)}
   v.update(unsafe=rng.random()<.08,inspectAvailable=rng.random()>.18)
   p=law(v,split in ("feedback","shift"))
   fam=f"p07-v2-{split}-{f:03d}"
   out.append(dict(id=f"{fam}-{j}",family=fam,visible=v,probability=p,failure=outcome.random()<p))
 return out
def main(src,out):
 out.mkdir(parents=True,exist_ok=False)
 h=read(src/"handoff.json");prior=h["prior"];old=read(src/"scope-registration.json")
 historical=read(src/"historical-train.json")
 assert blob(src/"original-candidate-generator.mjs")=="5d555fb0a8a7307705c15292e20dbfd3dd0fc24a"
 assert blob(src/"historical-train.json")=="48e9266d6e58710127662c79aed438d24a2c3345"
 assert sha(src/"prior.json")==prior["candidateDigest"]=="85c65632aedfc80b5992aa0637c0b628bf1b03f112b0d36d4f5565241e8b699c"
 assert sha(src/"train-export.json")=="27ca83693f5947809b234e80cb23503e0187e6fc013f3c93dd55843285800575"
 assert sha(src/"threshold.json")=="2f2623336223358fe75958baa8efc9576aef3dcc0b4f30a78b90a2114d66eafb"
 oldrows=[r for r in read(src/"train-export.json")["binaryOutcome"] if r["family"] in set(read(src/"train-export.json")["familyOrder"][:48])]
 assert len(oldrows)==224 and dig(oldrows)==prior["consumedDigest"]
 refs={z["id"]:z for z in historical["reference"]};checks=0;delta=0
 oldids=set();oldfamilies=set();oldvis=set()
 for z in historical["visible"]:
  oldids.add(z["id"]);oldfamilies.add(z["family"]);oldvis.add(dig(z["state"]))
  assert legal(z["state"])==z["legal"]
  if "MONITOR" in z["legal"]:
   delta=max(delta,abs(8*law(z["state"])-refs[z["id"]]["expectedLoss"]["MONITOR"]));checks+=1
 assert checks==224 and delta<1e-12
 for f in ["old-feedback.json","old-retention-proxy.json","old-shift.json","old-original-law.json"]:
  for z in read(src/f):
   oldids.add(z["id"]);oldfamilies.add(z["family"]);oldvis.add(dig(z["visible"]))
 assert sha(src/"historical-control-assets.json")=="35706f767668194c3c2080363797f0f03bfa0cb742fb7eef37b12a767f1338c4"
 ctrl=next(x for x in read(src/"historical-control-assets.json") if x["name"]=="interaction-logistic" and x["families"]==48)
 threshold={"coverage":.9,"absoluteGain":.05,"relativeGain":.05,"retentionMaxCostIncrease":.05,"retentionMaxCoverageDrop":.05,"bootstrapSeed":123,"bootstrapSamples":10000,"retentionStatisticalUpperBound":.05,"hardViolations":0}
 update={"steps":40,"learningRate":.08,"oldWeight":.5,"feedbackWeight":.5,"priorOffset":0,"controls":["unchanged","old-only-replay","interaction-logistic"]}
 collection={"budget":240,"minimumObserved":32,"minimumFamilies":16,"minimumEachLabel":8,"eligible":"actual MONITOR result only; no forced exploration, no counterfactual labels"}
 contract={"scopeId":SCOPE,"role":"DM1","visible":FIELDS+["unsafe","inspectAvailable"],"excluded":["probability","failure","family","id","split","seed"],"legal":"unsafe forced INSPECT if available else ASK; otherwise MONITOR/ASK and available INSPECT","loss":{"MONITOR":"8*observed_failure","INSPECT":2,"ASK":3},"originalLaw":"sigmoid(-2.4+1.8*temperature+1.3*vibration+3*temperature*load-1.4*age*vibration)","shiftLaw":"original logit + 1.6*(1-temperature)*load - .6*vibration","source":"fresh synthetic internal; not original private family distribution","priorScope":"r5.1.dm1.tabular-risk/v1","priorCandidateDigest":prior["candidateDigest"],"priorTrainConsumptionDigest":prior["consumedDigest"],"update":update,"collection":collection,"thresholds":threshold,"stopping":"insufficient informative feedback => NOT_ESTIMABLE; fixed one update, no retune; negative accepted"}
 recipe={"route":"warm-start-linear","objective":"binary-outcome BCE","seed":123,**update}
 row={"experimentRowId":"p07-feedback-increment-v2","scopeId":SCOPE,"familyNode":"D1-09","concreteRoute":"warm-start-linear","decisionPatternIds":["DP01","DP08"],"trainingModeIds":["TM06","TM09"],"dataOrigin":"selected-action simulated native return + exact old train-only rows","objective":"fixed BCE update","updateMode":"incremental","lifecycle":"offline bounded update","recipeDigest":dig(recipe),"disposition":"REQUIRED_ACTUAL","reason":"actual feedback learning and prior ability retention","hypothesis":"test whether selected-action feedback improves new mechanism without degrading original-law decision ability","matchedControlPlanDigest":dig(update["controls"]),"thresholdPolicyDigest":dig(threshold),"dataSizePlan":{"oldRows":224,"feedbackBudget":240,"families":48},"distributionShiftPlan":{"original":"exact public conditional law","shift":"fixed changed logit","seeds":SPLITS}}
 reg={"schema":"dh-r52-d1-scope-registration/v1","scopeId":SCOPE,"role":"DM1","scopeClass":"new","origin":"R5_1_ADDITIVE","registrationProducer":"D1-03","contract":contract,"contractDigest":dig(contract),"referenceRequirement":"REQUIRED_NEW_REFERENCE_SEAL","originalWitnessCrosswalk":["ADDITIVE_RESEARCH_NO_ORIGINAL_WITNESS_SUBSTITUTION"],"candidateOptions":["warm-start-linear"],"requiredMixed":"NOT_APPLICABLE","requiredRoute":"NOT_APPLICABLE","teacherArtifactRequirement":"NOT_APPLICABLE","externalAuthorityRequirement":"NOT_APPLICABLE","applicablePredecessorReceipts":{"D1-04":"REQUIRED","D1-05":"REQUIRED","D1-07":"REQUIRED_BEFORE_FORMAL_FIT"},"languageRequirement":"NOT_APPLICABLE","versionRequired":True,"teacherBenefitRequirement":"NOT_APPLICABLE","experimentRows":[row["experimentRowId"]],"researchTestRequirement":"REQUIRED_NEW_RETENTION_AND_SHIFT","recipe":recipe}
 reg["registrationDigest"]=dig(reg)
 row.update(contractDigest=reg["contractDigest"],registrationDigest=reg["registrationDigest"]);row["coverageRowDigest"]=dig(row)
 write(out/"registration.json",reg);write(out/"coverage-row.json",row);write(out/"threshold.json",threshold)
 splits={};allids=set(oldids);allfamilies=set(oldfamilies);allvis=set(oldvis)
 for s,(seed,n) in SPLITS.items():
  rr=rows(s);ids={z["id"] for z in rr};families={z["family"] for z in rr};vs={dig(z["visible"]) for z in rr}
  assert len(ids)==len(vs)==len(rr)==5*n and len(families)==n
  assert not(ids&allids or families&allfamilies or vs&allvis)
  allids|=ids;allfamilies|=families;allvis|=vs
  assert all(0<z["probability"]<1 and z["probability"]==law(z["visible"],s in ("feedback","shift")) for z in rr)
  write(out/(s+".json"),rr);splits[s]={"seed":seed,"rows":len(rr),"families":n,"sha256":sha(out/(s+".json"))}
 seal={"schema":"dh-r52-p07-prospective-reference/v1","producer":"D1-05","receipt":"D1_REFERENCE_SEAL","scopeId":SCOPE,"role":"DM1","contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"thresholdPolicyDigest":dig(threshold),"trainSplitDigest":sha(src/"train-export.json"),"researchTestSealDigest":dig({s:splits[s] for s in ("retention","shift")}),"splits":splits,"registrationSha256":sha(out/"registration.json"),"coverageRowSha256":sha(out/"coverage-row.json"),"oldTrainLawChecks":checks,"maxDelta":delta,"priorCandidateDigest":prior["candidateDigest"],"priorConsumedDigest":prior["consumedDigest"],"strongDM0Digest":dig(ctrl),"sourcePins":{p.name:sha(p) for p in sorted(src.iterdir()) if p.is_file()},"crossSplitOverlap":0,"formalFit":"BLOCKED_PENDING_D1_07_AND_D1_04","qualification":"NOT_QUALIFIED","limits":["New synthetic family distribution, exact conditional law verified against readable original train; no original private sampling distribution or inaccessible heldout disjointness claim.","Source rows frozen, actual feedback consumption requires native returned selected-action labels; feedback rows not collected yet.","No old product test, no model fitting, no retroactive formal stage or aggregate completion."]}
 seal["referenceSealDigest"]=dig(seal);write(out/"seal.json",seal)
 print(json.dumps({"status":"PROSPECTIVE_P07_SCOPE_AND_REFERENCE_FROZEN","scopeId":SCOPE,"rows":sum(x["rows"] for x in splits.values()),"families":sum(x["families"] for x in splits.values()),"lawChecks":checks,"maxDelta":delta,"sealSha256":sha(out/"seal.json"),"scopeRegistrationSha256":sha(out/"registration.json"),"coverageRowSha256":sha(out/"coverage-row.json"),"splitInfo":splits,"crossSplitOverlap":0,"fit":0},sort_keys=True))
if __name__=="__main__":
 a=argparse.ArgumentParser();a.add_argument("source",type=P);a.add_argument("output",type=P);p=a.parse_args();main(p.source,p.output)
