// M170 domain-relation intermediate representation. No semantic oracle; source identity is not truth.
import assert from 'node:assert/strict';
import {projectObservedPreview} from './m160-preview-boundary.mjs';
const exact=(v,k)=>v&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===k.slice().sort().join('|');
export function relationInput(x,receipts){
 const p=projectObservedPreview(x.task,{focus:'feasibility',requestIds:x.task.requests.map(q=>q.id)},receipts);
 assert(Array.isArray(x.notes)&&new Set(x.notes.map(n=>n.id)).size===x.notes.length,'NOTE_IDS');
 assert(Array.isArray(x.roles)&&x.roles.length>=2&&new Set(x.roles).size===x.roles.length,'ROLE_IDS');
 return {projection:p,visible:{language:x.task.language,question:x.task.question,sourceNotes:x.notes,roleCandidates:x.roles,actualPreviewEvidence:p.residualInput.evidence}};
}
export function renderRelation(x,receipts,draft){
 const {projection:p,visible:v}=relationInput(x,receipts);
 assert(exact(draft,['target','ruleSource','observationSource','conditionState','owner','action']),'RELATION_SCHEMA');
 assert(x.task.requests.some(q=>q.id===draft.target),'TARGET');
 assert(['MISSING','SATISFIED','UNCERTAIN'].includes(draft.conditionState),'CONDITION');
 assert(v.roleCandidates.includes(draft.owner),'ROLE');
 const rule=x.notes.find(n=>n.id===draft.ruleSource),obs=x.notes.find(n=>n.id===draft.observationSource);
 assert(rule&&obs&&rule.id!==obs.id,'SOURCE_IDS');
 assert(typeof draft.action==='string'&&draft.action.trim()&&draft.action.length<=250&&!/[\p{N}\p{Sc}]/u.test(draft.action.normalize('NFKC')),'ACTION_TEXT');
 const zh=x.task.language==='zh';
 const deterministic=p.ledger.map(e=>({requestId:e.requestId,status:e.previewStatus,next:e.previewStatus==='REJECTED_PREVIEW'?(zh?'调整该请求或预算后再预览。':'Revise this request or budget before another preview.'):(zh?'仅进入预算评审，不代表授权。':'Eligible for budget review only, not approval.')})); 
 return {status:'SEMANTIC_REVIEW_REQUIRED',publishable:false,authority:p.authority,ledger:p.ledger,deterministic,relation:{target:draft.target,rule:{id:rule.id,text:rule.text},observation:{id:obs.id,text:obs.text},conditionState:draft.conditionState,owner:draft.owner,action:draft.action},disclaimer:zh?'预算预览不构成业务授权。':'Quote preview does not establish downstream authorization.'};
}
export function screenDirect(x,receipts,draft){
 const {projection:p}=relationInput(x,receipts);
 assert(exact(draft,['implication','conditionalNextStep','evidenceIds']),'DIRECT_SCHEMA');
 assert(Array.isArray(draft.evidenceIds)&&draft.evidenceIds.length===2&&new Set(draft.evidenceIds).size===2&&draft.evidenceIds.every(id=>x.notes.some(n=>n.id===id)),'DIRECT_SOURCE_IDS');
 for(const k of ['implication','conditionalNextStep'])assert(typeof draft[k]==='string'&&draft[k].trim()&&draft[k].length<=400&&!/[\p{N}\p{Sc}]/u.test(draft[k].normalize('NFKC')),'DIRECT_TEXT');
 return {status:'SEMANTIC_REVIEW_REQUIRED',publishable:false,authority:p.authority,ledger:p.ledger,untrustedDraft:draft};
}
