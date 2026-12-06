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
traces=[read(p) for p in sorted(Path('traces').glob('*.json'))];assert len(traces)==10
out=[]
for t in traces:
 a=t['asset'];c=t['checks'];assert c['count']==c['nativeCalls']==c['uniqueRunIds']==800 and c['permChecks']==c['relabelChecks']==160 and c['illegal']==c['effects']==0 and max(c['permMax'],c['relabelMax'])<1e-9
 statistical=t['kind']=='candidate' or a['kind']=='bin'
 out.append({'kind':t['kind'],'name':a.get('experimentRowId',a.get('name')),'families':a['families'],'asset':a,'calGrid':t['calGrid'],'calFeasible':t['calFeasible'],'selectedOffset':t['selectedOffset'],'cal':metrics(t['cal'],statistical),'dev':metrics(t['dev'],statistical),'checks':c,'resources':t['resources'],'node':t['node']})
def trace(o):return next(t for t in traces if t['kind']==o['kind'] and t['asset'].get('experimentRowId',t['asset'].get('name'))==o['name'] and t['asset']['families']==o['families'])
stage={'python':platform.python_version(),'panels':len(out),'workflowRuns':sum(o['checks']['count'] for o in out),'nativeReturns':sum(o['checks']['nativeCalls'] for o in out),'forcedRuns':sum(o['checks']['forced'] for o in out),'permutationChecks':sum(o['checks']['permChecks'] for o in out),'relabelChecks':sum(o['checks']['relabelChecks'] for o in out),'maxPermutationDelta':max(o['checks']['permMax'] for o in out),'maxRelabelDelta':max(o['checks']['relabelMax'] for o in out),'tieEquivalent':sum(o['checks']['tieEquivalent'] for o in out),'panelsSummary':[{'name':o['name'],'families':o['families'],'calGrid':o['calGrid'],'selectedOffset':o['selectedOffset'],'cal':o['cal'],'dev':o['dev'],'checks':o['checks']} for o in out]}
Path('stage-aggregate.json').write_text(json.dumps(stage,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({k:v for k,v in stage.items() if k!='panelsSummary'}),flush=True)
best={};control=[o for o in out if o['kind']=='control'];candidates=[o for o in out if o['kind']=='candidate']
for n in [24,48]:
 feasible=[o for o in control if o['families'] in [0,n] and o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9];assert feasible
 b=min(feasible,key=lambda o:(o['dev']['expectedLoss'],o['name']));best[str(n)]={'name':b['name'],'families':b['families'],'expectedLoss':b['dev']['expectedLoss'],'realizedLoss':b['dev']['realizedLoss']}
 o=next(o for o in candidates if o['families']==n);p=pair(trace(o)['dev'],trace(b)['dev']);o['vsMatchedStrongDM0']=p;o['positiveDevelopmentUtility']=bool(o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9 and p['absolute']>=.05 and p['relative']>=.05 and p['ci95'][0]>0)
curves=[]
for name in sorted({o['name'] for o in out if o['families'] in [24,48]}):
 a,b=[next(o for o in out if o['name']==name and o['families']==n) for n in [24,48]]
 curves.append({'name':name,'expectedLoss24':a['dev']['expectedLoss'],'expectedLoss48':b['dev']['expectedLoss'],'paired48Vs24':pair(trace(b)['dev'],trace(a)['dev'])})
comparisons=[]
for n in [24,48]:
 for x,y in [('one-hop-bin-shrink','local-bin-shrink'),('two-hop-bin-shrink','one-hop-bin-shrink'),('topology-dependency-01','local-bin-shrink'),('topology-dependency-01','one-hop-bin-shrink'),('topology-dependency-01','two-hop-bin-shrink')]:
  a,b=[next(o for o in out if o['name']==s and o['families']==n) for s in [x,y]]
  comparisons.append({'candidate':x,'comparison':y,'families':n,'paired':pair(trace(a)['dev'],trace(b)['dev'])})
r=read('models/receipt.json');assert all(sha('models/'+a['file'])==a['candidateDigest'] for a in r['assets'])
diag=read('identity-diagnostic.json');assert sha('control-assets.json')==diag['controlAssetsSHA256'] and sha('control-protocol.json')==diag['controlProtocolSHA256']
report={'schema':'D1-mediated-topology-cal-dev/v1','status':'ACTUAL_SCOPED_CAL_DEV','exactHead':'6568a54476c8656e803e8d0bab41f47c2c48977b','exactTree':'ba296deb163d2460f70c7d724fd0adb5a01e9563','referenceHead':r['referenceHead'],'trainReceiptSha256':sha('models/receipt.json'),'referenceManifestSha256':sha('manifest.json'),'thresholdPolicyDigest':read('manifest.json')['thresholdPolicyDigest'],'splitSHA256':{s:sha('data/'+s+'.json') for s in ['cal','dev']},'sourceSHA256':{s:sha(s) for s in ['controller_fit.py','controller_run.mjs','controller_summary.py','graph_workflow.mjs','graph_runtime.mjs','control-assets.json','control-protocol.json','identity-diagnostic.json','stage-aggregate.json']},'sdk':r['sdk'],'python':platform.python_version(),'candidateCount':2,'controlCount':8,'workflowRuns':stage['workflowRuns'],'nativeReturns':stage['nativeReturns'],'forcedRuns':stage['forcedRuns'],'permutationChecks':stage['permutationChecks'],'relabelChecks':stage['relabelChecks'],'maxPermutationDelta':stage['maxPermutationDelta'],'maxRelabelDelta':stage['maxRelabelDelta'],'tieEquivalent':stage['tieEquivalent'],'bestMatchedDM0':best,'panels':out,'curves':curves,'comparisons':comparisons,'positiveUtilityCount':sum(o['positiveDevelopmentUtility'] for o in candidates),'limits':['synthetic dev only; no independent research or product test','exact distinct two-hop query uses frozen controls.py, not oracle law; joint bin4 saturates count and uses five pseudo-observations; no fitted extra control beyond registered bin shrinkage','matched topology pairs within family/binding/signal/first-hop mean; differing two-hop features and oracle cost; multiple correlated comparisons, not independent observations','relabel selection equivalence modulo predicted ties; tied scores may have unequal true cost; not a claim of equal business outcomes for all tied controls','GNN two-layer mean message passing does not compute exact distinct two-hop query; no long-range or shape-shift qualification','whole-process RSS and workflow time include candidate file reload/hash vs in-memory controls, no isolated resource qualification','no candidate fit or modification; candidate SHA rechecked']}
Path('report.json').write_text(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'best':best,'positive':report['positiveUtilityCount'],'panels':[{'name':o['name'],'n':o['families'],'cal':o['cal']['expectedLoss'],'offset':o['selectedOffset'],'loss':o['dev']['expectedLoss'],'realized':o['dev']['realizedLoss'],'oracle':o['dev']['oracleExpectedLoss'],'regret':o['dev']['regret'],'coverage':o['dev']['necessaryNonASK'],'ask':o['dev']['ask'],'oracleASK':o['dev']['oracleASK'],'ranking':o['dev']['ranking'],'rankAccuracy':o['dev']['rankingAccuracy'],'topology':o['dev']['topologyMatched'],'flip':o['dev']['topologyDecisionFlips'],'deltaMAE':o['dev']['topologyDeltaMAE'],'cost':o['dev']['costError'],'nodes':o['dev']['nodeRange'],'gain':o.get('vsMatchedStrongDM0'),'rss':o['resources']['processMaxRSSKiB'],'p95':o['resources']['devP95ms'],'tieEquivalent':o['checks']['tieEquivalent']} for o in out],'curves':curves,'comparisons':comparisons,'sha':sha('report.json')},allow_nan=False),flush=True)
