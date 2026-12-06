import json,hashlib,subprocess,sys,collections,math
from pathlib import Path
def read(p):return json.loads(Path(p).read_bytes())
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n')
L=read('r5_1-p02-p06-bridge-lock.json');out=[]
for s in L['scopes']:
 g=s['group'];k=s['scopeId'].split('.')[2].split('/')[0];hist=read(g+'-evaluation-summary.json')
 for sp in ['cal','dev']:
  di=read('bridge/'+g+'/'+sp+'/execution-diagnostic.json')
  for r in s['routes']:
   p=next(x for x in r['panels'] if x['split']==sp);d=next(x for x in di if x['route']==r['route'])
   a='legacy/'+g+'/'+sp+'/'+r['route']+'.json';b='bridge/'+g+'/'+sp+'/'+r['route']+'.json'
   rawA=subprocess.check_output([sys.executable,'oracle/evaluate.py',k,sp,a]);rawB=subprocess.check_output([sys.executable,'oracle/evaluate.py',k,sp,b])
   aa=json.loads(rawA);bb=json.loads(rawB)
   old=next(x for x in hist['routes'] if x['kind']==k and x['route']==r['route'] and x['split']==sp)['metrics']
   assert aa==bb and rawA==rawB and all(aa[key]==v for key,v in old.items())
   assert aa['expectedMean']==p['expectedMean'] and aa['panelPass']==p['panelPass'] and aa['trajectoryCount']==d['records']
   d.update({'historicalMetricDigest':p['metricsSha256'],'legacyMetricsSHA256':sha(rawA),'bridgeMetricsSHA256':sha(rawB),'historicalMetricsExact':sha(rawA)==p['metricsSha256'],'legacyBridgeMetricExact':True,'allPublishedMetricsExact':True,'metrics':{x:v for x,v in aa.items() if x!='familyMetrics'}})
   assert d['legacyRuntimeIdentityMatch'] and d['semanticMatch']==d['records']
   out.append(d);write('bridge-report-stage.json',out)
   print(json.dumps({'group':g,'split':sp,'route':r['route'],'historicalMetricsExact':d['historicalMetricsExact'],'expected':aa['expectedMean'],'panelPass':aa['panelPass'],'reads':d['reads'],'count':d['records']}),flush=True)
counts=collections.Counter()
for d in out:
 for key in ['records','semanticMatch','nativeCalls','modelCalls','reads','forced']:counts[key]+=d[key]
assert len(out)==24 and counts['records']==4700
report={'schema':'p02-p06-matched-bridge-reproduction/v1','status':'HISTORICAL_REPRODUCTION_PASS_RAW_RECEIPT_AUTHORITY_PENDING','exactHead':'a45e8591d115ffb6652bd6f78d2e5191793ea1f8','exactTree':'8310a68ab439ca511734e183fef3b1c813012841','referenceSealSHA256':L['sealSHA256'],'bridgeLockBlob':'5eba6dbef0b8345c47cfecab47e9e765bc2cce90','bridgeLockSHA256':sha(Path('r5_1-p02-p06-bridge-lock.json').read_bytes()),'historicalManifestReceiptPins':24,'originalRawReceiptBytesVerified':0,'legacyRuntimeMatch':24,'historicalMetricDigestMatch':sum(d['historicalMetricsExact'] for d in out),'publishedMetricMatch':24,'legacyBridgeMetricExact':24,'totals':dict(counts),'panels':out,'researchTrajectories':0,'researchArchiveAccessed':False,'oldHeldoutAccessed':False,'productQAccessed':False,'refit':False,'limits':['Actual regenerated historical runner and SDK semantic comparison; original sealed historical raw receipt bytes not available through current authorized source, so no full bridge admission','New SDK run IDs and performance measurements not expected identical to historical values','No independent research until exact original raw receipt authority verified; no source, threshold, model or comparator changes']}
write('bridge-report.json',report)
print(json.dumps({'panels':24,'historicalMetricDigestMatch':report['historicalMetricDigestMatch'],'totals':dict(counts),'reportSHA256':sha(Path('bridge-report.json').read_bytes())}),flush=True)
