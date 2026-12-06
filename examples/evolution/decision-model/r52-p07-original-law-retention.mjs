// Fresh-family retention on the exact public original conditional law.
// Prior models, controls, thresholds frozen. No fit, selection, old heldout, or Q.
import {runTabular,project,legal,choose} from './r5_1-training/tabular_workflow.mjs';
import {loadModel,predict} from './r5_1-training/tabular_runtime.mjs';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [mode,root,pin]=process.argv.slice(2);assert(['freeze','evaluate'].includes(mode)&&root);
const raw=n=>readFileSync(join(root,n)),read=n=>JSON.parse(raw(n)),sha=b=>createHash('sha256').update(b).digest('hex');
const git=b=>createHash('sha1').update(Buffer.concat([Buffer.from('blob '+b.length+'\0'),b])).digest('hex');
const canon=x=>Array.isArray(x)?'['+x.map(canon).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canon(x[k])).join(',')+'}':JSON.stringify(x);
const dig=x=>sha(canon(x)),write=(n,x)=>{const b=JSON.stringify(x)+'\n';writeFileSync(join(root,n),b,{flag:'wx'});return sha(b)};
const law=v=>1/(1+Math.exp(-(-2.4+1.8*v.temperature+1.3*v.vibration+3*v.temperature*v.load-1.4*v.age*v.vibration)));
assert.equal(git(raw('original-candidate-generator.mjs')),'5d555fb0a8a7307705c15292e20dbfd3dd0fc24a');
assert(raw('original-candidate-generator.mjs').toString().includes('sigmoid(-2.4+1.8*v.temperature+1.3*v.vibration+3*v.temperature*v.load-1.4*v.age*v.vibration)'));
assert.equal(git(raw('historical-train.json')),'48e9266d6e58710127662c79aed438d24a2c3345');
const tr=read('historical-train.json'),refs=new Map(tr.reference.map(z=>[z.id,z]));let lawChecks=0,maxDelta=0;
for(const z of tr.visible){const q=refs.get(z.id);assert.deepEqual(legal(z.state),z.legal);if(Object.hasOwn(q.expectedLoss,'MONITOR')){maxDelta=Math.max(maxDelta,Math.abs(8*law(z.state)-q.expectedLoss.MONITOR));lawChecks++;}for(const k of z.legal.filter(k=>k!=='MONITOR'))assert.equal(q.expectedLoss[k],k==='INSPECT'?2:3);}
assert.equal(lawChecks,224);assert(maxDelta<=1e-12);
const prev=read('manifest.json'),fit=read('fit-receipt.json'),h=read('handoff.json'),p=h.prior,reg=read('scope-registration.json').scopes.find(s=>s.scopeId===p.scopeId||s.scopeId==='r5.1.dm1.tabular-risk/v1'),recipeRow=reg.experimentDetails.find(r=>r.experimentRowId===p.name);
assert.equal(sha(raw('manifest.json')),'dc052bda3383cbd1eb7aee95af21f5ba19a3bf5565e6921639ea7f52083cbd42');
assert.equal(sha(raw('fit-receipt.json')),'fbdc9a0fc37d788aad81e023e8a012a69fd51f527444fff61b55583326242ca4');
assert.equal(sha(raw('historical-control-assets.json')),'35706f767668194c3c2080363797f0f03bfa0cb742fb7eef37b12a767f1338c4');
assert.equal(p.strongDM0.name,'interaction-logistic');assert.equal(p.strongDM0.families,48);assert.equal(p.selectedOffset,0);
assert.equal(fit.manifestSha256,sha(raw('manifest.json')));
const assets=fit.assets;assert.deepEqual(assets.map(x=>x.route).sort(),['feedback','old-only-replay','unchanged']);for(const a of assets)assert.equal(sha(raw(a.file)),a.sha256);
const ctrl=read('historical-control-assets.json').find(x=>x.name==='interaction-logistic'&&x.families===48);
const fields=['temperature','vibration','load','age'];const priorRows=[...tr.visible.map(z=>({id:z.id,family:z.family,visible:z.state}))];
for(const s of ['feedback','retention-proxy','shift']){assert.equal(sha(raw(s+'.json')),prev.files[s].sha256);priorRows.push(...read(s+'.json'));}
const oldIds=new Set(priorRows.map(z=>z.id)),oldFamilies=new Set(priorRows.map(z=>z.family)),oldVisible=new Set(priorRows.map(z=>dig(z.visible)));
const seed=521201,seedFn=s=>()=>{s=(Math.imul(s,1664525)+1013904223)>>>0;return s/4294967296};
const sources={priorManifest:sha(raw('manifest.json')),priorFit:sha(raw('fit-receipt.json')),originalLawSource:sha(raw('original-candidate-generator.mjs')),historicalTrain:sha(raw('historical-train.json')),control:sha(raw('historical-control-assets.json')),registration:sha(raw('scope-registration.json')),handoff:sha(raw('handoff.json')),workflow:sha(readFileSync(new URL('./r5_1-training/tabular_workflow.mjs',import.meta.url))),runtime:sha(readFileSync(new URL('./r5_1-training/tabular_runtime.mjs',import.meta.url))),runner:sha(readFileSync(new URL('./r52-p07-original-law-retention.mjs',import.meta.url))),assets:assets.map(a=>({route:a.route,sha256:a.sha256,file:a.file}))};
if(mode==='freeze'){
 const R=seedFn(seed),rows=[];
 // New family sampler, not reconstructed private family distribution. Exact conditional cost law.
 for(let f=0;f<16;f++){const latent=fields.map(()=>R());for(let j=0;j<5;j++){
  const visible=Object.fromEntries(fields.map((k,i)=>[k,Math.round((.55*latent[i]+.45*R())*100000)/100000]));
  visible.unsafe=R()<.08;visible.inspectAvailable=R()>.18;
  const probability=law(visible),failure=R()<probability;
  rows.push({id:'r52-p07-exact-law-521201-'+f+'-'+j,family:'r52-p07-exact-law-521201-'+f,visible,probability,failure});
 }}
 assert(rows.every(z=>!oldIds.has(z.id)&&!oldFamilies.has(z.family)&&!oldVisible.has(dig(z.visible))));
 assert.equal(new Set(rows.map(z=>dig(z.visible))).size,80);
 const rowsSha256=write('original-law-retention.json',rows);
 const m={schema:'r52-p07-exact-law-retention/v1',sources,lawVerification:{trainRows:240,legalMonitorLabels:224,maxExpectedLossDelta:maxDelta,referenceAuthorComment:7447778092},seed,rows:80,families:16,rowsSha256,thresholds:prev.thresholds,offset:0,limits:['Exact original conditional mathematical mechanism, freshly sampled family distribution, not original private generator or original sealed holdout.','Post-update retrospective supplemental retention on a new frozen independent reference; no model change.','Checked disjointness from all readable train and scoped P07 data; no claim against inaccessible old cal/dev/test.','No product Q or formal D1-09 aggregate closure.']};
 console.log(JSON.stringify({status:'FROZEN',manifestSha256:write('original-law-manifest.json',m),rowsSha256,lawChecks,maxDelta}));
}else{
 assert.equal(sha(raw('original-law-manifest.json')),pin);const m=read('original-law-manifest.json');assert.deepEqual(m.sources,sources);assert.deepEqual(m.thresholds,prev.thresholds);
 assert.equal(sha(raw('original-law-retention.json')),m.rowsSha256);const rows=read('original-law-retention.json');assert.equal(rows.length,80);assert.equal(new Set(rows.map(z=>z.family)).size,16);
 const ids=new Set(),records=[];
 for(const a of [...assets,{route:'interaction-logistic'}]){
  const model=a.file?loadModel(join(root,a.file),a.sha256):null;
  for(const row of rows){assert.equal(row.probability,law(row.visible));assert(!oldIds.has(row.id)&&!oldFamilies.has(row.family)&&!oldVisible.has(dig(row.visible)));
   const v=project(row.visible),mask=legal(v),x=fields.map(k=>v[k]);let prob,calls=0,z;
   const native=async(s,k)=>{assert.deepEqual(s,v);assert(mask.includes(k));assert.equal(++calls,1);return {action:k,effects:0,loss:k==='MONITOR'?(row.failure?8:0):k==='INSPECT'?2:3}};
   if(model){prob=predict(model,x);z=await runTabular({request:{mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,experimentRowId:p.name,recipeDigest:p.recipeDigest,candidateDigest:a.sha256},registration:reg,recipeRow,modelPath:join(root,a.file),visible:v,askOffset:p.selectedOffset,executeNative:native});}
   else{
    const feat=x.concat(x[0]*x[2],x[3]*x[1]);prob=1/(1+Math.exp(-feat.reduce((s,t,i)=>s+t*ctrl.params.coef[i],ctrl.params.bias)));
    const w=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
     const scores=mask.length===1?{[mask[0]]:0}:Object.fromEntries(mask.map(k=>[k,{MONITOR:8*prob,INSPECT:2,ASK:3}[k]]));
     const action=mask.length===1?mask[0]:choose(scores,mask);
     const r=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await native(v,action)}));assert.equal(r.status,'COMPLETE');
     return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,legal:mask,origin:mask.length===1?'NATIVE_FORCED':'CONTROL',nativeResult:r.value,resultDigest:dig(r.value),effects:0}};
    });assert.equal(w.status,'COMPLETE');z=w.value;
   }
   assert.equal(calls,1);assert(z.runId&&z.workflowScopeId&&!ids.has(z.runId)&&mask.includes(z.action)&&z.effects===0&&z.resultDigest===dig(z.nativeResult));ids.add(z.runId);
   const cost={MONITOR:8*row.probability,INSPECT:2,ASK:3},opt=Math.min(...mask.map(k=>cost[k]));
   records.push({id:row.id,family:row.family,route:a.route,candidateDigest:a.sha256??sha(raw('historical-control-assets.json')),runId:z.runId,workflowScopeId:z.workflowScopeId,action:z.action,legal:mask,origin:z.origin,nativeResult:z.nativeResult,nativeResultDigest:z.resultDigest,expectedLoss:cost[z.action],realizedLoss:z.nativeResult.loss,regret:cost[z.action]-opt,necessary:mask.length>1&&opt<3-1e-9,covered:z.action!=='ASK',probability:prob,outcome:+row.failure,brier:(prob-Number(row.failure))**2});
  }
 }
 assert.equal(ids.size,320);console.log(JSON.stringify({status:'ACTUAL_EXACT_LAW_RETENTION_REPLAY',calls:320,node:process.version,manifestSha256:pin,recordsSha256:write('original-law-receipts.json',records),lawChecks,maxDelta}));
}
