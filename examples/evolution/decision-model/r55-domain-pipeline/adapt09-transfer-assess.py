"""Frozen head and lightweight comparison. No fitting or threshold selection."""
import pathlib,json,hashlib,collections,csv,sys
import numpy as np
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
p=load(h/'adapt09-transfer-protocol.json')
for n,z in p['assessmentPins'].items():assert sha(h/n)==z,n
rec=load(d/'base/receipt.json');start=load(d/'base/start.json')
assert rec['status']=='PROSPECTIVE_CAPTURE_PASS' and rec['captureCalls']==216 and rec['resident'] and rec['final']['usedMiB']==0
assert start['protocolSHA256']==sha(h/'adapt09-transfer-protocol.json')
for n,z in rec['files'].items():assert sha(d/'base'/n)==z,n
for n,k in [('scorer','binarySHA256'),('render/manifest.txt','manifestSHA256'),('render/render-meta.json','renderMetaSHA256')]:assert sha(d/n)==start[k]
src=load(h/'adapt09-transfer-visible.json')['rows'];ref=load(h/'adapt09-transfer-reference.json')['rows'];meta=load(d/'render/render-meta.json')
sc=list(csv.DictReader((d/'base/scores.tsv').open(),delimiter='\t'))
assert len(src)==len(meta)==len(sc)==216 and len(ref)==108
assert [m['id'] for m in meta]==[r['id'] for r in src] and [r['row'] for r in sc]==[m['captureId'] for m in meta]
X=np.fromfile(d/'base/features.bin',dtype='<f4').reshape(216,2,2048).astype(float);assert np.isfinite(X).all()
by={(r['coordinate'],r['view']):i for i,r in enumerate(src)};assert len(by)==216
classes=['RELATED','UNRELATED','UNKNOWN'];Y=np.array([classes.index(r['relevance']) for r in ref]);assert np.bincount(Y).tolist()==[36]*3
pairs=collections.defaultdict(list);groups=collections.defaultdict(list)
for i,r in enumerate(ref):pairs[r['pair']].append(i);groups[r['group']].append(i)
assert len(pairs)==54 and len(groups)==18
def metric(pred,idx=None):
 if idx is None:idx=np.arange(len(Y))
 idx=np.asarray(idx,dtype=int);ok=set(i for i in idx if pred[i]==Y[i]);eligible=set(idx)
 return {'correct':len(ok),'total':len(idx),'classes':{k:{'correct':sum(i in ok and Y[i]==j for i in idx),'total':sum(int(Y[i]==j) for i in idx)} for j,k in enumerate(classes)},'exactPairs':sum(set(v)<=ok for v in pairs.values()),'eligiblePairs':sum(set(v)<=eligible for v in pairs.values()),'exactGroups':sum(set(v)<=ok for v in groups.values()),'eligibleGroups':sum(set(v)<=eligible for v in groups.values()),'mechanisms':{k:{'correct':sum(i in ok and ref[i]['mechanism']==k for i in idx),'total':sum(ref[i]['mechanism']==k for i in idx),'exactPairs':sum(set(v)<=ok for v in pairs.values() if ref[v[0]]['mechanism']==k)} for k in sorted({ref[i]['mechanism'] for i in idx})}}
def norm(x):return x/np.maximum(np.linalg.norm(x,axis=1,keepdims=True),1e-12)
w=load(h/'adapt09-transfer-heads.json');assert w['classes']==classes
result={};predictions={}
for i,layer in enumerate(('block29','final')):
 a=X[[by[r['id'],'direct'] for r in ref],i];b=X[[by[r['id'],'relation'] for r in ref],i]
 for arm,z in [('direct',a),('relation',b),('dual',np.concatenate([norm(a),norm(b)],axis=1))]:
  q=w['weights'][layer][arm];assert z.shape[1]==q['width']
  pred=(norm(z-np.array(q['center']))@np.array(q['centroids']).T).argmax(1)
  key=layer+'/'+arm;result[key]=metric(pred);predictions[key]=pred.tolist()
# Reuse numerical functions from frozen lightweight predictor, without running fit entrypoint.
import importlib.util
s=importlib.util.spec_from_file_location('binding',h/'adapt09-context-binding.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
ns={'__file__':str(h/'adapt09-interaction-frozen.py')};code=(h/'adapt09-interaction-frozen.py').read_text();assert code.count("if sys.argv[1]=='fit':")==1
exec(compile(code.split("if sys.argv[1]=='fit':")[0],str(h/'adapt09-interaction-frozen.py'),'exec'),ns)
lw=load(h/'adapt09-interaction-heads.json');xs=[json.loads(src[by[r['id'],'direct']]['request']['messages'][1]['content']) for r in ref]
canon=[m.canonicalize(x) for x in xs];valid=np.array([i for i,(x,_) in enumerate(canon) if x is not None]);assert len(valid)==72 and all(ref[i]['expectedRoute']=='NORMALIZE' for i in valid)
assert all(ref[i]['expectedRoute']=='DELEGATE' for i,(x,_) in enumerate(canon) if x is None)
def light(xs):
 a,_=ns['features'](xs,lw['vocab']);b=[np.array(x) for x in lw['trainFeatures']]
 return {n:(k@np.array(lw['alpha'][n])).argmax(1) for n,k in zip(ns['arms'],ns['kernels'](a,b))}
raw=light(xs);normalized=light([x if x is not None else xs[i] for i,(x,_) in enumerate(canon)])
comparison={}
for n in raw:
 comparison[n]={'rawAll':metric(raw[n]),'rawMatched':metric(raw[n],valid),'normalizedMatched':metric(normalized[n],valid),'fullModelMatched':{k:metric(np.array(v),valid) for k,v in predictions.items()}}
o={'status':'ACTUAL_FROZEN_PROSPECTIVE_BOUNDARY_COMPLETE_NOT_QUALIFIED','capture':rec,'rows':108,'views':216,'groups':18,'fullModel':result,'lightweight':comparison,'adapterNormalized':len(valid),'adapterDelegated':108-len(valid),'predictions':predictions,'rawLightPredictions':{k:v.tolist() for k,v in raw.items()},'normalizedLightPredictions':{k:[int(v[i]) if i in valid else None for i in range(108)] for k,v in normalized.items()},'fitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Author-created new controls, same claim families. Frozen full model sees whole context; raw lightweight omits question; explicit adapter consumes only supported mapping grammar. Matched subset is same rows, not identical representation or general context access. Delegation is not semantic correctness. No independent qualification or threshold selection.'}
print(json.dumps(o,indent=2))
