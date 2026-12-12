"""Dependency-free matched CPU control for whole-question vs local clause aggregation."""
import pathlib,sys,json,math,re,time,array,hashlib
P=pathlib.Path;root=P(__file__).resolve().parent
sys.path.insert(0,str(root.parent))
from lexical import features,sha,norm,DIM,CORPUS
from structured import STATES,FIELDS,decode
from metrics import score
PANEL='f9e3a80a2af195170baff1459a9432761c4c5b868c4742cf6af77fa83537725c'
ACTIVE=[tuple(i for i,x in enumerate(s) if x) for s in STATES]
# Fixed clause boundaries, not fitted on development labels.
SPLIT=re.compile(r'[;；,，。.!?！？]+|\band\b|\balso\b|及|以及|并且',re.I)
def encode(q):
    whole=features(q)
    clauses=[features(s.strip()) for s in SPLIT.split(q) if s.strip()]
    return whole,clauses or [whole]
def target(r):
    z=r['target']
    assert type(z['ask']) is bool and z['ask']==(not z['focus']) and set(z['focus'])<=set(FIELDS)
    return [int(z['ask'])]+[int(f in z['focus']) for f in FIELDS]
class Model:
    def __init__(self,local):
        self.local=local
        self.w=[array.array('d',[0.])*DIM for _ in range(7)]
        self.acc=[array.array('d',[1e-8])*DIM for _ in range(7)]
        self.b=[0.]*7;self.ba=[1e-8]*7
    def logits(self,x):
        whole,clauses=x;z=[];chosen=[]
        for j in range(7):
            candidates=clauses if self.local and j else [whole]
            w=self.w[j]
            fs=max(candidates,key=lambda v:sum(w[k]*a for k,a in v))
            z.append(self.b[j]+sum(w[k]*a for k,a in fs));chosen.append(fs)
        return z,chosen
    def step(self,x,y):
        z,chosen=self.logits(x)
        scores=[sum(z[i] for i in ix) for ix in ACTIVE];hi=max(scores)
        ex=[math.exp(s-hi) for s in scores];den=sum(ex);p=[v/den for v in ex]
        marginal=[0.]*7
        for v,ix in zip(p,ACTIVE):
            for j in ix:marginal[j]+=v
        loss=hi+math.log(den)-sum(a*b for a,b in zip(z,y))
        assert math.isfinite(loss)
        for j,(m,t,fs) in enumerate(zip(marginal,y,chosen)):
            g=m-t;self.ba[j]+=g*g;self.b[j]-=.05*g/math.sqrt(self.ba[j])
            w,acc=self.w[j],self.acc[j]
            for k,v in fs:
                h=g*v;acc[k]+=h*h;w[k]-=.05*h/math.sqrt(acc[k])
        return loss
    def export(self,p):
        with p.open('x') as f:json.dump({'local':self.local,'w':[list(a) for a in self.w],'b':self.b},f,separators=(',',':'),allow_nan=False)
    @classmethod
    def reload(cls,p):
        d=json.loads(p.read_bytes());m=cls(d['local']);m.w=[array.array('d',v) for v in d['w']];m.b=d['b'];return m
def main():
    out=P(sys.argv[1]);tr=root.parent/'train.jsonl';dv=root.parent/'dev.json'
    assert sha(tr)==CORPUS and sha(dv)==PANEL
    rows=[json.loads(l) for l in tr.read_text().splitlines()]
    assert len(rows)==514 and len({r['group'] for r in rows})==257
    data=[(encode(r['question']),target(r)) for r in rows]
    receipts={}
    for name,local in [('whole',False),('clause-max',True)]:
        model=Model(local);t=time.monotonic();n=0;losses=[]
        for ep in range(8):
            loss=0.
            for x,y in data:loss+=model.step(x,y);n+=1
            losses.append(loss/len(data))
        sec=time.monotonic()-t;assert n==4112 and all(math.isfinite(v) for a in model.w for v in a) and any(v!=0 for a in model.w for v in a)
        f=out/(name+'.json');model.export(f)
        receipts[name]={'updates':n,'parameters':DIM*7+7,'cpuFitSeconds':sec,'epochLoss':losses,'modelSHA256':sha(f)}
    # Both models exported before development feature construction or scoring.
    dev=json.loads(dv.read_bytes())['rows']
    assert len(dev)==64 and not {norm(r['question']) for r in dev}&{norm(r['question']) for r in rows}
    ex=[(r,encode(r['question'])) for r in dev];summary={}
    for name in receipts:
        f=out/(name+'.json');assert sha(f)==receipts[name]['modelSHA256']
        model=Model.reload(f);raw={r['id']:model.logits(x)[0] for r,x in ex}
        met=score(dev,{k:decode(z) for k,z in raw.items()});c=met['counts']
        summary[name]=dict(receipts[name],exact=c['exact'],F1=met['focus_micro_f1'],multi=met['slices']['multi'],negation=met['slices']['negation'],falseAsk=c['false_ask'],missingFields=c['fn'],extraFields=c['fp'])
        (out/(name+'-result.json')).write_text(json.dumps({'scope':'EXPOSED_AUTHOR_DEV_LEXICAL_CONTROL','metrics':met,'raw':raw,'receipt':receipts[name]},indent=2))
    (out/'summary.json').write_text(json.dumps({'scope':'EXPOSED_AUTHOR_DEV_LEXICAL_CONTROL','trainSHA256':CORPUS,'panelSHA256':PANEL,'results':summary},indent=2))
    print(json.dumps(summary),flush=True)
if __name__=='__main__':main()
