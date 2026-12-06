import json,subprocess,base64,hashlib,pathlib,time,collections
R='kaicreator-mm/domain-harness';REF='67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51'
P='examples/evolution/decision-model/'
def api(p,data=None):
 c=['gh','api','repos/'+R+'/'+p]
 if data is not None:c+=['--method','POST','--input','-']
 for i in range(3):
  try:return json.loads(subprocess.check_output(c,input=json.dumps(data).encode() if data is not None else None,timeout=40))
  except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
   if i==2 or data is not None:raise
   time.sleep(2)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(s):
 j=api('git/blobs/'+s);b=base64.b64decode(j['content']);assert hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()==s;return b
history=[
 ('tabular-risk','3bafa41dc019d5b7df20f0d2ae2ac69697e4b9c3','r5_1-d1-05-tabular-extended-mediated/report.json','d70c1284b5109ca084719589517f7578b73fb9bd','3387240968a9e4e7a2fe1dbde821d6b2f08ba4a82731c1cb08ae91d34ef22f18',7448802669,10,20),
 ('set-ranking','4c615edb5759bb0a32fb97332ec842f40ce801e0','r5_1-d1-05-set-mediated/report.json','0ee065cdbf6a936ac4a64690d8d348fa3ae32a88','b088c887859587f5dd0e08b7697174036653e88f28185b6278433f00a3925212',7448746333,3,6),
 ('temporal-risk','eea4a2c558d703759e5ffddcb8fc0fd05f63cc07','r5_1-d1-05-temporal-mediated/report.json','cc0b58ad54c538da2eb78b314f3b07d68face74f','73d63f49d0afa211f12ea5fe99b1223f3282b0b7acf3693e5a43450310253f28',7449035950,2,4)]
docs=[]
for scope,head,path,b,s,comment,nr,nm in history:
 j=api('contents/'+P+path+'?ref='+head);assert j['sha']==b
 raw=blob(b);assert sha(raw)==s
 docs.append((scope,json.loads(raw),{'evidenceHead':head,'path':P+path,'blob':b,'sha256':s,'issueComment':comment,'recipes':nr,'models':nm}))
raw=pathlib.Path('report.json').read_bytes()
docs.append(('topology-dependency',json.loads(raw),{'path':P+'r5_1-d1-05-topology-mediated/report.json','blob':hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest(),'sha256':sha(raw),'recipes':1,'models':2,'evidenceHead':'same-commit'}))
manifest=json.loads(blob('5b8d20713b2a9b68c8ad557d014579266e37d8e1'))
models=[];scopes=[]
for scope,r,pin in docs:
 assert r['referenceHead']==REF and r['referenceManifestSha256']=='87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec' and r['thresholdPolicyDigest']==manifest['thresholdPolicyDigest']
 candidates=r['cumulativeCandidatePanels'] if scope=='tabular-risk' else [p for p in r['panels'] if p['kind']=='candidate']
 assert len(candidates)==pin['models'] and len({p['name'] for p in candidates})==pin['recipes']
 seal=next(s for s in manifest['scopes'] if s['scopeId']=='r5.1.dm1.'+scope+'/v1')
 assert r['splitSHA256']=={s:seal['splits'][s]['sha256'] for s in ['cal','dev']}
 expected={(x['id'],n) for x in seal['recipes'] for n in [24,48]}
 assert {(p['name'],p['families']) for p in candidates}==expected
 for p in candidates:
  a=p['asset'];sr=next(x for x in seal['recipes'] if x['id']==p['name'])
  assert a['recipeDigest']==sr['recipeDigest'] and a['coverageRowDigest']==sr['coverageRowDigest'] and a['scopeId']==seal['scopeId']
  assert a['referenceSealDigest']==r['referenceManifestSha256'] and a['thresholdPolicyDigest']==r['thresholdPolicyDigest'] and a['trainSplitDigest']==seal['splits']['train']['sha256']
  v=p['dev'];g=p['vsMatchedStrongDM0'];strong=r['bestMatchedDM0'][str(p['families'])]
  coverage=v['necessaryNonASK']['rate'];positive=p['positiveDevelopmentUtility']
  assert positive==bool(p['calFeasible'] and coverage>=.9 and g['absolute']>=.05 and g['relative']>=.05 and g['ci95'][0]>0)
  models.append({'scope':scope,'recipe':p['name'],'families':p['families'],'candidateDigest':a['candidateDigest'],'trainRows':a['rows'],'consumedDigest':a['actualConsumedRowsDigest'],'objective':a.get('objective',p.get('objective', 'expected-candidate-cost' if scope=='topology-dependency' else 'binary-outcome' if scope=='temporal-risk' else None)),'calFeasible':p['calFeasible'],'askOffset':p['selectedOffset'],'expectedLoss':v['expectedLoss'],'realizedLoss':v['realizedLoss'],'coverage':v['necessaryNonASK'],'strongDM0':strong,'gain':g,'positiveDevelopmentUtility':positive,'checks':p['checks'],'prediction':{k:v[k] for k in ['probability','costError','ranking','rankingAccuracy','historyMatched','contextMatched','topologyMatched','topologyDecisionFlips'] if k in v},'resources':p['resources'],'sourceReportSHA256':pin['sha256']})
 scopes.append({'scope':scope,**pin,'matchedStrongDM0':r['bestMatchedDM0'],'coveragePass':sum(p['dev']['necessaryNonASK']['rate']>=.9 for p in candidates),'positiveUtility':sum(p['positiveDevelopmentUtility'] for p in candidates),'workflowRuns':r.get('cumulativeUniquePanelRuns',r['workflowRuns']),'curves':r['curves']})
assert len(models)==32 and len({(p['scope'],p['recipe']) for p in models})==16
assert len({p['candidateDigest'] for p in models})==32 and all(p['coverage']['rate']>=.9 for p in models) and not any(p['positiveDevelopmentUtility'] for p in models)
res={'schema':'D1-cumulative-four-scope-mediated-cal-dev/v1','status':'COMPLETE_SCOPED_DEVELOPMENT_EVIDENCE','referenceHead':REF,'referenceManifestSha256':'87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec','thresholdPolicyDigest':manifest['thresholdPolicyDigest'],'scopeCount':4,'recipeCount':16,'modelCount':32,'coveragePass':32,'positiveUtilityCount':0,'scopes':scopes,'models':models,'boundaries':{'tabular-risk':'Explicit interaction statistics competitive; no candidate meets absolute/relative utility threshold. MLP data efficiency not proof of budget effect; preserve out-of-range cost warnings.','set-ranking':'Local lacks context; both Deep Sets learn context, pairwise improves ranking/expected loss vs pointwise, explicit mean/max peer context MLP remains stronger; pairwise score not cost.','temporal-risk':'GRU/TCN learn history; explicit causal statistics and linear controls stronger; valid-length masking verified, no long-sequence extrapolation.','topology-dependency':'Local/one-hop inadequate in this mechanism. Exact distinct two-hop query and GNN both strong relative to them; GNN48 modest positive paired gain vs bin-shrink but below frozen effect thresholds; not equivalence to exact graph query.'},'limits':['no cross-scope loss ranking or global champion','synthetic cal/dev only, not independent research strata or product Q','negative results preserved; no candidate refit or threshold change','resource observations include different load paths, no isolated resource qualification','historical reports reused by exact blob and SHA; no rerun of historical candidate panels','no aggregate D1 release or model qualification']}
pathlib.Path('cumulative-report.json').write_text(json.dumps(res,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
print(json.dumps({'scopes':4,'recipes':16,'models':32,'coverage':32,'positive':0,'uniqueWorkflowRuns':sum(s['workflowRuns'] for s in scopes),'sha':sha(pathlib.Path('cumulative-report.json').read_bytes())}),flush=True)
