import {createHash} from 'node:crypto';
import type {NativeWorkflowContext,StandardWorkflowOutcome} from '@kaicreator/domain-harness';
import {pinAdaptiveProfile,pinAdaptiveManifest,pinAdaptivePlan} from '../contracts/index.js';
import type {AdaptiveBudget,AdaptiveCandidate,AdaptiveCalibration,AdaptiveDomainProfile,AdaptiveManifest,AdaptivePin,AdaptivePlan,AdaptiveProjection,AdaptiveStep} from '../contracts/index.js';

type Result<T>=StandardWorkflowOutcome<T>;
const ok=<T>(value:T):Result<T>=>({status:'COMPLETE',value});
const stop=(status:'FAILED'|'UNKNOWN'|'REJECT',code:string):Result<never>=>({status,reason:{code,message:code}});
const sha=(s:string)=>createHash('sha256').update(s).digest('hex');
const isDigest=(x:unknown):x is string=>typeof x==='string'&&/^[0-9a-f]{64}$/.test(x);
function snapshot(value:unknown):unknown{
 let nodes=0,bytes=0;
 function copy(x:unknown,depth:number):unknown{
  if(++nodes>100000||depth>24||++bytes>1048576)throw Error('ADAPTIVE_INPUT_LIMIT');
  if(x===null||typeof x==='boolean'||typeof x==='number'&&Number.isFinite(x))return x;
  if(typeof x==='string'){bytes+=Buffer.byteLength(x);if(bytes>1048576)throw Error('ADAPTIVE_INPUT_LIMIT');return x;}
  if(!x||typeof x!=='object')throw Error('ADAPTIVE_INPUT_TYPE');
  if(Array.isArray(x)){
   if(x.length>20000||Reflect.ownKeys(x).length!==x.length+1)throw Error('ADAPTIVE_INPUT_ARRAY');
   const a:unknown[]=[];for(let i=0;i<x.length;i++){const d=Object.getOwnPropertyDescriptor(x,String(i));if(!d?.enumerable||!('value' in d))throw Error('ADAPTIVE_INPUT_PROPERTY');a.push(copy(d.value,depth+1));}return Object.freeze(a);
  }
  if(Object.getPrototypeOf(x)!==Object.prototype&&Object.getPrototypeOf(x)!==null)throw Error('ADAPTIVE_INPUT_TYPE');
  const names=Reflect.ownKeys(x);if(!names.every(k=>typeof k==='string'))throw Error('ADAPTIVE_INPUT_PROPERTY');
  const v:Record<string,unknown>=Object.create(null) as Record<string,unknown>;
  for(const k of (names as string[]).sort()){const d=Object.getOwnPropertyDescriptor(x,k);if(!d?.enumerable||!('value' in d))throw Error('ADAPTIVE_INPUT_PROPERTY');bytes+=Buffer.byteLength(k);v[k]=copy(d.value,depth+1);}
  return Object.freeze(v);
 }
 const x=copy(value,0);if(Buffer.byteLength(JSON.stringify(x))>1048576)throw Error('ADAPTIVE_INPUT_LIMIT');return x;
}
export function adaptiveInputDigest(value:unknown):string{return sha(JSON.stringify(snapshot(value)));}
export interface AdaptiveRouteOffer {
 readonly id:string;readonly steps:readonly AdaptiveStep[];readonly fallback:AdaptivePlan['fallback'];
 readonly routeRef:string;readonly calibration:AdaptiveCalibration;
}
export interface AdaptiveSelectionRequest {
 readonly inputDigest:string;readonly factsRef:string;readonly budget:AdaptiveBudget;
 readonly availableCandidateRefs:readonly string[];readonly offers:readonly AdaptiveRouteOffer[];
}
export interface AdaptiveSelection {
 readonly status:'selected'|'abstain';readonly plan:AdaptivePin<AdaptivePlan>|null;
 readonly selectedRoute:string|null;readonly decisions:readonly {readonly id:string;readonly admitted:boolean;readonly reason:string;readonly value:number|null}[];
}
export function adaptiveRouteRef(profileRef:string,manifestRef:string,steps:readonly AdaptiveStep[],fallback:AdaptivePlan['fallback']):string{
 return adaptiveInputDigest({profileRef,manifestRef,steps,fallback});
}
function verifyPins(profile:AdaptivePin<AdaptiveDomainProfile>,manifest:AdaptivePin<AdaptiveManifest>){
 const p=pinAdaptiveProfile(profile.value),m=pinAdaptiveManifest(p,manifest.value.candidates.map(x=>x.value));
 if(p.ref!==profile.ref||m.ref!==manifest.ref||manifest.value.profileRef!==p.ref||m.value.candidates.some((x,i)=>x.ref!==manifest.value.candidates[i]?.ref))throw Error('ADAPTIVE_PIN');
 return {p,m};
}
function planFor(p:AdaptivePin<AdaptiveDomainProfile>,m:AdaptivePin<AdaptiveManifest>,r:AdaptiveSelectionRequest,steps:readonly AdaptiveStep[],fallback:AdaptivePlan['fallback']){
 return pinAdaptivePlan(p,m,{profileRef:p.ref,manifestRef:m.ref,inputDigest:r.inputDigest,factsRef:r.factsRef,authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode:'scoped',budget:r.budget,steps,fallback});
}
/** Bounded deterministic selection; host supplies authentic comparable route calibration and availability, not task labels. */
export function selectAdaptivePlan(profile:AdaptivePin<AdaptiveDomainProfile>,manifest:AdaptivePin<AdaptiveManifest>,request:AdaptiveSelectionRequest):AdaptiveSelection{
 const {p,m}=verifyPins(profile,manifest),r=snapshot(request) as AdaptiveSelectionRequest;
 if(!isDigest(r.inputDigest)||!isDigest(r.factsRef)||!Array.isArray(r.offers)||r.offers.length>64||!Array.isArray(r.availableCandidateRefs)||r.availableCandidateRefs.length>256||new Set(r.availableCandidateRefs).size!==r.availableCandidateRefs.length)throw Error('ADAPTIVE_SELECTION_REQUEST');
 const a=p.value.assessments.find(x=>x.id===p.value.finalAssessment);if(!a)throw Error('ADAPTIVE_ASSESSMENT');
 const available=new Set(r.availableCandidateRefs),candidates=new Map(m.value.candidates.map(x=>[x.ref,x.value]));
 if([...available].some(x=>!candidates.has(x)))throw Error('ADAPTIVE_AVAILABILITY');
 const offers:AdaptiveRouteOffer[]=[],excluded:{id:string;admitted:boolean;reason:string;value:number|null}[]=[];
 for(const c of m.value.candidates){
  const v=c.value,pr=p.value.projections.find(x=>x.id===v.projectionId);
  if(v.calibration===null||v.assessmentId!==a.id||pr?.inputSchemas.length!==1||pr.inputSchemas[0]!==p.value.inputSchema){
   excluded.push({id:'direct:'+v.id,admitted:false,reason:v.calibration===null?'DIRECT_NOT_CALIBRATED':'DIRECT_SCHEMA_OR_ROLE_NOT_APPLICABLE',value:null});continue;
  }
  const steps=[{id:'direct',candidateRef:c.ref,projectionId:v.projectionId,sources:['$task']}];
  offers.push({id:'direct:'+v.id,steps,fallback:null,routeRef:adaptiveRouteRef(p.ref,m.ref,steps,null),calibration:v.calibration});
 }
 offers.push(...r.offers);
 if(new Set([...offers.map(x=>x.id),...excluded.map(x=>x.id)]).size!==offers.length+excluded.length)throw Error('ADAPTIVE_DUPLICATE_ROUTE');
 const decisions:{id:string;admitted:boolean;reason:string;value:number|null}[]=[...excluded],admitted:{offer:AdaptiveRouteOffer;plan:AdaptivePin<AdaptivePlan>;dm0:boolean}[]=[];
 for(const o of offers){
  let reason='ADMITTED',plan:AdaptivePin<AdaptivePlan>|undefined;
  try{
   if(typeof o.id!=='string'||!o.id.length||o.id.length>1024||o.routeRef!==adaptiveRouteRef(p.ref,m.ref,o.steps,o.fallback))throw Error('ROUTE_IDENTITY');
   const e=o.calibration;
   if(!isDigest(e.evidenceRef)||e.assessmentId!==a.id||e.populationSha256!==a.populationSha256||e.splitSha256!==a.calibrationSplitSha256||e.total!==a.populationCount||!Number.isSafeInteger(e.covered)||e.covered<0||e.covered>e.total||e.covered/e.total<a.minCoverage||!Number.isFinite(e.value)||(a.direction==='min'?e.value>a.threshold:e.value<a.threshold)||!Number.isFinite(e.measuredWallMs)||e.measuredWallMs<0||!Number.isSafeInteger(e.measuredWorkUnits)||e.measuredWorkUnits<0)throw Error('ROUTE_CALIBRATION');
   plan=planFor(p,m,r,o.steps,o.fallback);
   if([...o.steps,...(o.fallback?.steps??[])].some(s=>!available.has(s.candidateRef)))throw Error('ROUTE_UNAVAILABLE');
  }catch(e){reason=e instanceof Error?e.message:'ROUTE_INVALID';}
  if(reason==='ADMITTED'&&plan)admitted.push({offer:o,plan,dm0:o.steps.every(s=>candidates.get(s.candidateRef)?.kind==='dm0')});
  decisions.push({id:o.id,admitted:reason==='ADMITTED',reason,value:reason==='ADMITTED'?o.calibration.value:null});
 }
 // Compare only whole-route utility on the same population; tie on utility, prefer lower measured work and wall time, then DM0.
 admitted.sort((x,y)=>{const c=x.offer.calibration,d=y.offer.calibration;return (a.direction==='min'?c.value-d.value:d.value-c.value)||c.measuredWorkUnits-d.measuredWorkUnits||c.measuredWallMs-d.measuredWallMs||Number(y.dm0)-Number(x.dm0)||(x.offer.id<y.offer.id?-1:x.offer.id>y.offer.id?1:0);});
 const best=admitted[0];
 return Object.freeze({status:best?'selected':'abstain',plan:best?.plan??null,selectedRoute:best?.offer.id??null,decisions:Object.freeze(decisions.map(x=>Object.freeze(x)))});
}
export interface AdaptiveRuntimeRequest {readonly input:unknown;readonly factsRef:string;readonly planRef:string;readonly candidate:AdaptiveCandidate;readonly current:()=>boolean}
export interface AdaptiveRuntimeBinding {
 readonly candidateRef:string;
 /** Trusted pure, bounded host binding; DM1 uses the pinned R2 role; DM0 runs within executor work. */
 readonly run:(root:NativeWorkflowContext,request:AdaptiveRuntimeRequest)=>Result<unknown>|Promise<Result<unknown>>;
 readonly validateInput:(input:unknown)=>boolean;readonly validateOutput:(output:unknown)=>boolean;
}
export interface AdaptiveProjectionBinding {
 readonly id:string;readonly revisionSha256:string;readonly project:(inputs:readonly unknown[])=>unknown;
}
export interface AdaptiveExecutionHost {
 readonly bindings:readonly AdaptiveRuntimeBinding[];readonly projections:readonly AdaptiveProjectionBinding[];
 readonly current:()=>boolean;
 /** Host independently attests actual identity, scope, evidence, facts and authority. No serialized callback is executable. */
 readonly authorize:(profile:AdaptiveDomainProfile,manifest:AdaptiveManifest,plan:AdaptivePlan)=>boolean;
 readonly available:(candidate:AdaptiveCandidate)=>boolean;
 readonly guard:(task:unknown,output:unknown)=>boolean;
}
export interface AdaptiveExecutionTrace {
 readonly runRef:string;readonly planRef:string;readonly primarySteps:readonly string[];readonly fallbackSteps:readonly string[];
 readonly fallbackReason:'abstain'|'unavailable'|null;readonly modelCalls:number;readonly deterministicCalls:number;
 readonly nativeCalls:number;readonly nativeSteps:number;readonly declaredWorkUnits:number;readonly wallMs:number;
}
export interface AdaptiveExecutionResult {readonly outcome:Result<unknown>;readonly trace:AdaptiveExecutionTrace}
/** Execute only a validated bounded serial descriptor inside the existing managed root. All host bindings are trusted pure computation. */
export async function executeAdaptivePlan(root:NativeWorkflowContext,profile:AdaptivePin<AdaptiveDomainProfile>,manifest:AdaptivePin<AdaptiveManifest>,plan:AdaptivePin<AdaptivePlan>,task:unknown,host:AdaptiveExecutionHost):Promise<AdaptiveExecutionResult>{
 const start=performance.now(),before=root.remaining(),primarySteps:string[]=[],fallbackSteps:string[]=[];
 let fallbackReason:AdaptiveExecutionTrace['fallbackReason']=null,modelCalls=0,deterministicCalls=0,declaredWorkUnits=0;
 const finish=(outcome:Result<unknown>):AdaptiveExecutionResult=>{const left=root.remaining();return {outcome,trace:Object.freeze({runRef:root.runId,planRef:plan.ref,primarySteps:Object.freeze([...primarySteps]),fallbackSteps:Object.freeze([...fallbackSteps]),fallbackReason,modelCalls,deterministicCalls,nativeCalls:before.calls-left.calls,nativeSteps:before.steps-left.steps,declaredWorkUnits,wallMs:performance.now()-start})};};
 let p:AdaptivePin<AdaptiveDomainProfile>,m:AdaptivePin<AdaptiveManifest>,pl:AdaptivePin<AdaptivePlan>,input:unknown;
 try{({p,m}=verifyPins(profile,manifest));pl=pinAdaptivePlan(p,m,plan.value);input=snapshot(task);if(pl.ref!==plan.ref||adaptiveInputDigest(input)!==pl.value.inputDigest)throw Error('BINDING');}
 catch{return finish(stop('REJECT','ADAPTIVE_PLAN_BINDING'));}
 const v=pl.value;
 if(!Array.isArray(host.bindings)||host.bindings.length>256||!Array.isArray(host.projections)||host.projections.length>128||typeof host.current!=='function'||typeof host.authorize!=='function'||typeof host.available!=='function'||typeof host.guard!=='function')return finish(stop('REJECT','ADAPTIVE_HOST_BINDING'));
 const bindings=new Map(host.bindings.map(b=>[b.candidateRef,b])),projections=new Map(host.projections.map(b=>[b.id,b])),byRef=new Map(m.value.candidates.map(x=>[x.ref,x.value]));
 if(bindings.size!==host.bindings.length||projections.size!==host.projections.length)return finish(stop('REJECT','ADAPTIVE_HOST_DUPLICATE'));
 const fresh=()=>{try{return host.current()===true;}catch{return false;}};
 const check=():Result<never>|null=>{
  if(root.signal.aborted)return stop('FAILED','ADAPTIVE_CANCELLED');
  if(!fresh())return stop('UNKNOWN','ADAPTIVE_STALE');
  const left=root.remaining();
  if(performance.now()-start>=v.budget.wallMs||before.calls-left.calls>v.budget.calls||before.steps-left.steps>v.budget.steps||declaredWorkUnits>v.budget.workUnits)return stop('FAILED','ADAPTIVE_PLAN_BUDGET');
  return null;
 };
 const record=(selected:string,reason:string,phase:'selected'|'verification',outcomeStatus?:string)=>{
  const r=root.recordDecision({rule:'adaptive-plan',version:'1',applicability:p.value.domain,selected,reason,phase,domainVersion:p.value.revision,workflowRef:pl.ref,factsRef:v.factsRef,guardRef:v.guardRef,validityRef:m.ref,...(outcomeStatus?{outcomeStatus}:{})});
  return r.status==='COMPLETE'&&r.value!==undefined;
 };
 const blocked=check();if(blocked)return finish(blocked);
 // Native root/work limits are still enforced at every actual operation; descriptor caps do not grant resources.
 if(before.calls<v.budget.calls||before.steps<v.budget.steps)return finish(stop('FAILED','ADAPTIVE_NATIVE_BUDGET'));
 declaredWorkUnits+=1;
 const admission=await root.work(1,()=>host.authorize(p.value,m.value,v)===true?ok(undefined):stop('REJECT','ADAPTIVE_AUTHORITY'));
 if(admission.status!=='COMPLETE')return finish(admission);
 for(const step of [...v.steps,...(v.fallback?.steps??[])]){
  const pr=p.value.projections.find(x=>x.id===step.projectionId),pb=projections.get(step.projectionId),b=bindings.get(step.candidateRef);
  if(!pr||!pb||pb.revisionSha256!==pr.revisionSha256||!b||typeof b.run!=='function'||typeof b.validateInput!=='function'||typeof b.validateOutput!=='function'||typeof pb.project!=='function')return finish(stop('REJECT','ADAPTIVE_HOST_BINDING'));
 }
 if(!record(pl.ref,'admitted-pinned-plan','selected'))return finish(stop('FAILED','ADAPTIVE_EVIDENCE'));
 async function route(steps:readonly AdaptiveStep[],trace:string[]):Promise<{outcome:Result<unknown>;fallback:'abstain'|'unavailable'|null}>{
  const values=new Map<string,unknown>([['$task',input]]);
  const done=(outcome:Result<unknown>,fallback:'abstain'|'unavailable'|null=null)=>({outcome,fallback});
  for(const s of steps){
   const prior=check();if(prior)return done(prior);
   const c=byRef.get(s.candidateRef) as AdaptiveCandidate,pr=p.value.projections.find(x=>x.id===s.projectionId) as AdaptiveProjection,b=bindings.get(s.candidateRef) as AdaptiveRuntimeBinding,pb=projections.get(s.projectionId) as AdaptiveProjectionBinding;
   let available:boolean;try{available=host.available(c)===true;}catch{return done(stop('FAILED','ADAPTIVE_AVAILABILITY'));}
   if(!available)return done(stop('UNKNOWN','ADAPTIVE_PRE_EFFECT_UNAVAILABLE'),'unavailable');
   const pre=check();if(pre)return done(pre);
   declaredWorkUnits+=pr.workUnits;
   const projected=await root.work(pr.workUnits,()=>{const x=snapshot(pb.project(s.sources.map(k=>values.get(k))));return b.validateInput(x)===true?ok(x):stop('REJECT','ADAPTIVE_PROJECTED_INPUT');});
   if(projected.status!=='COMPLETE')return done(projected);
   const after=check();if(after)return done(after);
   if(!record(s.candidateRef,'execute-'+s.id,'selected'))return done(stop('FAILED','ADAPTIVE_EVIDENCE'));
   declaredWorkUnits+=c.reservation.workUnits;
   const request:AdaptiveRuntimeRequest={input:projected.value,factsRef:v.factsRef,planRef:pl.ref,candidate:c,current:fresh};
   const left=root.remaining();
   let result:Result<unknown>;
   try{
    trace.push(s.id);
    if(c.kind==='dm1'){modelCalls++;result=await b.run(root,request);}
    else{deterministicCalls++;result=await root.work(c.reservation.workUnits,()=>b.run(root,request));}
   }catch{return done(stop('FAILED','ADAPTIVE_BINDING_FAILURE'));}
   const remaining=root.remaining();
   if(left.calls-remaining.calls>c.reservation.calls||left.steps-remaining.steps>c.reservation.steps||(result.status==='COMPLETE'&&c.kind==='dm1'&&(left.calls-remaining.calls<2||left.steps-remaining.steps<2)))return done(stop('FAILED','ADAPTIVE_CANDIDATE_BUDGET'));
   const later=check();if(later)return done(later);
   if(!record(s.candidateRef,'settled-'+s.id,'verification',result.status))return done(stop('FAILED','ADAPTIVE_EVIDENCE'));
   if(result.status!=='COMPLETE')return done(result,c.kind==='dm1'&&result.status==='UNKNOWN'&&result.reason.code==='MODEL_ROLE_ABSTAIN'?'abstain':null);
   try{const x=snapshot(result.value);if(b.validateOutput(x)!==true)return done(stop('REJECT','ADAPTIVE_STEP_OUTPUT'));values.set(s.id,x);}catch{return done(stop('FAILED','ADAPTIVE_STEP_OUTPUT'));}
  }
  const final=values.get(steps.at(-1)?.id??''),pre=check();if(pre)return done(pre);
  declaredWorkUnits+=p.value.guardWorkUnits;
  const g=await root.work(p.value.guardWorkUnits,()=>host.guard(input,final)===true?ok(final):stop('REJECT','ADAPTIVE_HARD_GUARD'));
  const later=check();return done(later??g);
 }
 let r=await route(v.steps,primarySteps);
 if(r.fallback&&v.fallback?.when.includes(r.fallback)){
  const pre=check();if(pre)return finish(pre);
  fallbackReason=r.fallback;
  if(!record(pl.ref,'fallback-'+fallbackReason,'selected'))return finish(stop('FAILED','ADAPTIVE_EVIDENCE'));
  r=await route(v.fallback.steps,fallbackSteps);
 }
 if(!record(pl.ref,'terminal-'+r.outcome.status,'verification',r.outcome.status))return finish(stop('FAILED','ADAPTIVE_EVIDENCE'));
 return finish(r.outcome);
}
