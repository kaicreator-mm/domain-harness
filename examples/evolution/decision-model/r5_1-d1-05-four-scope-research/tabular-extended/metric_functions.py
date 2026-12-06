import json,math,hashlib,random,collections,statistics,sys
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def mean(x):return sum(x)/len(x) if x else None
def metrics(rs,kind,asset,offset):
 n=len(rs);res=[r for r in rs if r['origin']!='NATIVE_FORCED'];needed=[r for r in rs if r['necessary']];ask=[r for r in rs if r['oracleAsk']]
 a=collections.Counter(r['action'] for r in rs);b=collections.Counter(r['action'] for r in res)
 result={'n':n,'residual':len(res),'forced':n-len(res),'expectedLoss':mean([r['expected'] for r in rs]),'realizedLoss':mean([r['realized'] for r in rs]),'regret':mean([r['expected']-r['oracle'] for r in rs]),'residualExpectedLoss':mean([r['expected'] for r in res]),'residualRealizedLoss':mean([r['realized'] for r in res]),'optimal':sum(r['optimal'] for r in rs),'actions':dict(a),'residualActions':dict(b),'necessaryNonASK':{'n':len(needed),'covered':sum(r['action']!='ASK' for r in needed),'rate':mean([int(r['action']!='ASK') for r in needed])},'oracleASK':{'n':len(ask),'selected':sum(r['action']=='ASK' for r in ask)},'askRate':a['ASK']/n}
 binary=asset.get('objective')=='binary-outcome' or kind=='control' and not asset['name'].startswith('native-')
 if binary:
  y=[(r['scores']['MONITOR']/8,r['observedLoss']['MONITOR']/8,r['expectedLoss']['MONITOR']/8) for r in res]
  bins=[]
  for k in range(10):
   z=[(p,o,t) for p,o,t in y if min(9,int(p*10))==k];bins.append({'bin':k,'n':len(z),'pred':mean([x[0] for x in z]),'observed':mean([x[1] for x in z])})
  def clip(p):return max(1e-6,min(1-1e-6,p))
  result['probability']={'n':len(y),'brier':mean([(p-o)**2 for p,o,t in y]),'logLoss':mean([-o*math.log(clip(p))-(1-o)*math.log(1-clip(p)) for p,o,t in y]),'oracleBrier':mean([(p-t)**2 for p,o,t in y]),'ece':sum(b['n']*abs(b['pred']-b['observed']) for b in bins if b['n'])/len(y),'bins':bins}
 if asset.get('objective')=='cost-regression':
  pairs=[(v-(offset if a=='ASK' else 0),r['expectedLoss'][a],r['observedLoss'][a],a) for r in res for a,v in r['scores'].items()]
  def err(z):return {'n':len(z),'maeExpected':mean([abs(p-t) for p,t,o,a in z]),'mseExpected':mean([(p-t)**2 for p,t,o,a in z]),'maeObserved':mean([abs(p-o) for p,t,o,a in z]),'mseObserved':mean([(p-o)**2 for p,t,o,a in z]),'outOfBusinessRange':sum(p<0 or p>8 for p,t,o,a in z)}
  result['costError']=err(pairs);result['costErrorByAction']={a:err([p for p in pairs if p[3]==a]) for a in ['MONITOR','INSPECT','ASK']}
 return result
def pair(a,b):
 by={r['id']:r for r in b};g=collections.defaultdict(list)
 for r in a:
  z=by[r['id']];assert z['family']==r['family'];g[r['family']].append(z['expected']-r['expected'])
 vals=[mean(v) for v in g.values()];assert len(vals)==16
 rng=random.Random(123);boot=sorted(mean(rng.choices(vals,k=len(vals))) for _ in range(10000))
 return {'absolute':mean(vals),'relative':mean(vals)/mean([r['expected'] for r in b]),'ci95':[boot[249],boot[9749]],'families':len(vals),'wins':sum(x>1e-9 for x in vals),'ties':sum(abs(x)<=1e-9 for x in vals),'losses':sum(x< -1e-9 for x in vals)}
