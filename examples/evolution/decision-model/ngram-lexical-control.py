"""N0: bounded train-only field-aware char N-gram baseline and fixed 25% probability fusion.
Not a neural Engram or a qualified model; development inputs only."""
import argparse, collections, hashlib, json, math, pathlib, time, unicodedata
import numpy as np
import sklearn
from sklearn.feature_extraction import DictVectorizer
from sklearn.feature_extraction.text import TfidfTransformer
from sklearn.linear_model import LogisticRegression

def canonical(x):return json.dumps(x,ensure_ascii=False,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def features(state):
    p=json.loads(state);out=collections.Counter()
    def walk(path,x):
        if isinstance(x,dict):
            for k,v in sorted(x.items()):walk(path+"/"+k,v)
        elif isinstance(x,list):
            for v in x:walk(path+"/[]",v)
        else:
            text=" "+" ".join(unicodedata.normalize("NFKC",str(x)).casefold().split())+" "
            for n in (2,3,4):
                for i in range(len(text)-n+1):out[path+"|"+str(n)+"|"+text[i:i+n]]+=1
    walk("context",p["context"])
    # Only runtime-visible context; the contract selects the fixed eligible labels.
    return p["decisionId"],dict(out)

def predict(model,state):
    c,f=features(state);m=model["domains"][c];d=m["vocabulary"]
    v={d[k]:float(n)*m["idf"][d[k]] for k,n in f.items() if k in d}
    norm=math.sqrt(sum(n*n for n in v.values()))
    logits=np.array(m["intercepts"],dtype=np.float64)
    if norm:
        for i,n in v.items():logits+=np.array([w[i] for w in m["coefficients"]])*n/norm
    z=np.exp(logits-logits.max());z/=z.sum()
    return dict(zip(m["classes"],map(float,z))),len(f),len(v)

def main():
    a=argparse.ArgumentParser()
    for p in ("plan","train","panels","native","output"):a.add_argument("--"+p,type=pathlib.Path,required=True)
    args=a.parse_args();plan=json.loads(args.plan.read_text());assert sha(args.train.read_bytes())==plan["trainSha256"]
    rows=[json.loads(x) for x in args.train.read_text().splitlines()]
    assert len(rows)==plan["trainRows"] and len({x["id"] for x in rows})==len(rows)
    groups=collections.defaultdict(list)
    for row in rows:
        c,f=features(row["state"]);assert c in plan["contracts"]
        assert row["expected"]["choice"] in row["questions"]["choice"]["criteria"]
        groups[c].append((f,row["expected"]["choice"]))
    model={"schema":"dh-ngram-lexical-control/v1","featureRevision":"context-field-char-2-4-nfkc-v1","trainSha256":plan["trainSha256"],"profileSha256":plan["profileSha256"],"runnerSha256":sha(pathlib.Path(__file__).read_bytes()),"sklearn":sklearn.__version__,"config":{"C":1.0,"max_iter":1000,"solver":"lbfgs","fusionNativeWeight":0.75,"fusionNgramWeight":0.25},"domains":{}}
    checks=[]
    for c,g in sorted(groups.items()):
        dv=DictVectorizer(sort=True);tf=TfidfTransformer(norm="l2",use_idf=True,smooth_idf=True,sublinear_tf=False)
        X=tf.fit_transform(dv.fit_transform([x[0] for x in g]));y=[x[1] for x in g]
        lr=LogisticRegression(C=1.0,max_iter=1000,solver="lbfgs",random_state=110)
        lr.fit(X,y);assert len(lr.classes_)==3 and max(lr.n_iter_)<1000
        model["domains"][c]={"vocabulary":dv.vocabulary_,"idf":tf.idf_.tolist(),"coefficients":lr.coef_.tolist(),"intercepts":lr.intercept_.tolist(),"classes":lr.classes_.tolist(),"rows":len(g),"trainAccuracy":float(lr.score(X,y))}
        checks.append((c,lr.predict_proba(X),[r for r in rows if features(r["state"])[0]==c]))
    args.output.mkdir(parents=False,exist_ok=False)
    model_path=args.output/"model.json";model_path.write_bytes(canonical(model)+b"\n")
    model=json.loads(model_path.read_bytes());digest=sha(model_path.read_bytes())
    for c,probs,rs in checks:
        for i,row in enumerate(rs):
            pp,_,_=predict(model,row["state"])
            assert np.allclose([pp[k] for k in model["domains"][c]["classes"]],probs[i],atol=1e-10,rtol=1e-9),"RELOAD_PARITY"
        print(json.dumps({"contract":c,"rows":len(rs),"features":len(model["domains"][c]["vocabulary"]),"trainAccuracy":model["domains"][c]["trainAccuracy"],"reload":"PASS"}),flush=True)
    for split in ("calibration","validation"):
        for mode in ("conditioned","unconditioned"):
            name=split+"-"+mode+".json";raw=(args.panels/name).read_bytes();panel=json.loads(raw)
            native=json.loads((args.native/name).read_bytes())
            assert panel["schema"]=="dh-decision-prediction-input/v1" and panel["profileSha256"]==plan["profileSha256"] and panel["split"]==split and panel["mode"]==mode
            assert all(panel[k]==native[k] for k in ("profileSha256","inputSha256","split","mode"))
            assert sha(raw)==native["predictionInputSha256"]
            nmap={x["id"]:x for x in native["rows"]};assert len(nmap)==len(panel["rows"])
            fused_id=sha(canonical({"native":native["modelSha256"],"ngram":digest,"nativeWeight":.75,"ngramWeight":.25}))
            predictions={"ngram":[],"fusion":[]};traces={"ngram":[],"fusion":[]}
            start=time.monotonic()
            for row in panel["rows"]:
                outputs={k:{"id":row["id"]} for k in predictions}
                for order in ("normal","reversed"):
                    req=row[order];t=time.monotonic();p,n,known=predict(model,req["state"])
                    ids=list(req["questions"]["choice"]["criteria"]);assert set(p)==set(ids)==set(nmap[row["id"]][order])
                    f={k:.75*nmap[row["id"]][order][k]+.25*p[k] for k in ids}
                    elapsed=(time.monotonic()-t)*1000
                    for kind,prob in (("ngram",p),("fusion",f)):
                        assert abs(sum(prob.values())-1)<1e-8 and all(0<=v<=1 for v in prob.values())
                        outputs[kind][order]=prob
                        traces[kind].append({"id":row["id"],"order":order,"requestSha256":sha(canonical(req)),"responseSha256":sha(canonical(prob)),"ngramMilliseconds":elapsed,"usage":{"ngramUniqueFeatures":n,"ngramKnownFeatures":known}})
                for k in predictions:predictions[k].append(outputs[k])
            for kind,mid in (("ngram",digest),("fusion",fused_id)):
                result={"schema":"dh-decision-probability-panel/v1","status":"INFERENCE_COMPLETED_NOT_QUALIFIED","modelSha256":mid,"profileSha256":panel["profileSha256"],"inputSha256":panel["inputSha256"],"predictionInputSha256":sha(raw),"split":split,"mode":mode,"rows":predictions[kind],"trace":traces[kind],"device":"cpu","seconds":time.monotonic()-start,"runtime":{"kind":kind,"runnerSha256":model["runnerSha256"],"ngramModelSha256":digest,"nativeModelSha256":native["modelSha256"] if kind=="fusion" else None,"sklearn":sklearn.__version__}}
                (args.output/(kind+"-"+name)).write_bytes(canonical(result)+b"\n")
            print(json.dumps({"split":split,"mode":mode,"requests":len(traces["ngram"]),"ngramModelSha256":digest,"fusionModelSha256":fused_id}),flush=True)

if __name__=="__main__":main()
