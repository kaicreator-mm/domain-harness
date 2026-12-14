"""Post-hoc frozen score replay, fixed previously reported gaps. Never calibrate or fit."""
import pathlib,json,hashlib,collections,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent
def read(n):return json.loads((h/n).read_bytes())
def sha(n):return hashlib.sha256((h/n).read_bytes()).hexdigest()
p=read('adapt09-interaction-prospective-protocol.json')
for n,z in p['pins'].items():assert sha(n)==z,n
previous=read('adapt09-selective-receipt.json')
assert previous['resultSHA256']==sha('adapt09-selective-result.json')
thresholds=previous['thresholds'];assert thresholds==[0,.05,.1,.2,.4,.6]
# Reuse unchanged frozen feature and kernel functions, not fit entry point.
src=(h/'adapt09-interaction-frozen.py').read_text()
assert src.count("if sys.argv[1]=='fit':")==1
exec(compile(src.split("if sys.argv[1]=='fit':")[0],str(h/'adapt09-interaction-frozen.py'),'exec'),globals())
w=read('adapt09-interaction-heads.json')
rows=read('adapt09-interaction-visible.json')['rows'];ref=read('adapt09-interaction-reference.json')['rows']
pred=read('adapt09-interaction-predictions.json')
assert pred['weightSHA256']==sha('adapt09-interaction-heads.json') and pred['visibleSHA256']==sha('adapt09-interaction-visible.json')
assert len(rows)==len(ref)==len(pred['rows'])==120
assert [r['id'] for r in rows]==[r['id'] for r in ref]==[r['id'] for r in pred['rows']]
a,_=features([json.loads(r['request']['messages'][1]['content']) for r in rows],w['vocab']);b=[np.array(x) for x in w['trainFeatures']]
scores={n:k@np.array(w['alpha'][n]) for n,k in zip(arms,kernels(a,b))}
Y=np.array([classes.index(r['relevance']) for r in ref])
pairs=collections.defaultdict(list);groups=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i);groups[r['group']].append(i)
assert len(pairs)==60 and len(groups)==15
out={}
for n,s in scores.items():
 assert np.isfinite(s).all()
 labels=s.argmax(1);assert [classes[i] for i in labels]==[r['predictions'][n] for r in pred['rows']]
 z=np.sort(s,axis=1);margin=z[:,-1]-z[:,-2];ok=labels==Y;curves=[]
 for t in thresholds:
  keep=margin>=t;accepted=int(keep.sum());wrong=int((keep&~ok).sum())
  def subset(idx):
   return {'total':int(idx.sum()),'accepted':int((keep&idx).sum()),'wrongAccepted':int((keep&~ok&idx).sum())}
  curves.append({'margin':t,'accepted':accepted,'wrongAccepted':wrong,'coverage':accepted/120,'selectiveError':wrong/accepted if accepted else None,'acceptedPairs':sum(bool(keep[v].all()) for v in pairs.values()),'correctAcceptedPairs':sum(bool((keep[v]&ok[v]).all()) for v in pairs.values()),'acceptedGroups':sum(bool(keep[v].all()) for v in groups.values()),'correctAcceptedGroups':sum(bool((keep[v]&ok[v]).all()) for v in groups.values()),'classes':{k:subset(Y==i) for i,k in enumerate(classes)},'mechanisms':{k:subset(np.array([r['mechanism']==k for r in ref])) for k in sorted({r['mechanism'] for r in ref})}})
 out[n]={'priorPredictionsReproduced':True,'curves':curves,'scoreRows':[{'id':r['id'],'scores':s[i].tolist(),'margin':float(margin[i])} for i,r in enumerate(rows)]}
print(json.dumps({'schema':'dh-r55-adapt09-selective-transfer/v1','status':'POST_HOC_FROZEN_TRANSFER_RISK_DIAGNOSTIC_COMPLETE','rows':120,'thresholds':thresholds,'weightSHA256':sha('adapt09-interaction-heads.json'),'priorPredictionSHA256':sha('adapt09-interaction-predictions.json'),'results':out,'fitUpdates':0,'llmCalls':0,'thresholdSelected':False,'qualification':'NOT_QUALIFIED','limits':'Previously scored author panel, diagnostic only. No independent calibration, threshold selection or new prospective evaluation. Raw score gap is not probability.'},indent=2))
