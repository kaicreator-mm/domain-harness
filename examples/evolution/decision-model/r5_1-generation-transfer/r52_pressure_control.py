"""R5.2 supplement: fit fixed native-pressure basis per legal action on train only."""
import json,hashlib,sys
from pathlib import Path
from sklearn.linear_model import LinearRegression
root=Path(sys.argv[1])
p=root/"queue"/"train-export.json";m=json.loads((root/"queue"/"reference-manifest.json").read_bytes());sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(p)==m["trainSha256"]=="84eb4ebfd1eb669f8f094700cd06b7ea2c9b00d333e918965098f6709f556e65"
d=json.loads(p.read_bytes());by={a:[] for a in ["HOLD","ADD_WORKER","DEFER"]}
for z in d["states"]:
 if len(z["costs"])==1:continue
 v=z["visible"];p0=max(0,v["backlog"]+v["arrivalRate"]+.5*v["retryPressure"]-v["serviceCapacity"])
 for a,c in z["costs"].items():by[a].append((z["id"],p0 if a=="HOLD" else max(0,p0-.55) if a=="ADD_WORKER" else 0.,c))
out={"route":"fitted-pressure-cost","trainSha256":m["trainSha256"],"basis":"fixed pressure and native 0.55 hinge; per-action OLS; DEFER constant; no test labels","params":{}}
for a,rows in by.items():
 x=[[v] for _,v,_ in rows];y=[c for _,_,c in rows];f=LinearRegression().fit(x,y)
 out["params"][a]={"coef":float(f.coef_[0]),"bias":float(f.intercept_),"rows":len(rows),"consumedSha256":hashlib.sha256(json.dumps(rows,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()}
assert sum(x["rows"] for x in out["params"].values())==528
(root/"fitted-pressure-control.json").write_text(json.dumps(out,sort_keys=True,separators=(",",":"))+"\n")
print(json.dumps(out))
