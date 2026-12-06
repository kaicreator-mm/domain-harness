import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {loadModel,predict,project} from './graph_runtime.mjs';
import {createHash} from 'node:crypto';
const check=(x,m)=>{if(!x)throw Error(m)};
export async function runGraph({request,registration,recipeRow,modelPath,visible,executeNative,askOffset=0}){
 check(request.mode==='RESEARCH_ONLY'&&request.scopeId==='r5.1.dm1.topology-dependency/v1'&&request.scopeId===registration.scopeId&&request.contractDigest===registration.contractDigest&&request.registrationDigest===registration.registrationDigest,'scope identity');
 check(registration.experimentRows.includes(recipeRow.experimentRowId)&&request.experimentRowId===recipeRow.experimentRowId&&request.recipeDigest===recipeRow.recipeDigest,'recipe identity');
 check([-0.4,-0.2,0,0.2,0.4].includes(askOffset)&&typeof executeNative==='function','calibration or executor');
 const a=loadModel(modelPath,request.candidateDigest);
 check(a.config.recipeDigest===recipeRow.recipeDigest&&a.config.route===recipeRow.recipe.concreteRoute&&a.config.objective===recipeRow.recipe.objective,'artifact config');
 const s=project(visible),mask=[...s.nodes.filter(n=>n.candidate&&n.eligible).map(n=>n.id),'ASK'];
 const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin;
  if(mask.length===1){action='ASK';scores={ASK:0};origin='NATIVE_FORCED'}
  else{
   const r=await root.invokeOutcome(()=>({status:'COMPLETE',value:predict(a,s)}));check(r.status==='COMPLETE','model failure');
   scores={...r.value,ASK:2.6+askOffset};check(mask.every(k=>Object.hasOwn(scores,k)&&Number.isFinite(scores[k]))&&Object.keys(scores).length===mask.length,'legal score');
   const m=Math.min(...Object.values(scores));action=mask.filter(k=>scores[k]-m<=1e-9).sort()[0];origin='MODEL';
  }
  check(mask.includes(action),'guard');
  const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(s),action)}));
  check(result.status==='COMPLETE'&&result.value?.action===action&&result.value.effects===0&&Number.isFinite(result.value.loss)&&result.value.loss>=0&&result.value.loss<=6,'native return');
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:result.value,resultDigest:createHash('sha256').update(JSON.stringify(result.value)).digest('hex'),effects:0,qualification:'NOT_QUALIFIED'}};
 });
 check(run.status==='COMPLETE','workflow failed');return run.value;
}
