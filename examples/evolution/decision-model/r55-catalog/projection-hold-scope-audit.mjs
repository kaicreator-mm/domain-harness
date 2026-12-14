import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {bind,digest} from '../r52-dm2-compact/compact.mjs';
const read=x=>JSON.parse(fs.readFileSync(x));
const local=n=>read(new URL(n,import.meta.url));
const q=local('train-role-conflict-quarantine.json'),previous=local('contextual-proposal-projection-result.json');
const [base,...roots]=process.argv.slice(2);assert.equal(roots.length,3);
const source=new Map(),author=new Map();
for(const [i,p] of roots.entries()){
 const raw=fs.readFileSync(p),b=q.batches[i];
 assert.equal(createHash('sha256').update(raw).digest('hex'),b.inputSHA256);
 for(const r of JSON.parse(raw))source.set(r.id,r);
 for(const a of read(base+'/BATCH-00'+b.batch+'.json'))author.set(a.caseId,a);
}
const rows=[];
for(const p of previous.rows.filter(r=>['CONTEXT_NOT_REPRESENTABLE','REQUEST_SCOPE_DISAGREEMENT'].includes(r.reason))){
 const r=source.get(p.caseId),a=author.get(p.caseId),b=a.businessFocus;
 assert.equal(digest(r.task),p.sourceTaskDigest);assert.equal(digest(a),p.candidateDigest);
 const o=a.explicitContextualObligations;assert.equal(o.length,1);
 let disposition,planDigest=null;
 if(p.reason==='CONTEXT_NOT_REPRESENTABLE'){
  assert.equal(b.compatibleFocus,'remaining');assert.deepEqual(b.requestedItems,['A']);assert.deepEqual(b.requestIds,['A']);
  assert.deepEqual(r.task.requests.map(x=>x.id),['A']);
  assert.equal(o[0].obligationType,'INDEPENDENT_CAP_NO_POOLING');assert.equal(o[0].boundTarget,'A');
  assert.equal(o[0].verbatimEvidence.verbatim,'在独立限额内');
  assert(r.task.question.includes('在独立限额内'));
  const plan=bind(r.task,{action:'PROPOSE',focus:'remaining',requestIds:['A']});
  assert.equal(plan.length,1);assert.deepEqual(plan[0].args,r.task.requests[0].request);
  planDigest=digest(plan);disposition='SINGLE_NATIVE_CAP_CANDIDATE_NOT_PAIR_CONTEXT';
 }else{
  assert.equal(b.compatibleFocus,'restrictedLedger');assert.deepEqual(b.requestedItems,['A']);assert.deepEqual(b.requestIds,['A','B']);
  assert.deepEqual(r.task.requests.map(x=>x.id),['A','B']);
  assert.equal(o[0].obligationType,'RESTRICTED_LEDGER_NON_TRANSFERABLE');
  assert.deepEqual(o[0].boundTargets,['A','B']);
  assert(/check A without moving funds from B/u.test(r.task.question)||/核查A.{0,20}(?:调拨|调剂|转移)|核查A.{0,20}不得.{0,20}B|核查A.{0,20}不.{0,20}B/u.test(r.task.question),'REVIEW_VISIBLE_SCOPE');
  disposition='FOCAL_A_CONTEXT_PAIR_NOT_NATIVE_CALL_SET';
 }
 rows.push({caseId:p.caseId,family:p.family,sourceTaskDigest:p.sourceTaskDigest,candidateDigest:p.candidateDigest,originalHold:p.reason,disposition,planDigest,dispatchAllowed:false,fitAuthorized:false});
}
const counts={};for(const r of rows)counts[r.disposition]=(counts[r.disposition]??0)+1;
assert.equal(rows.length,64);assert.equal(new Set(rows.map(r=>r.family)).size,32);
console.log(JSON.stringify({schema:'dh-r55-projection-hold-scope-audit/v1',status:'RESEARCH_CANDIDATE_SCOPE_DISTINCTION_NO_HOLD_RELEASE',counts,rows,sourceHoldsRetained:184,projectionHoldsRetained:248,fitAuthorized:false,admitted:0,modelCalls:0,nativeCalls:0,limits:'Post-hoc lexical contract witnesses, not semantic qualification. Focal item does not automatically authorize a call to another item. Single-cap plan only structurally bound; original HOLD retained.'},null,2));
