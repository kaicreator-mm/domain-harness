import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 MISSING_INPUT:['ASK','CLARIFY_INPUT','Confirm missing document inputs.','确认缺失文档输入。'],
 SCOPE_MISMATCH:['REJECT','CORRECT_SCOPE','Confirm the applicable tenant.','确认适用租户。'],
 REVISION_UNRESOLVED:['UNKNOWN','VERIFY_REVISION','Verify the document rule revision.','核实文档规则版本。'],
 DOCUMENT_INPUT_INVALID:['REJECT','CORRECT_INPUT','Correct invalid document inputs.','纠正无效文档输入。'],
 DOCUMENT_OR_RULE_UNRESOLVED:['UNKNOWN','VERIFY_DOCUMENT_RULE','Verify the document source and applicable rule.','核实文档来源及适用规则。'],
 FILE_UNAVAILABLE:['UNKNOWN','VERIFY_FILE','Verify the file availability.','核实文件可用性。'],
 FILE_INVALID:['UNKNOWN','VERIFY_FORMAT','Verify the document format.','核实文档格式。'],
 DOCUMENT_IDENTITY_MISMATCH:['UNKNOWN','VERIFY_IDENTITY','Verify the document identity and revision.','核实文档标识与版本。'],
 REQUIRED_FIELD_MISSING:['ASK','CLARIFY_FIELDS','Confirm the missing required fields.','确认缺失的必填字段。'],
 DOCUMENT_FIELD_INVALID:['REJECT','CORRECT_FIELDS','Correct invalid document fields.','纠正无效文档字段。']
};
export function renderDocument(row,native,receipt,worldDigest){
 const r=row.task.request,lang=row.task.language;assert(['en','zh'].includes(lang)&&lang===row.language);
 assert(/^[a-f0-9]{64}$/.test(worldDigest));
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;
  assert(v.documentId===r.documentId&&v.revision===r.revision&&r.tenant===row.hostScope&&v.certification==='NONE');
  assert(['RECORDED','PENDING'].includes(v.recordedApproval));
  assert(Array.isArray(v.missingAttachments)&&v.missingAttachments.length<=1&&v.missingAttachments.every(x=>typeof x==='string'));
  assert.equal(v.readyForReview,v.missingAttachments.length===0&&v.recordedApproval==='RECORDED');
  assert.deepEqual(receipt,{...base,facts:v});
  const action=v.readyForReview?'REPORT_READY_FOR_REVIEW':'REVIEW_OUTSTANDING_REQUIREMENTS';
  return {...base,language:lang,action,facts:v,text:lang==='en'?'Synthetic document '+v.documentId+'; missing attachments: '+(v.missingAttachments.join(', ')||'none')+'; recorded approval: '+v.recordedApproval+'; ready for review: '+(v.readyForReview?'yes':'no')+'. No certification.':'模拟文档 '+v.documentId+'；缺少附件：'+(v.missingAttachments.join('、')||'无')+'；记录的审批状态：'+v.recordedApproval+'；可提交复核：'+(v.readyForReview?'是':'否')+'。未授予认证。'};
 }
 assert(!Object.hasOwn(native,'value'));const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status);
 assert.deepEqual(receipt,{...base,reasonCode:code});return {...base,language:lang,action:m[1],reasonCode:code,text:m[lang==='en'?2:3]};
}
// Replay the frozen synthetic fixture's document identity, field and attachment checks.
export function verifyDocument(row,world){
 const r=row.task.request,fail=(status,code)=>({status,reason:{code,message:code}});
 const id=x=>typeof x==='string'&&/^[a-zA-Z0-9_-]{1,40}$/.test(x);
 if(['tenant','revision','documentId'].some(k=>r[k]===undefined))return fail('ASK','MISSING_INPUT');
 if(r.tenant!==row.hostScope)return fail('REJECT','SCOPE_MISMATCH');
 if(r.revision!=='v1')return fail('UNKNOWN','REVISION_UNRESOLVED');
 if(!id(r.documentId))return fail('REJECT','DOCUMENT_INPUT_INVALID');
 const records=world.tables.documents.filter(x=>x[0]===r.documentId),rules=world.tables.document_rules;
 if(records.length!==1||rules.length!==1||!id(rules[0][0])||!Object.hasOwn(world.files,records[0][1]))return fail('UNKNOWN','DOCUMENT_OR_RULE_UNRESOLVED');
 let d=world.files[records[0][1]];
 if(typeof d==='string'){try{d=JSON.parse(d)}catch{return fail('UNKNOWN','FILE_INVALID')}}
 if(!d||typeof d!=='object'||Array.isArray(d))return fail('UNKNOWN','FILE_INVALID');
 if(d.documentId!==r.documentId||d.revision!==r.revision)return fail('UNKNOWN','DOCUMENT_IDENTITY_MISMATCH');
 if(['owner','attachments','approval'].some(k=>d[k]===undefined))return fail('ASK','REQUIRED_FIELD_MISSING');
 if(!id(d.owner)||!Array.isArray(d.attachments)||!d.attachments.every(id)||!['RECORDED','PENDING'].includes(d.approval))return fail('REJECT','DOCUMENT_FIELD_INVALID');
 const missingAttachments=d.attachments.includes(rules[0][0])?[]:[rules[0][0]];
 return {status:'COMPLETE',value:{documentId:r.documentId,revision:r.revision,missingAttachments,recordedApproval:d.approval,readyForReview:missingAttachments.length===0&&d.approval==='RECORDED',certification:'NONE'}};
}
