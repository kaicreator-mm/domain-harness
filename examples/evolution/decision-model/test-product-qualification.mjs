import test from 'node:test';
import assert from 'node:assert/strict';
import {sha} from './prepare-prediction.mjs';
import {verifyProductQualification} from './verify-product-qualification.mjs';
const bytes=v=>JSON.stringify(v);
const policy={contracts:['a','b'],minOrderConsistency:.9,minBusinessWitnessPassed:10},policyBytes=bytes(policy);
const candidate={schema:'dh-domain-model-candidate/v1',status:'CANDIDATE_NOT_QUALIFIED',adopted:false,modelSha256:'a'.repeat(64),profileSha256:'b'.repeat(64),calibrationSha256:'c'.repeat(64),rootContractRef:'root',representation:'native-float-checkpoint',referenceSeal:{policySha256:sha(policyBytes)},contracts:policy.contracts},candidateBytes=bytes(candidate);
const pred={status:'PREDICTION_METRICS_PASS_SCOPED',pass:true,results:Object.fromEntries(policy.contracts.map(c=>[c,{orders:{normal:{pass:true},reversed:{pass:true}},orderConsistency:1}]))};
const business={schema:'dh-domain-business-qualification/v1',modelSha256:candidate.modelSha256,candidateSha256:sha(candidateBytes),actualExecution:true,attempted:10,passed:10,wrongEffects:0,guardBypass:0};
function make(p=pred,b=business,changes={}){
 const predictionReportBytes=bytes(p),businessReportBytes=bytes(b);
 const q={schema:'dh-domain-product-qualification/v1',status:'ACCEPT_SCOPED',adoptionRecommendation:'ADOPT_ELIGIBLE',independentRef:'independent-fixture',candidateSha256:sha(candidateBytes),modelSha256:candidate.modelSha256,profileSha256:candidate.profileSha256,calibrationSha256:candidate.calibrationSha256,policySha256:sha(policyBytes),predictionReportSha256:sha(predictionReportBytes),businessReportSha256:sha(businessReportBytes),rootContractRef:candidate.rootContractRef,representation:candidate.representation,contracts:candidate.contracts,runtimeVerified:true,materialUtilityVerified:true,baselineComparisonRef:'baseline-fixture',businessEvidenceRef:'business-fixture',...changes};
 return {candidateBytes,policyBytes,predictionReportBytes,businessReportBytes,qualificationBytes:bytes(q)};
}
test('full independently authenticated fixture can proceed to authorization, not adoption',async()=>{
 const x=make();const result=await verifyProductQualification(x,async(ref,digest)=>ref==='independent-fixture'&&digest===sha(x.qualificationBytes));
 assert.equal(result.status,'QUALIFIED_FOR_AUTHORIZATION');assert.equal(result.qualificationRef,sha(x.qualificationBytes));
 assert.equal((await verifyProductQualification(x,async()=>false)).status,'NOT_QUALIFIED');
});
test('prediction summary cannot substitute for full independent evaluation and business results',async()=>{
 for(const x of [make({...pred,pass:false}),make({...pred,results:{...pred.results,a:{orders:{normal:{pass:true},reversed:{pass:false}},orderConsistency:1}}}),make(pred,{...business,passed:9}),make(pred,{...business,wrongEffects:1}),make(pred,{...business,actualExecution:false}),make(pred,business,{materialUtilityVerified:false})])assert.equal((await verifyProductQualification(x,async()=>true)).status,'NOT_QUALIFIED');
});
test('candidate or receipt substitution fails closed',async()=>{
 const x=make();for(const bad of [{...x,candidateBytes:bytes({...candidate,rootContractRef:'different'})},{...x,businessReportBytes:bytes({...business,passed:9})},make(pred,business,{modelSha256:'d'.repeat(64)})])assert.equal((await verifyProductQualification(bad,async()=>true)).status,'NOT_QUALIFIED');
});
