import pathlib,hashlib,json,csv,numpy as np
P=pathlib.Path.home()/".cache/domain-harness/v01110/r54-g12-a06-panel/attempt-01"
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
r=json.loads((P/"receipt.json").read_text());assert r["status"]=="TECH_PASS"
for n,h in r["files"].items():assert sha(P/n)==h,n
s=json.loads((P/"start.json").read_text());assert s["sourceDigest"]=="874572d73a76a9eecb7062d63c0dfb1762326b3200f9191c6d9f30462f2f6467"
rows=list(csv.DictReader((P/"capture.tsv").open(),delimiter="\t"))
z=np.memmap(P/"capture.bin",dtype="<f4",mode="r",shape=(len(rows),3840+262144))
out=[];first=[]
for i,row in enumerate(rows):
 if not row["row"].startswith("T"):continue
 x=np.array(z[i,3840:],dtype=np.float64);assert np.isfinite(x).all()
 y=int(row["target"]);sel=x[y];top=int(np.argmax(x));x[y]=-np.inf
 margin=float(sel-x.max());ce=float(np.logaddexp(0,np.logaddexp.reduce(x-sel)));p=float(np.exp(-ce))
 a=dict(row=row["row"],position=int(row["position"]),target=y,top1=top,margin=margin,ce=ce,p=p,first=int(row["position"])==int(row["promptTokens"]))
 out.append(a)
 if a["first"]:first.append(a)
assert len(first)==4 and len(out)==r["capture"]["trainTargets"]
n=sum(a["top1"]!=a["target"] and a["p"]<=.9 for a in first)
rec=dict(status="TRAIN_SIGNAL_PASS" if n>=3 else "TRAIN_SIGNAL_FAIL",trainPositions=len(out),firstContentPositions=len(first),nonSaturatedFirst=n,trainCE64=float(np.mean([a["ce"] for a in out])),first=first,allTrain=out,verifiedFiles=len(r["files"]),captureReceiptSHA256=sha(P/"receipt.json"),sourceDigest=s["sourceDigest"],calLogitsReadForSelection=0,fitUpdates=0,gpuAttempts=0,heldout="NOT_READ")
p=P/"signal.json";assert not p.exists();p.write_text(json.dumps(rec,indent=2)+"\n");print(json.dumps(rec));print("sha256",sha(p))

