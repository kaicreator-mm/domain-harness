"""Read-only train-source candidate audit. Never author or import supervision."""
import collections as C
import hashlib
import json
import pathlib
import sys
import zipfile

here = pathlib.Path(__file__).resolve().parent
qa = pathlib.Path(sys.argv[1])
roots = [pathlib.Path(x) for x in sys.argv[2:]]
assert len(roots) == 6
sha = lambda b: hashlib.sha256(b).hexdigest()
def read(p): return json.loads(p.read_bytes())
def check(data, meta):
    assert len(data) == meta['bytes'] and sha(data) == meta['sha256']
q = read(here / 'train-role-conflict-quarantine.json')
pipeline = here.parent / 'r55-domain-pipeline'
inventory = read(here / 'polarity-complementary-inventory.json')
input_hashes = [read(pipeline/'gemini-b001-delivery-manifest.json')['files']['catalog/inputs.json']['sha256'],
                read(pipeline/'gemini-b002-catalog-fix-domain-manifest.json')['files']['inputs.json']['sha256'],
                inventory['batches'][0]['inputSHA256']] + [b['inputSHA256'] for b in q['batches']]
source = {}
early = []
for i, p in enumerate(roots):
    raw = p.read_bytes()
    assert sha(raw) == input_hashes[i]
    pairs = C.defaultdict(list)
    for row in json.loads(raw):
        assert row['split'] == 'train' and row['id'] not in source
        source[row['id']] = row
        pairs[row['family']].append(row)
    for rows in pairs.values():
        assert len(rows) == 2 and rows[0]['task'] == rows[1]['task']
    early.append({'batch':i+1,'inputSHA256':sha(raw),'families':len(pairs),'cases':2*len(pairs)})
holds = {h['family']: h for b in q['batches'] for h in b['holds']}
expected = {cid for h in holds.values() for cid in h['caseIds']}
root = read(qa/'manifest.json')
summary = read(qa/'summary.json')
assert sha((qa/'summary.json').read_bytes()) == root['summarySha256']
assert root['assignmentPackageSha256'] == read(pipeline/'gemini-train-qa-01-receipt.json')['assignment']['sha256']
assert root['sourceRootManifestSha256s'] == {f"BATCH-{b['batch']:03}":b['rootSHA256'] for b in q['batches']}
base = qa/'visible-span-4class-annotations-184'
m = read(base/'manifest.json')
assert m['sourceHead'] == root['sourceHead']
assert m['newBusinessCases'] == m['sourceMutations'] == 0
counts, uncertain, opposing, claims, offsets = (C.Counter() for _ in range(5))
seen, by_family, waves = set(), {}, []
for wave, info in m['waves'].items():
    zp = base/info['zipFilename']
    mp = base/(zp.stem+'-manifest.json')
    wm = read(mp)
    assert sha(mp.read_bytes()) == info['manifestSha256']
    check(zp.read_bytes(), {'sha256':info['zipSha256'], 'bytes':info['zipBytes']})
    with zipfile.ZipFile(zp) as z:
        assert set(z.namelist()) == set(wm['files'])
        for n, meta in wm['files'].items(): check(z.read(n),meta)
        rows = json.loads(z.read(next(n for n in z.namelist() if n.endswith('annotations.json'))))
    wc = C.Counter()
    assert len(rows) == info['casesAnnotated']
    for a in rows:
        cid, f = a['caseId'], a['family']
        assert cid == a['id'] and cid not in seen and cid in expected
        seen.add(cid)
        row = source[cid]
        question = row['task']['question']
        assert a['domain']=='catalog' and f==row['family'] and a['language']==row['language']
        assert a['fullQuestionText']==question and sha(question.encode())==holds[f]['questionSHA256']
        assert cid in holds[f]['caseIds']
        assert a['batch']==f"BATCH-{next(b['batch'] for b in q['batches'] if any(h['family']==f for h in b['holds'])):03}"
        ct = a['claimUnderReview']['claimType']
        claims[ct]+=1
        rel = {k:[] for k in ['SUPPORT','OPPOSE','IRRELEVANT','UNCERTAIN']}
        ids=set()
        for s in a['spanAnnotations']:
            sid, lo, hi, label = s['spanId'], s['charStart'], s['charEnd'], s['relationToClaim']
            assert sid not in ids and s['fieldPath']=='task.question'
            assert 0<=lo<hi<=len(question) and question[lo:hi]==s['verbatim']
            ids.add(sid); rel[label].append(sid); wc[label]+=1; offsets['exact']+=1
            if label=='UNCERTAIN': uncertain[s['spanRole']]+=1
            if label=='OPPOSE': opposing[ct+'|'+s['spanRole']]+=1
        assert rel==a['spanIdsByRelation']
        # Pair label consistency, not a claim of semantic correctness.
        sig=(a['claimUnderReview'],a['spanAnnotations'],a['finalComprehensiveJudgment'])
        if f in by_family: assert by_family[f]==sig
        else: by_family[f]=sig
    assert dict(wc)==info['spanRelationCounts']
    counts.update(wc)
    waves.append({'wave':wave,'zipSHA256':info['zipSha256'],'manifestSHA256':info['manifestSha256'],'rows':len(rows),'labels':dict(wc)})
assert seen==expected and len(by_family)==92
assert dict(counts)==m['totalSpanRelationCounts']
matrix_dir=qa/'domain-applicability-matrix'
mm=read(matrix_dir/'manifest.json')
with zipfile.ZipFile(matrix_dir/'domain-applicability-matrix.zip') as z:
    for n,meta in mm['files'].items():check(z.read(n),meta)
    matrix=json.loads(z.read('domain-applicability-matrix-12-domains.json'))
assert matrix['domainsCovered']==12 and len({r['domain'] for r in matrix['domains']})==12
out={'schema':'dh-r55-polarity-qa-return-audit/v1','status':'BYTE_AND_SOURCE_BOUND_CANDIDATE_SEMANTIC_HOLD','rootManifestSHA256':sha((qa/'manifest.json').read_bytes()),'summarySHA256':root['summarySha256'],'fourClassManifestSHA256':sha((base/'manifest.json').read_bytes()),'matrixManifestSHA256':sha((matrix_dir/'manifest.json').read_bytes()),'sources':early,'waves':waves,'familiesBound':len(by_family),'casesBound':len(seen),'exactSpans':offsets['exact'],'labelCounts':dict(counts),'claimTypes':dict(claims),'uncertainSpanRoles':dict(uncertain),'opposingSpanRoles':dict(opposing),'matrixDomainsByteVerified':12,'matrixTierCounts':dict(C.Counter(x['priorityTier'] for x in matrix['domains'])),'fitAuthorized':False,'admitted':0,'modelCalls':0,'fitUpdates':0,'heldout':'NOT_READ','dev':'NOT_READ','limits':'Candidate bytes, source binding, pair consistency and span offsets only. External claim and segmentation differ from internal polarity contract. No automatic relabeling, no accepted semantic labels or split seal. Root summary counts are author declarations; other deliverables not audited here.'}
print(json.dumps(out,ensure_ascii=False,indent=2))
