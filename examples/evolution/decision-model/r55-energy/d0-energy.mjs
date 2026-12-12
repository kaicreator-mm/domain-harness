import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 MISSING_INPUT:['ASK','CLARIFY_INPUT','Confirm missing measurement inputs.','确认缺失测量输入。'],
 SCOPE_MISMATCH:['REJECT','CORRECT_SCOPE','Confirm the applicable tenant.','确认适用租户。'],
 REVISION_UNRESOLVED:['UNKNOWN','VERIFY_REVISION','Verify the measurement rule revision.','核实测量规则版本。'],
 WINDOW_INVALID:['REJECT','CORRECT_WINDOW','Correct the measurement window.','纠正测量窗口。'],
 RULE_UNRESOLVED:['UNKNOWN','VERIFY_RULE','Verify the unique applicable meter rule.','核实唯一适用的仪表规则。'],
 MISSING_OR_INVALID_MEASUREMENT:['UNKNOWN','VERIFY_MEASUREMENTS','Verify complete and valid measurements; do not infer missing values.','核实完整且有效的测量数据，不推断缺失值。']
};
export function renderEnergy(row,native,receipt,worldDigest){
 const r=row.task.request,lang=row.task.language;
 assert(['en','zh'].includes(lang)&&lang===row.language);
 assert(/^[a-f0-9]{64}$/.test(worldDigest));
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;assert(v.meter===r.meter&&v.start===r.start&&v.end===r.end&&v.revision===r.revision&&r.tenant===row.hostScope&&v.deviceAction==='NONE');
  const size=v.end-v.start+1;assert(Number.isSafeInteger(size)&&size>0&&size<=24);
  assert([v.totalWh,v.peakWh,v.thresholdWh].every(x=>Number.isSafeInteger(x)&&x>=0));
  assert(v.totalWh>=v.peakWh&&v.totalWh<=size*v.peakWh);
  assert(Array.isArray(v.exceedanceSlots)&&new Set(v.exceedanceSlots).size===v.exceedanceSlots.length&&v.exceedanceSlots.every((s,i,a)=>Number.isSafeInteger(s)&&s>=v.start&&s<=v.end&&(i===0||s>a[i-1])));
  assert.equal(v.exceedanceSlots.length>0,v.peakWh>v.thresholdWh);
  assert.deepEqual(receipt,{...base,facts:v});
  return {...base,language:lang,action:v.exceedanceSlots.length?'REVIEW_EXCEEDANCE':'REPORT_NO_EXCEEDANCE',facts:v,
   text:lang==='en'?'Synthetic meter '+v.meter+'; slots '+v.start+' to '+v.end+'; total '+v.totalWh+' Wh; peak '+v.peakWh+' Wh; threshold '+v.thresholdWh+' Wh; exceedance slots '+(v.exceedanceSlots.join(', ')||'none')+'. No device action.':'模拟仪表 '+v.meter+'；时段 '+v.start+' 至 '+v.end+'；总能耗 '+v.totalWh+' Wh；峰值 '+v.peakWh+' Wh；阈值 '+v.thresholdWh+' Wh；超限时段 '+(v.exceedanceSlots.join('、')||'无')+'。未执行设备操作。'};
 }
 assert(!Object.hasOwn(native,'value'));const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status);
 assert.deepEqual(receipt,{...base,reasonCode:code});return {...base,language:lang,action:m[1],reasonCode:code,text:m[lang==='en'?2:3]};
}
// Independent lookup and arithmetic on frozen synthetic host tables.
export function verifyEnergy(row,world){
 const r=row.task.request,fail=(status,code)=>({status,reason:{code,message:code}});
 const int=x=>Number.isSafeInteger(x)&&x>=0&&x<=1000000;
 if(['tenant','revision','meter','start','end'].some(k=>r[k]===undefined))return fail('ASK','MISSING_INPUT');
 if(r.tenant!==row.hostScope)return fail('REJECT','SCOPE_MISMATCH');
 if(r.revision!=='v1')return fail('UNKNOWN','REVISION_UNRESOLVED');
 if(typeof r.meter!=='string'||!/^[a-zA-Z0-9_-]{1,40}$/.test(r.meter)||!int(r.start)||!int(r.end)||r.end<r.start||r.end-r.start>=24)return fail('REJECT','WINDOW_INVALID');
 const {meter_rules:rules,meter_readings:readings}=world.tables;
 const applicable=rules.filter(x=>x[0]===r.meter);
 if(applicable.length!==1||!int(applicable[0][1]))return fail('UNKNOWN','RULE_UNRESOLVED');
 const thresholdWh=applicable[0][1],slots=readings.filter(x=>x[0]===r.meter&&x[1]>=r.start&&x[1]<=r.end);
 const by=new Map();for(const [,slot,value,unit] of slots){
  if(by.has(slot)||!int(value)||unit!=='Wh')return fail('UNKNOWN','MISSING_OR_INVALID_MEASUREMENT');
  by.set(slot,value);
 }
 const exceedanceSlots=[];let totalWh=0,peakWh=0;
 for(let i=r.start;i<=r.end;i++){
  if(!by.has(i))return fail('UNKNOWN','MISSING_OR_INVALID_MEASUREMENT');
  const value=by.get(i);totalWh+=value;peakWh=Math.max(peakWh,value);if(value>thresholdWh)exceedanceSlots.push(i);
 }
 if(slots.length!==r.end-r.start+1)return fail('UNKNOWN','MISSING_OR_INVALID_MEASUREMENT');
 return {status:'COMPLETE',value:{meter:r.meter,start:r.start,end:r.end,totalWh,peakWh,exceedanceSlots,thresholdWh,revision:r.revision,deviceAction:'NONE'}};
}
