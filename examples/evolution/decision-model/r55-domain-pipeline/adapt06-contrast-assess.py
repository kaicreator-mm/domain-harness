"""Author-control paired diagnostic. Never consumes the prior scored panel."""
import pathlib,json,hashlib,csv,sys,math,collections
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt06-contrast-protocol.json');ph=sha(h/'adapt06-contrast-protocol.json')
assert p['scope']=='AUTHOR_CONTROL_DIAGNOSTIC' and not p['fitAuthorized']
for n,s in p['pins'].items():assert sha(h/n)==s,n
assert sha(h/'adapt06-author-reference.json')==p['referenceSHA256'] and sha(h/'adapt06-lineage.json')==p['lineageSHA256']
src=read(h/'adapt06-visible.json')['rows'];refs={r['id']:r for r in read(h/'adapt06-author-reference.json')['rows']}
groups=read(h/'adapt06-lineage.json')['groups'];assert len(src)==256 and len(refs)==128 and len(groups)==16
assert collections.Counter(r['label'] for r in refs.values())==dict.fromkeys('SOIU',32)
pairs=collections.defaultdict(dict)
for r in src:
 a=refs[r['coordinate']];assert r['group']==a['group'] and r['stratum']==a['stratum'] and r['taskDigest']==a['taskDigest']
 assert r['format'] not in pairs[r['coordinate']];pairs[r['coordinate']][r['format']]=r['request']
for k,v in pairs.items():
 assert set(v)=={'raw','described'}
 x,y=[v[z] for z in ('raw','described')]
 assert {k:v for k,v in x.items() if k!='messages'}=={k:v for k,v in y.items() if k!='messages'} and x['messages'][0]==y['messages'][0]
 a,b=[json.loads(z['messages'][1]['content']) for z in (x,y)]
 ac,bc=a.pop('claim'),b.pop('claim')
 assert a==b and ac['claimKey']==refs[k]['claimKey'] and 'meaning' in bc and ac['claim']['kind']==bc['kind']
 if 'id' in ac['claim']:assert ac['claim']['id']==bc['id']
meta=read(d/'render-meta.json');assert [m['id'] for m in meta]==[r['id'] for r in src]
result={};allpred={};resources={}
for arm in p['arms']:
 a=d/arm;r=read(a/'receipt.json');s=read(a/'start.json')
 assert r['status']=='CONTRAST_DIAGNOSTIC_PASS' and r['arm']==s['arm']==arm and r['final']['usedMiB']==0 and r['freshEvaluationCalls']==0
 assert r['gpuSeconds']<=120 and s['protocolSHA256']==ph and s['renderMetaSHA256']==sha(d/'render-meta.json') and s['manifestSHA256']==sha(d/'manifest.txt') and s['binarySHA256']==sha(d/'scorer')
 assert s['adapterSHA256']==p['adapters'].get(arm) and r['baseAfter']=='ec2d5801640099e97d8d7e8003ad4d81f336e757811f03a26173dddf386602fd'
 for n,z in r['files'].items():assert sha(a/n)==z,n
 rows=list(csv.DictReader((a/'scores.tsv').open(),delimiter='\t'));assert len(rows)==256
 allpred[arm]={};scores={}
 for row,m,x in zip(rows,meta,src):
  assert row['row']==m['captureId'] and m['id']==x['id']
  z=[float(row[k]) for k in 'SOIU'];assert all(math.isfinite(v) for v in z)
  b='SOIU'[max(range(4),key=lambda i:z[i])];assert b==row['labelArgmax']
  allpred[arm][x['id']]=b;scores[x['id']]=z
 def metric(selected,fmt):
  conf=collections.Counter();g=collections.defaultdict(list);c=collections.Counter();loss=0.
  for k in selected:
   t=refs[k];y=t['label'];i=k+':'+fmt;b=allpred[arm][i];z=scores[i];mx=max(z);loss+=math.log(sum(math.exp(v-mx) for v in z))+mx-z['SOIU'.index(y)]
   conf[y+'->'+b]+=1;c[y]+=1;g[t['group']].append(y==b)
  return {'total':len(selected),'correct':sum(conf[k+'->'+k] for k in 'SOIU'),'classes':{k:{'correct':conf[k+'->'+k],'total':c[k]} for k in 'SOIU'},'conditionalCE':loss/len(selected),'confusion':dict(conf),'exactGroups':sum(all(x) for x in g.values()),'groups':len(g)}
 result[arm]={}
 for fmt in ('raw','described'):
  result[arm][fmt]={'all':metric(list(refs),fmt),'candidate':metric([k for k,r in refs.items() if r['stratum']=='AUTHOR_TRAIN_CANDIDATE'],fmt),'diagnostic':metric([k for k,r in refs.items() if r['stratum']=='AUTHOR_CONTROL_DIAGNOSTIC'],fmt)}
 resources[arm]={'gpuSeconds':r['gpuSeconds'],'peakMiB':r['peakMiB'],'finalMiB':0,'scoresSHA256':sha(a/'scores.tsv')}
def compare(a,af,b,bf):
 c=collections.Counter()
 for k,r in refs.items():
  x=allpred[a][k+':'+af];y=allpred[b][k+':'+bf];t=r['label']
  c.update(repaired=int(x!=t and y==t),introduced=int(x==t and y!=t),changed=int(x!=y))
 return dict(c)
out={'schema':'dh-r55-adapt06-contrast-result/v1','status':'ACTUAL_AUTHOR_CONTROL_DIAGNOSTIC_NOT_QUALIFIED','protocolSHA256':ph,'metrics':result,'pairedFormatEffect':{a:compare(a,'raw',a,'described') for a in p['arms']},'pairedAdapterEffect':{f:compare('base',f,'weighted',f) for f in ('raw','described')},'resources':resources,'nativeCalls':512,'fitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Balanced author-constructed contrasts, not independent labels or broad domain validation. Format pair changes wrapper and meaning together, not isolated lexical effect. No scored ADAPT05 request replay or parameter tuning.'}
print(json.dumps(out,indent=2))
