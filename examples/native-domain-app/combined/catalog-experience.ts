import { createHash } from 'node:crypto';
import type { DurableReply, DurableValueCodec, MemoryDomain, MemoryRef, MemoryScope, ModelRequest, ModelTurn, WorkflowMemoryElement } from '@kaicreator/domain-harness';
import type { BookRequest } from './book-catalog.js';
import type { CatalogTopology } from './catalog-reasoning.js';
import type { CatalogDiagnosticManifest } from './catalog-diagnostic-manifest.js';

type Ready=Required<BookRequest>;
export type PreviewSummary=Readonly<{isbn:string;resource:string;quantity:number;totalCents:number}>;
export interface PreviewObservation {
  readonly request:ModelRequest;
  readonly demand:Ready;
  readonly topology:CatalogTopology;
  readonly summary:PreviewSummary;
  readonly requestId:string;
  readonly responseId:string;
  readonly toolOccurrence:string;
  readonly reply:ModelTurn;
}
export type PreviewLookup=Readonly<{kind:'MISS'|'DENIED'|'UNKNOWN'}>|Readonly<{kind:'HIT';summary:PreviewSummary;sourceRef:string}>;
export interface CatalogPreviewExperience {
  lookup(request:ModelRequest,demand:Ready,topology:CatalogTopology):PreviewLookup;
  observed(value:PreviewObservation):void;
}
const object=(v:unknown):v is Record<string,unknown>=>typeof v==='object'&&v!==null&&!Array.isArray(v);
export function stable(value:unknown):string {
  if(Array.isArray(value))return '['+value.map(stable).join(',')+']';
  if(object(value))return '{'+Object.keys(value).sort().map(k=>JSON.stringify(k)+':'+stable(value[k])).join(',')+'}';
  return JSON.stringify(value)??'undefined';
}
export const digest=(v:unknown)=>createHash('sha256').update(stable(v)).digest('hex');
const hex=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{64}$/u.test(v);
const nonempty=(v:unknown):v is string=>typeof v==='string'&&v.length>0;
function summary(v:unknown):v is PreviewSummary{
  return object(v)&&Object.keys(v).length===4&&nonempty(v.isbn)&&nonempty(v.resource)&&typeof v.quantity==='number'&&Number.isSafeInteger(v.quantity)&&v.quantity>0&&typeof v.totalCents==='number'&&Number.isSafeInteger(v.totalCents)&&v.totalCents>=0;
}
export interface VerifiedPreview {
  readonly key:string;
  readonly summary:PreviewSummary;
  readonly requestId:string;
  readonly responseId:string;
  readonly toolOccurrence:string;
  readonly evidenceDigest:string;
  readonly validationRef:string;
}
const valid=(v:unknown):v is VerifiedPreview=>object(v)&&Object.keys(v).length===7&&hex(v.key)&&summary(v.summary)&&nonempty(v.requestId)&&nonempty(v.responseId)&&nonempty(v.toolOccurrence)&&hex(v.evidenceDigest)&&nonempty(v.validationRef);
export const previewCodec:DurableValueCodec<VerifiedPreview>={id:'catalog-verified-preview',version:1,encode:v=>({...v,summary:{...v.summary}}),decode:v=>valid(v)?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'}};

/** All identity and facts inputs are App-owned and must come from the current definition/authority. */
export interface PreviewQualification {
  readonly packagePin:string;
  readonly domainPin:string;
  readonly workflowPin:string;
  readonly policyPin:string;
  readonly configuredProfileDigest:string;
  readonly appScope:string;
  readonly memoryPin:string;
  readonly scope:MemoryScope;
  readonly currentFacts:(demand:Ready)=>unknown|undefined;
}
export function previewKey(q:PreviewQualification,request:ModelRequest,demand:Ready,topology:CatalogTopology):string|undefined{
  const facts=q.currentFacts(demand);
  if(facts===undefined||![q.packagePin,q.domainPin,q.workflowPin,q.policyPin,q.configuredProfileDigest,q.appScope,q.memoryPin,q.scope.id].every(nonempty))return undefined;
  return digest({domain:q.domainPin,package:q.packagePin,workflow:q.workflowPin,policy:q.policyPin,strategy:topology,profile:q.configuredProfileDigest,scope:q.scope,app:q.appScope,memory:q.memoryPin,field:'preview',codec:[previewCodec.id,previewCodec.version],request,demand,facts});
}
export interface CatalogFeedback {
  readonly runRef:string;
  readonly outcome:string;
  readonly effect:string;
  readonly evidenceDigest:string;
  readonly lookupStatus:PreviewLookup['kind']|'NOT_REACHED';
  readonly reasonCode?:string;
  readonly candidateStatus:'VERIFIED'|'REJECTED'|'NONE';
  readonly reusedValidationRef?:string;
  readonly requestDigest?:string;
  readonly validationRef?:string;
}
const validFeedback=(v:unknown):v is CatalogFeedback=>object(v)&&nonempty(v.runRef)&&nonempty(v.outcome)&&nonempty(v.effect)&&hex(v.evidenceDigest)&&['MISS','DENIED','UNKNOWN','HIT','NOT_REACHED'].includes(String(v.lookupStatus))&&(v.reasonCode===undefined||nonempty(v.reasonCode))&&['VERIFIED','REJECTED','NONE'].includes(String(v.candidateStatus))&&(v.requestDigest===undefined||hex(v.requestDigest))&&(v.validationRef===undefined||nonempty(v.validationRef))&&
  (v.candidateStatus==='VERIFIED'?nonempty(v.validationRef)&&hex(v.requestDigest)&&v.lookupStatus==='MISS':v.candidateStatus==='REJECTED'?v.validationRef===undefined&&hex(v.requestDigest)&&v.lookupStatus==='MISS':v.validationRef===undefined&&v.requestDigest===undefined)&&
  (v.lookupStatus==='HIT'?nonempty(v.reusedValidationRef)&&v.candidateStatus==='NONE':v.reusedValidationRef===undefined);
export const feedbackCodec:DurableValueCodec<CatalogFeedback>={id:'catalog-task-feedback',version:2,encode:v=>({...v}),decode:v=>validFeedback(v)?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'}};

/** Project only actual candidate evidence, not the outcome of the Memory lookup or task. */
export function taskFeedback(manifest:CatalogDiagnosticManifest,lookup:PreviewLookup['kind']|'NOT_REACHED',
  candidate?:Readonly<{request:ModelRequest;requestId:string;validation:VerifiedPreview|{rejected:true;responseId:string;toolOccurrence:string}}>,reusedValidationRef?:string):CatalogFeedback{
  if(manifest.execution.runRefs.length!==1)throw Error('FEEDBACK_RUN_UNPROVEN');
  const requestDigest=candidate?digest(candidate.request):undefined;
  if(candidate&&(lookup!=='MISS'||!manifest.invocations.some(i=>i.requestId===candidate.requestId&&i.requestDigest===requestDigest&&i.status==='COMPLETE')))throw Error('FEEDBACK_CANDIDATE_UNPROVEN');
  if(candidate&&(!manifest.invocations.some(i=>i.requestId===candidate.validation.responseId&&i.status==='COMPLETE'&&i.responseDigest)&&!manifest.toolExecutions.some(t=>t.phase==='tool-proposed'&&t.requestRef===candidate.requestId&&t.occurrenceRef===candidate.validation.toolOccurrence)))throw Error('FEEDBACK_CANDIDATE_SOURCE_MISSING');
  const proof=candidate&&'validationRef' in candidate.validation?candidate.validation:undefined;
  if(proof&&(proof.requestId!==candidate?.requestId||manifest.businessOutcome.planValidation!=='PASSED'||!manifest.invocations.some(i=>i.requestId===proof.responseId&&i.status==='COMPLETE')||!manifest.toolExecutions.some(t=>t.phase==='tool-actual'&&t.requestRef===proof.requestId&&t.occurrenceRef===proof.toolOccurrence&&t.outcomeStatus==='COMPLETE')))throw Error('FEEDBACK_VERIFICATION_UNPROVEN');
  const result:CatalogFeedback={runRef:manifest.execution.runRefs[0]!,outcome:manifest.businessOutcome.workflowStatus,effect:manifest.businessOutcome.effectOutcome,evidenceDigest:digest(manifest),lookupStatus:lookup,
    ...(manifest.businessOutcome.reasonCode?{reasonCode:manifest.businessOutcome.reasonCode}:{}),candidateStatus:proof?'VERIFIED':candidate?'REJECTED':'NONE',
    ...(requestDigest?{requestDigest}:{}),...(proof?{validationRef:proof.validationRef}:{}),...(reusedValidationRef?{reusedValidationRef}:{})};
  if(!validFeedback(result))throw Error('FEEDBACK_INVALID');
  return result;
}
export interface ExperienceFields {preview:VerifiedPreview;feedback:CatalogFeedback}
export function previewDomain(pin:string,confirmed:(v:VerifiedPreview)=>boolean,observedFeedback:(v:CatalogFeedback)=>boolean):MemoryDomain<ExperienceFields>{
  return {id:'catalog-preview-experience',pin,fields:{preview:{codec:previewCodec,scopes:['user'],maxEntries:16,retentionMs:600000,
    confirm:c=>{
      const source=c.provenance[0];
      return c.origin==='authority'&&c.provenance.length===1&&source?.sourceId===c.value.validationRef&&source.revision===pin&&confirmed(c.value)?
        {kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};
    }},feedback:{codec:feedbackCodec,scopes:['user'],maxEntries:16,retentionMs:600000,confirm:c=>{
      const source=c.provenance[0];
      return c.origin==='authority'&&c.provenance.length===1&&source?.sourceId===c.value.runRef&&source.revision===pin&&observedFeedback(c.value)?
        {kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};
    }}}};
}
/** Bounded exact reuse, never a grant. An incomplete or denied query cannot fall through to a model. */
export function findPreview(memory:WorkflowMemoryElement<ExperienceFields>,q:PreviewQualification,request:ModelRequest,demand:Ready,topology:CatalogTopology,now:number):PreviewLookup{
  const key=previewKey(q,request,demand,topology);
  if(!key)return {kind:'UNKNOWN'};
  const page=memory.query('preview',{scope:q.scope,limit:16,maxExamined:32});
  if(page.kind!=='accepted')return {kind:page.kind==='rejected'?'DENIED':'UNKNOWN'};
  if(!page.value.complete||page.value.nextCursor)return {kind:'UNKNOWN'};
  const matching=page.value.records.filter(r=>r.value.key===key);
  if(matching.length===0)return {kind:'MISS'};
  if(matching.length!==1)return {kind:'UNKNOWN'};
  const row=matching[0]!;
  if((row.status!=='confirmed'&&row.status!=='observed')||row.ref.domainId!=='catalog-preview-experience'||row.ref.domainPin!==q.memoryPin||row.ref.codecId!==previewCodec.id||row.ref.codecVersion!==previewCodec.version||row.ref.fieldKey!=='preview'||stable(row.ref.scope)!==stable(q.scope)||row.ref.location.kind!=='shared'||row.validUntil===undefined||row.validUntil<=now||row.provenance.length!==1||row.provenance[0]?.sourceId!==row.value.validationRef||row.provenance[0]?.revision!==q.memoryPin||stable(row.provenance[0]?.scope)!==stable(q.scope))return {kind:'UNKNOWN'};
  return {kind:'HIT',summary:row.value.summary,sourceRef:row.value.validationRef};
}
/** The caller is the trusted App, not the model. A separate domain validation is mandatory. */
export function verifiedPreview(q:PreviewQualification,o:PreviewObservation,validationRef:string,verify:(o:PreviewObservation)=>boolean):VerifiedPreview|undefined{
  const key=previewKey(q,o.request,o.demand,o.topology);
  if(!key||!nonempty(validationRef)||!verify(o)||!summary(o.summary)||!o.requestId||!o.responseId||!o.toolOccurrence||o.reply.requestId!==o.responseId||stable(o.reply.json)!==stable(o.summary)||o.reply.calls.length!==0)return undefined;
  return {key,summary:o.summary,requestId:o.requestId,responseId:o.responseId,toolOccurrence:o.toolOccurrence,evidenceDigest:digest({request:o.request,response:o.reply,toolOccurrence:o.toolOccurrence,summary:o.summary}),validationRef};
}
export function savePreview(memory:WorkflowMemoryElement<ExperienceFields>,q:PreviewQualification,value:VerifiedPreview,validUntil:number):DurableReply<MemoryRef>{
  return memory.capture('preview',q.scope,{value,origin:'authority',sources:[],provenance:[{sourceId:value.validationRef,revision:q.memoryPin,scope:q.scope,validUntil}],validUntil});
}
export function saveFeedback(memory:WorkflowMemoryElement<ExperienceFields>,q:PreviewQualification,value:CatalogFeedback,validUntil:number):DurableReply<MemoryRef>{
  return memory.capture('feedback',q.scope,{value,origin:'authority',sources:[],provenance:[{sourceId:value.runRef,revision:q.memoryPin,scope:q.scope,validUntil}],validUntil});
}
export function readFeedback(memory:WorkflowMemoryElement<ExperienceFields>,scope:MemoryScope,runRef:string):DurableReply<CatalogFeedback>{
  const page=memory.query('feedback',{scope,limit:16,maxExamined:32});
  if(page.kind!=='accepted')return page;
  if(!page.value.complete||page.value.nextCursor)return {kind:'unknown',code:'RESTORE_UNPROVEN'};
  const rows=page.value.records.filter(r=>r.value.runRef===runRef);
  const row=rows[0];
  if(rows.length!==1||!row||row.status!=='observed'||row.provenance.length!==1||row.provenance[0]?.sourceId!==runRef||stable(row.provenance[0]?.scope)!==stable(scope))return {kind:'unknown',code:'RESTORE_UNPROVEN'};
  return {kind:'accepted',value:row.value};
}
