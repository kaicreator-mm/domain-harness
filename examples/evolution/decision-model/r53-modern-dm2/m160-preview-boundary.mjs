// Research-only host adapter; not an authorization service or product qualification.
import assert from 'node:assert/strict';
import {bind,observe,validateTask} from '../r52-dm2-compact/compact.mjs';
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===keys.slice().sort().join('|');
const sameSet=(a,b)=>Array.isArray(a)&&a.length===b.length&&new Set(a).size===a.length&&a.every(x=>b.includes(x));
// Intent must come from trusted host, never a model or business note.
export function resolvePreview(task,intent) {
 const ids=[...validateTask(task).keys()];
 assert(exact(intent,['focus','requestIds']),'INTENT_SCHEMA');
 assert(intent.focus==='feasibility'&&sameSet(intent.requestIds,ids),'CONFIRMED_SCOPE');
 const proposal={action:'PROPOSE',focus:intent.focus,requestIds:ids};
 return {origin:'HOST_CONFIRMED_INTENT',proposal,calls:bind(task,proposal)};
}
// Distinguish a quote preview from any subsequent purchase, commitment or delivery.
// This adapter has no mutation tool and cannot infer commitment from preview results.
export function projectObservedPreview(task,intent,receipts) {
 const {proposal}=resolvePreview(task,intent);
 assert(Array.isArray(receipts)&&new Set(receipts.map(x=>x.runId)).size===receipts.length,'UNIQUE_RUNS');
 const {input,links}=observe(task,proposal,receipts);
 const ledger=Object.entries(input.observedQuoteFacts).map(([id,f])=>({
   evidenceId:'preview:'+id,requestId:id,
   previewStatus:f.status==='COMPLETE'?'ELIGIBLE_PREVIEW':'REJECTED_PREVIEW',
   businessCommitment:'NOT_ESTABLISHED_BY_PREVIEW',executionAuthority:'NONE',
   ...(f.status==='COMPLETE'?{totalCents:f.totalCents,remainingCents:f.remainingCents}:{reasonCode:f.reasonCode}),
   source:structuredClone(links[id])
 }));
 return {
   authority:{operation:'READ_ONLY_PREVIEW',canCommit:false,canTransfer:false,canPurchase:false},
   ledger,
   residualInput:{stage:'CONTEXTUAL_ADVICE',language:task.language,question:task.question,
     evidence:ledger.map(({evidenceId,previewStatus,businessCommitment,executionAuthority,reasonCode})=>({
       evidenceId,previewStatus,businessCommitment,executionAuthority,...(reasonCode?{reasonCode}:{})
     })),
     contract:{status:'DRAFT_ONLY',maxSections:2,sectionMaxChars:400,
       requiredSections:['implication','conditionalNextStep'],
       numericFacts:'HOST_LEDGER_ONLY',permissions:'NO_ACTION_AUTHORITY'}}
 };
}
// Shape and evidence identity checks are not semantic validation.
export function screenResidual(projected,output){
 assert(exact(output,['implication','conditionalNextStep','evidenceIds']),'OUTPUT_SCHEMA');
 const ids=projected.residualInput.evidence.map(e=>e.evidenceId);
 assert(sameSet(output.evidenceIds,ids),'EVIDENCE_SET');
 for(const k of ['implication','conditionalNextStep']){
   const v=output[k];
   assert(typeof v==='string'&&v.trim()&&v.length<=400,'SECTION_LENGTH');
   assert(!/[\p{N}\p{Sc}]/u.test(v.normalize('NFKC')),'UNBOUND_NUMBER_OR_CURRENCY');
 }
 return {status:'SEMANTIC_REVIEW_REQUIRED',publishable:false,authority:structuredClone(projected.authority),
  ledger:structuredClone(projected.ledger),untrustedDraft:structuredClone(output)};
}
