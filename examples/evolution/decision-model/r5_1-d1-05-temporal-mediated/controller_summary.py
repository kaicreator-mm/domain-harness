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
traces=[read(p) for p in sorted(Path('traces').glob('*.json'))];assert len(traces)==26
out=[]
for t in traces:
 a=t['asset'];c=t['checks'];assert c['count']==c['nativeCalls']==c['uniqueRunIds']==640 and c['causalChecks']==160 and c['causalMax']==c['illegal']==c['effects']==0
 out.append({'kind':t['kind'],'name':a.get('experimentRowId',a.get('name')),'families':a['families'],'asset':a,'calGrid':t['calGrid'],'calFeasible':t['calFeasible'],'selectedOffset':t['selectedOffset'],'cal':metrics(t['cal']),'dev':metrics(t['dev']),'checks':c,'resources':t['resources'],'node':t['node']})
def trace(o):return next(t for t in traces if t['kind']==o['kind'] and t['asset'].get('experimentRowId',t['asset'].get('name'))==o['name'] and t['asset']['families']==o['families'])
stage={'python':platform.python_version(),'panels':len(out),'workflowRuns':sum(o['checks']['count'] for o in out),'nativeReturns':sum(o['checks']['nativeCalls'] for o in out),'forcedRuns':sum(o['checks']['forced'] for o in out),'causalChecks':sum(o['checks']['causalChecks'] for o in out),'maxCausalDelta':max(o['checks']['causalMax'] for o in out),'panelsSummary':[{'name':o['name'],'families':o['families'],'calGrid':o['calGrid'],'selectedOffset':o['selectedOffset'],'cal':o['cal'],'dev':o['dev'],'checks':o['checks']} for o in out]}
Path('stage-aggregate.json').write_text(json.dumps(stage,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({k:v for k,v in stage.items() if k!='panelsSummary'}),flush=True)
best={};control=[o for o in out if o['kind']=='control'];candidates=[o for o in out if o['kind']=='candidate']
for n in [24,48]:
 feasible=[o for o in control if o['families'] in [0,n] and o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9];assert feasible
 b=min(feasible,key=lambda o:(o['dev']['expectedLoss'],o['name']));best[str(n)]={'name':b['name'],'families':b['families'],'expectedLoss':b['dev']['expectedLoss'],'realizedLoss':b['dev']['realizedLoss']}
 for o in candidates:
  if o['families']!=n:continue
  p=pair(trace(o)['dev'],trace(b)['dev']);o['vsMatchedStrongDM0']=p;o['positiveDevelopmentUtility']=bool(o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9 and p['absolute']>=.05 and p['relative']>=.05 and p['ci95'][0]>0)
curves=[]
for name in sorted({o['name'] for o in out if o['families'] in [24,48]}):
 a,b=[next(o for o in out if o['name']==name and o['families']==n) for n in [24,48]]
 curves.append({'name':name,'expectedLoss24':a['dev']['expectedLoss'],'expectedLoss48':b['dev']['expectedLoss'],'paired48Vs24':pair(trace(b)['dev'],trace(a)['dev'])})
comparisons=[]
for n in [24,48]:
 for x,y in [('statistics-linear','latest-linear'),('sliding-linear','latest-linear'),('full-linear','latest-linear'),('full-linear','statistics-linear'),('statistics-gbdt','latest-gbdt'),('sliding-gbdt','latest-gbdt'),('full-gbdt','latest-gbdt'),('temporal-risk-01','latest-linear'),('temporal-risk-02','latest-linear'),('temporal-risk-01','temporal-risk-02')]:
  a,b=[next(o for o in out if o['name']==s and o['families']==n) for s in [x,y]]
  comparisons.append({'candidate':x,'comparison':y,'families':n,'paired':pair(trace(a)['dev'],trace(b)['dev'])})
r=read('models/receipt.json');assert all(sha('models/'+a['file'])==a['candidateDigest'] for a in r['assets'])
diag=read('identity-diagnostic.json');assert sha('control-assets.json')==diag['controlAssetsSHA256'] and sha('control-protocol.json')==diag['controlProtocolSHA256']
report={'schema':'D1-mediated-temporal-cal-dev/v1','status':'ACTUAL_SCOPED_CAL_DEV','exactHead':'5dd344eb0df0686555b1c9233f669077251aabfe','exactTree':'efdff4470c24e99053321529af4b38ec769cbaf5','referenceHead':r['referenceHead'],'trainReceiptSha256':sha('models/receipt.json'),'referenceManifestSha256':sha('manifest.json'),'thresholdPolicyDigest':read('manifest.json')['thresholdPolicyDigest'],'splitSHA256':{s:sha('data/'+s+'.json') for s in ['cal','dev']},'sourceSHA256':{s:sha(s) for s in ['controller_fit.py','controller_run.mjs','controller_summary.py','temporal_workflow.mjs','temporal_runtime.mjs','control-assets.json','control-protocol.json','identity-diagnostic.json','stage-aggregate.json']},'sdk':r['sdk'],'python':platform.python_version(),'candidateCount':4,'controlCount':22,'workflowRuns':stage['workflowRuns'],'nativeReturns':stage['nativeReturns'],'forcedRuns':stage['forcedRuns'],'causalChecks':stage['causalChecks'],'maxCausalDelta':stage['maxCausalDelta'],'bestMatchedDM0':best,'panels':out,'curves':curves,'comparisons':comparisons,'positiveUtilityCount':sum(o['positiveDevelopmentUtility'] for o in candidates),'limits':['synthetic expected and sampled costs; dev only, not independent research or product test','fixed raw probability and ASK offset; not fitted probability calibration','history pairs matched same family/latest/guard; no causal attribution to architecture/training budget','TCN receptive field 15 and previous synthetic technical test; dev length does not prove shape-shift or long-horizon generalization','whole process RSS and end-to-end Workflow including candidate model reload vs in-memory controls; no isolated incremental resource qualification','no candidate fit or modification; exact candidate SHA verified post-run']}
Path('report.json').write_text(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'best':best,'positive':report['positiveUtilityCount'],'panels':[{'name':o['name'],'n':o['families'],'cal':o['cal']['expectedLoss'],'offset':o['selectedOffset'],'loss':o['dev']['expectedLoss'],'realized':o['dev']['realizedLoss'],'oracle':o['dev']['oracleExpectedLoss'],'regret':o['dev']['regret'],'coverage':o['dev']['necessaryNonASK'],'actions':o['dev']['actions'],'oracleASK':o['dev']['oracleASK'],'lengthRange':o['dev']['validLengthRange'],'prob':{k:v for k,v in o['dev'].get('probability',{}).items() if k!='bins'},'history':o['dev']['historyMatched'],'historyAccuracy':o['dev']['historyDirectionAccuracy'],'deltaMAE':o['dev']['historyProbabilityDeltaMAE'],'gain':o.get('vsMatchedStrongDM0'),'rss':o['resources']['processMaxRSSKiB'],'p95':o['resources']['devP95ms']} for o in out if o['kind']=='candidate' or o['name'] in ['latest-linear','statistics-linear','sliding-linear','full-linear','latest-gbdt','statistics-gbdt','sliding-gbdt','full-gbdt']],'curves':[x for x in curves if x['name'].startswith('temporal')],'comparisons':[x for x in comparisons if x['candidate'] in ['statistics-linear','full-linear','temporal-risk-01','temporal-risk-02']],'sha':sha('report.json')},allow_nan=False),flush=True)
