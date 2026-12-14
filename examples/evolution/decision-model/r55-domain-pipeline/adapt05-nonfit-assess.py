"""Fixed denominator native classifier assessment; not independent evaluation."""
import pathlib,json,hashlib,csv,sys,math,collections
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt05-nonfit-protocol.json');ph=sha(h/'adapt05-nonfit-protocol.json')
src=read(h/'adapt05-nonfit-visible.json');ref=read(h/'adapt05-nonfit-reference.json')
assert sha(h/'adapt05-nonfit-reference.json')==p['referenceSHA256']
for n,v in p['pins'].items():assert sha(h/n)==v
assert len(src['rows'])==len(ref['rows'])==240 and p['freshEvaluationAuthorized'] is False
meta=read(d/'render-meta.json');assert len(meta)==240
bind={r['captureId']:r['id'] for r in meta};assert len(bind)==240
refs={r['id']:r for r in ref['rows']};assert len(refs)==240
assert list(bind.values())==[r['id'] for r in src['rows']]==list(refs)
for r in src['rows']:
 assert all(r[k]==refs[r['id']][k] for k in ['taskDigest','group','spanIndex','claimIndex','sourceId'])
def aggregate(v):
 s=set(v)
 if 'S' in s and 'O' in s:return 'CONFLICT'
 if 'O' in s or 'U' in s:return 'UNRESOLVED'
 return 'SUPPORTED' if 'S' in s else 'INSUFFICIENT'
metrics={};preds={};lengths=None
for arm in p['arms']:
 a=d/arm;rec=read(a/'receipt.json');start=read(a/'start.json')
 assert rec['status']=='NONFIT_DIAGNOSTIC_PASS' and rec['arm']==start['arm']==arm and rec['freshEvaluationCalls']==0 and rec['final']['usedMiB']==0
 assert rec['gpuSeconds']<=p['gpuSecondsCapPerArm'] and start['protocolSHA256']==ph
 assert start['renderMetaSHA256']==sha(d/'render-meta.json') and start['manifestSHA256']==sha(d/'manifest.txt') and start['binarySHA256']==sha(d/'scorer')
 assert start['adapterSHA256']==p['adapters'].get(arm) and start['scale']==('0' if arm=='base' else '1')
 assert rec['baseAfter']=='ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd'
 for n,v in rec['files'].items():assert sha(a/n)==v,n
 rows=list(csv.DictReader((a/'scores.tsv').open(),delimiter='\t'));assert len(rows)==240
 conf=collections.Counter();cls=collections.defaultdict(list);groups=collections.defaultdict(list);exprs=collections.defaultdict(list);claims=collections.defaultdict(list);preds[arm]={};loss=0.;topLabel=0;lens=[]
 for row,m in zip(rows,meta):
  assert row['row']==m['captureId'];id=bind[row['row']];r=refs[id];y=r['label']
  z=[float(row[k]) for k in 'SOIU'];assert all(math.isfinite(v) for v in z)
  b='SOIU'[max(range(4),key=lambda i:z[i])];assert row['labelArgmax']==b and id not in preds[arm];preds[arm][id]=b
  lens.append(int(row['promptTokens']));assert 0<lens[-1]<=1022
  mx=max(z);loss+=math.log(sum(math.exp(v-mx) for v in z))+mx-z['SOIU'.index(y)]
  topLabel+=int(int(row['fullArgmax']) in (72,68,62,74))
  conf[y+'->'+b]+=1;cls[y].append(y==b);groups[r['group']].append(y==b);exprs[r['sourceId']].append(y==b);claims[(r['sourceId'],r['claimIndex'])].append((r['spanIndex'],y,b))
 if lengths is None:lengths=lens
 else:assert lengths==lens
 assert len(groups)==2 and all(len(v)==120 for v in groups.values()) and len(exprs)==8 and len(claims)==80 and all(len(v)==3 for v in claims.values())
 agg=collections.Counter()
 for v in claims.values():
  v.sort();a1=[x[1] for x in v];a2=[x[2] for x in v]
  agg.update(vectors=int(a1==a2),aggregates=int(aggregate(a1)==aggregate(a2)))
 metrics[arm]={'correct':sum(sum(x) for x in cls.values()),'total':240,'substantiveCorrect':sum(sum(cls[k]) for k in ['S','O','U']),'substantiveTotal':sum(len(cls[k]) for k in ['S','O','U']),'classes':{k:{'correct':sum(cls[k]),'total':len(cls[k])} for k in 'SOIU'},'meanObservedClassRecall':sum(sum(v)/len(v) for v in cls.values() if v)/sum(bool(v) for v in cls.values()),'conditionalCE':loss/240,'confusion':dict(conf),'vectors':agg['vectors'],'aggregates':agg['aggregates'],'exactGroups':sum(all(v) for v in groups.values()),'exactExpressions':sum(all(v) for v in exprs.values()),'fullArgmaxInLabels':topLabel,'gpuSeconds':rec['gpuSeconds'],'peakMiB':rec['peakMiB'],'finalMiB':rec['final']['usedMiB'],'receiptSHA256':sha(d/arm/'receipt.json')}
pairs={}
for arm in ['unweighted','weighted']:
 v=collections.Counter()
 for id,y in refs.items():
  a=preds['base'][id];b=preds[arm][id];t=y['label'];v.update(repaired=int(a!=t and b==t),introduced=int(a==t and b!=t),changed=int(a!=b))
 assert metrics[arm]['correct']-metrics['base']['correct']==v['repaired']-v['introduced'];pairs[arm]=dict(v)
out={'schema':'dh-r55-adapt05-nonfit-train-diagnostic-result/v1','status':'ACTUAL_TRAIN_POOL_NONFIT_DIAGNOSTIC_NOT_QUALIFIED','protocolSHA256':ph,'groups':src['groups'],'metrics':metrics,'pairs':pairs,'promptTokenRange':[min(lengths),max(lengths)],'nativeCalls':720,'freshEvaluationCalls':0,'newFitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Train-pool known labels; no fit group or seed-namespace reuse; same source mechanisms and known label policy. Native 4-label classification, not generated answer equivalence. No clean blind evaluation, no U training examples, no adaptation on this panel.'}
print(json.dumps(out,indent=2))
