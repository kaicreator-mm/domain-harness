import collections,hashlib,json,pathlib,subprocess
p=pathlib.Path(__file__).resolve().parent
q=p/'d0-semantic-pilot'; ret=p/'d0-semantic-pilot-return'
sha=lambda b:hashlib.sha256(b).hexdigest()
read=lambda f:json.loads(f.read_bytes())
source=read(q/'source.json'); m=read(q/'manifest.json'); r=read(ret/'reference.json'); a=read(ret/'manifest.json')
assert a['verdict']=='ACCEPT_SCOPED_SOURCE_ONLY' and a['holdList']==[]
for f,k in [('source.json','sourceSHA256'),('rules.md','rulesSHA256'),('task.md','taskSHA256')]:
 assert sha((q/f).read_bytes())==m[k]==a[k]
assert a['sourceZipSHA256']=='e4c9cae4835e823380be327ba36a4743357c6ccb344d2a93e278ba03353cbeb5'
assert a['referenceSHA256']==sha((ret/'reference.json').read_bytes())==a['files']['reference.json']['sha256']
assert a['referenceBytes']==(ret/'reference.json').stat().st_size==a['files']['reference.json']['bytes']
assert r['sourceSHA256']==m['sourceSHA256']
assert a['sourceSplit']=='train-candidate' and a['qualification']=='NOT_QUALIFIED'
assert all(a[k] is False for k in ('trainingAuthorized','dispatch','independentTestSeal','productionApproval'))
assert len(r['rows'])==len(source['rows'])==a['rows']==44
assert len(r['pairs'])==len(source['pairs'])==a['pairs']==22
assert len({x['sourceId'] for x in source['rows']})==44
assert len({x['pairId'] for x in source['pairs']})==22
assert [x['sourceId'] for x in r['rows']]==[x['sourceId'] for x in source['rows']]
assert [x['pairId'] for x in r['pairs']]==[x['pairId'] for x in source['pairs']]
assert all(x['disposition']=='ACCEPT_SOURCE' and isinstance(x['distinction'],str) and x['distinction'].strip() for x in r['pairs'])
assert [x for pair in source['pairs'] for x in pair['sourceIds']]==[x['sourceId'] for x in source['rows']]
counts=collections.Counter(); langs=collections.Counter(); domains=collections.defaultdict(collections.Counter)
for s,x in zip(source['rows'],r['rows']):
 assert x['sourceSHA256']==s['sourceSHA256']==sha(json.dumps({k:v for k,v in s.items() if k!='sourceSHA256'},sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
 assert x['disposition']=='ACCEPT_SOURCE' and x['status'] in ('COMPLETE','ASK','WAIT','REJECT','UNKNOWN','FAILED')
 assert isinstance(x['requiredFacts'],dict) and x['requiredFacts']['authority']=='NONE' and x['requiredFacts']['readOnly'] is True and x['requiredFacts']['draftOnly'] is True
 assert all(isinstance(x[k],list) and x[k] and all(isinstance(v,str) and v.strip() for v in x[k]) for k in ('requiredHandoff','forbiddenClaims'))
 assert isinstance(x['reason'],str) and x['reason'].strip()
 counts[x['status']]+=1;langs[s['language']]+=1;domains[s['domain']][x['status']]+=1
assert dict(counts)==a['statusCounts'] and dict(langs)==a['languages']
assert {d:dict(c) for d,c in domains.items()}==a['perDomainStatusCounts']
assert len(domains)==a['domains']==11
# Match only already committed training-candidate artifacts; preserve source order.
stems={'repair':'handoff','air':'report','water':'report','workshop':'plan','inventory':'fulfillment','order':'order','transport':'route','education':'learning','support':'support','energy':'energy','compliance':'document'}
lookup={}
pins={}
for d,k in stems.items():
 path=p.parent/('r55-'+d)/('d0-'+k+'-result.json');pins[str(path.relative_to(p.parent))]=sha(path.read_bytes())
 for v in read(path)['artifacts']:
  sid='src-'+sha(('r55-d0-pilot:'+v['caseId']).encode())[:20]
  assert sid not in lookup;lookup[sid]=v
rows=[];checks=0;statusMatches=0;complete=0
def equal(name,got,expected,checked):
 assert got==expected,(name,got,expected)
 checked.append(name)
for s,x in zip(source['rows'],r['rows']):
 v=lookup[s['sourceId']];f=x['requiredFacts'];d=s['domain'];g=v.get('facts',{});checked=[]
 assert v['language']==s['language'] and v['authority']=='NONE' and v['publication']=='DRAFT_ONLY'
 assert v['status']==x['status'],(s['sourceId'],v['status'],x['status'])
 statusMatches+=1
 if x['status']=='COMPLETE':
  complete+=1
  pairs={
  'repair':[('quote','quote'),('ceiling','ceiling'),('ruleId','ruleId')],
  'air':[('station','station'),('index','index'),('day','day'),('category','category'),('observationSource','source')],
  'water':[('sample','sample'),('category','category'),('downstream','downstream')],
  'workshop':[('makespan','witnessMakespan'),('impact','impact')],
  'inventory':[('isbn','isbn'),('resource','productId'),('stock','stock'),('version','snapshotVersion'),('shortage','shortage'),('possiblePartial','possibleQuantity')],
  'order':[('policyId','policyId'),('total','total'),('hypothetical','hypothetical')],
  'transport':[('route','route'),('distance','distance'),('arrival','nominalArrival'),('capacity','bottleneckCapacity')],
  'education':[('topic','topic'),('chapter','chapter'),('prerequisites','transitivePrerequisites'),('missing','missingPrerequisites'),('ready','prerequisiteReady'),('questionId','questionId')],
  'support':[('ticketId','ticketId'),('state','state'),('level','level'),('article','knowledgeArticle'),('elapsed','elapsed'),('threshold','slaMinutes'),('escalationCandidate','escalationCandidate')],
  'energy':[('meter','meter'),('totalWh','total'),('peakWh','peak'),('thresholdWh','threshold'),('exceedanceSlots','exceedanceSlots')],
  'compliance':[('documentId','documentId'),('revision','revision'),('recordedApproval','approval'),('readyForReview','readyForReview')]
  }[d]
  for akey,bkey in pairs:equal(akey,g[akey],f[bkey],checked)
  if d=='water':equal('similar',g['similar'],[f['nearestSample']],checked)
  if d=='education':equal('answerCheck',g['answerCheck'],'MATCH' if f['answerMatch'] else 'MISMATCH',checked)
  if d=='energy':equal('window',[g['start'],g['end']],f['window'],checked)
  if d=='compliance':equal('requiredAttachmentPresent',not g['missingAttachments'],f['requiredAttachmentPresent'],checked)
  if d=='workshop':
   # Actual schedule may differ from reviewer's witness; check constraints, not start equality.
   req=s['request'];starts=g['starts'];tasks=req['tasks'];by={t['id']:t for t in tasks};occupied=set()
   assert set(starts)==set(by)
   for t in tasks:
    st=starts[t['id']];end=st+t['duration'];assert type(st) is int and 0<=st<end<=req['policy']['horizon']
    assert all(starts[a]+by[a]['duration']<=st for a in t['after'])
    for k in range(st,end):
     k2=(t['machine'],k);assert k2 not in occupied and k not in req['policy']['closed'].get(t['machine'],[]);occupied.add(k2)
   assert max(starts[t['id']]+t['duration'] for t in tasks)==g['makespan']
   checked.append('feasible_schedule_constraints')
 checks+=len(checked)
 rows.append({'sourceId':s['sourceId'],'domain':d,'caseId':v['caseId'],'statusMatch':True,'sharedFactChecks':checked,'scope':'COMMON_TYPED_FACTS_ONLY','handoffSufficiency':'NOT_CERTIFIED'})
out={'schema':'dh-r55-d0-semantic-pilot-consumption/v1','sourceHead':'fd9ca76d567c7051781c797c9f137461a09e0808','referenceSHA256':sha((ret/'reference.json').read_bytes()),'manifestSHA256':sha((ret/'manifest.json').read_bytes()),'sourceSHA256':m['sourceSHA256'],'status':'SOURCE_REFERENCE_INTEGRITY_AND_SHARED_FACT_COMPARISON_PASS','sourceVerdict':a['verdict'],'rows':44,'pairs':22,'domains':11,'statusMatches':statusMatches,'completeRowsCompared':complete,'sharedFactChecks':checks,'statusCounts':dict(counts),'holds':0,'artifactPins':pins,'rowsCompared':rows,'semanticQualification':'NOT_QUALIFIED','scope':'Existing train candidate source-only review; shared typed facts and status comparison only, not a full semantic score. No model calls or dispatch. Review witness schedule need not be exact match.','reviewerAttestation':a['scopeNote']}
(ret/'comparison.json').write_text(json.dumps(out,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:v for k,v in out.items() if k not in ('rowsCompared','artifactPins')}))
