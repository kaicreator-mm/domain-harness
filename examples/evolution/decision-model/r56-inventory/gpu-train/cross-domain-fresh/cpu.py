"""Independent CPU-only character centroid comparator, not production DM0."""
from panel import rows
import collections,math,json,unicodedata
def feat(s):
    s='^'+unicodedata.normalize('NFKC',s).casefold()+'$';v=collections.Counter(s[i:i+n] for n in (2,3,4) for i in range(len(s)-n+1));norm=math.sqrt(sum(x*x for x in v.values()));return {k:x/norm for k,x in v.items()}
fit=rows('fit');dev=rows('dev');c={}
for r in fit:
    key=r['domain'],r['label'];v=c.setdefault(key,collections.Counter());v.update(feat(r['text']))
for k,v in c.items():
    n=math.sqrt(sum(x*x for x in v.values()));c[k]={s:x/n for s,x in v.items()}
hits=[0,0];n=[0,0]
for r in dev:
    d=r['domain'];x=feat(r['text']);y=max(range(7),key=lambda k:sum(v*c[d,k].get(s,0) for s,v in x.items()));n[d]+=1;hits[d]+=int(y==r['label'])
print(json.dumps({'method':'char2-4 normalized centroid','fit':len(fit),'dev':len(dev),'exact':sum(hits),'domainExact':hits,'domainRows':n}))
