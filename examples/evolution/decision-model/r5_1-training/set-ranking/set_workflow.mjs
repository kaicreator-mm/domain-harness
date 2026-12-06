import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {loadModel,predict,project} from './set_runtime.mjs';
import {createHash} from 'node:crypto';
const check=(x,m)=>{if(!x)throw Error(m)};
export async function runSet({request,registration,recipeRow,modelPath,visible,executeNative,askOffset=0}){
 check(request.mode==='RESEARCH_ONLY'&&request.scopeId==='r5.1.dm1.set-ranking/v1'&&request.scopeId===registration.scopeId&&request.contractDigest===registration.contractDigest&&request.registrationDigest===registration.registrationDigest,'scope identity');
 check(registration.experimentRows.includes(recipeRow.experimentRowId)&&request.experimentRowId===recipeRow.experimentRowId&&request.recipeDigest===recipeRow.recipeDigest,'recipe identity');
 check([-0.4,-0.2,0,0.2,0.4].includes(askOffset)&&typeof executeNative==='function','calibration or executor');
 const a=loadModel(modelPath,request.candidateDigest);
 check(a.config.recipeDigest===recipeRow.recipeDigest&&a.config.route===recipeRow.recipe.concreteRoute&&a.config.objective===recipeRow.recipe.objective,'artifact config');
 const state=project(visible),mask=[...state.candidates.filter(c=>c.eligible).map(c=>c.id),'ASK'];
 const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin;
  if(mask.length===1){scores={ASK:0};action='ASK';origin='NATIVE_FORCED'}
  else{
   const proposed=await root.invokeOutcome(()=>({status:'COMPLETE',value:predict(a,state)}));
   check(proposed.status==='COMPLETE','model failure');
   scores={...proposed.value,ASK:(a.config.objective==='pairwise-ranking'?0:2.6)+askOffset};
   check(mask.every(k=>Object.hasOwn(scores,k)&&Number.isFinite(scores[k]))&&Object.keys(scores).length===mask.length,'legal score');
   const m=Math.min(...mask.map(k=>scores[k]));action=mask.filter(k=>scores[k]-m<=1e-9).sort()[0];origin='MODEL';
  }
  check(mask.includes(action),'native guard');
  const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(state),action)}));
  check(result.status==='COMPLETE'&&result.value?.action===action&&result.value.effects===0&&Number.isFinite(result.value.loss)&&result.value.loss>=0&&result.value.loss<=6,'native return');
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:result.value,resultDigest:createHash('sha256').update(JSON.stringify(result.value)).digest('hex'),effects:0,qualification:'NOT_QUALIFIED'}};
 });
 check(run.status==='COMPLETE','workflow failed');return run.value;
}
