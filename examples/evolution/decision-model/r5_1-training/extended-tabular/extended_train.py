"""Registered GBDT/MLP tabular recipes; train-only, data-only artifacts."""
from pathlib import Path
import hashlib,json,sys,time,subprocess,platform,warnings
import numpy as np, sklearn, scipy
from sklearn.ensemble import HistGradientBoostingClassifier,HistGradientBoostingRegressor
from sklearn.neural_network import MLPClassifier,MLPRegressor
from sklearn.exceptions import ConvergenceWarning
from sealed_tabular import load,project,sha,require,MANIFEST,THRESHOLD,TRAIN,SCOPE
from tabular_train import canonical

def fit(row, rows):
    r=row["recipe"]; c=dict(r["config"]); name=c.pop("estimator"); seed=c.pop("seed")
    if "hidden_layer_sizes" in c:c["hidden_layer_sizes"]=tuple(c["hidden_layer_sizes"])
    cls={x.__name__:x for x in (HistGradientBoostingClassifier,HistGradientBoostingRegressor,MLPClassifier,MLPRegressor)}[name]
    x=np.array([z["x"] for z in rows]); y=np.array([z["y"] for z in rows])
    with warnings.catch_warnings(record=True) as ws:
        warnings.simplefilter("always",ConvergenceWarning)
        m=cls(random_state=seed,**c).fit(x,y)
    require(all(m.get_params()[k]==v for k,v in c.items()),"estimator configuration")
    if r["concreteRoute"]=="gbdt":
        trees=[]
        for stage in m._predictors:
            require(len(stage)==1,"single output")
            t=stage[0].nodes
            trees.append([{k:(int(n[k]) if k in ("feature_idx","left","right","is_leaf") else float(n[k])) for k in ("feature_idx","left","right","is_leaf","num_threshold","value")} for n in t])
        params={"base":float(m._baseline_prediction.item()),"trees":trees}
    else:
        require(m.activation=="relu" and m.out_activation_==("logistic" if r["objective"]=="binary-outcome" else "identity"),"activation")
        params={"weights":[w.tolist() for w in m.coefs_],"biases":[b.tolist() for b in m.intercepts_]}
    a={"schema":"dm1-tabular-extended/v1","config":{"route":r["concreteRoute"],"objective":r["objective"],"features":r["features"],"seed":seed},"params":params}
    return m,a,[str(w.message) for w in ws]

def main(root,out,node):
    seal,reg,_,data=load(root)
    rows=reg["experimentDetails"][6:]
    require(len(rows)==4 and [r["experimentRowId"] for r in rows]==["tabular-risk-%02d"%i for i in range(7,11)],"exact rows")
    assets=[]
    for row in rows:
        sealed=next(x for x in seal["recipes"] if x["id"]==row["experimentRowId"])
        require(all(sealed[k]==row[k] for k in ("recipeDigest","coverageRowDigest")),"recipe identity")
        for n in (24,48):
            x,used=project(data,row,n)
            start=time.perf_counter(); m,a,w=fit(row,x); elapsed=time.perf_counter()-start
            path=out/(row["experimentRowId"]+"-"+str(n)+".json")
            path.write_text(canonical(a)+"\n",encoding="ascii"); digest=sha(path)
            # Entire consumed training projection, not only a handful of selected rows.
            inp=[z["x"] for z in x]; q=root/"reload-input.json"; q.write_text(json.dumps(inp))
            cmd=[node,str(Path(__file__).with_name("extended_runtime.mjs")),str(path),digest,str(q)]
            got=json.loads(subprocess.check_output(cmd,text=True))
            neg=subprocess.run([node,cmd[1],str(path),"0"*64,str(q)],capture_output=True)
            require(neg.returncode!=0,"wrong digest accepted")
            q.unlink()
            expected=m.predict_proba(inp)[:,1] if row["recipe"]["objective"]=="binary-outcome" else m.predict(inp)
            require(len(got)==len(expected),"reload length"); delta=float(np.max(np.abs(np.asarray(got)-expected)))
            require(delta<1e-9,"reload parity")
            assets.append({"scopeId":SCOPE,"contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"experimentRowId":row["experimentRowId"],"recipeDigest":row["recipeDigest"],"coverageRowDigest":row["coverageRowDigest"],"route":a["config"]["route"],"objective":a["config"]["objective"],"families":n,"rows":len(x),"actualConsumedRowsDigest":used,"trainExportSha256":TRAIN,"trainSplitDigest":seal["splits"]["train"]["sha256"],"referenceSealDigest":MANIFEST,"thresholdPolicyDigest":THRESHOLD,"candidateDigest":digest,"file":path.name,"bytes":path.stat().st_size,"fitSeconds":elapsed,"reloadRows":len(got),"maxDelta":delta,"warnings":w,"wrongDigestRejected":True})
    receipt={"status":"ACTUAL_SEALED_TRAIN_ONLY_TECHNICAL_RUNTIME","environment":{"python":platform.python_version(),"sklearn":sklearn.__version__,"numpy":np.__version__,"scipy":scipy.__version__,"node":subprocess.check_output([node,"--version"],text=True).strip(),"device":"CPU"},"sources":{p.name:sha(p) for p in [Path(__file__),Path(__file__).with_name("extended_runtime.mjs"),Path(__file__).with_name("extended_workflow.mjs"),root/"sealed_tabular.py",root/"tabular_train.py"]},"assets":assets,"calDev":"NOT_ACCESSED","independentTest":"NOT_ACCESSED","productQ":"NOT_ACCESSED","workflow":"SOURCE_ADAPTER_NOT_EXECUTED","modelQuality":"NOT_QUALIFIED"}
    (out/"receipt.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print(json.dumps({"fits":len(assets),"reloadRows":sum(a["reloadRows"] for a in assets),"maxDelta":max(a["maxDelta"] for a in assets),"warnings":[[a["experimentRowId"],a["families"],a["warnings"]] for a in assets if a["warnings"]],"receiptSha":sha(out/"receipt.json")}))
if __name__=="__main__":main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
