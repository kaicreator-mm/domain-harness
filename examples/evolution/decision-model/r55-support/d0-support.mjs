import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 MISSING_INPUT:['ASK','CLARIFY_INPUT','Confirm missing ticket inputs.','确认缺失工单输入。'],
 SCOPE_MISMATCH:['REJECT','CORRECT_SCOPE','Confirm the applicable tenant.','确认适用租户。'],
 REVISION_UNRESOLVED:['UNKNOWN','VERIFY_REVISION','Verify the policy revision.','核实政策版本。'],
 TICKET_INPUT_INVALID:['REJECT','CORRECT_INPUT','Correct invalid ticket inputs.','纠正无效工单输入。'],
 TICKET_UNRESOLVED:['UNKNOWN','VERIFY_TICKET','Verify the unique ticket and its time record.','核实唯一工单及其时间记录。'],
 POLICY_UNRESOLVED:['UNKNOWN','VERIFY_POLICY','Verify the knowledge article and service threshold.','核实知识条目及服务门槛。']
};
export function renderSupport(row,native,receipt,worldDigest){
 const r=row.task.request,lang=row.task.language;assert(['en','zh'].includes(lang)&&lang===row.language);
 assert(/^[a-f0-9]{64}$/.test(worldDigest));
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;assert(v.ticketId===r.ticketId&&v.revision===r.revision&&r.tenant===row.hostScope&&v.externalCommitment==='NONE');
  assert(['OPEN','WAITING','CLOSED'].includes(v.state)&&Number.isSafeInteger(v.elapsed)&&v.elapsed>=0&&Number.isSafeInteger(v.threshold)&&v.threshold>0);
  assert.equal(v.escalationCandidate,v.state==='OPEN'&&v.elapsed>=v.threshold);
  assert.deepEqual(receipt,{...base,facts:v});
  return {...base,language:lang,action:v.escalationCandidate?'REVIEW_ESCALATION_CANDIDATE':'REPORT_NO_ESCALATION_CANDIDATE',facts:v,
   text:lang==='en'?'Synthetic ticket '+v.ticketId+' ('+v.state+'): elapsed '+v.elapsed+', service threshold '+v.threshold+', knowledge article '+v.article+'. Escalation candidate: '+(v.escalationCandidate?'yes':'no')+'. No escalation executed or external commitment.':'模拟工单 '+v.ticketId+'（'+v.state+'）：已用时间 '+v.elapsed+'，服务门槛 '+v.threshold+'，知识条目 '+v.article+'。升级候选：'+(v.escalationCandidate?'是':'否')+'。未执行升级或对外承诺。'};
 }
 assert(!Object.hasOwn(native,'value'));const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status);
 assert.deepEqual(receipt,{...base,reasonCode:code});return {...base,language:lang,action:m[1],reasonCode:code,text:m[lang==='en'?2:3]};
}
// Host-side reference computation for frozen synthetic table structure.
export function verifySupport(row,world){
 const r=row.task.request,fail=(status,code)=>({status,reason:{code,message:code}});
 const id=x=>typeof x==='string'&&/^[a-zA-Z0-9_-]{1,40}$/.test(x);
 const int=(x,min=0)=>Number.isSafeInteger(x)&&x>=min&&x<=1000000;
 if(['tenant','revision','ticketId','now'].some(k=>r[k]===undefined))return fail('ASK','MISSING_INPUT');
 if(r.tenant!==row.hostScope)return fail('REJECT','SCOPE_MISMATCH');
 if(r.revision!=='v1')return fail('UNKNOWN','REVISION_UNRESOLVED');
 if(!id(r.ticketId)||!int(r.now))return fail('REJECT','TICKET_INPUT_INVALID');
 const {tickets,knowledge,sla}=world.tables;
 const ts=tickets.filter(x=>x[0]===r.ticketId);
 if(ts.length!==1||!['OPEN','WAITING','CLOSED'].includes(ts[0][1])||!int(ts[0][3])||ts[0][3]>r.now)return fail('UNKNOWN','TICKET_UNRESOLVED');
 const [ticketId,state,level,opened,topic]=ts[0];
 const ks=knowledge.filter(x=>x[0]===topic),ss=sla.filter(x=>x[0]===level);
 if(ks.length!==1||!id(ks[0][1])||ss.length!==1||!int(ss[0][1],1))return fail('UNKNOWN','POLICY_UNRESOLVED');
 const elapsed=r.now-opened,threshold=ss[0][1];
 return {status:'COMPLETE',value:{ticketId,state,level,article:ks[0][1],elapsed,threshold,escalationCandidate:state==='OPEN'&&elapsed>=threshold,revision:r.revision,externalCommitment:'NONE'}};
}
