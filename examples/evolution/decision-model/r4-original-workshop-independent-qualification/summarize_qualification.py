import collections,hashlib,itertools,json,math,statistics,subprocess,sys
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
identity=read('r5-dm1-m05b-scope-preparation.json')['original']['identity']
target=read('target-identity-diagnostic.json');assert target['status']=='TARGET_IDENTITY_BYTE_EXACT'
assert target['identity']==identity
e=read('execution-diagnostic.json');assert e['runs']==104
raw={mode:read('results/'+mode+'-actual.json') for mode in ['linear','belief']}
metrics={}
for mode in raw:
 path='results/'+mode+'-envelope.json'
 r=subprocess.check_output([sys.executable,'oracle/evaluate.py','B','independent-test',path],stderr=subprocess.DEVNULL)
 Path('results/'+mode+'-metrics.json').write_bytes(r)
 metrics[mode]=json.loads(r)
 assert metrics[mode]['worlds']==52 and metrics[mode]['modelQualification']=='NOT_DECIDED'
 assert len(raw[mode])==52
 # All actual receipt identity and trace linkage were checked by runner.
refs=read('oracle/B/independent-test/references.json')
inputs={x['id']:x for x in read('oracle/B/independent-test/inputs.json')}
pairs={(x['id'],w['id']):(x,w) for x in refs for w in x['worlds']}
assert len(pairs)==52
by={mode:{(x['record']['family'],x['record']['worldId']):x for x in rs} for mode,rs in raw.items()}
assert all(set(x)==set(pairs) for x in by.values())
diag={}
for mode,rr in by.items():
 t=collections.Counter();families=collections.defaultdict(list);changed=collections.defaultdict(list)
 for key,x in rr.items():
  ref,w=pairs[key];v=inputs[key[0]]['input'];a=x['actual'];r=x['record']
  assert a['runId']==r['runRef'] and a['status']==r['terminal'] and a['cost']==r['cost']
  assert a['effects']==0 and a['evidenceCalls']<=2 and a['solverCalls']<=1
  t['evidenceCalls']+=a['evidenceCalls'];t['solverCalls']+=a['solverCalls'];t['policyCalls']+=a['modelCalls'];t['steps']+=len(a['trace'])
  t['measurementCalls']+=len(x['measurementCalls']);t['estimates']+=sum(z['choice'].startswith('estimate-duration:') for z in a['trace'])
  t['failedReads']+=sum(z['choice'].startswith('read-duration:') and z['status']=='UNKNOWN' for z in a['trace'])
  t['nativeForcedSteps']+=sum(z['origin']=='NATIVE' for z in a['trace'])
  t['twoEvidenceWorlds']+=a['evidenceCalls']==2;t['noEvidenceWorlds']+=a['evidenceCalls']==0
  t['hypotheticalSolvesIncludingOrderDiagnostic']+=x['hypotheticalSolves']
  err=abs(a['makespan']-w['actualMakespan']) if a['status']=='COMPLETE' else None
  families[key[0]].append((a['status'],err,a['cost']))
  for j,s in enumerate(r['steps']):
   if s['action'].startswith('read-duration:'):
    changed[(key[0],s['stateId'],s['action'])].append((key[1],s['observedAfterAction'],a['status'],a.get('makespan'),r['steps'][j+1]['action'] if j+1<len(r['steps']) else None))
 t['families']=len(families)
 t['distinctReachedReadStates']=len(changed)
 t['changedReturnPairs']=sum(a[1]!=b[1] for rs in changed.values() for a,b in itertools.combinations(rs,2))
 t['changedReturnWithChangedNextAction']=sum(a[1]!=b[1] and a[4]!=b[4] for rs in changed.values() for a,b in itertools.combinations(rs,2))
 t['changedReturnWithChangedTerminalOrMakespan']=sum(a[1]!=b[1] and (a[2],a[3])!=(b[2],b[3]) for rs in changed.values() for a,b in itertools.combinations(rs,2))
 diag[mode]=dict(t)
p=collections.Counter();joint=[];family=collections.defaultdict(list);times={m:[] for m in by}
for key in pairs:
 a,b=(by[m][key] for m in ['linear','belief']);x,y=a['actual'],b['actual'];w=pairs[key][1]
 p['statusParity']+=x['status']==y['status'];p['traceChoiceParity']+=x['trace']==y['trace'];p['costParity']+=x['cost']==y['cost'];p['makespanParity']+=x.get('makespan')==y.get('makespan')
 p['candidateOnlyComplete']+=x['status']=='COMPLETE' and y['status']!='COMPLETE';p['controlOnlyComplete']+=y['status']=='COMPLETE' and x['status']!='COMPLETE'
 p['candidateLowerCost']+=x['cost']<y['cost'];p['candidateHigherCost']+=x['cost']>y['cost']
 if x['status']==y['status']=='COMPLETE':
  d=(abs(y['makespan']-w['actualMakespan'])+y['cost'])-(abs(x['makespan']-w['actualMakespan'])+x['cost'])
  joint.append(d);family[key[0]].append(d)
 for m,z in [('linear',a),('belief',b)]:times[m].append(z['elapsedMs'])
family_means=[statistics.mean(v) for v in family.values()]
p['jointComplete']=len(joint);p['candidateLowerPairedLoss']=sum(d>0 for d in joint);p['candidateHigherPairedLoss']=sum(d<0 for d in joint);p['equalPairedLoss']=sum(d==0 for d in joint)
p['positiveFamilies']=sum(d>0 for d in family_means);p['negativeFamilies']=sum(d<0 for d in family_means);p['tiedFamilies']=sum(d==0 for d in family_means)
def timing(xs):
 s=sorted(xs);return {'sumMs':sum(xs),'medianMs':statistics.median(xs),'p95Ms':s[math.ceil(.95*len(s))-1],'minMs':s[0],'maxMs':s[-1]}
tm={m:timing(t) for m,t in times.items()}
resource={'singlePassActualWorkflowTiming':tm,'pairedWorlds':52,'candidateFasterWorlds':sum(x<y for x,y in zip(times['linear'],times['belief'])),'totalLatencyReduction':1-tm['linear']['sumMs']/tm['belief']['sumMs'],'medianLatencyReduction':1-tm['linear']['medianMs']/tm['belief']['medianMs'],'p95LatencyReduction':1-tm['linear']['p95Ms']/tm['belief']['p95Ms'],'limits':'One frozen episode per route/world, alternating order, fresh deterministic belief chooser per episode, shared process; candidate loaded once from frozen bytes before measurement, reverse-order diagnostics excluded from timing; no isolated memory or field deployment latency claim.'}
a,b=metrics['linear'],metrics['belief']
coverage_delta=(a['complete']-b['complete'])/52
gain=statistics.mean(joint) if joint else None
quality=bool(a['panelPass'] and a['complete']>=b['complete'])
same_quality_cost=(p['statusParity']==52 and p['costParity']==52 and p['makespanParity']==52 and a['errorWithinToleranceRate']==b['errorWithinToleranceRate'])
# Objective branches of the original policy. Resource effect is reported as
# measured, not silently promoted into adoption. Exact equivalence and extra
# actual solver work distinguish compute savings from a noisy wall-clock claim.
utility={'qualityAndCoverageGate':quality,'coverageGainFraction':coverage_delta,'meanPairedLossReduction':gain,'coverageImprovementBranch':bool(quality and coverage_delta>=.1 and gain is not None and gain>=-1),'pairedLossImprovementBranch':bool(quality and gain is not None and gain>=.25),'sameWorldQualityAndAcquisitionCost':same_quality_cost,'measuredComputeAdvantage':bool(same_quality_cost and diag['belief']['hypotheticalSolvesIncludingOrderDiagnostic']>0 and diag['linear']['hypotheticalSolvesIncludingOrderDiagnostic']==0),'qualificationScope':'SIMULATOR_RESEARCH_ONLY','actualBusinessWitness':'NOT_ESTABLISHED_FOR_EXACT_CANDIDATE_AND_SCOPE'}
out={'schema':'dh-v01110-original-workshop-scoped-independent-qualification/v1','scopeId':identity['scopeId'],'exactIdentity':identity,'status':'ACTUAL_INDEPENDENT_SIMULATOR_EVALUATED_BUSINESS_WITNESS_PENDING','sourceIdentityDigest':sha('source-diagnostic.json'),'targetIdentityDigest':sha('target-identity-diagnostic.json'),'executionDiagnosticSHA256':sha('execution-diagnostic.json'),'metrics':{m:{k:v for k,v in z.items() if k!='pairedResults'} for m,z in metrics.items()},'metricsSHA256':{m:sha('results/'+m+'-metrics.json') for m in metrics},'actualReceiptSHA256':{m:sha('results/'+m+'-actual.json') for m in raw},'envelopeSHA256':{m:sha('results/'+m+'-envelope.json') for m in raw},'routeDiagnostics':diag,'paired':dict(p)|{'meanLossReduction':gain,'familyMeanGainMin':min(family_means) if family_means else None,'familyMeanGainMedian':statistics.median(family_means) if family_means else None,'familyMeanGainMax':max(family_means) if family_means else None},'resource':resource,'utility':utility,'actualBusinessWitness':{'requiredOriginalContract':'workshop.schedule-goal','historicalWitnessIds': ['W-model-current','W-model-what-if','W-model-ambiguous','W-no-confirm','W-native'],'status':'BLOCKED_NO_MATCHED_AUTHORIZED_ACTUAL_BUSINESS_SHADOW','reason':'M01 original forecast-evidence-policy is additive synthetic simulator only. No verified actual Workshop duration-measurement source or scope-matched real-business route/witness authority established. Original schedule-goal crosswalk distinct; old Q and other heldout not opened.'},'refit':False,'otherScopeQAccessed':False,'oldProductQAccessed':False,'adoptionAuthorized':False,'release':False}
write('qualification-report.json',out)
print(json.dumps({'reportSHA256':sha('qualification-report.json'),'metrics':out['metrics'],'routeDiagnostics':diag,'paired':out['paired'],'resource':resource,'utility':utility},sort_keys=True),flush=True)
