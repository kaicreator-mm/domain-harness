// Shared protocol, independent of tokenizer/model architecture. No inference or action authority.
import assert from 'node:assert/strict';
import {bind,observe,digest,validateTask} from '../r52-dm2-compact/compact.mjs';
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===keys.slice().sort().join('|');
const sorted=x=>[...x].sort();
export function plan(task,proposal,eligibleIds){
 const available=[...validateTask(task).keys()];
 assert(Array.isArray(eligibleIds)&&new Set(eligibleIds).size===eligibleIds.length&&eligibleIds.every(id=>available.includes(id)),'HOST_SCOPE');
 const calls=bind(task,proposal);
 assert(calls.every(x=>eligibleIds.includes(x.requestId)),'OUTSIDE_ELIGIBLE_SCOPE');
 return {proposal:structuredClone(proposal),calls,origin:'SUPPLIED_PROPOSAL',authority:'READ_ONLY'};
}
export function consume(task,planResult,host,eligibleIds){
 const p=plan(task,planResult.proposal,eligibleIds);assert.deepEqual(p,planResult,'PLAN_DRIFT');
 assert(host.effects===0&&host.calls===p.calls.length&&Array.isArray(host.receipts)&&host.receipts.length===p.calls.length,'HOST_RECEIPT_COUNT_OR_EFFECT');
 if(!p.calls.length){assert.equal(host.status,'ASK');return {kind:'ASK',proposal:p.proposal,question:task.question,allowedClarifications:['DECISION_CRITERION'],evidence:[],authority:'NONE',publication:'DRAFT_ONLY'}}
 assert.equal(host.status,'OBSERVED');assert.equal(new Set(host.receipts.map(r=>r.runId)).size,host.receipts.length,'DUPLICATE_RUN');
 const x=observe(task,p.proposal,host.receipts);
 const evidence=Object.entries(x.input.observedQuoteFacts).map(([id,f])=>({id:'preview:'+id,requestId:id,facts:f,source:x.links[id],commitment:'NOT_ESTABLISHED',authority:'NONE'}));
 return {kind:'ADVISE',proposal:p.proposal,question:task.question,evidence,authority:'NONE',publication:'DRAFT_ONLY'};
}
export function screen(input,draft){
 if(input.kind==='ASK'){
  assert(exact(draft,['kind','clarification','question'])&&draft.kind==='ASK'&&input.allowedClarifications.includes(draft.clarification),'ASK_SCHEMA');
  assert(typeof draft.question==='string'&&draft.question.trim().length>0&&draft.question.length<=400&&/[?？]/u.test(draft.question),'EXPLICIT_QUESTION');
  return {status:'SEMANTIC_REVIEW_REQUIRED',publishable:false,draft:structuredClone(draft),authority:'NONE'};
 }
 assert(input.kind==='ADVISE'&&exact(draft,['kind','claims','nextStep'])&&draft.kind==='ADVISE','ADVISE_SCHEMA');
 assert(Array.isArray(draft.claims)&&draft.claims.length>0&&draft.claims.length<=8,'CLAIM_COUNT');
 const by=new Map(input.evidence.map(e=>[e.id,e]));const seen=new Set();
 for(const c of draft.claims){
  assert(exact(c,['evidenceId','field','value']),'CLAIM_SCHEMA');
  const e=by.get(c.evidenceId);assert(e&&Object.hasOwn(e.facts,c.field),'UNBOUND_CLAIM');
  assert(!seen.has(c.evidenceId+':'+c.field),'DUPLICATE_CLAIM');seen.add(c.evidenceId+':'+c.field);
  assert.deepEqual(c.value,e.facts[c.field],'FACT_MISMATCH');
 }
 const s=draft.nextStep;assert(exact(s,['kind','evidenceIds','reason'])&&['CARRY_PREVIEW','REVISE_CONSTRAINTS','ASK','ESCALATE','VERIFY'].includes(s.kind),'NEXT_STEP_SCHEMA');
 assert(Array.isArray(s.evidenceIds)&&s.evidenceIds.length>=1&&new Set(s.evidenceIds).size===s.evidenceIds.length&&s.evidenceIds.every(id=>by.has(id)),'NEXT_STEP_EVIDENCE');
 if(s.kind==='CARRY_PREVIEW')assert(s.evidenceIds.every(id=>by.get(id).facts.status==='COMPLETE'),'REJECTED_PREVIEW');
 assert(typeof s.reason==='string'&&s.reason.trim()&&s.reason.length<=400&&!/[\p{N}\p{Sc}]/u.test(s.reason.normalize('NFKC')),'RESIDUAL_REASON');
 return {status:'SEMANTIC_REVIEW_REQUIRED',publishable:false,draft:structuredClone(draft),authority:'NONE'};
}
