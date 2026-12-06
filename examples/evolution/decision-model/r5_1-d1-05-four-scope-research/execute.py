import json,subprocess,hashlib,os,sys,collections,time
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
L=read('verified-lock.json');P=read('plan.json');adapt=read('adaptation.json');assert len(P)==80 and len(adapt)==5
assert sha('verified-lock.json')=='745682aca94a66a44a6e69ec67d4928fe1804aa84ea02c00bfc095ad3911785c'
node=Path.home()/'.cache/domain-harness/v01110/product-05d86775/tools/package/bin/node'
assert subprocess.check_output([node,'--version'],text=True).strip()=='v22.12.0'
for a in adapt:
 root=Path(a['dir']);assert sha(root/'research-runner.mjs')==a['adaptedRunnerSHA256'] and sha(root/'metric_functions.py')==a['metricFunctionsSHA256']
for s in L['scopes']:
 for p in s['panels']:
  if p['kind']=='candidate':
   z=next(x for x in P if (x['scope'],x['name'],x['families'])==(p['scope'],p['name'],p['families']));root=Path(z['dir']);assert sha(root/'models'/p['candidate']['path'].rsplit('/',1)[-1])==p['candidateDigest']
 for z in [x for x in P if x['scope']==s['scope']]:
  root=Path(z['dir']);assert sha(root/'control-assets.json')==s['controlAssets']['sha256']
  assert sha(root/'node_modules/@kaicreator/domain-harness/dist/index.js')==s['sdk']['entrySha256'] and sha(root/'node_modules/@kaicreator/domain-harness/package.json')==s['sdk']['packageSha256']
# Private trace and stderr are never emitted. Preserve per-stratum completed counts before next stage.
diag=[]
for scope in [s['scope'] for s in L['scopes']]:
 for stratum in ['original','shape','mechanism']:
  stage={'scope':scope,'stratum':stratum,'panels':[],'failures':[]}
  for z in [x for x in P if x['scope']==scope]:
   root=Path(z['dir']);filename=z['kind']+'-'+str(z['index'])+'-research-'+stratum+'.json';trace=root/'traces'/filename
   r=subprocess.run(['nice','-n','15',str(node),'research-runner.mjs',z['kind'],str(z['index']),'research-'+stratum],cwd=root,capture_output=True,text=True)
   if r.returncode:
    (root/'traces'/(filename+'.stderr')).write_text(r.stderr)
    stage['failures'].append({'name':z['name'],'families':z['families'],'exit':r.returncode})
    continue
   t=read(trace);assert (t['scope'],t['name'],t['families'],t['stratum'])==(scope,z['name'],z['families'],'research-'+stratum) and len(t['base'])==80
   p=next(x for s in L['scopes'] if s['scope']==scope for x in s['panels'] if (x['name'],x['families'])==(z['name'],z['families']))
   assert t['selectedOffset']==p['selectedOffset'] and t['checks']['count']==t['checks']['nativeCalls']==t['checks']['uniqueRunIds'] and t['checks']['illegal']==t['checks']['effects']==0
   stage['panels'].append({'name':z['name'],'families':z['families'],'kind':z['kind'],'baseRuns':80,'checks':t['checks']})
  stage['baseRuns']=80*len(stage['panels']);stage['actualRuns']=sum(p['checks']['count'] for p in stage['panels'])
  diag.append(stage);write('execution-diagnostic.json',diag)
  print(json.dumps({k:v for k,v in stage.items() if k!='panels'}|{'completedPanels':len(stage['panels'])}),flush=True)
print(json.dumps({'baseRuns':sum(d['baseRuns'] for d in diag),'actualRuns':sum(d['actualRuns'] for d in diag),'failedPanels':sum(len(d['failures']) for d in diag)}),flush=True)
