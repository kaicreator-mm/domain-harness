// TM01 native structured criterion control; never infer intent from text or archived labels.
import assert from 'node:assert/strict';
import {plan,consume} from './tm01_bridge.mjs';
export function nativePlan(task, eligibleIds, criterion) {
  // criterion must be explicitly provided by trusted host, not a model or oracle.
  const ask={action:'ASK',focus:'clarifyCriterion',requestIds:[]};
  if (criterion===null) return plan(task,ask,eligibleIds);
  assert(criterion && Object.keys(criterion).sort().join('|')==='focus|requestIds','CRITERION_SCHEMA');
  const {focus,requestIds}=criterion;
  assert(Array.isArray(requestIds),'CRITERION_IDS');
  if (!['remaining','largerRemaining','feasibility'].includes(focus)) return plan(task,ask,eligibleIds);
  if (focus==='remaining' && requestIds.length!==1 || focus==='largerRemaining' && requestIds.length!==2 || focus==='feasibility' && ![1,2].includes(requestIds.length)) return plan(task,ask,eligibleIds);
  return plan(task,{action:'PROPOSE',focus,requestIds},eligibleIds);
}
export function nativeRender(task, eligibleIds, criterion, host) {
  const p=nativePlan(task,eligibleIds,criterion), observed=consume(task,p,host,eligibleIds);
  if(observed.kind==='ASK') return {...observed,decision:'CLARIFY_CRITERION',selectedIds:[]};
  const eligible=observed.evidence.filter(e=>e.facts.status==='COMPLETE');
  let decision='NO_ELIGIBLE_PREVIEW',selectedIds=[];
  if(eligible.length){
    if(p.proposal.focus==='largerRemaining'){
      const max=Math.max(...eligible.map(e=>e.facts.remainingCents));
      selectedIds=eligible.filter(e=>e.facts.remainingCents===max).map(e=>e.requestId);
      decision=selectedIds.length===1?'CARRY_PREVIEW':'TIE_CLARIFY';
    } else if (p.proposal.focus==='remaining') {
      decision='REPORT_REMAINING';selectedIds=eligible.map(e=>e.requestId);
    } else {
      decision='REPORT_FEASIBILITY';selectedIds=eligible.map(e=>e.requestId);
    }
  }
  return {...observed,decision,selectedIds,authority:'NONE',publication:'DRAFT_ONLY'};
}
