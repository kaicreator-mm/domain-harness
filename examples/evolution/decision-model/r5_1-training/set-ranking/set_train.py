"""Exact sealed set-ranking training. NumPy full-batch Adam, no GPU or pickle."""
import hashlib,json,math,sys,time,platform,warnings,subprocess
from pathlib import Path
import numpy as np, sklearn, scipy
from sklearn.neural_network import MLPRegressor
from sklearn.exceptions import ConvergenceWarning
SCOPE="r5.1.dm1.set-ranking/v1"
MANIFEST="87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec"
THRESHOLD="d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770"
TRAIN="35c86db46e058da70907f8e1251d96002d3f8efa5d822bb14ed5d058a9dd1276"
FIELDS=["quality","load","capacity"]
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(x):return hashlib.sha256(canon(x).encode()).hexdigest()
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def read(p):return json.loads(Path(p).read_bytes())
def req(ok,msg):
    if not ok:raise ValueError(msg)
def project(s):
    req(set(s)=={"candidates"} and 1<=len(s["candidates"])<=64,"state")
    c=s["candidates"]; ids=[a["id"] for a in c]
    req(len(set(ids))==len(ids) and all(isinstance(i,str) and i and i!="ASK" for i in ids),"bindings")
    for a in c:
        req(set(a)==set(FIELDS+["id","eligible"]) and type(a["eligible"]) is bool,"schema")
        req(all(type(a[k]) in (int,float) and math.isfinite(a[k]) and 0<=a[k]<=1 for k in FIELDS),"range")
    return ids,np.array([[a[k] for k in FIELDS] for a in c]),np.array([a["eligible"] for a in c],dtype=bool)
def load(root):
    m=read(root/"manifest.json");t=read(root/"threshold.json");d=read(root/"train-export.json")
    req(sha(root/"manifest.json")==MANIFEST and m["thresholdPolicyDigest"]==THRESHOLD and digest(t)==THRESHOLD,"seal")
    seal=next(s for s in m["scopes"] if s["scopeId"]==SCOPE)
    reg=next(s for s in read(root/"scope-registration.json")["scopes"] if s["scopeId"]==SCOPE)
    req(all(seal[k]==reg[k] for k in ("registrationDigest","contractDigest")),"registration")
    req(seal["trainExportSha256"]==sha(root/"train-export.json")==TRAIN,"train pin")
    req(d["scopeId"]==SCOPE and d["schema"]=="D1-train-export/v1" and d["nestedFamilies"]==[24,48] and len(d["familyOrder"])==len(set(d["familyOrder"]))==48 and not d["binaryOutcome"] and not d["costRegression"],"train identity")
    req(len(d["candidateCosts"])==990 and len(d["pairwise"])==1781,"full counts")
    for r in reg["experimentDetails"]:
        sr=next(x for x in seal["recipes"] if x["id"]==r["experimentRowId"])
        req(all(r[k]==sr[k] for k in ("recipeDigest","coverageRowDigest")),"recipe pin")
    return seal,reg,d
def batch(rows,pair):
    # One row per authorized candidate or ordered pair; padding never enters the pool.
    n=len(rows);w=max(len(r["state"]["candidates"]) for r in rows)
    X=np.zeros((n,w,3));M=np.zeros((n,w),bool);I=np.zeros(n,int);J=np.zeros(n,int);Y=np.zeros(n)
    for i,r in enumerate(rows):
        req(set(r)==({"family","id","state","preferred","other","gap"} if pair else {"family","id","state","binding","label"}),"row keys")
        ids,x,m=project(r["state"]); X[i,:len(ids)]=x;M[i,:len(ids)]=m
        I[i]=ids.index(r["preferred"] if pair else r["binding"]);req(m[I[i]],"legal selected")
        if pair:
            J[i]=ids.index(r["other"]);req(m[J[i]] and I[i]!=J[i] and math.isfinite(r["gap"]) and r["gap"]>0,"legal pair")
        else:
            Y[i]=r["label"];req(math.isfinite(Y[i]) and 0<=Y[i]<=6,"cost label")
    return X,M,I,J,Y
def deep_fit(b,pair,seed):
    X,M,I,J,Y=b;N=len(X);idx=np.arange(N);den=M.sum(axis=1)[:,None];req(np.all(den>0),"empty pool")
    rng=np.random.default_rng(seed)
    def w(a,b):return rng.uniform(-math.sqrt(6/(a+b)),math.sqrt(6/(a+b)),(a,b))
    p=[w(3,8),np.zeros(8),w(11,8),np.zeros(8),w(8,1),np.zeros(1)]
    mom=[np.zeros_like(x) for x in p];var=[np.zeros_like(x) for x in p]; losses=[]
    for epoch in range(1,81):
        W,B,U,C,V,D=p;z=X@W+B;phi=np.maximum(z,0)
        context=(phi*M[:,:,None]).sum(axis=1)/den
        q=np.concatenate([X,np.broadcast_to(context[:,None,:],(*X.shape[:2],8))],axis=2)
        h0=q@U+C;h=np.maximum(h0,0);s=(h@V+D).squeeze(-1)
        ds=np.zeros_like(s)
        if pair:
            delta=s[idx,I]-s[idx,J];loss=np.logaddexp(0,delta).mean();g=np.exp(-np.logaddexp(0,-delta))/N
            ds[idx,I]=g;ds[idx,J]=-g
        else:
            delta=s[idx,I]-Y;loss=(delta**2).mean();ds[idx,I]=2*delta/N
        dv=np.einsum("nwh,nw->h",h,ds)[:,None];dd=np.array([ds.sum()])
        dh=ds[:,:,None]*V.T*(h0>0);du=np.einsum("nwf,nwh->fh",q,dh);dc=dh.sum(axis=(0,1))
        dq=dh@U.T;dpool=dq[:,:,3:].sum(axis=1);dz=dpool[:,None,:]*M[:,:,None]/den[:,None,:]*(z>0)
        dw=np.einsum("nwf,nwh->fh",X,dz);db=dz.sum(axis=(0,1))
        grad=[dw,db,du,dc,dv,dd]
        # Pairwise translation is unidentifiable: final bias fixed to zero.
        if pair:grad[-1][:]=0
        req(math.isfinite(loss) and all(np.isfinite(g).all() for g in grad),"nonfinite gradient")
        losses.append(float(loss))
        for k,g in enumerate(grad):
            mom[k]=.9*mom[k]+.1*g;var[k]=.999*var[k]+.001*g*g
            p[k]-=.01*(mom[k]/(1-.9**epoch))/(np.sqrt(var[k]/(1-.999**epoch))+1e-8)
    return p,losses
def predict(a,state):
    ids,X,M=project(state);c=a["config"];p=[np.asarray(v) for v in a["params"]]
    if c["route"]=="mlp":
        W,B,V,D=p;s=(np.maximum(X@W+B,0)@V+D).ravel()
    else:
        W,B,U,C,V,D=p
        if not M.any():return {}
        pool=np.maximum(X@W+B,0)[M].mean(axis=0)
        q=np.concatenate([X,np.broadcast_to(pool,(len(X),8))],axis=1)
        s=(np.maximum(q@U+C,0)@V+D).ravel()
    return {i:float(v) for i,v,m in zip(ids,s,M) if m}
def main(root,node):
    seal,reg,d=load(root);out=root/"models";assets=[]
    for row in reg["experimentDetails"]:
        rec=row["recipe"];pair=rec["objective"]=="pairwise-ranking";route=rec["concreteRoute"]
        for n in (24,48):
            used=[r for r in d["pairwise" if pair else "candidateCosts"] if r["family"] in set(d["familyOrder"][:n])]
            req(len(used)==({24:861,48:1781} if pair else {24:490,48:990})[n],"nested count")
            b=batch(used,pair);X,M,I,J,Y=b;start=time.perf_counter();warn=[];losses=[]
            if route=="mlp":
                req(rec["config"]=={"estimator":"MLPRegressor","hidden_layer_sizes":[12],"solver":"lbfgs","max_iter":300,"seed":123},"mlp recipe")
                local=X[np.arange(len(X)),I]
                with warnings.catch_warnings(record=True) as ws:
                    warnings.simplefilter("always",ConvergenceWarning)
                    model=MLPRegressor(hidden_layer_sizes=(12,),solver="lbfgs",max_iter=300,random_state=123).fit(local,Y)
                warn=[str(w.message) for w in ws];p=[model.coefs_[0],model.intercepts_[0],model.coefs_[1],model.intercepts_[1]]
            else:
                req(all(rec["config"][k]==v for k,v in {"phi":[3,8],"pool":"masked_mean","rho":[11,8,1],"epochs":80,"optimizer":"Adam","lr":.01,"seed":123}.items()),"deep recipe")
                p,losses=deep_fit(b,pair,123)
            fit_seconds=time.perf_counter()-start
            a={"schema":"dm1-set-ranking/v1","config":{"route":route,"objective":rec["objective"],"seed":123,"recipeDigest":row["recipeDigest"]},"params":[v.tolist() for v in p]}
            path=out/(row["experimentRowId"]+"-"+str(n)+".json");path.write_text(canon(a)+"\n");h=sha(path)
            # Unique visible states, full authorized train projection, plus reversed candidate order.
            states=list({r["id"]:r["state"] for r in used}.values());rev=[{"candidates":list(reversed(s["candidates"]))} for s in states]
            inp=states+rev;q=root/"reload-input.json";q.write_text(canon(inp))
            cmd=[node,str(root/"set_runtime.mjs"),str(path),h,str(q)]
            got=json.loads(subprocess.check_output(cmd,text=True));ref=[predict(a,s) for s in inp]
            req(len(got)==len(ref) and all(set(x)==set(y) for x,y in zip(got,ref)),"parity shape")
            if route=="mlp":
                # Check exported weights against actual sklearn estimator, not just export evaluator.
                actual=model.predict(X[np.arange(len(X)),I])
                exported=np.array([predict(a,r["state"])[r["binding"]] for r in used])
                req(np.max(abs(actual-exported))<1e-9,"sklearn parity")
            delta=max(abs(x[k]-y[k]) for x,y in zip(got,ref) for k in x)
            perm=max(abs(x[k]-y[k]) for x,y in zip(got[:len(states)],got[len(states):]) for k in x)
            req(delta<1e-9 and perm<1e-9,"runtime or permutation parity")
            req(subprocess.run([node,cmd[1],str(path),"0"*64,str(q)],capture_output=True).returncode!=0,"digest rejection")
            q.unlink()
            assets.append({"scopeId":SCOPE,"contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"experimentRowId":row["experimentRowId"],"recipeDigest":row["recipeDigest"],"coverageRowDigest":row["coverageRowDigest"],"families":n,"rows":len(used),"actualConsumedRowsDigest":digest(used),"trainExportSha256":TRAIN,"trainSplitDigest":seal["splits"]["train"]["sha256"],"referenceSealDigest":MANIFEST,"thresholdPolicyDigest":THRESHOLD,"candidateDigest":h,"file":path.name,"bytes":path.stat().st_size,"fitSeconds":fit_seconds,"warnings":warn,"lossCurve":losses,"reloadStates":len(inp),"reloadScores":sum(len(x) for x in got),"maxDelta":delta,"permutationMaxDelta":perm,"wrongDigestRejected":True})
    r={"status":"ACTUAL_TRAIN_ONLY","sourceHead":"f687c27a84b80874d7fbb378e7327843fea59971","referenceHead":"67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51","environment":{"python":platform.python_version(),"numpy":np.__version__,"sklearn":sklearn.__version__,"scipy":scipy.__version__,"node":subprocess.check_output([node,"--version"],text=True).strip(),"device":"CPU"},"implementationChoices":{"deepSets":"ReLU phi 3->8; masked mean; rho 11->8 ReLU->1; full-batch float64 Adam beta1=.9 beta2=.999 eps=1e-8 Glorot uniform seed123, 80 epochs","pairwise":"softplus(preferred-other); gap used only to validate non-tie; final bias zero; ASK fixed ranking score 0 plus frozen cal offset; not cost scale"},"sources":{f:sha(root/f) for f in ("set_train.py","set_runtime.mjs","set_workflow.mjs","set_fixture.mjs")},"assets":assets,"calDev":"NOT_ACCESSED","independentTest":"NOT_ACCESSED","productQ":"NOT_ACCESSED","modelQuality":"NOT_QUALIFIED"}
    (out/"receipt.json").write_text(json.dumps(r,indent=2)+"\n")
    print(json.dumps({"fits":len(assets),"reloadStates":sum(a["reloadStates"] for a in assets),"reloadScores":sum(a["reloadScores"] for a in assets),"maxDelta":max(a["maxDelta"] for a in assets),"maxPermutationDelta":max(a["permutationMaxDelta"] for a in assets),"warnings":[[a["experimentRowId"],a["families"],a["warnings"]] for a in assets if a["warnings"]],"lossEndpoints":[[a["experimentRowId"],a["families"],a["lossCurve"][0],a["lossCurve"][-1]] for a in assets if a["lossCurve"]]}))
if __name__=="__main__":main(Path(sys.argv[1]),sys.argv[2])
