"""Exact same-visible local MiniCPM portfolio assessor, fixed 48-row denominator."""
import pathlib,json,hashlib,sys,collections
h=pathlib.Path(__file__).resolve().parent;d=pathlib.Path(sys.argv[1]);model=sys.argv[2]
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def digest(x):return hashlib.sha256(json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
p=read(h/'residual01-portfolio-protocol.json');pack=read(h/'residual01-portfolio-inputs.json')
profile=next(x for x in p['models'] if x['id']==model)
j=d/'portfolio-actual.jsonl';e=[json.loads(l) for l in j.read_text().splitlines()]
g=read(d/'gpu-receipt.json');run=read(d/'local-run-receipt.json')
ph=sha(h/'residual01-portfolio-protocol.json');assert g['protocolSHA256']==ph==e[0]['protocolSHA256']
assert e[0]['modelId']==model and e[0]['previousJournalSHA256']==p['previousJournalSHA256']
assert g['identity']==profile['identity'];assert g['baseAfter']==g['identity']['modelSHA256']
assert run['receipt']==g
for n,v in g['files'].items():assert sha(d/n)==v,n
for n,v in p['pins'].items():assert sha(d/n)==v,n
chain=ph;spent={k:0 for k in ['endpointCalls','modelCalls','completionTokens','promptTokens','exposures']}
for entry in e:
 row={k:v for k,v in entry.items() if k!='hash'}
 assert row['previous']==chain and digest(row)==entry['hash'];chain=entry['hash']
 if row['kind']=='RESERVE':
  k=row['k'];assert k in spent and isinstance(row['n'],int) and row['n']>=0
  spent[k]+=row['n'];assert spent[k]==row['total']<=p['caps'][k]
assert e[-1]['kind']=='END' and e[-1]['spent']==spent
def unique(events,kind):
 xs=[x for x in events if x['kind']==kind];m={x['id']:x for x in xs};assert len(xs)==len(m);return m
src={r['id']:r for r in pack['rows']};assert len(src)==48
attempts=unique(e,'ATTEMPT');responses=unique(e,'RESPONSE');results=unique(e,'RESULT');skips=unique(e,'NOT_RUN')
assert set(results)|set(skips)==set(src) and not set(results)&set(skips)
assert set(attempts)<=set(src) and set(responses)<=set(attempts);assert len(attempts)==spent['modelCalls']
for id,a in attempts.items():assert a['request']==src[id]['request']
for id,r in responses.items():
 assert r['response']['usage']['prompt_tokens']==attempts[id]['promptTokens']
 assert r['response']['usage']['completion_tokens']<=160
for id,r in results.items():
 if r['status']=='BOUND_UNVERIFIED':
  z=responses[id]['response'];v=json.loads(z['choices'][0]['message']['content']);assert v==r['vectors'] and z['choices'][0]['finish_reason']=='stop'
  assert len(v)==src[id]['m'] and all(len(s)==src[id]['n'] and set(s)<=set('SOIU') for s in v)
resourcePass=g['status']=='CONTROLLER_STOP' and g['attempts']==1 and g['final']['usedMiB']==0 and g['gpuWallSeconds']<=300 and g['headroomMiB']>=1024 and run['controllerExit']==run['leaseExit']==0
ref=read(h/'residual01-independent-reference.json');inputs=read(h/'residual01-model-diagnostic-inputs.json')
assert sha(h/'residual01-independent-reference.json')=='f8dd3fe3df3b4584482cfb7beab636abbfdf5bc668672ad24ffa52845fee6966'
refs={r['id']:r for r in ref['rows']};allresults=results
code={'S':'SUPPORT','O':'OPPOSE','I':'IRRELEVANT','U':'UNCERTAIN'}
def aggregate(xs):
 s=set(xs)
 if 'SUPPORT' in s and 'OPPOSE' in s:return 'CONFLICT'
 if 'OPPOSE' in s or 'UNCERTAIN' in s:return 'UNRESOLVED'
 return 'SUPPORTED' if 'SUPPORT' in s else 'INSUFFICIENT'
def blank():return collections.Counter()
total=blank();domains=collections.defaultdict(blank);observed=blank();conf=collections.Counter();rows=[];bygroup=collections.defaultdict(list)
for r in inputs['rows']:
 id=r['id'];x=refs[id];assert x['taskDigest']==r['taskDigest']
 assert x['spanIds']==[s['id'] for s in r['modelInput']['spans']]
 assert [c['key'] for c in x['claims']]==[c.get('claimKey',c.get('claimId')) for c in r['modelInput']['claims']]
 z=allresults.get(id,{});valid=z.get('status')=='BOUND_UNVERIFIED';v=z.get('vectors',[])
 if valid:assert len(v)==len(x['spanIds']) and all(len(s)==len(x['claims']) for s in v)
 dst=[total,domains[r['modelInput']['domain']]]+([observed] if valid else [])
 for t in dst:t.update(expressions=1,validExpressions=int(valid))
 exact=True
 for i,c in enumerate(x['claims']):
  exp=c['labels'];got=[code[s[i]] for s in v] if valid else ['INVALID_OR_NOT_RUN']*len(exp)
  ok=got==exp;exact=exact and ok
  for t in dst:
   t.update(claims=1,spans=len(exp),vectorMatched=int(ok),aggregateMatched=int(valid and aggregate(got)==c['assessment']),conflicts=int(c['assessment']=='CONFLICT'),conflictsRetained=int(valid and c['assessment']=='CONFLICT' and aggregate(got)=='CONFLICT'))
   for a,b in zip(exp,got):t.update(spanMatched=int(a==b),substantive=int(a!='IRRELEVANT'),substantiveMatched=int(a!='IRRELEVANT' and a==b),nullMatched=int(a=='IRRELEVANT'))
  for a,b in zip(exp,got):conf[a+'->'+b]+=1
 bygroup[x['causalGroupId']].append(bool(exact))
 rows.append({'id':id,'status':z.get('status','NOT_RUN'),'allExact':bool(exact),'source':model})
assert total['expressions']==48 and total['claims']==360 and total['spans']==820
assert len(bygroup)==12 and all(len(v)==4 for v in bygroup.values())
out={'schema':'dh-r55-residual01-portfolio-assessment/v1','status':'DIAGNOSTIC_NOT_QUALIFIED','modelId':model,'protocolSHA256':ph,'journalSHA256':sha(j),'chainHead':chain,'resourcePass':resourcePass,'spent':spent,'gpu':{'wallSeconds':g['gpuWallSeconds'],'peakMiB':g['peakMiB'],'finalMiB':g['final']['usedMiB']},'attempts':len(attempts),'responses':len(responses),'valid':sum(r['status']=='BOUND_UNVERIFIED' for r in results.values()),'stop':e[-1]['stop'],'total':dict(total),'observedOnly':dict(observed),'domains':{k:dict(v) for k,v in domains.items()},'wholeGroupsExact':sum(all(v) for v in bygroup.values()),'confusion':dict(conf),'rows':rows,'fitAuthorized':False,'admitted':0,'nativeCalls':0,'dev':'NOT_READ','heldout':'NOT_READ','limits':'Same fixed source-only selected diagnostic panel, model-specific templates/tokenizers/quantization; not formal evaluation or parameter effect.'}
print(json.dumps(out,ensure_ascii=False,indent=2))
