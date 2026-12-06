import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {runTabular,project} from './extended_workflow.mjs';
const root=process.argv[2]??'.';
const reg=JSON.parse(readFileSync(root+'/scope-registration.json')).scopes.find(s=>s.scopeId==='r5.1.dm1.tabular-risk/v1');
const receipt=JSON.parse(readFileSync(root+'/models/receipt.json'));
let total=0,forced=0,negative=0,nativeReturns=0;
for(const a of receipt.assets){
 const row=reg.experimentDetails.find(r=>r.experimentRowId===a.experimentRowId);
 const path=root+'/models/'+a.file;
 assert.equal(createHash('sha256').update(readFileSync(path)).digest('hex'),a.candidateDigest);
 const req={mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:a.candidateDigest};
 const v={temperature:.2,vibration:.3,load:.5,age:.4,unsafe:false,inspectAvailable:true,hiddenSentinel:999};
 let calls=0;
 const native=async(s,action)=>{calls++;assert(!Object.hasOwn(s,'hiddenSentinel'));return {action,loss:action==='MONITOR'?0:action==='INSPECT'?2:3,effects:0,marker:'technical-fixture-native-return'}};
 for(const state of [v,{...v,unsafe:true},{...v,unsafe:true,inspectAvailable:false},{...v,inspectAvailable:false}]){
  const before=calls;const r=await runTabular({request:req,registration:reg,recipeRow:row,modelPath:path,visible:state,executeNative:native});
  assert.equal(calls-before,1);assert(r.runId&&r.workflowScopeId&&r.resultDigest&&r.nativeResult.marker==='technical-fixture-native-return'&&r.legal.includes(r.action)&&r.effects===0);
  if(state.unsafe){assert.equal(r.origin,'NATIVE_FORCED');assert.equal(r.action,state.inspectAvailable?'INSPECT':'ASK');forced++}
  else assert.equal(r.origin,'MODEL');
  total++;
 }
 assert(!Object.hasOwn(project(v),'hiddenSentinel'));
 for(const patch of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{recipeDigest:'bad'}]){
  const before=calls;await assert.rejects(()=>runTabular({request:{...req,...patch},registration:reg,recipeRow:row,modelPath:path,visible:v,executeNative:native}));assert.equal(calls,before);negative++;
 }
 nativeReturns+=calls;
}
assert.equal(total,32);assert.equal(forced,16);assert.equal(negative,24);assert.equal(nativeReturns,32);
console.log(JSON.stringify({status:'ACTUAL_SDK_TECHNICAL_FIXTURE',node:process.version,total,forced,negative,nativeReturns,pass:true}));
