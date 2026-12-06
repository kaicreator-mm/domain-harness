import json,subprocess,base64,hashlib,pathlib,time,concurrent.futures,shutil
R='kaicreator-mm/domain-harness';P='examples/evolution/decision-model/'
def sha(b):return hashlib.sha256(b).hexdigest()
def gitsha(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def canon(x):return json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()
def api(p):
 for i in range(3):
  try:return json.loads(subprocess.check_output(['gh','api','repos/'+R+'/'+p],timeout=45))
  except (subprocess.CalledProcessError,subprocess.TimeoutExpired):
   if i==2:raise
   time.sleep(i+1)
L=json.loads(pathlib.Path('verified-lock.json').read_bytes());assert sha(pathlib.Path('verified-lock.json').read_bytes())=='745682aca94a66a44a6e69ec67d4928fe1804aa84ea02c00bfc095ad3911785c'
pins={}
def add(p):pins[p['blob']]=p
for p in [L['referenceManifest'],L['threshold'],L['registration']]:add(p)
for s in L['scopes']:
 for p in [s['controlAssets'],s['report']]+s['evaluationSources']:add(p)
 for p in s['panels']:
  if p['kind']=='candidate':
   for q in [p['candidate'],p['trainingReceipt']]+p['runtime']:add(q)
# Reference control code and public train-only exports.
extra=[('controls.py','bab8b59aceb15ebe987300a2973adc870a1fe7da'),('tabular-risk/train-export.json','508656b7850c0bb8188bf1b235e67698a501e947'),('set-ranking/train-export.json','f02651434f401baa7af43ca5e6dd9a49e807658b'),('temporal-risk/train-export.json','3f60aa4f6be1b837cc6f3affc2f3b256ca25faf1'),('topology-dependency/train-export.json','ab90928ab45cb4f5cbc8d91d09a4c595c50676b4')]
for path,b in extra:pins[b]={'blob':b,'path':path}
cache=pathlib.Path('blobs');cache.mkdir(exist_ok=True)
def fetch(p):
 b=cache/p['blob']
 if not b.exists():b.write_bytes(base64.b64decode(api('git/blobs/'+p['blob'])['content']))
 raw=b.read_bytes();assert gitsha(raw)==p['blob'] and ('sha256' not in p or sha(raw)==p['sha256'])
with concurrent.futures.ThreadPoolExecutor(max_workers=6) as ex:list(ex.map(fetch,pins.values()))
def data(p):return (cache/p['blob']).read_bytes()
def put(dir,name,b):
 p=dir/name;p.parent.mkdir(parents=True,exist_ok=True)
 if p.exists():assert p.read_bytes()==b
 else:p.write_bytes(b)
manifest=json.loads(data(L['referenceManifest']))
assert sha(data(pins[extra[0][1]]))==manifest['controlPins']['controls.py']
plans=[];adapt=[]
for s in L['scopes']:
 scope=s['scope'];seal=next(x for x in manifest['scopes'] if x['scopeId']=='r5.1.dm1.'+scope+'/v1')
 ctrls=json.loads(data(s['controlAssets']))
 report=json.loads(data(s['report']))
 report_panels=report['newPanels'] if scope=='tabular-risk' else report['panels']
 for p in s['panels']:
  if p['kind']=='control':
   c=next(x for x in ctrls if (x['name'],x['families'])==(p['name'],p['families']))
   historic=next(x['asset'] for x in report_panels if x['kind']=='control' and (x['name'],x['families'])==(p['name'],p['families']))
   assert c==historic and sha(canon(historic))==p['controlAssetCanonicalSha256']
   if sha(canon(c))!=p['controlAssetCanonicalSha256']:print('CONTROL_SERIALIZATION_DISTINCT',scope,p['name'],p['families'],flush=True)
 dirs=['tabular-base','tabular-extended'] if scope=='tabular-risk' else [scope]
 for di in dirs:
  root=pathlib.Path('execution')/di;root.mkdir(parents=True,exist_ok=True)
  put(root,'scope-registration.json',data(L['registration']))
  put(root,'control-assets.json',data(s['controlAssets']))
  put(root,'frozen-panels.json',canon(s['panels'])+b'\n')
  put(root,'controls.py',data(pins[extra[0][1]]))
  trainpin=next(pins[b] for k,b in extra if k==scope+'/train-export.json')
  b=data(trainpin);assert sha(b)==seal['trainExportSha256'];train=json.loads(b);put(root,'train-families.json',canon(train['familyOrder'])+b'\n')
  for pin in s['evaluationSources']:
   f=pin['path'].rsplit('/',1)[-1]
   if f=='control-protocol.json':put(root,f,data(pin))
  candidates=[p for p in s['panels'] if p['kind']=='candidate' and (scope!='tabular-risk' or (int(p['name'][-2:])<=6)==(di=='tabular-base'))]
  receipt=json.loads(data(candidates[0]['trainingReceipt']));put(root,'models/receipt.json',data(candidates[0]['trainingReceipt']))
  for p in candidates:
   put(root,'models/'+p['candidate']['path'].rsplit('/',1)[-1],data(p['candidate']))
   for q in p['runtime']:put(root,q['path'].rsplit('/',1)[-1],data(q))
   idx=next(i for i,x in enumerate(receipt['assets']) if x['candidateDigest']==p['candidateDigest']);plans.append({'dir':di,'kind':'candidate','index':idx,'scope':scope,'name':p['name'],'families':p['families']})
  if di!='tabular-extended':
   for i,c in enumerate(ctrls):plans.append({'dir':di,'kind':'control','index':i,'scope':scope,'name':c['name'],'families':c['families']})
  runnername='extended_controller_run.mjs' if di=='tabular-extended' else 'controller_run.mjs'
  runnerpin=next(x for x in s['evaluationSources'] if x['path'].endswith('/'+runnername))
  src=data(runnerpin).decode();put(root,'historical-runner.mjs',src.encode())
  assert src.count("['cal','dev'].includes(sp)")==1
  src=src.replace("['cal','dev'].includes(sp)","['research-original','research-shape','research-mechanism'].includes(sp)")
  start=src.index("const cal=load('cal')")
  prefix=src[:start]
  # Preserve original workflow, callback, projection, scoring, and invariance functions.
  common="""const stratum=process.argv[4];assert(['research-original','research-shape','research-mechanism'].includes(stratum));
const frozen=read('frozen-panels.json').find(p=>p.kind===kind&&p.name===(asset.experimentRowId??asset.name)&&p.families===asset.families);
assert(frozen&&[-.4,-.2,0,.2,.4].includes(frozen.selectedOffset));
if(kind==='candidate')assert.equal(asset.candidateDigest,frozen.candidateDigest);
const selected={offset:frozen.selectedOffset,result:[]},cal=[],dev=load(stratum);
"""
  if scope=='tabular-risk':
   prefix=prefix.replace("assert(Object.values(z.scores).every(Number.isFinite));","assert.deepEqual(Object.keys(z.scores).sort(),[...v.legal].sort());assert(Object.values(z.scores).every(Number.isFinite));")
   tail="""const dr=await run(dev,selected.offset);
const ms=dr.map(r=>r.ms).sort((a,b)=>a-b),pct=p=>ms[Math.ceil(ms.length*p)-1];
const checks={count,nativeCalls,forced,uniqueRunIds:ids.size,illegal:0,effects:0};
"""
  else:
   tail="const dr=await evaluate(dev,selected.offset);\n"
   if scope=='set-ranking':tail+=src[src.index('for(const [rows,base] of [[cal,selected.result],[dev,dr]])'):src.index('const ms=dr.map')];check='permChecks,permMax,maskChecks,maskMax,tieEquivalent'
   elif scope=='temporal-risk':tail+=src[src.index('for(const [rows,base] of [[cal,selected.result],[dev,dr]])'):src.index('const ms=dr.map')];check='causalChecks,causalMax'
   else:tail+=src[src.index('for(const [rows,base] of [[cal,selected.result],[dev,dr]])'):src.index('const ms=dr.map')];check='permChecks,permMax,relabelChecks,relabelMax,tieEquivalent'
   tail+="const ms=dr.map(r=>r.ms).sort((a,b)=>a-b),pct=p=>ms[Math.ceil(ms.length*p)-1];\nconst checks={count,nativeCalls,forced,uniqueRunIds:ids.size,illegal:0,effects:0,"+check+"};\n"
  tail+="""assert.equal(dr.length,80);assert.equal(checks.count,checks.nativeCalls);assert.equal(checks.count,checks.uniqueRunIds);
const output={kind,asset,scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,selectedOffset:selected.offset,base:dr,checks,resources:{processMaxRSSKiB:process.resourceUsage().maxRSS,p50ms:pct(.5),p95ms:pct(.95)},node:process.version};
writeFileSync('traces/'+kind+'-'+index+'-'+stratum+'.json',JSON.stringify(output));
console.log(JSON.stringify({scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,base:dr.length,checks}));
"""
  new=prefix+common+tail;put(root,'research-runner.mjs',new.encode())
  metricpin=next(x for x in s['evaluationSources'] if x['path'].endswith('/controller_summary.py'))
  metric=data(metricpin).decode();put(root,'historical-metrics.py',metric.encode());assert metric.count('traces=[read(p)')==1
  # The exact original metric and family bootstrap definitions, no metric adaptation.
  functions=metric.split('traces=[read(p)')[0];put(root,'metric_functions.py',functions.encode())
  adapt.append({'dir':di,'runnerSource':runnerpin,'adaptedRunnerSHA256':sha(new.encode()),'metricSource':metricpin,'metricFunctionsSHA256':sha(functions.encode()),'delta':'research split allowlist, fixed locked offset, base run once, original invariance loops only research rows, output naming and exact tabular legal score keys; original metric functions unchanged'})
assert len(plans)==80 and len({(p['scope'],p['name'],p['families']) for p in plans})==80
pathlib.Path('execution/plan.json').write_bytes(canon(plans)+b'\n')
pathlib.Path('execution/adaptation.json').write_bytes(canon(adapt)+b'\n')
for f in ['research-lock.json','verified-lock.json','freeze-diagnostic.log']:shutil.copyfile(f,'execution/'+f)
print(json.dumps({'blobs':len(pins),'panels':len(plans),'adaptedRunners':len(adapt),'adaptationSHA256':sha(pathlib.Path('execution/adaptation.json').read_bytes())}),flush=True)
