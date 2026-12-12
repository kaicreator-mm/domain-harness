"""Fixed train-only interaction controls. No model, trusted fixtures or prospective labels."""
import pathlib,json,hashlib,collections,unicodedata,re
import numpy as np
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
classes=['RELATED','UNRELATED','UNKNOWN']
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def counts(s):
 s=unicodedata.normalize('NFKC',s).casefold()
 return collections.Counter(s)
def role_features(x):
 # Literal identifier occurrences only, derived from visible request IDs. Not an entity resolver.
 text=unicodedata.normalize('NFKC',x['span']['text'])
 ids=[r['id'] for r in x['task']['requests']];target=x['claim']['id']
 assert len(ids)==len(set(ids))==2 and target in ids
 c={k:len(re.findall(r'(?<![A-Za-z0-9_])'+re.escape(k)+r'(?![A-Za-z0-9_])',text)) for k in ids}
 a=c[target];b=sum(v for k,v in c.items() if k!=target)
 return [float(a>0),float(b>0),float(a==0 and b==0),float(a>0 and b>0),a/(1+a+b),b/(1+a+b)]
def run(stem):
 p=read(stem+'-protocol.json')
 assert sha(stem+'-visible.json')==p['pins'][stem+'-visible.json'] and sha(stem+'-reference.json')==p['referenceSHA256']
 src=read(stem+'-visible.json')['rows'];ref=read(stem+'-reference.json')['rows']
 by={r['coordinate']:json.loads(r['request']['messages'][1]['content']) for r in src if r['view']=='direct'}
 assert len(by)==len(ref)
 xs=[by[r['id']] for r in ref];Y=np.array([classes.index(r['relevance']) for r in ref]);assert len(set(np.bincount(Y)))==1
 groups=np.array([r['group'] for r in ref]);families=np.array([r['family'] for r in ref])
 pairs=collections.defaultdict(list)
 for i,r in enumerate(ref):pairs[r['pair']].append(i)
 assert len(set(groups))==12 and len(set(families))==3 and all(len(v)==2 for v in pairs.values())
 for v in pairs.values():
  a,b=[xs[i].copy() for i in v];assert a.pop('claim')!=b.pop('claim') and a==b
 S=[counts(x['span']['text']) for x in xs];C=[counts(json.dumps(x['claim'],ensure_ascii=False,sort_keys=True)) for x in xs]
 R=norm(np.array([role_features(x) for x in xs],dtype=float))
 def vec(a,tr):
  v=sorted(set().union(*(a[i].keys() for i in tr)))
  return norm(np.array([[r.get(k,0) for k in v] for r in a],dtype=float))
 def metric(pred):
  return {'correct':int((pred==Y).sum()),'total':len(Y),'classes':{k:int(((pred==i)&(Y==i)).sum()) for i,k in enumerate(classes)},'exactPairs':sum(bool(np.all(pred[v]==Y[v])) for v in pairs.values()),'exactGroups':sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in set(groups)),'mechanisms':{k:{'correct':sum(bool(pred[i]==Y[i]) for i,r in enumerate(ref) if r['mechanism']==k),'total':sum(r['mechanism']==k for r in ref),'exactPairs':sum(bool(np.all(pred[v]==Y[v])) for v in pairs.values() if ref[v[0]]['mechanism']==k)} for k in sorted({r['mechanism'] for r in ref})}}
 def cv(folds):
  arms=['additive','crossKernel','literalRole','crossAndRole'];pred={a:np.full(len(Y),-1) for a in arms}
  for f in sorted(set(folds)):
   tr=np.flatnonzero(folds!=f);te=np.flatnonzero(folds==f);assert not set(groups[tr])&set(groups[te]) and set(Y[tr])==set(range(3))
   s=vec(S,tr);c=vec(C,tr);ks=s@s.T;kc=c@c.T;kr=R@R.T
   kernels=[(ks+kc)/2,(ks+kc+ks*kc)/3,kr,(ks+kc+ks*kc+kr)/4]
   # Fixed regularization, balanced class influence within each fold. No search.
   y=np.eye(3)[Y[tr]];w=(len(tr)/(3*np.bincount(Y[tr])[Y[tr]]))
   for a,k in zip(arms,kernels):
    assert np.isfinite(k).all()
    alpha=np.linalg.solve(k[np.ix_(tr,tr)]+np.diag(.1/w),y)
    pred[a][te]=(k[np.ix_(te,tr)]@alpha).argmax(1)
  assert all((v>=0).all() for v in pred.values())
  return {a:metric(v) for a,v in pred.items()}
 return {'rows':len(ref),'visibleSHA256':sha(stem+'-visible.json'),'referenceSHA256':sha(stem+'-reference.json'),'groupOut':cv(groups),'familyOut':cv(families)}
print(json.dumps({'schema':'dh-r55-adapt09-interaction-control/v1','status':'TRAIN_ONLY_INTERACTION_CONTROL_COMPLETE','recipe':'fixed kernel ridge lambda .1, class balanced, fold-local character vocabulary, additive/product kernel and literal visible-ID overlap; no fitted hyperparameters','full':run('adapt09-tristate'),'cpuSubset':run('adapt09-cpu'),'modelCalls':0,'qualification':'NOT_QUALIFIED','limits':'Synthetic training-pool controls. Literal ID matches are not authenticated bindings; role features miss aliases/coreference/proposition semantics. No prospective data or production deployment.'},indent=2))
