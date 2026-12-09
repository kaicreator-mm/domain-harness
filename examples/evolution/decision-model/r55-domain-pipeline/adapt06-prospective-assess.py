"""Frozen author-controlled prospective diagnostic, not independent qualification."""
import pathlib,json,hashlib,csv,sys,math,collections
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
p=read(h/'adapt06-prospective-protocol.json');ph=sha(h/'adapt06-prospective-protocol.json')
assert p['scope']=='AUTHOR_PROSPECTIVE_DIAGNOSTIC' and not p['fitAuthorized']
for n,s in p['pins'].items():assert sha(h/n)==s,n
assert sha(h/'adapt06-prospective-reference.json')==p['referenceSHA256'] and sha(h/'adapt06-prospective-lineage.json')==p['lineageSHA256']
src=read(h/'adapt06-prospective-visible.json')['rows'];refs={r['id']:r for r in read(h/'adapt06-prospective-reference.json')['rows']}
groups=read(h/'adapt06-prospective-lineage.json')['groups']
assert len(src)==len(refs)==128 and len(groups)==16 and collections.Counter(r['label'] for r in refs.values())==dict.fromkeys('SOIU',32)
assert {k for g in groups for k in g['members']}==set(refs) and all(len(g['members'])==8 for g in groups)
meta=read(d/'render-meta.json');assert [m['id'] for m in meta]==[r['id'] for r in src]==list(refs)
for row in src:
 r=refs[row['id']];assert all(row[k]==r[k] for k in ['group','family','taskDigest'])
 assert 'label' not in row
C=p['costMatrix'];labels='SOIU'
result={};pred={};resources={};lengths=None
for arm in p['arms']:
 a=d/arm;r=read(a/'receipt.json');s=read(a/'start.json')
 assert r['status']=='PROSPECTIVE_DIAGNOSTIC_PASS' and r['arm']==s['arm']==arm and r['final']['usedMiB']==0 and r['prospectiveCalls']==128
 assert r['gpuSeconds']<=120 and s['protocolSHA256']==ph and s['renderMetaSHA256']==sha(d/'render-meta.json') and s['manifestSHA256']==sha(d/'manifest.txt') and s['binarySHA256']==sha(d/'scorer')
 assert s['adapterSHA256']==p['adapters'].get(arm) and s['scale']==('0' if arm=='base' else '1') and r['baseAfter']==p['modelSHA256']
 for n,z in r['files'].items():assert sha(a/n)==z,n
 rows=list(csv.DictReader((a/'scores.tsv').open(),delimiter='\t'));assert len(rows)==128
 pred[arm]={};scores={};lens=[]
 for row,m,x in zip(rows,meta,src):
  assert row['row']==m['captureId'] and m['id']==x['id']
  z=[float(row[k]) for k in labels];assert all(math.isfinite(v) for v in z)
  b=labels[max(range(4),key=lambda i:z[i])];assert b==row['labelArgmax']
  pred[arm][x['id']]=b;scores[x['id']]=z;lens.append(int(row['promptTokens']))
  assert 0<lens[-1]<=1022
 if lengths is None:lengths=lens
 else:assert lengths==lens
 def metric(selected):
  conf=collections.Counter();g=collections.defaultdict(list);c=collections.Counter();loss=0.;risk=0.;hard=0.
  for k in selected:
   t=refs[k];y=t['label'];b=pred[arm][k];z=scores[k];mx=max(z);ex=[math.exp(v-mx) for v in z];den=sum(ex);yi=labels.index(y);bi=labels.index(b)
   loss+=math.log(den)+mx-z[yi];risk+=sum(v/den*w for v,w in zip(ex,C[yi]));hard+=C[yi][bi]
   conf[y+'->'+b]+=1;c[y]+=1;g[t['group']].append(y==b)
  return {'total':len(selected),'correct':sum(conf[k+'->'+k] for k in labels),'classes':{k:{'correct':conf[k+'->'+k],'total':c[k]} for k in labels},'conditionalCE':loss/len(selected),'expectedSyntheticCost':risk/len(selected),'actualSyntheticCost':hard/len(selected),'confusion':dict(conf),'exactGroups':sum(all(v) for v in g.values()),'groups':len(g)}
 result[arm]={'all':metric(list(refs))}
 for f in ('SAME_CLAIM_NEW_EXPRESSION','CLAIM_NOT_IN_ADAPT06_FIT'):
  selected=[k for k,r in refs.items() if r['family']==f];assert len(selected)==64
  result[arm][f]=metric(selected)
 resources[arm]={'gpuSeconds':r['gpuSeconds'],'peakMiB':r['peakMiB'],'finalMiB':0,'scoresSHA256':sha(a/'scores.tsv'),'receiptSHA256':sha(a/'receipt.json')}
pairs={}
for arm in ('ordinary','cost'):
 z=collections.Counter()
 for k,r in refs.items():
  t=r['label'];x=pred['base'][k];y=pred[arm][k];z.update(repaired=int(x!=t and y==t),introduced=int(x==t and y!=t),changed=int(x!=y))
 assert result[arm]['all']['correct']-result['base']['all']['correct']==z['repaired']-z['introduced']
 pairs[arm]=dict(z)
out={'schema':'dh-r55-adapt06-prospective-author-control-result/v1','status':'ACTUAL_PROSPECTIVE_SYNTHETIC_DIAGNOSTIC_NOT_QUALIFIED','protocolSHA256':ph,'metrics':result,'pairs':pairs,'resources':resources,'promptTokenRange':[min(lengths),max(lengths)],'nativeCalls':384,'fitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Author-generated labels and new expressions from same catalog domain; distinct groups, four claim identities not present in ADAPT06 fit, not unseen to base model or formal independent generalization. Synthetic costs not actual business losses. No tuning or further fit on panel.'}
print(json.dumps(out,indent=2))
