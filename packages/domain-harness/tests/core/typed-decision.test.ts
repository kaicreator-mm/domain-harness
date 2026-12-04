import assert from 'node:assert/strict';
import test from 'node:test';
import {setTimeout as sleep} from 'node:timers/promises';
import {StandardWorkflowSession,TypedDecisionElement} from '../../src/index.js';
import type {TypedDecisionAdapter,TypedDecisionRequest,TypedDecisionResult,WorkflowControlOptions} from '../../src/index.js';
const request:TypedDecisionRequest={decisionId:'preview',revision:'v1',goal:'preview',factsRef:'facts-v1',planRef:'plan-v1',assetRefs:['asset-v1'],context:{stock:3},candidates:[{id:'read',definition:'read only'},{id:'ask',definition:'clarify'}]};
const control:WorkflowControlOptions={current:()=>true,knowledge:{current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0},limits:{maxWork:200000,maxEvents:100,maxActiveScopes:8,maxActiveMs:2000,maxSettlementMs:500,maxNoProgress:5},executionFlow:{maxRecords:50}};
const session=(calls=3)=>new StandardWorkflowSession({maxCalls:calls,maxSteps:10,maxDepth:1},control);
const completion={goal:'preview decision',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE' as const,value:undefined})};
const adapter=(infer:TypedDecisionAdapter['infer'],timeoutMs=200):TypedDecisionAdapter=>({id:'fixture-adapter',revision:'1',limits:{requestBytes:4096,responseBytes:1024,timeoutMs},infer});
test('单次推理与隔离投影、候选接纳及执行记录',async()=>{
  let calls=0;
  const s=session();
  const m=new TypedDecisionElement(adapter(async p=>{
    calls++;
    assert.deepEqual(Object.keys(p).sort(),['candidates','context','decisionId','goal']);
    assert.equal(JSON.stringify(p).includes('asset-v1'),false);
    return {kind:'choice',candidateId:'read'};
  }));
  const result=await s.run(root=>m.decide(root,request,()=>true),completion);
  assert.equal(result.status,'COMPLETE',JSON.stringify(result));
  if(result.status==='COMPLETE')assert.equal(result.value.kind,'choice');
  assert.equal(calls,1);
  const flow=s.executionFlow();
  assert.equal(flow.status,'complete');
  assert.ok(flow.records.some(r=>r.kind==='decision'&&r.phase==='verification'));
});
test('合法弃权、非法候选、无分数合同和陈旧结果严格区分',async()=>{
  for(const v of [{kind:'abstain'},{kind:'choice',candidateId:'foreign'},{kind:'choice',candidateId:'read',score:1}] as const){
    const m=new TypedDecisionElement(adapter(async()=>v));
    const result=await session().run(root=>m.decide(root,request,()=>true),completion);
    assert.equal(result.status,v.kind==='abstain'?'COMPLETE':'UNKNOWN',JSON.stringify(result));
  }
  let current=true;
  const m=new TypedDecisionElement(adapter(async()=>{current=false;return {kind:'choice',candidateId:'read'};}));
  assert.equal((await session().run(root=>m.decide(root,request,()=>current),completion)).status,'UNKNOWN');
});
test('预算不足、陈旧输入和重复候选零推理，取消等待实际结算',async()=>{
  let calls=0;
  const m=new TypedDecisionElement(adapter(async()=>{calls++;return {kind:'choice',candidateId:'read'};}));
  assert.equal((await session(0).run(root=>m.decide(root,request,()=>true),completion)).status,'FAILED');
  assert.equal((await session().run(root=>m.decide(root,request,()=>false),completion)).status,'UNKNOWN');
  assert.equal((await session().run(root=>m.decide(root,{...request,candidates:[request.candidates[0]!,request.candidates[0]!]},()=>true),completion)).status,'FAILED');
  assert.equal(calls,0);
  let settled=false;
  const t=new TypedDecisionElement(adapter(async(_p,signal):Promise<TypedDecisionResult>=>{
    try{await sleep(1000,undefined,{signal});return {kind:'abstain'};}
    finally{await sleep(10);settled=true;}
  },20));
  const result=await session().run(root=>t.decide(root,request,()=>true),completion);
  assert.equal(result.status,'FAILED');assert.equal(settled,true,JSON.stringify(result));
});
