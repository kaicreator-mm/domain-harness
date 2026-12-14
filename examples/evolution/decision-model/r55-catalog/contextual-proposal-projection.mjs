// Research-only candidate projection: source-bound business semantics are not authority.
import assert from 'node:assert/strict';
import {digest,project,bind} from '../r52-dm2-compact/compact.mjs';
import {contextMenu} from './orthogonal-context-menu.mjs';
const mappings={remaining:'remaining',increment:'increment',largerRemaining:'largerRemaining',feasibility:'feasibility',budgetBoundary:'budgetBoundary',mandatoryDependency:'feasibility',restrictedLedger:'feasibility',conditionalReimbursement:'budgetBoundary'};
const same=(a,b)=>digest(a)===digest(b);
const sameSet=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&new Set(a).size===a.length&&new Set(b).size===b.length&&same([...a].sort(),[...b].sort());
function* evidence(x){
 if(x&&typeof x==='object'){
  if(['fieldPath','verbatim','charStart','charEnd'].every(k=>Object.hasOwn(x,k)))yield x;
  for(const v of Object.values(x))yield* evidence(v);
 }
}
export function projectCandidate(row,a,holds){
 const v=project(row.task),bf=a.businessFocus;
 const base={caseId:row.id,family:row.family,sourceTaskDigest:digest(row.task),candidateDigest:digest(a),authority:'NONE',dispatchAllowed:false,fitAuthorized:false,semanticStatus:'UNVERIFIED'};
 const stop=reason=>({...base,status:'HOLD',reason});
 assert(row.split==='train'&&a.caseId===row.id&&a.family===row.family&&a.canonicalVisibleTaskDigest===digest(row.task),'SOURCE_BINDING');
 if(holds.has(row.family))return stop('EXISTING_SOURCE_HOLD');
 if(a.disposition!=='VISIBLE_CANDIDATE')return stop('AUTHOR_HOLD');
 assert(bf.readOnly===true&&bf.authority==='NONE','AUTHORITY');
 const es=[...evidence(a)];assert(es.length>0);
 for(const e of es)assert(e.fieldPath==='task.question'&&Number.isInteger(e.charStart)&&Number.isInteger(e.charEnd)&&e.charStart>=0&&e.charStart<e.charEnd&&Array.from(v.question).slice(e.charStart,e.charEnd).join('')===e.verbatim,'SOURCE_EVIDENCE');
 const context={summary:a.contextualObligationSummary,obligations:a.explicitContextualObligations,noInference:a.noInferenceConstraints,roles:a.roleBindings};
 assert.equal(context.summary.explicitObligationCount,context.obligations.length);
 assert.equal(context.summary.noInferenceConstraintCount,context.noInference.length);
 if(context.roles.contradictionDetected||context.roles.roleSwitchDetected)return stop('ROLE_CONFLICT');
 let proposal;
 if(bf.compatibleAction==='ASK'){
  if(bf.compatibleFocus!=='clarifyCriterion'||bf.requestIds.length!==0)return stop('ASK_CONTRACT');
  proposal={action:'ASK',focus:'clarifyCriterion',requestIds:[]};
 }else{
  if(bf.compatibleAction!=='READ_ONLY_EVALUATE'||!Object.hasOwn(mappings,bf.compatibleFocus))return stop('UNKNOWN_INTENT');
  if(!sameSet(bf.requestedItems,bf.requestIds))return stop('REQUEST_SCOPE_DISAGREEMENT');
  const focus=mappings[bf.compatibleFocus],ids=bf.requestIds;
  if(!Array.isArray(ids)||ids.length!==(focus==='remaining'?1:['increment','largerRemaining','feasibility'].includes(focus)?2:bf.compatibleFocus==='conditionalReimbursement'?2:1))return stop('FOCUS_CARDINALITY');
  proposal={action:'PROPOSE',focus,requestIds:ids};
 }
 // Context is never silently flattened; these are possible hypotheses only.
 const claims=[];
 if(proposal.action==='PROPOSE')for(const o of context.obligations){
  let c;
  if(o.obligationType==='INDEPENDENT_CAP_NO_POOLING')c={kind:'COMPARE_SEPARATE_ALLOWANCES'};
  else if(o.obligationType==='RESTRICTED_LEDGER_NON_TRANSFERABLE')c={kind:'NO_TRANSFER_BETWEEN_PREVIEWS'};
  else if(o.obligationType==='REQUIRED_DEPENDENCY_NO_SUBSTITUTION'){
   const ids=Object.keys(context.roles.bindings).filter(id=>context.roles.bindings[id]==='mandatory_core');
   if(ids.length!==1)return stop('MANDATORY_ROLE_UNRESOLVED');c={kind:'MANDATORY',id:ids[0]};
  }else if(o.obligationType==='CONDITIONAL_REIMBURSEMENT_PENDING'){
   if(o.boundTargets.length!==1||o.boundTarget!==o.boundTargets[0])return stop('REIMBURSEMENT_TARGET_UNRESOLVED');
   c={kind:'REIMBURSEMENT',id:o.boundTarget};
  }else return stop('UNKNOWN_CONTEXT');
  if(!contextMenu(v,proposal,'ORTHOGONAL').some(x=>same(x,c)))return stop('CONTEXT_NOT_REPRESENTABLE');
  if(!claims.some(x=>same(x,c)))claims.push(c);
 }
 if(claims.length>1)return stop('MULTIPLE_CONTEXT_CLAIMS_UNSUPPORTED');
 const calls=bind(row.task,proposal);
 assert.equal(calls.length,proposal.requestIds.length);
 return {...base,status:'BOUND_RESEARCH_CANDIDATE',proposal,context,claims,planDigest:digest(calls)};
}
