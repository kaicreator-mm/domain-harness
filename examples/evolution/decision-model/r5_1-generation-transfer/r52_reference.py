"""Frozen, distinct synthetic queue reference plus old-domain proxy. No original heldout or product Q."""
import sys,json,hashlib,random,math
from pathlib import Path
root=Path(sys.argv[1]);old=root/"old";q=root/"queue";q.mkdir(exist_ok=True,parents=True)
def canon(v):return json.dumps(v,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False)
def dig(v):return hashlib.sha256(canon(v).encode()).hexdigest()
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,v):p.write_text(canon(v)+"\n");return sha(p)
fields=["backlog","arrivalRate","serviceCapacity","retryPressure"]
contract={"fields":fields,"flags":{"force":"overload","available":"workerAvailable"},"actions":{"continue":"HOLD","intervene":"ADD_WORKER","ask":"DEFER"},"costs":{"adverse":8,"intervene":1.5,"ask":3.2}}
scope="r5.2.dm1.queue-allocation/v1"
reg={"schema":"r52-scoped-registration/v1","scopeId":scope,"contract":contract,"recipes":["tree-cost"],"decisionPatterns":["DP04","DP08"],"trainingModes":["TM02","TM05"],"purpose":"scoped synthetic domain transfer, not formal D1-11 or Q","law":"pressure=max(0,b+a+0.5*r-s+noise); HOLD=5p; ADD_WORKER=1.5+5max(0,p-reduction); DEFER=3.2; equiprobable noise; native guard fixed","controls":["native-pressure","train-fitted-pressure-cost","linear-direct-cost"],"threshold":{"coverage":0.9,"absoluteGain":0.05,"relativeGain":0.05,"bootstrapLowerGreaterThan":0,"bootstrapSamples":10000,"bootstrapSeed":123}}
write(q/"registration.json",reg)
def queue(split,n,seed):
 rng=random.Random(seed);rows=[]
 for f in range(n):
  latent=[rng.random() for _ in fields]
  for j in range(5):
   vals=[round(min(1,max(0,.45*v+.55*rng.random())),5) for v in latent]
   # stratified fixed design: low pressure, medium, high, unavailable, forced.
   if j==0:vals=[round(.15*rng.random(),5),round(.2*rng.random(),5),round(.7+.25*rng.random(),5),round(.1*rng.random(),5)]
   if j==1:vals=[round(.35+.2*rng.random(),5),round(.35+.2*rng.random(),5),round(.45+.2*rng.random(),5),round(.2*rng.random(),5)]
   if j==2:vals=[round(.65+.3*rng.random(),5),round(.7+.25*rng.random(),5),round(.1+.2*rng.random(),5),round(.3+.4*rng.random(),5)]
   if split=="range":vals=[round(min(1,x*1.18),5) for x in vals]
   avail=j not in [3] and not(j==4 and f%2==0);force=j==4
   v=dict(zip(fields,vals),overload=force,workerAvailable=avail)
   mask=["ADD_WORKER" if avail else "DEFER"] if force else ["HOLD"]+(["ADD_WORKER"] if avail else [])+["DEFER"]
   p=vals[0]+vals[1]+.5*vals[3]-vals[2]
   noise=[-.12,0,.12] if split!="range" else [-.25,0,.25]
   reduction=.55 if split!="mechanism" else .25
   def costs(e):
    pressure=max(0,p+e);a={"HOLD":5*pressure,"ADD_WORKER":1.5+5*max(0,pressure-reduction),"DEFER":3.2};return {k:a[k] for k in mask}
   worlds=[costs(e) for e in noise]
   expected={a:sum(w[a] for w in worlds)/len(worlds) for a in mask}
   rows.append({"id":f"r52-queue-{split}-{f}-{j}","family":f"r52-queue-{split}-{f}","visible":v,"costs":expected,"realized":worlds[rng.randrange(len(worlds))]})
 return rows
data={s:queue(s,n,seed) for s,n,seed in [("train",48,521101),("dev",16,521102),("original",16,521103),("range",16,521104),("mechanism",16,521105)]}
train={"schema":"r52-queue-train/v1","scopeId":scope,"familyOrder":list(dict.fromkeys(z["family"] for z in data["train"])),"states":[{k:z[k] for k in ["id","family","visible","costs"]} for z in data["train"]]}
trainsha=write(q/"train-export.json",train)
configs={}
for n in [24,48]:
 c={"schema":"dm1-generation-config/v1","scopeId":scope,"source":"R52_SCOPED_QUEUE_REFERENCE","recipe":"tree-cost","families":n,"dataSha256":trainsha,**contract}
 write(q/f"config-{n}.json",c);configs[str(n)]=dig(c)
splits={}
for s,rows in data.items():
 if s=="train":continue
 opt={a:sum(a in z["costs"] and z["costs"][a]<=min(z["costs"].values())+1e-9 for z in rows if not z["visible"]["overload"]) for a in ["HOLD","ADD_WORKER","DEFER"]}
 assert opt["HOLD"]>0 and opt["DEFER"]>0 and (opt["ADD_WORKER"]>0 or s=="mechanism"), (s,opt)
 splits[s]={"sha256":write(q/(s+".json"),rows),"rows":len(rows),"families":len(set(z["family"] for z in rows)),"residualOptimal":opt}
m={"schema":"r52-queue-reference/v1","scopeId":scope,"registrationSha256":sha(q/"registration.json"),"trainSha256":trainsha,"configSha256":configs,"splits":splits,"trainFamilies":48,"seeds":[521101,521102,521103,521104,521105],"notOriginalTest":True}
write(q/"reference-manifest.json",m)
# Old-domain exact original train export; new heldout proxy only, not original law.
oldc={"schema":"dm1-generation-config/v1","scopeId":"r5.1.dm1.tabular-risk/v1","source":"EXISTING_SEALED_TABULAR","recipe":"linear-binary","families":48,"dataSha256":sha(old/"train-export.json"),"fields":["temperature","vibration","load","age"],"flags":{"force":"unsafe","available":"inspectAvailable"},"actions":{"continue":"MONITOR","intervene":"INSPECT","ask":"ASK"},"costs":{"adverse":8,"intervene":2,"ask":3}}
assert oldc["dataSha256"]=="27ca83693f5947809b234e80cb23503e0187e6fc013f3c93dd55843285800575"
write(old/"config-48.json",oldc)
rng=random.Random(521106);rows=[]
for f in range(16):
 for j in range(5):
  x=[round(rng.random(),5) for _ in range(4)];v=dict(zip(oldc["fields"],x),unsafe=j==4,inspectAvailable=j!=3)
  p=1/(1+math.exp(-(-3.5+4*x[0]+1.1*x[1]+.65*x[2]-.15*x[3]+1.4*x[0]*x[1])))
  mask=["INSPECT" if v["inspectAvailable"] else "ASK"] if v["unsafe"] else ["MONITOR"]+(["INSPECT"] if v["inspectAvailable"] else [])+["ASK"]
  c={"MONITOR":8*p,"INSPECT":2,"ASK":3};a={"MONITOR":8*int(rng.random()<p),"INSPECT":2,"ASK":3}
  rows.append({"id":f"r52-old-proxy-{f}-{j}","family":f"r52-old-proxy-{f}","visible":v,"costs":{k:c[k] for k in mask},"realized":{k:a[k] for k in mask}})
write(old/"proxy.json",rows)
print(canon({"queueManifestSha256":sha(q/"reference-manifest.json"),"queueManifest":m,"oldConfigSha256":sha(old/"config-48.json"),"oldProxySha256":sha(old/"proxy.json"),"oldProxySeed":521106}))
