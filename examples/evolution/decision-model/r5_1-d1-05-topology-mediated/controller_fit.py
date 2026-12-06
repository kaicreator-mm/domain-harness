"""Verify exact candidate assets; fit only the frozen graph bin-shrink controls."""
import json,hashlib,math,platform,time,collections
from pathlib import Path
from controls import graph_features,bin4,shrink
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
m=read('manifest.json');t=read('threshold.json');d=read('train-export.json');r=read('models/receipt.json')
assert sha('models/receipt.json')=='67897c9f1a3ff999e0b1965effeb8bb650bfb99288f0db86cd1d6105ea3c04b2'
assert sha('manifest.json')=='87bd12bd4846fde8b221e217e151009abb0083e4cbe37717667f33a9767a60ec' and digest(t)==m['thresholdPolicyDigest']=='d7c2af2643ea2042053f1fc3f38c7c25802d640c41ab9d35a348399b476b7770'
assert r['sourceBase']=='5dd344eb0df0686555b1c9233f669077251aabfe' and r['referenceHead']=='67ad5ffb3c2f1fc647b44db0f51f9bb5fee54f51'
assert all(sha(k)==v for k,v in r['sources'].items()) and r['workflow']['pass']
assert all(sha(k)==m['controlPins'][k] for k in ['controls.py','CONTROL_PROTOCOL.md'])
scope='r5.1.dm1.topology-dependency/v1';seal=next(x for x in m['scopes'] if x['scopeId']==scope);reg=next(x for x in read('scope-registration.json')['scopes'] if x['scopeId']==scope)
assert d['scopeId']==scope and d['schema']=='D1-train-export/v1' and d['nestedFamilies']==[24,48] and len(d['familyOrder'])==len(set(d['familyOrder']))==48
assert len(d['candidateCosts'])==451 and not d['costRegression'] and not d['binaryOutcome'] and not d['pairwise']
assert sha('train-export.json')==seal['trainExportSha256']=='5ba7e641f0842c0c8c9089add612d40453932a8f0182f40df31bf6c3c32ef61d'
sdk=Path('node_modules/@kaicreator/domain-harness');assert r['sdk']['version']=='0.11.9' and sha(sdk/'dist/index.js')==r['sdk']['entrySha256'] and sha(sdk/'package.json')==r['sdk']['packageSha256']
def graph(s):
 assert set(s)=={'nodes','edges'} and 1<=len(s['nodes'])<=128
 by={n['id']:n for n in s['nodes']};assert len(by)==len(s['nodes'])
 for k,n in by.items():
  assert isinstance(k,str) and k and k!='ASK' and set(n)=={'id','signal','candidate','eligible'} and type(n['candidate'])==type(n['eligible'])==bool and type(n['signal']) in (float,int) and math.isfinite(n['signal']) and 0<=n['signal']<=1
 edges=set()
 for e in s['edges']:
  assert len(e)==2 and e[0] in by and e[1] in by and e[0]!=e[1]
  k=tuple(sorted(e));assert k not in edges;edges.add(k)
 return [k for k,n in by.items() if n['candidate'] and n['eligible']]+['ASK']
assert len(r['assets'])==2 and {(a['experimentRowId'],a['families']) for a in r['assets']}=={('topology-dependency-01',24),('topology-dependency-01',48)}
row=reg['experimentDetails'][0];sr=seal['recipes'][0]
assert row['recipe']['config']=={'layers':2,'width':8,'aggregation':'mean','epochs':80,'optimizer':'Adam','lr':.01,'seed':123}
for a in r['assets']:
 used=[x for x in d['candidateCosts'] if x['family'] in set(d['familyOrder'][:a['families']])]
 assert digest(used)==a['actualConsumedRowsDigest'] and len(used)==a['rows']=={24:226,48:451}[a['families']]
 for x in used:assert set(x)=={'family','id','state','binding','label'} and x['binding']!='ASK' and x['binding'] in graph(x['state']) and math.isfinite(x['label']) and 0<=x['label']<=6
 assert all(a[k]==row[k]==sr[k] for k in ['recipeDigest','coverageRowDigest'])
 assert all(a[k]==seal[k] for k in ['scopeId','contractDigest','registrationDigest','trainExportSha256']) and all(a[k]==reg[k] for k in ['scopeId','contractDigest','registrationDigest'])
 assert a['trainSplitDigest']==seal['splits']['train']['sha256'] and a['referenceSealDigest']==sha('manifest.json') and a['thresholdPolicyDigest']==m['thresholdPolicyDigest']
 p=Path('models')/a['file'];assert sha(p)==a['candidateDigest'] and p.stat().st_size==a['bytes'] and a['wrongDigestRejected'] and max(a['maxDelta'],a['permutationMaxDelta'],a['relabelMaxDelta'])<1e-9
 assert read(p)['config']=={'route':'gnn','objective':'expected-candidate-cost','seed':123,'recipeDigest':a['recipeDigest']}
# Degree uses the frozen bin4 operation (saturates above .75); empty indicator retained.
# This is a finite data-limited statistical comparator, not the symbolic oracle law.
protocol={'projections':{'local':[0],'one-hop':[0,1],'two-hop':[0,1,2,3,4,5]},'features':['candidate signal','first-hop mean','distinct exact distance-two mean','distinct exact distance-two max','distinct distance-two count','empty indicator'],'binning':'frozen bin4 each feature including count and empty indicator; shrink five global mean pseudo-observations; unseen joint bin global mean','grid':[-.4,-.2,0,.2,.4],'askBase':2.6}
write('control-protocol.json',protocol)
out=[]
for n in [24,48]:
 used=[x for x in d['candidateCosts'] if x['family'] in set(d['familyOrder'][:n])]
 prior=math.fsum(x['label'] for x in used)/len(used)
 for mode,ix in protocol['projections'].items():
  start=time.perf_counter();groups=collections.defaultdict(list)
  for x in used:
   f=graph_features(x['state'],x['binding'],True);k=','.join(str(bin4(f[i])) for i in ix);groups[k].append(x['label'])
  params={'prior':prior,'bins':{k:shrink(math.fsum(v),len(v),prior) for k,v in groups.items()}}
  out.append({'name':mode+'-bin-shrink','families':n,'rows':len(used),'consumedDigest':digest(used),'kind':'bin','mode':mode,'params':params,'fitSeconds':time.perf_counter()-start})
for k in ['native-ask','native-first']:out.append({'name':k,'families':0,'rows':0,'kind':k,'mode':'local','params':{},'fitSeconds':0})
write('control-assets.json',out)
seen=set(d['familyOrder'])
for sp in ['cal','dev']:
 p='data/'+sp+'.json';assert sha(p)==seal['splits'][sp]['sha256'];j=read(p)
 assert j['scopeId']==scope and len(j['visible'])==len(j['reference'])==80
 fam={v['family'] for v in j['visible']};assert len(fam)==16 and not fam&seen;seen|=fam
 for v,z in zip(j['visible'],j['reference']):
  assert v['id']==z['id'] and v['split']==sp and set(v['legal'])==set(graph(v['state']))==set(z['expectedLoss'])==set(z['observedOutcomeLoss'])
diag={'verifiedAssets':2,'fittedControls':6,'nativeControls':2,'controlAssetsSHA256':sha('control-assets.json'),'controlProtocolSHA256':sha('control-protocol.json'),'python':platform.python_version(),'splits':{s:sha('data/'+s+'.json') for s in ['cal','dev']}}
write('identity-diagnostic.json',diag);print(json.dumps(diag),flush=True)
