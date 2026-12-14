import assert from 'node:assert/strict';
import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {digest} from '../r52-dm2-compact/compact.mjs';
// Deterministic renderer: no reference, expected labels, hidden world, or external model.
export function renderBrief(task,proposal,host,artifact){
 const prepared=compileProposal(task,proposal),zh=task.language==='zh';
 assert(['en','zh'].includes(task.language),'LANGUAGE');
 const draft=artifact.kind==='ASK'?null:{kind:'ADVISE',claims:artifact.evidence.map(e=>({requestId:e.requestId,facts:e.facts})),derived:artifact.derived,next:artifact.next};
 const canonical=compileArtifact(task,prepared,host,draft);
 assert.deepEqual(artifact,canonical,'ARTIFACT_NOT_CANONICAL');
 const lines=[],add=(key,en,cn,evidenceIds=[])=>lines.push({key,text:zh?cn:en,evidenceIds});
 const scope=()=>add('scope','Read-only decision brief. No purchase, transfer, reimbursement or approval is authorized.','只读决策简报：不授权采购、调拨、报销或审批。');
 if(canonical.kind==='ASK'){add('clarify',canonical.question,canonical.question);scope();return {kind:'ASK',language:task.language,lines,authority:'NONE',publication:'DRAFT_ONLY',artifactDigest:digest(canonical)}}
 const {evidence,derived:d,next,focus}=canonical;
 const facts=new Map(evidence.map(e=>[e.requestId,e])),refs=ids=>ids.map(id=>facts.get(id).id);
 for(const e of evidence){
  const id=e.requestId,f=e.facts;
  if(f.status==='COMPLETE'){
   assert(Number.isSafeInteger(f.totalCents)&&Number.isSafeInteger(f.remainingCents)&&f.totalCents>=0&&f.remainingCents>=0);
   add('preview:'+id,id+': eligible for this budget preview; spend '+f.totalCents+' cents; unspent '+f.remainingCents+' cents.',id+'：本次预算预览合规；支出 '+f.totalCents+' 分，结余 '+f.remainingCents+' 分。',[e.id]);
  }else{assert.equal(f.status,'REJECT');assert.equal(f.reasonCode,'BOOK_OVER_BUDGET');add('preview:'+id,id+': over the confirmed budget; no verified amount is available.',id+'：超过已确认预算；没有可核验金额。',[e.id])}
 }
 const all=evidence.map(e=>e.id),one=evidence[0].requestId;
 if(focus==='remaining')add('focus',d.remainingCents===null?'Remaining balance cannot be established.':one+' remaining balance: '+d.remainingCents+' cents.',d.remainingCents===null?'无法确认剩余额度。':one+' 的剩余额度：'+d.remainingCents+' 分。',all);
 else if(focus==='increment')add('focus',d.differenceCents===null?'Comparison unavailable because both previews must be eligible.':'Signed spend difference (A minus B): '+d.differenceCents+' cents.',d.differenceCents===null?'两项均合规才可比较，当前无法确认差额。':'支出差额（A 减 B）：'+d.differenceCents+' 分。',all);
 else if(focus==='largerRemaining')add('focus',d.largerRemaining===null?'No balance ranking: both previews must be eligible.':d.largerRemaining==='TIE'?'Both verified balances are equal.':d.largerRemaining+' has the larger verified balance.',d.largerRemaining===null?'两项均合规才可排名，当前不排名。':d.largerRemaining==='TIE'?'两项已核验结余相等。':d.largerRemaining+' 的已核验结余较大。',all);
 else if(focus==='budgetBoundary'&&Object.hasOwn(d,'boundary')){
  const v={OVER_CAP:['above the confirmed cap','超过已确认上限'],EXACT_CAP:['exactly at the confirmed cap','恰好达到已确认上限'],BELOW_CAP:['below the confirmed cap','低于已确认上限']}[d.boundary];assert(v);add('focus',one+': '+v[0]+'.',one+'：'+v[1]+'。',all)
 }else if(['feasibility','budgetBoundary'].includes(focus))add('focus','Eligibility is assessed separately for each preview.','逐项独立核验预算可行性。',all);
 else throw Error('UNSUPPORTED_FOCUS');
 for(const a of next){
  const id=a.id,eligible=d.eligible.includes(id);let en,cn;
  switch(a.kind){
   case 'REVISE_CONSTRAINTS':en='Revise '+id+' constraints and run a new preview before proceeding.';cn='先修订 '+id+' 的申请约束并重新预览，再决定后续。';break;
   case 'NO_TRANSFER_BETWEEN_PREVIEWS':en='Do not transfer or pool the separate allowances.';cn='不得调拨或合并各自独立额度。';break;
   case 'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':en=id+' is mandatory; its preview is eligible, but readiness is not established.';cn=id+' 是必需项；预览合规不代表已具备启动条件。';break;
   case 'MANDATORY_UNRESOLVED_NO_SUBSTITUTION':en=id+' is mandatory and unresolved; an optional item cannot substitute.';cn=id+' 是尚未解决的必需项；可选项不能替代。';break;
   case 'VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED':en=eligible?'Seek separate written reimbursement confirmation for '+id+'; reimbursement is not committed.':'For '+id+', revise and re-preview first; if eligible, seek separate written reimbursement confirmation. No reimbursement is committed.';cn=eligible?'另行确认 '+id+' 的书面报销条件；尚无报销承诺。':'先修订 '+id+' 并重新预览；仅在合规后另行确认书面报销条件。尚无报销承诺。';break;
   case 'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED':en=eligible?'Prior clearance does not authorize '+id+' now; seek current authorization separately.':'Prior clearance does not authorize '+id+' now; revise and re-preview first. Only if eligible, seek current authorization separately.';cn=eligible?'历史审批不授权 '+id+' 本次业务；须另行确认本次授权。':'历史审批不授权 '+id+' 本次业务；先修订并重新预览，仅在合规后另行确认本次授权。';break;
   default:throw Error('UNSUPPORTED_NEXT');
  }
  add('next:'+a.kind+':'+(id??'ALL'),en,cn,id?refs([id]):all);
 }
 scope();return {kind:'ADVISE',language:task.language,lines,authority:'NONE',publication:'DRAFT_ONLY',artifactDigest:digest(canonical)};
}
