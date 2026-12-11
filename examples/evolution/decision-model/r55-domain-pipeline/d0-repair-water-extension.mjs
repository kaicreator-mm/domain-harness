import assert from 'node:assert/strict';
import {digest} from './pipeline.mjs';
import {renderHandoff} from '../r55-repair/d0-handoff.mjs';
import {renderReport} from '../r55-water/d0-report.mjs';

// Historical repair receipts lack full usedRule/query evidence. Never infer
// a count of applicable rules or a rejected quote's ceiling from the status.
export function extendRepair(row,native,receipt){
 const a=renderHandoff(row,receipt),r=row.task.request,en=a.language==='en';
 assert.equal(native.status,a.status,'NATIVE_STATUS');
 let quoteEvidence=null,text=a.text;
 if(a.status==='COMPLETE'){
  const v=native.value;
  assert(v&&v.tenant===row.hostScope&&v.approved===true,'NATIVE_FEASIBILITY');
  for(const k of ['quote','ceiling','ruleId'])assert.equal(v[k],a.facts[k],'NATIVE_FACT_BINDING');
  quoteEvidence={submittedQuote:v.quote,verifiedCeiling:v.ceiling,ruleId:v.ruleId,
   remainingHeadroom:v.ceiling-v.quote,applicableRuleCount:null,
   evidenceLimit:'HISTORICAL_QUERY_WITNESS_NOT_RETAINED',operationalApproval:'NOT_GRANTED'};
 }else{
  assert.equal(native.reason?.code,a.reasonCode,'NATIVE_REASON');
  if(a.reasonCode==='REPAIR_QUOTE_OVER_LIMIT'){
   assert(Number.isSafeInteger(r.quote)&&r.quote>=0,'SUBMITTED_QUOTE');
   quoteEvidence={submittedQuote:r.quote,verifiedCeiling:null,ruleId:null,remainingHeadroom:null,
    applicableRuleCount:null,evidenceLimit:'HISTORICAL_REJECTION_OPERANDS_NOT_RETAINED',operationalApproval:'NOT_GRANTED'};
   text+=(en?' Submitted quote: ':' 提交报价：')+r.quote+(en?'. Exact ceiling not retained.':'。历史收据未保留确切上限。');
  }else if(a.reasonCode==='REPAIR_RULE_UNRESOLVED'||a.reasonCode==='REPAIR_QUERY_INCOMPLETE'){
   quoteEvidence={submittedQuote:null,verifiedCeiling:null,ruleId:null,remainingHeadroom:null,
    applicableRuleCount:null,evidenceLimit:'HISTORICAL_QUERY_WITNESS_NOT_RETAINED',operationalApproval:'NOT_GRANTED'};
  }
 }
 return {...a,text,extension:{quoteEvidence,resultDigestRecomputed:false}};
}

// Reconstruct evidence only from the digest-bound synthetic host snapshot,
// never from unrelated days or from the model-facing input alone.
export function extendWater(row,native,receipt,world){
 const a=renderReport(row,native,receipt,digest(world)),r=row.task.request,en=a.language==='en';
 let observation=null,text=a.text;
 if(a.status==='COMPLETE'){
  assert.equal(world.network,row.hostScope,'NETWORK');
  const dayRows=world.samples.filter(s=>s[3]===r.day);
  const matches=dayRows.filter(s=>s[0]===r.sample);
  assert.equal(matches.length,1,'SELECTED_OBSERVATION');
  const [id,h,t]=matches[0],rule=a.facts.rule;
  assert(Number.isSafeInteger(h)&&h>=rule.min&&(rule.max===null||h<=rule.max)&&Number.isFinite(t),'HARDNESS_BAND');
  const candidates=dayRows.filter(s=>Number.isSafeInteger(s[1])&&s[1]>=0);
  const others=candidates.filter(s=>s[0]!==id);
  const distance=s=>Math.hypot((s[1]-h)/10,s[2]-t);
  let nearest=null;
  if(a.facts.similar.length){
   const selected=others.filter(s=>s[0]===a.facts.similar[0]);
   assert.equal(selected.length,1,'NEAREST_OBSERVATION');
   const d=distance(selected[0]);
   assert(Number.isFinite(d)&&others.every(s=>distance(s)>=d-1e-12),'NEAREST_DISTANCE');
   nearest={sample:selected[0][0],distance:d,metric:'L2',hardnessScale:0.1,temperatureScale:1};
  }else assert.equal(others.length,0,'NEAREST_MISSING');
  const ids=new Set(candidates.map(s=>s[0]));
  const edges=world.edges.filter(([u,v])=>ids.has(u)&&ids.has(v));
  const paths=[];
  for(const [u,v] of edges)if(u===id&&v!==id){
   paths.push([id,v]);
   for(const [from,to] of edges)if(from===v&&to!==id&&to!==v)paths.push([id,v,to]);
  }
  const endpoints=[...new Set(paths.map(p=>p.at(-1)))].sort();
  assert.deepEqual(endpoints,[...new Set(a.facts.downstream)].sort(),'DIRECTED_ENDPOINTS');
  const witnesses=a.facts.downstream.map(target=>{
   const alternatives=paths.filter(p=>p.at(-1)===target).sort((x,y)=>x.length-y.length||JSON.stringify(x).localeCompare(JSON.stringify(y)));
   assert(alternatives.length>0,'DIRECTED_WITNESS');
   return {target,path:alternatives[0]};
  });
  observation={sample:id,day:r.day,hardness:h,temperature:t,unit:rule.source.unit,
   inclusiveBand:{min:rule.min,max:rule.max},nearest,directedWitnesses:witnesses,
   evidenceOrigin:'RECONSTRUCTED_FROM_BOUND_SYNTHETIC_SNAPSHOT',nativePathIdentity:'NOT_RETAINED',drinkingSafety:'NOT_ASSESSED'};
  text+=(en?' Bound observation hardness: ':' 绑定观测硬度：')+h+' '+rule.source.unit+
   (nearest?(en?'; scaled L2 distance: ':'；缩放 L2 距离：')+nearest.distance:'')+
   (en?'; directed path witnesses: ':'；有向路径见证：')+JSON.stringify(witnesses.map(w=>w.path))+
   (en?'. Reconstructed from the bound synthetic snapshot; original native path identity not retained.':'。路径见证由绑定的模拟快照重建，未保留原生路径身份。');
 }
 return {...a,text,extension:{observation}};
}
