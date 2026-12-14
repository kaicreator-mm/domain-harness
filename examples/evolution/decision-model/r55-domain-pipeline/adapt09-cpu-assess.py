"""Train-only group/family-out probe, fixed centroids, no deployment or full GPU equivalence."""
import pathlib,json,hashlib,csv,collections,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(p):return json.loads(p.read_bytes())
p=read(h/'adapt09-cpu-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert sha(h/'adapt09-cpu-reference.json')==p['referenceSHA256']
src=read(h/'adapt09-cpu-visible.json')['rows'];ref=read(h/'adapt09-cpu-reference.json')['rows'];r=read(d/'receipt.json')
assert r['status']=='CPU_CAPTURE_COMPLETE' and r['modelAfter']==p['modelSHA256'] and r['gpuVisible']==''
assert r['protocolSHA256']==sha(h/'adapt09-cpu-protocol.json')
for n,z in r['files'].items():assert sha(d/n)==z,n
meta=read(d/'render/render-meta.json');sc=list(csv.DictReader((d/'rows.tsv').open(),delimiter='\t'))
assert len(src)==len(meta)==len(sc)==72 and len(ref)==36
assert [m['id'] for m in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[m['captureId'] for m in meta]
assert all(r['vocabNodes']=='0' for r in sc)
X=np.fromfile(d/'features.bin',dtype='<f4').reshape(72,2,2048).astype(float);assert np.isfinite(X).all()
by={(r['coordinate'],r['view']):i for i,r in enumerate(src)}
classes=['RELATED','UNRELATED','UNKNOWN'];Y=np.array([classes.index(r['relevance']) for r in ref]);assert np.bincount(Y).tolist()==[12]*3
groups=np.array([r['group'] for r in ref]);fam=np.array([r['family'] for r in ref]);pairs=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i)
assert len(pairs)==18 and len(set(groups))==12 and len(set(fam))==3
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def cv(a,folds):
 pred=np.full(36,-1)
 for f in sorted(set(folds)):
  tr=np.flatnonzero(folds!=f);te=np.flatnonzero(folds==f);assert not set(groups[tr])&set(groups[te])
  assert set(Y[tr])==set(range(3))
  mu=a[tr].mean(0);z=norm(a[tr]-mu);c=norm(np.stack([z[Y[tr]==k].mean(0) for k in range(3)]))
  pred[te]=(norm(a[te]-mu)@c.T).argmax(1)
 assert (pred>=0).all()
 q=collections.Counter((int(a),int(b)) for a,b in zip(Y,pred))
 return {'correct':int((pred==Y).sum()),'total':36,'classes':{k:{'correct':q[i,i],'total':12} for i,k in enumerate(classes)},'confusion':{classes[a]+'->'+classes[b]:v for (a,b),v in q.items()},'exactPairs':sum(bool(np.all(pred[v]==Y[v])) for v in pairs.values()),'exactGroups':sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in set(groups))}
result={}
for i,layer in enumerate(('block29','prefixNorm')):
 a=X[[by[r['id'],'direct'] for r in ref],i];b=X[[by[r['id'],'relation'] for r in ref],i]
 result[layer]={n:{'groupOut':cv(z,groups),'familyOut':cv(z,fam)} for n,z in [('direct',a),('relation',b),('dual',np.concatenate([norm(a),norm(b)],axis=1))]}
print(json.dumps({'status':'CPU_PREFIX_TRAIN_ONLY_DIAGNOSTIC_COMPLETE_NOT_QUALIFIED','rows':36,'views':72,'pairs':18,'groups':12,'results':result,'capture':r,'baseModelFitUpdates':0,'fullGPUCalls':0,'qualification':'NOT_QUALIFIED','limits':'CPU prefix30 LAST pooling, no vocabulary projection. PrefixNorm is not full-model final layer. Subset and shared templates, not prospective or independent. Dual view requires two forwards. No head promotion or GPU protocol fulfillment.'},indent=2))
