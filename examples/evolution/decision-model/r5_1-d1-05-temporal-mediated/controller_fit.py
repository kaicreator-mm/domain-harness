"""Independent exact identity verification and train-only matched controls."""
import json,hashlib,math,time,platform,warnings
from pathlib import Path
import numpy as np,sklearn,scipy
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from controls import temporal,bin4
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
m=read('manifest.json');t=read('threshold.json');d=read('train-export.json');r=read('models/receipt.json')
assert sha('models/receipt.json')=='1b00f2dd840f85739182d1787ff09415570df62895ae76bc883f66b204bc2a58'
assert sha('manifest.json')=='87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec' and digest(t)==m['thresholdPolicyDigest']=='d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770'
assert r['sourceHead']=='61cf5ee8f8d918908bfca3170b3385a2f984f871' and r['referenceHead']=='67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51'
assert all(sha(k)==v for k,v in r['sources'].items()) and r['workflow']['pass']
assert all(sha(k)==m['controlPins'][k] for k in ['controls.py','CONTROL_PROTOCOL.md'])
scope='r5.1.dm1.temporal-risk/v1';seal=next(x for x in m['scopes'] if x['scopeId']==scope);reg=next(x for x in read('scope-registration.json')['scopes'] if x['scopeId']==scope)
assert d['scopeId']==scope and d['schema']=='D1-train-export/v1' and d['nestedFamilies']==[24,48] and len(d['familyOrder'])==len(set(d['familyOrder']))==48
assert len(d['binaryOutcome'])==224 and not d['costRegression'] and not d['candidateCosts'] and not d['pairwise']
assert sha('train-export.json')==seal['trainExportSha256']=='aa78ea6343662c2e0f9ebfe54f542b3d8dc10d8ec8ea0f349cc5c82975bede23'
sdk=Path('node_modules/@kaicreator/domain-harness');assert r['sdk']['version']=='0.11.9' and sha(sdk/'dist/index.js')==r['sdk']['entrySha256'] and sha(sdk/'package.json')==r['sdk']['packageSha256']
def history(s):
 h=s['history'];n=s.get('length',len(h));assert type(n)==int and 1<=n<=len(h)<=64
 h=h[:n];assert all(set(x)=={'signal','load'} and all(type(v) in (int,float) and math.isfinite(v) and 0<=v<=1 for v in x.values()) for x in h)
 return h
def feat(s,mode):
 h=history(s);f=temporal({'history':h},True)
 idx={'latest':[0,1],'statistics':[0,1,2,3,5],'sliding':[0,1,4],'full':[0,1,2,3,4,5]}[mode]
 return [f[i] for i in idx]
assert len(r['assets'])==4 and {(a['experimentRowId'],a['families']) for a in r['assets']}=={('temporal-risk-%02d'%i,n) for i in [1,2] for n in [24,48]}
for a in r['assets']:
 row=next(x for x in reg['experimentDetails'] if x['experimentRowId']==a['experimentRowId']);sr=next(x for x in seal['recipes'] if x['id']==a['experimentRowId'])
 used=[x for x in d['binaryOutcome'] if x['family'] in set(d['familyOrder'][:a['families']])]
 assert digest(used)==a['actualConsumedRowsDigest'] and len(used)==a['rows']=={24:112,48:224}[a['families']]
 assert all(set(x)=={'family','id','features','label'} and set(x['features'])=={'history','length'} and type(x['label'])==int and x['label'] in [0,1] for x in used)
 for x in used:history(x['features'])
 assert all(a[k]==row[k]==sr[k] for k in ['recipeDigest','coverageRowDigest'])
 assert all(a[k]==seal[k] for k in ['scopeId','contractDigest','registrationDigest','trainExportSha256']) and all(a[k]==reg[k] for k in ['scopeId','contractDigest','registrationDigest'])
 assert a['trainSplitDigest']==seal['splits']['train']['sha256'] and a['referenceSealDigest']==sha('manifest.json') and a['thresholdPolicyDigest']==m['thresholdPolicyDigest']
 p=Path('models')/a['file'];assert sha(p)==a['candidateDigest'] and p.stat().st_size==a['bytes'] and a['wrongDigestRejected'] and a['maxDelta']<1e-9 and a['paddingMaxDelta']==0
 cfg=read(p)['config'];assert cfg=={'route':row['recipe']['concreteRoute'],'objective':'binary-outcome','seed':123,'recipeDigest':a['recipeDigest']}
# Freeze choices before opening any cal/dev content.
protocol={'projections':{'latest':[0,1],'statistics':[0,1,2,3,5],'sliding':[0,1,4],'full':[0,1,2,3,4,5]},'featureOrder':['latest signal','latest load','mean signal','fraction of previous signals > .65','last-three mean signal','valid length'],'linear':{'max_iter':300,'random_state':123},'gbdt':{'max_iter':24,'max_leaf_nodes':15,'min_samples_leaf':8,'learning_rate':.1,'random_state':123},'beta':'Beta(1,1); latest marginal bins width .25 with n<5 fallback to global; average two rates','grid':[-.4,-.2,0,.2,.4]}
write('control-protocol.json',protocol)
out=[]
for n in [24,48]:
 used=[x for x in d['binaryOutcome'] if x['family'] in set(d['familyOrder'][:n])];y=np.array([x['label'] for x in used]);base={'families':n,'rows':len(y),'consumedDigest':digest(used)}
 for mode in protocol['projections']:
  X=np.array([feat(x['features'],mode) for x in used])
  for kind in ['linear','gbdt']:
   start=time.perf_counter()
   with warnings.catch_warnings(record=True) as ws:
    warnings.simplefilter('always');model=(LogisticRegression(**protocol['linear']) if kind=='linear' else HistGradientBoostingClassifier(**protocol['gbdt'])).fit(X,y)
   elapsed=time.perf_counter()-start
   if kind=='linear':params={'coef':model.coef_[0].tolist(),'bias':float(model.intercept_[0])}
   else:
    params={'base':float(model._baseline_prediction.item()),'trees':[[{k:(int(node[k]) if k in ['feature_idx','left','right','is_leaf'] else float(node[k])) for k in ['feature_idx','left','right','is_leaf','num_threshold','value']} for node in stage[0].nodes] for stage in model._predictors]}
   out.append({**base,'name':mode+'-'+kind,'mode':mode,'kind':kind,'params':params,'fitSeconds':elapsed,'warnings':[str(w.message) for w in ws]})
 prior=float((y.sum()+1)/(len(y)+2));X=np.array([feat(x['features'],'latest') for x in used]);start=time.perf_counter();bins=[]
 for j in range(2):
  row=[]
  for b in range(4):
   yy=y[[bin4(float(x))==b for x in X[:,j]]];row.append(float((yy.sum()+1)/(len(yy)+2)) if len(yy)>=5 else prior)
  bins.append(row)
 out.append({**base,'name':'latest-beta-marginal','mode':'latest','kind':'beta','params':{'global':prior,'bins':bins},'fitSeconds':time.perf_counter()-start,'warnings':[]})
 out.append({**base,'name':'beta-global','mode':'latest','kind':'global','params':{'global':prior},'fitSeconds':0,'warnings':[]})
for k in ['native-ask','native-inspect']:out.append({'name':k,'families':0,'rows':0,'kind':k,'mode':'latest','params':{},'fitSeconds':0,'warnings':[]})
write('control-assets.json',out)
seen=set(d['familyOrder'])
for sp in ['cal','dev']:
 p='data/'+sp+'.json';assert sha(p)==seal['splits'][sp]['sha256'];j=read(p)
 assert j['scopeId']==scope and len(j['visible'])==len(j['reference'])==80
 fam={v['family'] for v in j['visible']};assert len(fam)==16 and not fam&seen;seen|=fam
 for v,z in zip(j['visible'],j['reference']):
  s=v['state'];history(s);assert set(s)=={'history','unsafe','inspectAvailable'} and type(s['unsafe'])==type(s['inspectAvailable'])==bool
  legal=([('INSPECT' if s['inspectAvailable'] else 'ASK')] if s['unsafe'] else ['MONITOR']+(['INSPECT'] if s['inspectAvailable'] else [])+['ASK'])
  assert v['id']==z['id'] and v['split']==sp and set(v['legal'])==set(legal)==set(z['expectedLoss'])==set(z['observedOutcomeLoss'])
diag={'verifiedAssets':4,'fittedControls':20,'nativeControls':2,'controlAssetsSHA256':sha('control-assets.json'),'controlProtocolSHA256':sha('control-protocol.json'),'python':platform.python_version(),'numpy':np.__version__,'sklearn':sklearn.__version__,'scipy':scipy.__version__,'splits':{s:sha('data/'+s+'.json') for s in ['cal','dev']}}
write('identity-diagnostic.json',diag);print(json.dumps(diag),flush=True)
