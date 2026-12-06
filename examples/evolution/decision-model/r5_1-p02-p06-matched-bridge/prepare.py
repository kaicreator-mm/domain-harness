import json,subprocess,base64,hashlib,pathlib,concurrent.futures,time
R='kaicreator-mm/domain-harness';H='a45e8591d115ffb6652bd6f78d2e5191793ea1f8';B='0cb2522246bb2180198848acc6c2a76edbf3af1f';S='ab83170df55930ecdfb2df960d64bc863e1ec212';P='examples/evolution/decision-model/';O='docs/oracles/v01110-r5-br03d-structured-portfolio/'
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
assert api('git/commits/'+H)['tree']['sha']=='8310a68ab439ca511734e183fef3b1c813012841'
assert api('git/commits/'+B)['tree']['sha']=='dd8964fc593baee5981eb6a8117f33b08ab18f3d'
assert api('git/commits/'+S)['tree']['sha']=='4327c3124715380019a1ddf8f24ed01b6de5ed2f'
t=tree(H);o=tree(B);s=tree(S);jobs={}
def add(f,b,d=None):jobs[f]=(b,d)
for f in ['r5_1-p02-p06-bridge-lock.json','r5_1-p02-p06-bridge.mjs','r5-dm1-portfolio-workflow.mjs','r5-dm1-br05-portfolio.json','r5-dm1-br04a-candidates.json','r5-dm1-br04b-candidates.json','r5-dm1-models.mjs','r5-br03-simulator.mjs','r5-dm1-br04a-train.mjs','r5-dm1-br04b-train.mjs','r5-dm1-br04a-mediated.mjs','r5-dm1-br04b-mediated.mjs','r5_1-p02-p06-bridge-technical-receipt.json']:
 add(f,t[P+f])
assert jobs['r5_1-p02-p06-bridge-lock.json'][0]=='5eba6dbef0b8345c47cfecab47e9e765bc2cce90'
assert jobs['r5_1-p02-p06-bridge.mjs'][0]=='0b618cfea4d5d444b2e416dac0216f3c1b35d4b7'
add('reference-seal.json',s[P+'r5_1-p02-p06-independent-reference/reference-seal.json'],'6b11bc49ab6e54bd4ccfbc512a75df73327add292df9bacd3659dea909590c0d')
for f in ['manifest.json','quality-policy.json','evaluate.py']:add('oracle/'+f,o[O+f])
for k in ['inventory-quantity','evidence-choice']:
 for sp in ['cal','dev']:
  for f in ['inputs.json','references.json']:
   p='reference/'+k+'/'+sp+'/'+f;add('oracle/'+p,o[O+p])
for g,h,p,d in [('P02','e373569ae879c7a0c647219c3b80fcf0115e2308','docs/oracles/v01110-r5-br04a-mediated-cal-dev/','7044b838537028e9cb0b8b8df5b814076b88a37f673bb68e91d0c2bbd9170a12'),('P06','f0676f1b947c4e08491f5eecd7aabe323f20d7c9','docs/oracles/v01110-r5-br04b-and-curve-cal-dev/','1377b923d50bb5154bd3973a10263ea3f0c846921591b4bdf1a767ad1ceeb443')]:
 dt=tree(h)
 for f in ['evaluation-summary.json','evaluation-seal.json','receipt-manifest.json']:add(g+'-'+f,dt[p+f],d if f=='evaluation-summary.json' else None)
def fetch(x):
 f,(blob,d)=x;b=base64.b64decode(api('git/blobs/'+blob)['content']);assert gitsha(b)==blob and (d is None or sha(b)==d)
 p=pathlib.Path('execution')/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);return {'path':f,'blob':blob,'sha256':sha(b)}
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:pins=list(ex.map(fetch,jobs.items()))
root=pathlib.Path('execution')
def read(p):return json.loads((root/p).read_bytes())
def sh(p):return sha((root/p).read_bytes())
lock=read('r5_1-p02-p06-bridge-lock.json');seal=read('reference-seal.json');manifest=read('oracle/manifest.json')
assert lock['sealSHA256']==sh('reference-seal.json') and lock['sourceWorkflowSHA256']==sh('r5-dm1-portfolio-workflow.mjs')
for l,s in zip(lock['scopes'],seal['scopes']):
 assert l['scopeId']==s['scopeId'] and l['routes']==s['routes'] and l['strongDM0']==s['strongDM0'] and l['strata']==s['strata']
 assert l['archiveSHA256']==s['archive']['encryptedSHA256'] and l['referenceSealDigest']==sh('oracle/manifest.json') and l['thresholdPolicyDigest']==sh('oracle/quality-policy.json')
 g=l['group'];k=l['scopeId'].split('.')[2].split('/')[0];hist=read(g+'-evaluation-summary.json');es=read(g+'-evaluation-seal.json');rm=read(g+'-receipt-manifest.json')
 for f in ['evaluation-summary.json','evaluation-seal.json']:assert sh(g+'-'+f)==rm['files'][f]['sha256']
 for sp in ['cal','dev']:
  for f in ['inputs.json','references.json']:
   p='reference/'+k+'/'+sp+'/'+f;assert sh('oracle/'+p)==manifest['files'][p]['sha256']
 for route in l['routes']:
  for p in route['panels']:
   q=next(x for x in hist['routes'] if x['kind']==k and x['route']==route['route'] and x['split']==p['split'])
   assert all(q[z]==p[z] for z in ['runtimeDigest','receiptSha256','metricsSha256']) and q['candidateDigest']==route['candidateDigest'] and q['metrics']['expectedMean']==p['expectedMean']
   f='results/'+k+'/'+p['split']+'/'+route['route']+'.json';assert es['privateFiles'][f]['sha256']==p['receiptSha256'] and es['privateFiles'][f+'.metrics']['sha256']==p['metricsSha256']
# Original P06 executed source is a timing-only patch documented in old seal.
# Do not claim reconstructed source exact until hash verified.
orig=root/'r5-dm1-br04b-mediated.mjs'
assert sh(orig.name)==read('P06-evaluation-seal.json')['sourceFiles']['r5-dm1-br04b-mediated.original.mjs']['sha256']
(root/'historical-source-diagnostic.json').write_text(json.dumps({'pins':pins,'bridgeLockSHA256':sh('r5_1-p02-p06-bridge-lock.json'),'originalReceiptBytesAvailable':False,'originalReceiptManifestPinsVerified':24,'originalResearchDataAccessed':False},sort_keys=True)+'\n')
print('PUBLIC_PIN_COUNT',len(pins),'LOCK_AND_HISTORICAL_MANIFEST_PASS',flush=True)
