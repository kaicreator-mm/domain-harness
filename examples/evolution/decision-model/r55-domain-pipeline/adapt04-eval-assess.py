"""Seal both actual journals before access to independent reference; score fixed denominators."""
import pathlib,json,hashlib,sys,collections
h=pathlib.Path(__file__).resolve().parent;root=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(o):return hashlib.sha256(json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
p=read(h/'adapt04-eval-protocol.json');ph=sha(h/'adapt04-eval-protocol.json')
pack=read(h/'adapt04-eval-inputs.json')['rows'];source=read(h/'adapt04-sealed/evaluation-visible-requests.json')['rows']
assert sha(h/'adapt04-sealed/evaluation-visible-requests.json')==p['sourceRequestsSHA256']
assert pack==[{**r,'m':r['shape'][0],'n':r['shape'][1]} for r in source]
src={r['id']:r for r in pack};assert len(src)==48
def verify(arm):
 d=root/arm;g=read(d/'gpu-receipt.json');run=read(d/'local-run-receipt.json');j=d/'eval-actual.jsonl';e=[json.loads(l) for l in j.read_text().splitlines()]
 assert g['arm']==arm and g['protocolSHA256']==ph==e[0]['protocolSHA256'] and e[0]['arm']==arm
 assert g['identity']==p['models'][0]['identity'] and g['baseAfter']==g['identity']['modelSHA256'] and g['adapterAfter']==p['adapterSHA256']
 assert run['receipt']==g and run['controllerExit']==run['leaseExit']==0
 assert g['status']=='CONTROLLER_STOP' and g['attempts']==1 and g['final']['usedMiB']==0 and g['headroomMiB']>=1024 and g['gpuWallSeconds']<=300
 for n,v in g['files'].items():assert sha(d/n)==v,n
 for n,v in p['pins'].items():assert sha(d/n)==v,n
 spent={k:0 for k in ['endpointCalls','modelCalls','completionTokens','promptTokens','exposures']};chain=ph
 for entry in e:
  row={k:v for k,v in entry.items() if k!='hash'};assert row['previous']==chain and digest(row)==entry['hash'];chain=entry['hash']
  if row['kind']=='RESERVE':
   k=row['k'];assert k in spent and type(row['n'])==int and row['n']>=0
   spent[k]+=row['n'];assert spent[k]==row['total']<=p['caps'][k]
 assert e[-1]['kind']=='END' and e[-1]['spent']==spent
 states=[x['state'] for x in e if x['kind']=='ADAPTER_STATE'];assert len(states)==1
 state=states[0];assert (state==[] if arm=='base' else len(state)==1 and state[0]['scale']==1 and pathlib.Path(state[0]['path']).name=='adapter.gguf')
 def unique(k):
  xs=[x for x in e if x['kind']==k];m={x['id']:x for x in xs};assert len(m)==len(xs);return m
 a=unique('ATTEMPT');r=unique('RESPONSE');z=unique('RESULT');sk=unique('NOT_RUN');assert set(z)|set(sk)==set(src) and not set(z)&set(sk)
 assert set(a)<=set(src) and set(r)<=set(a) and len(a)==spent['modelCalls']
 for id,x in a.items():assert x['request']==src[id]['request']
 for id,x in r.items():assert x['response']['usage']['prompt_tokens']==a[id]['promptTokens']
 for id,x in z.items():
  if x['status']=='BOUND_UNVERIFIED':
   v=json.loads(r[id]['response']['choices'][0]['message']['content']);assert v==x['vectors'] and len(v)==src[id]['m'] and all(len(s)==src[id]['n'] and set(s)<=set('SOIU') for s in v)
 return {'journalSHA256':sha(j),'chainHead':chain,'receiptSHA256':sha(d/'gpu-receipt.json'),'spent':spent,'responses':len(r),'valid':sum(x['status']=='BOUND_UNVERIFIED' for x in z.values()),'stop':e[-1]['stop'],'gpuSeconds':g['gpuWallSeconds'],'peakMiB':g['peakMiB'],'finalMiB':g['final']['usedMiB'],'state':state},z
results={};pred={}
for arm in p['arms']:results[arm],pred[arm]=verify(arm)
seal={'protocolSHA256':ph,'arms':results,'referenceAccess':'NOT_READ_DURING_INFERENCE'}
if sys.argv[2]=='seal':
 print(json.dumps(seal,indent=2));sys.exit(0)
assert sys.argv[2]=='score';assert read(root/'output-seal.json')==seal
ref=pathlib.Path(sys.argv[3]);assert sha(ref)==p['referenceSHA256'];rr=read(ref);refs={x['id']:x for x in rr['rows']};assert set(refs)==set(src)
def ag(v):
 s=set(v)
 if 'S' in s and 'O' in s:return 'CONFLICT'
 if 'O' in s or 'U' in s:return 'UNRESOLVED'
 return 'SUPPORTED' if 'S' in s else 'INSUFFICIENT'
def blank():return collections.Counter()
metrics={};vectors={}
for arm,z in pred.items():
 total=blank();by=collections.defaultdict(blank);groups=collections.defaultdict(list);conf=collections.Counter();vmap={}
 for id,r in refs.items():
  assert r['taskDigest']==src[id]['taskDigest'] and r['disposition']=='ACCEPT_SOURCE'
  expected=r['vectors'];assert len(expected)==src[id]['m'] and all(len(s)==10 and set(s)<=set('SOIU') for s in expected)
  assert len(r['spanIds'])==len(expected) and len(r['claimKeys'])==10
  x=z.get(id,{});valid=x.get('status')=='BOUND_UNVERIFIED';got=x['vectors'] if valid else ['?'*10]*len(expected)
  group=id.rsplit('-',2)[0];kind='role' if int(group.rsplit('-',1)[1])<=6 else 'scope'
  ds=[total,by[kind]];exact=got==expected;groups[group].append(exact)
  for t in ds:t.update(expressions=1,validExpressions=int(valid),exactExpressions=int(exact))
  for i in range(10):
   a=[s[i] for s in expected];b=[s[i] for s in got]
   for t in ds:t.update(claims=1,vectorMatched=int(a==b),aggregateMatched=int(valid and ag(a)==ag(b)),conflicts=int(ag(a)=='CONFLICT'),conflictsRetained=int(valid and ag(a)=='CONFLICT' and ag(b)=='CONFLICT'))
   for j,(u,w) in enumerate(zip(a,b)):
    for t in ds:t.update(spans=1,matched=int(u==w),substantive=int(u!='I'),substantiveMatched=int(u!='I' and u==w),falseSupport=int(u=='I' and w=='S'),missedOpposition=int(u=='O' and w=='I'),reversedOpposition=int(u=='O' and w=='S'))
    conf[u+'->'+w]+=1;vmap[(id,i,j)]=(u,w)
 assert total['spans']==1690 and total['claims']==480 and len(groups)==12 and all(len(v)==4 for v in groups.values())
 metrics[arm]={'total':dict(total),'families':{k:dict(v) for k,v in by.items()},'wholeGroupsExact':sum(all(v) for v in groups.values()),'confusion':dict(conf)};vectors[arm]=vmap
paired=collections.Counter()
for k,(y,b) in vectors['base'].items():
 yy,a=vectors['adapted'][k];assert y==yy
 paired.update(repaired=int(y!=b and y==a),introduced=int(y==b and y!=a),changed=int(b!=a),unchanged=int(b==a),substantiveRepaired=int(y!='I' and y!=b and y==a),substantiveIntroduced=int(y!='I' and y==b and y!=a))
assert metrics['adapted']['total']['matched']-metrics['base']['total']['matched']==paired['repaired']-paired['introduced']
print(json.dumps({'schema':'dh-r55-adapt04-matched-fresh-result/v1','status':'ACTUAL_MATCHED_WITHIN_FAMILY_DIAGNOSTIC_NOT_QUALIFIED','seal':seal,'referenceSHA256':sha(ref),'metrics':metrics,'paired':dict(paired),'retention':'NOT_RUN','nativeBusiness':'NOT_RUN','fitUpdates':0,'qualification':'NOT_QUALIFIED','limits':'Fresh within-family evaluation only. Eight training expressions, one fixed adapter, no tuning on reference. No cross-mechanism, retention or product qualification.'},indent=2))
