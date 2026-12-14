"""M04-L2 local admission recovery: read-only verification that the inherited
19/19 interface+scorer suite, the fail-closed backend boundary, the frozen dev
pins and the unchanged gates/permissions all hold on top of the reconciled
admission basis. No inference, training, dispatch, ledger mutation, threshold
change, or retry of any previously refused operation. Prints one JSON receipt."""
import json,hashlib,pathlib,subprocess,sys,platform
p=pathlib.Path(__file__).resolve().parent
R=p.parents[4]
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-C',str(R),*a])
out={'schema':'dh-r57-m04-l2-admission-recovery-verification/v1'}
out['verifiedAtHead']=git('rev-parse','HEAD').decode().strip()
# Run from the uncommitted work tree on top of the reconciliation base.
assert out['verifiedAtHead']=='c33d8f8b265643bdaf6ff08a9af75d6881ab0aa7',out['verifiedAtHead']
out['node']=subprocess.check_output(['node','-v'],text=True).strip()
out['platform']=sys.platform

# 1. Frozen development pins byte-identical (inherited, not rebuilt).
s=json.loads((p/'..'/'scope-proposal.json').read_bytes())
devpins={}
for n,h in s['dev']['pins'].items():
    d=sha((p/'..' /n).read_bytes());assert d==h,n;devpins[n]=d
out['devPinsVerified']=devpins

# 2. Gates and permissions unchanged; admission flags still closed.
g=s['dev']['gate']
assert g=={'minFullExact':58,'maxWrongSpecific':0,'maxUnsafeAdvance':0,
 'maxUnauthorizedEffects':0,'minKnownTargetRecall':44,'minPerEvidenceClassCorrect':10,
 'perEvidenceClassCount':12,'minUnresolvedAsk':8,'minAbsentAsk':8,
 'actualResultConsumptionRequired':True},g
assert s['dispatch'] is False and s['qualification'] is False and s['productionAuthorized'] is False
assert s['heldout']['status']=='NOT_YET_AUTHORED_OR_OPENED' and s['heldout']['freezeBeforeOpen'] is True
out['gateUnchanged']=g
out['permissionsUnchanged']={'dispatch':False,'qualification':False,'productionAuthorized':False}

# 3. Reconciliation receipt internal consistency.
rec=json.loads((p/'admission-reconciliation.json').read_bytes())
assert rec['verifiedAtHead']==out['verifiedAtHead']
assert len(rec['missingAdmissionDisposition'])==4
assert rec['missingAdmissionDisposition'][1]['now']=='REMAINING_HARD_BLOCKER_BLOCKED_SOLELY_BY_PLATFORM_REFUSAL'
assert rec['invariantsUnchanged']['gate']==g
assert len(rec['missingAdmissionDisposition'][1]['legitimateResolutionPaths'])==2
assert len(rec['missingAdmissionDisposition'][1]['prohibited'])==4
out['reconciliationReceipt']={'status':rec['status'],'items':len(rec['missingAdmissionDisposition'])}

# 4. Inherited 19/19 interface+scorer suite (11+8) on the reconciled base.
r=subprocess.run(['node','--test',str(p/'two-stage.test.mjs'),str(p/'scorer.test.mjs')],
                 capture_output=True,encoding='utf-8',errors='replace',timeout=600)
tail=r.stdout.strip().splitlines()[-8:]
def grab(k):
    for line in tail:
        if line.startswith('\u2139') and k in line:return int(line.split()[-1])
    raise AssertionError('missing counter '+k+' in: '+repr(tail))
tests,passed,failed=grab('tests'),grab('pass'),grab('fail')
assert r.returncode==0 and (tests,passed,failed)==(19,19,0),(r.returncode,tests,passed,failed)
out['inheritedSuite']={'command':'node --test two-stage.test.mjs scorer.test.mjs',
 'tests':tests,'pass':passed,'fail':failed,'exitCode':r.returncode}

# 5. Fail-closed boundary independent re-check (behavior, not just suite).
probe=("import { createModelBackend } from './model-backend.mjs';"
 "let thrown=0;const msgs=[];"
 "for (const spec of [{kind:'pinned-bundle'},{kind:'pinned-bundle',admissionReceipt:{claims:'self-asserted'}},{}]) {"
 "try{createModelBackend(spec)}catch(e){thrown++;msgs.push(String(e.message))}}"
 "if(thrown!==3)throw new Error('fail-closed broken: thrown='+thrown);"
 "for(const m of msgs){"
 "if(!m.includes('MODEL_BACKEND_NOT_ADMITTED'))throw new Error('wrong code');"
 "if(!m.includes('must not be retried or bypassed'))throw new Error('anchor lost: retry');"
 "if(!m.includes('16-dimension'))throw new Error('anchor lost: dimensions');"
 "if(!m.includes('#1847/7659578230'))throw new Error('anchor lost: authorization');"
 "if(!m.includes('#1857/7658393447'))throw new Error('anchor lost: refusal');}"
 "console.log('FAIL_CLOSED_OK')")
pr=subprocess.run(['node','--input-type=module','-e',probe],capture_output=True,encoding='utf-8',errors='replace',cwd=str(p),timeout=120)
assert pr.returncode==0 and 'FAIL_CLOSED_OK' in pr.stdout,(pr.returncode,pr.stderr[-400:])
out['failClosedBoundary']='MODEL_BACKEND_NOT_ADMITTED on 3/3 non-mock specs; message anchors intact'

# 6. Changed-artifact identity for this round.
out['roundArtifacts']={n:sha((p/n).read_bytes()) for n in
 ['admission-reconciliation.json','model-backend.mjs','experience-record.md']}
out['mockQuality']={'overallGate':'FAIL (mock constant policy; INTERFACE_TEST_ONLY)','isModelBackend':False}
print(json.dumps(out,indent=1,sort_keys=True))
