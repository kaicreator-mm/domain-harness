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
traces=[read(p) for p in sorted(Path('traces').glob('*.json'))];assert len(traces)==22
out=[]
for t in traces:
 a=t['asset'];name=a.get('experimentRowId',a.get('name'));n=a['families']
 assert t['checks']['count']==t['checks']['nativeCalls']==t['checks']['uniqueRunIds']==480
 out.append({'kind':t['kind'],'name':name,'families':n,'asset':a,'calGrid':t['calGrid'],'calFeasible':t['calFeasible'],'selectedOffset':t['selectedOffset'],'cal':metrics(t['cal'],t['kind'],a,t['selectedOffset']),'dev':metrics(t['dev'],t['kind'],a,t['selectedOffset']),'checks':t['checks'],'resources':t['resources'],'node':t['node']})
def trace(o):return next(t for t in traces if t['kind']==o['kind'] and t['asset'].get('experimentRowId',t['asset'].get('name'))==o['name'] and t['asset']['families']==o['families'])
controls=[o for o in out if o['kind']=='control'];best={}
for n in [24,48]:
 feasible=[o for o in controls if o['families'] in [0,n] and o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9]
 assert feasible,'no feasible DM0';b=min(feasible,key=lambda o:(o['dev']['expectedLoss'],o['name']));best[str(n)]={'name':b['name'],'families':b['families'],'expectedLoss':b['dev']['expectedLoss']}
 for o in out:
  if o['kind']=='candidate' and o['families']==n:
   p=pair(trace(o)['dev'],trace(b)['dev']);o['vsMatchedStrongDM0']=p;o['positiveDevelopmentUtility']=bool(o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9 and p['absolute']>=.05 and p['relative']>=.05 and p['ci95'][0]>0)
curves=[]
for name in sorted({o['name'] for o in out if o['families'] in [24,48]}):
 a,b=[next(o for o in out if o['name']==name and o['families']==n) for n in [24,48]]
 curves.append({'name':name,'expectedLoss24':a['dev']['expectedLoss'],'expectedLoss48':b['dev']['expectedLoss'],'paired48Vs24':pair(trace(b)['dev'],trace(a)['dev']),'coverage24':a['dev']['necessaryNonASK']['rate'],'coverage48':b['dev']['necessaryNonASK']['rate']})
report={'schema':'D1-mediated-tabular-cal-dev/v1','status':'ACTUAL_SCOPED_CAL_DEV','exactHead':'78d72098c433c7b6ae17365b5337ce0d950b9b2e','assetHead':'62f76056d0c8066b3a818a6d3ee456b89f491761','assetTree':'02dcba4e185e16e74691efadeaa5bff16cbebbf2','referenceHead':'67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51','trainReceiptSha256':sha('models/receipt.json'),'referenceManifestSha256':sha('manifest.json'),'thresholdPolicyDigest':read('manifest.json')['thresholdPolicyDigest'],'splitSHA256':{s:sha('data/'+s+'.json') for s in ['cal','dev']},'sourceSHA256':{s:sha(s) for s in ['controller_fit.py','controller_run.mjs','controller_summary.py','tabular_workflow.mjs','tabular_runtime.mjs','implementation-receipt.json']},'candidateCount':12,'controlCount':10,'workflowRuns':sum(o['checks']['count'] for o in out),'nativeCalls':sum(o['checks']['nativeCalls'] for o in out),'forcedRuns':sum(o['checks']['forced'] for o in out),'bestMatchedDM0':best,'panels':out,'curves':curves,'resourceNote':'Each panel own Node22 process; maxRSS whole process incl SDK; timings include reload and workflow, no isolated incremental model RSS or resource qualification; fit times candidates inherited from train receipt.','limits':['synthetic observed losses, no product effects','dev selection descriptive, no independent test qualification','no candidate retraining or modification','research test not extracted or evaluated']}
Path('report.json').write_text(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'best':best,'runs':report['workflowRuns'],'forced':report['forcedRuns'],'panels':[{'name':o['name'],'n':o['families'],'calFeasible':o['calFeasible'],'offset':o['selectedOffset'],'loss':o['dev']['expectedLoss'],'realized':o['dev']['realizedLoss'],'coverage':o['dev']['necessaryNonASK']['rate'],'ask':o['dev']['askRate'],'delta':o.get('vsMatchedStrongDM0'),'positive':o.get('positiveDevelopmentUtility'),'brier':o['dev'].get('probability',{}).get('brier'),'mae':o['dev'].get('costError',{}).get('maeExpected'),'rss':o['resources']['processMaxRSSKiB'],'p95':o['resources']['devP95ms']} for o in out],'sha':sha('report.json')},allow_nan=False),flush=True)
