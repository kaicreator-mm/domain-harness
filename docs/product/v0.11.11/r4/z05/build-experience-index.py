"""Consolidate exact historical experience locators, not protected data or raw payloads."""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

BASE='17327bd48708e7a0a48c44eed3d5a0242c1b07e8'
D='examples/evolution/decision-model/'
R='docs/product/v0.11.11/'
Z=Path(R+'r4/z05')
def git(*args):
    return subprocess.check_output(['git',*args],timeout=20)
tree={}
for row in git('ls-tree','-r','-z',BASE).split(b'\0'):
    if row:
        hdr,path=row.decode().split('\t',1)
        mode,kind,blob=hdr.split()
        if kind=='blob':tree[path]={'blob':blob,'mode':mode}
def pin(p):
    return {'head':BASE,'path':p,'blob':tree[p]['blob']}
def read(p):
    assert p in tree
    b=git('show',BASE+':'+p)
    assert len(b)<8*1024*1024
    return json.loads(b)
def sha(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()).hexdigest()
# Enumerate every discoverable experience/attempt/ledger/methodology locator by filename,
# including supporting code/logs, not just JSON. Metadata-only: no historical log reads.
named=[p for p in tree if re.search(r'experience|attempt|ledger|methodology',p,re.I)]
receipts=[p for p in tree if p.startswith(R) and p.endswith('.json') and re.search(r'(?:receipt|acceptance|preflight|attempt|ledger|closeout)\.json$|attempt[0-9]',p)]
# Earlier stage and technical receipts can be found from original stage/master and precise
# accepted source, plus repository evidence locator. Don't imply each result is a new attempt.
other=[p for p in tree if (p.startswith('docs/product/') or p.startswith('examples/evolution/decision-model/')) and re.search(r'(?:receipt|closeout|terminal|verification|acceptance|handoff|execution)\.(?:md|json)$',p,re.I)]
paths=sorted(set(named+receipts+other))
sources=[]
for p in paths:
    groups=[]
    if p in named:groups.append('NAMED_EXPERIENCE_OR_ATTEMPT')
    if p in receipts:groups.append('V01111_RECEIPT')
    if p in other:groups.append('HISTORICAL_EVIDENCE_LOCATOR')
    sources.append({**pin(p),'groups':groups,'access':'METADATA_LOCATOR_ONLY'})
# Expand only explicit attempt arrays in the 0.11.11 scoped receipts; no arbitrary result payload.
rows=[]
for p in sorted(receipts):
    x=read(p)
    assert isinstance(x,dict)
    for key in ['attempts','currentAttempts','experience']:
        if key=='experience':continue
        for i,a in enumerate(x.get(key,[])):
            assert isinstance(a,(dict,str)),(p,i)
            row={'source':pin(p),'pointer':'/'+key+'/'+str(i),'recordSha256':sha(a),'evidenceTier':'EXISTING_RECEIPT_ATTEMPT_CONTEXT'}
            if isinstance(a,dict):
                for k in ['id','attemptId','job','jobId','status','outcome','result','lesson','observation','pipeline','recovery']:
                    if k in a and isinstance(a[k],(str,int,bool)):row[k]=a[k]
            else:row['observation']=a
            rows.append(row)
# Historical ledgers already reconciled the known referenced denominator; keep source tiers.
p1=D+'r58-design/experience-recovery-batch-39-final-verification.json'
p2=D+'r59-final-convergence/experience-overlay-reconciliation-01.json'
p3=D+'experience-synthesis/source-index.json'
p4=D+'experience-synthesis/methodology-catalog.json'
p5=D+'training-experience.json'
p6=D+'model-processing/experience-registry.json'
a,b,c,d,e,f=map(read,[p1,p2,p3,p4,p5,p6])
assert a['coverage']['known']==a['coverage']['uniqueRecovered']==1202 and a['coverage']['referenceOnly']==0
assert b['knownContexts']==1202 and b['directStatusOrContext']==110 and b['sourceOnly']==1092
assert b['directStatusOrContext']+b['sourceOnly']==1202
assert b['baselineDirect']+b['additionalDirect']==110
stage=read(R+'r4/z01/series-inventory.json')
# Explicit records recovered from exact issue receipts, not fresh raw CI lookups.
supp=json.loads((Z/'issue-receipt-backfill.json').read_text())
assert len(supp['records'])==8 and len(supp['sourceComments'])==11
assert len({x['id'] for x in supp['records']})==8
# Pin method cards to immutable source blobs and verify all references exist.
methods=json.loads((Z/'method-cards.json').read_text())
assert len(methods['cards'])==12
for card in methods['cards']:
    assert all(card.get(k) for k in ['id','trigger','method','avoid','verification','evidencePaths'])
    for p in card['evidencePaths']:assert p in tree,p
    card['sourcePins']=[pin(p) for p in card['evidencePaths']]
result={'schema':'dh-v011x-experience-index/v1','baseHead':BASE,'status':'SCOPED_KNOWN_EXPERIENCE_CONSOLIDATED','counts':{'namedExperienceLocators':len(named),'v01111ReceiptLocators':len(receipts),'otherEvidenceLocators':len(other),'uniqueSourceLocators':len(sources),'v01111ExplicitAttemptReferences':len(rows),'issueReceiptBackfillRecords':len(supp['records']),'methodCards':len(methods['cards']),'historicalKnownContext':1202,'historicalDirectStatusOrContext':110,'historicalSourceReportedOnly':1092,'historicalReferenceOnly':0},'historicLedger':{'finalRecovery':pin(p1),'overlayReconciliation':pin(p2),'sourceIndex':pin(p3),'methodologyCatalog':pin(p4),'trainingExperience':pin(p5),'modelProcessingRegistry':pin(p6),'sourceIndexCounts':{'documents':len(c['documents']),'steps':len(c['steps']),'assets':len(c['assets'])},'existingMethods':len(d['records']),'trainingEntries':len(e['entries']),'modelProcessingEntries':len(f['entries']),'originalLimits':a['limits']+b['limits'],'boundary':'Known R5.8/R5.9 reference denominator only. 110 is direct status OR context, not complete raw logs; 1092 source-reported contexts already have lessons, not raw verified. Unknown local/unreferenced/expired attempts outside denominator.'},'stageRecords':stage['stages'],'sources':sources,'receiptAttemptReferences':rows,'issueBackfill':{'path':str(Z/'issue-receipt-backfill.json'),'sha256':hashlib.sha256((Z/'issue-receipt-backfill.json').read_bytes()).hexdigest(),'count':8,'scope':'Additional consolidated records or supplements of existing attempt receipts; not 8 newly executed attempts.'},'methodCards':{'path':str(Z/'method-cards.json'),'resolved':methods['cards']},'gaps':[{'id':'G01','status':'SOURCE_REPORTED_NOT_RAW_REVERIFIED','count':1092,'source':pin(p2),'disposition':'Existing source-reported lessons retained. No mass raw lookup, no claim of full raw verification; use exact evidence only if future consumer needs it.'},{'id':'G02','status':'UNKNOWN_DENOMINATOR','scope':'Unreferenced dispatches, unavailable/expired logs, local-agent runs outside known source index','disposition':'Do not invent missing attempts, count or causal explanation. Backfill when actual source becomes available.'},{'id':'G03','status':'CI_DEFERRED','issue':1923,'disposition':'R3 #3500 did not start at last recorded diagnostic; not a test failure or success. Final exact R4 CI remains open; no release.'},{'id':'G04','status':'QUALIFICATION_RETAINED','issues':[1876,1887,1499],'disposition':'Historical model and independent scope obligations retain own evidence; no automatic adoption or release.'}],'limits':['Locator coverage is filename plus explicit scoped receipt and stage/source-index enumeration, not universal discovery of every job ever run. Source groups and attempt references can overlap, counts are not additive or unique execution counts.','No historical training, inference, protected data or raw archived log opened; only exact metadata and explicit scoped receipt attempts. No new raw historical job status claim. Issue receipts are observed source reports of prior direct checks, not fresh CI logs.']}
out=Z/'experience-index.json'
content=json.dumps(result,indent=2,ensure_ascii=False)+'\n'
if sys.argv[1:]==['--write']:out.write_text(content)
elif sys.argv[1:]==['--check']:assert out.read_text()==content,'STALE_EXPERIENCE_INDEX'
else:raise SystemExit('use --write or --check')
print(json.dumps({'status':'EXPERIENCE_INDEX_'+sys.argv[1][2:].upper()+'_PASS',**result['counts']}))
