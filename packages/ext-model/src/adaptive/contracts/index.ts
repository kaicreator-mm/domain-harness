import {createHash} from 'node:crypto';
import type {SpecializedModelIdentity,SpecializedModelLimits} from '../../specialized/inference.js';
import type {ModelRoleKind} from '../../specialized/roles/index.js';

export interface AdaptiveBudget {
 readonly calls:number; readonly steps:number; readonly workUnits:number; readonly wallMs:number;
}
export interface AdaptiveProjection {
 readonly id:string; readonly revisionSha256:string; readonly inputSchemas:readonly string[];
 readonly outputSchema:string; readonly workUnits:number; readonly wallMs:number;
}
export interface AdaptiveAssessment {
 readonly id:string; readonly role:ModelRoleKind; readonly outputSchema:string;
 readonly metric:string; readonly direction:'min'|'max'; readonly threshold:number;
 readonly minCoverage:number; readonly populationSha256:string; readonly calibrationSplitSha256:string;
 readonly populationCount:number; readonly aggregation:'full-population';
}
export interface AdaptiveDomainProfile {
 readonly domain:string; readonly revision:string; readonly inputSchema:string; readonly outputSchema:string;
 readonly finalRole:ModelRoleKind; readonly finalAssessment:string; readonly authorityRef:string; readonly guardRef:string;
 readonly allowedModelScopes:readonly string[]; readonly projections:readonly AdaptiveProjection[];
 readonly assessments:readonly AdaptiveAssessment[]; readonly recipeRefs:readonly string[];
 readonly budget:AdaptiveBudget; readonly guardWorkUnits:number; readonly guardWallMs:number;
}
export interface AdaptiveCalibration {
 readonly evidenceRef:string; readonly populationSha256:string; readonly splitSha256:string;
 readonly assessmentId:string; readonly total:number; readonly covered:number; readonly value:number;
 readonly measuredWallMs:number; readonly measuredWorkUnits:number;
}
interface AdaptiveCandidateBase {
 readonly id:string; readonly profileRef:string; readonly role:ModelRoleKind; readonly inputSchema:string;
 readonly outputSchema:string; readonly assessmentId:string; readonly projectionId:string;
 readonly eligibility:'exploratory'|'calibrated'; readonly calibration:AdaptiveCalibration|null;
 readonly reservation:AdaptiveBudget;
}
export type AdaptiveCandidate = AdaptiveCandidateBase & (
 {readonly kind:'dm1'; readonly identity:SpecializedModelIdentity; readonly limits:SpecializedModelLimits; readonly roleWorkUnits:number} |
 {readonly kind:'dm0'; readonly implementationSha256:string}
);
export interface AdaptivePin<T>{readonly ref:string;readonly value:T}
export interface AdaptiveManifest {
 readonly profileRef:string; readonly candidates:readonly AdaptivePin<AdaptiveCandidate>[];
}
export interface AdaptiveStep {
 readonly id:string; readonly candidateRef:string; readonly projectionId:string; readonly sources:readonly string[];
}
export interface AdaptivePlan {
 readonly profileRef:string; readonly manifestRef:string; readonly inputDigest:string; readonly factsRef:string;
 readonly authorityRef:string; readonly guardRef:string; readonly mode:'scoped'|'exploratory';
 readonly budget:AdaptiveBudget; readonly steps:readonly AdaptiveStep[];
 readonly fallback:{readonly when:readonly ('abstain'|'unavailable')[];readonly steps:readonly AdaptiveStep[]}|null;
}
export interface AdaptiveFeedback {
 readonly runRef:string; readonly planRef:string; readonly profileRef:string; readonly manifestRef:string;
 readonly inputDigest:string; readonly factsRef:string; readonly observationRef:string;
 readonly status:'COMPLETE'|'UNKNOWN'|'FAILED'|'REJECT'|'ASK'|'WAIT';
 readonly verified:boolean; readonly quality:number|null; readonly assessmentId:string;
 readonly actualCalls:number; readonly actualWorkUnits:number; readonly actualWallMs:number;
 readonly primarySteps:readonly string[]; readonly fallbackSteps:readonly string[];
 readonly fallbackReason:'abstain'|'unavailable'|null;
}
export interface AdaptiveFeedbackReceipt extends AdaptiveFeedback {readonly dedupeKey:string; readonly withinReservedBudget:boolean}
export interface AdaptiveDerivationRequest {
 readonly profileRef:string; readonly feedbackRef:string; readonly datasetSha256:string; readonly admissionRef:string;
 readonly recipeRef:string; readonly projectionId:string; readonly gap:'quality'|'coverage'|'cost'|'new-capability';
 readonly families:{readonly train:readonly string[];readonly calibration:readonly string[];readonly evaluation:readonly string[];readonly future:readonly string[]};
 readonly limits:{readonly cpuMs:number;readonly memoryBytes:number;readonly artifactBytes:number};
}
const sha=(s:string)=>createHash('sha256').update(s).digest('hex');
const roles=new Set<ModelRoleKind>(['operator','policy','state-estimation','simulation','evaluation']);
function requireOk(b:unknown,code:string):asserts b{if(!b)throw Error('ADAPTIVE_'+code);}
const text=(v:unknown):v is string=>typeof v==='string'&&v.trim().length>0&&Buffer.byteLength(v)<=1024;
const digest=(v:unknown):v is string=>typeof v==='string'&&/^[0-9a-f]{64}$/.test(v);
const finite=(n:unknown):n is number=>typeof n==='number'&&Number.isFinite(n);
const integer=(n:unknown,min=1,max=2147483647):n is number=>Number.isSafeInteger(n)&&typeof n==='number'&&n>=min&&n<=max;
const distinct=(a:readonly string[])=>new Set(a).size===a.length;
function texts(a:readonly string[],max:number,min=1){return Array.isArray(a)&&a.length>=min&&a.length<=max&&a.every(text)&&distinct(a);}
function refs(a:readonly string[],max:number,min=1){return texts(a,max,min)&&a.every(digest);}
function keys(v:unknown,expected:readonly string[]){
 requireOk(v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===expected.length&&expected.every(k=>Object.hasOwn(v,k)),'FIELDS');
}
/** Canonical bounded data snapshots only: no callbacks, getters, holes or non-finite JSON. */
function pin<T>(raw:T):AdaptivePin<T>{
 let nodes=0,bytes=0;
 function charge(n:number){bytes+=n;requireOk(bytes<=1024*1024,'DATA_LIMIT');}
 function visit(v:unknown,depth:number):unknown{
  requireOk(++nodes<=100000&&depth<=24,'DATA_LIMIT');charge(1);
  if(v===null||typeof v==='boolean')return v;
  if(finite(v))return v;
  if(typeof v==='string'){charge(Buffer.byteLength(v));return v;}
  requireOk(v!==null&&typeof v==='object','DATA');
  if(Array.isArray(v)){
   requireOk(v.length<=20000&&Reflect.ownKeys(v).length===v.length+1,'ARRAY');
   const a:unknown[]=[];
   for(let i=0;i<v.length;i++){const d=Object.getOwnPropertyDescriptor(v,String(i));requireOk(d&&'value' in d&&d.enumerable,'PROPERTY');a.push(visit(d.value,depth+1));}
   return Object.freeze(a);
  }
  requireOk(Object.getPrototypeOf(v)===Object.prototype||Object.getPrototypeOf(v)===null,'DATA');
  const names=Reflect.ownKeys(v);requireOk(names.every(k=>typeof k==='string'),'PROPERTY');
  const out:Record<string,unknown>=Object.create(null) as Record<string,unknown>;
  for(const k of (names as string[]).sort()){
   const d=Object.getOwnPropertyDescriptor(v,k);requireOk(d&&'value' in d&&d.enumerable,'PROPERTY');
   charge(Buffer.byteLength(k));out[k]=visit(d.value,depth+1);
  }
  return Object.freeze(out);
 }
 const value=visit(raw,0) as T;
 const encoded=JSON.stringify(value);requireOk(Buffer.byteLength(encoded)<=1024*1024,'DATA_LIMIT');
 return Object.freeze({ref:sha(encoded),value});
}
function checked<T>(p:AdaptivePin<T>):T{
 const v=pin(p.value);requireOk(v.ref===p.ref,'PIN');return v.value;
}
function budget(b:AdaptiveBudget){keys(b,['calls','steps','workUnits','wallMs']);requireOk(integer(b.calls,1,1024)&&integer(b.steps,1,1024)&&integer(b.workUnits)&&integer(b.wallMs),'BUDGET');}
function fits(a:AdaptiveBudget,b:AdaptiveBudget){return a.calls<=b.calls&&a.steps<=b.steps&&a.workUnits<=b.workUnits&&a.wallMs<=b.wallMs;}
function assessment(p:AdaptiveDomainProfile,id:string){const a=p.assessments.find(x=>x.id===id);requireOk(a,'ASSESSMENT');return a;}
/** Structural contract, not proof of host authority, evidence authenticity or model quality. */
export function pinAdaptiveProfile(raw:AdaptiveDomainProfile):AdaptivePin<AdaptiveDomainProfile>{
 const p=pin(raw),v=p.value;
 keys(v,['domain','revision','inputSchema','outputSchema','finalRole','finalAssessment','authorityRef','guardRef','allowedModelScopes','projections','assessments','recipeRefs','budget','guardWorkUnits','guardWallMs']);
 requireOk([v.domain,v.revision,v.inputSchema,v.outputSchema,v.finalAssessment].every(text)&&roles.has(v.finalRole)&&digest(v.authorityRef)&&digest(v.guardRef),'PROFILE');
 requireOk(texts(v.allowedModelScopes,256)&&refs(v.recipeRefs,256,0),'PROFILE_REFS');budget(v.budget);
 requireOk(integer(v.guardWorkUnits)&&integer(v.guardWallMs)&&v.guardWorkUnits<v.budget.workUnits&&v.guardWallMs<v.budget.wallMs,'GUARD_BUDGET');
 requireOk(Array.isArray(v.projections)&&v.projections.length>0&&v.projections.length<=128,'PROJECTIONS');
 requireOk(Array.isArray(v.assessments)&&v.assessments.length>0&&v.assessments.length<=128,'ASSESSMENTS');
 for(const x of v.projections){keys(x,['id','revisionSha256','inputSchemas','outputSchema','workUnits','wallMs']);requireOk(text(x.id)&&digest(x.revisionSha256)&&Array.isArray(x.inputSchemas)&&x.inputSchemas.length>0&&x.inputSchemas.length<=16&&x.inputSchemas.every(text)&&text(x.outputSchema)&&integer(x.workUnits)&&integer(x.wallMs),'PROJECTION');}
 for(const a of v.assessments){keys(a,['id','role','outputSchema','metric','direction','threshold','minCoverage','populationSha256','calibrationSplitSha256','populationCount','aggregation']);requireOk(text(a.id)&&roles.has(a.role)&&text(a.outputSchema)&&text(a.metric)&&(a.direction==='min'||a.direction==='max')&&finite(a.threshold)&&finite(a.minCoverage)&&a.minCoverage>0&&a.minCoverage<=1&&digest(a.populationSha256)&&digest(a.calibrationSplitSha256)&&integer(a.populationCount)&&a.aggregation==='full-population','ASSESSMENT');}
 requireOk(distinct(v.projections.map(x=>x.id))&&distinct(v.assessments.map(x=>x.id)),'DUPLICATE');
 const a=assessment(v,v.finalAssessment);requireOk(a.role===v.finalRole&&a.outputSchema===v.outputSchema,'FINAL_SCHEMA');
 return p;
}
function candidate(p:AdaptivePin<AdaptiveDomainProfile>,raw:AdaptiveCandidate):AdaptivePin<AdaptiveCandidate>{
 const c=pin(raw),v=c.value;
 const common=['id','profileRef','role','inputSchema','outputSchema','assessmentId','projectionId','eligibility','calibration','reservation','kind'];
 keys(v,v.kind==='dm1'?[...common,'identity','limits','roleWorkUnits']:[...common,'implementationSha256']);
 requireOk(text(v.id)&&v.profileRef===p.ref&&roles.has(v.role)&&text(v.inputSchema)&&text(v.outputSchema),'CANDIDATE');
 const a=assessment(p.value,v.assessmentId),projection=p.value.projections.find(x=>x.id===v.projectionId);
 requireOk(a.role===v.role&&a.outputSchema===v.outputSchema&&projection?.outputSchema===v.inputSchema,'CANDIDATE_SCHEMA');
 budget(v.reservation);requireOk(fits(v.reservation,p.value.budget),'CANDIDATE_BUDGET');
 if(v.kind==='dm1'){
  const i=v.identity,l=v.limits;
  keys(i,['id','revision','architecture','schema','scope','recipe','artifactSha256','runtimeSha256']);
  requireOk([i.id,i.revision,i.architecture,i.schema,i.scope,i.recipe].every(text)&&digest(i.artifactSha256)&&digest(i.runtimeSha256)&&p.value.allowedModelScopes.includes(i.scope),'MODEL_IDENTITY');
  keys(l,['requestBytes','responseBytes','timeoutMs','artifactBytes','runtimeBytes','workUnits']);
  requireOk(integer(l.requestBytes,1,16*1024*1024)&&integer(l.responseBytes,1,16*1024*1024)&&integer(l.timeoutMs)&&integer(l.artifactBytes,1,1024*1024*1024)&&integer(l.runtimeBytes,1,64*1024*1024)&&integer(l.workUnits)&&integer(v.roleWorkUnits),'MODEL_LIMITS');
  requireOk(v.reservation.calls>=2&&v.reservation.steps>=2&&v.reservation.workUnits>=l.workUnits+Math.ceil((l.requestBytes+l.responseBytes)/256)+1+v.roleWorkUnits&&v.reservation.wallMs>=l.timeoutMs,'MODEL_RESERVATION');
 }else requireOk(v.kind==='dm0'&&digest(v.implementationSha256),'DM0_IDENTITY');
 if(v.eligibility==='exploratory')requireOk(v.calibration===null,'EXPLORATORY');
 else{
  requireOk(v.eligibility==='calibrated'&&v.calibration!==null,'CALIBRATION');
  const e=v.calibration;
  keys(e,['evidenceRef','populationSha256','splitSha256','assessmentId','total','covered','value','measuredWallMs','measuredWorkUnits']);
  requireOk(digest(e.evidenceRef)&&e.populationSha256===a.populationSha256&&e.splitSha256===a.calibrationSplitSha256&&e.assessmentId===a.id&&integer(e.total)&&e.total===a.populationCount&&integer(e.covered,0,e.total)&&e.covered/e.total>=a.minCoverage&&finite(e.value)&&(a.direction==='min'?e.value<=a.threshold:e.value>=a.threshold)&&finite(e.measuredWallMs)&&e.measuredWallMs>=0&&integer(e.measuredWorkUnits,0),'CALIBRATION');
 }
 return c;
}
export function pinAdaptiveManifest(profile:AdaptivePin<AdaptiveDomainProfile>,raw:readonly AdaptiveCandidate[]):AdaptivePin<AdaptiveManifest>{
 const p=pinAdaptiveProfile(checked(profile));requireOk(Array.isArray(raw)&&raw.length>0&&raw.length<=256,'MANIFEST_LIMIT');
 const entries=pin(raw).value.map(c=>candidate(p,c)).sort((a,b)=>a.ref<b.ref?-1:a.ref>b.ref?1:0);
 requireOk(distinct(entries.map(x=>x.ref))&&distinct(entries.map(x=>x.value.id)),'DUPLICATE');
 return pin({profileRef:p.ref,candidates:entries});
}
/** Pins a bounded descriptor; AC01 executes it under native root limits with trusted registered projections and guards. */
export function pinAdaptivePlan(profile:AdaptivePin<AdaptiveDomainProfile>,manifest:AdaptivePin<AdaptiveManifest>,raw:AdaptivePlan):AdaptivePin<AdaptivePlan>{
 const p=pinAdaptiveProfile(checked(profile)),m=checked(manifest);
 requireOk(m.profileRef===p.ref&&pinAdaptiveManifest(p,m.candidates.map(c=>checked(c))).ref===manifest.ref,'MANIFEST');
 const out=pin(raw),v=out.value;
 keys(v,['profileRef','manifestRef','inputDigest','factsRef','authorityRef','guardRef','mode','budget','steps','fallback']);
 requireOk(v.profileRef===p.ref&&v.manifestRef===manifest.ref&&digest(v.inputDigest)&&digest(v.factsRef)&&v.authorityRef===p.value.authorityRef&&v.guardRef===p.value.guardRef&&(v.mode==='scoped'||v.mode==='exploratory'),'PLAN_BINDING');
 budget(v.budget);requireOk(fits(v.budget,p.value.budget),'PLAN_BUDGET');
 const total={calls:1,steps:1,workUnits:1,wallMs:1};
 const byRef=new Map(m.candidates.map(c=>[c.ref,c.value]));
 function route(steps:readonly AdaptiveStep[]){
  requireOk(Array.isArray(steps)&&steps.length>0&&steps.length<=32,'STEPS');
  const schema=new Map<string,string>([['$task',p.value.inputSchema]]),parents=new Map<string,readonly string[]>();
  let last:AdaptiveCandidate|undefined;
  for(const s of steps){
   keys(s,['id','candidateRef','projectionId','sources']);
   requireOk(text(s.id)&&!schema.has(s.id)&&texts(s.sources,16)&&s.sources.every((id:string)=>schema.has(id)),'STEP_ORDER');
   const c=byRef.get(s.candidateRef),pr=p.value.projections.find(x=>x.id===s.projectionId);
   requireOk(c&&pr&&(v.mode==='exploratory'||c.eligibility==='calibrated'),'STEP_CANDIDATE');
   requireOk(pr.inputSchemas.length===s.sources.length&&pr.inputSchemas.every((x,i)=>x===schema.get(s.sources[i]??''))&&pr.outputSchema===c.inputSchema&&c.projectionId===pr.id,'STEP_SCHEMA');
   schema.set(s.id,c.outputSchema);parents.set(s.id,s.sources);last=c;
   total.calls+=c.reservation.calls+1;total.steps+=c.reservation.steps+1;total.workUnits+=c.reservation.workUnits+pr.workUnits;total.wallMs+=c.reservation.wallMs+pr.wallMs;
  }
  requireOk(last&&last.role===p.value.finalRole&&last.outputSchema===p.value.outputSchema&&last.assessmentId===p.value.finalAssessment,'PLAN_OUTPUT');
  const used=new Set<string>();function mark(id:string){if(used.has(id))return;used.add(id);for(const d of parents.get(id)??[])mark(d);}
  const end=steps[steps.length-1];requireOk(end,'STEPS');mark(end.id);requireOk(used.size===steps.length+1&&used.has('$task'),'DEAD_STEP');
  total.calls+=1;total.steps+=1;total.workUnits+=p.value.guardWorkUnits;total.wallMs+=p.value.guardWallMs;
 }
 route(v.steps);
 if(v.fallback!==null){keys(v.fallback,['when','steps']);requireOk(texts(v.fallback.when,2)&&v.fallback.when.every(x=>x==='abstain'||x==='unavailable'),'FALLBACK');route(v.fallback.steps);}
 requireOk(fits(total,v.budget),'PLAN_BUDGET');return out;
}
export function pinAdaptiveFeedback(profile:AdaptivePin<AdaptiveDomainProfile>,manifest:AdaptivePin<AdaptiveManifest>,plan:AdaptivePin<AdaptivePlan>,raw:AdaptiveFeedback):AdaptivePin<AdaptiveFeedbackReceipt>{
 const p=pinAdaptiveProfile(checked(profile)),pl=pinAdaptivePlan(p,manifest,checked(plan)).value,v=pin(raw).value;
 keys(v,['runRef','planRef','profileRef','manifestRef','inputDigest','factsRef','observationRef','status','verified','quality','assessmentId','actualCalls','actualWorkUnits','actualWallMs','primarySteps','fallbackSteps','fallbackReason']);
 requireOk(text(v.runRef)&&v.planRef===plan.ref&&v.profileRef===p.ref&&pl.profileRef===p.ref&&v.manifestRef===pl.manifestRef&&v.inputDigest===pl.inputDigest&&v.factsRef===pl.factsRef&&digest(v.observationRef)&&v.assessmentId===p.value.finalAssessment,'FEEDBACK_BINDING');
 requireOk(['COMPLETE','UNKNOWN','FAILED','REJECT','ASK','WAIT'].includes(v.status)&&typeof v.verified==='boolean'&&(v.verified?v.status==='COMPLETE'&&finite(v.quality):v.quality===null),'FEEDBACK_OBSERVATION');
 requireOk(integer(v.actualCalls,0)&&integer(v.actualWorkUnits,0)&&finite(v.actualWallMs)&&v.actualWallMs>=0,'FEEDBACK_RESOURCE');
 const prefix=(actual:readonly string[],steps:readonly AdaptiveStep[])=>Array.isArray(actual)&&actual.length<=steps.length&&actual.every((id,i)=>id===steps[i]?.id);
 requireOk(prefix(v.primarySteps,pl.steps)&&prefix(v.fallbackSteps,pl.fallback?.steps??[]),'FEEDBACK_TRACE');
 if(v.fallbackReason===null){
  requireOk(v.fallbackSteps.length===0&&(v.status!=='COMPLETE'||v.primarySteps.length===pl.steps.length),'FEEDBACK_TRACE');
 }else{
  requireOk(pl.fallback&&pl.fallback.when.includes(v.fallbackReason)&&(v.fallbackReason!=='abstain'||v.primarySteps.length>0)&&(v.status!=='COMPLETE'||v.fallbackSteps.length===pl.fallback.steps.length),'FEEDBACK_FALLBACK');
 }
 const withinReservedBudget=v.actualCalls<=pl.budget.calls&&v.actualWorkUnits<=pl.budget.workUnits&&v.actualWallMs<=pl.budget.wallMs;
 // The key identifies one terminal observation per run and plan; conflicting duplicate content is not a second sample.
 // Overruns remain observable evidence, never silently converted to an accepted quality improvement.
 return pin({...v,dedupeKey:pin([v.runRef,v.planRef,v.profileRef]).ref,withinReservedBudget});
}
export function pinAdaptiveDerivation(profile:AdaptivePin<AdaptiveDomainProfile>,feedback:AdaptivePin<AdaptiveFeedbackReceipt>,raw:AdaptiveDerivationRequest):AdaptivePin<AdaptiveDerivationRequest>{
 const p=pinAdaptiveProfile(checked(profile)),f=checked(feedback),out=pin(raw),v=out.value;
 keys(v,['profileRef','feedbackRef','datasetSha256','admissionRef','recipeRef','projectionId','gap','families','limits']);
 requireOk(v.profileRef===p.ref&&f.profileRef===p.ref&&v.feedbackRef===feedback.ref&&digest(v.datasetSha256)&&digest(v.admissionRef)&&p.value.recipeRefs.includes(v.recipeRef)&&p.value.projections.some(x=>x.id===v.projectionId)&&['quality','coverage','cost','new-capability'].includes(v.gap),'DERIVATION_BINDING');
 requireOk(v.gap!=='quality'||f.verified,'DERIVATION_UNVERIFIED_QUALITY');
 keys(v.families,['train','calibration','evaluation','future']);
 const groups=[v.families.train,v.families.calibration,v.families.evaluation,v.families.future];
 requireOk(groups.every(g=>texts(g,10000))&&distinct(groups.flat()),'FAMILY_OVERLAP');
 keys(v.limits,['cpuMs','memoryBytes','artifactBytes']);requireOk(integer(v.limits.cpuMs)&&integer(v.limits.memoryBytes,1,Number.MAX_SAFE_INTEGER)&&integer(v.limits.artifactBytes,1,1024*1024*1024),'TRAIN_LIMIT');
 return out;
}
