import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {execFileSync} from 'node:child_process';
import {domains,dimensions} from './closure-policy.mjs';
import {readR56PreparationCandidate as read} from '../r55-design/research-consumer.mjs';
const b=execFileSync('git',['show','705aea5d96ef61fd07ecab6aab0ed27d66c70846:docs/product/DomainHarness_v0.11.10_TASK_DAG.json'],{maxBuffer:16*1024*1024});
const p=fs.readFileSync(new URL('./inventory-source-only-proposal.json',import.meta.url));
const j=JSON.parse(p),hash=x=>createHash('sha256').update(x).digest('hex');
assert.equal(j.files.length,6);
for(const f of j.files){
 const line=execFileSync('git',['ls-tree',j.sourceHead,'--',f.path],{encoding:'utf8'}).trim();
 assert.equal(line,'100644 blob '+f.gitBlob+'\t'+f.path);
 assert(!f.path.includes('reference')&&!f.path.includes('adapt10'));
}
const ledger=Object.fromEntries(dimensions.map(k=>[k,{spent:0,cap:10,requested:k==='cpuMillis'?1:0}]));
const s={active:true,domainOrder:[...domains],focus:'catalog',domain:'inventory-fulfillment',gpuActive:0,prepActive:0,blockedOperation:false,deniedOperationOverlap:false,independentAccess:false,scopeReady:true,sourceReady:true,projectionBound:true,exactAdmission:true,operationAuthorized:true,hardFailure:false,budgetAuthorized:true,priorCostsRetained:true,ledgerIdentityBound:true,ledger,priorFocusHold:true,independentScope:true,operation:'PREP',prepMode:'SOURCE_ONLY',boundPrepMode:'SOURCE_ONLY',prepContractBound:true,prepOperation:'READ_ONLY_SOURCE_LINEAGE',dataMutation:false,externalGeneration:false,modelEvaluation:false,modelInference:false,fit:false,scheduleBlob:j.activeDagBlob,authorizedOverride:false,proposalSHA256:hash(p)};
const sparse=[...domains];delete sparse[5];
const mutated=Buffer.from(JSON.stringify({...j,files:[]}));
const cases=[[s,b,p,'PREPARATION_CANDIDATE_ONLY'],[{...s,domainOrder:sparse},b,p,'HOLD'],[{...s,proposalSHA256:hash(mutated)},b,mutated,'HOLD'],[{...s,proposalSHA256:'0'.repeat(64)},b,p,'HOLD'],[{...s,domain:'repair-quote'},b,p,'HOLD'],[{...s,prepMode:'AUTHORIZED_TRAIN_CAL_DEV_PREPARATION'},b,p,'HOLD'],[{...s,operationAuthorized:false},b,p,'HOLD'],[{...s,deniedOperationOverlap:true},b,p,'HOLD'],[{...s,independentAccess:true},b,p,'HOLD'],[{...s,ledger:{...ledger,modelTurns:{spent:0,cap:10,requested:1}}},b,p,'HOLD'],[{...s,ledger:{...ledger,cpuMillis:{spent:0,cap:20000,requested:10001}}},b,p,'HOLD'],[{...s,ledger:{...ledger,failedAttempts:{spent:0,cap:10,requested:2}}},b,p,'HOLD'],[s,null,p,'HOLD'],[s,b,null,'HOLD']];
for(const raw of ['null','{','[]','false','1','"wrong"','{}']){
 const bytes=Buffer.from(raw);
 cases.push([{...s,proposalSHA256:hash(bytes)},b,bytes,'HOLD']);
}
cases.push([{...s,ledger:{...ledger,peakRssMiB:{spent:0,cap:300,requested:256}}},b,p,'PREPARATION_CANDIDATE_ONLY']);
cases.push([{...s,ledger:{...ledger,peakRssMiB:{spent:0,cap:300,requested:257}}},b,p,'HOLD']);
for(const [x,c,m,want] of cases){const r=read(x,c,m);assert.equal(r.status,want);assert.equal(r.dispatch,false);assert.equal(r.authority,'NONE');assert.equal(r.qualification,false);}
console.log(JSON.stringify({status:'R56_PREPARATION_ENTRY_PASS',fixtures:cases.length,sourceMetadataPins:j.files.length,dispatch:false,actualPreparationReady:false}));
