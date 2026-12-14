"""Verify actual train-only joint/atomic paired results; no evaluation read."""
import pathlib,json,hashlib,collections,sys
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1])
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def canon(x):return json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
p=read(h/'adapt05-atomic-protocol.json');ph=sha(h/'adapt05-atomic-protocol.json')
ref=read(h/'adapt05-atomic-train-reference.json')['rows'];assert sha(h/'adapt05-atomic-train-reference.json')==p['trainReferenceSHA256']
src={r['id']:r for r in read(h/'adapt05-atomic-inputs.json')['rows']};assert len(src)==32
g=read(d/'gpu-receipt.json');run=read(d/'local-run-receipt.json')
assert g['protocolSHA256']==ph and g['identity']==p['models'][0]['identity'] and g['baseAfter']==g['identity']['modelSHA256']
assert g['status']=='CONTROLLER_STOP' and g['attempts']==1 and g['final']['usedMiB']==0 and g['headroomMiB']>=1024 and g['gpuWallSeconds']<=300 and run['receipt']==g and run['controllerExit']==run['leaseExit']==0
for n,v in {**g['files'],**p['pins']}.items():assert sha(d/n)==v,n
j=d/'atomic-actual.jsonl';ev=[json.loads(l) for l in j.read_text().splitlines()];chain=ph
spent={k:0 for k in ['endpointCalls','modelCalls','completionTokens','promptTokens','exposures']}
for e in ev:
 x={k:v for k,v in e.items() if k!='hash'};assert x['previous']==chain and hashlib.sha256(canon(x)).hexdigest()==e['hash'];chain=e['hash']
 if x['kind']=='RESERVE':
  k=x['k'];assert type(x['n'])==int and x['n']>=0;spent[k]+=x['n'];assert spent[k]==x['total']<=p['caps'][k]
assert ev[0]['protocolSHA256']==ph and ev[-1]['kind']=='END' and ev[-1]['spent']==spent
def unique(k):
 xs=[e for e in ev if e['kind']==k];m={e['id']:e for e in xs};assert len(xs)==len(m);return m
a=unique('ATTEMPT');r=unique('RESPONSE');z=unique('RESULT');sk=unique('NOT_RUN');b=unique('TOKEN_BOUNDARY')
assert set(z)|set(sk)==set(src) and not set(z)&set(sk) and len(a)==spent['modelCalls'] and set(r)<=set(a)<=set(src)
for id,x in a.items():assert x['request']==src[id]['request']
for id,x in r.items():assert x['response']['usage']['prompt_tokens']==a[id]['promptTokens'] and x['response']['usage']['completion_tokens']<=src[id]['request']['max_tokens']
for id,x in z.items():
 if x['status']=='BOUND_UNVERIFIED':
  raw=r[id]['response']['choices'][0]['message']['content'];v=raw if src[id]['kind']=='atomic' else json.loads(raw);assert v==x['vectors']
boundary=collections.Counter();ids=collections.defaultdict(set)
for id,x in b.items():
 assert src[id]['kind']=='atomic' and set(x['variants'])==set('SOIU')
 v=x['variants'];ok=all(y['prefixExact'] and len(y['suffix'])==1 for y in v.values()) and len({y['suffix'][0] for y in v.values()})==4
 assert ok==x['singleDistinct']
 boundary['rows']+=1;boundary['singleDistinct']+=int(ok)
 for k,y in v.items():
  boundary['prefixExact']+=int(y['prefixExact']);boundary['singleToken']+=int(y['prefixExact'] and len(y['suffix'])==1)
  if y['prefixExact'] and len(y['suffix'])==1:ids[k].add(y['suffix'][0])
def pred(id):
 x=z.get(id,{});return x['vectors'] if x.get('status')=='BOUND_UNVERIFIED' else None
metrics={k:collections.Counter() for k in ['atomic','joint']};conf={k:collections.Counter() for k in metrics};paired=collections.Counter();details=[]
for x in ref:
 y=x['label'];av=pred(x['id']);jv=pred(x['sourceId']);jv=jv[x['spanIndex']][x['claimIndex']] if jv is not None else None
 for k,v in [('atomic',av),('joint',jv)]:
  metrics[k].update(positions=1,valid=int(v is not None),matched=int(v==y));metrics[k][y+'Total']+=1;metrics[k][y+'Matched']+=int(v==y);conf[k][y+'->'+str(v)]+=1
 paired.update(repaired=int(jv!=y and av==y),introduced=int(jv==y and av!=y),changed=int(jv!=av))
 details.append({**x,'atomic':av,'joint':jv})
assert len(details)==24 and metrics['atomic']['matched']-metrics['joint']['matched']==paired['repaired']-paired['introduced']
out={'schema':'dh-r55-adapt05-atomic-diagnostic/v1','status':'ACTUAL_TRAIN_ONLY_ATOMIC_JOINT_DIAGNOSTIC_NOT_QUALIFIED','protocolSHA256':ph,'journalSHA256':sha(j),'chainHead':chain,'spent':spent,'gpu':{'wallSeconds':g['gpuWallSeconds'],'peakMiB':g['peakMiB'],'finalMiB':g['final']['usedMiB']},'responses':len(r),'validOutputs':sum(x['status']=='BOUND_UNVERIFIED' for x in z.values()),'stop':ev[-1]['stop'],'boundary':dict(boundary),'labelTokenIds':{k:sorted(v) for k,v in ids.items()},'metrics':{k:dict(v) for k,v in metrics.items()},'confusion':{k:dict(v) for k,v in conf.items()},'paired':dict(paired),'details':details,'fitUpdates':0,'admitted':0,'evaluationLabelsRead':False,'limits':'Same eight previously accepted training expressions and 24 preselected balanced coordinates; no independent generalization or parameter effect. Atomic prompt changes visible claim count and output schema, not isolated tokenization effect. Native prefix probes exclude EOG and do not prove teacher-forced capture parity. Class-balanced weights candidate, not actual training or measured business cost.'}
print(json.dumps(out,indent=2))
