"""Single CLI for verified reuse or explicit reproduction of existing sealed batches."""
import argparse, hashlib, json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
REG=json.loads((ROOT/"sealed-batch-registry.json").read_bytes())
def need(x,m):
    if not x: raise ValueError(m)
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\0"+b).hexdigest()
def file(repo,p):
    q=(repo/p).resolve();need(q.is_relative_to(repo) and q.is_file(),"missing or external path "+p);return q
def check(repo,p):
    q=file(repo,p["path"]);need(sha(q)==p["sha256"] and blob(q)==p["blob"],"asset identity "+p["path"]);return q
def verify_batch(repo,b):
    for name,h in b["sources"].items():need(sha(file(repo,name))==h,"source identity "+name)
    r=read(check(repo,b["receipt"]));need(len(r["assets"])==len(b["models"]),"receipt count")
    for m in b["models"]:
        a=next((a for a in r["assets"] if a["experimentRowId"]==m["experimentRowId"] and a["families"]==m["families"]),None)
        need(a and all(a[k]==m[k] for k in ("scopeId","contractDigest","registrationDigest","recipeDigest","coverageRowDigest","trainSplitDigest","actualConsumedRowsDigest","rows")),"receipt binding")
        need(a["candidateDigest"]==m["asset"]["sha256"] and a["trainExportSha256"]==b["trainExportSha256"] and a["referenceSealDigest"]==b["referenceSealDigest"] and a["thresholdPolicyDigest"]==b["thresholdPolicyDigest"],"seal binding")
        check(repo,m["asset"])
    return r
def verify(repo,batches):
    return {"status":"VERIFIED_EXISTING_ASSETS_NO_FIT","batches":len(batches),"models":sum(len(b["models"]) for b in batches),"training":"NOT_RUN","qualification":"NOT_AUTHORIZED","rows":[{"id":b["id"],"models":len(b["models"]),"receiptSha256":b["receipt"]["sha256"]} for b in batches if verify_batch(repo,b)]}
def reproduce(repo,b,train,out,python,node):
    verify_batch(repo,b)
    need(out.is_absolute() and not out.exists(),"fresh output required")
    need(sha(train/"manifest.json")==b["referenceSealDigest"] and sha(train/"train-export.json")==b["trainExportSha256"],"sealed train bytes")
    # Only the original train export and three identity files enter this process.
    with tempfile.TemporaryDirectory(prefix="dm1-sealed-batch-") as tmp:
        t=Path(tmp);w=t/"training";w.mkdir()
        for n in ("manifest.json","threshold.json","scope-registration.json","train-export.json"):shutil.copyfile(train/n,w/n)
        for name,h in b["sources"].items():
            p=Path(name);dst=w/p.name
            need(not dst.exists(),"duplicate source basename");shutil.copyfile(file(repo,name),dst)
        if b["id"]=="tabular-basic":
            p=REG["firstImplementation"];q=file(repo,p["path"]);need(blob(q)==p["blob"],"implementation identity");shutil.copyfile(q,w/"implementation-receipt.json")
        modelout=w/"models"
        if b["id"]!="tabular-basic":modelout.mkdir()
        args=[python,str(w/Path(b["trainer"]).name),str(w)]
        if b["style"]=="explicit":args.append(str(modelout))
        args.append(node)
        env={**os.environ,"CUDA_VISIBLE_DEVICES":"","OMP_NUM_THREADS":"1","OPENBLAS_NUM_THREADS":"1","MKL_NUM_THREADS":"1","PYTHONDONTWRITEBYTECODE":"1","PYTHONPATH":str(w)}
        proc=subprocess.run(args,cwd=w,env=env,check=True,capture_output=True,text=True,timeout=300)
        receipt=read(modelout/"receipt.json");need(len(receipt["assets"])==len(b["models"]),"new receipt count")
        comparisons=[]
        for m in b["models"]:
            a=next(x for x in receipt["assets"] if x["experimentRowId"]==m["experimentRowId"] and x["families"]==m["families"])
            need(all(a[k]==m[k] for k in ("scopeId","contractDigest","registrationDigest","recipeDigest","coverageRowDigest","trainSplitDigest","actualConsumedRowsDigest","rows")),"new consumed identity")
            name=Path(m["asset"]["path"]).name
            h=sha(modelout/name);need(h==a["candidateDigest"],"new artifact receipt")
            comparisons.append({"experimentRowId":m["experimentRowId"],"families":m["families"],"expectedCandidateDigest":m["asset"]["sha256"],"newCandidateDigest":h,"exactCandidate":h==m["asset"]["sha256"],"consumptionExact":True,"maxDelta":a["maxDelta"]})
        # New receipts always separate from historical qualified/research assets.
        shutil.copytree(modelout,out)
        result={"status":"ACTUAL_REPRODUCTION_EXACT" if all(x["exactCandidate"] for x in comparisons) else "ACTUAL_REPRODUCTION_CHANGED_ASSET_NOT_QUALIFIED","batch":b["id"],"actualFits":len(comparisons),"comparisons":comparisons,"trainerReceiptSha256":sha(out/"receipt.json"),"trainerStdout":proc.stdout,"qualification":"NOT_AUTHORIZED","newResearch":"NOT_RUN"}
        (out/"batch-reproduction.json").write_text(json.dumps(result,indent=2)+"\n")
        return result
def main():
    p=argparse.ArgumentParser();p.add_argument("--repo-root",required=True);p.add_argument("--batch",choices=["all"]+[b["id"] for b in REG["batches"]],default="all");p.add_argument("--mode",choices=["verify","reproduce"],default="verify");p.add_argument("--train-root");p.add_argument("--out");p.add_argument("--python",default=sys.executable);p.add_argument("--node",default="node");a=p.parse_args()
    repo=Path(a.repo_root).resolve();bs=[b for b in REG["batches"] if a.batch in ("all",b["id"])]
    if a.mode=="verify":result=verify(repo,bs)
    else:
        need(len(bs)==1 and a.train_root and a.out,"explicit single sealed batch and fresh output required")
        result=reproduce(repo,bs[0],Path(a.train_root).resolve(),Path(a.out).resolve(),a.python,a.node)
    print(json.dumps(result,separators=(",",":")))
if __name__=="__main__":main()
