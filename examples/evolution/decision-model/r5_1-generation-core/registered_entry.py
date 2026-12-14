"""One CLI for the five existing sealed training batches (16 recipes / 9 routes).
Plan/verify do not fit. Train explicitly stages only registered train inputs and
calls the existing trainer; it never searches for or consumes heldout files.
"""
import argparse, hashlib, json, os, shutil, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def need(v,msg):
    if not v: raise ValueError(msg)
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(p):
    b=p.read_bytes()
    return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def digest(v):return hashlib.sha256(json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def write(p,v):p.write_text(json.dumps(v,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
def pinned(p,b,s=None):
    need(p.is_file() and blob(p)==b,"blob identity: "+str(p))
    if s:need(sha(p)==s,"sha identity: "+str(p))
def local(p):
    prefix="examples/evolution/decision-model/"
    need(p.startswith(prefix),"asset path");return p[len(prefix):]
def registry():
    z=read(HERE/"registered-batches.json")
    need(z["schema"]=="dm1-registered-batch-entry/v1","registry")
    need(len(z["batches"])==5 and len({x["id"] for x in z["batches"]})==5,"batches")
    rows=[r for b in z["batches"] for r in b["rows"]]
    need(len(rows)==32 and len({(r["recipe"],r["families"]) for r in rows})==32,"recipe coverage")
    need(len({r["recipe"] for r in rows})==16 and all(r["families"] in (24,48) for r in rows),"recipe matrix")
    return z
def validate_registration(z,root):
    pinned(root/"scope-registration.json",z["registrationBlob"])
    need(sha(root/"manifest.json")==z["referenceManifestSha256"],"reference manifest")
    m=read(root/"manifest.json");reg=read(root/"scope-registration.json")
    need(m["thresholdPolicyDigest"]==z["thresholdPolicyDigest"]==digest(read(root/"threshold.json")),"threshold")
    for b in z["batches"]:
        r=next(s for s in reg["scopes"] if s["scopeId"]==b["scope"])
        s=next(s for s in m["scopes"] if s["scopeId"]==b["scope"])
        need(all(r[k]==s[k] for k in ("registrationDigest","contractDigest")),"scope identity")
        for row in b["rows"]:
            e=next(x for x in r["experimentDetails"] if x["experimentRowId"]==row["recipe"])
            f=next(x for x in s["recipes"] if x["id"]==row["recipe"])
            need(all(row[k]==e[k]==f[k] for k in ("recipeDigest","coverageRowDigest")),"recipe identity")
            need(row["trainSplitDigest"]==s["splits"]["train"]["sha256"] and row["trainExportSha256"]==s["trainExportSha256"] and row["referenceSealDigest"]==z["referenceManifestSha256"],"train/reference identity")
    return reg
def verify_receipt(b,receipt,model_root,exact):
    q=read(receipt);rr=q["assets"]
    need(len(rr)==len(b["rows"]),"receipt count")
    need(q["calDev"]==q["independentTest"]==q["productQ"]=="NOT_ACCESSED","train-only")
    result=[]
    for row in b["rows"]:
        found=[x for x in rr if x["experimentRowId"]==row["recipe"] and x["families"]==row["families"]]
        need(len(found)==1,"receipt row");x=found[0]
        need(x["scopeId"]==b["scope"] and x["rows"]==row["rows"] and x["actualConsumedRowsDigest"]==row["consumedDigest"],"consumption")
        need(all(x[k]==row[k] for k in ("recipeDigest","coverageRowDigest","trainSplitDigest","trainExportSha256","referenceSealDigest")),"receipt identity")
        need(Path(x["file"]).name==x["file"],"asset filename")
        path=model_root/x["file"];need(path.is_file() and sha(path)==x["candidateDigest"] and path.stat().st_size==x["bytes"],"candidate bytes")
        need(x["maxDelta"]<1e-9,"reload")
        if exact:pinned(path,row["asset"]["blob"],row["asset"]["sha256"])
        result.append({"recipe":row["recipe"],"families":row["families"],"candidateDigest":x["candidateDigest"],"exactHistoricalAsset":x["candidateDigest"]==row["asset"]["sha256"],"consumptionDigest":x["actualConsumedRowsDigest"],"reloadMaxDelta":x["maxDelta"]})
    return result
def verify(z,b,root):
    for p in b["sourcePins"]:pinned(root/"r5_1-training"/p["path"],p["blob"])
    p=root/local(b["receipt"]["path"]);pinned(p,b["receipt"]["blob"],b["receipt"]["sha256"])
    return verify_receipt(b,p,p.parent,True)
def train(z,b,root,data,out,node):
    need(not out.exists(),"output must not exist")
    need(sha(data/"train-export.json")==b["rows"][0]["trainExportSha256"],"train-only source")
    for p in b["sourcePins"]:pinned(root/"r5_1-training"/p["path"],p["blob"])
    out.mkdir(parents=True);stage=out/"stage";stage.mkdir()
    for n in ("manifest.json","threshold.json","scope-registration.json","train-export.json"):
        shutil.copyfile(data/n,stage/n)
    for p in b["sourcePins"]:
        source=root/"r5_1-training"/p["path"];target=stage/source.name
        need(not target.exists(),"source collision");shutil.copyfile(source,target)
    models=stage/"models"
    if b["id"]!="tabular":models.mkdir()
    trainer=stage/b["trainer"]
    args=[sys.executable,str(trainer),str(stage)]
    if b["args"]=="root-out-node":args.append(str(models))
    args.append(node)
    env={**os.environ,"OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","MKL_NUM_THREADS":"1","PYTHONPATH":str(stage)}
    with (out/"trainer.log").open("wb") as log:
        subprocess.run(args,cwd=stage,env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
    result=verify_receipt(b,models/"receipt.json",models,False)
    q={"status":"ACTUAL_REGISTERED_BATCH_TRAIN","batch":b["id"],"rows":result,"trainerReceiptSha256":sha(models/"receipt.json"),"registrySha256":sha(HERE/"registered-batches.json"),"entrySha256":sha(Path(__file__)),"newFits":len(result),"qualification":"NOT_QUALIFIED","independentResearch":"NOT_RUN"}
    write(out/"entry-receipt.json",q);return q
def main():
    a=argparse.ArgumentParser();a.add_argument("mode",choices=["plan","verify","train"]);a.add_argument("--root",type=Path,required=True);a.add_argument("--data",type=Path,required=True);a.add_argument("--batch");a.add_argument("--out",type=Path);a.add_argument("--node",default="node");args=a.parse_args()
    z=registry();validate_registration(z,args.data)
    selected=[b for b in z["batches"] if args.batch is None or b["id"]==args.batch];need(selected,"unknown batch")
    if args.mode=="train":
        need(len(selected)==1 and args.out is not None,"explicit one batch and new output required")
        q=train(z,selected[0],args.root.resolve(),args.data.resolve(),args.out.resolve(),args.node)
    else:
        need(args.out is None,"out only for train")
        q={"status":"ACTUAL_REGISTERED_ASSET_VERIFICATION" if args.mode=="verify" else "REGISTERED_PLAN_ONLY","registrySha256":sha(HERE/"registered-batches.json"),"entrySha256":sha(Path(__file__)),"batches":[{"id":b["id"],"scope":b["scope"],"recipes":sorted({r["recipe"] for r in b["rows"]}),"rows":verify(z,b,args.root) if args.mode=="verify" else b["rows"]} for b in selected],"newFits":0,"qualification":"NOT_QUALIFIED"}
    print(json.dumps(q,sort_keys=True,separators=(",",":")))
if __name__=="__main__":main()
