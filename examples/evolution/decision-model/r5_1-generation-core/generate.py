"""Shared orchestration using existing portable trainer and runtime, no new estimator implementation."""
import argparse, hashlib, json, math, platform, subprocess, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parent
OLD=ROOT.parent/"r5_1-training"
sys.path.insert(0,str(OLD))
from tabular_train import fit, expected, export
def need(v,m):
    if not v: raise ValueError(m)
def read(p): return json.loads(Path(p).read_bytes())
def canonical(x): return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x): return hashlib.sha256(canonical(x).encode()).hexdigest()
def write(p,x): Path(p).write_text(canonical(x)+"\n")
def validate(c):
    schema=read(ROOT/"config-schema.json"); registry=read(ROOT/"registry.json")["recipes"]
    need(set(c)==set(schema["required"]) and c["schema"]==schema["schema"],"schema")
    need(c["source"] in schema["source"]+["R52_REGISTERED_TABULAR_COST_REFERENCE"] and c["families"] in schema["families"] and c["recipe"] in registry,"route")
    need(isinstance(c["scopeId"],str) and c["scopeId"],"scope")
    f=c["fields"]; flags=c["flags"]; a=c["actions"]
    need(isinstance(f,list) and 1<=len(f)<=61 and all(isinstance(k,str) and k for k in f) and len(set(f))==len(f),"fields")
    need(set(flags)=={"force","available"} and len(set(flags.values()))==2 and all(isinstance(k,str) and k and k not in f for k in flags.values()),"flags")
    need(set(a)=={"continue","intervene","ask"} and len(set(a.values()))==3 and all(isinstance(k,str) and k for k in a.values()),"actions")
    need(set(c["costs"])=={"adverse","intervene","ask"} and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in c["costs"].values()),"costs")
    need(isinstance(c["dataSha256"],str) and len(c["dataSha256"])==64 and all(k in "0123456789abcdef" for k in c["dataSha256"]),"data pin")
    r=registry[c["recipe"]];fields=f if r["objective"]=="binary-outcome" else f+["action_"+a[k] for k in ("continue","intervene","ask")]
    need(len(set(fields))==len(fields),"action feature collision")
    return r,fields
def project(c,root,recipe,fields,reference_sha256=None):
    p=root/"train-export.json";need(sha(p)==c["dataSha256"],"train bytes")
    if c["source"]=="EXISTING_SEALED_TABULAR":
        from sealed_tabular import load, project
        seal,reg,rows,data=load(root)
        need(reg["scopeId"]==c["scopeId"]=="r5.1.dm1.tabular-risk/v1","registered scope")
        need(c["flags"]=={"force":"unsafe","available":"inspectAvailable"} and c["actions"]=={"continue":"MONITOR","intervene":"INSPECT","ask":"ASK"} and c["costs"]=={"adverse":8,"intervene":2,"ask":3},"registered native contract")
        row=next(r for r in rows if r["recipe"]["objective"]==recipe["objective"] and r["recipe"]["concreteRoute"]==recipe["route"])
        need(row["recipe"]["features"]==fields and row["recipe"]["config"]=={"seed":recipe["seed"],"estimator":recipe["estimator"],**recipe["parameters"]},"registered recipe")
        x,used=project(data,row,c["families"])
        return x,used,{"contractDigest":reg["contractDigest"],"registrationDigest":reg["registrationDigest"],"recipeDigest":row["recipeDigest"],"referenceManifestSha256":sha(root/"manifest.json"),"trainSplitDigest":seal["splits"]["train"]["sha256"]}
    if c["source"]=="R52_REGISTERED_TABULAR_COST_REFERENCE":
        from domain_pack import project_registered
        need(recipe["objective"]=="cost-regression","registered generic cost recipe only")
        return project_registered(c,root,fields,digest,sha,reference_sha256)
    if c["source"]=="R52_SCOPED_QUEUE_REFERENCE":
        from scoped_queue_adapter import project_scoped
        return project_scoped(c,root,fields,digest,sha)
    if c["source"]=="TECHNICAL_LEGAL_QUEUE_FIXTURE":
        from legal_queue_adapter import project_legal
        return project_legal(c,read(p),fields,digest)
    need(c["scopeId"]=="dm1.technical.queue-allocation/v1" and recipe["objective"]=="cost-regression","technical-only adapter")
    d=read(p);need(set(d)=={"schema","scopeId","familyOrder","rows"} and d["schema"]=="dm1-technical-cost-fixture/v1" and d["scopeId"]==c["scopeId"],"fixture identity")
    fam=d["familyOrder"];need(len(fam)==len(set(fam))==48,"families");rows=d["rows"];need(len(rows)==720,"rows")
    ids=set();groups={}
    acts=[c["actions"][k] for k in ("continue","intervene","ask")]
    for z in rows:
        need(set(z)=={"family","id","features","action","label"} and z["family"] in fam and z["action"] in acts and set(z["features"])==set(fields),"row")
        need((z["id"],z["action"]) not in ids,"duplicate");ids.add((z["id"],z["action"]))
        v=z["features"];need(all(type(v[k]) in (int,float) and math.isfinite(v[k]) and 0<=v[k]<=1 for k in fields),"projection")
        need([v["action_"+a] for a in acts]==[int(a==z["action"]) for a in acts] and type(z["label"]) in (int,float) and math.isfinite(z["label"]) and z["label"]>=0,"cost/onehot")
        g=groups.setdefault(z["id"],(z["family"],[v[k] for k in c["fields"]],set()))
        need(g[0]==z["family"] and g[1]==[v[k] for k in c["fields"]],"group");g[2].add(z["action"])
    need(len(groups)==240 and all(g[2]==set(acts) for g in groups.values()) and all(sum(g[0]==f for g in groups.values())==5 for f in fam),"balanced groups")
    used=[z for z in rows if z["family"] in set(fam[:c["families"]])]
    return [{"x":[z["features"][k] for k in fields],"y":z["label"]} for z in used],digest(used),None
def generate(config,root,out,node,reference_sha256=None):
    c=read(config);r,fields=validate(c);x,used,seal=project(c,Path(root),r,fields,reference_sha256)
    cfg={"route":r["route"],"objective":r["objective"],"features":fields,"seed":r["seed"]}
    start=time.perf_counter();m,a=fit(cfg,x);elapsed=time.perf_counter()-start
    need(m.__class__.__name__==r["estimator"] and all(m.get_params()[k]==v for k,v in r["parameters"].items()),"actual estimator")
    out=Path(out);out.mkdir(parents=True,exist_ok=False);model=out/"model.json";h=export(a,model)
    q=out/"reload.json";write(q,[z["x"] for z in x]);vals=json.loads(subprocess.check_output([node,str(OLD/"tabular_runtime.mjs"),str(model),h,str(q)],text=True));q.unlink()
    ref=expected(m,cfg,[z["x"] for z in x]);need(len(vals)==len(ref),"reload count");delta=max(abs(a-b) for a,b in zip(vals,ref));need(delta<1e-9,"reload parity")
    files=[ROOT/"generate.py",ROOT/"registry.json",ROOT/"config-schema.json",ROOT/"workflow.mjs",ROOT/"legal_queue_adapter.py",OLD/"tabular_train.py",OLD/"tabular_runtime.mjs",OLD/"sealed_tabular.py",ROOT/"scoped_queue_adapter.py"]
    if c["source"]=="R52_REGISTERED_TABULAR_COST_REFERENCE":files.append(ROOT/"domain_pack.py")
    rec={"schema":"dm1-generation-core-receipt/v1","status":"ACTUAL_TECHNICAL_ONLY","scopeId":c["scopeId"],"configSha256":sha(config),"dataSha256":c["dataSha256"],"source":c["source"],"families":c["families"],"recipe":c["recipe"],"recipeDigest":digest(r),"seal":seal,"candidateDigest":h,"consumedDigest":used,"rows":len(x),"reloadCount":len(ref),"maxDelta":delta,"fitSeconds":elapsed,"commonIdentity":{p.name:sha(p) for p in files},"environment":{"python":platform.python_version(),"node":subprocess.check_output([node,"--version"],text=True).strip()},"independentResearch":"NOT_RUN","qualification":"NOT_QUALIFIED"}
    write(out/"receipt.json",rec);return rec
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--config",required=True);p.add_argument("--root",required=True);p.add_argument("--out",required=True);p.add_argument("--node",default="node");p.add_argument("--reference-sha256");a=p.parse_args()
    r=generate(a.config,a.root,a.out,a.node,a.reference_sha256);print(canonical(r))
