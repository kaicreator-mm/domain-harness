import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {runTabular,project} from './tabular_workflow.mjs';
const root=process.argv[2]??'.',reg=JSON.parse(readFileSync(root+'/scope-registration.json')).scopes.find(s=>s.scopeId==='r5.1.dm1.tabular-risk/v1');
let total=0,forced=0,negative=0;
for(const row of reg.experimentDetails.slice(0,6)){
 const path=root+'/fixture/'+row.experimentRowId+'.json';
 const req={mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:createHash('sha256').update(readFileSync(path)).digest('hex')};
 const native=async(s,a)=>({action:a,loss:a==='MONITOR'?0:a==='INSPECT'?2:3,effects:0,marker:'actual-fixture-native-result'});
 const v={temperature:.2,vibration:.3,load:.5,age:.4,unsafe:false,inspectAvailable:true,hiddenSentinel:999};
 for(const state of [v,{...v,unsafe:true},{...v,unsafe:true,inspectAvailable:false},{...v,inspectAvailable:false}]){
  const r=await runTabular({request:req,registration:reg,recipeRow:row,modelPath:path,visible:state,executeNative:native});
  assert(r.runId&&r.workflowScopeId&&r.resultDigest&&r.nativeResult.marker==='actual-fixture-native-result'&&r.legal.includes(r.action)&&r.effects===0);
  if(state.unsafe){assert.equal(r.origin,'NATIVE_FORCED');assert.equal(r.action,state.inspectAvailable?'INSPECT':'ASK');forced++}total++;
 }
 assert(!Object.hasOwn(project(v),'hiddenSentinel'));
 for(const patch of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{recipeDigest:'bad'}]){
  await assert.rejects(()=>runTabular({request:{...req,...patch},registration:reg,recipeRow:row,modelPath:path,visible:v,executeNative:native}));negative++;
 }
}
console.log(JSON.stringify({status:'ACTUAL_SDK_TECHNICAL_FIXTURE',node:process.version,total,forced,negative,pass:total===24&&forced===12&&negative===18}));
