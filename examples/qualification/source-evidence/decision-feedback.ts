import {isDeepStrictEqual} from 'node:util';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
import type {FingerprintValue} from '@kaicreator/dh-ext-data';
import type {DurableReply,DurableValueCodec,MemoryDomain,MemoryRef,MemoryScope,WorkflowMemoryElement,ExecutionFlowSnapshot,TypedDecisionProjection,TypedDecisionResult} from '@kaicreator/domain-harness';
import type {CatalogDecisionObservation} from '../../native-domain-app/combined/catalog-reasoning.js';

export const evidenceDigest=(value:unknown)=>contentFingerprint(value as FingerprintValue,65536);
const isRecord=(v:unknown):v is Record<string,unknown>=>v!==null&&typeof v==='object'&&!Array.isArray(v);
const hex=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{64}$/u.test(v);
const text=(v:unknown):v is string=>typeof v==='string'&&v.length>0&&v.length<=1024;
const metadata=(v:unknown):Record<string,unknown>=>isRecord(v)?v:{};
export interface DecisionEvidence {
  readonly sourceHead:string;
  readonly modelId:string;readonly modelRevision:string;
  readonly runId:string;
  readonly observation:CatalogDecisionObservation;
  readonly projection:TypedDecisionProjection;
  readonly returned:TypedDecisionResult;
  readonly facts:unknown;
  readonly flow:ExecutionFlowSnapshot;
  readonly terminal:Readonly<{status:string;reason?:string}>;
}
export interface DecisionFeedback {
  readonly runRef:string;readonly occurrenceRef:string;
  readonly decisionId:string;readonly decisionRevision:string;
  readonly sourceHead:string;readonly modelId:string;readonly modelRevision:string;
  readonly requestDigest:string;readonly factsDigest:string;readonly evidenceDigest:string;
  readonly choice:string;readonly domainValidation:'PASSED'|'FAILED'|'NOT_REACHED';
  readonly terminal:string;readonly label:'UNLABELED';
}
/** Bind actual invocation return to the existing execution record and actual independent domain guard.
 * No semantic target label is inferred from a choice, a refusal, or successful arithmetic.
 */
export function decisionFeedback(e:DecisionEvidence):DecisionFeedback{
  const o=e.observation,r=o.request;
  if(!hex(e.modelRevision)||!text(e.sourceHead)||e.runId!==o.runId||e.flow.status!=='complete'||
    !r.assetRefs.includes(e.sourceHead)||o.outcome.status!=='COMPLETE'||!isDeepStrictEqual(o.outcome.value,e.returned))
    throw Error('DECISION_EVIDENCE_UNPROVEN');
  const expected={decisionId:r.decisionId,goal:r.goal,context:r.context,candidates:r.candidates};
  if(!isDeepStrictEqual(expected,e.projection))throw Error('DECISION_PROJECTION_MISMATCH');
  const rows=e.flow.records.filter(x=>x.runId===e.runId&&x.scopeId===o.scopeId&&x.kind==='decision'&&metadata(x.metadata).rule===r.decisionId);
  const admitted=rows.filter(x=>x.phase==='selected'&&metadata(x.metadata).strategy===e.modelId&&metadata(x.metadata).strategyVersion===e.modelRevision);
  const a=admitted[0],m=metadata(a?.metadata);
  const occurrenceRef=m.occurrenceRef;
  if(admitted.length!==1||!a||!text(occurrenceRef)||m.factsRef!==r.factsRef||m.guardRef!==r.planRef||m.version!==r.revision)throw Error('DECISION_OCCURRENCE_UNPROVEN');
  const choice=e.returned.kind==='choice'?e.returned.candidateId:'abstain';
  const matching=rows.filter(x=>x.phase==='verification'&&x.seq>a.seq&&metadata(x.metadata).occurrenceRef===occurrenceRef&&metadata(x.metadata).selected===choice&&metadata(x.metadata).outcomeStatus==='COMPLETE');
  if(matching.length!==1)throw Error('DECISION_RETURN_UNPROVEN');
  if(o.guard?.status==='COMPLETE'&&!e.flow.records.some(x=>x.runId===e.runId&&x.scopeId===o.scopeId&&x.kind==='decision'&&x.phase==='verification'&&metadata(x.metadata).selected==='typed-preview'&&metadata(x.metadata).outcomeStatus==='COMPLETE'))
    throw Error('DECISION_GUARD_UNPROVEN');
  return {runRef:e.runId,occurrenceRef,decisionId:r.decisionId,decisionRevision:r.revision,sourceHead:e.sourceHead,modelId:e.modelId,modelRevision:e.modelRevision,
    requestDigest:evidenceDigest(e.projection),factsDigest:evidenceDigest(e.facts),evidenceDigest:evidenceDigest(e),choice,
    domainValidation:o.guard===undefined?'NOT_REACHED':o.guard.status==='COMPLETE'?'PASSED':'FAILED',terminal:e.terminal.status,label:'UNLABELED'};
}
const valid=(v:unknown):v is DecisionFeedback=>isRecord(v)&&Object.keys(v).length===14&&
  ['runRef','occurrenceRef','decisionId','decisionRevision','sourceHead','modelId','choice','terminal'].every(k=>text(v[k]))&&
  ['modelRevision','requestDigest','factsDigest','evidenceDigest'].every(k=>hex(v[k]))&&
  ['PASSED','FAILED','NOT_REACHED'].includes(String(v.domainValidation))&&v.label==='UNLABELED';
export const decisionFeedbackCodec:DurableValueCodec<DecisionFeedback>={id:'catalog-typed-decision-feedback',version:1,encode:v=>({...v}),decode:v=>valid(v)?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'}};
export interface DecisionFields {decision:DecisionFeedback}
export function decisionFeedbackDomain(pin:string,observed:(v:DecisionFeedback)=>boolean):MemoryDomain<DecisionFields>{
  return {id:'catalog-typed-decision-feedback',pin,fields:{decision:{codec:decisionFeedbackCodec,scopes:['user'],maxEntries:16,retentionMs:600000,confirm:c=>{
    const source=c.provenance[0];
    return c.origin==='authority'&&c.provenance.length===1&&source?.sourceId===c.value.runRef&&source.revision===pin&&observed(c.value)
      ?{kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};
  }}}};
}
export function saveDecisionFeedback(memory:WorkflowMemoryElement<DecisionFields>,scope:MemoryScope,pin:string,value:DecisionFeedback,validUntil:number):DurableReply<MemoryRef>{
  return memory.capture('decision',scope,{value,origin:'authority',sources:[],provenance:[{sourceId:value.runRef,revision:pin,scope,validUntil}],validUntil});
}
/** Independent authorized consumer of exact evidence; a feedback row is not a reusable decision. */
export function readDecisionFeedback(memory:WorkflowMemoryElement<DecisionFields>,scope:MemoryScope,pin:string,runRef:string,expected:Readonly<{sourceHead:string;modelRevision:string;factsDigest:string}>,now:number):DurableReply<DecisionFeedback>{
  const page=memory.query('decision',{scope,limit:16,maxExamined:32});
  if(page.kind!=='accepted')return page;
  if(!page.value.complete||page.value.nextCursor)return {kind:'unknown',code:'RESTORE_UNPROVEN'};
  const matching=page.value.records.filter(r=>r.value.runRef===runRef),row=matching[0];
  if(matching.length!==1||!row||row.status!=='observed'||row.ref.domainId!=='catalog-typed-decision-feedback'||row.ref.fieldKey!=='decision'||row.ref.location.kind!=='shared'||row.ref.domainPin!==pin||row.ref.codecId!==decisionFeedbackCodec.id||row.ref.codecVersion!==decisionFeedbackCodec.version||
    row.validUntil===undefined||row.validUntil<=now||row.provenance.length!==1||row.provenance[0]?.sourceId!==runRef||row.provenance[0]?.revision!==pin||
    !isDeepStrictEqual(row.provenance[0]?.scope,scope)||!isDeepStrictEqual(row.ref.scope,scope)||row.value.sourceHead!==expected.sourceHead||
    row.value.modelRevision!==expected.modelRevision||row.value.factsDigest!==expected.factsDigest)
    return {kind:'unknown',code:'RESTORE_UNPROVEN'};
  return {kind:'accepted',value:row.value};
}
