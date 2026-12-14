import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const actions={
 WATER_INPUT_REQUIRED:['ASK','CLARIFY_INPUT','Confirm sample, rule revision and observation day.','确认样本、规则版本及观测日期。'],
 WATER_DAY_INVALID:['REJECT','CORRECT_DAY','Correct the invalid observation day.','纠正无效观测日期。'],
 WATER_SAMPLE_UNRESOLVED:['UNKNOWN','VERIFY_SAMPLE','Verify the unique sample observation within the requested network and day.','核实指定网络及日期内的唯一观测记录。'],
 WATER_RULE_UNRESOLVED:['UNKNOWN','VERIFY_RULE','Verify the applicable hardness rule and observation.','核实适用硬度规则与观测记录。'],
 WATER_INDEX_INCOMPLETE:['UNKNOWN','VERIFY_INDEX','Complete the bounded similarity and directed graph queries.','完成有界相似度与有向图查询。']
};
// worldDigest is supplied by the trusted host. No host-world contents enter the renderer.
export function renderReport(row,native,receipt,worldDigest){
 const lang=row.task.language,request=row.task.request;
 assert(['en','zh'].includes(lang)&&lang===row.language,'LANGUAGE');
 assert(typeof worldDigest==='string'&&/^[a-f0-9]{64}$/.test(worldDigest),'WORLD_DIGEST');
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',
  evidence:{requestDigest:digest(request),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;
  assert(v&&v.sample===request.sample&&v.category===v.rule?.category&&v.rule.source?.revision===request.revision,'SAMPLE_RULE_BINDING');
  assert(Number.isSafeInteger(request.day)&&request.day>=1&&v.rule.source.unit==='mg/L as CaCO3','OBSERVATION_CONTRACT');
  assert(Array.isArray(v.similar)&&v.similar.length<=1&&v.similar.every(x=>typeof x==='string'&&x!==v.sample),'SIMILAR_CONTRACT');
  assert(Array.isArray(v.downstream)&&v.downstream.every(x=>typeof x==='string'),'DOWNSTREAM_CONTRACT');
  const facts={sample:v.sample,category:v.category,rule:v.rule,similar:v.similar,downstream:v.downstream};
  assert.deepEqual(receipt,{...base,facts},'RECEIPT_BINDING');
  const list=a=>a.length?a.join(', '):(lang==='en'?'none returned':'未返回');
  return {...base,language:lang,action:'REPORT_CLASSIFICATION_AND_RELATIONS_ONLY',facts,
   relationSemantics:{similar:'FEATURE_SIMILARITY_ONLY',downstream:'DIRECTED_REACHABILITY_ONLY',safety:'NOT_ASSESSED'},
   text:lang==='en'?'Synthetic sample '+v.sample+', day '+request.day+': '+v.category+'. Similar sample: '+list(v.similar)+'. Directed downstream samples: '+list(v.downstream)+'. Drinking safety not assessed.':'模拟样本 '+v.sample+'，日期 '+request.day+'：'+v.category+'。相似样本：'+list(v.similar)+'。有向下游样本：'+list(v.downstream)+'。未评价饮用安全。'};
 }
 assert(!Object.hasOwn(native,'value'),'NONCOMPLETE_VALUE');
 const m=actions[native.reason?.code];assert(m&&m[0]===native.status,'REASON_STATUS');
 const n={...base,reasonCode:native.reason.code};assert.deepEqual(receipt,n,'RECEIPT_BINDING');
 return {...n,language:lang,action:m[1],text:m[lang==='en'?2:3]};
}
