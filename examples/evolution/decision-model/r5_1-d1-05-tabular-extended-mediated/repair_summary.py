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
import platform
old=read('previous-report.json');receipt=read('models/receipt.json')
traces=[read(p) for p in sorted(Path('traces').glob('*.json'))];assert len(traces)==18
out=[]
for t in traces:
 a=t['asset'];name=a.get('experimentRowId',a.get('name'));n=a['families']
 assert t['checks']['count']==t['checks']['nativeCalls']==t['checks']['uniqueRunIds']==480 and t['checks']['illegal']==t['checks']['effects']==0
 out.append({'kind':t['kind'],'name':name,'families':n,'asset':a,'calGrid':t['calGrid'],'calFeasible':t['calFeasible'],'selectedOffset':t['selectedOffset'],'cal':metrics(t['cal'],t['kind'],a,t['selectedOffset']),'dev':metrics(t['dev'],t['kind'],a,t['selectedOffset']),'checks':t['checks'],'resources':t['resources'],'node':t['node']})
def trace(o):return next(t for t in traces if t['kind']==o['kind'] and t['asset'].get('experimentRowId',t['asset'].get('name'))==o['name'] and t['asset']['families']==o['families'])
controls=[o for o in out if o['kind']=='control'];prevcontrols=[o for o in old['panels'] if o['kind']=='control'];assert len(controls)==len(prevcontrols)==10
diffs=[]
def compare(a,b,path):
 if isinstance(a,dict) and isinstance(b,dict):
  if a.keys()!=b.keys():diffs.append({'path':path,'kind':'keys','current':sorted(a),'previous':sorted(b)});return
  for k in a:compare(a[k],b[k],path+'/'+k)
 elif isinstance(a,list) and isinstance(b,list):
  if len(a)!=len(b):diffs.append({'path':path,'kind':'length','current':len(a),'previous':len(b)});return
  for i,(x,y) in enumerate(zip(a,b)):compare(x,y,path+'/'+str(i))
 elif a!=b:
  diffs.append({'path':path,'kind':'float' if type(a)==type(b)==float else 'value','current':a,'previous':b,'absDelta':abs(a-b) if type(a)==type(b)==float else None})
for o in controls:
 p=next(p for p in prevcontrols if (p['name'],p['families'])==(o['name'],o['families']))
 for k in ['asset','calGrid','calFeasible','selectedOffset','checks','node']:
  assert o[k]==p[k],(o['name'],o['families'],k)
 for k in ['cal','dev']:compare(o[k],p[k],o['name']+'/'+str(o['families'])+'/'+k)
diagnostic={'python':platform.python_version(),'differenceCount':len(diffs),'differences':diffs,'maxAbsDelta':max([d['absDelta'] for d in diffs if d['absDelta'] is not None],default=0)}
Path('control-diagnostic-'+platform.python_version()+'.json').write_text(json.dumps(diagnostic,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'controlDiagnostic':diagnostic},allow_nan=False),flush=True)
# Diagnostic mode never accepts results. Main mode retains exact equality.
if '--diagnostic-only' in sys.argv:sys.exit(0)
assert not diffs,'prior-control aggregate mismatch: inspect diagnostic'
best=old['bestMatchedDM0'];candidates=[o for o in out if o['kind']=='candidate']
for o in candidates:
 b=best[str(o['families'])];p=next(x for x in controls if (x['name'],x['families'])==(b['name'],b['families']))
 assert p['dev']['expectedLoss']==b['expectedLoss']
 diff=pair(trace(o)['dev'],trace(p)['dev']);o['vsMatchedStrongDM0']=diff
 o['positiveDevelopmentUtility']=bool(o['calFeasible'] and o['dev']['necessaryNonASK']['rate']>=.9 and diff['absolute']>=.05 and diff['relative']>=.05 and diff['ci95'][0]>0)
 o['trainingBudgetExhausted']=any('ITERATIONS REACHED LIMIT' in w for w in o['asset']['warnings'])
curves=[]
for name in sorted({o['name'] for o in candidates}):
 a,b=[next(o for o in candidates if o['name']==name and o['families']==n) for n in [24,48]]
 curves.append({'name':name,'expectedLoss24':a['dev']['expectedLoss'],'expectedLoss48':b['dev']['expectedLoss'],'paired48Vs24':pair(trace(b)['dev'],trace(a)['dev']),'coverage24':a['dev']['necessaryNonASK']['rate'],'coverage48':b['dev']['necessaryNonASK']['rate']})
allc=sorted([o for o in old['panels'] if o['kind']=='candidate']+candidates,key=lambda o:(o['name'],o['families']))
assert len(allc)==20 and len({o['name'] for o in allc})==10
diag13=read('control-diagnostic-3.13.18.json')
report={'schema':'D1-mediated-tabular-cumulative-cal-dev/v1','status':'ACTUAL_SCOPED_ALL_TABULAR_DEVELOPMENT','exactHead':'f687c27a84b80874d7fbb378e7327843fea59971','exactTree':'3c3c4729ad849a7ecedebfad674fef2c274374de','referenceHead':'67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51','previousEvidenceHead':'73e952ebc0705fdb3d1472095900bd8700a57981','previousReportSha256':sha('previous-report.json'),'trainReceiptSha256':sha('models/receipt.json'),'referenceManifestSha256':sha('manifest.json'),'thresholdPolicyDigest':read('manifest.json')['thresholdPolicyDigest'],'splitSHA256':{s:sha('data/'+s+'.json') for s in ['cal','dev']},'sourceSHA256':{s:sha(s) for s in ['controller_verify.py','extended_controller_run.mjs','repair_summary.py','extended_workflow.mjs','extended_runtime.mjs','controller_run.mjs','controller_summary.py','control-assets.json']},'sdk':receipt['sdk'],'candidateCount':8,'controlReplayCount':10,'controlReplayExactAggregate':10,'diagnostics':{'previousPython':diag13,'matchedPython':diagnostic},'workflowRuns':sum(o['checks']['count'] for o in out),'nativeCalls':sum(o['checks']['nativeCalls'] for o in out),'forcedRuns':sum(o['checks']['forced'] for o in out),'cumulativeUniquePanelRuns':old['workflowRuns']+sum(o['checks']['count'] for o in candidates),'cumulativeAcceptedPhysicalRuns':old['workflowRuns']+sum(o['checks']['count'] for o in out),'bestMatchedDM0':best,'newPanels':out,'cumulativeCandidatePanels':allc,'curves':old['curves']+curves,'positiveDevelopmentUtilityCount':sum(o['positiveDevelopmentUtility'] for o in allc),'devCoveragePassCount':sum(o['dev']['necessaryNonASK']['rate']>=.9 for o in allc),'resourceNote':old['resourceNote'],'limits':['no new model or control fit; previous exact control parameters replayed','budget exhaustion observed, not causal ablation','synthetic development only; no independent research or product Q','cached SDK 0.11.9, not fresh source build','aggregate computed in matching prior Python version; strict equality retained']}
Path('report.json').write_text(json.dumps(report,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'runs':report['workflowRuns'],'forced':report['forcedRuns'],'uniqueTotal':report['cumulativeUniquePanelRuns'],'acceptedPhysicalTotal':report['cumulativeAcceptedPhysicalRuns'],'positive':report['positiveDevelopmentUtilityCount'],'coveragePass':report['devCoveragePassCount'],'new':[{'name':o['name'],'n':o['families'],'offset':o['selectedOffset'],'calFeasible':o['calFeasible'],'loss':o['dev']['expectedLoss'],'realized':o['dev']['realizedLoss'],'regret':o['dev']['regret'],'actions':o['dev']['actions'],'coverage':o['dev']['necessaryNonASK'],'oracleASK':o['dev']['oracleASK'],'delta':o['vsMatchedStrongDM0'],'positive':o['positiveDevelopmentUtility'],'budget':o['trainingBudgetExhausted'],'prob':{k:v for k,v in o['dev'].get('probability',{}).items() if k!='bins'},'cost':o['dev'].get('costError'),'rss':o['resources']['processMaxRSSKiB'],'p95':o['resources']['devP95ms']} for o in candidates],'curves':curves,'sha':sha('report.json')},allow_nan=False),flush=True)
