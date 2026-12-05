import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
export function makeReviewQueue(profile,evidence){
 assert.equal(evidence.schema,'dh-decision-evidence/v1','EVIDENCE_SCHEMA');
 const contracts=new Map(profile.contracts.map(c=>[c.id,c])),seen=new Set(),items=[];
 for(const state of evidence.states){
  assert.ok(state.labelStatus==='UNLABELED'&&state.split==='unassigned'&&typeof state.sourceFamily==='string'&&state.sourceFamily&&Array.isArray(state.observations)&&state.observations.length,'EVIDENCE_STATE');
  const p=state.input,c=contracts.get(p?.decisionId);
  if(!c)continue;
  assert.deepEqual(Object.keys(p).sort(),['candidates','context','decisionId','goal'],'EVIDENCE_PROJECTION');
  assert.ok(Object.keys(p.context).every(k=>c.contextKeys.includes(k))&&c.requiredContextKeys.every(k=>Object.hasOwn(p.context,k)),'CONTEXT_CONTRACT');
  const refs=state.observations.map(o=>{
   assert.ok(typeof o.runRef==='string'&&o.runRef&&typeof o.occurrenceRef==='string'&&o.occurrenceRef&&!seen.has(o.occurrenceRef)&&/^[a-f0-9]{64}$/.test(o.evidenceDigest),'OBSERVATION_IDENTITY');seen.add(o.occurrenceRef);
   return {runRef:o.runRef,occurrenceRef:o.occurrenceRef,evidenceDigest:o.evidenceDigest,sourceHead:o.sourceHead,sourceSha256:o.sourceSha256};
  });
  items.push({id:state.id,sourceFamily:state.sourceFamily,sourceKind:'ACTUAL_EXECUTION_UNLABELED',input:p,inputSha256:sha(JSON.stringify(p)),evidenceRefs:refs,reviewStatus:'UNLABELED',requiredReview:['independent semantic target and reason','decision-time applicability and eligible candidates','failure attribution before training','source/family split assignment']});
 }
 return {schema:'dh-domain-label-review-queue/v1',profileId:profile.id,sourceScope:evidence.scope,items,supervisedLabels:0,status:'REVIEW_REQUIRED'};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [profile,input,out]=process.argv.slice(2);assert.ok(profile&&input&&out);
 const read=p=>JSON.parse(readFileSync(p,'utf8'));
 const result=makeReviewQueue(read(profile),read(input));
 writeFileSync(out,JSON.stringify(result,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:result.status,rows:result.items.length,supervisedLabels:result.supervisedLabels,observations:result.items.reduce((n,x)=>n+x.evidenceRefs.length,0)}));
}
