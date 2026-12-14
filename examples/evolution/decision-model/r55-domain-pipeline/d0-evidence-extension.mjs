import assert from 'node:assert/strict';
import {digest} from './pipeline.mjs';
import {renderOrder} from '../r55-order/d0-order.mjs';
import {renderEnergy,verifyEnergy} from '../r55-energy/d0-energy.mjs';

// Sidecar evidence, not a mutation of the historical normalized outcome.
// Caller must supply verified host input and fixture policies.
export function extendOrder(row,native,receipt,world,policies){
 const a=renderOrder(row,native,receipt,digest(world),policies);
 const r=row.task.request,lang=a.language;
 const total=r.amounts.reduce((n,x)=>n+x,0);
 assert(Number.isSafeInteger(total));
 const policy=Object.hasOwn(policies,r.policy)?policies[r.policy]:null;
 const comparison={total,policyId:policy?.id??null,hypothetical:policy?r.policy==='strict':null,minimum:policy?.minimumTotal??null,meetsMinimum:policy?total>=policy.minimumTotal:null,shortfall:policy?Math.max(0,policy.minimumTotal-total):null,approval:'NOT_GRANTED'};
 const text=policy?(lang==='en'?(comparison.hypothetical?'Hypothetical':'Current fixture')+' rule '+policy.id+': total '+total+', minimum '+comparison.minimum+', shortfall '+comparison.shortfall+'. No approval.':(comparison.hypothetical?'假设':'当前模拟')+'规则 '+policy.id+'：总额 '+total+'，门槛 '+comparison.minimum+'，缺口 '+comparison.shortfall+'。未批准订单。'):(lang==='en'?'Known total '+total+'; applicable policy unresolved, eligibility not determined. No approval.':'已知总额 '+total+'；适用规则未决，不能判定是否达标。未批准订单。');
 return {caseId:a.caseId,status:a.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:a.evidence,extension:{comparison},text};
}
export function extendEnergy(row,native,receipt,world){
 assert.deepEqual(verifyEnergy(row,world),native,'HOST_REPLAY_MISMATCH');
 const a=renderEnergy(row,native,receipt,digest(world)),r=row.task.request,lang=a.language;
 let measurement=null,text=a.text;
 if(native.status==='COMPLETE'||native.reason?.code==='MISSING_OR_INVALID_MEASUREMENT'){
  const applicable=world.tables.meter_rules.filter(x=>x[0]===r.meter);assert.equal(applicable.length,1);
  const thresholdWh=applicable[0][1],by=new Map();
  for(const [,slot,value,unit] of world.tables.meter_readings.filter(x=>x[0]===r.meter&&x[1]>=r.start&&x[1]<=r.end)){
   if(!by.has(slot))by.set(slot,[]);by.get(slot).push({value,unit});
  }
  const missingSlots=[],duplicateSlots=[],invalidSlots=[],equalitySlots=[];
  for(let i=r.start;i<=r.end;i++){
   const xs=by.get(i)??[];
   if(!xs.length){missingSlots.push(i);continue}
   if(xs.length!==1)duplicateSlots.push(i);
   if(xs.some(x=>!Number.isSafeInteger(x.value)||x.value<0||x.value>1000000||x.unit!=='Wh'))invalidSlots.push(i);
   if(xs.length===1&&xs[0].unit==='Wh'&&xs[0].value===thresholdWh)equalitySlots.push(i);
  }
  const complete=missingSlots.length+duplicateSlots.length+invalidSlots.length===0;
  assert.equal(complete,a.status==='COMPLETE');
  measurement={meter:r.meter,start:r.start,end:r.end,unit:'Wh',thresholdWh,missingSlots,duplicateSlots,invalidSlots,equalitySlots:complete?equalitySlots:null,totalWh:complete?a.facts.totalWh:null,peakWh:complete?a.facts.peakWh:null,exceedanceSlots:complete?a.facts.exceedanceSlots:null,deviceAction:'NONE'};
  const list=xs=>xs.join(', ')||(lang==='en'?'none':'无');
  text=complete?a.text+(lang==='en'?' Equal-to-threshold slots: ':' 等于阈值的时段：')+list(equalitySlots)+(lang==='en'?'; equality is not exceedance.':'；相等不算超限。'):(lang==='en'?'Missing slots: '+list(missingSlots)+'; duplicate slots: '+list(duplicateSlots)+'; invalid slots: '+list(invalidSlots)+'. No complete aggregate or device action.':'缺测时段：'+list(missingSlots)+'；重复时段：'+list(duplicateSlots)+'；无效时段：'+list(invalidSlots)+'。不计算完整区间汇总，不执行设备操作。');
 }
 return {caseId:a.caseId,status:a.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:a.evidence,extension:{measurement},text};
}
