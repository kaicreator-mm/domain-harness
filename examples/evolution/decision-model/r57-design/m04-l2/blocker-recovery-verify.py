"""M04-L2 blocker recovery: local read-only verification of evidence pins, partial
cost inventory arithmetic, canonical blob identity and existing gate inputs.
No inference, training, dispatch, ledger mutation, threshold change, or retry of
any previously blocked operation. Prints one JSON receipt to stdout."""
import json,hashlib,pathlib,subprocess,sys,platform
p=pathlib.Path(__file__).resolve().parent
R=p.parents[4]
DM=p.parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def git(*a):return subprocess.check_output(['git','-C',str(R),*a])
out={'schema':'dh-r57-m04-l2-blocker-recovery/v1'}
out['verifiedAtHead']=git('rev-parse','HEAD').decode().strip()
assert out['verifiedAtHead']=='f829fd34c0cd48d8d53be5ff61205fa2f3d14ac9'

# 1. scope proposal admission state (request only; nothing dispatched)
s=json.loads((p/'scope-proposal.json').read_bytes())
assert s['status']=='PREPARED_NOT_DISPATCHED' and s['dispatch'] is False
assert s['qualification'] is False and s['productionAuthorized'] is False
b=s['budgetRequest']
assert b['reset'] is False and b['authorizedCapBound'] is False and b['priorSpentBound'] is False
out['scopeProposal']={'status':s['status'],'activeDagBlob':s['activeDagBlob'],
 'arms':len(s['arms']),'firstBatchFitUpdates':s['firstBatchFitUpdates'],
 'missingAdmission':s['missingAdmission'],'budgetRequestFlags':
 {'reset':b['reset'],'authorizedCapBound':b['authorizedCapBound'],'priorSpentBound':b['priorSpentBound']}}

# 2. development pins (frozen prep sources) exact bytes
devpins={}
for n,h in s['dev']['pins'].items():
    d=sha((p/n).read_bytes());assert d==h,n;devpins[n]=d
out['devPinsVerified']=devpins

# 3. r56 receipt cross-checks for partial cost inventory and selected assets
gpt=DM/'r56-inventory'/'gpu-train'
receipts={f.name:(f/'RECEIPT.md').read_text(encoding='utf-8') for f in gpt.iterdir() if f.is_dir() and (f/'RECEIPT.md').exists()}
assert len(receipts)>10
def find(h):
    hits=sorted(k for k,t in receipts.items() if h in t)
    assert hits,h;return hits
ci=json.loads((DM/'r57-design'/'retrospective'/'cost-inventory.json').read_bytes())
out['costInventorySummaryAnchors']={r['run']:find(r['summarySHA256']) for r in ci['sourceRows']}
out['selectedAssetAnchors']={'baseManifestSHA256':find(s['baseManifestSHA256']),
 'bundleContractSHA256':find(s['bundleContractSHA256']),
 **{k:find(v) for k,v in s['assets'].items()}}

# 4. observed-subset arithmetic recomputed from source rows
rows=ci['sourceRows']
obs={'observedOptimizerUpdates':sum(r['optimizerUpdates'] for r in rows),
 'observedLoRAUpdates':sum(r['loraUpdates'] for r in rows),
 'maxReportedTorchReservedMiB':max(r['reportedPeakReservedMiB'] for r in rows),
 'observedWallSecondsSumWhereReported':sum(r['reportedWallSeconds'] for r in rows if r['reportedWallSeconds'] is not None),
 'wallSecondsReportedRuns':sum(1 for r in rows if r['reportedWallSeconds'] is not None)}
assert obs==ci['observedSubset'],obs
out['observedSubsetRecomputed']=obs

# 5. 16-dimension cumulative ledger stays unknown (no zero-fill, no reset, no cap inference)
dims=ci['dimensions'];assert len(dims)==16
assert all(v['spent'] is None and v['authorizedCap'] is None and v['remaining'] is None for v in dims.values())
out['cumulativeLedger']={'status':ci['status'],'dimensions':len(dims),
 'spent':'UNKNOWN_NOT_ZERO','authorizedCap':'UNKNOWN_NO_AUTHORIZED_CAP_FOUND',
 'remaining':'UNKNOWN_NOT_DERIVABLE','mutation':'NONE'}

# 6. reconciliation evidence pins at exact recorded heads
rc=json.loads((DM/'r57-design'/'reconciliation.json').read_bytes())
evp={}
for k,v in rc['evidence'].items():
    d=sha(git('show',v['head']+':'+v['path']));assert d==v['sha256'],k;evp[k]=d
out['reconciliationEvidencePins']=evp

# 7. canonical active DAG blob identity
bid=git('rev-parse','727ebe44e88ad9be13e17a082f45fafe4c05ccc1:docs/product/DomainHarness_v0.11.10_TASK_DAG.json').decode().strip()
assert bid==s['activeDagBlob']=='c7d6c80e62df2df76bfdb5fcfabc58b6c37515de'
rr=(DM/'r57-design'/'read-research.mjs').read_text()
assert "const pin='%s'"%bid in rr
out['canonicalActiveDagBlob']=bid

# 8. overlap-audit prior split pins against quoted receipt hashes
oa=json.loads((p/'overlap-audit.json').read_bytes())
dirmap=lambda run:'education-'+run[len('r56-education-'):-len('01')]
oap={}
for e in oa['prior']:
    d=find(e['sha256']);assert dirmap(e['path'].split('/')[0]) in d,e['path'];oap[e['path']]=d
out['overlapAuditPriorPins']=oap

# 9. m04-l2 worktree listing (prep/audit only; no execution runner committed)
out['m04l2Files']=sorted(f.name for f in p.iterdir() if f.is_file() and f.name!='blocker-recovery.json')

# 10. existing gate inputs (closure-policy.mjs planStage order): safe() before
# authorized() before budget(); blockedOperation currently true from the
# OpenAI safety-check interception, so first hold is EXECUTION_HOLD; budget()
# additionally cannot pass while all 16 spent/cap pairs are unknown.
dag=json.loads(git('show','HEAD:docs/product/DomainHarness_v0.11.10_TASK_DAG.json'))
m=[n for n in dag['nodes'] if n['id']=='M04-L2'][0]
assert m['status']=='IN_PROGRESS_R57_FULL_SIMULATED_MODEL_RESULT_LOOP'
assert m['r5_7ResearchClosure']['authority']=='RESEARCH_ONLY'
out['gateInputs']={'nodeStatus':m['status'],'authority':'RESEARCH_ONLY',
 'blockedOperation':True,'budgetAuthorized':False,'ledgerSpentCapBound':False,
 'firstFailingGate':'EXECUTION_HOLD','secondFailingGate':'BUDGET_OR_LEDGER',
 'gateSource':'examples/evolution/decision-model/r56-design/closure-policy.mjs'}

# 11. local environment / dependencies
at=subprocess.run(['node','--test',str(DM/'r57-design'/'activation.test.mjs')],capture_output=True)
assert at.returncode==0,at.stderr.decode()[-400:]
out['localEnvironment']={'platform':platform.platform(),
 'node':subprocess.check_output(['node','-v']).decode().strip(),
 'python':sys.version.split()[0],
 'r57ActivationTest':'PASS(exit0)',
 'npmDependenciesRequired':'NO (r57 verification scripts are node/python stdlib only)',
 'sdkPackagePresent':(R/'packages'/'domain-harness').is_dir()}

# 12. session bounds: nothing executed, nothing retried, nothing mutated
out['session']={'newModelCalls':0,'newNativeCalls':0,'newFitUpdates':0,
 'newTrainingTasks':0,'newEvaluationPanels':0,'dispatch':False,'qualification':False,
 'blockedOperationRetriedOrBypassed':False,'ledgerMutated':False,'thresholdChanged':False,
 'dagNodeStatusChanged':False}

# 13. blocker classification (environment/authorization/resource/security)
out['blockers']={
 'security':{'item':'two-stage M04-L2 execution implementation blocked by OpenAI safety checks; never executed or committed',
  'anchor':'#1857/7658393447','disposition':'NOT_RETRIED_NOT_BYPASSED',
  'clearableBy':'owner-authorized authenticated receipt only; standing directive prohibits retry/bypass'},
 'authorization':{'item':'no exact authorized cumulative spent/cap receipt across all 16 dimensions and no validated successor operation admission',
  'anchor':'scope-proposal.missingAdmission[0:2]; #1857/7658603787','disposition':'UNKNOWN_PRESERVED_NO_ZERO_FILL_NO_RESET_NO_INFERRED_AUTHORIZATION'},
 'resource':{'item':'V100 under existing lease coordination; last observed 0MiB/0% idle with no reservation or preemption (2026-12-12)',
  'anchor':'#1857/7658393447,#1857/7658603787','disposition':'NO_RESOURCE_BLOCKER_AT_LAST_EVIDENCE; lease coordination unchanged'},
 'environment':{'item':'V100 SSH banner timeout transient occurred 2026-12-12 and was recovered; local Windows environment verified this session',
  'anchor':'#1857/7658393447','disposition':'RECOVERED_AT_LAST_EVIDENCE; LOCAL_CHECKS_PASS'}}
out['remainingBlockers']=[
 'security: execution implementation stays blocked; any rewrite requires new owner-authorized admission, no retry/bypass of the intercepted attempt',
 'authorization: 16-dim cumulative spent/cap cannot be reconstructed from the four selected summaries; needs authenticated cumulative ledger or owner ledger decision',
 'admission: frozen execution implementation, validated successor operation path and M04-QL separate unseen panel remain outstanding']
out['status']='LOCAL_VERIFICATION_PASS_BLOCKERS_UNCHANGED'
out['dispatch']=False;out['qualification']=False
print(json.dumps(out,indent=1))
