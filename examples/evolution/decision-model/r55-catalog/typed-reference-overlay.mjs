import fs from 'node:fs';import assert from 'node:assert/strict';import {digest} from '../r52-dm2-compact/compact.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const batches=[['pilot-01-inputs.json','pilot-01-candidate-references.json'],['pilot-02-cal-inputs.json','pilot-02-cal-references.json'],['pilot-02-dev-inputs.json','pilot-02-dev-references.json'],['pilot-03-train-inputs.json','pilot-03-train-references.json'],['pilot-04-inputs.json','pilot-04-references.json']];
const rows=[],issues=[];
for(const [input,ref] of batches){
 const cases=read(input),refs=read(ref),map=new Map(cases.map(x=>[x.id,x]));
 for(const r of refs){
  const task=map.get(r.id);assert(task&&task.family===r.family);
  const s=task.stratum,cl=r.semanticClauses??[],next=Object.entries(r.expectedFacts).filter(([,v])=>v.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}));
  let role=null,condition=null;
  if(s==='restrictedLedger'){condition='NO_TRANSFER';next.push({kind:'NO_TRANSFER_BETWEEN_PREVIEWS'})}
  if(s==='mandatoryDependency'){condition='MANDATORY';role=r.contextRole??['A','B'].find(id=>cl.some(x=>x.startsWith(id+'_MANDATORY')));assert(role);next.push({kind:r.expectedFacts[role].status==='COMPLETE'?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION',id:role})}
  if(s==='conditionalReimbursement'){condition='REIMBURSEMENT';role=r.contextRole??['A','B'].find(id=>cl.some(x=>x.startsWith(id+'_REIMBURSEMENT')||x===id+'_CONFIRM_REIMBURSEMENT'));assert(role);next.push({kind:'VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED',id:role})}
  if(s==='priorClearance'){
   condition='CURRENT_AUTHORIZATION';role=r.contextRole??['A','B'].find(id=>cl.includes(id+'_CURRENT_APPROVAL_SEPARATE'))??(r.id.includes('train-0019')?'A':r.id.includes('train-0020')?'B':null);assert(role);
   next.push({kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id:role});
   // Original Dev questions make actual authorization handoff conditional on eligibility, whereas current typed action denotes verification only.
   if(!r.expectedNext&&task.split==='dev'&&r.expectedFacts[role].status==='REJECT')issues.push({id:r.id,reason:'CONDITIONAL_CURRENT_AUTHORIZATION_HANDOFF_NEEDS_SEMANTIC_ASSESSOR',sourceClauses:cl});
  }
  if(r.expectedNext)assert.deepEqual(next,r.expectedNext,r.id);
  rows.push({id:r.id,family:r.family,split:task.split,sourceReferenceDigest:digest(r),sourceTaskDigest:digest(task.task),expectedProposal:r.expectedProposal,expectedFacts:r.expectedFacts,expectedDerived:r.expectedDerived,expectedNext:next,contextCondition:condition,contextRole:role,clarification:r.expectedProposal.action==='ASK'?'DECISION_CRITERION':null,semanticClauses:cl,status:'IMPLEMENTER_TYPED_REFERENCE_CANDIDATE'});
 }
}
assert.equal(rows.length,450);assert.equal(new Set(rows.map(x=>x.id)).size,450);
console.log(JSON.stringify({schema:'dh-r55-typed-artifact-reference-overlay/v1',status:'CANDIDATE_NOT_SEALED_OR_SCORED',rows,issues,authority:'NONE',modelCalls:0,devScored:0,heldout:'NOT_READ',limits:'Typed verification cannot independently certify prose meaning, role ambiguity, contextual completeness, or shared mechanism independence. Original source references unchanged.'},null,2));
