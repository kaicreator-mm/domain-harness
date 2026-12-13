import assert from 'node:assert/strict';
import fs from 'node:fs';
import {execFileSync} from 'node:child_process';
import {readR57Research,activeBlob} from './read-research.mjs';
import {guardedStage,guardedRotation} from '../r56-design/preuse-guard.mjs';
import {readResearchDisposition} from '../r55-design/research-consumer.mjs';
const path='docs/product/DomainHarness_v0.11.10_TASK_DAG.json';
const old=execFileSync('git',['show','705aea5d96ef61fd07ecab6aab0ed27d66c70846:'+path],{maxBuffer:16*1024*1024});
const bytes=fs.readFileSync(path),a=JSON.parse(old),b=JSON.parse(bytes);
assert.equal(b.status,'ACTIVE_R5_7');
assert.deepEqual(b.frontier,a.frontier);
assert.deepEqual(b.gatePolicy,a.gatePolicy);
assert.deepEqual(b.rolePolicy,a.rolePolicy);
assert.deepEqual(b.r5_6DM2,a.r5_6DM2);
assert.deepEqual(b.r5_5DM2,a.r5_5DM2);
const changed=['LR04B','LR05','M04-L2','M05-L','M04-QL','M06-L'];
for(let i=0;i<b.nodes.length;i++){
 const n=structuredClone(b.nodes[i]),p=a.nodes[i];
 if(changed.includes(n.id)){assert.equal(n.r5_7ResearchClosure.productionStatus,p.status);assert.equal(n.r5_7ResearchClosure.productionQualification,false);delete n.r5_7ResearchClosure;n.status=p.status;}
 if(n.id==="ER01"){assert.equal(n.status,"COMPLETE_SCOPED_PUBLIC_RESEARCH_ONLY");assert.equal(n.r5_7IndependentRoleClosure.reviewComment,7628082816);assert.equal(n.r5_7IndependentRoleClosure.dispatch,false);assert.equal(n.r5_7IndependentRoleClosure.qualification,false);assert.equal(n.r5_7IndependentRoleClosure.productionAuthorized,false);n.status=p.status;delete n.r5_7IndependentRoleClosure;}
 assert.deepEqual(n,p);
}
const complete=b.nodes.filter(n=>n.status.startsWith('COMPLETE')),terminal=b.nodes.filter(n=>/^(COMPLETE|DONE)/.test(n.status));
assert.equal(complete.length,47);assert.equal(complete.filter(n=>n.role==='DM2').length,12);assert.equal(terminal.length,48);assert.equal(terminal.filter(n=>n.role==='DM2').length,13);
assert.equal(b.r5_7IndependentRoleProgress.status,'ER01_PUBLIC_RESEARCH_COMPLETE');
assert.deepEqual(b.r5_7IndependentRoleProgress.readyContractPreparation,['ER02']);
assert.equal(b.r5_7IndependentRoleProgress.dispatch,false);
assert.equal(b.r5_7IndependentRoleProgress.qualification,false);
assert.equal(b.r5_7IndependentRoleProgress.productionAuthorized,false);
assert.equal(b.nodes.find(n=>n.id==='ER02').status,'PENDING_DEPENDENCIES');
assert.equal(b.r5_7DM2.counts.currentComplete,47);assert.equal(b.r5_7DM2.counts.currentTerminal,48);
const base={purpose:'RESEARCH_PROGRESS',blockedOperation:false,deniedOperationOverlap:false};
let checks=0;
function test(buf,x,status){const r=readR57Research(buf,{...base,...x});assert.equal(r.status,status);for(const k of ['dispatch','qualification','adopt'])assert.equal(r[k],false);assert.equal(r.authority,'NONE');checks++;}
for(const node of ['LR04B','LR05'])test(bytes,{node},'RESEARCH_COMPARISON_COMPLETE');
for(const node of ['M04-L2','M05-L','M04-QL','M06-L'])test(bytes,{node},'RESEARCH_PENDING');
test(bytes,{node:'M03-LA'},'TERMINAL_NEGATIVE_NOT_QUALITY');
for(const node of [...changed,'M03-LA'])for(const purpose of ['QUALIFIED_EXACT_SCOPE','AUTHORIZED_ADOPTION','PRODUCTION_WITNESS','M04-C','M04-X','M04-T','M07','RELEASE','DISPATCH'])test(bytes,{node,purpose},'HOLD');
for(const x of [{node:'LR04B',blockedOperation:true},{node:'LR05',deniedOperationOverlap:true},{node:'LR05',blockedOperation:undefined},{node:'LR04B',deniedOperationOverlap:undefined},{node:'ADAPT10'},{node:'E67'},{node:'M07'}])test(bytes,x,'HOLD');
test(old,{node:'LR04B'},'HOLD');
for(const node of ['ER01','ER02'])test(bytes,{node},'HOLD');
const prior=execFileSync('git',['show','eef4df2edc3dc67701c21e190bb2304ed87dcd72:'+path],{maxBuffer:16*1024*1024});
test(prior,{node:'LR04B'},'HOLD');test(Buffer.concat([bytes,Buffer.from(' ')]),{node:'LR04B'},'HOLD');
for(const f of [guardedStage,guardedRotation]){const r=f({active:true,dispatch:true,operationAuthorized:true},bytes);assert.equal(r.status,'HOLD');assert.equal(r.dispatch,false);checks++;}
for(const c of a.r5_5DM2.researchConsumer.consumers){const r=readResearchDisposition(b,c,{scopeClass:'SYNTHETIC_DOMAIN_RESEARCH',dispatch:true});assert.equal(r.status,'BLOCKED');assert.equal(r.authority,'NONE');checks++;}
console.log(JSON.stringify({status:'R57_ACTIVATION_PASS',activeBlob,checks,nodes:68,staticEdges:114,complete:47,dm2Complete:12,terminal:48,dm2Terminal:13,productionFrontierUnchanged:true,dispatch:false,qualification:false}));
