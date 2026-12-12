import json,sys,hashlib
from pathlib import Path
from tabular_train import fit,export
import numpy as np
root=Path(sys.argv[1])
reg=next(s for s in json.loads((root/"scope-registration.json").read_text())["scopes"] if s["scopeId"]=="r5.1.dm1.tabular-risk/v1")
rng=np.random.default_rng(123);x=rng.uniform(0,1,(128,4));y=(x[:,0]+x[:,1]>.95).astype(int)
out=root/"fixture";out.mkdir(exist_ok=False)
for r in reg["experimentDetails"][:6]:
    rec=r["recipe"];c={"route":rec["concreteRoute"],"objective":rec["objective"],"features":rec["features"],"seed":123}
    if c["objective"]=="binary-outcome": rows=[{"x":v.tolist(),"y":int(t)} for v,t in zip(x,y)]
    else: rows=[{"x":v.tolist()+[int(i==j) for i in range(3)],"y":float(t*8 if j==0 else j+1)} for v,t in zip(x,y) for j in range(3)]
    _,a=fit(c,rows);export(a,out/(r["experimentRowId"]+".json"))
