"""Train-only grouped diagnostic: identical shared features for flat and conditional heads."""
import pathlib,json,hashlib,csv,collections,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt08-shared-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert sha(h/'adapt08-shared-reference.json')==p['referenceSHA256']
src=read(h/'adapt08-shared-visible.json')['rows'];ref=read(h/'adapt08-shared-reference.json')['rows']
assert len(src)==len(ref)==192 and [r['id'] for r in src]==[r['id'] for r in ref]
rec=read(d/'base/receipt.json');start=read(d/'base/start.json')
assert rec['status']=='TRAIN_CAPTURE_PASS' and rec['trainCaptureCalls']==192 and rec['final']['usedMiB']==0
assert rec['baseAfter']==p['modelSHA256'] and start['protocolSHA256']==sha(h/'adapt08-shared-protocol.json')
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
assert start['binarySHA256']==sha(d/'scorer') and start['manifestSHA256']==sha(d/'manifest.txt') and start['renderMetaSHA256']==sha(d/'render-meta.json')
meta=read(d/'render-meta.json');sc=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'))
assert len(meta)==len(sc)==192 and [r['id'] for r in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[r['captureId'] for r in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(192,2,2048).astype(np.float64);assert np.isfinite(X).all()
fields={'label':['S','O','I','U'],'relevance':['RELATED','UNRELATED'],'authority':['CURRENT','INACTIVE','UNKNOWN'],'polarity':['SUPPORT','OPPOSE','UNRESOLVED']}
Y={f:np.array([r[f] for r in ref],dtype=object) for f in fields}
groups=np.array([r['group'] for r in ref]);families=np.array([r['claimFamily'] for r in ref]);assert len(set(groups))==8 and len(set(families))==5
def compose(r,a,p):
 if r=='UNRELATED':return 'I'
 if a=='INACTIVE':return 'I'
 if a=='UNKNOWN':return 'U'
 return {'SUPPORT':'S','OPPOSE':'O','UNRESOLVED':'U'}[p]
assert all(compose(r['relevance'],r['authority'],r['polarity'])==r['label'] for r in ref)
def fit(a,train,f):
 tr=train[Y[f][train]!=None];assert len(tr)>0
 # Equal class influence through one centroid per class; no class-frequency weighted objective.
 mu=a[tr].mean(0);z=a[tr]-mu;z/=np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12)
 assert set(Y[f][tr])==set(fields[f])
 w=np.stack([z[Y[f][tr]==k].mean(0) for k in fields[f]])
 w/=np.maximum(np.linalg.norm(w,axis=1,keepdims=True),1e-12)
 return mu,w
def predict(a,te,f,params):
 mu,w=params;z=a[te]-mu;z/=np.maximum(np.linalg.norm(z,axis=1,keepdims=True),1e-12)
 return np.array(fields[f],dtype=object)[(z@w.T).argmax(1)]
def metric(pred,f):
 idx=np.flatnonzero(Y[f]!=None);c=collections.Counter(str(Y[f][i])+'->'+str(pred[i]) for i in idx)
 cls={k:{'correct':c[k+'->'+k],'total':sum(v for key,v in c.items() if key.startswith(k+'->'))} for k in fields[f]}
 return {'correct':sum(x['correct'] for x in cls.values()),'total':len(idx),'classes':cls,'macroRecall':sum(x['correct']/x['total'] for x in cls.values())/len(cls),'confusion':dict(c)}
def finalmetric(pred):
 a=metric(pred,'label');a['exactGroups']=sum(bool(np.all(pred[groups==g]==Y['label'][groups==g])) for g in sorted(set(groups)))
 return a
def probe(a,folds):
 pred={f:np.full(192,None,dtype=object) for f in fields}
 for g in sorted(set(folds)):
  tr=np.flatnonzero(folds!=g);te=np.flatnonzero(folds==g);assert not set(groups[tr])&set(groups[te])
  for f in fields:pred[f][te]=predict(a,te,f,fit(a,tr,f))
 assert all(None not in v for v in pred.values())
 joined=np.array([compose(r,u,v) for r,u,v in zip(pred['relevance'],pred['authority'],pred['polarity'])],dtype=object)
 return {'flat':finalmetric(pred['label']),'composed':finalmetric(joined),'factors':{f:metric(pred[f],f) for f in fields if f!='label'}}
m={}
for i,n in enumerate(('block29','final')):
 m[n]={'leaveGroupOut':probe(X[:,i],groups),'leaveClaimFamilyOut':probe(X[:,i],families)}
native=np.array(list('SOIU'),dtype=object)[np.array([[float(r[k]) for k in 'SOIU'] for r in sc]).argmax(1)]
out={'schema':'dh-r55-adapt08-shared-train-probe/v1','status':'ACTUAL_TRAIN_POOL_SHARED_FACTOR_DIAGNOSTIC_NOT_QUALIFIED','protocolSHA256':sha(h/'adapt08-shared-protocol.json'),'referenceSHA256':p['referenceSHA256'],'rows':192,'groups':8,'claimFamilies':5,'modelCalls':192,'baseModelFitUpdates':0,'native':finalmetric(native),'layers':m,'capture':rec,'qualification':'NOT_QUALIFIED','limits':'Author training pool with same status templates across folds. Centroids fit on training folds only; conditional factors exclude masked targets. No independent evaluation, no deployed head selected, no new base-model fit. Raw accuracy affected by class imbalance; report macro recall and all factors.'}
print(json.dumps(out,indent=2))
