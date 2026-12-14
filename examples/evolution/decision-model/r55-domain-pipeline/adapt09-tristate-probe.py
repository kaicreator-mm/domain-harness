"""Pinned supervised centroid training. Fold-local fitting only until all probes finish."""
import pathlib,json,hashlib,csv,collections,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt09-tristate-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert sha(h/'adapt09-tristate-reference.json')==p['referenceSHA256']
src=read(h/'adapt09-tristate-visible.json')['rows'];ref=read(h/'adapt09-tristate-reference.json')['rows']
rec=read(d/'base/receipt.json');start=read(d/'base/start.json')
assert rec['status']=='TRAIN_CAPTURE_PASS' and rec['trainCaptureCalls']==216 and rec['final']['usedMiB']==0
assert rec['baseAfter']==p['modelSHA256'] and start['protocolSHA256']==sha(h/'adapt09-tristate-protocol.json') and start['adapterSHA256'] is None
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
for n,k in [('scorer','binarySHA256'),('manifest.txt','manifestSHA256'),('render-meta.json','renderMetaSHA256')]:assert sha(d/n)==start[k]
meta=read(d/'render-meta.json');sc=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'))
assert len(src)==len(meta)==len(sc)==216 and len(ref)==108
assert [m['id'] for m in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[m['captureId'] for m in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(216,2,2048).astype(float);assert np.isfinite(X).all()
by={(r['coordinate'],r['view']):i for i,r in enumerate(src)};assert len(by)==216
classes=['RELATED','UNRELATED','UNKNOWN'];Y=np.array([classes.index(r['relevance']) for r in ref]);assert np.bincount(Y).tolist()==[36,36,36]
groups=np.array([r['group'] for r in ref]);families=np.array([r['family'] for r in ref]);pairs=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i)
assert len(pairs)==54 and len(set(groups))==12 and len(set(families))==3
assert all(len(v)==2 for v in pairs.values())
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def fit(a,y):
 assert set(y)==set(range(3))
 mu=a.mean(0);z=norm(a-mu);c=norm(np.stack([z[y==k].mean(0) for k in range(3)]))
 assert np.isfinite(c).all();return mu,c
def predict(a,params):
 mu,c=params;return (norm(a-mu)@c.T).argmax(1)
def metrics(pred):
 z=collections.Counter((int(a),int(b)) for a,b in zip(Y,pred));assert len(pred)==108
 return {'correct':int((Y==pred).sum()),'total':108,'classes':{k:{'correct':z[i,i],'total':36} for i,k in enumerate(classes)},'confusion':{classes[a]+'->'+classes[b]:v for (a,b),v in z.items()},'exactPairs':sum(bool(np.all(pred[v]==Y[v])) for v in pairs.values()),'exactGroups':sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in set(groups))}
def cv(a,folds):
 pred=np.full(108,-1)
 for f in sorted(set(folds)):
  tr=np.flatnonzero(folds!=f);te=np.flatnonzero(folds==f);assert not set(groups[tr])&set(groups[te])
  pred[te]=predict(a[te],fit(a[tr],Y[tr]))
 assert (pred>=0).all();return metrics(pred)
result={};weights={}
for i,layer in enumerate(('block29','final')):
 a=X[[by[r['id'],'direct'] for r in ref],i];b=X[[by[r['id'],'relation'] for r in ref],i]
 result[layer]={};weights[layer]={}
 for name,z in [('direct',a),('relation',b),('dual',np.concatenate([norm(a),norm(b)],axis=1))]:
  result[layer][name]={'groupOut':cv(z,groups),'familyOut':cv(z,families)}
  mu,c=fit(z,Y);weights[layer][name]={'center':mu.tolist(),'centroids':c.tolist(),'width':z.shape[1]}
# All six heads saved, no architecture selection; new prospective panel must be constructed later.
assert not out.exists();out.mkdir()
w={'schema':'dh-r55-adapt09-tristate-heads/v1','classes':classes,'protocolSHA256':sha(h/'adapt09-tristate-protocol.json'),'featureSHA256':sha(d/'base/features.bin'),'weights':weights,'qualification':'NOT_QUALIFIED'}
(out/'heads.json').write_text(json.dumps(w,separators=(',',':'))+'\n')
o={'status':'TRAIN_ONLY_PROBE_AND_HEAD_FREEZE_COMPLETE_NOT_QUALIFIED','capture':rec,'results':result,'headSHA256':sha(out/'heads.json'),'baseModelFitUpdates':0,'rows':108,'views':216,'limits':'Synthetic shared templates, train-only grouped diagnosis. Dual prompt features cost two forwards; not separately encoded claim/span. No deployment or independent transfer claim.'}
(out/'result.json').write_text(json.dumps(o,indent=2)+'\n');print(json.dumps(o))
