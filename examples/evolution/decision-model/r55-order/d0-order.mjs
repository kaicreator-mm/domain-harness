import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
// Scoped integer-amount control. Policy facts are supplied by the verified host.
export function renderOrder(row,native,receipt,worldDigest,policies){
 const r=row.task.request,lang=row.task.language;
 assert(['en','zh'].includes(lang)&&lang===row.language,'LANGUAGE');
 assert(typeof worldDigest==='string'&&/^[a-f0-9]{64}$/.test(worldDigest),'WORLD_DIGEST');
 assert(Array.isArray(r.amounts)&&r.amounts.every(x=>Number.isSafeInteger(x)&&x>=0),'AMOUNTS');
 const total=r.amounts.reduce((a,b)=>a+b,0);assert(Number.isSafeInteger(total),'TOTAL');
 const policy=Object.hasOwn(policies,r.policy)?policies[r.policy]:null;
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',
 evidence:{requestDigest:digest(r),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;assert(policy&&Number.isSafeInteger(policy.minimumTotal)&&v.policyId===policy.id&&v.total===total&&total>=policy.minimumTotal,'POLICY_TOTAL');
  const hypothetical=r.policy==='strict',facts={policyId:v.policyId,total:v.total,hypothetical,approval:'NOT_GRANTED'};
  assert.deepEqual(receipt,{...base,facts},'RECEIPT_BINDING');
  return {...base,language:lang,action:'REPORT_THRESHOLD_MET_ONLY',policyMode:hypothetical?'HYPOTHETICAL':'CURRENT_FIXTURE',facts,minimumTotal:policy.minimumTotal,
   text:lang==='en'?(hypothetical?'Hypothetical rule: ':'Current fixture rule: ')+v.policyId+'. Total '+total+' meets minimum '+policy.minimumTotal+'. No order approval.':(hypothetical?'假设规则：':'当前模拟规则：')+v.policyId+'。合计 '+total+' 达到最低金额 '+policy.minimumTotal+'。未批准订单。'};
 }
 assert(!Object.hasOwn(native,'value'),'NONCOMPLETE_VALUE');
 const code=native.reason?.code;
 assert.deepEqual(receipt,{...base,reasonCode:code},'RECEIPT_BINDING');
 if(code==='ORDER_POLICY_THRESHOLD'){
  assert(native.status==='REJECT'&&policy&&Number.isSafeInteger(policy.minimumTotal)&&total<policy.minimumTotal,'THRESHOLD');
  const hypothetical=r.policy==='strict';
  return {...base,language:lang,reasonCode:code,action:'REVIEW_MINIMUM',policyMode:hypothetical?'HYPOTHETICAL':'CURRENT_FIXTURE',
   text:lang==='en'?(hypothetical?'Hypothetical rule: ':'Current fixture rule: ')+'Total below minimum; no order approval.':(hypothetical?'假设规则：':'当前模拟规则：')+'合计未达到最低金额，未批准订单。'};
 }
 assert(code==='ORDER_POLICY_UNKNOWN'&&native.status==='UNKNOWN'&&!policy,'UNRESOLVED_POLICY');
 return {...base,language:lang,reasonCode:code,action:'VERIFY_POLICY',policyMode:'UNRESOLVED',
 text:lang==='en'?'Verify applicable policy before assessing eligibility. No approval.':'先核实适用规则，再评价订单资格。未授予批准。'};
}
