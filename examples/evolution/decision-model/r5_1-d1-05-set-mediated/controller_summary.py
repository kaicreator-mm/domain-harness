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
traces=[read(p) for p in sorted(Path('traces').glob('*.json'))];assert len(traces)==14
out=[]
for t in traces:
 a=t['asset'];c=t['checks'];assert c['count']==c['nativeCalls']==c['uniqueRunIds']==480+c['permChecks']+c['maskChecks'] and c['permChecks']==160 and c['illegal']==c['effects']==0 and c['permMax']<1e-9 and c['maskMax']<1e-9
 out.append({'kind':t['kind'],'name':a.get('experimentRowId',a.get('name')),'families':a['families'],'objective':t['objective'],'asset':a,'calGrid':t['calGrid'],'calFeasible':t['calFeasible'],'selectedOffset':t['selectedOffset'],'cal':metrics(t['cal'],t['objective']),'dev':metrics(t['dev'],t['objective']),'checks':c,'resources':t['resources'],'node':t['node']})
def trace(o):return next(t for t in traces if t['kind']==o['kind'] and t['asset'].get('experimentRowId',t['asset'].get('name'))==o['name'] and t['asset']['families']==o['families'])
best={};control=[o for o in out if o['kind']=='control'];candidates=[o for o in out if o['kind']=='candidate']
for n in [24,48]:
 feasible=[o for o in control if o['families']==n and o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9];assert feasible
 b=min(feasible,key=lambda o:(o['dev']['expectedLoss'],o['name']));best[str(n)]={'name':b['name'],'expectedLoss':b['dev']['expectedLoss'],'realizedLoss':b['dev']['realizedLoss']}
 for o in candidates:
  if o['families']!=n:continue
  p=pair(trace(o)['dev'],trace(b)['dev']);o['vsMatchedStrongDM0']=p;o['positiveDevelopmentUtility']=bool(o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9 and p['absolute']>=.05 and p['relative']>=.05 and p['ci95'][0]>0)
curves=[]
for name in sorted({o['name'] for o in out}):
 a,b=[next(o for o in out if o['name']==name and o['families']==n) for n in [24,48]]
 curves.append({'name':name,'expectedLoss24':a['dev']['expectedLoss'],'expectedLoss48':b['dev']['expectedLoss'],'paired48Vs24':pair(trace(b)['dev'],trace(a)['dev'])})
comparisons=[]
for n in [24,48]:
 for x,y in [('context-mlp','local-mlp'),('set-ranking-02','set-ranking-01'),('set-ranking-03','set-ranking-02'),('set-ranking-03','set-ranking-01')]:
  a,b=[next(o for o in out if o['name']==s and o['families']==n) for s in [x,y]]
  comparisons.append({'candidate':x,'comparison':y,'families':n,'paired':pair(trace(a)['dev'],trace(b)['dev'])})
r=read('models/receipt.json');assert all(sha('models/'+a['file'])==a['candidateDigest'] for a in r['assets'])
report={'schema':'D1-mediated-set-cal-dev/v1','status':'ACTUAL_SCOPED_CAL_DEV','exactHead':'61cf5ee8f8d918908bfca3170b3385a2f984f871','exactTree':'5c528483529437b5545d99a2fb9463db7999db9a','referenceHead':r['referenceHead'],'trainReceiptSha256':sha('models/receipt.json'),'referenceManifestSha256':sha('manifest.json'),'thresholdPolicyDigest':read('manifest.json')['thresholdPolicyDigest'],'splitSHA256':{s:sha('data/'+s+'.json') for s in ['cal','dev']},'sourceSHA256':{s:sha(s) for s in ['controller_fit.py','controller_run.mjs','controller_summary.py','set_workflow.mjs','set_runtime.mjs','control-assets.json']},'sdk':r['sdk'],'candidateCount':6,'controlCount':8,'workflowRuns':sum(o['checks']['count'] for o in out),'nativeReturns':sum(o['checks']['nativeCalls'] for o in out),'forcedRuns':sum(o['checks']['forced'] for o in out),'permutationChecks':sum(o['checks']['permChecks'] for o in out),'maskRemovalChecks':sum(o['checks']['maskChecks'] for o in out),'maxPermutationDelta':max(o['checks']['permMax'] for o in out),'maxMaskDelta':max(o['checks']['maskMax'] for o in out),'bestMatchedDM0':best,'panels':out,'curves':curves,'comparisons':comparisons,'positiveUtilityCount':sum(o['positiveDevelopmentUtility'] for o in candidates),'limits':['synthetic expected and sampled costs; not independent test','pointwise candidate MAE/MSE; pairwise ranking score not cost','pairwise fixed ASK anchor 0+offset; no recentering or recalibration outside grid','whole process RSS and end-to-end Workflow including candidate model reload vs in-memory controls; no incremental resource qualification','local MLP budget warning not causal ablation','no candidate fit or modification; exact candidate SHA verified post-run']}
Path('report.json').write_text(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'workflowRuns':report['workflowRuns'],'nativeReturns':report['nativeReturns'],'forced':report['forcedRuns'],'permChecks':report['permutationChecks'],'maskChecks':report['maskRemovalChecks'],'maxPerm':report['maxPermutationDelta'],'maxMask':report['maxMaskDelta'],'best':best,'positive':report['positiveUtilityCount'],'panels':[{'name':o['name'],'n':o['families'],'cal':o['cal']['expectedLoss'],'offset':o['selectedOffset'],'loss':o['dev']['expectedLoss'],'realized':o['dev']['realizedLoss'],'oracle':o['dev']['oracleExpectedLoss'],'regret':o['dev']['regret'],'coverage':o['dev']['necessaryNonASK'],'ask':o['dev']['ask'],'oracleASK':o['dev']['oracleASK'],'rank':o['dev']['rankingAccuracy'],'rankCounts':o['dev']['ranking'],'context':o['dev']['contextMatched'],'contextAccuracy':o['dev']['contextDirectionAccuracy'],'cost':o['dev']['costError'],'gain':o.get('vsMatchedStrongDM0'),'rss':o['resources']['processMaxRSSKiB'],'p95':o['resources']['devP95ms']} for o in out],'curves':curves,'comparisons':comparisons,'sha':sha('report.json')},allow_nan=False),flush=True)
