"""Fixed fold-local flat vs conditional probes, new training controls only."""
import pathlib,json,hashlib,collections,csv,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
p=load(h/'adapt10-factor-protocol.json')
for n,z in p['assessmentPins'].items():assert sha(h/n)==z,n
rec=load(d/'base/receipt.json');start=load(d/'base/start.json')
assert rec['status']=='FACTOR_TRAIN_CAPTURE_PASS' and rec['captureCalls']==216 and rec['resident'] and rec['final']['usedMiB']==0
assert start['protocolSHA256']==sha(h/'adapt10-factor-protocol.json')
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
for n,k in [('scorer','binarySHA256'),('render/manifest.txt','manifestSHA256'),('render/render-meta.json','renderMetaSHA256')]:assert sha(d/n)==start[k]
src=load(h/'adapt10-factor-visible.json')['rows'];ref=load(h/'adapt10-factor-reference.json')['rows'];meta=load(d/'render/render-meta.json')
sc=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'))
assert len(src)==len(meta)==len(sc)==len(ref)==216
assert [r['id'] for r in ref]==[m['id'] for m in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[m['captureId'] for m in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(216,2,2048).astype(float);assert np.isfinite(X).all()
classes=['RELATED','UNRELATED','UNKNOWN'];Y=np.array([classes.index(r['relevance']) for r in ref]);P=np.array([int(r['proposition']=='MATCH') for r in ref]);B=np.array([classes.index(r['binding']) if r['binding'] else -1 for r in ref])
assert np.bincount(Y).tolist()==[27,171,18] and P.sum()==54 and np.all((B>=0)==(P==1))
groups=np.array([r['group'] for r in ref]);families=np.array([r['sourceFamily'] for r in ref]);spans=np.array([r['sourceSpan'] for r in ref])
assert len(set(groups))==12 and len(set(spans))==36 and len(set(families))==3
assert all(sum(spans==s)==6 for s in set(spans))
def norm(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
def fit(x,y,k):
 assert set(y)==set(range(k))
 mu=x.mean(0);z=norm(x-mu);c=norm(np.stack([z[y==j].mean(0) for j in range(k)]))
 return mu,c
def predict(x,param):
 mu,c=param;return (norm(x-mu)@c.T).argmax(1)
def metric(pred,idx):
 idx=np.asarray(idx,dtype=int);ok=pred[idx]==Y[idx]
 return {'correct':int(ok.sum()),'total':len(idx),'macroRecall':float(np.mean([np.mean(pred[idx][Y[idx]==j]==j) for j in range(3)])),'classes':{k:{'correct':int(np.sum((Y[idx]==j)&ok)),'total':int(np.sum(Y[idx]==j))} for j,k in enumerate(classes)},'exactSpans':sum(bool(np.all(pred[spans==s]==Y[spans==s])) for s in set(spans)),'exactGroups':sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in set(groups))}
def cv(x,fold):
 flat=np.full(216,-1);pro=np.full(216,-1);bind=np.full(216,-1)
 for f in sorted(set(fold)):
  tr=np.flatnonzero(fold!=f);te=np.flatnonzero(fold==f)
  assert not set(spans[tr])&set(spans[te]) and not set(groups[tr])&set(groups[te])
  flat[te]=predict(x[te],fit(x[tr],Y[tr],3));pro[te]=predict(x[te],fit(x[tr],P[tr],2))
  t=tr[P[tr]==1];bind[te]=predict(x[te],fit(x[t],B[t],3))
 assert all(np.all(v>=0) for v in (flat,pro,bind))
 fact=np.where(pro==1,bind,1);oracle=np.where(P==1,bind,1);oracleB=np.where(pro==1,np.where(P==1,B,1),1)
 return {'flat':metric(flat,np.arange(216)),'factor':metric(fact,np.arange(216)),'oraclePropositionDiagnostic':metric(oracle,np.arange(216)),'oracleBindingDiagnostic':metric(oracleB,np.arange(216)),'proposition':{'correct':int((pro==P).sum()),'matchRecall':float(np.mean(pro[P==1]==1)),'otherRecall':float(np.mean(pro[P==0]==0))},'bindingOnTrueMatch':{'correct':int(np.sum(bind[P==1]==B[P==1])),'total':54},'predictions':{'flat':flat.tolist(),'proposition':pro.tolist(),'binding':bind.tolist(),'factor':fact.tolist()}}
result={};heads={}
for i,layer in enumerate(('block29','final')):
 x=X[:,i];result[layer]={n:cv(x,f) for n,f in [('groupOut',groups),('sourceFamilyOut',families)]}
 heads[layer]={}
 for n,xx,yy,k in [('flat',x,Y,3),('proposition',x,P,2),('binding',x[P==1],B[P==1],3)]:
  mu,c=fit(xx,yy,k);heads[layer][n]={'center':mu.tolist(),'centroids':c.tolist(),'classes':k}
assert not out.exists();out.mkdir()
(out/'heads.json').write_text(json.dumps({'schema':'dh-r55-adapt10-factor-heads/v1','weights':heads,'protocolSHA256':sha(h/'adapt10-factor-protocol.json'),'featureSHA256':sha(d/'base/features.bin'),'qualification':'NOT_QUALIFIED'},separators=(',',':'))+'\n')
o={'status':'ACTUAL_FACTOR_TRAIN_ONLY_COMPLETE_NOT_QUALIFIED','capture':rec,'coordinates':216,'spans':36,'groups':12,'results':result,'headSHA256':sha(out/'heads.json'),'headFits':6,'baseFitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Author synthetic training controls; 171/216 unrelated majority. Source-family-out excludes source family examples but not claim family identities. Oracle diagnostics not deployable. Same known three claim families; no independent calibration or transfer.'}
(out/'result.json').write_text(json.dumps(o,indent=2)+'\n');print(json.dumps(o))
