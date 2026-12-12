"""Fixed class-balanced kernel ridge vs original centroid controls, train-only."""
import pathlib,json,hashlib,collections,sys,importlib.util,re,unicodedata
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1]);out=pathlib.Path(sys.argv[2])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
p=load(h/'adapt10-balanced-protocol.json')
for n,z in p['pins'].items():assert sha(h/n)==z,n
prior=load(h/'adapt10-factor-result.json')
rec=load(d/'base/receipt.json');assert rec==prior['capture'] and rec['status']=='FACTOR_TRAIN_CAPTURE_PASS'
assert sha(d/'base/features.bin')==rec['files']['features.bin']==p['featureSHA256']
src=load(h/'adapt10-factor-visible.json')['rows'];ref=load(h/'adapt10-factor-reference.json')['rows'];meta=load(d/'render/render-meta.json')
assert len(src)==len(ref)==len(meta)==216 and [r['id'] for r in src]==[r['id'] for r in ref]==[r['id'] for r in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(216,2,2048).astype(float);assert np.isfinite(X).all()
classes=['RELATED','UNRELATED','UNKNOWN'];Y=np.array([classes.index(r['relevance']) for r in ref]);P=np.array([int(r['proposition']=='MATCH') for r in ref]);B=np.array([classes.index(r['binding']) if r['binding'] else -1 for r in ref])
assert np.bincount(Y).tolist()==[27,171,18] and P.sum()==54 and np.all((B>=0)==(P==1))
groups=np.array([r['group'] for r in ref]);families=np.array([r['sourceFamily'] for r in ref]);spans=np.array([r['sourceSpan'] for r in ref])
assert len(set(groups))==12 and len(set(spans))==36 and len(set(families))==3
xs=[json.loads(r['request']['messages'][1]['content']) for r in src]
s=importlib.util.spec_from_file_location('binding',h/'adapt09-context-binding.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
canon=[m.canonicalize(x) for x in xs];routes=[r for _,r in canon]
assert sum(x is not None for x,_ in canon)==162
def norm(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
def counts(s):return collections.Counter(unicodedata.normalize('NFKC',s).casefold())
def role(x):
 text=unicodedata.normalize('NFKC',x['span']['text']);ids=[r['id'] for r in x['task']['requests']];target=x['claim']['id'];assert set(ids)=={'A','B'} and target in ids
 c={k:len(re.findall(r'(?<![A-Za-z0-9_])'+re.escape(k)+r'(?![A-Za-z0-9_])',text)) for k in ids};a=c[target];b=sum(v for k,v in c.items() if k!=target)
 return [a>0,b>0,a==0 and b==0,a>0 and b>0,a/(1+a+b),b/(1+a+b)]
def blocks(arm,tr):
 if arm in ('block29','final'):
  x=X[:,0 if arm=='block29' else 1];return [norm(x-x[tr].mean(0))],{'center':x[tr].mean(0).tolist()}
 data=xs if arm=='lightRaw' else [x if x is not None else xs[i] for i,(x,_) in enumerate(canon)]
 S=[counts(x['span']['text']) for x in data];C=[counts(json.dumps(x['claim'],ensure_ascii=False,sort_keys=True)) for x in data]
 voc=[sorted(set().union(*(v[i].keys() for i in tr))) for v in (S,C)]
 def vec(a,v):return norm(np.array([[r.get(k,0) for k in v] for r in a],dtype=float))
 R=[role(x)+([float(canon[i][0] is not None)] if arm=='lightContext' else []) for i,x in enumerate(data)]
 return [vec(S,voc[0]),vec(C,voc[1]),norm(np.array(R,dtype=float))],{'vocab':voc}
def kernel(a,b):
 k=[x@y.T for x,y in zip(a,b)]
 if len(k)==1:return k[0]
 s,c,r=k;return (s+c+s*c+r)/4
def fit(k,tr,y,n):
 assert set(y[tr])==set(range(n))
 w=len(tr)/(n*np.bincount(y[tr])[y[tr]])
 return np.linalg.solve(k[np.ix_(tr,tr)]+np.diag(.1/w),np.eye(n)[y[tr]])
def metric(pred):
 ok=pred==Y
 return {'correct':int(ok.sum()),'total':216,'macroRecall':float(np.mean([np.mean(pred[Y==j]==j) for j in range(3)])),'classes':{k:{'correct':int(np.sum((Y==j)&ok)),'total':int(np.sum(Y==j))} for j,k in enumerate(classes)},'exactSpans':sum(bool(np.all(ok[spans==s])) for s in set(spans)),'exactGroups':sum(bool(np.all(ok[groups==g])) for g in set(groups))}
arms=('block29','final','lightRaw','lightContext')
tasks={'flat':(Y,3),'proposition':(P,2),'binding':(B,3)}
result={};weights={};metadata={}
for arm in arms:
 result[arm]={}
 for name,fold in [('groupOut',groups),('sourceFamilyOut',families)]:
  pred={n:np.full(216,-1) for n in tasks}
  for f in sorted(set(fold)):
   tr=np.flatnonzero(fold!=f);te=np.flatnonzero(fold==f)
   assert not set(spans[tr])&set(spans[te]) and not set(groups[tr])&set(groups[te])
   # For binding, learn the feature vocabulary/center only from true-match training rows.
   for n,(y,k) in tasks.items():
    t=tr[P[tr]==1] if n=='binding' else tr
    a,_=blocks(arm,t);K=kernel(a,a)
    pred[n][te]=(K[np.ix_(te,t)]@fit(K,t,y,k)).argmax(1)
  assert all(np.all(v>=0) for v in pred.values())
  fact=np.where(pred['proposition']==1,pred['binding'],1)
  result[arm][name]={'flat':metric(pred['flat']),'factor':metric(fact),'proposition':{'correct':int((pred['proposition']==P).sum()),'matchRecall':float(np.mean(pred['proposition'][P==1]==1)),'otherRecall':float(np.mean(pred['proposition'][P==0]==0))},'bindingOnTrueMatch':{'correct':int(np.sum(pred['binding'][P==1]==B[P==1])),'total':54},'predictions':{**{k:v.tolist() for k,v in pred.items()},'factor':fact.tolist()}}
 metadata[arm]={}
 for n,(y,k) in tasks.items():
  t=np.flatnonzero(P==1) if n=='binding' else np.arange(216);a,info=blocks(arm,t);K=kernel(a,a);alpha=fit(K,t,y,k);key=arm+'_'+n
  for i,x in enumerate(a):weights[key+'_support'+str(i)]=x[t]
  weights[key+'_alpha']=alpha
  metadata[arm][n]={**info,'blocks':len(a),'supportRows':len(t),'classCount':k,'supportIds':[ref[i]['id'] for i in t]}
assert not out.exists();out.mkdir()
np.savez_compressed(out/'heads.npz',**weights)
with np.load(out/'heads.npz',allow_pickle=False) as saved:
 assert set(saved.files)==set(weights) and all(np.array_equal(saved[k],v) for k,v in weights.items())
(out/'heads-meta.json').write_text(json.dumps({'schema':'dh-r55-adapt10-balanced-heads/v1','recipe':'fixed class balanced ridge lambda .1; GPU centered cosine; light char span/claim/product/role; context adapter and explicit route bit','weightsSHA256':sha(out/'heads.npz'),'arms':metadata,'qualification':'NOT_QUALIFIED'},separators=(',',':'))+'\n')
o={'status':'ACTUAL_BALANCED_TRAIN_ONLY_CONTROL_COMPLETE_NOT_QUALIFIED','coordinates':216,'groups':12,'sourceSpans':36,'featureSHA256':p['featureSHA256'],'headFits':12,'weightsSHA256':sha(out/'heads.npz'),'metadataSHA256':sha(out/'heads-meta.json'),'exactWeightReload':True,'gpuCaptureCalls':0,'baseFitUpdates':0,'routeCounts':dict(collections.Counter(routes)),'majority':metric(np.ones(216,dtype=int)),'results':result,'qualification':'NOT_QUALIFIED','limits':'Same author training pool, post-hoc recipe motivated by prior train results, no calibration or prospective scoring. Class balancing uses training fold only; conditional binding trained only on matching propositions. Context mapping advisory, not trusted facts. Source-family-out retains claim identities. No winner or product admission.'}
(out/'result.json').write_text(json.dumps(o,indent=2)+'\n')
