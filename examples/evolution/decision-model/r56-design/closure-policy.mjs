// Pure review fixture, not a runtime controller or receipt authenticator.
const no=reason=>({status:'HOLD',reason,dispatch:false,qualification:false});
const yes=status=>({status,dispatch:false,qualification:false});
export function planStage(s){
 if(!s||s.active!==true)return no('INACTIVE');
 if(!Array.isArray(s.domainOrder)||!s.domainOrder.includes(s.focus))return no('UNKNOWN_SCOPE');
 if(s.gpuActive<0||!Number.isSafeInteger(s.gpuActive)||s.gpuActive>1)return no('GPU_WIP');
 if(s.prepActive<0||!Number.isSafeInteger(s.prepActive)||s.prepActive>1)return no('PREP_WIP');
 if(s.operation==='PREP'){
  const i=s.domainOrder.indexOf(s.focus);
  if(s.domain!==s.domainOrder[i+1]||s.prepActive!==0)return no('NOT_NEXT_PREP');
  if(s.independentAccess!==false||s.sourceReady!==true)return no('PREP_SCOPE');
  return yes('PREP_CANDIDATE');
 }
 if(s.operation!=='MODEL')return no('UNKNOWN_OPERATION');
 if(s.domain!==s.focus||s.gpuActive!==0)return no('NOT_FOCUS');
 if(s.blockedOperation!==false||s.deniedOperationOverlap!==false)return no('EXECUTION_HOLD');
 if(s.independentAccess!==false||s.scopeReady!==true||s.methodBound!==true||s.exactAdmission!==true)return no('SCOPE_NOT_READY');
 if(s.hardFailure!==false||s.budgetAuthorized!==true||!Number.isSafeInteger(s.spent)||!Number.isSafeInteger(s.requested)||!Number.isSafeInteger(s.cap)||s.spent<0||s.requested<=0||s.cap<0||s.spent>s.cap-s.requested)return no('BUDGET_OR_HARD_GATE');
 if(s.residualAdmitted!==true)return no('NO_RESIDUAL');
 if(typeof s.fit!=='boolean')return no('UNKNOWN_FIT');
 if(s.fit===true&&s.trainableGap!==true)return no('NO_TRAINABLE_GAP');
 return yes('MODEL_STAGE_CANDIDATE_ONLY');
}
export function domainDisposition(s){
 if(!s||s.hardFailure!==false||s.blocked!==false)return no('BLOCKED');
 if(typeof s.fit!=='boolean')return no('UNKNOWN_FIT');
 if(s.completePairs!==true||s.methodReceipt!==true||s.independentDisposition!==true||s.exactScope!==true)return no('INCOMPLETE_EVIDENCE');
 if(s.outcome==='D0_SUFFICIENT'&&s.actualD0===true&&s.fit===false)return yes('NO_MODEL_D0_SUFFICIENT');
 if(s.actualMatched!==true||typeof s.actualToolWitnessRequired!=='boolean'||s.actualToolWitnessRequired===true&&s.actualToolWitness!==true)return no('MISSING_ACTUAL_WITNESS');
 if(s.fit===true&&(s.actualUpdates!==true||s.exactReload!==true))return no('FIT_NOT_ACTUAL');
 if(s.outcome==='NEGATIVE')return yes('NEGATIVE_COMPLETE_SCOPED');
 if(s.outcome==='POSITIVE'&&s.meaningfulGain===true&&s.retentionPass===true&&(s.fit===true||s.noFitReasonBound===true))return yes('RESEARCH_COMPLETE_SCOPED');
 return no('UNKNOWN_OR_NO_GAIN');
}
export function rotateFocus(s){
 if(!s||s.active!==true||s.gpuActive!==0||s.nextScopeReady!==true||s.authorizedSchedule!==true)return no('ROTATION_NOT_READY');
 if(['RESEARCH_COMPLETE_SCOPED','NO_MODEL_D0_SUFFICIENT','NEGATIVE_COMPLETE_SCOPED'].includes(s.priorDisposition)&&s.methodReceipt===true)return yes('NEXT_FOCUS_CANDIDATE');
 if(s.priorDisposition==='BLOCKED'&&s.independentScope===true&&s.deniedOperationOverlap===false&&s.explicitBlockedDisposition===true&&s.returnCondition===true&&s.priorCostsRetained===true)return yes('SCOPED_ROTATION_CANDIDATE_KEEP_PRIOR_HOLD');
 return no('PRIOR_SCOPE_OPEN');
}
