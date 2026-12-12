// Trusted controller-side collector; technical mode only until formal source admission.
// This module deliberately consumes actual SDK results rather than latent simulator state.
import {createHash} from 'node:crypto';import {readFileSync} from 'node:fs';
import {runTabular,project,legal} from '../r5_1-training/tabular_workflow.mjs';
const need=(v,m)=>{if(!v)throw Error(m)};
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const hash=x=>createHash('sha256').update(x).digest('hex');
const cfg=JSON.parse(readFileSync(new URL('./precontract.json',import.meta.url)));
export function createTechnicalCollector({mode,registration,recipeRow,modelPath,dataVersion,executeNative}){
 need(mode==='UNSEALED_TECHNICAL_FIXTURE','formal source not admitted');
 need(typeof dataVersion==='string'&&dataVersion&&typeof executeNative==='function','source');
 const p=cfg.prior;
 need(registration.scopeId===cfg.originalScopeId&&registration.contractDigest===p.contractDigest&&registration.registrationDigest===p.registrationDigest&&recipeRow.experimentRowId===p.name&&recipeRow.recipeDigest===p.recipeDigest&&hash(readFileSync(modelPath))===p.candidate.sha256,'prior identity');
 const used=new Set(),runs=new Set();
 return async ({episodeId,family,visible})=>{
  need(typeof episodeId==='string'&&episodeId&&typeof family==='string'&&family&&!used.has(episodeId),'episode identity');used.add(episodeId);
  const v=project(visible),mask=legal(v);let calls=0,returned,executed;
  const request={mode:'RESEARCH_ONLY',scopeId:cfg.originalScopeId,contractDigest:p.contractDigest,registrationDigest:p.registrationDigest,experimentRowId:p.name,recipeDigest:p.recipeDigest,candidateDigest:p.candidate.sha256};
  const r=await runTabular({request,registration,recipeRow,modelPath,visible:v,askOffset:p.selectedOffset,executeNative:async(s,a)=>{need(++calls===1&&mask.includes(a)&&canon(s)===canon(v),'native binding');executed=a;returned=structuredClone(await executeNative(s,a,episodeId));need(returned&&Object.keys(returned).sort().join('|')==='action|effects|loss','native result schema');return structuredClone(returned)}});
  need(calls===1&&r.action===executed&&mask.includes(r.action)&&r.runId&&r.workflowScopeId&&!runs.has(r.runId)&&r.effects===0&&r.nativeResult.effects===0&&r.resultDigest===hash(canon(returned))&&canon(r.nativeResult)===canon(returned),'workflow binding');runs.add(r.runId);
  const observed=r.action==='MONITOR';if(observed)need([0,8].includes(returned.loss),'observed cost');
  else need(returned.loss===(r.action==='INSPECT'?2:3),'native action cost');
  return {schema:'dm1-selected-action-feedback-event/v1',authority:'UNSEALED_TECHNICAL_FIXTURE',scopeId:cfg.originalScopeId,priorCandidateDigest:p.candidate.sha256,episodeId,family,dataVersion,runId:r.runId,workflowScopeId:r.workflowScopeId,visible:v,legal:mask,action:r.action,origin:r.origin,nativeResult:{action:returned.action,loss:returned.loss,effects:returned.effects},nativeResultDigest:r.resultDigest,observed,label:observed?Number(returned.loss===8):null};
 };
}
