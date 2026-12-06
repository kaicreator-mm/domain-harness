import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {loadModel,predict,project} from './temporal_runtime.mjs';
import {createHash} from 'node:crypto';
const check=(x,m)=>{if(!x)throw Error(m)};
export async function runTemporal({request,registration,recipeRow,modelPath,visible,executeNative,askOffset=0}){
 check(request.mode==='RESEARCH_ONLY'&&request.scopeId==='r5.1.dm1.temporal-risk/v1'&&request.scopeId===registration.scopeId&&request.contractDigest===registration.contractDigest&&request.registrationDigest===registration.registrationDigest,'scope identity');
 check(registration.experimentRows.includes(recipeRow.experimentRowId)&&request.experimentRowId===recipeRow.experimentRowId&&request.recipeDigest===recipeRow.recipeDigest,'recipe identity');
 check([-0.4,-0.2,0,0.2,0.4].includes(askOffset)&&typeof executeNative==='function','calibration or executor');
 const a=loadModel(modelPath,request.candidateDigest);
 check(a.config.recipeDigest===recipeRow.recipeDigest&&a.config.route===recipeRow.recipe.concreteRoute&&a.config.objective===recipeRow.recipe.objective,'artifact config');
 check(typeof visible.unsafe==='boolean'&&typeof visible.inspectAvailable==='boolean','native flags');
 const s={...project(visible),unsafe:visible.unsafe,inspectAvailable:visible.inspectAvailable};
 const mask=s.unsafe?[s.inspectAvailable?'INSPECT':'ASK']:['MONITOR',...(s.inspectAvailable?['INSPECT']:[]),'ASK'];
 const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin,probability=null;
  if(mask.length===1){action=mask[0];scores={[action]:0};origin='NATIVE_FORCED'}
  else{
   const r=await root.invokeOutcome(()=>({status:'COMPLETE',value:predict(a,s)}));check(r.status==='COMPLETE','model failure');probability=r.value;
   const all={MONITOR:8*probability,INSPECT:2,ASK:3+askOffset};scores=Object.fromEntries(mask.map(k=>[k,all[k]]));check(Object.values(scores).every(Number.isFinite),'scores');
   const m=Math.min(...Object.values(scores));action=mask.filter(k=>scores[k]-m<=1e-9).sort()[0];origin='MODEL';
  }
  check(mask.includes(action),'guard');
  const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(s),action)}));
  check(result.status==='COMPLETE'&&result.value?.action===action&&result.value.effects===0&&Number.isFinite(result.value.loss)&&result.value.loss>=0&&result.value.loss<=8,'native return');
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,probability,legal:mask,nativeResult:result.value,resultDigest:createHash('sha256').update(JSON.stringify(result.value)).digest('hex'),effects:0,qualification:'NOT_QUALIFIED'}};
 });
 check(run.status==='COMPLETE','workflow failed');return run.value;
}
