"""Verify pinned assets and fit only pre-registered DM0 controls."""
import json,math,time,warnings,platform
from pathlib import Path
from collections import defaultdict
import numpy as np,sklearn,scipy
from sklearn.neural_network import MLPRegressor
from set_train import load,batch,sha,digest,read
from controls import set_features,bin4,shrink
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
seal,reg,d=load(Path('.'));r=read(Path('models/receipt.json'))
assert sha(Path('models/receipt.json'))=='56b93943389dbc3e7aa1163ec2de942998d93e2c5186c9805428a5dab63c7849'
assert r['referenceHead']=='67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51' and r['sourceHead']=='f687c27a84b80874d7fbb378e7327843fea59971'
assert all(sha(Path(k))==v for k,v in r['sources'].items()) and r['workflow']['pass']
m=read(Path('manifest.json'));assert all(sha(Path(k))==m['controlPins'][k] for k in ['controls.py','CONTROL_PROTOCOL.md'])
sdk=Path('node_modules/@kaicreator/domain-harness')
assert r['sdk']['version']=='0.11.9' and sha(sdk/'dist/index.js')==r['sdk']['entrySha256'] and sha(sdk/'package.json')==r['sdk']['packageSha256']
assert len(r['assets'])==6 and {(a['experimentRowId'],a['families']) for a in r['assets']}=={('set-ranking-%02d'%i,n) for i in range(1,4) for n in (24,48)}
for a in r['assets']:
 row=next(x for x in reg['experimentDetails'] if x['experimentRowId']==a['experimentRowId'])
 sr=next(x for x in seal['recipes'] if x['id']==a['experimentRowId'])
 pair=row['recipe']['objective']=='pairwise-ranking'
 used=[x for x in d['pairwise' if pair else 'candidateCosts'] if x['family'] in set(d['familyOrder'][:a['families']])]
 assert digest(used)==a['actualConsumedRowsDigest'] and len(used)==a['rows'];batch(used,pair)
 assert all(a[k]==row[k]==sr[k] for k in ['recipeDigest','coverageRowDigest'])
 assert all(a[k]==seal[k] for k in ['scopeId','contractDigest','registrationDigest','trainExportSha256']) and a['trainSplitDigest']==seal['splits']['train']['sha256']
 assert a['referenceSealDigest']==sha(Path('manifest.json')) and a['thresholdPolicyDigest']==m['thresholdPolicyDigest']
 p=Path('models')/a['file'];assert sha(p)==a['candidateDigest'] and p.stat().st_size==a['bytes']
 assert a['wrongDigestRejected'] and a['maxDelta']<1e-9 and a['permutationMaxDelta']<1e-9
# Train-only controls; use frozen family nesting and same legal expected-cost labels.
out=[]
for n in [24,48]:
 used=[x for x in d['candidateCosts'] if x['family'] in set(d['familyOrder'][:n])]
 y=np.array([x['label'] for x in used]);assert len(y)==({24:490,48:990})[n]
 for full in [False,True]:
  X=np.array([set_features(x['state'],x['binding'],full) for x in used]);prior=float(y.mean())
  start=time.perf_counter()
  with warnings.catch_warnings(record=True) as ws:
   warnings.simplefilter('always');model=MLPRegressor(hidden_layer_sizes=(12,),solver='lbfgs',max_iter=300,random_state=123).fit(X,y)
  elapsed=time.perf_counter()-start
  out.append({'name':'context-mlp' if full else 'local-mlp','families':n,'full':full,'kind':'mlp','rows':len(y),'consumedDigest':digest(used),'fitSeconds':elapsed,'warnings':[str(w.message) for w in ws],'params':[model.coefs_[0].tolist(),model.intercepts_[0].tolist(),model.coefs_[1].tolist(),model.intercepts_[1].tolist()]})
  start=time.perf_counter();g=defaultdict(list)
  for x,v in zip(X,y):g[','.join(str(bin4(float(z))) for z in x)].append(float(v))
  out.append({'name':'context-bin-shrink' if full else 'local-bin-shrink','families':n,'full':full,'kind':'bin','rows':len(y),'consumedDigest':digest(used),'fitSeconds':time.perf_counter()-start,'warnings':[],'params':{'prior':prior,'bins':{k:shrink(sum(v),len(v),prior) for k,v in g.items()}}})
write('control-assets.json',out)
seen=set(d['familyOrder'])
for sp in ['cal','dev']:
 p=Path('data')/(sp+'.json');assert sha(p)==seal['splits'][sp]['sha256'];j=read(p)
 assert j['scopeId']==seal['scopeId'] and len(j['visible'])==len(j['reference'])==80
 fam={x['family'] for x in j['visible']};assert len(fam)==16 and not fam&seen;seen|=fam
 for v,z in zip(j['visible'],j['reference']):
  assert v['id']==z['id'] and v['split']==sp
  assert set(v['legal'])==set(z['expectedLoss'])==set(z['observedOutcomeLoss'])=={c['id'] for c in v['state']['candidates'] if c['eligible']}|{'ASK'}
print(json.dumps({'identity':6,'fittedControls':len(out),'python':platform.python_version(),'numpy':np.__version__,'sklearn':sklearn.__version__,'scipy':scipy.__version__}),flush=True)
