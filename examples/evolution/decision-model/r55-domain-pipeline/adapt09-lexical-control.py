"""Train-only lexical controls, frozen folds, no model calls or scored panel access."""
import pathlib,json,hashlib,collections,sys,unicodedata
import numpy as np
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
classes=['RELATED','UNRELATED','UNKNOWN']
def chars(text):
 t=unicodedata.normalize('NFKC',text).casefold()
 return collections.Counter(t)
def norm(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
def run(stem):
 src=read(stem+'-visible.json')['rows'];ref=read(stem+'-reference.json')['rows']
 by={r['coordinate']:json.loads(r['request']['messages'][1]['content']) for r in src if r['view']=='direct'}
 assert len(by)==len(ref)
 Y=np.array([classes.index(r['relevance']) for r in ref]);groups=np.array([r['group'] for r in ref]);fam=np.array([r['family'] for r in ref])
 pairs=collections.defaultdict(list)
 for i,r in enumerate(ref):pairs[r['pair']].append(i)
 assert all(len(v)==2 for v in pairs.values()) and len(set(groups))==12 and len(set(fam))==3
 for ids in pairs.values():
  a,b=[by[ref[i]['id']].copy() for i in ids]
  assert a.pop('claim')!=b.pop('claim') and a==b
 assert len(set(np.bincount(Y)))==1
 def metric(pred):
  c=collections.Counter((int(a),int(b)) for a,b in zip(Y,pred))
  return {'correct':int((Y==pred).sum()),'total':len(Y),'classes':{k:{'correct':c[i,i],'total':int((Y==i).sum())} for i,k in enumerate(classes)},'exactPairs':sum(bool(np.all(pred[v]==Y[v])) for v in pairs.values()),'exactGroups':sum(bool(np.all(pred[groups==g]==Y[groups==g])) for g in set(groups)),'mechanisms':{k:{'correct':sum(bool(pred[i]==Y[i]) for i,r in enumerate(ref) if r['mechanism']==k),'total':sum(r['mechanism']==k for r in ref),'exactPairs':sum(bool(np.all(pred[v]==Y[v])) for v in pairs.values() if ref[v[0]]['mechanism']==k)} for k in sorted({r['mechanism'] for r in ref})}}
 def get(x,mode):
  span=x['span']['text'];claim=json.dumps(x['claim'],ensure_ascii=False,sort_keys=True,separators=(',',':'))
  if mode=='span':return chars(span)
  if mode=='claim':return chars(claim)
  # Namespaced blocks avoid accidental feature collisions; no gold identity or binding facts.
  return collections.Counter({('span',k):v for k,v in chars(span).items()})+collections.Counter({('claim',k):v for k,v in chars(claim).items()})
 def cv(mode,folds):
  a=[get(by[r['id']],mode) for r in ref];pred=np.full(len(Y),-1)
  for f in sorted(set(folds)):
   tr=np.flatnonzero(folds!=f);te=np.flatnonzero(folds==f);assert not set(groups[tr])&set(groups[te])
   vocab=sorted(set().union(*(a[i].keys() for i in tr)))
   def vec(ids):return np.array([[a[i].get(k,0) for k in vocab] for i in ids],dtype=float)
   x=vec(tr);mu=x.mean(0);z=norm(x-mu);assert set(Y[tr])==set(range(3))
   w=norm(np.stack([z[Y[tr]==k].mean(0) for k in range(3)]))
   pred[te]=(norm(vec(te)-mu)@w.T).argmax(1)
  assert (pred>=0).all()
  if mode=='span':assert all(pred[v[0]]==pred[v[1]] for v in pairs.values())
  return metric(pred)
 return {'rows':len(ref),'pairs':len(pairs),'visibleSHA256':sha(stem+'-visible.json'),'referenceSHA256':sha(stem+'-reference.json'),'spanOnlyPairCeiling':sum(len(set(Y[v]))==1 for v in pairs.values()),'spanOnlyRowCeiling':sum(max(collections.Counter(Y[v]).values()) for v in pairs.values()),'majorityBaseline':metric(np.zeros(len(Y),dtype=int)),'metrics':{m:{'groupOut':cv(m,groups),'familyOut':cv(m,fam)} for m in ('span','claim','spanClaim')}}
p=read('adapt09-tristate-protocol.json');q=read('adapt09-cpu-protocol.json')
assert sha('adapt09-tristate-visible.json')==p['pins']['adapt09-tristate-visible.json'] and sha('adapt09-tristate-reference.json')==p['referenceSHA256']
assert sha('adapt09-cpu-visible.json')==q['pins']['adapt09-cpu-visible.json'] and sha('adapt09-cpu-reference.json')==q['referenceSHA256']
print(json.dumps({'schema':'dh-r55-adapt09-lexical-control/v1','status':'TRAIN_ONLY_LEXICAL_CONTROL_COMPLETE','full':run('adapt09-tristate'),'cpuSubset':run('adapt09-cpu'),'modelCalls':0,'qualification':'NOT_QUALIFIED','limits':'Fixed character-unigram centered cosine centroid on fold-local vocabulary; synthetic author templates and training-only folds. Not a strong semantic baseline, no GPU replacement or independent evaluation.'},indent=2))
