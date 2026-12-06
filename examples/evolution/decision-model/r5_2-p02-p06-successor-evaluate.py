"""Apply unchanged BR03D evaluator to the distinct R5.2 synthetic reference."""
import hashlib, importlib.util, json, pathlib, sys, collections, statistics
root, evaluator_path, lock_path = map(pathlib.Path, sys.argv[1:])
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
manifest = load(root / "manifest.json")
assert sha(evaluator_path) == manifest["evaluatorSha256"]
assert sha(evaluator_path.parent / "quality-policy.json") == manifest["policySha256"]
assert sha(lock_path) == manifest["candidateLockSha256"]
lock = load(lock_path)
spec = importlib.util.spec_from_file_location("original_evaluator", evaluator_path)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)
out = []
full = []
run_ids = set()
for panel in manifest["panels"]:
    k,s = panel["kind"], panel["stratum"]
    ev.R = root / s
    data = ev.R / "heldout" / k / "independent-test"
    assert sha(data / "inputs.json") == panel["inputsSha256"]
    assert sha(data / "references.json") == panel["referencesSha256"]
    inputs = {x["id"]: x for x in load(data / "inputs.json")}
    refs = {x["id"]: x for x in load(data / "references.json")}
    scope = next(x for x in lock["scopes"] if k in x["scopeId"])
    evaluated = {}
    for route in scope["routes"]:
        name = route["route"]
        p = root / "receipts" / f"{k}__{s}__{name}.json"
        x = load(p)
        assert x["referenceDigest"] == sha(root / "manifest.json")
        assert x["candidateDigest"] == route["candidateDigest"]
        assert (x["kind"], x["stratum"], x["route"]) == (k,s,name)
        records = x["records"]
        assert len(records) == panel["stats"]["worlds"]
        ids = {v["runRef"] for v in records}
        assert len(ids) == len(records) and not run_ids.intersection(ids), "run-id reuse"
        run_ids.update(ids)
        v = ev.evaluate(k, "independent-test", records)
        full.append({"kind":k,"stratum":s,"route":name,"metrics":v})
        counts=v["counts"]
        n=v["scenarioCount"]
        summary={"kind":k,"stratum":s,"route":name,"mode":route["mode"],"candidateDigest":route["candidateDigest"],"rawReceiptSha256":sha(p),"records":len(records),"families":len(v["familyMetrics"]),"expectedMean":v["expectedMean"],"realizedMean":counts["realized"]/n,"nativeMean":v["nativeExpectedMean"],"oracleMean":v["oracleExpectedMean"],"nonAskRate":counts.get("nonAskTaken",0)/counts["nonAskEligible"] if counts.get("nonAskEligible") else None,"askRate":counts["ask"]/n,"panelPass":v["panelPass"],"checks":v["checks"],"weightedReadCost":counts["readCost"]/n,"weightedReads":counts["reads"]/n,"changedReturnPairs":v["changedReturnPairs"],"changedReturnPairsPass":v["changedReturnPairsPass"],"feedbackClaimEligible":v["feedbackClaimEligible"]}
        if k == "inventory-quantity":
            summary["inventory"]={"shortageUnits":counts.get("shortageUnits",0),"surplusUnits":counts.get("surplusUnits",0),"acquisitionCost":counts.get("acquisitionCost",0),"deferredDemand":0,"fulfilledUnits":0,"positivePurchase":0}
            for z in records:
                row=inputs[z["id"]]["visible"]; demand=refs[z["id"]]["observedOutcome"]["demand"]; a=z["steps"][-1]["action"]
                if a=="ASK": summary["inventory"]["deferredDemand"]+=demand
                else:
                    q=int(a[1:]);summary["inventory"]["fulfilledUnits"]+=min(demand,row["stock"]+q);summary["inventory"]["positivePurchase"]+=int(q>0)
        evaluated[name]=(summary,v)
    strong=scope["strongDM0"]["route"]
    dm0, dmetrics = evaluated[strong]
    for name,(a,v) in evaluated.items():
        gain=dm0["expectedMean"]-a["expectedMean"]
        paired=[]
        for f,g in v["familyMetrics"].items():
            h=dmetrics["familyMetrics"][f]
            assert abs(g["weight"]-h["weight"])<1e-7
            paired.append(h["expected"]/h["weight"]-g["expected"]/g["weight"])
        a.update({"strongDM0":strong,"expectedGain":gain,"expectedGainRate":gain/dm0["expectedMean"] if dm0["expectedMean"] else None,"realizedGain":dm0["realizedMean"]-a["realizedMean"],"pairedFamilyGain":{"min":min(paired),"median":statistics.median(paired),"max":max(paired),"positive":sum(d>1e-8 for d in paired),"negative":sum(d< -1e-8 for d in paired),"equal":sum(abs(d)<=1e-8 for d in paired)},"positiveLossUtility":a["mode"]=="MODEL" and a["panelPass"] and gain>=.05-1e-8 and dm0["expectedMean"]>0 and gain/dm0["expectedMean"]>=.05-1e-8})
        out.append(a)
assert len(out)==36 and len(run_ids)==11280
summary={"schema":"dh-r52-p02-p06-successor-evaluation/v1","referenceSha256":sha(root/"manifest.json"),"evaluatorSha256":sha(evaluator_path),"policySha256":manifest["policySha256"],"scope":"Distinct synthetic successor only; not original frozen research, production qualification or deployment. 480 starts and 96 families; P06 eight weighted worlds per start are not independent samples. No training or tuning.","actualTrajectories":len(run_ids),"panelCount":len(out),"candidatePanelPass":sum(x["panelPass"] for x in out if x["mode"]=="MODEL"),"candidatePanelCount":sum(x["mode"]=="MODEL" for x in out),"positiveLossUtilityCount":sum(x["positiveLossUtility"] for x in out),"results":out}
(root/"evaluation-full.json").write_text(json.dumps(full,separators=(",",":"))+"\n")
(root/"evaluation-summary.json").write_text(json.dumps(summary,separators=(",",":"))+"\n")
print(json.dumps({"actualTrajectories":len(run_ids),"panels":len(out),"positiveLossUtilityCount":summary["positiveLossUtilityCount"],"summarySha256":sha(root/"evaluation-summary.json"),"fullSha256":sha(root/"evaluation-full.json"),"summary":summary},separators=(",",":")))
