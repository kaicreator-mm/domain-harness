"""Fit-family CV selection of character-kernel Ridge; archived typed-route comparison."""
import importlib.util,pathlib,collections,math,unicodedata,json
root=pathlib.Path(__file__).resolve().parent.parent
s=importlib.util.spec_from_file_location('typed',root/'education-typed-route/panel.py');p=importlib.util.module_from_spec(s);s.loader.exec_module(p)
fit=p.rows('fit')
s=importlib.util.spec_from_file_location('fresh',root/'portfolio-intermediate-fit'/'panel.py');fresh=importlib.util.module_from_spec(s);s.loader.exec_module(fresh)
cal,dev=[fresh.rows(n) for n in ('cal','dev')]
assert [len(q) for q in (fit,cal,dev)]==[70,28,56]
def feature(s):
    s='^'+unicodedata.normalize('NFKC',s).casefold()+'$'
    c=collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1));norm=math.sqrt(sum(x*x for x in c.values()))
    return {k:v/norm for k,v in c.items()}
def dot(a,b):return sum(v*b.get(k,0.) for k,v in a.items())
def solve(a,b):
    n=len(a);z=[list(x)+list(y) for x,y in zip(a,b)]
    for i in range(n):
        k=max(range(i,n),key=lambda k:abs(z[k][i]));z[k],z[i]=z[i],z[k]
        v=z[i][i];assert abs(v)>1e-12
        z[i]=[x/v for x in z[i]]
        for k in range(n):
            if k==i:continue
            v=z[k][i]
            z[k]=[x-v*y for x,y in zip(z[k],z[i])]
    return [r[n:] for r in z]
x=[feature(r['text']) for r in fit]
def predict(idx,rows,lam):
    t=[x[i] for i in idx];k=[[dot(a,b) for b in t] for a in t];n=len(idx)
    mu=[sum(r[j] for r in k)/n for j in range(n)];grand=sum(mu)/n
    y=[[float(fit[i]['label']==j) for j in range(7)] for i in idx];ym=[sum(r[j] for r in y)/n for j in range(7)]
    w=solve([[k[i][j]-mu[i]-mu[j]+grand+(lam if i==j else 0) for j in range(n)] for i in range(n)],[[r[j]-ym[j] for j in range(7)] for r in y])
    out=[]
    for r in rows:
        a=[dot(feature(r['text']),b) for b in t];m=sum(a)/n;a=[v-m-mu[j]+grand for j,v in enumerate(a)]
        v=[ym[j]+sum(a[i]*w[i][j] for i in range(n)) for j in range(7)];out.append(max(range(7),key=lambda j:v[j]))
    return out
fold=[int(r['family'].split('-')[-1]) for r in fit];assert set(fold)==set(range(5))
grid={}
for lam in (.001,.01,.1,1.):
    scores=[]
    for k in range(5):
        a=[i for i,v in enumerate(fold) if v!=k];b=[r for i,r in enumerate(fit) if fold[i]==k]
        q=predict(a,b,lam);scores.append(sum(r['label']==v for r,v in zip(b,q)))
    grid[lam]=scores
best=max(grid,key=lambda k:(sum(grid[k]),-k))
idx=list(range(len(fit)));c=predict(idx,cal,best);d=predict(idx,dev,best);ss=fresh.scenarios(dev)
print(json.dumps({'scope':'CPU_FRESH_TYPED_ROUTE_CHARACTER_RIDGE','fitCV':grid,'selectedLambda':best,'calCorrect':sum(r['label']==v for r,v in zip(cal,c)),'devGoalCorrect':sum(r['label']==v for r,v in zip(dev,d)),'route':fresh.score(dev,d),'ridgeSolves':22,'limitations':'source reconstructed rows; no exact durable-file comparison or independent quality claim'}))
