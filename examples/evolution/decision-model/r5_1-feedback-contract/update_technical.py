"""Technical-only selected-action feedback update, using exact prior and old sealed train projection."""
import argparse, hashlib, json, math, sys, subprocess
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/"r5_1-training"
sys.path.insert(0,str(OLD))
from sealed_tabular import load,project
from tabular_train import export
C=json.loads((ROOT/"precontract.json").read_bytes())
P=C["prior"];FIELDS=C["source"]["visible"][:4]; VERSION="technical-feedback-v2"
def need(ok,msg):
    if not ok: raise ValueError(msg)
def read(p): return json.loads(Path(p).read_bytes())
def canonical(o): return json.dumps(o,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def digest(o): return hashlib.sha256(canonical(o).encode()).hexdigest()
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def sigmoid(x): return 1/(1+np.exp(-np.clip(x,-60,60)))
def pred(w,x): return float(sigmoid(np.asarray(x)@w[:4]+w[4]))
def project_events(events,w):
    keys={"schema","authority","scopeId","priorCandidateDigest","episodeId","family","dataVersion","runId","workflowScopeId","visible","legal","action","origin","nativeResult","nativeResultDigest","observed","label"}
    need(isinstance(events,list) and len(events)==120,"technical collection budget")
    ids=set();runs=set();counts={};used=[]
    for e in events:
        need(isinstance(e,dict) and set(e)==keys,"event schema")
        need(e["schema"]=="dm1-selected-action-feedback-event/v1" and e["authority"]=="UNSEALED_TECHNICAL_FIXTURE" and e["scopeId"]==C["originalScopeId"] and e["priorCandidateDigest"]==P["candidateDigest"] and e["dataVersion"]==VERSION,"source binding")
        need(all(isinstance(e[k],str) and e[k] for k in ("episodeId","family","runId","workflowScopeId")) and e["episodeId"] not in ids and e["runId"] not in runs,"lineage uniqueness")
        need(e["family"].startswith("tech-feedback-"),"technical family")
        ids.add(e["episodeId"]);runs.add(e["runId"]);counts[e["family"]]=counts.get(e["family"],0)+1
        v=e["visible"];need(set(v)==set(FIELDS+["unsafe","inspectAvailable"]) and all(type(v[k]) is bool for k in ("unsafe","inspectAvailable")) and all(type(v[k]) in (int,float) and math.isfinite(v[k]) and 0<=v[k]<=1 for k in FIELDS),"projection")
        x=[v[k] for k in FIELDS];mask=([ "INSPECT" if v["inspectAvailable"] else "ASK"] if v["unsafe"] else ["MONITOR",*(["INSPECT"] if v["inspectAvailable"] else []),"ASK"])
        scores={"MONITOR":8*pred(w,x),"INSPECT":2,"ASK":3+P["selectedOffset"]};mn=min(scores[k] for k in mask);a=sorted(k for k in mask if scores[k]-mn<=1e-9)[0]
        need(e["legal"]==mask and e["action"]==a and e["origin"]==("NATIVE_FORCED" if len(mask)==1 else "MODEL"),"actual prior action replay")
        z=e["nativeResult"];need(set(z)=={"action","effects","loss"} and z["action"]==a and type(z["effects"]) is int and z["effects"]==0 and type(z["loss"]) is int and digest(z)==e["nativeResultDigest"],"native return")
        observed=a=="MONITOR";need(type(e["observed"]) is bool and e["observed"]==observed,"observation")
        if observed:
            need(z["loss"] in (0,8) and type(e["label"]) is int and e["label"]==int(z["loss"]==8),"label")
            used.append({"episodeId":e["episodeId"],"family":e["family"],"runId":e["runId"],"nativeResultDigest":e["nativeResultDigest"],"x":x,"y":e["label"]})
        else:need(e["label"] is None and z["loss"]==(2 if a=="INSPECT" else 3),"unobserved action")
    need(len(counts)==24 and set(counts.values())=={5},"family budget")
    need(len(used)>=12 and len({x["family"] for x in used})>=6 and {x["y"] for x in used}=={0,1},"technical observation floor")
    return used
def arrays(rows):
    x=np.asarray([r["x"]+[1] for r in rows],dtype=np.float64);y=np.asarray([r["y"] for r in rows],dtype=np.float64)
    return x,y
def bce(w,x,y):
    z=x@w;return float(np.mean(np.logaddexp(0,z)-y*z))
def grad(w,x,y):return x.T@(sigmoid(x@w)-y)/len(y)
def update(w,old,feedback,mode):
    a,b=old;c,d=feedback;w=w.copy()
    need(mode in ("replay","feedback"),"update mode")
    for _ in range(40):
        g=grad(w,a,b)
        if mode=="feedback":g=.5*g+.5*grad(w,c,d)
        w-=.08*g
    need(np.isfinite(w).all(),"update")
    return w
def main(root,prior_path,event_path,event_sha,out,node):
    need(sha(prior_path)==P["candidateDigest"] and sha(event_path)==event_sha,"input identity")
    prior=read(prior_path);need(prior["schema"]=="dm1-tabular-model/v1" and prior["config"]=={"features":FIELDS,"objective":"binary-outcome","route":"linear","seed":123},"prior config")
    w=np.array(prior["params"]["coef"]+[prior["params"]["bias"]],dtype=np.float64)
    seal,reg,rows,data=load(root);row=next(x for x in rows if x["experimentRowId"]==P["name"])
    old,consumed=project(data,row,48);need(consumed==P["consumedDigest"] and len(old)==224,"old exact consumption")
    events=read(event_path);used=project_events(events,w)
    oa,fa=arrays(old),arrays(used);wr=update(w,oa,fa,"replay");wf=update(w,oa,fa,"feedback")
    need(np.linalg.norm(wf-w)>0 and np.linalg.norm(wf-wr)>0,"actual changed asset")
    out.mkdir(parents=True,exist_ok=False);q=out/"reload.json";q.write_text(canonical([r["x"] for r in old+used]))
    result=[]
    for name,z in [("unchanged",w),("replay",wr),("feedback",wf)]:
        f=out/(name+".json");asset={"schema":prior["schema"],"config":prior["config"],"params":{"coef":z[:4].tolist(),"bias":float(z[4])}}
        if name=="unchanged":f.write_bytes(prior_path.read_bytes());h=sha(f)
        else:h=export(asset,f)
        v=json.loads(subprocess.check_output([node,str(OLD/"tabular_runtime.mjs"),str(f),h,str(q)],text=True));ref=[pred(z,r["x"]) for r in old+used];need(len(v)==len(ref),"reload count");delta=max(abs(a-b) for a,b in zip(v,ref));need(delta<1e-9,"reload parity")
        result.append({"route":name,"candidateDigest":h,"asset":read(f),"rows":len(ref),"maxDelta":delta,"parameterDelta":float(np.linalg.norm(z-w)),"oldBCE":bce(z,*oa),"feedbackBCE":bce(z,*fa)})
    q.unlink()
    rec={"schema":"dm1-technical-feedback-update/v1","status":"ACTUAL_TECHNICAL_ONLY","formalSource":"NOT_ADMITTED","priorCandidateDigest":P["candidateDigest"],"oldConsumedDigest":consumed,"eventFileSha256":event_sha,"consumedFeedbackDigest":digest(used),"events":len(events),"observed":len(used),"excluded":len(events)-len(used),"families":len({r["family"] for r in used}),"labels":[sum(r["y"]==k for r in used) for k in (0,1)],"steps":40,"learningRate":.08,"feedbackWeight":.5,"replayWeight":.5,"routes":result,"reloadCount":sum(r["rows"] for r in result),"priorActionReplay":len(events),"sourceAuthorization":"TECHNICAL_FIXTURE_ONLY","qualification":"NOT_QUALIFIED"}
    (out/"update-receipt.json").write_text(canonical(rec)+"\n");print(canonical(rec))
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--mode",required=True);p.add_argument("--root",required=True);p.add_argument("--prior",required=True);p.add_argument("--events",required=True);p.add_argument("--event-sha",required=True);p.add_argument("--out",required=True);p.add_argument("--node",required=True);a=p.parse_args()
    need(a.mode=="UNSEALED_TECHNICAL_FIXTURE","formal source not admitted")
    main(Path(a.root),Path(a.prior),Path(a.events),a.event_sha,Path(a.out),a.node)
