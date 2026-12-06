// DM1 tabular-risk ordinary Workflow; research only, native guard owns execution.
import { StandardWorkflowSession } from '@kaicreator/domain-harness';
import { predict, loadModel } from './extended_runtime.mjs';
import { createHash } from 'node:crypto';
const hash = x => createHash('sha256').update(x).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const assert=(v,m)=>{if(!v)throw Error(m)};
const fields=['temperature','vibration','load','age'];
const actions=['MONITOR','INSPECT','ASK'];
export function project(v){
 assert(v && typeof v==='object','state');
 const s={};
 for(const k of fields){assert(typeof v[k]==='number'&&Number.isFinite(v[k])&&v[k]>=0&&v[k]<=1,'feature '+k);s[k]=v[k]}
 for(const k of ['unsafe','inspectAvailable']){assert(typeof v[k]==='boolean','native flag');s[k]=v[k]}
 return s;
}
export function legal(s){return s.unsafe?(s.inspectAvailable?['INSPECT']:['ASK']):['MONITOR',...(s.inspectAvailable?['INSPECT']:[]),'ASK']}
export function score(model,s){
 const mask=legal(s);
 if(mask.length===1)return {[mask[0]]:0};
 const x=fields.map(k=>s[k]);
 if(model.config.objective==='binary-outcome'){
  const p=predict(model,x);assert(p>=0&&p<=1,'probability');
  const all={MONITOR:8*p,INSPECT:2,ASK:3};return Object.fromEntries(mask.map(k=>[k,all[k]]));
 }
 return Object.fromEntries(mask.map(k=>[k,predict(model,x.concat(actions.map(a=>+(a===k))))]));
}
export function choose(scores,mask){
 assert(mask.length&&mask.every(a=>Object.hasOwn(scores,a)&&Number.isFinite(scores[a])),'missing legal score');
 const m=Math.min(...mask.map(a=>scores[a]));
 return mask.filter(a=>scores[a]-m<=1e-9).sort()[0];
}
export async function runTabular({request,registration,recipeRow,modelPath,visible,executeNative,askOffset=0}){
 assert(request.mode==='RESEARCH_ONLY','NOT_AUTHORIZED');
 assert(request.scopeId===registration.scopeId&&request.contractDigest===registration.contractDigest&&request.registrationDigest===registration.registrationDigest,'scope identity');
 assert(registration.scopeId==='r5.1.dm1.tabular-risk/v1'&&registration.experimentRows.includes(recipeRow.experimentRowId),'scope row');
 assert(request.recipeDigest===recipeRow.recipeDigest&&request.experimentRowId===recipeRow.experimentRowId,'recipe identity');
 assert([-0.4,-0.2,0,0.2,0.4].includes(askOffset),'offset grid');
 assert(typeof executeNative==='function','native executor');
 const model=loadModel(modelPath,request.candidateDigest);
 const expected={route:recipeRow.recipe.concreteRoute,objective:recipeRow.recipe.objective,features:recipeRow.recipe.features,seed:recipeRow.recipe.config.seed};
 assert(canon(model.config)===canon(expected),'artifact config identity');
 const state=project(visible),mask=legal(state);
 const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin;
  if(mask.length===1){action=mask[0];origin='NATIVE_FORCED';scores={[action]:0}}
  else{
   const proposed=await root.invokeOutcome(()=>({status:'COMPLETE',value:score(model,state)}));
   assert(proposed.status==='COMPLETE','model failure');
   scores=proposed.value;if(Object.hasOwn(scores,'ASK'))scores.ASK+=askOffset;
   action=choose(scores,mask);origin='MODEL';
  }
  assert(mask.includes(action),'native mask');
  const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(state),action)}));
  assert(result.status==='COMPLETE'&&result.value?.action===action&&result.value?.effects===0&&Number.isFinite(result.value?.loss)&&result.value.loss>=0&&result.value.loss<=8,'native result');
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:result.value,resultDigest:hash(canon(result.value)),effects:0,qualification:'NOT_QUALIFIED'}};
 });
 assert(run.status==='COMPLETE','workflow failed');return run.value;
}
