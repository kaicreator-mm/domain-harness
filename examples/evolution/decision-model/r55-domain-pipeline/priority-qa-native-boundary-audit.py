"""Read-only train candidate/actual receipt reconciliation; no new execution or admission."""
import collections as C, hashlib, json, pathlib, sys, zipfile
here=pathlib.Path(__file__).resolve().parent
qa,assignment=map(pathlib.Path,sys.argv[1:3]);roots=list(map(pathlib.Path,sys.argv[3:]))
assert len(roots)==3
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def digest(x):return sha(json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
def check(b,m):assert len(b)==m['bytes'] and sha(b)==m['sha256']
am=read(here/'gemini-train-qa-01-assignment-manifest.json')
for n,m in am['files'].items():check((assignment/n).read_bytes(),m)
assigned=read(assignment/'priority-visible-families.json')
root=read(qa/'manifest.json'); assert root['assignmentPackageSha256']==read(here/'gemini-train-qa-01-receipt.json')['assignment']['sha256']
d=qa/'priority-visible-review'; domains=['catalog','repair-quote','air-quality','education-learning']
results=[];rows=[];all_ids=set();total=C.Counter();matrix=C.Counter();risks=C.Counter()
for batch,srcroot in enumerate(roots,4):
 bn=f'BATCH-{batch:03}'
 assert sha((srcroot/'manifest.json').read_bytes())==am['rootSHA256s'][bn]
 for domain in domains:
  key=bn+'/'+domain; meta=root['deliverables']['priorityVisibleReviewSlices'][key]
  zpath=d/(bn+'-'+domain+'-qa01.zip');mp=d/(bn+'-'+domain+'-manifest.json')
  assert sha(mp.read_bytes())==meta['manifestSha256'];check(zpath.read_bytes(),{'sha256':meta['zipSha256'],'bytes':meta['zipBytes']})
  m=read(mp);assert m['batch']==bn and m['domain']==domain
  with zipfile.ZipFile(zpath) as z:
   assert z.read('manifest.json')==mp.read_bytes()
   assert set(z.namelist())==set(m['files'])|{'manifest.json'}
   for n,v in m['files'].items():check(z.read(n),v)
   candidates=json.loads(z.read('visible-decision-projection.json'))
  sp=srcroot/domain;sm=read(sp/'manifest.json')
  aa=[x for x in assigned if x['batch']==bn and x['domain']==domain]
  expected={cid:x for x in aa for cid in x['caseIds']}
  assert len(candidates)==len(expected)==meta['casesReviewed']
  assert {a['caseId'] for a in candidates}==set(expected)
  for n in ['inputs.json','decision-supervision.json']:check((sp/n).read_bytes(),sm['files'][n])
  original={r['id']:r for r in read(sp/'inputs.json')}
  source_labels={r['id']:r for r in read(sp/'decision-supervision.json')}
  native=None
  if domain!='catalog':
   np=here/f'gemini-b00{batch}-native-{domain}.json';native=read(np)
   assert native['manifestSHA256']==sha((sp/'manifest.json').read_bytes())
   outcomes={x['id']:x for x in native['outcomes']}
  counts=C.Counter();offsets=C.Counter()
  for a in candidates:
   cid=a['caseId'];r=original[cid];g=expected[cid];task=r['task'];q=task['question']
   assert cid not in all_ids and r['split']=='train';all_ids.add(cid)
   assert a['id']==cid and a['family']==r['family']==g['family'] and a['language']==r['language']
   assert a['sourceInputFileSha256']==g['inputFileSHA256']==sm['files']['inputs.json']['sha256']
   assert a['sourceOriginalSidecarSha256']==g['originalSidecarSHA256']==sm['files']['decision-supervision.json']['sha256']
   assert g['sourceManifestSHA256']==sha((sp/'manifest.json').read_bytes())
   assert a['canonicalVisibleTaskDigest']==digest(task)
   counts[a['disposition']]+=1
   if domain=='catalog':continue
   for e in a['verbatimEvidence']:
    if e['fieldPath']=='task.question':
     offsets['questionExact' if q[e['charStart']:e['charEnd']]==e['verbatim'] else 'questionMismatch']+=1
    else:offsets['typedDerivedRepresentationNotVerbatimSource']+=1
   assert source_labels[cid]['allowedToolOrRequestSelection']['action']=='ASK'
   request=task['request']
   # The classification below consumes typed visible fields only; native receipt is compared afterwards.
   if domain=='repair-quote':
    assert isinstance(request['intents'],list)
    gate='NATIVE_TYPED_INTENT_CARDINALITY' if len(request['intents'])!=1 else 'NATIVE_SINGLE_QUOTE_EVALUATION'
    if len(request['intents'])==1:assert request['intents']==['quote']
   elif domain=='air-quality':
    gate='NATIVE_REQUIRED_FIELD_CHECK' if 'scheme' not in request or 'requestedDay' not in request else 'NATIVE_OBSERVATION_ALIGNMENT'
   else:
    assert all(k in request for k in ('tenant','revision','topic','completed','questionId'))
    gate='NATIVE_PREREQUISITE_AND_ITEM_EVALUATION'
   outcome=outcomes[cid]
   assert outcome['caseDigest']==digest(r) and outcome['comparison']=='MATCH' and outcome.get('inputUnchanged',outcome.get('sourceUnchanged')) is True
   status=outcome['actualResult']['status'];disposition=a['nativeWorkflowDisposition']
   assert a['preCallClarificationRequired']==(disposition=='ASK')
   if disposition=='ASK':assert gate=='NATIVE_REQUIRED_FIELD_CHECK'
   matrix[(domain,gate,disposition,status)]+=1
   rows.append({'id':cid,'family':r['family'],'domain':domain,'batch':bn,'sourceTaskDigest':digest(task),'gate':gate,'authorDisposition':disposition,'priorActualNativeStatus':status,'priorActualReceiptSHA256':sha(np.read_bytes()),'modelResidualProven':False})
  total.update(counts);risks.update(offsets)
  results.append({'batch':bn,'domain':domain,'cases':len(candidates),'families':len(aa),'zipSHA256':meta['zipSha256'],'manifestSHA256':meta['manifestSha256'],'counts':dict(counts),'offsets':dict(offsets)})
assert len(all_ids)==1560 and len(rows)==360
out={'schema':'dh-r55-priority-qa-native-boundary-audit/v1','status':'PRIORITY_SOURCE_BOUND_NATIVE_BOUNDARY_CANDIDATES_NOT_QUALIFIED','slices':results,'priorityCasesBound':1560,'priorityFamiliesBound':780,'dispositions':dict(total),'nonCatalogCasesCompared':360,'typedGateAndPriorNativeStatus':[{'domain':d,'gate':g,'authorDisposition':a,'nativeStatus':s,'count':n} for (d,g,a,s),n in sorted(matrix.items())],'evidenceRisks':dict(risks),'rows':rows,'newNativeCalls':0,'modelCalls':0,'fitUpdates':0,'fitAuthorized':False,'admitted':0,'dev':'NOT_READ','heldout':'NOT_READ','limits':'Native receipt reconciliation, not new native execution or independent semantic seal. Typed gates are not proof that all natural-language intents are resolved. No posterior diff ledger parsed; source and candidate labels preserved. Catalog priority v1 only byte/source bound, superseded context v3 separately audited. No claim that missing parameter always needs a model.'}
print(json.dumps(out,ensure_ascii=False,indent=2))
