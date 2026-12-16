import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {join} from 'node:path';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '@kaicreator/dh-ext-model';
import {discover} from './lookup.mjs';
const H=M.adaptiveInputDigest,sha=b=>createHash('sha256').update(b).digest('hex'),ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const catalogHash='d44f132f28727c5d4ef20aa90a1142b3c8061eb782a3162e19dd9ca72e90156c',registryHash='08cd2f45d9177d772a72ab97c867eded499ee92f014f47fd819676708427936b';
function readPinned(dir,path,digest){const b=readFileSync(join(dir,path));assert.equal(sha(b),digest,'ASSET_DIGEST '+path);return b;}
const legal=s=>s.unsafe?(s.inspectAvailable?['INSPECT']:['ASK']):['MONITOR',...(s.inspectAvailable?['INSPECT']:[]),'ASK'];
const features=s=>[s.temperature,s.vibration,s.temperature*s.load,s.age*s.vibration];
const best=(p,actions)=>[...actions].sort((a,b)=>(a==='MONITOR'?8*p:a==='INSPECT'?2:3)-(b==='MONITOR'?8*p:b==='INSPECT'?2:3)||a.localeCompare(b))[0];
function validTask(v){return v.scope==='r5.1.dm1.tabular-risk/v1'&&v.state&&['temperature','vibration','load','age'].every(k=>Number.isFinite(v.state[k])&&v.state[k]>=0&&v.state[k]<=1)&&typeof v.state.unsafe==='boolean'&&typeof v.state.inspectAvailable==='boolean';}
export async function verifyAdaptive(dir,onObservation){
 assert.equal(discover('专项模型自适应模型').status,'FOUND');
 const catalog=JSON.parse(readPinned(dir,'catalog.json',catalogHash)),reg=JSON.parse(readPinned(dir,'registry.json',registryHash));
 const entry=reg.entries.find(x=>x.identity.id==='r3-tabular-risk-linear-3f69953f7412040a');
 const mentry=catalog.models.find(x=>x.identity.id===entry.identity.id);
 assert.equal(H(mentry.identity),H(entry.identity));assert.deepEqual(mentry.projection.featureOrder,['temperature','vibration','temperature*load','age*vibration']);
 const bytes=readPinned(dir,'model.json',entry.identity.artifactSha256);
 assert.equal(M.tabularRuntimeSha256(),entry.identity.runtimeSha256);
 const p=M.pinAdaptiveProfile(entry.profile.value),m=M.pinAdaptiveManifest(p,entry.registration.value.candidates.map(x=>x.value));
 assert.equal(p.ref,entry.profile.ref);assert.equal(m.ref,entry.registration.ref);
 const c=m.value.candidates[0],d=c.value,projection=p.value.projections.find(x=>x.id===d.projectionId);
 const model=M.createLinearModelElement({identity:d.identity,artifact:bytes,featureWidth:entry.featureWidth,limits:d.limits});
 const role=M.createPolicyRole(model,{workUnits:d.roleWorkUnits,interpret:x=>best(x,legal(currentTask.state)),verify:a=>legal(currentTask.state).includes(a)});
 // A synthetic, visible, explicitly documented technical input. Not held-out quality evidence.
 const currentTask={scope:entry.identity.scope,id:'z04-technical-preview',state:{temperature:.2,vibration:.2,load:.3,age:.4,unsafe:false,inspectAvailable:true}};
 const req={inputDigest:H(currentTask),factsRef:H({source:'trusted-fixture',state:currentTask.state}),budget:p.value.budget,availableCandidateRefs:[c.ref],offers:[]};
 const selected=M.selectAdaptivePlan(p,m,req);assert.equal(selected.status,'selected');assert.equal(M.selectAdaptivePlan(p,m,{...req,availableCandidateRefs:[]}).status,'abstain');
 const plan=selected.plan;
 let actualCalls=0;
 async function execute({allowed=true,fresh=true,available=true,hardGuard=true}={}){
  let report;
  const current=()=>fresh,knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
  const host={current,authorize:(profile,manifest,pl)=>allowed&&H(profile)===p.ref&&H(manifest)===m.ref&&pl.authorityRef===p.value.authorityRef&&pl.guardRef===p.value.guardRef&&pl.factsRef===req.factsRef&&pl.inputDigest===H(currentTask),available:()=>available,
   guard:(task,action)=>hardGuard&&validTask(task)&&legal(task.state).includes(action),
   projections:[{id:projection.id,revisionSha256:projection.revisionSha256,project:inputs=>features(inputs[0].state)}],
   bindings:[{candidateRef:c.ref,validateInput:v=>Array.isArray(v)&&v.length===4&&v.every(Number.isFinite),validateOutput:a=>legal(currentTask.state).includes(a),run:async(root,r)=>{
    assert.equal(H(r.candidate.identity),H(model.identity));actualCalls++;
    const answer=await role.run(root,{identity:model.identity,input:r.input,factsRef:r.factsRef,planRef:r.planRef},r.current);
    return answer.status==='COMPLETE'?ok(answer.value.value):answer;
   }}]};
  const session=new StandardWorkflowSession({maxCalls:24,maxSteps:32,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:3000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:10000,maxSettlementMs:1000,maxNoProgress:16},executionFlow:{maxRecords:80}});
  const outcome=await session.run(async root=>{report=await M.executeAdaptivePlan(root,p,m,plan,currentTask,host);return report.outcome;},{goal:'scoped synthetic advisory',requiredKnowledge:[],terminalReads:0,validate:a=>legal(currentTask.state).includes(a)?ok(undefined):reject('ILLEGAL')});
  return {outcome,trace:report?.trace};
 }
 const result=await execute();assert.equal(result.outcome.status,'COMPLETE',JSON.stringify(result));
 // Separate host scoring uses the public simulator mechanism, not the model prediction.
 const f=features(currentTask.state),risk=1/(1+Math.exp(-(-2.4+1.8*f[0]+1.3*f[1]+3*f[2]-1.4*f[3])));
 const losses={MONITOR:8*risk,INSPECT:2,ASK:3},action=result.outcome.value,regret=losses[action]-Math.min(...legal(currentTask.state).map(a=>losses[a]));
 const trace=result.trace,observation={runRef:trace.runRef,planRef:plan.ref,action,regret};
 assert(legal(currentTask.state).includes(action)&&regret===0);
 const raw={runRef:trace.runRef,planRef:plan.ref,profileRef:p.ref,manifestRef:m.ref,inputDigest:plan.value.inputDigest,factsRef:plan.value.factsRef,observationRef:H(observation),status:'COMPLETE',verified:true,quality:regret,assessmentId:p.value.finalAssessment,actualCalls:trace.nativeCalls,actualWorkUnits:trace.declaredWorkUnits,actualWallMs:trace.wallMs,primarySteps:trace.primarySteps,fallbackSteps:trace.fallbackSteps,fallbackReason:trace.fallbackReason};
 const feedback=M.pinAdaptiveFeedback(p,m,plan,raw);if(onObservation)onObservation({profile:p,manifest:m,plan,raw,observation,request:req,activeId:c.value.id,actualAction:action,dm0Action:best(risk,legal(currentTask.state)),verify:(o,f)=>o.runRef===trace.runRef&&o.planRef===plan.ref&&o.action===action&&o.regret===regret&&f.quality===regret});assert.equal(feedback.value.quality,0);assert(feedback.value.withinReservedBudget);
 assert.equal(M.pinAdaptiveFeedback(p,m,plan,raw).ref,feedback.ref);
 assert.throws(()=>M.pinAdaptiveFeedback(p,m,plan,{...raw,planRef:H('other')}));
 const denied=await execute({allowed:false}),stale=await execute({fresh:false}),unavailable=await execute({available:false});
 assert.equal(denied.outcome.status,'REJECT');assert.equal(stale.outcome.status,'UNKNOWN');assert.equal(unavailable.outcome.status,'UNKNOWN');assert.equal(actualCalls,1);
 const guard=await execute({hardGuard:false});assert.equal(guard.outcome.status,'REJECT');assert.equal(actualCalls,2);
 return {status:'ADAPTIVE_APP_PASS',model:entry.identity.id,action,regret,actualModelCalls:actualCalls,feedbackRef:feedback.ref,negativeCases:{denied:denied.outcome.status,stale:stale.outcome.status,unavailable:unavailable.outcome.status,hardGuard:guard.outcome.status,wrongFeedback:'REJECTED',emptySelection:'ABSTAIN'},scope:'synthetic technical only',newFits:0,adopted:false};
}
