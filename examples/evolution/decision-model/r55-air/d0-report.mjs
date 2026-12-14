import assert from 'node:assert/strict';
import {digest,normalize} from '../r55-domain-pipeline/pipeline.mjs';
const messages={
 AQI_SCOPE:['REJECT','CORRECT_SCOPE','Correct station or classification scheme.','纠正站点或分类标准。'],
 AQI_INPUT_REQUIRED:['ASK','CLARIFY_INPUT','Confirm the scheme and requested observation day.','确认分类标准及请求的观测日期。'],
 AQI_INVALID_DAY:['REJECT','CORRECT_DAY','Provide a valid logical day.','提供有效逻辑日期。'],
 AQI_OBSERVATION_PENDING:['WAIT','WAIT_OBSERVATION','Wait for the requested observation; no category is reported.','等待所请求的观测，不报告分类。'],
 AQI_OBSERVATION_REQUIRED:['ASK','REQUEST_OBSERVATION','Provide the observation index, day and source.','提供观测指数、日期和来源。'],
 AQI_INVALID_OBSERVATION:['REJECT','CORRECT_OBSERVATION','Correct the invalid observation.','纠正无效观测。'],
 AQI_FACT_UNRESOLVED:['UNKNOWN','VERIFY_OBSERVATION','Verify the observation day, source and supported index range.','核实观测日期、来源和支持的指数范围。'],
 AQI_QUERY_INCOMPLETE:['UNKNOWN','VERIFY_QUERY','Complete the bounded rule lookup.','完成有界规则查询。'],
 AQI_BAND_UNRESOLVED:['UNKNOWN','RESOLVE_BAND','Verify the unique applicable category rule.','核实唯一适用分类规则。']
};
// Inputs must be caller-verified native evidence. Digest checks bind content, not authenticity.
export function renderReport(row,native,receipt){
 const lang=row.task.language;assert(['en','zh'].includes(lang),'LANGUAGE');
 assert.equal(row.language,lang,'LANGUAGE_BINDING');
 assert.deepEqual(receipt,normalize('air-quality',row,native),'RECEIPT_BINDING');
 assert.equal(receipt.evidence.resultDigest,digest(native));
 const base={caseId:row.id,status:receipt.status,language:lang,authority:'NONE',publication:'DRAFT_ONLY',evidence:{...receipt.evidence}};
 if(receipt.status==='COMPLETE'){
  const f=receipt.facts,r=row.task.request,v=native.value;
  assert(r.station===row.hostScope&&r.scheme==='US_EPA_AQI'&&r.pending!==true,'SCOPE');
  assert(Number.isSafeInteger(f.index)&&f.index>=0&&f.index<=500&&f.day===r.observation.day&&f.observationSource===r.observation.source,'OBSERVATION');
  assert(f.rule.category===f.category&&f.index>=f.rule.min&&f.index<=f.rule.max,'BAND');
  const source=v.evidence.source;assert(source&&typeof source.url==='string'&&typeof source.captured==='string','RULE_SOURCE');
  return {...base,action:'REPORT_OBSERVATION_ONLY',facts:f,ruleSource:source,text:lang==='en'?'Synthetic observation: station '+f.station+', logical day '+f.day+', index '+f.index+', category '+f.category+'; observation source '+f.observationSource+'.':'模拟观测：站点 '+f.station+'，逻辑日期 '+f.day+'，指数 '+f.index+'，分类 '+f.category+'；观测来源 '+f.observationSource+'。'};
 }
 const m=messages[receipt.reasonCode];assert(m&&m[0]===receipt.status,'REASON_STATUS');
 return {...base,reasonCode:receipt.reasonCode,action:m[1],text:m[lang==='en'?2:3]};
}
