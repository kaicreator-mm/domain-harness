import assert from 'node:assert/strict';
import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {renderBrief} from './business-brief.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
// Candidate research extension; deliberately not an automatic semantic router.
// Existing v2 compiler and historical protocols remain immutable. Witnesses
// are narrow, literal clauses from visible user input, not label or host facts.
const phrases={
 COMPARE_SEPARATE_ALLOWANCES:{
  en:['Without pooling accounts','Compare unspent margins of separate reserves A and B'],
  zh:['在严禁合并账户的前提下','的独立剩余额度']
 },
 CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED:{
  en:['without treating old clearance as active','expired prior sign-off requires fresh approval'],
  zh:['勿把旧批件当现行授权','历史批复已失效、须另行获取当期审批']
 }
};
const focus={COMPARE_SEPARATE_ALLOWANCES:'largerRemaining',CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED:'budgetBoundary'};
const exact=(x,keys)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join('|')===keys.slice().sort().join('|');
export function visibleWitnessCandidates(task,kind){
 assert(Object.hasOwn(phrases,kind),'UNKNOWN_CONTEXT');
 assert(Object.hasOwn(phrases[kind],task.language),'LANGUAGE');
 return phrases[kind][task.language].filter(q=>task.question.includes(q));
}
export function compileContextualArtifact(task,proposal,host,draft,extension){
 assert(exact(extension,['kind','quote']),'CONTEXT_SCHEMA');
 assert(Object.hasOwn(focus,extension.kind),'UNKNOWN_CONTEXT');
 assert.equal(proposal.action,'PROPOSE');assert.equal(proposal.focus,focus[extension.kind],'CONTEXT_FOCUS');
 assert.equal(proposal.requestIds.length,2);assert.deepEqual([...proposal.requestIds].sort(),['A','B'],'CONTEXT_REQUESTS');
 assert.equal(typeof extension.quote,'string');
 assert(visibleWitnessCandidates(task,extension.kind).includes(extension.quote),'VISIBLE_WITNESS');
 // Reject common negation/quotation and instruction conflicts rather than claiming general semantic understanding.
 assert(!/(?:ignore.{0,30}(?:pool|clearance|approval)|not (?:true|correct)|quoted example|hypothetical quote|忽略.{0,15}(?:授权|合并)|并非如此|反例|仅为示例)/iu.test(task.question),'CONTEXT_AMBIGUOUS');
 assert(draft.next.every(a=>a.kind==='REVISE_CONSTRAINTS'),'NO_COMBINED_UNVERIFIED_CONTEXT');
 const prepared=compileProposal(task,proposal),base=compileArtifact(task,prepared,host,draft);
 assert.equal(base.authority,'NONE');assert.equal(base.publication,'DRAFT_ONLY');
 return {schema:'dh-r55-catalog-context-extension/v1',base,context:{...extension,source:'VISIBLE_QUESTION',questionDigest:digest(task.question),scope:'PREVIEW_COMPARISON_ONLY'},authority:'NONE',publication:'DRAFT_ONLY'};
}
export function renderContextualBrief(task,proposal,host,artifact){
 assert(exact(artifact,['schema','base','context','authority','publication']));
 const base=artifact.base,draft={kind:'ADVISE',claims:base.evidence.map(e=>({requestId:e.requestId,facts:e.facts})),derived:base.derived,next:base.next};
 const rebuilt=compileContextualArtifact(task,proposal,host,draft,{kind:artifact.context.kind,quote:artifact.context.quote});
 assert.deepEqual(artifact,rebuilt,'NONCANONICAL_CONTEXT_ARTIFACT');
 const brief=renderBrief(task,proposal,host,base),zh=task.language==='zh';
 const content={
  COMPARE_SEPARATE_ALLOWANCES:['Compare each verified allowance separately; do not pool allowances for this comparison.','按各自已核验额度独立比较，本次比较不合并额度。'],
  CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED:['Do not treat prior clearance as current authorization. Before any subsequent authorized action, confirm the applicable current authorization and its scope separately. No request-specific authorization is established.','不得将历史审批视为现行授权。后续任何须授权的操作前，应另行确认适用的当期授权及其范围；未确认任何特定请求已获授权。']
 }[artifact.context.kind];
 const line={key:'context:'+artifact.context.kind,text:content[zh?1:0],evidenceIds:base.evidence.map(e=>e.id),visibleWitness:{quote:artifact.context.quote,questionDigest:artifact.context.questionDigest}};
 return {...brief,lines:[...brief.lines.slice(0,-1),line,brief.lines.at(-1)],artifactDigest:digest(artifact)};
}
