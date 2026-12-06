import json,math,hashlib,random,collections,itertools,platform
from pathlib import Path
from controls import graph_features
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mean(xs):return math.fsum(xs)/len(xs) if xs else None
def sign(x):return 0 if abs(x)<=1e-9 else 1 if x>0 else -1
def metrics(rs,statistical):
 res=[r for r in rs if r['origin']!='NATIVE_FORCED'];need=[r for r in rs if r['necessary']];ask=[r for r in rs if r['oracleAsk']]
 actions=collections.Counter(r['action']=='ASK' for r in rs);rank=collections.Counter();errs=[];groups=collections.defaultdict(list)
 for r in res:
  keys=sorted(k for k in r['scores'] if k!='ASK')
  for k in keys:
   p=r['scores'][k];t=r['expectedLoss'][k];o=r['observedLoss'][k]
   if statistical:errs.append((p,t,o))
   f=graph_features(r['state'],k,True)
   groups[(r['family'],k,f[0],f[1])].append((r,p,t,f))
  for k,j in itertools.combinations(keys,2):
   truth=sign(r['expectedLoss'][k]-r['expectedLoss'][j]);pred=sign(r['scores'][k]-r['scores'][j])
   rank['allPairs']+=1
   if truth==0:rank['oracleTies']+=1;rank['tiePreserved']+=int(pred==0)
   else:
    rank['nonTies']+=1;rank['correctOrder']+=int(truth==pred);rank['predictedTieOnNonTie']+=int(pred==0);rank['reversed']+=int(truth==-pred)
 ctx=collections.Counter();errors=[];flip=collections.Counter();seen=set()
 for g in groups.values():
  for (a,p,t,f),(b,q,u,h) in itertools.combinations(g,2):
   if a['id']==b['id'] or sign(t-u)==0 or f[2:]==h[2:]:continue
   ctx['sameLocalOneHopDifferentTwoHopCostPairs']+=1
   ctx['predictedChange']+=int(sign(p-q)!=0);ctx['directionCorrect']+=int(sign(p-q)==sign(t-u))
   errors.append(abs((p-q)-(t-u)))
   ae={tuple(sorted(e)) for e in a['state']['edges']};be={tuple(sorted(e)) for e in b['state']['edges']}
   ctx['edgeChangedPairs']+=int(ae!=be);ctx['sameEdgesPairs']+=int(ae==be)
   key=tuple(sorted([a['id'],b['id']]))
   if key in seen:continue
   seen.add(key)
   oa={k for k,v in a['expectedLoss'].items() if v-a['oracle']<=1e-9};ob={k for k,v in b['expectedLoss'].items() if v-b['oracle']<=1e-9}
   if oa.isdisjoint(ob):
    flip['oracleDecisionFlipPairs']+=1;flip['predictedDecisionFlip']+=int(a['action']!=b['action']);flip['bothDecisionsOptimal']+=int(a['action'] in oa and b['action'] in ob)
 result={'n':len(rs),'families':len({r['family'] for r in rs}),'forced':len(rs)-len(res),'residual':len(res),'expectedLoss':mean([r['expected'] for r in rs]),'realizedLoss':mean([r['realized'] for r in rs]),'oracleExpectedLoss':mean([r['oracle'] for r in rs]),'regret':mean([r['expected']-r['oracle'] for r in rs]),'residualExpectedLoss':mean([r['expected'] for r in res]),'residualRealizedLoss':mean([r['realized'] for r in res]),'optimal':sum(r['optimal'] for r in rs),'ask':actions[True],'askRate':actions[True]/len(rs),'select':actions[False],'necessaryNonASK':{'n':len(need),'covered':sum(r['action']!='ASK' for r in need),'rate':mean([int(r['action']!='ASK') for r in need])},'oracleASK':{'n':len(ask),'selected':sum(r['action']=='ASK' for r in ask)},'ranking':dict(rank),'rankingAccuracy':rank['correctOrder']/rank['nonTies'] if rank['nonTies'] else None,'topologyMatched':dict(ctx),'topologyDecisionFlips':dict(flip),'topologyDirectionAccuracy':ctx['directionCorrect']/ctx['sameLocalOneHopDifferentTwoHopCostPairs'] if ctx['sameLocalOneHopDifferentTwoHopCostPairs'] else None,'topologyDeltaMAE':mean(errors) if statistical else None,'nodeRange':[min(len(r['state']['nodes']) for r in rs),max(len(r['state']['nodes']) for r in rs)]}
 if errs:
  result['costError']={'n':len(errs),'maeExpected':mean([abs(p-t) for p,t,o in errs]),'mseExpected':mean([(p-t)**2 for p,t,o in errs]),'maeObserved':mean([abs(p-o) for p,t,o in errs]),'mseObserved':mean([(p-o)**2 for p,t,o in errs]),'outOfBusinessRange':sum(not 0<=p<=6 for p,t,o in errs)}
 else:result['costError']=None
 return result
def pair(a,b):
 by={r['id']:r for r in b};g=collections.defaultdict(list)
 for r in a:
  z=by[r['id']];assert z['family']==r['family'];g[r['family']].append(z['expected']-r['expected'])
 vals=[mean(v) for v in g.values()];assert len(vals)==16
 rng=random.Random(123);boot=sorted(mean(rng.choices(vals,k=len(vals))) for _ in range(10000))
 return {'absolute':mean(vals),'relative':mean(vals)/mean([r['expected'] for r in b]),'ci95':[boot[249],boot[9749]],'families':len(vals),'wins':sum(x>1e-9 for x in vals),'ties':sum(abs(x)<=1e-9 for x in vals),'losses':sum(x< -1e-9 for x in vals)}
