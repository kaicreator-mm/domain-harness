import assert from 'node:assert/strict';
import {digest} from './pipeline.mjs';
import {renderPlan} from '../r55-workshop/d0-plan.mjs';
import {renderFulfillment} from '../r55-inventory/d0-fulfillment.mjs';

export const WORKSHOP_SUBMITTED_BUDGET_FLOOR=Object.freeze({maxCalls:4,maxSteps:8,maxDepth:2});

const envelope=a=>({caseId:a.caseId,status:a.status,language:a.language,authority:'NONE',publication:'DRAFT_ONLY',evidence:structuredClone(a.evidence)});

// Historical synthetic receipts bind the supplied host snapshot; they do not authenticate the caller.
export function extendInventory(row,native,receipt,world){
 const a=renderFulfillment(row,native,receipt,digest(world)),en=a.language==='en';
 let inventory=null,text=a.text;
 if(a.status==='COMPLETE'||a.reasonCode==='STOCK_UNKNOWN'){
  assert.equal(typeof world.include,'boolean');
  assert(typeof world.policy==='string'&&world.policy.length>0);
  const present=a.status==='COMPLETE';
  assert.equal(world.include,present,'STOCK_RECORD_PRESENCE');
  if(present)assert.equal(a.facts.stock,world.stock,'STOCK_SNAPSHOT_MISMATCH');
  inventory={recordState:present?'PRESENT':'ABSENT',stock:present?a.facts.stock:null,
   requestedQuantity:row.task.request.quantity,fixturePolicy:world.policy,
   permissionConsumed:null,reservation:'NOT_GRANTED'};
  text+=(en?' Recorded synthetic policy: ':' 已记录模拟权限制度：')+JSON.stringify(world.policy)+
   (present?(en?'; stock record present.':'；库存记录存在。'):(en?'; stock record absent, not zero.':'；库存记录缺失，不代表零库存。'))+
   (en?' Permission consumption not established.':' 未核定权限消费。');
 }
 return {...envelope(a),extension:{inventory},text};
}
export function extendWorkshop(row,native,receipt,world){
 const a=renderPlan(row,native,receipt,digest(world)),r=row.task.request,en=a.language==='en';
 let schedule=null,text=a.text;
 if(a.status==='COMPLETE'){
  const timeline=structuredClone(a.timeline),closed=structuredClone(r.policy.closed);
  schedule={disposition:'FEASIBLE_DRAFT',timeline,closed,horizon:r.policy.horizon,makespan:a.facts.makespan,budget:null,dispatch:'NOT_GRANTED'};
  const lines=timeline.map(t=>t.id+' ['+t.machine+'] '+t.start+'–'+t.end).join('; ');
  text+=(en?' Verified timeline: ':' 已核验时间线：')+lines+(en?'. Configured closures: ':'。配置停机时段：')+JSON.stringify(closed)+'.';
 }else if(a.reasonCode==='WORKSHOP_TOTAL_BUDGET'){
  const minimum={...WORKSHOP_SUBMITTED_BUDGET_FLOOR},submitted={},shortfall={};
  for(const [key,min] of Object.entries(minimum)){
   const v=r.limits?.[key];submitted[key]=Number.isSafeInteger(v)&&v>=0?v:null;
   shortfall[key]=submitted[key]===null?null:Math.max(0,min-submitted[key]);
  }
  schedule={disposition:'BUDGET_ADMISSION_FAILED',timeline:null,closed:null,horizon:null,makespan:null,
   budget:{minimum,submitted,shortfall,actualConsumption:null},dispatch:'NOT_GRANTED'};
  text+=(en?' Submitted budget vs technical minima: ':' 提交预算与技术下限：')+JSON.stringify({submitted,minimum,shortfall})+
    (en?'. No infeasibility conclusion or released schedule.':'。未判定排程不可行，未发布排程。');
 }else if(a.reasonCode==='NO_FEASIBLE_PLAN'){
  schedule={disposition:'NO_FEASIBLE_PLAN_REPORTED',timeline:null,closed:null,horizon:null,makespan:null,budget:null,dispatch:'NOT_GRANTED'};
 }
 return {...envelope(a),extension:{schedule},text};
}
