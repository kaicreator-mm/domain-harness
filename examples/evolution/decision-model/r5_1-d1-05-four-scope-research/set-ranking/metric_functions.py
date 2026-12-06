import json,math,hashlib,random,collections,itertools
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mean(xs):return math.fsum(xs)/len(xs) if xs else None
def sign(x):return 0 if abs(x)<=1e-9 else 1 if x>0 else -1
def metrics(rs,objective):
 res=[r for r in rs if r['origin']!='NATIVE_FORCED'];need=[r for r in rs if r['necessary']];ask=[r for r in rs if r['oracleAsk']]
 a=collections.Counter(r['action']=='ASK' for r in rs);rank=collections.Counter();errs=[];groups=collections.defaultdict(list)
 for r in res:
  keys=sorted(k for k in r['scores'] if k!='ASK')
  for k in keys:
   p=r['scores'][k];t=r['expectedLoss'][k];o=r['observedLoss'][k]
   if objective!='pairwise-ranking':errs.append((p,t,o))
   c=next(x for x in r['state']['candidates'] if x['id']==k)
   groups[(r['family'],c['quality'],c['load'],c['capacity'])].append((r['id'],p,t))
  for k,j in itertools.combinations(keys,2):
   truth=sign(r['expectedLoss'][k]-r['expectedLoss'][j]);pred=sign(r['scores'][k]-r['scores'][j])
   rank['allPairs']+=1
   if truth==0:rank['oracleTies']+=1;rank['tiePreserved']+=int(pred==0)
   else:
    rank['nonTies']+=1;rank['correctOrder']+=int(truth==pred);rank['predictedTieOnNonTie']+=int(pred==0);rank['reversed']+=int(truth==-pred)
 context=collections.Counter()
 for g in groups.values():
  for (i,p,t),(j,q,u) in itertools.combinations(g,2):
   if i==j or sign(t-u)==0:continue
   context['sameLocalDifferentCostPairs']+=1;context['predictedContextChange']+=int(sign(p-q)!=0);context['directionCorrect']+=int(sign(p-q)==sign(t-u))
 result={'n':len(rs),'families':len({r['family'] for r in rs}),'forced':len(rs)-len(res),'residual':len(res),'expectedLoss':mean([r['expected'] for r in rs]),'realizedLoss':mean([r['realized'] for r in rs]),'oracleExpectedLoss':mean([r['oracle'] for r in rs]),'regret':mean([r['expected']-r['oracle'] for r in rs]),'residualExpectedLoss':mean([r['expected'] for r in res]),'residualRealizedLoss':mean([r['realized'] for r in res]),'optimal':sum(r['optimal'] for r in rs),'ask':a[True],'askRate':a[True]/len(rs),'select':a[False],'necessaryNonASK':{'n':len(need),'covered':sum(r['action']!='ASK' for r in need),'rate':mean([int(r['action']!='ASK') for r in need])},'oracleASK':{'n':len(ask),'selected':sum(r['action']=='ASK' for r in ask)},'ranking':dict(rank),'rankingAccuracy':rank['correctOrder']/rank['nonTies'] if rank['nonTies'] else None,'contextMatched':dict(context),'contextDirectionAccuracy':context['directionCorrect']/context['sameLocalDifferentCostPairs'] if context['sameLocalDifferentCostPairs'] else None}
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
