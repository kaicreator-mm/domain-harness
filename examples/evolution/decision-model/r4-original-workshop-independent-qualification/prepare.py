import json,subprocess,hashlib,base64,pathlib,concurrent.futures,time
R='kaicreator-mm/domain-harness';H='62a06d7d558c045703e19c18ffa37695bf3e6aa8';O='e070670ffb19f4e25d17eeb7b49d1df002054c30';P='examples/evolution/decision-model/';Q='docs/oracles/v01110-r4-m02-reference/'
def api(p):
 for i in range(3):
  try:return json.loads(subprocess.check_output(['gh','api','repos/'+R+'/'+p],timeout=45))
  except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
   if i==2:raise
   time.sleep(i+1)
def tree(h):
 t=api('git/trees/'+h+'?recursive=1');assert not t['truncated'];return {x['path']:x['sha'] for x in t['tree'] if x['type']=='blob'}
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
assert api('git/commits/'+H)['tree']['sha']=='efaf41643ede48e4dd6e8c39915dbe2ee16e8daa'
assert api('git/commits/'+O)['tree']['sha']=='7155bf885dffe571f208a31c6996f8166e6542ac'
t=tree(H);o=tree(O);jobs={}
for f in ['r5-dm1-m05b-scope-preparation.json','r5-dm1-target-preparation-receipt.json','r5-dm1-target-prepare.mjs','r5-m04-b2-paired-consolidation.json','r4-m01-task-scopes.json','r4-b-dm0-development-receipt.json']+['r4-small-dm1/'+f for f in ['linear.json','forecast-workflow.mjs','structured-forecast-baseline.mjs','structured-feature-runtime.mjs','dm0-benchmark-helper.mjs','benchmark-receipt.json','ablation-receipt.json','receipt.json','workflow-dev-receipt.json']]:
 jobs[f]=t[P+f]
assert jobs['r5-dm1-m05b-scope-preparation.json']=='97eb68bca95d462e7e1d631ea6d24340cd66ae2e'
assert jobs['r5-dm1-target-preparation-receipt.json']=='def1b6c8c36299d62c4255b7ec8df6a78f2e87cd'
assert jobs['r5-m04-b2-paired-consolidation.json']=='534d16d8632923e5cc8eb1e2967a727e8333dce1'
for f in ['manifest.json','quality-policy.json','build-b.py','evaluate.py','history-pins.json']:jobs['oracle/'+f]=o[Q+f]
def get(item):
 f,s=item;b=base64.b64decode(api('git/blobs/'+s)['content']);assert gitsha(b)==s
 p=pathlib.Path('execution')/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);return {'path':f,'blob':s,'sha256':sha(b),'bytes':len(b)}
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:pins=list(ex.map(get,jobs.items()))
root=pathlib.Path('execution')
def read(p):return json.loads((root/p).read_bytes())
def sh(p):return sha((root/p).read_bytes())
def digest(x):return sha(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode())
p=read('r5-dm1-m05b-scope-preparation.json')['original'];i=p['identity'];r=read('r5-dm1-target-preparation-receipt.json')['report'];m=read('oracle/manifest.json')
assert i['referenceSealDigest']==sh('oracle/manifest.json') and i['thresholdPolicyDigest']==sh('oracle/quality-policy.json')
assert all(i[k]==r['original']['identity'][k] for k in r['original']['identity'])
assert i['developmentEvidenceDigest']==sh('r5-m04-b2-paired-consolidation.json')
s=next(s for s in read('r4-m01-task-scopes.json')['scopes'] if s['scopeId']==i['scopeId'])
assert digest(s['contract'])==s['contractDigest']==i['contractDigest']
assert s['mixedRequirement']==s['routeRequirement']=='NOT_APPLICABLE'
assert m['scopeContracts']['B']['contractDigest']==i['contractDigest']
for f in i['files']:assert sh(f['path'])==f['sha256'] and (root/f['path']).stat().st_size==f['bytes']
for f in ['build-b.py','evaluate.py','history-pins.json','quality-policy.json']:assert sh('oracle/'+f)==m['files'][f]['sha256']
d=read('r5-m04-b2-paired-consolidation.json');assert d['candidate']['modelSha256']==i['candidateDigest'] and d['comparator']=='belief-half-failure' and d['candidate']['solverSha256']==r['target']['solverSha256'] and all(d['checks'].values())
for x in d['sourcePins']:assert t[x['path']]==x['gitBlob'] and jobs[x['path'].removeprefix(P)]==x['gitBlob']
assert d['totals']['worlds']==28 and d['totals']['complete']==23
(root/'source-diagnostic.json').write_text(json.dumps({'exactHead':H,'exactTree':'efaf41643ede48e4dd6e8c39915dbe2ee16e8daa','referenceHead':O,'sourcePins':pins,'identity':i,'developmentPairs':28,'comparator':d['comparator'],'mixedRoute':'NOT_APPLICABLE_STANDALONE','referenceTestRead':False},sort_keys=True)+'\n')
print('SOURCE_PINS',len(pins),'HISTORICAL_AND_CONTRACT_IDENTITY_PASS',flush=True)
# Only exact authorized scope file metadata, no independent data fetched yet.
(root/'authorized-reference-pins.json').write_text(json.dumps({f:{'blob':o[Q+f],'sha256':m['files'][f]['sha256']} for f in ['B/independent-test/inputs.json','B/independent-test/references.json','B/independent-test/states.json']},sort_keys=True)+'\n')
