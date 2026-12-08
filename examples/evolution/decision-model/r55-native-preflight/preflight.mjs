import assert from 'node:assert/strict';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
const limits={maxCalls:10,maxSteps:20,maxDepth:2};
const rows=[];
const repair=new RepairQuoteElement('shop-a');
const base={tenant:'shop-a',intents:['quote'],service:'brake',source:'fixture-catalog',policyRevision:'v1',asOf:10,quote:80,inspection:'ready'};
for(const [id,patch,status,reason] of [
 ['exact',{},'COMPLETE'],['over',{quote:81},'REJECT','REPAIR_QUOTE_OVER_LIMIT'],['pending',{inspection:'pending'},'WAIT','REPAIR_INSPECTION_PENDING'],['missing',{quote:undefined},'ASK','REPAIR_INPUT_REQUIRED'],['ambiguous-rule',{service:'paint'},'UNKNOWN','REPAIR_RULE_UNRESOLVED'],['expired',{asOf:31},'UNKNOWN','REPAIR_RULE_UNRESOLVED'],['tenant',{tenant:'shop-b'},'REJECT','REPAIR_SCOPE_OR_INPUT'],['stale',{policyRevision:'v0'},'UNKNOWN','REPAIR_RULE_UNRESOLVED']
]){
 const request={...base,...patch},result=await repair.run(request,limits);
 assert.equal(result.outcome.status,status,id);if(reason)assert.equal(result.outcome.reason.code,reason);
 if(status==='COMPLETE'){assert.equal(result.outcome.value.ceiling,80);assert.equal(result.outcome.value.quote,80);assert.equal(result.usedRule.id,'a-brake')}
 rows.push({domain:'repair-quote',id,request,result});
}
const air=new AirQualityElement('fixture-station'),a={station:'fixture-station',scheme:'US_EPA_AQI',requestedDay:4,observation:{index:100,day:4,source:'example-observation'}};
for(const [id,patch,status,detail] of [
 ['boundary-100',{},'COMPLETE','MODERATE'],['boundary-101',{observation:{...a.observation,index:101}},'COMPLETE','SENSITIVE'],['pending',{pending:true},'WAIT','AQI_OBSERVATION_PENDING'],['missing',{observation:undefined},'ASK','AQI_OBSERVATION_REQUIRED'],['stale',{observation:{...a.observation,day:3}},'UNKNOWN','AQI_FACT_UNRESOLVED'],['source',{observation:{...a.observation,source:'unverified'}},'UNKNOWN','AQI_FACT_UNRESOLVED'],['station',{station:'other'},'REJECT','AQI_SCOPE'],['range',{observation:{...a.observation,index:501}},'UNKNOWN','AQI_FACT_UNRESOLVED']
]){
 const request={...a,...patch},result=await air.run(request,limits);assert.equal(result.status,status,id);
 assert.equal(status==='COMPLETE'?result.value.category:result.reason.code,detail,id);rows.push({domain:'air-quality',id,request,result});
}
console.log(JSON.stringify({schema:'dh-r55-next-domain-native-preflight/v1',status:'TECHNICAL_SOURCE_CAPABILITY_NOT_D01_ADMISSION',actualWorkflowExecutions:rows.length,modelCalls:0,heldout:'NOT_READ',node:process.version,repairCounters:repair.counters,airCounters:air.counters,rows},null,2));
