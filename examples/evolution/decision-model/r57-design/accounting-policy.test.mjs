import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {readR57Research} from './read-research.mjs';
const path='docs/product/DomainHarness_v0.11.10_TASK_DAG.json';
const before=execFileSync('git',['show','573a37bd05c297e8b802f07d78b19fdac88216a2:'+path],{maxBuffer:16*1024*1024});
const after=fs.readFileSync(path),a=JSON.parse(before),b=JSON.parse(after);
const p=b.r5_7DM2.internalResearchAccounting;
assert.equal(p.status,'ACTIVE_OWNER_APPROVED_PERSONAL_RESEARCH');
assert.equal(p.ownerComment,7659578230);
for(const k of ['mandatoryHistoricalLedgerReconstruction','routineInternalBudgetApprovalRequired','financialBudgetRequired','operationAuthorizationGranted','dispatch','qualification','productionAdoption'])assert.equal(p[k],false,k);
for(const k of ['preserveHistoricalKnownAndUnknownCosts','preserveExistingApplicableLimits','technicalStopConditionsRequired','recordActualFitStepsCallsCasesElapsedPeakAndRelease','singleGPUFocus','CPUParallel','releaseImmediately','noIdleReservation','noAutomaticRetry','noNewScheduler','platformRefusalsUnchanged'])assert.equal(p[k],true,k);
assert.equal(p.previousM04L2RefusedImplementation,'HOLD_NO_RETRY_OR_CIRCUMVENTION');
delete b.r5_7DM2.internalResearchAccounting;assert.deepEqual(a,b);
for(const req of [
 {node:'M04-L2',purpose:'DISPATCH',blockedOperation:false,deniedOperationOverlap:false},
 {node:'M04-L2',purpose:'RESEARCH_PROGRESS',blockedOperation:true,deniedOperationOverlap:false},
 {node:'M04-L2',purpose:'RESEARCH_PROGRESS',blockedOperation:false,deniedOperationOverlap:true},
 {node:'M04-L2',purpose:'RESEARCH_PROGRESS'}]){
 const out=readR57Research(after,req);
 assert.equal(out.status,'HOLD');assert.equal(out.dispatch,false);
}
assert.equal(readR57Research(before,{node:'LR04B',purpose:'RESEARCH_PROGRESS',blockedOperation:false,deniedOperationOverlap:false}).status,'HOLD');
console.log('R57_INTERNAL_ACCOUNTING_POLICY_PASS: only accounting metadata changed; existing operation refusals and read-only authority unchanged');
