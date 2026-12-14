"""Sealed train-only tabular launcher. No cal/dev/research/product-test access."""
import hashlib, json, sys, time, platform, subprocess, math, warnings
from pathlib import Path
import numpy as np
import sklearn, scipy
from tabular_train import fit, expected, export
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier

SCOPE="r5.1.dm1.tabular-risk/v1"
MANIFEST="87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec"
THRESHOLD="d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770"
TRAIN="27ca83693f5947809b234e80cb23503e0187e6fc013f3c93dd55843285800575"
FIELDS=["temperature","vibration","load","age"]
ACTIONS=["MONITOR","INSPECT","ASK"]
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p): return json.loads(Path(p).read_bytes())
def require(ok,msg):
    if not ok: raise ValueError(msg)
def load(root):
    manifest=read(root/"manifest.json"); policy=read(root/"threshold.json")
    require(sha(root/"manifest.json")==MANIFEST and manifest["thresholdPolicyDigest"]==THRESHOLD,"manifest identity")
    require(hashlib.sha256(json.dumps(policy,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()==THRESHOLD,"threshold canonical identity")
    seal=next(s for s in manifest["scopes"] if s["scopeId"]==SCOPE)
    require(seal["trainExportSha256"]==TRAIN and sha(root/"train-export.json")==TRAIN,"train export identity")
    reg=next(s for s in read(root/"scope-registration.json")["scopes"] if s["scopeId"]==SCOPE)
    require(reg["contractDigest"]==seal["contractDigest"] and reg["registrationDigest"]==seal["registrationDigest"],"registration")
    rows=reg["experimentDetails"][:6]
    for r in rows:
        s=next(x for x in seal["recipes"] if x["id"]==r["experimentRowId"])
        require(s["recipeDigest"]==r["recipeDigest"] and s["coverageRowDigest"]==r["coverageRowDigest"],"recipe seal")
    data=read(root/"train-export.json")
    require(data["schema"]=="D1-train-export/v1" and data["scopeId"]==SCOPE and data["nestedFamilies"]==[24,48] and len(set(data["familyOrder"]))==48,"data identity")
    require(len(data["binaryOutcome"])==224 and len(data["costRegression"])==648 and not data["pairwise"] and not data["candidateCosts"],"data counts")
    return seal,reg,rows,data
def project(data,row,n):
    rec=row["recipe"]; binary=rec["objective"]=="binary-outcome"; features=rec["features"]
    require(features==(FIELDS if binary else FIELDS+["action_"+a for a in ACTIONS]),"features")
    source=data["binaryOutcome" if binary else "costRegression"]
    families=set(data["familyOrder"][:n]); used=[x for x in source if x["family"] in families]
    require(len(used)==({24:112,48:224} if binary else {24:324,48:648})[n],"nested counts")
    x=[]
    for r in used:
        require(set(r)==({"family","features","id","label"} if binary else {"family","features","id","label","action"}),"row shape")
        v=r["features"];require(set(v)==set(features),"feature keys")
        require(all(type(v[k]) in (int,float) and math.isfinite(v[k]) and 0<=v[k]<=1 for k in features),"feature domain")
        if binary: require(r["label"] in (0,1),"binary label")
        else:
            require(r["action"] in ACTIONS and [v["action_"+a] for a in ACTIONS]==[int(a==r["action"]) for a in ACTIONS],"onehot")
            require(r["label"] in (0,2,3,8),"cost label")
        x.append({"x":[v[k] for k in features],"y":r["label"]})
    consumption=hashlib.sha256(json.dumps(used,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return x,consumption
def main(root,out,node):
    seal,reg,rows,data=load(root)
    implementation=read(root/"implementation-receipt.json")
    require(implementation["status"]=="D1_IMPLEMENTATION_SCOPED_TABULAR_SIX_RECIPES" and implementation["registrationDigest"]==reg["registrationDigest"],"implementation receipt")
    require(implementation["sources"]=={k:sha(root/k) for k in ("tabular_train.py","tabular_runtime.mjs","tabular_workflow.mjs","sealed_tabular.py","workflow_fixture.mjs","make_fixture.py")},"implementation files")
    require(set(implementation["recipeDigests"])=={r["recipeDigest"] for r in rows} and implementation["actualWorkflowFixture"]["pass"] is True,"implementation route")
    out.mkdir(parents=True,exist_ok=False)
    assets=[]
    for row in rows:
        for n in (24,48):
            rec=row["recipe"]; config={"route":rec["concreteRoute"],"objective":rec["objective"],"features":rec["features"],"seed":rec["config"]["seed"]}
            x,used=project(data,row,n)
            # Verify actual estimator settings against registered recipe; not silently substituted.
            start=time.perf_counter(); model,artifact=fit(config,x); elapsed=time.perf_counter()-start
            actual=model.get_params()
            require(model.__class__.__name__==rec["config"]["estimator"],"estimator")
            require(all(actual.get(k)==v for k,v in rec["config"].items() if k not in ("seed","estimator")),"estimator params")
            require("random_state" not in actual or actual["random_state"]==123,"estimator seed")
            path=out/(row["experimentRowId"]+"-"+str(n)+".json"); digest=export(artifact,path)
            inp=[z["x"] for z in x[:16]]
            q=out/"reload-input.json";q.write_text(json.dumps(inp))
            got=json.loads(subprocess.check_output([node,str(root/"tabular_runtime.mjs"),str(path),digest,str(q)],text=True))
            ref=expected(model,config,inp); delta=max(abs(a-b) for a,b in zip(got,ref))
            require(len(got)==len(ref) and delta<1e-10,"reload parity")
            q.unlink()
            assets.append({"scopeId":SCOPE,"contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"experimentRowId":row["experimentRowId"],"recipeDigest":row["recipeDigest"],"coverageRowDigest":row["coverageRowDigest"],"route":config["route"],"objective":config["objective"],"families":n,"rows":len(x),"actualConsumedRowsDigest":used,"trainExportSha256":TRAIN,"trainSplitDigest":seal["splits"]["train"]["sha256"],"referenceSealDigest":MANIFEST,"thresholdPolicyDigest":THRESHOLD,"implementationDigest":sha(root/"implementation-receipt.json"),"candidateDigest":digest,"file":path.name,"bytes":path.stat().st_size,"fitSeconds":elapsed,"reloadRows":len(ref),"maxDelta":delta,"status":"ACTUAL_TRAIN_ONLY_NOT_EVALUATED"})
    (out/"receipt.json").write_text(json.dumps({"status":"ACTUAL_SEALED_TRAIN_ONLY","environment":{"python":platform.python_version(),"numpy":np.__version__,"sklearn":sklearn.__version__,"scipy":scipy.__version__,"node":subprocess.check_output([node,"--version"],text=True).strip(),"device":"CPU"},"assets":assets,"calDev":"NOT_ACCESSED","independentTest":"NOT_ACCESSED","productQ":"NOT_ACCESSED","modelQuality":"NOT_QUALIFIED"},indent=2)+"\n")
    print(json.dumps({"fits":len(assets),"reloadRows":sum(a["reloadRows"] for a in assets),"maxDelta":max(a["maxDelta"] for a in assets),"receiptSha":sha(out/"receipt.json"),"rows":[[a["experimentRowId"],a["families"],a["rows"],a["candidateDigest"],a["bytes"]] for a in assets]}))
if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
