"""Fixed lightweight/context adapter evaluation on fresh panel; no fit."""
import pathlib,json,hashlib,sys,collections
h=pathlib.Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p):return json.loads(p.read_bytes())
p=load(h/'adapt09-transfer-protocol.json')
for n in ('adapt09-transfer-visible.json','adapt09-interaction-heads.json','adapt09-interaction-frozen.py','adapt09-context-binding.py'):
 assert sha(h/n)==p['assessmentPins'][n],n
rows=[r for r in load(h/'adapt09-transfer-visible.json')['rows'] if r['view']=='direct'];assert len(rows)==108
if sys.argv[1]=='predict':
 import numpy as np,importlib.util
 assert not (h/'adapt09-transfer-reference.json').exists()
 s=importlib.util.spec_from_file_location('binding',h/'adapt09-context-binding.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 ns={'__file__':str(h/'adapt09-interaction-frozen.py')};code=(h/'adapt09-interaction-frozen.py').read_text();assert code.count("if sys.argv[1]=='fit':")==1
 exec(compile(code.split("if sys.argv[1]=='fit':")[0],str(h/'adapt09-interaction-frozen.py'),'exec'),ns)
 w=load(h/'adapt09-interaction-heads.json');xs=[json.loads(r['request']['messages'][1]['content']) for r in rows];canon=[m.canonicalize(x) for x in xs]
 def predict(xs):
  a,_=ns['features'](xs,w['vocab']);b=[np.array(x) for x in w['trainFeatures']]
  score={n:k@np.array(w['alpha'][n]) for n,k in zip(ns['arms'],ns['kernels'](a,b))}
  assert all(np.isfinite(v).all() for v in score.values())
  return {n:[w['classes'][i] for i in v.argmax(1)] for n,v in score.items()}
 raw=predict(xs);norm=predict([x if x is not None else xs[i] for i,(x,_) in enumerate(canon)])
 out={'protocolSHA256':sha(h/'adapt09-transfer-protocol.json'),'visibleSHA256':sha(h/'adapt09-transfer-visible.json'),'weightSHA256':sha(h/'adapt09-interaction-heads.json'),'rows':[{'id':r['coordinate'],'route':reason,'raw':{n:v[i] for n,v in raw.items()},'normalized':{n:v[i] for n,v in norm.items()} if x is not None else None} for i,(r,(x,reason)) in enumerate(zip(rows,canon))]}
 path=pathlib.Path(sys.argv[2]);assert not path.exists();path.write_text(json.dumps(out,indent=2)+'\n')
elif sys.argv[1]=='assess':
 assert sha(h/'adapt09-transfer-reference.json')==p['assessmentPins']['adapt09-transfer-reference.json']
 pred=load(pathlib.Path(sys.argv[2]));ref=load(h/'adapt09-transfer-reference.json')['rows'];assert pred['protocolSHA256']==sha(h/'adapt09-transfer-protocol.json') and pred['visibleSHA256']==sha(h/'adapt09-transfer-visible.json') and pred['weightSHA256']==sha(h/'adapt09-interaction-heads.json')
 assert [r['id'] for r in ref]==[r['coordinate'] for r in rows]==[r['id'] for r in pred['rows']]
 assert len(ref)==108
 pairs=collections.defaultdict(list);groups=collections.defaultdict(list)
 for i,r in enumerate(ref):pairs[r['pair']].append(i);groups[r['group']].append(i)
 assert len(pairs)==54 and len(groups)==18
 valid=[i for i,r in enumerate(pred['rows']) if r['normalized'] is not None];assert len(valid)==72 and all((i in valid)==(r['expectedRoute']=='NORMALIZE') for i,r in enumerate(ref))
 def metric(arm,view,idx):
  ok={i for i in idx if pred['rows'][i][view][arm]==ref[i]['relevance']}
  eligible=set(idx)
  return {'correct':len(ok),'total':len(idx),'exactPairs':sum(set(v)<=ok for v in pairs.values()),'eligiblePairs':sum(set(v)<=eligible for v in pairs.values()),'exactGroups':sum(set(v)<=ok for v in groups.values()),'mechanisms':{k:{'correct':sum(i in ok and ref[i]['mechanism']==k for i in idx),'total':sum(ref[i]['mechanism']==k for i in idx)} for k in sorted({ref[i]['mechanism'] for i in idx})}}
 out={n:{'rawAll':metric(n,'raw',range(108)),'rawMatched':metric(n,'raw',valid),'normalizedMatched':metric(n,'normalized',valid)} for n in ('additive','crossKernel','literalRole','crossAndRole')}
 print(json.dumps({'status':'ACTUAL_FROZEN_LIGHTWEIGHT_CONTEXT_TRANSFER_COMPLETE_GPU_PENDING','rows':108,'normalized':72,'delegated':36,'routeFixtureCorrect':108,'results':out,'predictionSHA256':sha(pathlib.Path(sys.argv[2])),'fitUpdates':0,'gpuCaptureCalls':0,'qualification':'NOT_QUALIFIED','limits':'New author controls after model/adapter freeze; explicit grammar only, not general coreference or trusted DM0 facts. Delegation is not semantic correctness. GPU comparison pending, no independent qualification.'},indent=2))
else:raise ValueError('MODE')
