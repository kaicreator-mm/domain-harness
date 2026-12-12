// E64: fixture-only raw response composition; does not grant NativeSession authority.
import assert from 'node:assert/strict';
import {digest,project} from '../r52-dm2-compact/compact.mjs';
import {makeBoundaryAdapter} from './raw-model-boundary.mjs';
import {runFixture} from './matched-eval.mjs';

export async function runBoundaryFixture(compiled,manifest,sendFixture,hostFixture,maxTokens=128){
 assert.equal(manifest.mode,'FIXTURE_ONLY','DISPATCH_NOT_AUTHORIZED');
 assert(typeof sendFixture==='function'&&typeof hostFixture==='function','FIXTURE_CALLBACK');
 const {case:row,input,caseDigest}=compiled;
 const pins=manifest.cases.filter(c=>c.id===row.id);
 assert(pins.length===1&&pins[0].digest===caseDigest&&digest(row)===caseDigest,'CASE_PIN');
 const expected=project(row.task);expected.requestIds=expected.requestIds.filter(id=>row.eligibleIds.includes(id));
 assert.deepEqual(input,expected,'PROJECTION_DRIFT');
 const stages=[],captures=[];
 const adapter=makeBoundaryAdapter(async(request,stage)=>{
  assert.equal(stage,stages.length===0?'PROPOSE':'DRAFT','STAGE_ORDER');
  assert(stages.length<2,'STAGE_BUDGET');
  const entry={stage,requestDigest:digest(request),status:'ATTEMPTED'};
  stages.push(entry);
  try{
   const response=await sendFixture(structuredClone(request),stage);
   entry.status='RESPONSE_RECEIVED';
   return response;
  }catch(e){entry.status='TRANSPORT_REJECTED';throw e}
 },maxTokens,c=>{
  assert.equal(stages.at(-1)?.stage,c.stage,'CAPTURE_STAGE');
  assert.equal(stages.at(-1).status,'RESPONSE_RECEIVED','CAPTURE_STATE');
  stages.at(-1).status=c.status;captures.push(structuredClone(c));
 });
 const result=await runFixture(compiled,manifest,'fixture',adapter,hostFixture);
 for(const entry of stages)if(entry.status==='RESPONSE_RECEIVED')entry.status='RESPONSE_REJECTED_BEFORE_CAPTURE';
 assert(stages.length<=result.cost.fixtureTurns,'TURN_ACCOUNTING');
 assert.equal(result.cost.actualModelCalls,0,'FIXTURE_ONLY');
 return {...result,transport:'INJECTED_FIXTURE_ONLY',stages,captures,referenceStatus:'NOT_ADMITTED',nativeSession:'NOT_RUN'};
}
