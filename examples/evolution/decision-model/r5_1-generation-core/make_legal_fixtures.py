"""Deterministic implementation-side legal queue fixture; never formal research."""
import json,random,hashlib
from pathlib import Path
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def config(scope,source,recipe,fields,flags,actions,costs,p,n):
    return dict(schema="dm1-generation-config/v1",scopeId=scope,source=source,recipe=recipe,families=n,dataSha256=sha(p),fields=fields,flags=flags,actions=actions,costs=costs)
Path("novel").mkdir(exist_ok=False);f=["backlog","arrivalRate","serviceCapacity","retryPressure"];a={"continue":"HOLD","intervene":"ADD_WORKER","ask":"DEFER"};rng=random.Random(123);fam=["legal-q-"+str(i) for i in range(48)];states=[]
from legal_queue_adapter import legal
flags={"force":"overload","available":"workerAvailable"}
for family in fam:
    b=[rng.random() for _ in f]
    for i,(force,available) in enumerate([(False,True),(False,True),(False,False),(True,True),(True,False)]):
        x=[round(min(1,max(0,z+rng.uniform(-.15,.15))),6) for z in b];p=max(0,x[0]+x[1]+.5*x[3]-x[2]);v={**dict(zip(f,x)),"overload":force,"workerAvailable":available}
        costs={"HOLD":round(5*p,6),"ADD_WORKER":round(1.5+5*max(0,p-.55),6),"DEFER":3.2}
        states.append(dict(family=family,id=family+"-"+str(i),visible=v,costs={k:costs[k] for k in legal(v,flags,a)}))
write("novel/train-export.json",dict(schema="dm1-technical-legal-queue/v1",scopeId="dm1.technical.queue-legal-allocation/v1",familyOrder=fam,states=states))
for n in (24,48):
    write("existing-"+str(n)+".json",config("r5.1.dm1.tabular-risk/v1","EXISTING_SEALED_TABULAR","linear-binary",["temperature","vibration","load","age"],{"force":"unsafe","available":"inspectAvailable"},{"continue":"MONITOR","intervene":"INSPECT","ask":"ASK"},{"adverse":8,"intervene":2,"ask":3},"existing/train-export.json",n))
    write("novel-"+str(n)+".json",config("dm1.technical.queue-legal-allocation/v1","TECHNICAL_LEGAL_QUEUE_FIXTURE","tree-cost",f,flags,a,{"adverse":8,"intervene":1.5,"ask":3.2},"novel/train-export.json",n))
