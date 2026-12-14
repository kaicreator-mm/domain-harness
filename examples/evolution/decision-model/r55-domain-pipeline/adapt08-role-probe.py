"""Fixed train-only relevance readout: same-span claim swaps, no scored-panel inputs."""
import pathlib,json,hashlib,csv,collections,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1]);old=pathlib.Path(sys.argv[2])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt08-role-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
assert sha(h/'adapt08-role-reference.json')==p['referenceSHA256']
assert sha(h/'adapt08-shared-reference.json')==p['oldReferenceSHA256']
assert sha(old)==p['oldFeatureSHA256']
src=read(h/'adapt08-role-visible.json')['rows'];ref=read(h/'adapt08-role-reference.json')['rows']
assert len(src)==len(ref)==96 and [r['id'] for r in src]==[r['id'] for r in ref]
rec=read(d/'base/receipt.json');start=read(d/'base/start.json')
assert rec['status']=='TRAIN_CAPTURE_PASS' and rec['trainCaptureCalls']==96 and rec['final']['usedMiB']==0
assert rec['baseAfter']==p['modelSHA256'] and start['protocolSHA256']==sha(h/'adapt08-role-protocol.json') and start['adapterSHA256'] is None
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
assert start['binarySHA256']==sha(d/'scorer') and start['manifestSHA256']==sha(d/'manifest.txt') and start['renderMetaSHA256']==sha(d/'render-meta.json')
meta=read(d/'render-meta.json');sc=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'))
assert len(meta)==len(sc)==96 and [r['id'] for r in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[r['captureId'] for r in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(96,2,2048).astype(np.float64)
A=np.fromfile(old,dtype='<f4').reshape(192,2,2048).astype(np.float64)
assert np.isfinite(X).all() and np.isfinite(A).all()
Y=np.array([r['relevance']=='RELATED' for r in ref]);B=np.array([r['relevance']=='RELATED' for r in read(h/'adapt08-shared-reference.json')['rows']])
assert Y.sum()==48 and B.sum()==96
groups=np.array([r['group'] for r in ref]);families=np.array([r['claimFamily'] for r in ref]);assert len(set(groups))==12 and len(set(families))==3
pairs=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[(r['group'],r['language'],r['spanRole'])].append(i)
assert len(pairs)==48
for ids in pairs.values():
 assert len(ids)==2 and Y[ids].sum()==1
 a,b=[json.loads(src[i]['request']['messages'][1]['content']) for i in ids]
 assert a.pop('claim')!=b.pop('claim') and a==b
pairids=[(next(i for i in ids if Y[i]),next(i for i in ids if not Y[i])) for ids in pairs.values()]
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def fit(a,y):
 mu=a.mean(0);z=norm(a-mu)
 w=norm(np.stack([z[~y].mean(0),z[y].mean(0)]))
 return mu,w
def score(a,params):
 mu,w=params;z=norm(a-mu)@w.T
 return z[:,1]-z[:,0]
def metric(s):
 pred=s>0;both=sum(bool(pred[i] and not pred[j]) for i,j in pairids)
 ranked=sum(bool(s[i]>s[j]) for i,j in pairids)
 return {'correct':int((pred==Y).sum()),'total':96,'relatedCorrect':int((pred&Y).sum()),'unrelatedCorrect':int((~pred&~Y).sum()),'bothCorrectPairs':both,'rankedPairs':ranked,'pairs':48,'exactGroups':sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in sorted(set(groups)))}
def cv(x,a,folds,combine=False):
 s=np.full(96,np.nan)
 for k in sorted(set(folds)):
  tr=np.flatnonzero(folds!=k);te=np.flatnonzero(folds==k)
  assert not set(groups[tr])&set(groups[te])
  if combine:s[te]=score(x[te],fit(np.concatenate([a,x[tr]]),np.concatenate([B,Y[tr]])))
  else:s[te]=score(x[te],fit(x[tr],Y[tr]))
 assert np.isfinite(s).all()
 return metric(s)
out={}
for i,n in enumerate(('block29','final')):
 x=X[:,i];a=A[:,i]
 out[n]={'oldPoolOnly':metric(score(x,fit(a,B))),'newGroupOut':cv(x,a,groups),'newFamilyOut':cv(x,a,families),'combinedGroupOut':cv(x,a,groups,True)}
print(json.dumps({'schema':'dh-r55-adapt08-role-probe/v1','status':'ACTUAL_TRAIN_ONLY_ROLE_SWAP_PROBE_NOT_QUALIFIED','protocolSHA256':sha(h/'adapt08-role-protocol.json'),'rows':96,'groups':12,'claimFamilies':3,'sameSpanPairs':48,'spanOnlyCeiling':48,'spanOnlyBothCorrectCeiling':0,'claimOnlyCeiling':48,'results':out,'capture':rec,'baseModelFitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Old pool is training only, not scored panel. New grouped folds share author templates; only newFamilyOut excludes entire claim family from its fit. Combined folds include old same-family training rows. Ranked pairs use both scores only as a diagnostic, not deployment. No head selection or independent generalization.'},indent=2))
