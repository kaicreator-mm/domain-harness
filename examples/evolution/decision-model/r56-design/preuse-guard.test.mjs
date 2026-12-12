import {execFileSync} from 'node:child_process';
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {domains,dimensions} from './closure-policy.mjs';
import {guardedStage,guardedRotation} from './preuse-guard.mjs';
const b=execFileSync('git',['show','705aea5d96ef61fd07ecab6aab0ed27d66c70846:docs/product/DomainHarness_v0.11.10_TASK_DAG.json'],{maxBuffer:16*1024*1024});
const ledger=Object.fromEntries(dimensions.map(k=>[k,{spent:0,cap:10,requested:k==='cpuMillis'?1:0}]));
const s={active:true,domainOrder:domains,focus:'catalog',domain:'inventory-fulfillment',gpuActive:0,prepActive:0,blockedOperation:false,deniedOperationOverlap:false,independentAccess:false,scopeReady:true,sourceReady:true,projectionBound:true,exactAdmission:true,operationAuthorized:true,hardFailure:false,budgetAuthorized:true,priorCostsRetained:true,ledgerIdentityBound:true,ledger,priorFocusHold:true,independentScope:true,operation:'PREP',prepMode:'SOURCE_ONLY',boundPrepMode:'SOURCE_ONLY',prepContractBound:true,prepOperation:'READ_ONLY_SOURCE_LINEAGE',dataMutation:false,externalGeneration:false,modelEvaluation:false,modelInference:false,fit:false,scheduleBlob:'4c7fd0b9ff85d3c67fc6b9879b51e76aa1ef3b1f',authorizedOverride:false};
const local={...s,prepMode:'AUTHORIZED_TRAIN_CAL_DEV_PREPARATION',boundPrepMode:'AUTHORIZED_TRAIN_CAL_DEV_PREPARATION',prepOperation:'LOCAL_DATA_PREPARATION',dataMutation:true,dataPreparationAuthorized:true,trainCalDevOnly:true};
const rot={...s,nextScopeReady:true,authorizedSchedule:true,transitionIdentityBound:true,priorDisposition:'BLOCKED',explicitBlockedDisposition:true,returnCondition:true,methodMode:'REUSED',methodReceipt:true,methodIdentityBound:true,methodApplicabilityBound:true};
const normal={...rot,priorDisposition:'NEGATIVE_COMPLETE_SCOPED',priorFocusHold:false,priorMethodReceipt:true};
const cases=[];
const add=(fn,x,want,bytes=b)=>cases.push([fn,x,want,bytes]);
const reject=(fn,x,changes)=>changes.forEach(d=>add(fn,{...x,...d},'HOLD'));
add(guardedStage,s,'PREP_CANDIDATE');
add(guardedStage,local,'PREP_CANDIDATE');
add(guardedStage,{...local,ledger:{...ledger,nativeCalls:{spent:0,requested:1,cap:10}}},'PREP_CANDIDATE');
for(const k of dimensions.filter(k=>!['cpuMillis','peakRssMiB','failedAttempts'].includes(k)))add(guardedStage,{...s,ledger:{...ledger,[k]:{spent:0,requested:1,cap:10}}},'HOLD');
for(const k of ['modelTurns','inputTokens','outputTokens','evalCases','calCases','fitUpdates','gpuMillis','peakVramMiB'])add(guardedStage,{...local,ledger:{...ledger,[k]:{spent:0,requested:1,cap:10}}},'HOLD');
for(const base of [s,local])reject(guardedStage,base,[{prepContractBound:false},{boundPrepMode:undefined},{externalGeneration:true},{modelInference:true},{modelEvaluation:true},{fit:true},{independentAccess:true},{deniedOperationOverlap:true},{deniedOperationOverlap:undefined},{operationAuthorized:false},{scheduleBlob:undefined},{authorizedOverride:undefined}]);
reject(guardedStage,s,[{dataMutation:true},{prepOperation:'LOCAL_DATA_PREPARATION'}]);
reject(guardedStage,local,[{dataPreparationAuthorized:false},{trainCalDevOnly:false},{dataMutation:false}]);
add(guardedRotation,rot,'SCOPED_ROTATION_CANDIDATE_KEEP_PRIOR_HOLD');
add(guardedRotation,normal,'NEXT_FOCUS_CANDIDATE');
const reordered=[domains[0],domains[2],domains[1],...domains.slice(3)];
for(const [fn,base] of [[guardedStage,s],[guardedRotation,rot],[guardedRotation,normal]]){
 reject(fn,base,[{domainOrder:reordered,domain:'repair-quote'},{domainOrder:reordered,domain:'repair-quote',authorizedOverride:true,overrideReasonBound:true},{domain:'repair-quote',authorizedOverride:true,overrideReasonBound:true},{scheduleBlob:'0'.repeat(40)}]);
 add(fn,base,'HOLD',Buffer.concat([b,Buffer.from(' ')]));add(fn,base,'HOLD',null);
}
for(const [fn,input,want,bytes] of cases){const r=fn(input,bytes);assert.equal(r.status,want,JSON.stringify({fn:fn.name,want,actual:r,input}));assert.equal(r.dispatch,false);assert.equal(r.qualification,false);}
console.log(JSON.stringify({status:'R56_PREUSE_GUARD_PASS',fixtures:cases.length,dimensions:dimensions.length,schedule:'EXACT_ACTIVE_DEFAULT_ONLY',override:'HOLD',dispatch:false}));
