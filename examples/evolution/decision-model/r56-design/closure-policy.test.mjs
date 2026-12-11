import assert from 'node:assert/strict';
import fs from 'node:fs';
import {createHash} from 'node:crypto';
import {planStage,domainDisposition,rotateFocus} from './closure-policy.mjs';
const root=new URL('../../../../',import.meta.url);
const read=p=>fs.readFileSync(new URL(p,root));
const c=JSON.parse(read('docs/product/DomainHarness_v0.11.10_TASK_DAG_R5_6_DM2_REVIEW.json'));
const old=JSON.parse(read('docs/product/DomainHarness_v0.11.10_TASK_DAG.json'));
for(const [p,expected] of Object.entries(c.sourcePins)){const b=read(p);assert.equal(createHash('sha1').update('blob '+b.length+'\0').update(b).digest('hex'),expected);}
assert.equal(old.status,'ACTIVE_R5_5');assert.equal(c.ads.active,false);assert.equal(c.transition.canonicalChangesUntilFreeze,false);
assert.equal(old.nodes.length,68);assert.equal(old.nodes.reduce((a,n)=>a+n.depends.length,0),114);assert.equal(old.nodes.filter(x=>x.status.startsWith('COMPLETE')).length,44);
assert.deepEqual([...c.schedule.domainOrder].sort(),old.r5_5DM2.policy.domains.map(x=>x.id).sort());
assert.equal(c.product.totalCases,old.r5_5DM2.policy.panelBudget.totalTargetCases);assert.equal(c.product.totalFamilies,30000);
const m={active:true,domainOrder:c.schedule.domainOrder,focus:'catalog',domain:'catalog',operation:'MODEL',gpuActive:0,prepActive:0,blockedOperation:false,deniedOperationOverlap:false,independentAccess:false,scopeReady:true,methodBound:true,exactAdmission:true,hardFailure:false,budgetAuthorized:true,spent:10,requested:5,cap:15,residualAdmitted:true,fit:true,trainableGap:true};
const d={hardFailure:false,blocked:false,completePairs:true,methodReceipt:true,independentDisposition:true,exactScope:true,actualD0:true,actualMatched:true,actualToolWitnessRequired:true,actualToolWitness:true,fit:true,actualUpdates:true,exactReload:true,outcome:'POSITIVE',meaningfulGain:true,retentionPass:true};
const rot={active:true,gpuActive:0,nextScopeReady:true,authorizedSchedule:true,priorDisposition:'BLOCKED',independentScope:true,deniedOperationOverlap:false,explicitBlockedDisposition:true,returnCondition:true,priorCostsRetained:true};
const cases=[
 [planStage,m,'MODEL_STAGE_CANDIDATE_ONLY'],[planStage,{...m,fit:undefined},'HOLD'],[planStage,{...m,active:false},'HOLD'],[planStage,{...m,gpuActive:1},'HOLD'],[planStage,{...m,gpuActive:2},'HOLD'],[planStage,{...m,prepActive:2},'HOLD'],[planStage,{...m,blockedOperation:true},'HOLD'],[planStage,{...m,deniedOperationOverlap:true},'HOLD'],[planStage,{...m,independentAccess:true},'HOLD'],[planStage,{...m,methodBound:false},'HOLD'],[planStage,{...m,spent:11},'HOLD'],[planStage,{...m,budgetAuthorized:false},'HOLD'],[planStage,{...m,trainableGap:false},'HOLD'],[planStage,{...m,residualAdmitted:false},'HOLD'],[planStage,{...m,hardFailure:true},'HOLD'],[planStage,{...m,domain:'inventory-fulfillment'},'HOLD'],
 [planStage,{...m,operation:'PREP',domain:'inventory-fulfillment',sourceReady:true,gpuActive:1,blockedOperation:true},'PREP_CANDIDATE'],[planStage,{...m,operation:'PREP',domain:'repair-quote',sourceReady:true},'HOLD'],[planStage,{...m,operation:'PREP',domain:'inventory-fulfillment',sourceReady:true,independentAccess:true},'HOLD'],
 [domainDisposition,d,'RESEARCH_COMPLETE_SCOPED'],[domainDisposition,{...d,fit:undefined},'HOLD'],[domainDisposition,{...d,actualToolWitnessRequired:undefined},'HOLD'],[domainDisposition,{...d,fit:false},'HOLD'],[domainDisposition,{...d,fit:false,noFitReasonBound:true},'RESEARCH_COMPLETE_SCOPED'],[domainDisposition,{...d,blocked:true},'HOLD'],[domainDisposition,{...d,completePairs:false},'HOLD'],[domainDisposition,{...d,actualToolWitness:false},'HOLD'],[domainDisposition,{...d,exactReload:false},'HOLD'],[domainDisposition,{...d,independentDisposition:false},'HOLD'],[domainDisposition,{...d,outcome:'NEGATIVE',meaningfulGain:false},'NEGATIVE_COMPLETE_SCOPED'],[domainDisposition,{...d,outcome:'D0_SUFFICIENT',fit:false},'NO_MODEL_D0_SUFFICIENT'],[domainDisposition,{...d,retentionPass:false},'HOLD'],
 [rotateFocus,rot,'SCOPED_ROTATION_CANDIDATE_KEEP_PRIOR_HOLD'],[rotateFocus,{...rot,authorizedSchedule:false},'HOLD'],[rotateFocus,{...rot,deniedOperationOverlap:true},'HOLD'],[rotateFocus,{...rot,returnCondition:false},'HOLD'],[rotateFocus,{...rot,priorDisposition:'NEGATIVE_COMPLETE_SCOPED',methodReceipt:true},'NEXT_FOCUS_CANDIDATE'],[rotateFocus,{...rot,priorDisposition:'BUDGET_INCOMPLETE'},'HOLD']
];
for(const [f,input,want] of cases){const x=f(input);assert.equal(x.status,want);assert.equal(x.dispatch,false);assert.equal(x.qualification,false);}
console.log(JSON.stringify({status:'R56_DESIGN_FIXTURES_PASS',fixtures:cases.length,sourcePins:4,domains:12,canonicalNodes:68,staticEdges:114,completed:44,active:false,dispatch:false}));
