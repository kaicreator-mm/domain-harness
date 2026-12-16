import assert from 'node:assert/strict';
import {WorkflowElement,StandardWorkflowSession,readJson,routeWorkflowOutcome} from '@kaicreator/domain-harness';
import {lookupComponent} from './lookup.mjs';
const ok=value=>({status:'COMPLETE',value});
const stop=(status,code)=>({status,reason:{code,message:code}});
// Domain code owns validation and exact price arithmetic; no model needed.
export class QuoteWorkflow extends WorkflowElement {
 async run(input){
  const parsed=readJson(input);
  if(parsed.kind!=='SUCCEEDED')return stop('REJECT','INVALID_JSON');
  const v=parsed.value;
  if(!v||!Number.isSafeInteger(v.units)||v.units<1||v.units>100)return stop('REJECT','INVALID_UNITS');
  const price=1250; // Trusted fixture price, integer minor units; real app reads authoritative catalog.
  return new StandardWorkflowSession({maxCalls:4,maxSteps:8,maxDepth:0},{current:()=>true,knowledge:{current:()=>({epoch:1,context:{scope:"root",revisions:new Map()}}),equal:Object.is,maxItems:0},limits:{maxWork:1000000,maxEvents:40,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:40}}).run(root=>root.invokeOutcome(()=>ok({units:v.units,totalMinor:v.units*price})),{goal:'exact quote preview',requiredKnowledge:[],terminalReads:0,validate:x=>x.totalMinor===x.units*price?ok(undefined):stop('REJECT','QUOTE_VERIFY')});
 }
}
export async function verifySdkOnly(){
 for(const name of ['WorkflowElement','StandardWorkflowSession','readJson','routeWorkflowOutcome'])assert.equal(lookupComponent('@kaicreator/domain-harness',name).status,'FOUND');
 const wf=new QuoteWorkflow(),good=await wf.run('{"units":3}'),bad=await wf.run('{"units":0}'),broken=await wf.run('bad-json');
 assert.deepEqual(good,ok({units:3,totalMinor:3750}));assert.equal(bad.status,'REJECT');assert.equal(broken.status,'REJECT');
 const result=await routeWorkflowOutcome(good,{COMPLETE:r=>r.value,REJECT:()=>null,UNKNOWN:()=>null,FAILED:()=>null,ASK:()=>null,WAIT:()=>null});
 assert.equal(result.totalMinor,3750);
 return {status:'SDK_ONLY_APP_PASS',totalMinor:3750,negativeCases:2};
}
