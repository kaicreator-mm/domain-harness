// Scoped R5.2 synthetic selected-action feedback study, not formal D1-09 or product Q.
import {runTabular,project,legal} from './r5_1-training/tabular_workflow.mjs';
import {loadModel,predict} from './r5_1-training/tabular_runtime.mjs';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [mode,root]=process.argv.slice(2);assert(root&&['freeze','collect','evaluate'].includes(mode));
const raw=p=>readFileSync(join(root,p)),read=p=>JSON.parse(raw(p));
const sha=b=>createHash('sha256').update(b).digest('hex'),canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x),digest=x=>sha(canon(x));
const write=(p,x)=>{const b=JSON.stringify(x)+'\n';writeFileSync(join(root,p),b);return sha(b)};
const h=read('handoff.json'),p=h.prior,reg=read('scope-registration.json').scopes.find(s=>s.scopeId==='r5.1.dm1.tabular-risk/v1'),recipeRow=reg.experimentDetails.find(r=>r.experimentRowId===p.name);
assert.equal(sha(raw('prior.json')),p.candidateDigest);assert.equal(reg.registrationDigest,p.registrationDigest);assert.equal(recipeRow.recipeDigest,p.recipeDigest);
assert.equal(sha(raw('train-export.json')),'27ca83693f5947809b234e80cb23503e0187e6fc013f3c93dd55843285800575');
assert.equal(sha(raw('threshold.json')),'2f2623336223358fe75958baa8efc9576aef3dcc0b4f30a78b90a2114d66eafb');
const fields=['temperature','vibration','load','age'];
const rng=seed=>()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296};
const sigmoid=x=>1/(1+Math.exp(-x));
function make(split,n,seed){
 const R=rng(seed),rows=[];
 for(let f=0;f<n;f++){
  const latent=[R(),R(),R(),R()];
  for(let j=0;j<5;j++){
   const x=latent.map((v,k)=>Math.round(Math.min(1,Math.max(0,.55*v+.45*R()+(j===0&&k===0?-.15:0)))*10000)/10000);
   const visible={temperature:x[0],vibration:x[1],load:x[2],age:x[3],unsafe:R()<.08,inspectAvailable:R()>.18};
   // Fresh declared nonlinear proxy, not the unrecovered original reference law.
   const z=-3.5+4.0*x[0]+1.1*x[1]+.65*x[2]-.15*x[3]+1.4*x[0]*x[1]+(split==='retention-proxy'?0:2.5*(1-x[0])*x[2]);
   const probability=sigmoid(z),failure=R()<probability;
   rows.push({id:'r52-p07-'+split+'-'+f+'-'+j,family:'r52-p07-'+split+'-'+f,visible,probability,failure});
  }
 }
 return rows;
}
const sources={prior:sha(raw('prior.json')),train:sha(raw('train-export.json')),registration:sha(raw('scope-registration.json')),handoff:sha(raw('handoff.json')),threshold:sha(raw('threshold.json')),workflow:sha(readFileSync(new URL('./r5_1-training/tabular_workflow.mjs',import.meta.url))),runtime:sha(readFileSync(new URL('./r5_1-training/tabular_runtime.mjs',import.meta.url))),runner:sha(readFileSync(new URL('./r5_2-p07-feedback-study.mjs',import.meta.url)))};
if(mode==='freeze'){
 const files={};
 for(const [split,n,seed] of [['feedback',48,520701],['retention-proxy',16,520702],['shift',16,520703]]){const rows=make(split,n,seed);files[split]={sha256:write(split+'.json',rows),families:n,rows:rows.length,seed};}
 const manifest={schema:'r52-p07-scoped-feedback/v1',scope:'fresh synthetic selected-action feedback and distinct proxy retention/shift evaluation; original law not established; no formal D1-09 or product qualification',sources,files,collection:{budget:240,minimumObserved:32,minimumFamilies:16,minimumEachLabel:8,eligible:'actual MONITOR result only; no forced exploration'},update:{steps:40,learningRate:.08,oldWeight:.5,feedbackWeight:.5,priorOffset:p.selectedOffset,controls:['unchanged','old-only-replay']},thresholds:{coverage:.9,absoluteGain:.05,relativeGain:.05,retentionMaxCostIncrease:.05,retentionMaxCoverageDrop:.05,bootstrapSeed:123,bootstrapSamples:10000},limitation:'strong DM0 is not used in this scoped matched update-vs-no-update experiment; original law retention and D1-07 dependency remain open'};
 console.log(JSON.stringify({phase:'FREEZE',sha256:write('manifest.json',manifest),manifest}));
}else{
 const m=read('manifest.json');assert.deepEqual(m.sources,sources);
 const rowsFor=s=>{assert.equal(sha(raw(s+'.json')),m.files[s].sha256);return read(s+'.json')};
 const runs=new Set();
 async function execute(row,asset,name){
  const visible=project(row.visible),mask=legal(visible),req={mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,experimentRowId:p.name,recipeDigest:p.recipeDigest,candidateDigest:sha(raw(asset))};
  let calls=0;const z=await runTabular({request:req,registration:reg,recipeRow,modelPath:join(root,asset),visible,askOffset:p.selectedOffset,executeNative:async(s,a)=>{assert.equal(++calls,1);assert.deepEqual(s,visible);assert(mask.includes(a));return {action:a,effects:0,loss:a==='MONITOR'?(row.failure?8:0):a==='INSPECT'?2:3}}});
  assert(calls===1&&z.runId&&z.workflowScopeId&&!runs.has(z.runId)&&mask.includes(z.action)&&z.effects===0&&z.nativeResult.effects===0&&z.resultDigest===digest(z.nativeResult));runs.add(z.runId);
  assert.deepEqual(z.legal,mask);assert.equal(z.origin,mask.length===1?'NATIVE_FORCED':'MODEL');
  const a=z.action,obs=a==='MONITOR';
  return {id:row.id,family:row.family,route:name,visible,runId:z.runId,workflowScopeId:z.workflowScopeId,legal:mask,action:a,origin:z.origin,nativeResult:z.nativeResult,nativeResultDigest:z.resultDigest,observed:obs,label:obs?Number(z.nativeResult.loss===8):null,candidateDigest:req.candidateDigest};
 }
 if(mode==='collect'){
  const events=[];for(const row of rowsFor('feedback'))events.push(await execute(row,'prior.json','prior'));
  const used=events.filter(x=>x.observed),counts=[0,1].map(y=>used.filter(x=>x.label===y).length),families=new Set(used.map(x=>x.family)).size,pass=used.length>=m.collection.minimumObserved&&families>=m.collection.minimumFamilies&&Math.min(...counts)>=m.collection.minimumEachLabel;
  const usedRows=used.map(x=>({id:x.id,family:x.family,runId:x.runId,nativeResultDigest:x.nativeResultDigest,x:fields.map(k=>x.visible[k]),y:x.label}));
  const receipt={status:pass?'SUFFICIENT_FOR_SCOPED_UPDATE':'NOT_ESTIMABLE',events:events.length,observed:used.length,excluded:events.length-used.length,contributingFamilies:families,labels:counts,eventsSha256:write('events.json',events),consumedFeedbackSha256:write('feedback-rows.json',usedRows),manifestSha256:sha(raw('manifest.json')),priorCandidateDigest:p.candidateDigest};
  console.log(JSON.stringify({...receipt,receiptSha256:write('collection-receipt.json',receipt)}));
 }else{
  const fit=read('fit-receipt.json');assert.equal(fit.manifestSha256,sha(raw('manifest.json')));assert.equal(fit.status,'ACTUAL_SCOPED_UPDATE');assert.equal(fit.consumedFeedbackSha256,sha(raw('feedback-rows.json')));
  const records=[];
  for(const split of ['retention-proxy','shift'])for(const a of fit.assets){
   assert.equal(sha(raw(a.file)),a.sha256);const model=loadModel(join(root,a.file),a.sha256);
   for(const row of rowsFor(split)){
    const z=await execute(row,a.file,a.route),costs={MONITOR:8*row.probability,INSPECT:2,ASK:3},optimal=Math.min(...z.legal.map(k=>costs[k])),prob=predict(model,fields.map(k=>row.visible[k]));assert(Number.isFinite(prob)&&prob>=0&&prob<=1);
    records.push({...z,split,expectedLoss:costs[z.action],oracleLoss:optimal,necessaryNonAsk:z.legal.length>1&&optimal<costs.ASK-1e-9,covered:z.action!=='ASK',probability:prob,outcome:Number(row.failure),brier:(prob-Number(row.failure))**2});
   }
  }
  assert.equal(records.length,480);console.log(JSON.stringify({status:'ACTUAL_SCOPED_POST_UPDATE_WORKFLOW',runs:records.length,recordsSha256:write('evaluation-records.json',records),manifestSha256:sha(raw('manifest.json'))}));
 }
}
