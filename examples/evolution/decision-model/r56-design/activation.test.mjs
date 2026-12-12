import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {readResearchDisposition} from '../r55-design/research-consumer.mjs';
const path='docs/product/DomainHarness_v0.11.10_TASK_DAG.json';
const prior=JSON.parse(execFileSync('git',['show','bd550f049bb36325f840926cfbc8516ece2a7793:'+path],{maxBuffer:16*1024*1024}));
const active=JSON.parse(execFileSync('git',['show','705aea5d96ef61fd07ecab6aab0ed27d66c70846:'+path],{maxBuffer:16*1024*1024}));
const accepted=JSON.parse(fs.readFileSync('docs/product/DomainHarness_v0.11.10_TASK_DAG_R5_6_DM2_REVIEW.json'));
const delta=active.r5_6DM2;
assert.equal(active.status,'ACTIVE_R5_6');
assert.deepEqual({...active,status:prior.status,r5_6DM2:undefined},{...prior,r5_6DM2:undefined});
assert.deepEqual(delta.policy,accepted);
assert.equal(delta.review.candidateBlob,'dbbacca339d63d2e230d1d29d0ab1e85b12197d0');
assert.deepEqual(delta.freeze.stages,['PRODUCT','L2','TASK_DAG']);
assert.equal(delta.initialFrontier.focus,'catalog');assert.equal(delta.initialFrontier.nextPrep,'inventory-fulfillment');assert.equal(delta.dispatch,false);
for(const k of ['modelStage','prepStage','rotation'])assert(delta.initialFrontier[k].startsWith('HOLD'));
assert.equal(delta.implementationHold.ADAPT10,'HOLD_NO_RETRY_OR_CIRCUMVENTION');
assert.equal(delta.implementationHold.E67,'BLOCKED_NOT_RUN');
const h='a'.repeat(64),scope={scopeClass:'SYNTHETIC_DOMAIN_RESEARCH',scopeId:'fixture',contract:h,plan:h,protocol:h,d01:true,d03:true,d0ExactActual:true,domain:'RESEARCH_RESIDUAL_ADMITTED',compareReady:true,dispatch:true,models:[{id:'a',identity:h,selected:true,tech:'TECH_PASS',techExact:true,compilerReady:true}],receipts:[]};
for(const c of prior.r5_5DM2.researchConsumer.consumers){
 const before=readResearchDisposition(prior,c,scope),after=readResearchDisposition(active,c,scope);
 assert.deepEqual(after,before);assert.equal(after.authority,'NONE');assert.equal(after.dispatch,false);assert.equal(after.adopt,false);
}
for(const [k,v] of [['candidateBlob','0'.repeat(40)],['freezeBlob','0'.repeat(40)],['compatibility',false],['dispatch',true]]){
 const wrong=structuredClone(active);
 if(k==='candidateBlob')wrong.r5_6DM2.review.candidateBlob=v;
 if(k==='freezeBlob')wrong.r5_6DM2.freeze.blob=v;
 if(k==='compatibility')wrong.r5_6DM2.r55ReadOnlyCompatibility=v;
 if(k==='dispatch')wrong.r5_6DM2.dispatch=v;
 assert.equal(readResearchDisposition(wrong,'A09',scope).status,'BLOCKED');
}
console.log(JSON.stringify({status:'R56_ACTIVATION_PROJECTION_PASS',unchangedPriorFields:true,exactPolicy:true,consumers:prior.r5_5DM2.researchConsumer.consumers.length,negativeActivationChecks:4,dispatch:false,qualification:'NOT_QUALIFIED'}));
