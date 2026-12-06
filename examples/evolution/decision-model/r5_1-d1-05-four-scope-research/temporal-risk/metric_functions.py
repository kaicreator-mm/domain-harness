import json,math,hashlib,random,collections,itertools,platform
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mean(xs):return math.fsum(xs)/len(xs) if xs else None
def sign(x):return 0 if abs(x)<=1e-9 else 1 if x>0 else -1
def metrics(rs):
 res=[r for r in rs if r['origin']!='NATIVE_FORCED'];need=[r for r in rs if r['necessary']];ask=[r for r in rs if r['oracleAsk']];actions=collections.Counter(r['action'] for r in rs);lengths=[r['state']['length'] for r in rs]
 result={'n':len(rs),'families':len({r['family'] for r in rs}),'forced':len(rs)-len(res),'residual':len(res),'expectedLoss':mean([r['expected'] for r in rs]),'realizedLoss':mean([r['realized'] for r in rs]),'oracleExpectedLoss':mean([r['oracle'] for r in rs]),'regret':mean([r['expected']-r['oracle'] for r in rs]),'residualExpectedLoss':mean([r['expected'] for r in res]),'residualRealizedLoss':mean([r['realized'] for r in res]),'optimal':sum(r['optimal'] for r in rs),'actions':dict(actions),'askRate':actions['ASK']/len(rs),'necessaryNonASK':{'n':len(need),'covered':sum(r['action']!='ASK' for r in need),'rate':mean([int(r['action']!='ASK') for r in need])},'oracleASK':{'n':len(ask),'selected':sum(r['action']=='ASK' for r in ask)},'validLengthRange':[min(lengths),max(lengths)]}
 y=[(r['probability'],r['observedLoss']['MONITOR']/8,r['expectedLoss']['MONITOR']/8) for r in res if r['probability'] is not None]
 if y:
  assert len(y)==len(res)
  bins=[]
  for k in range(10):
   b=[(p,o,t) for p,o,t in y if min(9,int(p*10))==k];bins.append({'bin':k,'n':len(b),'pred':mean([x[0] for x in b]),'observed':mean([x[1] for x in b])})
  def clip(p):return max(1e-6,min(1-1e-6,p))
  result['probability']={'n':len(y),'brier':mean([(p-o)**2 for p,o,t in y]),'logLoss':mean([-o*math.log(clip(p))-(1-o)*math.log(1-clip(p)) for p,o,t in y]),'oracleBrier':mean([(p-t)**2 for p,o,t in y]),'ece':math.fsum(b['n']*abs(b['pred']-b['observed']) for b in bins if b['n'])/len(y),'bins':bins}
 groups=collections.defaultdict(list)
 for r in res:
  h=r['state']['history'];last=h[-1]
  # Same family, identical latest signal/load and native mask; differing valid history and oracle risk.
  groups[(r['family'],last['signal'],last['load'],tuple(sorted(r['legal'])))].append(r)
 ctx=collections.Counter();errors=[]
 for g in groups.values():
  for a,b in itertools.combinations(g,2):
   truth=sign(a['expectedLoss']['MONITOR']-b['expectedLoss']['MONITOR'])
   if a['state']['history']==b['state']['history'] or truth==0:continue
   ctx['sameLatestDifferentRiskPairs']+=1
   if a['probability'] is not None and b['probability'] is not None:
    pred=sign(a['probability']-b['probability']);ctx['probabilityPairs']+=1;ctx['predictedHistoryChange']+=int(pred!=0);ctx['directionCorrect']+=int(truth==pred)
    errors.append(abs((a['probability']-b['probability'])-(a['expectedLoss']['MONITOR']-b['expectedLoss']['MONITOR'])/8))
   if a['oracle']!=b['oracle'] or a['expectedLoss']['MONITOR']!=b['expectedLoss']['MONITOR']:
    # Reconstruct optimal sets at frozen tie tolerance, distinguish oracle decision flips.
    oa={k for k,v in a['expectedLoss'].items() if v-a['oracle']<=1e-9};ob={k for k,v in b['expectedLoss'].items() if v-b['oracle']<=1e-9}
    if oa.isdisjoint(ob):
     ctx['oracleDecisionFlipPairs']+=1;ctx['predictedDecisionFlip']+=int(a['action']!=b['action']);ctx['bothDecisionsOptimal']+=int(a['action'] in oa and b['action'] in ob)
 result['historyMatched']=dict(ctx);result['historyDirectionAccuracy']=ctx['directionCorrect']/ctx['probabilityPairs'] if ctx['probabilityPairs'] else None;result['historyProbabilityDeltaMAE']=mean(errors)
 return result
def pair(a,b):
 by={r['id']:r for r in b};g=collections.defaultdict(list)
 for r in a:
  z=by[r['id']];assert z['family']==r['family'];g[r['family']].append(z['expected']-r['expected'])
 vals=[mean(v) for v in g.values()];assert len(vals)==16
 rng=random.Random(123);boot=sorted(mean(rng.choices(vals,k=len(vals))) for _ in range(10000))
 return {'absolute':mean(vals),'relative':mean(vals)/mean([r['expected'] for r in b]),'ci95':[boot[249],boot[9749]],'families':len(vals),'wins':sum(x>1e-9 for x in vals),'ties':sum(abs(x)<=1e-9 for x in vals),'losses':sum(x< -1e-9 for x in vals)}
