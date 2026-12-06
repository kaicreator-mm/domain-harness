"""Technical-only second domain, deliberately distinct objective; no independent reference."""
import json,random,hashlib
from pathlib import Path
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def config(scope,source,recipe,fields,flags,actions,costs,p,n):
    return dict(schema="dm1-generation-config/v1",scopeId=scope,source=source,recipe=recipe,families=n,dataSha256=sha(p),fields=fields,flags=flags,actions=actions,costs=costs)
Path("novel").mkdir(exist_ok=False);f=["backlog","arrivalRate","serviceCapacity","retryPressure"];a={"continue":"HOLD","intervene":"ADD_WORKER","ask":"DEFER"};rng=random.Random(123);fam=["q-"+str(i) for i in range(48)];rows=[]
for family in fam:
    b=[rng.random() for _ in f]
    for i in range(5):
        x=[round(min(1,max(0,z+rng.uniform(-.15,.15))),6) for z in b];pressure=max(0,x[0]+x[1]+.5*x[3]-x[2]);cost=[round(5*pressure,6),round(1.5+5*max(0,pressure-.55),6),3.2]
        for j,action in enumerate(a.values()):
            rows.append(dict(family=family,id=family+"-"+str(i),action=action,features={**dict(zip(f,x)),**{"action_"+k:int(k==action) for k in a.values()}},label=cost[j]))
write("novel/train-export.json",dict(schema="dm1-technical-cost-fixture/v1",scopeId="dm1.technical.queue-allocation/v1",familyOrder=fam,rows=rows))
for n in (24,48):
    write("existing-"+str(n)+".json",config("r5.1.dm1.tabular-risk/v1","EXISTING_SEALED_TABULAR","linear-binary",["temperature","vibration","load","age"],{"force":"unsafe","available":"inspectAvailable"},{"continue":"MONITOR","intervene":"INSPECT","ask":"ASK"},{"adverse":8,"intervene":2,"ask":3},"existing/train-export.json",n))
    write("novel-"+str(n)+".json",config("dm1.technical.queue-allocation/v1","TECHNICAL_COST_FIXTURE","tree-cost",f,{"force":"overload","available":"workerAvailable"},a,{"adverse":8,"intervene":1.5,"ask":3.2},"novel/train-export.json",n))
