/** Reference external derivation consumer. All splits are public simulator families, not a sealed holdout. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync,existsSync,renameSync,rmSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import {performance} from 'node:perf_hooks';
import {gunzipSync} from 'node:zlib';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '../../../../../../packages/ext-model/dist/index.js';
import {scenario} from '../composition/generator.mjs';

const H=M.adaptiveInputDigest,sha=x=>createHash('sha256').update(x).digest('hex');
const here=fileURLToPath(new URL('.',import.meta.url)),trainer=join(here,'trainer.mjs');
const generator=new URL('../composition/generator.mjs',import.meta.url),pool=new URL('../../pool/',import.meta.url);
const generatorSha=sha(readFileSync(generator)),trainerSha=sha(readFileSync(trainer)),consumerSha=sha(readFileSync(new URL(import.meta.url)));
assert.equal(generatorSha,'ec0932f9e8cae0b495d4ade90b9c3636339e66f8ae82b5b89cefd89fa3a07741');
const inventoryRaw=readFileSync(new URL('manifest.json',pool)),inventory=JSON.parse(inventoryRaw);
assert.equal(sha(inventoryRaw),'e675eb8bd0dbda480bb6828b530402f83757a36f9bfd1824e7a115e08013c72a');
const compressed=Buffer.from(inventory.bundle.parts.map(p=>{const b=readFileSync(new URL(p.name,pool),'ascii').trim();assert.equal(sha(b),p.sha256);return b;}).join(''),'base64');
assert.equal(sha(compressed),inventory.bundle.compressedSha256);
const bundle=gunzipSync(compressed,{maxOutputLength:2097152});assert.equal(sha(bundle),inventory.bundle.rawSha256);
const weights=JSON.parse(bundle);
const specs=[
 {scope:'tabular-risk',old:'linear-85c65632aedfc80b',architecture:'linear',recipe:{algorithm:'logit-ridge',ridge:1e-6,features:['temperature','vibration','temperature_times_load','age_times_vibration']}},
 {scope:'temporal-risk',old:'gru-0b57bd9567a12410',architecture:'tree',recipe:{algorithm:'cart',maxDepth:4,minLeaf:4,features:['last_signal','mean_signal','prior_persistence','last_load']}}
];
const splits={discovery:{split:'dev',start:510,count:4},train:{split:'train',start:100,count:48},calibration:{split:'cal',start:610,count:8},evaluation:{split:'dev',start:710,count:8},future:{split:'dev',start:810,count:8}};
const families=(scope,s)=>Array.from({length:s.count},(_,i)=>scope+'/'+s.split+'/'+(s.start+i));
const getRows=(scope,s)=>{assert(s!==splits.future,'future not consumed');return Array.from({length:s.count},(_,i)=>Array.from({length:5},(_,j)=>scenario(scope,s.split,s.start+i,j))).flat();};
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const projection=(scope,v)=>{const s=v.state;if(scope==='tabular-risk')return [s.temperature,s.vibration,s.temperature*s.load,s.age*s.vibration];const h=s.history,l=h.at(-1);return [l.signal,mean(h.map(x=>x.signal)),mean(h.slice(0,-1).map(x=>+(x.signal>.65))),l.load];};
const historicalProjection=(scope,v)=>{const s=v.state;return scope==='tabular-risk'?[s.temperature,s.vibration,s.load,s.age]:{history:s.history,length:s.history.length};};
const legal=v=>v.state.unsafe?(v.state.inspectAvailable?['INSPECT']:['ASK']):['MONITOR',...(v.state.inspectAvailable?['INSPECT']:[]),'ASK'];
const choose=(p,offered)=>[...offered].sort((a,b)=>(a==='MONITOR'?8*p:a==='INSPECT'?2:3)-(b==='MONITOR'?8*p:b==='INSPECT'?2:3)||(a<b?-1:a>b?1:0))[0];
const regret=(r,a)=>r.reference.expectedLoss[a]-Math.min(...Object.values(r.reference.expectedLoss));
const trainRows=(scope,rows)=>rows.filter(r=>r.visible.legal.includes('MONITOR')).map(r=>({id:r.visible.id,family:r.visible.family,x:projection(scope,r.visible),y:r.reference.expectedLoss.MONITOR/8}));
const budget={calls:8,steps:10,workUnits:1000000,wallMs:5000},trainingLimits={cpuMs:1000,memoryBytes:134217728,artifactBytes:32768};
const modelLimits={requestBytes:32768,responseBytes:16384,timeoutMs:1000,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288},roleWorkUnits=256;
const reservation={calls:2,steps:2,workUnits:modelLimits.workUnits+Math.ceil((modelLimits.requestBytes+modelLimits.responseBytes)/256)+1+roleWorkUnits,wallMs:1000};
const ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const oldFreeze=JSON.parse(readFileSync(new URL('../composition/freeze.json',import.meta.url)));
function freeze(){
 const routes=specs.map(s=>{
  const all=Object.fromEntries(Object.entries(splits).map(([k,v])=>[k,families(s.scope,v)])),flat=Object.values(all).flat();
  assert.equal(new Set(flat).size,flat.length);
  const raw=Object.fromEntries(Object.entries(splits).filter(([k])=>k!=='future').map(([k,v])=>[k,getRows(s.scope,v)]));
  assert.equal(H(raw.discovery),oldFreeze.data[s.scope].dev);
  const train=trainRows(s.scope,raw.train),recipeRef=H({recipe:s.recipe,trainerSha,consumerSha,scope:s.scope});
  return {...s,recipeRef,families:all,rows:Object.fromEntries(Object.entries(raw).map(([k,v])=>[k,{count:v.length,sha256:H(v)}])),projectedTrain:{count:train.length,sha256:H(train)},futureStatus:'RESERVED_IDS_NOT_GENERATED_OR_READ'};
 });
 return {schema:'ac02-derivation-freeze/v1',generatorSha,trainerSha,consumerSha,inventorySha:sha(inventoryRaw),splits,trainingLimits,routes,gate:{metric:'mean expected legal decision regret',calibrationCoverage:1,maxCalRegret:1,adoption:'none; retain incumbent and strong DM0, separate AC03 authorization',evaluation:'matched incumbent and candidate on frozen new dev families; no tuning on evaluation'}};
}
function makeModel(identity,artifact,featureWidth){
 const make={linear:M.createLinearModelElement,gru:M.createGRUModelElement,tree:M.createDecisionTreeModelElement}[identity.architecture];
 const rt=identity.architecture==='gru'?M.temporalRuntimeSha256:M.tabularRuntimeSha256;
 assert.equal(identity.runtimeSha256,rt());assert.equal(identity.artifactSha256,sha(artifact));
 return make({identity,artifact,limits:modelLimits,...(featureWidth?{featureWidth}:{})});
}
export function fitCandidate(p,fb,req,recipe,rows,out){
 const pinned=M.pinAdaptiveDerivation(p,fb,req);
 assert.equal(req.datasetSha256,H(rows));assert.equal(req.recipeRef,H({recipe,trainerSha,consumerSha,scope:p.value.domain.split('.dm1.')[1].split('/')[0]}));
 assert(rows.every(r=>req.families.train.includes(r.family))&&new Set(rows.map(r=>r.id)).size===rows.length);
 const input={recipe,rows,limits:req.limits},fitKey=H({dataset:req.datasetSha256,recipeRef:req.recipeRef,limits:req.limits,trainerSha});
 mkdirSync(out,{recursive:true});
 const dir=join(out,fitKey),artifactPath=join(dir,'model.json'),receiptPath=join(dir,'fit.json');
 function validate(r,a){
  assert.equal(r.status,'FIT_COMPLETE');assert.equal(r.schema,'dh-external-fit/v1');
  assert.equal(r.artifactSha256,sha(a));assert.equal(r.fitKey,fitKey);assert.equal(r.datasetSha256,req.datasetSha256);assert.equal(r.recipeRef,req.recipeRef);assert.equal(r.trainerSha,trainerSha);
  assert.equal(r.rows,rows.length);assert(r.usage.cpuMs>=0&&r.usage.cpuMs<=req.limits.cpuMs&&r.usage.rssBytes>0&&r.usage.rssBytes<=req.limits.memoryBytes);
  assert(Number.isInteger(r.parameterCount)&&r.parameterCount>0&&r.parameterCount<=155&&Number.isFinite(r.training.trainMSE));
  assert(Buffer.byteLength(a)<=req.limits.artifactBytes);
  const asset=JSON.parse(a);assert.equal(asset.schema,'dm1-tabular-model/v1');assert.equal(asset.config.route,recipe.algorithm==='logit-ridge'?'linear':'tree');assert.deepEqual(asset.config.features,recipe.features);
  return asset;
 }
 if(existsSync(dir)){
  const receipt=JSON.parse(readFileSync(receiptPath,'utf8')),artifact=readFileSync(artifactPath,'utf8');
  validate(receipt,artifact);return {pinned,fitKey,artifact,receipt,resumed:true};
 }
 const started=performance.now();
 const child=spawnSync(process.execPath,['--max-old-space-size=64',trainer],{input:JSON.stringify(input),encoding:'utf8',timeout:Math.min(5000,req.limits.cpuMs+2000),maxBuffer:262144});
 if(child.status!==0||child.error)throw Error('EXTERNAL_FIT_FAILED:'+String(child.error??child.stderr).slice(0,400));
 const r=JSON.parse(child.stdout),artifact=r.artifact;
 const receipt={...r,fitKey,datasetSha256:req.datasetSha256,recipeRef:req.recipeRef,trainerSha,firstRequestRef:pinned.ref,elapsedWallMs:performance.now()-started};
 delete receipt.artifact;
 validate(receipt,artifact);
 const temp=dir+'.staging-'+process.pid;
 mkdirSync(temp);
 try{writeFileSync(join(temp,'model.json'),artifact,{flag:'wx'});writeFileSync(join(temp,'fit.json'),JSON.stringify(receipt,null,2)+'\n',{flag:'wx'});renameSync(temp,dir);}
 catch(e){rmSync(temp,{recursive:true,force:true});throw e;}
 return {pinned,fitKey,artifact,receipt,resumed:false};
}
async function consume(p,m,desc,mod,task,project,mode){
 const entry=m.value.candidates.find(c=>c.value.id===desc.id);
 const plan=M.pinAdaptivePlan(p,m,{profileRef:p.ref,manifestRef:m.ref,inputDigest:H(task),factsRef:H({id:task.id,state:task.state,legal:task.legal}),authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode,budget,steps:[{id:'policy',candidateRef:entry.ref,projectionId:desc.projectionId,sources:['$task']}],fallback:null});
 const role=M.createPolicyRole(mod,{workUnits:roleWorkUnits,interpret:x=>choose(x,legal(task)),verify:a=>legal(task).includes(a)});
 const proj=p.value.projections.find(x=>x.id===desc.projectionId);
 const host={current:()=>true,authorize:(profile,manifest,v)=>H(profile)===p.ref&&H(manifest)===m.ref&&v.authorityRef===p.value.authorityRef&&v.guardRef===p.value.guardRef,available:c=>c.id===desc.id,
  guard:(v,a)=>legal(v).includes(a)&&JSON.stringify(v.legal)===JSON.stringify(legal(v)),projections:[{id:proj.id,revisionSha256:proj.revisionSha256,project:x=>project(x[0])}],bindings:[{candidateRef:entry.ref,validateInput:x=>x!==null&&typeof x==='object',validateOutput:a=>legal(task).includes(a),run:async(root,req)=>{
   assert.equal(H(req.candidate.identity),H(mod.identity));assert.equal(H(req.candidate.limits),H(mod.limits));
   const result=await role.run(root,{identity:mod.identity,factsRef:req.factsRef,planRef:req.planRef,input:req.input},req.current);
   return result.status==='COMPLETE'?ok(result.value.value):result;
  }}]};
 let report;
 const session=new StandardWorkflowSession({maxCalls:24,maxSteps:32,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:3000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:10000,maxSettlementMs:1000,maxNoProgress:16},executionFlow:{maxRecords:80}});
 const result=await session.run(async root=>{report=await M.executeAdaptivePlan(root,p,m,plan,task,host);return report.outcome;},{goal:'actual derived native model decision',requiredKnowledge:[],terminalReads:0,validate:a=>legal(task).includes(a)?ok(undefined):reject('ILLEGAL')});
 assert.equal(result.status,'COMPLETE',JSON.stringify(result));assert(report&&report.trace.modelCalls===1&&report.trace.fallbackReason===null&&legal(task).includes(result.value));
 return {plan,report,action:result.value,records:session.executionFlow().records.filter(x=>x.kind==='decision').length};
}
async function evaluate(p,m,desc,mod,rows,project,mode){
 const outcomes=[];
 for(const row of rows){const r=await consume(p,m,desc,mod,row.visible,project,mode);outcomes.push({id:row.visible.id,action:r.action,regret:regret(row,r.action),wallMs:r.report.trace.wallMs,work:r.report.trace.declaredWorkUnits,nativeCalls:r.report.trace.nativeCalls});}
 const errors=outcomes.map(x=>x.regret);return {rows:outcomes.length,coverage:1,meanRegret:mean(errors),optimal:errors.filter(x=>Math.abs(x)<1e-9).length,illegal:0,modelCalls:outcomes.length,meanWallMs:mean(outcomes.map(x=>x.wallMs)),meanDeclaredWork:Math.ceil(mean(outcomes.map(x=>x.work))),outcomes};
}
function dm0(scope,v){const x=projection(scope,v),z=scope==='tabular-risk'?-2.4+1.8*x[0]+1.3*x[1]+3*x[2]-1.4*x[3]:-2+2*x[0]+2.8*x[1]+2.2*x[2]+1.3*x[3];return choose(1/(1+Math.exp(-z)),legal(v));}
async function run(f,out){
 const expected=freeze();assert.equal(H(f),H(expected),'freeze mismatch');mkdirSync(out,{recursive:true});
 const results=[];
 for(const s of f.routes){
  const raw=Object.fromEntries(Object.entries(splits).filter(([k])=>k!=='future').map(([k,v])=>[k,getRows(s.scope,v)]));
  const train=trainRows(s.scope,raw.train);
  assert.equal(H(train),s.projectedTrain.sha256);assert.equal(train.length,s.projectedTrain.count);
  for(const [k,rows] of Object.entries(raw)){assert.equal(H(rows),s.rows[k].sha256);assert.deepEqual([...new Set(rows.map(r=>r.visible.family))],s.families[k]);}
  const oldRow=inventory.entries.find(x=>x.identity.id===s.old),old=makeModel(oldRow.identity,Buffer.from(weights[oldRow.identity.artifactSha256]),oldRow.featureWidth);
  const domain=old.identity.scope,cal=raw.calibration;
  const p=M.pinAdaptiveProfile({domain,revision:'ac02-v1',inputSchema:'task',outputSchema:'action',finalRole:'policy',finalAssessment:'policy',authorityRef:H({domain,consumerSha,authority:'synthetic legal mask'}),guardRef:H({domain,consumerSha,guard:'independent legal action check'}),allowedModelScopes:[domain],
   projections:[{id:'historical',revisionSha256:H({domain,consumerSha,projection:'historical'}),inputSchemas:['task'],outputSchema:'historical-features',workUnits:64,wallMs:5},{id:'derived',revisionSha256:H({domain,consumerSha,projection:'derived',features:s.recipe.features}),inputSchemas:['task'],outputSchema:'derived-features',workUnits:64,wallMs:5}],
   assessments:[{id:'policy',role:'policy',outputSchema:'action',metric:'mean expected legal decision regret',direction:'min',threshold:f.gate.maxCalRegret,minCoverage:1,populationSha256:H(cal.map(r=>r.visible.id)),calibrationSplitSha256:H(cal),populationCount:cal.length,aggregation:'full-population'}],recipeRefs:[s.recipeRef],budget,guardWorkUnits:64,guardWallMs:5});
  const describe=(id,mod,projectionId)=>({id,kind:'dm1',profileRef:p.ref,role:'policy',inputSchema:projectionId+'-features',outputSchema:'action',assessmentId:'policy',projectionId,eligibility:'exploratory',calibration:null,reservation,identity:mod.identity,limits:modelLimits,roleWorkUnits});
  const oldDesc=describe('incumbent',old,'historical'),om=M.pinAdaptiveManifest(p,[oldDesc]);
  let feedback,discoveryCalls=0;
  for(const row of raw.discovery){
   const r=await consume(p,om,oldDesc,old,row.visible,v=>historicalProjection(s.scope,v),'exploratory');discoveryCalls++;
   const q=regret(row,r.action);if(q<=1e-9)continue;
   const obs={caseId:row.visible.id,action:r.action,expectedLoss:row.reference.expectedLoss,regret:q,legal:row.visible.legal,actualRun:r.report.trace.runRef,planRef:r.plan.ref};
   const t=r.report.trace;
   feedback=M.pinAdaptiveFeedback(p,om,r.plan,{runRef:t.runRef,planRef:r.plan.ref,profileRef:p.ref,manifestRef:om.ref,inputDigest:r.plan.value.inputDigest,factsRef:r.plan.value.factsRef,observationRef:H(obs),status:'COMPLETE',verified:true,quality:q,assessmentId:'policy',actualCalls:t.nativeCalls,actualWorkUnits:t.declaredWorkUnits,actualWallMs:t.wallMs,primarySteps:t.primarySteps,fallbackSteps:t.fallbackSteps,fallbackReason:t.fallbackReason});
   feedback={pin:feedback,observation:obs};break;
  }
  assert(feedback,'no measured incumbent gap');
  const admission={generatorSha,source:'public same-author simulator',scope:s.scope,allowedFamilyIds:s.families.train,fitDataSha:s.projectedTrain.sha256,recipeRef:s.recipeRef,labels:'authored expected MONITOR loss / 8; not real observations; only legal MONITOR rows',protected:false};
  const request={profileRef:p.ref,feedbackRef:feedback.pin.ref,datasetSha256:H(train),admissionRef:H(admission),recipeRef:s.recipeRef,projectionId:'derived',gap:'quality',families:Object.fromEntries(['train','calibration','evaluation','future'].map(k=>[k,s.families[k]])),limits:trainingLimits};
  const fitted=fitCandidate(p,feedback.pin,request,s.recipe,train,out);
  const reused=fitCandidate(p,feedback.pin,request,s.recipe,train,out);assert(reused.resumed);assert.equal(reused.fitKey,fitted.fitKey);assert.equal(reused.artifact,fitted.artifact);
  // Reject a tampered dataset, overlapping groups and failed trainer (too small artifact budget) before any incumbent change.
  assert.throws(()=>fitCandidate(p,feedback.pin,request,s.recipe,[...train.slice(1)],out));
  assert.throws(()=>fitCandidate(p,feedback.pin,{...request,families:{...request.families,evaluation:[request.families.train[0]]}},s.recipe,train,out));
  const denied={...request,limits:{...trainingLimits,artifactBytes:1}},failureKey=H({dataset:request.datasetSha256,recipeRef:request.recipeRef,limits:denied.limits,trainerSha});
  assert.throws(()=>fitCandidate(p,feedback.pin,denied,s.recipe,train,out),/EXTERNAL_FIT_FAILED/);assert(!existsSync(join(out,failureKey)));
  const art=Buffer.from(fitted.artifact),identity={id:'r3-'+s.scope+'-'+s.architecture+'-'+sha(art).slice(0,16),revision:'1',architecture:s.architecture,schema:'dm1-tabular-model/v1',scope:domain,recipe:s.recipeRef,artifactSha256:sha(art),runtimeSha256:M.tabularRuntimeSha256()};
  assert(!inventory.entries.some(e=>e.identity.id===identity.id||e.identity.artifactSha256===identity.artifactSha256));
  const mod=makeModel(identity,art,s.recipe.features.length),candidate=describe('derived',mod,'derived'),cm=M.pinAdaptiveManifest(p,[candidate]);
  const calibration=await evaluate(p,cm,candidate,mod,cal,v=>projection(s.scope,v),'exploratory');
  const assessment=p.value.assessments[0],admitted=calibration.meanRegret<=assessment.threshold&&calibration.coverage>=assessment.minCoverage;
  const evidence={evidenceRef:H(calibration.outcomes),populationSha256:assessment.populationSha256,splitSha256:assessment.calibrationSplitSha256,assessmentId:'policy',total:cal.length,covered:cal.length,value:calibration.meanRegret,measuredWallMs:calibration.meanWallMs,measuredWorkUnits:calibration.meanDeclaredWork};
  const registered=admitted?{...candidate,eligibility:'calibrated',calibration:evidence}:candidate,registration=M.pinAdaptiveManifest(p,[registered]);
  const incumbentEval=await evaluate(p,om,oldDesc,old,raw.evaluation,v=>historicalProjection(s.scope,v),'exploratory');
  const derivedEval=await evaluate(p,registration,registered,mod,raw.evaluation,v=>projection(s.scope,v),admitted?'scoped':'exploratory');
  const dm0Errors=raw.evaluation.map(r=>regret(r,dm0(s.scope,r.visible)));
  const oldUnchanged=sha(Buffer.from(weights[old.identity.artifactSha256]))===old.identity.artifactSha256;assert(oldUnchanged);
  results.push({scope:s.scope,profile:p,incumbent:old.identity,incumbentManifest:om,feedback:feedback.pin,observation:feedback.observation,discoveryCalls,admission,request:fitted.pinned,fitKey:fitted.fitKey,fit:fitted.receipt,resumeVerified:reused.resumed,resumed:fitted.resumed,identity,featureWidth:s.recipe.features.length,registration,admitted,calibration,evaluation:{incumbent:incumbentEval,derived:derivedEval,dm0:{rows:dm0Errors.length,meanRegret:mean(dm0Errors),optimal:dm0Errors.filter(x=>Math.abs(x)<1e-9).length,illegal:0},gain:incumbentEval.meanRegret-derivedEval.meanRegret},negatives:{tamperedDataset:'REJECT',overlap:'REJECT',failedTrainer:'NO_ARTIFACT',incumbentUnchanged:oldUnchanged},futureRead:false,adopted:false});
 }
 const result={status:'AC02_ACTUAL_EXTERNAL_DERIVATION_PASS',freezeSha256:H(f),results,limitations:['Same-author public simulator soft risk labels; no real-world or independent quality qualification.','CPU/peak RSS observed and checked at completion; bounded subprocess wall timeout and V8 heap, not a hard whole-process RSS sandbox.','No future labels read, no production adoption. Explicit external fit uses Node only, no SDK training dependency.']};
 writeFileSync(join(out,'result.json'),JSON.stringify(result,null,2)+'\n');
 return result;
}
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
if(process.argv[2]==='--freeze'){
 const f=freeze();writeFileSync(join(here,'freeze.json'),JSON.stringify(f,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(f));
}else{
 const f=JSON.parse(readFileSync(join(here,'freeze.json'),'utf8')),result=await run(f,resolve(process.argv[2]));
 console.log(JSON.stringify({status:result.status,results:result.results.map(r=>({scope:r.scope,discoveryCalls:r.discoveryCalls,feedback:r.observation.regret,identity:r.identity,fitKey:r.fitKey,rows:r.fit.rows,parameterCount:r.fit.parameterCount,trainMSE:r.fit.training.trainMSE,cpu:r.fit.usage,admitted:r.admitted,calibration:r.calibration.meanRegret,incumbent:r.evaluation.incumbent.meanRegret,derived:r.evaluation.derived.meanRegret,dm0:r.evaluation.dm0.meanRegret,gain:r.evaluation.gain,optimal:[r.evaluation.incumbent.optimal,r.evaluation.derived.optimal],resumed:r.resumed,negatives:r.negatives}))}));
}
}
