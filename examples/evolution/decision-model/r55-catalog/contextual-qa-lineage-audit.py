"""Audit returned candidate contracts without admitting training rows."""
import collections as C
import hashlib
import json
import pathlib
import sys
import zipfile

here=pathlib.Path(__file__).resolve().parent
qa,assignment=map(pathlib.Path,sys.argv[1:3])
roots=list(map(pathlib.Path,sys.argv[3:]))
assert len(roots)==3
sha=lambda b:hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_bytes())
def canon(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()
def check(raw,m):
    assert len(raw)==m['bytes'] and sha(raw)==m['sha256']
def evidence(x):
    if isinstance(x,dict):
        if all(k in x for k in ('fieldPath','verbatim','charStart','charEnd')):yield x
        for v in x.values():yield from evidence(v)
    elif isinstance(x,list):
        for v in x:yield from evidence(v)
q=read(here/'train-role-conflict-quarantine.json')
am=read(here.parent/'r55-domain-pipeline'/'gemini-train-qa-01-assignment-manifest.json')
for n,m in am['files'].items():check((assignment/n).read_bytes(),m)
root=read(qa/'manifest.json')
d=qa/'duplicate-groups'; dm=read(d/'manifest.json'); di=root['deliverables']['duplicateGroups']
assert sha((d/'manifest.json').read_bytes())==di['manifestSha256']
check((d/'duplicate-groups.zip').read_bytes(),{'sha256':di['zipSha256'],'bytes':di['zipBytes']})
assert dm['sourceAssignmentSha256']==am['files']['exact-typed-repeat-groups.json']['sha256']
with zipfile.ZipFile(d/'duplicate-groups.zip') as z:
    assert set(z.namelist())==set(dm['files'])|{'manifest.json'}
    assert z.read('manifest.json')==(d/'manifest.json').read_bytes()
    for n,m in dm['files'].items():check(z.read(n),m)
    groups=json.loads(z.read('exact-typed-repeat-groups-disposition.json'))
ag=read(assignment/'exact-typed-repeat-groups.json')
keys=lambda x:(x['domain'],x['typedPairFingerprint'])
by={keys(x):x for x in ag};assert len(by)==len(ag)==620
all_members=set();seen=set();contrasts=[];classes=C.Counter()
for g in groups:
    key=keys(g);assert key in by and key not in seen;seen.add(key);a=by[key]
    members=[g['canonicalRepresentativeCandidate']]+[r['familyId'] for r in g['retainedVariants']]
    assert len(set(members))==len(members)==g['memberCount']
    assert set(members)==set(a['families'])=={r['familyId'] for r in g['concreteEvidence']}
    assert g['redundantCountByFingerprint']==a['redundantCount']==len(members)-1
    assert not g['deletionPerformed'] and not g['splitChanged']
    for f in members:
        assert (g['domain'],f) not in all_members
        all_members.add((g['domain'],f))
    classes[g['semanticClassification']]+=1
    if g['semanticClassification']=='GENUINE_DECISION_CONTRAST':
        strata={r['stratum'] for r in g['concreteEvidence']}
        contrasts.append({'groupId':g['groupId'],'domain':g['domain'],'families':members,'strata':sorted(strata),'sameStratum':len(strata)==1})
assert seen==set(by) and len(all_members)==1363
# Check actual source context candidates; never parse posterior ledger for labels.
base=qa/'catalog-contextual-supervision-v3';m=read(base/'manifest.json')
check((base/m['summaryFile']['filename']).read_bytes(),{'sha256':m['summaryFile']['sha256'],'bytes':m['summaryFile']['bytes']})
assigned={a['family']:a for a in read(assignment/'priority-visible-families.json') if a['domain']=='catalog'}
holds={h['family']:h for b in q['batches'] for h in b['holds']}
counts=C.Counter();actions=C.Counter();focus=C.Counter();hold_overlap=C.Counter();evidence_counts=C.Counter();obligations=C.Counter();pairs={};seen=set();batches=[]
allowed_focus={'remaining','increment','largerRemaining','feasibility','budgetBoundary','clarifyCriterion'}
for b,path in zip(q['batches'],roots):
    name=f"BATCH-{b['batch']:03}"
    raw=path.read_bytes();assert sha(raw)==b['inputSHA256']
    src={r['id']:r for r in json.loads(raw)}
    info=m['batches'][name]; zp=base/info['zipFilename'];mp=base/(zp.stem+'-manifest.json')
    assert sha(mp.read_bytes())==info['manifestSha256']
    check(zp.read_bytes(),{'sha256':info['zipSha256'],'bytes':info['zipBytes']})
    bm=read(mp)
    with zipfile.ZipFile(zp) as z:
        assert set(z.namelist())==set(bm['files'])
        for n,meta in bm['files'].items():check(z.read(n),meta)
        rows=json.loads(z.read('catalog-contextual-supervision-v3.json'))
    assert {r['caseId'] for r in rows}==set(src) and len(rows)==len(src)
    for a in rows:
        cid=a['caseId'];r=src[cid];f=r['family'];task=r['task'];question=task['question'];bf=a['businessFocus']
        assert cid==a['id'] and cid not in seen;seen.add(cid)
        assert a['family']==f and a['language']==r['language'] and a['batch']==name and a['domain']=='catalog'
        assert cid in assigned[f]['caseIds']
        assert a['sourceInputFileSha256']==assigned[f]['inputFileSHA256']==b['inputSHA256']
        assert a['sourceOriginalSidecarSha256']==assigned[f]['originalSidecarSHA256']==b['supervisionSHA256']
        assert a['canonicalVisibleTaskDigest']==sha(canon(task))
        for e in evidence(a):
            evidence_counts['total']+=1
            if e['fieldPath']=='task.question' and 0<=e['charStart']<e['charEnd']<=len(question) and question[e['charStart']:e['charEnd']]==e['verbatim']:
                evidence_counts['exact']+=1
            else:evidence_counts['mismatch']+=1
        sig={k:v for k,v in a.items() if k not in ('id','caseId')}
        if f in pairs:assert pairs[f]==sig
        else:pairs[f]=sig
        counts[a['disposition']]+=1
        actions[bf['compatibleAction']]+=1;focus[bf['compatibleFocus']]+=1
        if bf['compatibleAction'] not in {'ASK','PROPOSE'}:counts['actionOutsideNativeContract']+=1
        if bf['compatibleFocus'] not in allowed_focus:counts['focusOutsideNativeContract']+=1
        if bf['compatibleAction']=='ASK' and (bf['compatibleFocus']!='clarifyCriterion' or bf['requestIds']):counts['askOutsideNativeContract']+=1
        if f in holds:hold_overlap[holds[f]['status']+'|'+a['disposition']]+=1
        for o in a['explicitContextualObligations']:obligations[o['obligationType']]+=1
    batches.append({'batch':name,'zipSHA256':info['zipSha256'],'manifestSHA256':info['manifestSha256'],'rows':len(rows)})
assert len(seen)==1200 and set(pairs)==set(assigned)
out={'schema':'dh-r55-contextual-qa-lineage-audit/v1','status':'SOURCE_BOUND_CANDIDATE_CONTRACT_HOLD','duplicateManifestSHA256':di['manifestSha256'],'duplicateZIP_SHA256':di['zipSha256'],'groupsBound':len(groups),'memberFamiliesBoundToAssignment':len(all_members),'redundantTypedFamilies':len(all_members)-len(groups),'classificationCounts':dict(classes),'claimedContrastGroups':contrasts,'sameStratumClaimedContrastGroups':sum(c['sameStratum'] for c in contrasts),'contextManifestSHA256':sha((base/'manifest.json').read_bytes()),'batches':batches,'contextRowsBound':len(seen),'contextFamiliesBound':len(pairs),'evidenceOffsets':dict(evidence_counts),'dispositionsAndContractRisks':dict(counts),'actions':dict(actions),'focuses':dict(focus),'existingHoldOverlap':dict(hold_overlap),'obligationTypes':dict(obligations),'fitAuthorized':False,'admitted':0,'modelCalls':0,'fitUpdates':0,'dev':'NOT_READ','heldout':'NOT_READ','limits':'Exact assignment membership is not a new fingerprint or semantic split seal. Context candidates are bound to visible source, not approved labels. Posterior files checksum only, not parsed or used. No mapping, source deletion, split change or hold release.'}
print(json.dumps(out,ensure_ascii=False,indent=2))
