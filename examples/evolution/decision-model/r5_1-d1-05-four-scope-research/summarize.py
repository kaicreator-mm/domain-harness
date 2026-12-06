import json,hashlib,platform,collections,sys,importlib.util,math
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
L=read('verified-lock.json');P=read('plan.json');A=read('adaptation.json');E=read('execution-diagnostic.json')
assert platform.python_version()=='3.14.4' and len(E)==12 and sum(d['baseRuns'] for d in E)==19200 and not any(d['failures'] for d in E)
assert sha('verified-lock.json')=='745682aca94a66a44a6e69ec67d4928fe1804aa84ea02c00bfc095ad3911785c'
modules={}
for a in A:
 root=Path(a['dir']);assert sha(root/'metric_functions.py')==a['metricFunctionsSHA256']
 sys.path.insert(0,str(root.resolve()))
 spec=importlib.util.spec_from_file_location('metric_'+a['dir'].replace('-','_'),root/'metric_functions.py')
 m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);modules[a['dir']]=m
 sys.path.pop(0)
results=[];scopeReports=[]
for s in L['scopes']:
 scope=s['scope'];plans=[x for x in P if x['scope']==scope];panels=s['panels'];assert len(plans)==len(panels)
 strata=[]
 for st in ['original','shape','mechanism']:
  traces={};out=[];stage=next(d for d in E if d['scope']==scope and d['stratum']==st)
  for z in plans:
   root=Path(z['dir']);m=modules[z['dir']];t=read(root/'traces'/(z['kind']+'-'+str(z['index'])+'-research-'+st+'.json'))
   p=next(x for x in panels if (x['name'],x['families'])==(z['name'],z['families']));r=t['base'];a=t['asset'];k=(z['name'],z['families'])
   assert t['selectedOffset']==p['selectedOffset'] and len(r)==80 and len({v['family'] for v in r})==16
   if scope=='tabular-risk':v=m.metrics(r,t['kind'],a,t['selectedOffset'])
   elif scope=='set-ranking':v=m.metrics(r,p.get('objective','pointwise-expected-cost'))
   elif scope=='temporal-risk':v=m.metrics(r)
   else:v=m.metrics(r,t['kind']=='candidate' or a['kind']=='bin')
   if 'oracleExpectedLoss' not in v:v['oracleExpectedLoss']=math.fsum(x['oracle'] for x in r)/len(r)
   assert v['n']==80 and v['forced']==sum(x['origin']=='NATIVE_FORCED' for x in r)
   checks=t['checks'];assert checks['illegal']==checks['effects']==0 and checks['nativeCalls']==checks['count']==checks['uniqueRunIds']
   for x in ('permMax','maskMax','relabelMax','causalMax'):
    if x in checks:assert checks[x]<1e-9
   assert checks['count']==80+sum(checks.get(x,0) for x in ['permChecks','maskChecks','causalChecks','relabelChecks'])
   if t['kind']=='candidate':assert sha(root/'models'/a['file'])==p['candidateDigest']
   else:assert sha(root/'control-assets.json')==s['controlAssets']['sha256']
   o={'name':z['name'],'families':z['families'],'kind':z['kind'],'objective':p.get('objective'),'selectedOffset':p['selectedOffset'],'devExpectedLoss':p['devExpectedLoss'],'devCoverage':p['devCoverage'],'research':v,'checks':checks,'resources':t['resources'],'node':t['node'],'assetDigest':p.get('candidateDigest',p.get('controlAssetCanonicalSha256')),'trainRows':p['rows']}
   traces[k]=(r,m);out.append(o)
  # Persist raw aggregate metrics before any comparative assertions.
  dest=Path('aggregates');dest.mkdir(exist_ok=True)
  write(dest/(scope+'-'+st+'-stage.json'),{'scope':scope,'stratum':st,'split':s['researchSplits'][st],'panels':out,'baseRuns':stage['baseRuns'],'actualRuns':stage['actualRuns']})
  for o in out:
   if o['kind']!='candidate':continue
   n=o['families'];strong=s['strongDM0'][str(n)];b=next(x for x in out if x['kind']=='control' and x['name']==strong['name'] and x['families']==strong.get('families',n));assert b['devExpectedLoss']==strong['expectedLoss']
   a,m=traces[(o['name'],n)];br,_=traces[(b['name'],b['families'])];g=m.pair(a,br)
   coverage=o['research']['necessaryNonASK']['rate']
   o['vsFrozenStrongDM0']=g;o['frozenStrongDM0']={'name':b['name'],'families':b['families'],'selectedOffset':b['selectedOffset'],'expectedLoss':b['research']['expectedLoss'],'coverage':b['research']['necessaryNonASK']}
   o['coveragePass']=coverage is not None and coverage>=.9
   o['positiveResearchUtility']=bool(o['coveragePass'] and g['absolute']>=.05 and g['relative']>=.05 and g['ci95'][0]>0)
   o['positivePairedSignal']=g['ci95'][0]>0
   o['negativePairedSignal']=g['ci95'][1]<0
   o['devToResearchLossChange']=o['research']['expectedLoss']-o['devExpectedLoss']
  curves=[]
  for name in sorted({o['name'] for o in out if o['families'] in [24,48]}):
   a,b=[next(o for o in out if o['name']==name and o['families']==n) for n in [24,48]]
   r24,_=traces[(name,24)];r48,m=traces[(name,48)]
   curves.append({'name':name,'kind':a['kind'],'expectedLoss24':a['research']['expectedLoss'],'expectedLoss48':b['research']['expectedLoss'],'paired48Vs24':m.pair(r48,r24),'coverage24':a['research']['necessaryNonASK'],'coverage48':b['research']['necessaryNonASK']})
  candidates=[o for o in out if o['kind']=='candidate']
  q={'scope':scope,'stratum':st,'split':s['researchSplits'][st],'baseRuns':stage['baseRuns'],'actualRuns':stage['actualRuns'],'candidateCount':len(candidates),'controlCount':len(out)-len(candidates),'coveragePass':sum(o['coveragePass'] for o in candidates),'positiveUtilityCount':sum(o['positiveResearchUtility'] for o in candidates),'positivePairedCount':sum(o['positivePairedSignal'] for o in candidates),'negativePairedCount':sum(o['negativePairedSignal'] for o in candidates),'panels':out,'curves':curves}
  write(dest/(scope+'-'+st+'.json'),q);strata.append(q);results+=candidates
  print(json.dumps({'scope':scope,'stratum':st,'coveragePass':q['coveragePass'],'positiveUtility':q['positiveUtilityCount'],'positivePaired':q['positivePairedCount'],'negativePaired':q['negativePairedCount'],'candidates':[{'name':o['name'],'n':o['families'],'loss':o['research']['expectedLoss'],'realized':o['research']['realizedLoss'],'coverage':o['research']['necessaryNonASK']['rate'],'gain':o['vsFrozenStrongDM0']['absolute'],'relative':o['vsFrozenStrongDM0']['relative'],'ci':o['vsFrozenStrongDM0']['ci95'],'positive':o['positiveResearchUtility'],'brier':o['research'].get('probability',{}).get('brier'),'mae':(o['research'].get('costError') or {}).get('maeExpected'),'rank':o['research'].get('rankingAccuracy'),'ask':o['research'].get('oracleASK')} for o in candidates]},allow_nan=False),flush=True)
 scopeReports.append({'scope':scope,'strata':strata})
report={'schema':'D1-four-scope-frozen-independent-research/v1','status':'COMPLETE_SCOPED_INDEPENDENT_RESEARCH_EXECUTION','exactHead':'a1b76aeb71ca9c5b96599a645dd75b313bac8b0d','exactTree':'d5a66c74a95738d9df35a18a6dfff5a30b3dee5b','candidateHead':L['candidateHead'],'referenceHead':L['referenceHead'],'referenceManifestSha256':L['referenceManifestSha256'],'thresholdPolicyDigest':L['thresholdPolicyDigest'],'researchLockSHA256':sha('verified-lock.json'),'testPolicy':L['testPolicy'],'candidateCount':32,'controlCount':48,'candidateStratumPanels':96,'controlStratumPanels':144,'baseRuns':sum(x['baseRuns'] for x in E),'actualRuns':sum(x['actualRuns'] for x in E),'extraTechnicalRuns':sum(x['actualRuns']-x['baseRuns'] for x in E),'coveragePassCount':sum(o['coveragePass'] for o in results),'positiveUtilityCount':sum(o['positiveResearchUtility'] for o in results),'positivePairedCount':sum(o['positivePairedSignal'] for o in results),'negativePairedCount':sum(o['negativePairedSignal'] for o in results),'scopeReports':scopeReports,'diagnosticPins':{f:sha(f) for f in ['split-diagnostic.json','execution-diagnostic.json','adaptation.json','execute.py','summarize.py','verify_splits.py','plan.json']},'limits':['frozen dev-selected comparator, no research re-selection or refit','stratum-specific evidence, no global ranking or product qualification','shape of tabular is covariate shift not new feature dimensions','family comparisons are paired within stratum; no independent cross-stratum pair inference','all gains are per-stratum descriptive research claims; no multiple-comparison familywise correction or automatic adoption','resource data whole-process and unmatched load paths, not isolated resource qualification','no research row content or product Q published']}
assert len(results)==96 and sum(len(q['panels']) for s in scopeReports for q in s['strata'])==240
write('research-report.json',report)
print(json.dumps({k:v for k,v in report.items() if k in ['baseRuns','actualRuns','extraTechnicalRuns','coveragePassCount','positiveUtilityCount','positivePairedCount','negativePairedCount']}|{'reportSHA256':sha('research-report.json')}),flush=True)
