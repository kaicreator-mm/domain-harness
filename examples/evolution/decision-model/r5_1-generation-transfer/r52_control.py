"""Train only simple direct-cost control from frozen legal residual action labels."""
import json,sys,hashlib
from pathlib import Path
from sklearn.linear_model import LinearRegression
root=Path(sys.argv[1]);p=root/"queue"/"train-export.json";m=json.loads((root/"queue"/"reference-manifest.json").read_bytes())
assert hashlib.sha256(p.read_bytes()).hexdigest()==m["trainSha256"]
d=json.loads(p.read_bytes());x=[];y=[]
for z in d["states"]:
 if len(z["costs"])==1:continue
 v=z["visible"]
 for a,c in z["costs"].items():
  x.append([v[k] for k in ["backlog","arrivalRate","serviceCapacity","retryPressure"]]+[int(a==k) for k in ["HOLD","ADD_WORKER","DEFER"]]);y.append(c)
model=LinearRegression().fit(x,y)
out={"route":"linear-direct-cost","trainSha256":m["trainSha256"],"rows":len(x),"coef":model.coef_.tolist(),"bias":float(model.intercept_)}
(root/"linear-control.json").write_text(json.dumps(out,sort_keys=True,separators=(",",":"))+"\n")
print(json.dumps(out))
