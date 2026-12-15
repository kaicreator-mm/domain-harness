"""Small, deterministic CART replacements for two unrecovered historic queue weights.
Only the public synthetic generator is consumed. No third-party training dependencies."""
import hashlib,json,os,struct,sys,tempfile
from pathlib import Path

def write(p,x):
    p.write_text(json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n")

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

source=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True)
assert sha(source)=="21b3a302f014a4b333720928a13b3cac3c5ec94fe62585658a6218cca7aa1d54"
prefix=source.read_text().split("for n in (24,48):")[0]
def generate(code):
    cwd=Path.cwd()
    with tempfile.TemporaryDirectory() as d:
        try:
            os.chdir(d)
            exec(compile(code,str(source),"exec"),{})
            return json.loads(Path("novel/train-export.json").read_text())
        finally:
            os.chdir(cwd)
train=generate(prefix)
evaluation=generate(prefix.replace("random.Random(123)","random.Random(124)").replace('["q-"+str(i) for i in range(48)]','["eval-q-"+str(i) for i in range(16)]'))
assert len(train["familyOrder"])==48 and len(evaluation["familyOrder"])==16
assert not set(train["familyOrder"])&set(evaluation["familyOrder"])
write(out/"train.json",train)
write(out/"eval.json",evaluation)
features=["backlog","arrivalRate","serviceCapacity","retryPressure","action_HOLD","action_ADD_WORKER","action_DEFER"]
def f32(x):
    return struct.unpack("f",struct.pack("f",x))[0]
def fit(rows,n):
    X=[[f32(r["features"][k]) for k in features] for r in rows]
    Y=[r["label"] for r in rows]
    t={k:[] for k in ("left","right","feature","threshold","value")}
    def walk(ix,depth):
        i=len(t["left"])
        for k,v in zip(t,(-1,-1,-2,-2,sum(Y[j] for j in ix)/len(ix))):
            t[k].append(v)
        if depth==4 or len(ix)<6:
            return i
        total=sum(Y[j] for j in ix);total2=sum(Y[j]**2 for j in ix)
        best=None
        for k in range(len(features)):
            s=sorted(ix,key=lambda j:X[j][k]);l=l2=0.0
            for p in range(1,len(s)):
                y=Y[s[p-1]];l+=y;l2+=y*y
                if p<3 or len(s)-p<3 or X[s[p-1]][k]==X[s[p]][k]:
                    continue
                cost=l2-l*l/p+(total2-l2)-(total-l)**2/(len(s)-p)
                if best is None or cost<best[0]:
                    best=(cost,k,(X[s[p-1]][k]+X[s[p]][k])/2,s[:p],s[p:])
        if best is None or best[0]>=total2-total*total/len(ix)-1e-12:
            return i
        _,k,cut,l,r=best
        t["feature"][i]=k;t["threshold"][i]=cut;t["left"][i]=walk(l,depth+1);t["right"][i]=walk(r,depth+1)
        return i
    walk(list(range(len(X))),0)
    artifact={"schema":"dm1-tabular-model/v1","config":{"route":"tree","objective":"cost-regression","features":features,"seed":123},"params":{"trees":[t]}}
    p=out/f"queue-cart-r2-{n}.json";write(p,artifact)
    return {"families":n,"rows":len(rows),"nodes":len(t["left"]),"artifact":p.name,"sha256":sha(p)}
models=[]
for n in (24,48):
    fam=set(train["familyOrder"][:n])
    models.append(fit([r for r in train["rows"] if r["family"] in fam],n))
receipt={"status":"ACTUAL_NEW_COMPATIBLE_CART_REPLACEMENTS","sourceSha256":sha(source),"trainSha256":sha(out/"train.json"),"evalSha256":sha(out/"eval.json"),"models":models,"originalWeightsRecovered":False,"protectedDataRead":False}
write(out/"fit-receipt.json",receipt);print(json.dumps(receipt))
