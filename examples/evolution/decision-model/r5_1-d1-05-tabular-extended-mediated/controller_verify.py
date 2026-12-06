import json,hashlib,platform
from pathlib import Path
import numpy,sklearn,scipy
from sealed_tabular import load,project
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
seal,reg,_,data=load(Path('.'));r=read('models/receipt.json');old=read('previous-report.json')
assert sha('models/receipt.json')=='4e6a9cdd74fc6bd746059a890eb8575fa8a5c74e2c83df0891a2cfef0f51229d' and sha('previous-report.json')=='9cf5f9894e8906706f2cca8dd9f6773f539ad1093fc9449c734bcf7d88bf5703'
assert r['referenceHead']=='67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51' and r['sourceHead']=='7e4f3777a0d972dd5bb99da09fbeb60c038f644d'
assert all(sha(k)==v for k,v in r['sources'].items()) and r['workflow']['pass']
sdk=Path('node_modules/@kaicreator/domain-harness');assert r['sdk']['version']=='0.11.9' and sha(sdk/'dist/index.js')==r['sdk']['entrySha256'] and sha(sdk/'package.json')==r['sdk']['packageSha256']
assert len(r['assets'])==8 and {(a['experimentRowId'],a['families']) for a in r['assets']}=={('tabular-risk-%02d'%i,n) for i in range(7,11) for n in (24,48)}
for a in r['assets']:
 row=next(x for x in reg['experimentDetails'] if x['experimentRowId']==a['experimentRowId']);sr=next(x for x in seal['recipes'] if x['id']==a['experimentRowId'])
 used,d=project(data,row,a['families']);assert d==a['actualConsumedRowsDigest'] and len(used)==a['rows']==a['reloadRows']
 assert sha('models/'+a['file'])==a['candidateDigest'] and Path('models/'+a['file']).stat().st_size==a['bytes']
 assert all(a[k]==row[k]==sr[k] for k in ['recipeDigest','coverageRowDigest'])
 assert all(a[k]==seal[k] for k in ['scopeId','contractDigest','registrationDigest','trainExportSha256']) and a['trainSplitDigest']==seal['splits']['train']['sha256']
 assert a['referenceSealDigest']==sha('manifest.json') and a['thresholdPolicyDigest']==read('manifest.json')['thresholdPolicyDigest'] and a['wrongDigestRejected'] and a['maxDelta']<1e-9
 assert a['route']==row['recipe']['concreteRoute'] and a['objective']==row['recipe']['objective']
assert all(sha(k)==read('manifest.json')['controlPins'][k] for k in ['controls.py','CONTROL_PROTOCOL.md'])
assert len(read('control-assets.json'))==10 and old['referenceManifestSha256']==sha('manifest.json') and old['thresholdPolicyDigest']==read('manifest.json')['thresholdPolicyDigest']
seen=set(data['familyOrder'])
for sp in ('cal','dev'):
 p='data/'+sp+'.json';assert sha(p)==seal['splits'][sp]['sha256']==old['splitSHA256'][sp];j=read(p)
 assert j['scopeId']==reg['scopeId'] and len(j['visible'])==len(j['reference'])==80
 fam={x['family'] for x in j['visible']};assert len(fam)==16 and not fam&seen;seen|=fam
 for v,z in zip(j['visible'],j['reference']):
  assert v['id']==z['id'] and v['split']==sp and set(v['state'])=={'temperature','vibration','load','age','unsafe','inspectAvailable'} and set(v['legal'])==set(z['expectedLoss'])==set(z['observedOutcomeLoss'])
print(json.dumps({'verifiedAssets':8,'previousControls':10,'python':platform.python_version(),'sklearn':sklearn.__version__,'numpy':numpy.__version__,'scipy':scipy.__version__}),flush=True)
