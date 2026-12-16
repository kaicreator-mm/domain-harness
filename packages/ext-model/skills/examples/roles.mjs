// Minimal trusted numeric backend fixture; proves role contracts, not model quality.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {SpecializedModelElement,SpecializedModelRole,createSimulationRole,createEvaluationRole} from '@kaicreator/dh-ext-model';
const artifact=Buffer.from('{"factor":2}'),runtime=Buffer.from('trusted-example-v1');
const sha=b=>createHash('sha256').update(b).digest('hex');
const identity={id:'example',revision:'1',architecture:'custom-fixture',schema:'number',scope:'example',recipe:'fixed-factor',artifactSha256:sha(artifact),runtimeSha256:sha(runtime)};
const model=new SpecializedModelElement({identity,artifact,runtime,limits:{requestBytes:2048,responseBytes:2048,timeoutMs:1000,artifactBytes:1024,runtimeBytes:1024,workUnits:8},load:bytes=>{
 const factor=JSON.parse(Buffer.from(bytes).toString()).factor;
 return {validateInput:x=>Number.isFinite(x),validateOutput:x=>Number.isFinite(x),infer:x=>({kind:'prediction',value:x*factor})};
}});
const contract={workUnits:1,interpret:x=>x,verify:x=>Number.isFinite(x)&&x>=0};
const roles=[new SpecializedModelRole('operator',model,contract),createSimulationRole(model,contract),createEvaluationRole(model,contract)];
const authorities=['advisory-result','hypothesis-not-observation','assessment-not-hard-guard'];
const current=()=>true,knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
for(const [i,role] of roles.entries()){
 const session=new StandardWorkflowSession({maxCalls:8,maxSteps:16,maxDepth:1},{current,knowledge,limits:{maxWork:1000000,maxEvents:40,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:40}});
 const r=await session.run(root=>role.run(root,{identity,factsRef:'actual-fixture-input',planRef:'explicit-fixture-guard',input:3},current),{goal:'role contract fixture',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})});
 assert.equal(r.status,'COMPLETE',JSON.stringify(r));assert.equal(r.value.value,6);assert.equal(r.value.authority,authorities[i]);
}
console.log('COMPONENT_ROLE_FIXTURE_PASS');
