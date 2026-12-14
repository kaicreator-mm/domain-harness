// Retrospective contextual comparator on already frozen P07 synthetic references.
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {project,legal,choose} from './r5_1-training/tabular_workflow.mjs';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const root=process.argv[2],raw=n=>readFileSync(join(root,n)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const dig=x=>sha(canon(x));
assert.equal(sha(raw('historical-control-assets.json')),'35706f767668194c3c2080363797f0f03bfa0cb742fb7eef37b12a767f1338c4');
assert.equal(sha(raw('manifest.json')),'dc052bda3383cbd1eb7aee95af21f5ba19a3bf5565e6921639ea7f52083cbd42');
assert.equal(sha(raw('summary.json')),'85d0c38f3befa1a29517aa48be9c8a9d8973f00ccd88166649eb6904a88247e9');
const prior=read('summary.json'),manifest=read('manifest.json'),h=read('handoff.json');
assert.equal(h.prior.strongDM0.name,'interaction-logistic');assert.equal(h.prior.strongDM0.families,48);assert.equal(h.prior.selectedOffset,0);
assert.equal(sha(raw('evaluation-records.json')),prior.evaluationRecordsSha256);
assert.equal(sha(raw('fit-receipt.json')),prior.fitReceiptSha256);
const assets=read('historical-control-assets.json'),asset=assets.find(x=>x.name==='interaction-logistic'&&x.families===48);
assert.equal(asset.rows,224);assert.equal(asset.params.coef.length,6);
const old=read('evaluation-records.json'),ids=new Set(old.map(r=>r.runId)),results=[],offset=0;
assert.equal(ids.size,480);
for(const split of ['retention-proxy','shift']){
 assert.equal(sha(raw(split+'.json')),manifest.files[split].sha256);
 const rows=read(split+'.json');assert.equal(rows.length,80);assert.equal(new Set(rows.map(x=>x.family)).size,16);
 for(const row of rows){
  const v=project(row.visible),mask=legal(v),x=['temperature','vibration','load','age'].map(k=>v[k]);
  const feat=x.concat(x[0]*x[2],x[3]*x[1]),prob=1/(1+Math.exp(-feat.reduce((s,z,i)=>s+z*asset.params.coef[i],asset.params.bias)));
  const policy={MONITOR:8*prob,INSPECT:2,ASK:3};
  let nativeCalls=0,policyCalls=0;
  const session=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
   let scores,a,origin;
   if(mask.length===1){scores={[mask[0]]:0};a=mask[0];origin='NATIVE_FORCED';}
   else{const p=await root.invokeOutcome(()=>{policyCalls++;return {status:'COMPLETE',value:policy}});assert.equal(p.status,'COMPLETE');scores=Object.fromEntries(mask.map(k=>[k,p.value[k]]));scores.ASK+=offset;a=choose(scores,mask);origin='CONTROL'}
   assert(mask.includes(a));
   const ret=await root.invokeOutcome(async()=>{nativeCalls++;return {status:'COMPLETE',value:{action:a,effects:0,loss:a==='MONITOR'?(row.failure?8:0):a==='INSPECT'?2:3}}});
   assert.equal(ret.status,'COMPLETE');return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action:a,origin,scores,legal:mask,nativeResult:ret.value,nativeResultDigest:dig(ret.value),effects:0}};
  });
  assert.equal(session.status,'COMPLETE');const z=session.value;assert(z.runId&&z.workflowScopeId&&!ids.has(z.runId)&&nativeCalls===1&&policyCalls===+(mask.length>1)&&z.effects===0&&mask.includes(z.action));ids.add(z.runId);
  const cost={MONITOR:8*row.probability,INSPECT:2,ASK:3},oracle=Math.min(...mask.map(a=>cost[a])),necessary=mask.length>1&&oracle<cost.ASK-1e-9;
  results.push({id:row.id,family:row.family,split,route:'interaction-logistic',visible:v,runId:z.runId,workflowScopeId:z.workflowScopeId,legal:mask,action:z.action,origin:z.origin,scores:z.scores,nativeResult:z.nativeResult,nativeResultDigest:z.nativeResultDigest,expectedLoss:cost[z.action],oracleLoss:oracle,necessaryNonAsk:necessary,covered:z.action!=='ASK',probability:prob,outcome:+row.failure,brier:(prob-Number(row.failure))**2,policyCalls,nativeCalls});
 }
}
assert.equal(results.length,160);assert.equal(ids.size,640);
const out=JSON.stringify(results)+'\n';writeFileSync(join(root,'frozen-control-receipts.json'),out);
console.log(JSON.stringify({status:'ACTUAL_FROZEN_DM0_CONTEXTUAL_REPLAY',calls:160,node:process.version,assetSourceSha256:sha(raw('historical-control-assets.json')),manifestSha256:sha(raw('manifest.json')),recordsSha256:sha(out),oldEvaluationRecordsSha256:prior.evaluationRecordsSha256,qualification:'NOT_QUALIFIED'}));
