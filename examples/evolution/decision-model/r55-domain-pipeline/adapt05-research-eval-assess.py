"""Fixed three-arm scoring, sealed outputs before accessing the nonblind reference."""
import pathlib,json,hashlib,csv,sys,math,collections
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt05-research-eval-protocol.json');ph=sha(h/'adapt05-research-eval-protocol.json')
assert p['scope']=='NONSTRICT_BLIND_RESEARCH_ONLY' and p['freshEvaluationAuthorized'] and not p['fitAuthorized']
for n,v in p['pins'].items():assert sha(h/n)==v,n
src=read(h/'adapt05-eval-atomic-visible.json')['rows'];visible=read(h/'adapt05-fresh-source.json')['rows'];line=read(h/'adapt05-fresh-lineage.json')['groups']
assert len(src)==1850 and len(visible)==48 and len(line)==12
v={x['id']:x for x in visible};group={id:g for g in line for id in g['members']};assert set(v)==set(group)
meta=read(d/'render-meta.json');assert len(meta)==1850 and [r['id'] for r in meta]==[r['id'] for r in src]
arms={};preds={};lengths=None;raw={}
for arm in p['arms']:
 a=d/arm;rec=read(a/'receipt.json');start=read(a/'start.json')
 assert rec['status']=='RESEARCH_EVAL_PASS' and rec['arm']==start['arm']==arm and rec['freshEvaluationCalls']==1850 and rec['final']['usedMiB']==0
 assert rec['gpuSeconds']<=p['gpuSecondsCapPerArm'] and start['protocolSHA256']==ph
 assert start['renderMetaSHA256']==sha(d/'render-meta.json') and start['manifestSHA256']==sha(d/'manifest.txt') and start['binarySHA256']==p['binarySHA256']
 assert start['adapterSHA256']==p['adapters'].get(arm) and start['scale']==('0' if arm=='base' else '1')
 assert rec['baseAfter']==p['modelSHA256']
 for n,s in rec['files'].items():assert sha(a/n)==s,n
 rows=list(csv.DictReader((a/'scores.tsv').open(),delimiter='\t'));assert len(rows)==1850
 lens=[];preds[arm]={};raw[arm]={}
 for row,m in zip(rows,meta):
  assert row['row']==m['captureId'];id=m['id'];z=[float(row[k]) for k in 'SOIU'];assert all(math.isfinite(x) for x in z)
  b='SOIU'[max(range(4),key=lambda i:z[i])];assert row['labelArgmax']==b and id not in preds[arm]
  preds[arm][id]=b;raw[arm][id]=z;lens.append(int(row['promptTokens']));assert 0<lens[-1]<=1022
 if lengths is None:lengths=lens
 else:assert lengths==lens
 arms[arm]={'rows':len(rows),'receiptSHA256':sha(a/'receipt.json'),'scoresSHA256':sha(a/'scores.tsv'),'gpuSeconds':rec['gpuSeconds'],'peakMiB':rec['peakMiB'],'finalMiB':0}
seal={'protocolSHA256':ph,'arms':arms,'renderMetaSHA256':sha(d/'render-meta.json'),'manifestSHA256':sha(d/'manifest.txt'),'promptTokenRange':[min(lengths),max(lengths)],'nativeCalls':5550,'referenceContentsReadDuringInference':False}
if sys.argv[2]=='seal':
 print(json.dumps(seal,indent=2));sys.exit(0)
assert sys.argv[2]=='score' and read(d/'output-seal.json')==seal
refpath=pathlib.Path(sys.argv[3]);assert sha(refpath)==p['referenceSHA256'] and refpath.stat().st_size==44225
ref=read(refpath);rr={r['id']:r for r in ref['rows']};assert len(rr)==48 and set(rr)==set(v)
expected={}
for id,x in rr.items():
 m=v[id]['modelInput'];assert x['taskDigest']==v[id]['taskDigest'] and x['spanIds']==[s['id'] for s in m['spans']] and x['claimKeys']==[c['claimKey'] for c in m['claims']]
 assert x['disposition']=='HOLD' and len(x['vectors'])==len(m['spans'])
 for j,s in enumerate(x['vectors']):
  assert len(s)==10 and set(s)<=set('SOIU')
  for i,y in enumerate(s):expected[id+f':{j}:{i}']=y
assert len(expected)==1850 and collections.Counter(expected.values())=={'I':1712,'O':78,'S':38,'U':22}
def aggregate(v):
 s=set(v)
 if 'S' in s and 'O' in s:return 'CONFLICT'
 if 'O' in s or 'U' in s:return 'UNRESOLVED'
 return 'SUPPORTED' if 'S' in s else 'INSUFFICIENT'
metrics={}
for arm in p['arms']:
 conf=collections.Counter();cls=collections.defaultdict(list);groups=collections.defaultdict(list);exprs=collections.defaultdict(list);claims=collections.defaultdict(list);family=collections.defaultdict(collections.Counter);loss=0.
 for r in src:
  id=r['id'];sid=r['sourceId'];g=group[sid];assert id==sid+f":{r['spanIndex']}:{r['claimIndex']}" and r['taskDigest']==v[sid]['taskDigest'] and r['spanId']==rr[sid]['spanIds'][r['spanIndex']] and r['claimKey']==rr[sid]['claimKeys'][r['claimIndex']]
  y=expected[id];b=preds[arm][id];z=raw[arm][id];mx=max(z);loss+=math.log(sum(math.exp(a-mx) for a in z))+mx-z['SOIU'.index(y)]
  conf[y+'->'+b]+=1;cls[y].append(y==b);groups[g['id']].append(y==b);exprs[sid].append(y==b);claims[(sid,r['claimIndex'])].append((r['spanIndex'],y,b))
  family[g['mechanism']].update(total=1,correct=int(y==b),substantiveTotal=int(y!='I'),substantiveCorrect=int(y!='I' and y==b))
 assert len(groups)==12 and len(exprs)==48 and len(claims)==480
 agg=collections.Counter()
 for k,c in claims.items():
  c.sort();y=[x[1] for x in c];b=[x[2] for x in c];assert len(c)==len(rr[k[0]]['spanIds'])
  agg.update(vectors=int(y==b),aggregates=int(aggregate(y)==aggregate(b)),conflicts=int(aggregate(y)=='CONFLICT'),conflictsRetained=int(aggregate(y)=='CONFLICT' and aggregate(b)=='CONFLICT'))
 metrics[arm]={'correct':sum(sum(x) for x in cls.values()),'total':1850,'substantiveCorrect':sum(sum(cls[k]) for k in 'SOU'),'substantiveTotal':138,'classes':{k:{'correct':sum(cls[k]),'total':len(cls[k])} for k in 'SOIU'},'macroRecall':sum(sum(cls[k])/len(cls[k]) for k in 'SOIU')/4,'conditionalCE':loss/1850,'confusion':dict(conf),**dict(agg),'exactGroups':sum(all(x) for x in groups.values()),'exactExpressions':sum(all(x) for x in exprs.values()),'families':{k:dict(x) for k,x in family.items()}}
pairs={}
for arm in ['unweighted','weighted']:
 c=collections.Counter()
 for id,y in expected.items():
  a=preds['base'][id];b=preds[arm][id];c.update(repaired=int(a!=y and b==y),introduced=int(a==y and b!=y),changed=int(a!=b),substantiveRepaired=int(y!='I' and a!=y and b==y),substantiveIntroduced=int(y!='I' and a==y and b!=y))
 assert metrics[arm]['correct']-metrics['base']['correct']==c['repaired']-c['introduced'];pairs[arm]=dict(c)
print(json.dumps({'schema':'dh-r55-adapt05-nonstrict-fresh-result/v1','status':'ACTUAL_NONSTRICT_BLIND_RESEARCH_EVALUATION_NOT_QUALIFIED','seal':seal,'referenceSHA256':sha(refpath),'referenceOriginalDisposition':'HOLD','metrics':metrics,'pairs':pairs,'newFitUpdates':0,'admitted':0,'qualification':'NOT_QUALIFIED','limits':'User authorized nonstrict research only; reference reviewer exposed to historical context, not fresh predictions. Original HOLD preserved; no strict blind or formal split qualification. Native four-label classification, not end-to-end workflow. No U training targets. No post-score tuning on this panel.'},indent=2))
