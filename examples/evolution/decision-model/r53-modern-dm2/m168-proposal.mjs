// M168 legal decision menu, exact native binding; not a semantic oracle or authority grant.
import assert from 'node:assert/strict';
import {bind,observe,validateTask} from '../r52-dm2-compact/compact.mjs';
const definitions={feasibility:'Check whether the selected quote requests fit their individual confirmed budgets.',remaining:'Report the remaining amount for selected eligible quotes.',increment:'Assess an explicitly requested incremental quantity or upgrade, subject to native evidence.',largerRemaining:'Compare remaining amounts of both selected eligible quotes.',budgetBoundary:'Explain a selected quote budget limit or rejection.'};
export function menu(task){
 const ids=[...validateTask(task).keys()];const list=[{choice:'ASK_CRITERION',description:'Ask for a missing comparison or decision criterion. No tool call.',proposal:{action:'ASK',focus:'clarifyCriterion',requestIds:[]}}];
 const sets=ids.map(id=>[id]);if(ids.length===2)sets.push(ids);
 for(const [focus,description] of Object.entries(definitions))for(const set of sets){
 if(focus==='largerRemaining'&&set.length!==2)continue;
 list.push({choice:'P_'+focus+'_'+set.map(id=>ids.indexOf(id)+1).join('_'),description,proposal:{action:'PROPOSE',focus,requestIds:set}});
 }
 for(const item of list)bind(task,item.proposal);return list;
}
export function select(task,reply){
 assert(reply&&typeof reply==='object'&&!Array.isArray(reply)&&Object.keys(reply).join('|')==='choice'&&typeof reply.choice==='string','CHOICE_SCHEMA');
 const item=menu(task).find(x=>x.choice===reply.choice);assert(item,'UNKNOWN_CHOICE');
 return {proposal:structuredClone(item.proposal),calls:bind(task,item.proposal),origin:'MODEL_SELECTED_LEGAL_MENU'};
}
export function project(task,proposal,receipts){
 assert(new Set(receipts.map(x=>x.runId)).size===receipts.length,'UNIQUE_RUNS');
 const post=observe(task,proposal,receipts);
 const ledger=Object.entries(post.input.observedQuoteFacts).map(([id,f])=>({requestId:id,previewStatus:f.status==='COMPLETE'?'ELIGIBLE_PREVIEW':'REJECTED_PREVIEW',...(f.status==='COMPLETE'?{totalCents:f.totalCents,remainingCents:f.remainingCents}:{reasonCode:f.reasonCode}),source:post.links[id]}));
 return {ledger,visible:{language:task.language,question:task.question,focus:proposal.focus,evidence:ledger.map(({requestId,previewStatus,reasonCode})=>({requestId,previewStatus,...(reasonCode?{reasonCode}:{})})),authority:'READ_ONLY_PREVIEW_NOT_APPROVAL'},publishable:false};
}
export function screen(projected,draft){
 assert(draft&&Object.keys(draft).sort().join('|')==='advice|outcomes','DRAFT_SCHEMA');
 assert(Array.isArray(draft.outcomes)&&draft.outcomes.length===projected.ledger.length,'OUTCOME_COUNT');
 for(const e of projected.ledger){const match=draft.outcomes.filter(x=>x&&Object.keys(x).sort().join('|')==='requestId|status'&&x.requestId===e.requestId);assert(match.length===1&&match[0].status===e.previewStatus,'OUTCOME_PARITY')}
 assert(typeof draft.advice==='string'&&draft.advice.trim()&&draft.advice.length<=400&&!/[\p{N}\p{Sc}]/u.test(draft.advice.normalize('NFKC')),'DRAFT_TEXT');
 return {status:'SEMANTIC_REVIEW_REQUIRED',publishable:false,ledger:projected.ledger,untrustedDraft:draft};
}
