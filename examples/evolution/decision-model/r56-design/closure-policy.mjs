// Pure design fixture. Boolean receipt claims must be authenticated by the existing
// controller; this module is not a scheduler, authenticator or dispatch authority.
export const domains=Object.freeze(['catalog','inventory-fulfillment','repair-quote','workshop-planning','air-quality','water-hardness','commercial-order','transport-logistics','education-learning','customer-support','energy-monitoring','document-compliance']);
export const dimensions=Object.freeze(['d0Calls','nativeCalls','guardCalls','toolCalls','modelTurns','inputTokens','outputTokens','buildLoadUnloadAttempts','fitUpdates','calCases','evalCases','failedAttempts','cpuMillis','gpuMillis','peakRssMiB','peakVramMiB']);
const no=(reason,diagnostic='BLOCKED')=>({status:'HOLD',reason,diagnostic,dispatch:false,qualification:false});
const yes=status=>({status,dispatch:false,qualification:false});
const known=x=>typeof x==='string'&&domains.includes(x);
const count=x=>Number.isSafeInteger(x)&&x>=0;
function queue(s){
 return Array.isArray(s.domainOrder)&&s.domainOrder.length===domains.length&&new Set(s.domainOrder).size===domains.length&&s.domainOrder.every(known)&&known(s.focus)&&known(s.domain);
}
function wip(s){return count(s.gpuActive)&&s.gpuActive<=1&&count(s.prepActive)&&s.prepActive<=1;}
function safe(s){return s.deniedOperationOverlap===false&&s.blockedOperation===false&&s.independentAccess===false&&s.hardFailure===false;}
function authorized(s){return s.scopeReady===true&&s.sourceReady===true&&s.exactAdmission===true&&s.projectionBound===true&&s.operationAuthorized===true;}
function budget(s,planning){
 if(s.budgetAuthorized!==true||s.priorCostsRetained!==true||s.ledgerIdentityBound!==true)return false;
 const l=s.ledger;
 if(!l||typeof l!=='object'||Array.isArray(l)||Object.keys(l).length!==dimensions.length)return false;
 return dimensions.every(k=>{
  const d=l[k];if(!d||!count(d.spent)||!count(d.cap)||d.spent>d.cap)return false;
  if(!planning)return true;
  if(!count(d.requested))return false;
  // Peak dimensions are max, not additive; others retain cumulative charges.
  return k.startsWith('peak')?Math.max(d.spent,d.requested)<=d.cap:d.requested<=d.cap-d.spent;
 });
}
function method(s){
 if(s.methodIdentityBound!==true)return false;
 if(s.methodMode==='BOOTSTRAP')return s.focus==='catalog'&&s.bootstrapContractBound===true&&s.bootstrapAuthorized===true;
 if(s.methodMode==='REUSED')return s.methodReceipt===true&&s.methodApplicabilityBound===true;
 if(s.methodMode==='NOT_APPLICABLE')return s.methodApplicabilityBound===true&&s.methodNonApplicabilityReasonBound===true;
 return false;
}
export function planStage(s){
 if(!s||s.active!==true)return no('INACTIVE');
 if(!queue(s))return no('UNKNOWN_SCOPE');
 if(!wip(s))return no('WIP');
 if(!safe(s))return no('EXECUTION_HOLD');
 if(!authorized(s))return no('SCOPE_NOT_READY');
 if(!budget(s,true))return no('BUDGET_OR_LEDGER','BUDGET_INCOMPLETE');
 if(s.operation==='PREP'){
  const i=s.domainOrder.indexOf(s.focus);
  if(i>=s.domainOrder.length-1||s.domain!==s.domainOrder[i+1]||s.prepActive!==0)return no('NOT_NEXT_PREP');
  if(!['SOURCE_ONLY','AUTHORIZED_TRAIN_CAL_DEV_PREPARATION'].includes(s.prepMode))return no('PREP_SCOPE');
  if(['gpuMillis','peakVramMiB','fitUpdates'].some(k=>s.ledger[k].requested!==0))return no('PREP_CPU_ONLY');
  if(s.priorFocusHold!==true&&s.priorFocusHold!==false)return no('UNKNOWN_PRIOR_HOLD');
  if(s.priorFocusHold===true&&s.independentScope!==true)return no('PREP_NOT_INDEPENDENT');
  return yes('PREP_CANDIDATE');
 }
 if(s.operation!=='MODEL')return no('UNKNOWN_OPERATION');
 if(s.domain!==s.focus||s.gpuActive!==0)return no('NOT_FOCUS');
 if(s.priorFocusHold!==false)return no('FOCUS_HOLD');
 if(!method(s))return no('METHOD_NOT_BOUND');
 if(s.residualAdmitted!==true)return no('NO_RESIDUAL');
 if(typeof s.fit!=='boolean')return no('UNKNOWN_FIT');
 if(s.fit===true&&s.trainableGap!==true)return no('NO_TRAINABLE_GAP');
 if(s.fit===false&&s.noFitReasonBound!==true)return no('NO_FIT_REASON');
 return yes('MODEL_STAGE_CANDIDATE_ONLY');
}
export function domainDisposition(s){
 if(!s||!known(s.domain)||s.hardFailure!==false||s.blocked!==false||s.deniedOperationOverlap!==false)return no('BLOCKED');
 if(!budget(s,false)||s.budgetIncomplete!==false)return no('BUDGET_OR_LEDGER','BUDGET_INCOMPLETE');
 if(typeof s.fit!=='boolean')return no('UNKNOWN_FIT');
 if(s.completePairs!==true||s.declaredTierComplete!==true||s.plannedDenominatorBound!==true||s.methodReceipt!==true||s.independentDisposition!==true||s.exactScope!==true)return no('INCOMPLETE_EVIDENCE');
 if(s.actualD0!==true||s.actualMatched!==true||typeof s.actualToolWitnessRequired!=='boolean'||s.actualToolWitnessRequired===true&&s.actualToolWitness!==true)return no('MISSING_ACTUAL_WITNESS');
 if(s.fit===true&&(s.actualUpdates!==true||s.exactExport!==true||s.exactReload!==true))return no('FIT_NOT_ACTUAL');
 if(s.fit===false&&s.noFitReasonBound!==true)return no('NO_FIT_REASON');
 if(s.outcome==='D0_SUFFICIENT'&&s.fit===false&&s.comparisonMode==='D0_ADEQUACY'&&s.d0AdequacyProtocolBound===true)return yes('NO_MODEL_D0_SUFFICIENT');
 if(s.comparisonMode!=='MATCHED_MODEL')return no('UNKNOWN_COMPARISON');
 if(s.outcome==='NEGATIVE')return yes('NEGATIVE_COMPLETE_SCOPED');
 if(s.outcome==='POSITIVE'&&s.meaningfulGain===true&&s.retentionPass===true)return yes('RESEARCH_COMPLETE_SCOPED');
 return no('UNKNOWN_OR_NO_GAIN');
}
export function rotateFocus(s){
 if(!s||s.active!==true||!queue(s)||!wip(s)||s.gpuActive!==0||s.focus===s.domain||s.nextScopeReady!==true||s.authorizedSchedule!==true)return no('ROTATION_NOT_READY');
 if(!safe(s)||!authorized(s)||s.transitionIdentityBound!==true)return no('ROTATION_SCOPE');
 if(!budget(s,true))return no('ROTATION_BUDGET','BUDGET_INCOMPLETE');
 const i=s.domainOrder.indexOf(s.focus);
 if(s.domain!==s.domainOrder[i+1]&&!(s.authorizedOverride===true&&s.overrideReasonBound===true))return no('ROTATION_ORDER');
 // Method applicability is bound to the new domain, including a justified N/A.
 if(!method({...s,focus:s.domain}))return no('METHOD_NOT_BOUND');
 if(['RESEARCH_COMPLETE_SCOPED','NO_MODEL_D0_SUFFICIENT','NEGATIVE_COMPLETE_SCOPED'].includes(s.priorDisposition)&&s.priorMethodReceipt===true&&s.priorFocusHold===false)return yes('NEXT_FOCUS_CANDIDATE');
 if(s.priorDisposition==='BLOCKED'&&s.priorFocusHold===true&&s.independentScope===true&&s.explicitBlockedDisposition===true&&s.returnCondition===true&&s.priorCostsRetained===true)return yes('SCOPED_ROTATION_CANDIDATE_KEEP_PRIOR_HOLD');
 return no('PRIOR_SCOPE_OPEN');
}
