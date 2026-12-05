"""Train-only control fitting, exact asset verification, no candidate fit."""
import json,hashlib,math,time,sys,platform
from pathlib import Path
import numpy as np, sklearn, scipy
from sklearn.linear_model import LogisticRegression
from sealed_tabular import load,project
import controls
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
seal,reg,rows,data=load(Path('.'))
receipt=read('models/receipt.json');imp=read('implementation-receipt.json')
assert sha('models/receipt.json')=='5fd059ccfa8b62850ac2224f8ed558fb5f53625dca90b7b945b43ea2f16c8332'
assert len(receipt['assets'])==12 and len({(x['experimentRowId'],x['families']) for x in receipt['assets']})==12
assert all(sha(k)==v for k,v in imp['sources'].items())
assert imp['reference']['head']=='67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51' and imp['reference']['thresholdPolicyDigest']==read('manifest.json')['thresholdPolicyDigest']
assert sha('controls.py')==read('manifest.json')['controlPins']['controls.py']
assert sha('CONTROL_PROTOCOL.md')==read('manifest.json')['controlPins']['CONTROL_PROTOCOL.md']
for a in receipt['assets']:
 r=next(x for x in rows if x['experimentRowId']==a['experimentRowId'])
 used,d=project(data,r,a['families'])
 assert len(used)==a['rows'] and d==a['actualConsumedRowsDigest']
 assert a['candidateDigest']==sha('models/'+a['file']) and a['bytes']==Path('models/'+a['file']).stat().st_size
 assert a['implementationDigest']==sha('implementation-receipt.json') and a['recipeDigest']==r['recipeDigest'] and a['coverageRowDigest']==r['coverageRowDigest']
 assert a['contractDigest']==seal['contractDigest'] and a['registrationDigest']==seal['registrationDigest'] and a['trainExportSha256']==seal['trainExportSha256'] and a['trainSplitDigest']==seal['splits']['train']['sha256'] and a['referenceSealDigest']==sha('manifest.json') and a['thresholdPolicyDigest']==read('manifest.json')['thresholdPolicyDigest']
# Fit all controls before loading cal/dev. Fixed beta-bin marginal posterior mean,
# back off to global beta prior if <5 observations; arithmetic mean of four per-feature rates.
fields=['temperature','vibration','load','age']
models=[]
for n in [24,48]:
 families=set(data['familyOrder'][:n]); train=[r for r in data['binaryOutcome'] if r['family'] in families];assert len(train)==n//24*112
 X=np.array([[r['features'][k] for k in fields] for r in train]);y=np.array([r['label'] for r in train])
 globalp=float((y.sum()+1)/(len(y)+2))
 t=time.perf_counter();bins=[]
 for j in range(4):
  vals=[]
  for b in range(4):
   yy=y[[controls.bin4(float(x))==b for x in X[:,j]]];vals.append(float((yy.sum()+1)/(len(yy)+2)) if len(yy)>=5 else globalp)
  bins.append(vals)
 models.append({'name':'beta-marginal','families':n,'fitSeconds':time.perf_counter()-t,'params':{'global':globalp,'bins':bins},'rows':len(y)})
 for full in [False,True]:
  t=time.perf_counter();xx=np.array([controls.tabular(r['features'],full) for r in train]);m=LogisticRegression(random_state=123,max_iter=300).fit(xx,y)
  models.append({'name':'interaction-logistic' if full else 'plain-logistic','families':n,'fitSeconds':time.perf_counter()-t,'params':{'coef':m.coef_[0].tolist(),'bias':float(m.intercept_[0])},'rows':len(y)})
 models.append({'name':'beta-global','families':n,'fitSeconds':0,'params':{'global':globalp},'rows':len(y)})
for k in ['native-ask','native-inspect']:
 models.append({'name':k,'families':0,'fitSeconds':0,'params':{},'rows':0})
write('control-assets.json',models)
# Verify only authorized splits; no test names are opened.
seen=set(data['familyOrder'])
for sp in ['cal','dev']:
 p='data/'+sp+'.json';assert sha(p)==seal['splits'][sp]['sha256'];j=read(p)
 assert j['scopeId']==reg['scopeId'] and len(j['visible'])==len(j['reference'])==80
 fam={x['family'] for x in j['visible']};assert len(fam)==16 and not fam&seen;seen|=fam
 for v,r in zip(j['visible'],j['reference']):
  assert v['id']==r['id'] and v['split']==sp and set(v['state'])==set(fields+['unsafe','inspectAvailable']) and set(v['legal'])==set(r['expectedLoss'])==set(r['observedOutcomeLoss'])
print(json.dumps({'candidateIdentity':12,'controls':len(models),'python':platform.python_version(),'numpy':np.__version__,'sklearn':sklearn.__version__,'scipy':scipy.__version__}),flush=True)
