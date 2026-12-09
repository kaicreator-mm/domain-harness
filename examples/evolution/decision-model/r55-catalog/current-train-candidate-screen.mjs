// Current inspection contract; historical datasets and experiment pins stay immutable.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r52-dm2-compact/compact.mjs';
const sha=x=>createHash('sha256').update(x).digest('hex');
export function screen({datasetBytes,compilation,panelBytes,quarantineBytes,expectedQuarantineSHA256}){
 assert.match(expectedQuarantineSHA256,/^[0-9a-f]{64}$/u);
 assert.equal(sha(quarantineBytes),expectedQuarantineSHA256,'QUARANTINE_HASH');
 assert.equal(sha(datasetBytes),compilation.datasetSHA256,'DATASET_HASH');
 assert.equal(sha(panelBytes),compilation.panelSHA256,'PANEL_HASH');
 assert.equal(compilation.fitAuthorized,false);
 const panel=JSON.parse(panelBytes),q=JSON.parse(quarantineBytes),rows=datasetBytes.toString().trim().split('\n').map(JSON.parse);
 assert.equal(q.schema,'dh-r55-train-role-conflict-quarantine/v1');
 assert.equal(q.fitAuthorized,false);
 assert.equal(rows.length,compilation.visibleExamples);
 assert.equal(rows.length,compilation.lineage.length);
 const held=new Map(),heldIds=new Set();
 for(const batch of q.batches){
  assert.equal(batch.cases,2*batch.families);
  for(const h of batch.holds){
   assert(!held.has(h.family),'DUPLICATE_HOLD');
   assert(h.status.startsWith('HOLD_')&&h.fitEligible===false);
   assert.equal(h.caseIds.length,2);
   assert.equal(new Set(h.caseIds).size,2);
   for(const id of h.caseIds){assert(id.startsWith(h.family+'-')&&!heldIds.has(id),'HOLD_CASE_BINDING');heldIds.add(id)}
   held.set(h.family,{...h,sourceManifestSHA256:batch.manifestSHA256});
  }
 }
 assert.equal(held.size,q.holdFamilies);
 assert.equal(heldIds.size,q.holdCases);
 const byFamily=new Map(panel.selected.map(x=>[x.family,x]));
 assert.equal(byFamily.size,panel.selected.length);
 const seen=new Set(),decisions=[];
 for(const [i,row] of rows.entries()){
  const l=compilation.lineage[i],f=byFamily.get(l.family);
  assert(f&&!seen.has(l.family),'FAMILY_BINDING');seen.add(l.family);
  assert(!compilation.heldFamilies.includes(l.family),'PREVIOUSLY_HELD');
  assert.equal(digest(row),l.exampleDigest,'EXAMPLE_DIGEST');
  assert.deepEqual(row.input,f.visible);
  assert.deepEqual(row.target,f.proposal);
  assert.equal(f.cases.length,2);
  assert.deepEqual(l.caseDigests,f.cases.map(c=>c.caseDigest));
  const h=held.get(l.family);
  if(h){
   assert.equal(h.sourceManifestSHA256,panel.sourceManifestSHA256,'HOLD_SOURCE_MANIFEST');
   assert.equal(h.questionSHA256,sha(row.input.question),'HOLD_QUESTION_HASH');
   assert.deepEqual([...h.caseIds].sort(),f.cases.map(c=>c.id).sort(),'HOLD_PAIR_IDS');
   for(const s of h.evidence){assert.equal([...row.input.question].slice(s.start,s.end).join(''),s.quote,'HOLD_SPAN_BINDING')}
   assert.equal(h.offsetUnit,'UNICODE_CODE_POINT');
  }
  decisions.push({family:l.family,exampleDigest:l.exampleDigest,caseIds:f.cases.map(c=>c.id),status:h?h.status:'CANDIDATE_ONLY_NO_FIT_AUTHORITY',fitEligible:false});
 }
 return {schema:'dh-r55-current-train-candidate-screen/v1',status:'INSPECTION_ONLY_FIT_BLOCKED',datasetSHA256:compilation.datasetSHA256,quarantineSHA256:expectedQuarantineSHA256,reviewedProposalFamilies:rows.length,newHoldFamilies:decisions.filter(x=>x.status.startsWith('HOLD_')).length,remainingCandidateFamilies:decisions.filter(x=>x.status==='CANDIDATE_ONLY_NO_FIT_AUTHORITY').length,previouslyHeldFamilies:compilation.heldFamilies.length,previousHoldsAlsoInRegister:compilation.heldFamilies.filter(x=>held.has(x)).length,fitAuthorized:false,admitted:0,decisions};
}
export function requireInspectionPurpose(purpose){assert.equal(purpose,'INSPECT_CANDIDATE','FIT_NOT_AUTHORIZED')}
