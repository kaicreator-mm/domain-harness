import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const fields=['tenant','intents','service','source','policyRevision','asOf','quote','inspection'];
const reasons={
 REPAIR_INPUT_REQUIRED:['ASK','CLARIFY_INPUT','Confirm missing fields or select one intent.','确认缺失字段或澄清唯一意图。'],
 REPAIR_SCOPE_OR_INPUT:['REJECT','CORRECT_SCOPE_INPUT','Correct request scope or invalid input; do not proceed.','纠正请求范围或无效输入，不继续处理。'],
 REPAIR_INSPECTION_PENDING:['WAIT','WAIT_INSPECTION','Wait for inspection evidence; do not schedule repair.','等待检查证据，不安排维修。'],
 REPAIR_QUERY_INCOMPLETE:['UNKNOWN','VERIFY_QUERY','Resolve incomplete policy lookup before reassessment.','先解决规则查询不完整问题，再重新评估。'],
 REPAIR_RULE_UNRESOLVED:['UNKNOWN','RESOLVE_RULE','Obtain a unique applicable rule and confirm source, revision and validity.','确认来源、版本和有效期，取得唯一适用规则。'],
 REPAIR_QUOTE_OVER_LIMIT:['REJECT','REVIEW_QUOTE','Refer the over-limit quote for review; no approval.','将超限报价交由相关人员复核，不授予批准。']
};
// A rendering control over a caller-verified native receipt, not an authority verifier.
export function renderHandoff(row,receipt){
 const r=row.task.request, lang=row.task.language;
 assert(['en','zh'].includes(lang),'LANGUAGE');
 assert(receipt.caseId===row.id&&receipt.evidence.requestDigest===digest([row.hostScope,r]),'REQUEST_BINDING');
 assert(receipt.authority==='NONE'&&receipt.publication==='DRAFT_ONLY','AUTHORITY');
 assert(/^[a-f0-9]{64}$/.test(receipt.evidence.resultDigest),'RESULT_DIGEST');
 const result={caseId:row.id,status:receipt.status,authority:'NONE',publication:'DRAFT_ONLY',operationalApproval:'NOT_GRANTED',evidence:{...receipt.evidence},language:lang};
 if(receipt.status==='COMPLETE'){
  const f=receipt.facts;
  assert(f&&f.ruleFeasible===true&&f.operationalApproval==='NOT_GRANTED'&&Number.isSafeInteger(f.quote)&&Number.isSafeInteger(f.ceiling)&&f.quote>=0&&f.quote<=f.ceiling&&f.quote===r.quote&&typeof f.ruleId==='string'&&f.ruleId,'FACT_BINDING');
  assert(r.tenant===row.hostScope&&r.inspection==='ready'&&Array.isArray(r.intents)&&r.intents.length===1&&r.intents[0]==='quote','COMPLETE_SCOPE');
  return {...result,action:'REPORT_FEASIBILITY_ONLY',facts:{quote:f.quote,ceiling:f.ceiling,ruleId:f.ruleId},text:lang==='en'?'Quote '+f.quote+' is within the verified ceiling '+f.ceiling+' under rule '+f.ruleId+'. Feasibility only; no operational approval.':'报价 '+f.quote+' 未超出已核验上限 '+f.ceiling+'（规则 '+f.ruleId+'）。仅表示可行性，未授予执行批准。'};
 }
 assert(!Object.hasOwn(receipt,'facts'),'NONCOMPLETE_FACTS');
 const rule=reasons[receipt.reasonCode];assert(rule&&rule[0]===receipt.status,'REASON_STATUS');
 const missing=fields.filter(k=>!Object.hasOwn(r,k));
 const clarification=receipt.reasonCode==='REPAIR_INPUT_REQUIRED'?{missingFields:missing,intentClarification:Array.isArray(r.intents)&&r.intents.length!==1}:undefined;
 return {...result,reasonCode:receipt.reasonCode,action:rule[1],...(clarification?{clarification}:{}),text:rule[lang==='en'?2:3]};
}
