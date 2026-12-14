// P07 v2 source collection only. No training or evaluation split access.
// Adapter binds new feedback scope to exact historical prior inference contract.
import {readFileSync,writeFileSync,mkdirSync,existsSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
import {runTabular,project,legal,choose,score} from '../r5_1-training/tabular_workflow.mjs';
import {loadModel} from '../r5_1-training/tabular_runtime.mjs';
const [source,out,sealPin]=process.argv.slice(2);
assert(source&&out&&!existsSync(out),'new output required');
const sha=b=>createHash('sha256').update(b).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const dig=x=>sha(canon(x)),raw=n=>readFileSync(join(source,n)),read=n=>JSON.parse(raw(n));
const seal=read('seal.json'),reg=read('registration.json'),coverage=read('coverage-row.json');
assert.equal(sha(raw('seal.json')),sealPin);
assert.equal(sealPin,'d334672d5b78a42b0e4ebd9b32b16b58b697bee5b2076ae9c21c96e9c9509844');
assert.equal(reg.scopeId,'r5.2.dm1.feedback-risk/v2');
assert.equal(seal.scopeId,reg.scopeId);
assert.equal(sha(raw('registration.json')),seal.registrationSha256);
assert.equal(sha(raw('coverage-row.json')),seal.coverageRowSha256);
for(const k of ['contractDigest','registrationDigest'])assert.equal(seal[k],reg[k]);
assert.equal(coverage.scopeId,reg.scopeId);assert.equal(coverage.contractDigest,reg.contractDigest);assert.equal(coverage.registrationDigest,reg.registrationDigest);
const h=read('handoff.json'),p=h.prior,old=read('scope-registration.json').scopes.find(s=>s.scopeId===reg.contract.priorScope);
const row=old.experimentDetails.find(r=>r.experimentRowId===p.name);
for(const n of ['prior.json','handoff.json','scope-registration.json'])assert.equal(sha(raw(n)),seal.sourcePins[n]);
assert.equal(p.candidateDigest,reg.contract.priorCandidateDigest);assert.equal(p.consumedDigest,reg.contract.priorTrainConsumptionDigest);
assert.equal(old.contractDigest,p.contractDigest);assert.equal(old.registrationDigest,p.registrationDigest);assert.equal(row.recipeDigest,p.recipeDigest);assert.equal(p.selectedOffset,0);
const workflowHash=sha(readFileSync(new URL('../r5_1-training/tabular_workflow.mjs',import.meta.url)));
const runtimeHash=sha(readFileSync(new URL('../r5_1-training/tabular_runtime.mjs',import.meta.url)));
assert.equal(workflowHash,p.runtime.find(x=>x.path.endsWith('/tabular_workflow.mjs')).sha256);
assert.equal(runtimeHash,p.runtime.find(x=>x.path.endsWith('/tabular_runtime.mjs')).sha256);
const data=raw('feedback.json');assert.equal(sha(data),seal.splits.feedback.sha256);const rows=JSON.parse(data);
const policy=reg.contract.collection,fields=reg.contract.visible.slice(0,4);
assert.equal(rows.length,policy.budget);assert.equal(rows.length,240);
assert.equal(new Set(rows.map(x=>x.id)).size,240);assert.equal(new Set(rows.map(x=>x.family)).size,48);
assert.equal(new Set(rows.map(x=>dig(x.visible))).size,240);
const prior=loadModel(join(source,'prior.json'),p.candidateDigest),seen=new Set(),events=[];
const request={mode:'RESEARCH_ONLY',scopeId:old.scopeId,contractDigest:old.contractDigest,registrationDigest:old.registrationDigest,experimentRowId:p.name,recipeDigest:p.recipeDigest,candidateDigest:p.candidateDigest};
for(const item of rows){
 const v=project(item.visible);assert.deepEqual(v,item.visible);assert.equal(typeof item.failure,'boolean');
 const mask=legal(v);let calls=0;
 const z=await runTabular({request,registration:old,recipeRow:row,modelPath:join(source,'prior.json'),visible:v,askOffset:0,executeNative:async(s,a)=>{
  assert.deepEqual(s,v);assert(mask.includes(a));assert.equal(++calls,1);
  return {action:a,effects:0,loss:a==='MONITOR'?8*Number(item.failure):a==='INSPECT'?2:3};
 }});
 assert.equal(calls,1);assert(z.runId&&z.workflowScopeId&&!seen.has(z.runId));seen.add(z.runId);
 assert.deepEqual(z.legal,mask);assert.equal(z.action,choose(score(prior,v),mask));
 assert.equal(z.origin,mask.length===1?'NATIVE_FORCED':'MODEL');
 assert.equal(z.nativeResult.effects,0);assert.equal(z.resultDigest,dig(z.nativeResult));
 const observed=z.action==='MONITOR';
 events.push({id:item.id,family:item.family,scopeId:reg.scopeId,inferenceScopeId:old.scopeId,visible:v,runId:z.runId,workflowScopeId:z.workflowScopeId,legal:mask,action:z.action,origin:z.origin,nativeResult:z.nativeResult,nativeResultDigest:z.resultDigest,observed,label:observed?Number(z.nativeResult.loss===8):null,candidateDigest:p.candidateDigest});
}
const fb=events.filter(e=>e.observed).map(e=>({id:e.id,family:e.family,runId:e.runId,nativeResultDigest:e.nativeResultDigest,x:fields.map(k=>e.visible[k]),y:e.label}));
const labels=[0,1].map(y=>fb.filter(e=>e.y===y).length),families=new Set(fb.map(e=>e.family)).size;
const sufficient=fb.length>=policy.minimumObserved&&families>=policy.minimumFamilies&&Math.min(...labels)>=policy.minimumEachLabel;
mkdirSync(out,{recursive:false});
const write=(n,x)=>{const b=JSON.stringify(x)+'\n';writeFileSync(join(out,n),b,{flag:'wx'});return sha(b)};
const receipt={schema:'dh-r52-p07-v2-collection/v1',status:sufficient?'SUFFICIENT_FOR_FUTURE_FORMAL_FIT':'NOT_ESTIMABLE',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,referenceSealDigest:seal.referenceSealDigest,referenceSealSha256:sealPin,sourceSha256:seal.splits.feedback.sha256,sourceAuthority:'SYNTHETIC_INTERNAL_RESEARCH_ONLY',priorCandidateDigest:p.candidateDigest,priorInferenceScopeId:old.scopeId,workflowHash,runtimeHash,collectorHash:sha(readFileSync(new URL(import.meta.url))),node:process.version,events:events.length,observed:fb.length,excluded:events.length-fb.length,contributingFamilies:families,labels,eventsSha256:write('events.json',events),consumedFeedbackSha256:write('feedback-rows.json',fb),formalFit:'BLOCKED_PENDING_D1_04_AND_D1_07',qualification:'NOT_QUALIFIED',limits:['Actual ordinary SDK synthetic source collection, not actual model update or independent evaluation.','No extra observations, counterfactual labels or evaluation partition access.','Prior inference scope remains exact; v2 collection scope linked separately.']};
console.log(JSON.stringify({...receipt,receiptSha256:write('collection-receipt.json',receipt)}));
