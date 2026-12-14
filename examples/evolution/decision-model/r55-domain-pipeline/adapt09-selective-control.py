"""Train-only selective-risk diagnostic; fixed margins, no calibration or threshold selection."""
import pathlib,json,hashlib,collections,unicodedata,re,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
classes=['RELATED','UNRELATED','UNKNOWN']
thresholds=[0,.05,.10,.20,.40,.60]
def norm(a):return a/np.maximum(np.linalg.norm(a,axis=1,keepdims=True),1e-12)
def counts(s):return collections.Counter(unicodedata.normalize('NFKC',s).casefold())
def role_features(x):
 text=unicodedata.normalize('NFKC',x['span']['text'])
 ids=[r['id'] for r in x['task']['requests']];target=x['claim']['id']
 assert len(ids)==len(set(ids))==2 and target in ids
 c={k:len(re.findall(r'(?<![A-Za-z0-9_])'+re.escape(k)+r'(?![A-Za-z0-9_])',text)) for k in ids}
 a=c[target];b=sum(v for k,v in c.items() if k!=target)
 return [float(a>0),float(b>0),float(a==0 and b==0),float(a>0 and b>0),a/(1+a+b),b/(1+a+b)]
p=read('adapt09-tristate-protocol.json')
assert sha('adapt09-tristate-visible.json')==p['pins']['adapt09-tristate-visible.json']
assert sha('adapt09-tristate-reference.json')==p['referenceSHA256']
src=read('adapt09-tristate-visible.json')['rows'];ref=read('adapt09-tristate-reference.json')['rows']
by={r['coordinate']:json.loads(r['request']['messages'][1]['content']) for r in src if r['view']=='direct'}
assert len(by)==len(ref)==108
xs=[by[r['id']] for r in ref];Y=np.array([classes.index(r['relevance']) for r in ref])
assert np.bincount(Y).tolist()==[36]*3
groups=np.array([r['group'] for r in ref]);families=np.array([r['family'] for r in ref])
pairs=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i)
assert len(pairs)==54 and all(len(v)==2 for v in pairs.values())
S=[counts(x['span']['text']) for x in xs];C=[counts(json.dumps(x['claim'],ensure_ascii=False,sort_keys=True)) for x in xs]
R=norm(np.array([role_features(x) for x in xs],dtype=float))
def vec(a,tr):
 v=sorted(set().union(*(a[i].keys() for i in tr)))
 return norm(np.array([[r.get(k,0) for k in v] for r in a],dtype=float))
def capture(folds):
 pred={k:np.full((108,3),np.nan) for k in ('additive','crossKernel','literalRole','crossAndRole')}
 for f in sorted(set(folds)):
  tr=np.flatnonzero(folds!=f);te=np.flatnonzero(folds==f)
  assert not set(groups[tr])&set(groups[te]) and set(Y[tr])==set(range(3))
  s=vec(S,tr);c=vec(C,tr);ks=s@s.T;kc=c@c.T;kr=R@R.T
  kernels=[(ks+kc)/2,(ks+kc+ks*kc)/3,kr,(ks+kc+ks*kc+kr)/4]
  y=np.eye(3)[Y[tr]];w=len(tr)/(3*np.bincount(Y[tr])[Y[tr]])
  for name,k in zip(pred,kernels):
   alpha=np.linalg.solve(k[np.ix_(tr,tr)]+np.diag(.1/w),y)
   pred[name][te]=k[np.ix_(te,tr)]@alpha
 assert all(np.isfinite(v).all() for v in pred.values());return pred
def measure(scores):
 pred=scores.argmax(1);ordered=np.sort(scores,axis=1);margin=ordered[:,-1]-ordered[:,-2]
 ok=pred==Y;curves=[]
 for t in thresholds:
  keep=margin>=t
  accepted=int(keep.sum());correct=int((keep&ok).sum())
  curves.append({'margin':t,'accepted':accepted,'deferred':108-accepted,'correctAccepted':correct,'wrongAccepted':accepted-correct,'selectiveError':(accepted-correct)/accepted if accepted else None,'coverage':accepted/108,'classes':{k:{'accepted':int((keep&(Y==i)).sum()),'correctAccepted':int((keep&ok&(Y==i)).sum()),'total':36} for i,k in enumerate(classes)},'acceptedPairs':sum(bool(keep[v].all()) for v in pairs.values()),'correctAcceptedPairs':sum(bool((keep[v]&ok[v]).all()) for v in pairs.values()),'acceptedGroups':sum(bool(keep[groups==g].all()) for g in set(groups)),'correctAcceptedGroups':sum(bool((keep[groups==g]&ok[groups==g]).all()) for g in set(groups))})
 return {'correct':int(ok.sum()),'curves':curves,'scores':[{'id':r['id'],'prediction':classes[pred[i]],'margin':float(margin[i]),'scores':scores[i].tolist()} for i,r in enumerate(ref)]}
results={f:{k:measure(v) for k,v in capture(a).items()} for f,a in [('groupOut',groups),('familyOut',families)]}
old=read('adapt09-interaction-result.json')['full']
for f,arms in results.items():
 for k,v in arms.items():assert v['correct']==old[f][k]['correct']
print(json.dumps({'schema':'dh-r55-adapt09-selective-control/v1','status':'ACTUAL_TRAIN_ONLY_SELECTIVE_RISK_DIAGNOSTIC','rows':108,'thresholds':thresholds,'results':results,'priorArgmaxCountsReproduced':True,'modelCalls':0,'qualification':'NOT_QUALIFIED','limits':'Fixed raw score-gap thresholds are not calibrated probabilities. Deferral is distinct from semantic UNKNOWN. No threshold selected, no independent Cal or prospective data, no deployment; shared templates.'},indent=2))
