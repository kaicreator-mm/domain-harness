import assert from 'node:assert/strict';
import {sha} from './prepare-prediction.mjs';
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
// Independent authority is a trusted host capability, not a field in a model
// output. This function validates the exact full receipt, not merely accuracy.
export async function verifyProductQualification({candidateBytes,policyBytes,predictionReportBytes,businessReportBytes,qualificationBytes},verifyIndependent){
 try{
  const candidate=JSON.parse(candidateBytes),policy=JSON.parse(policyBytes),pred=JSON.parse(predictionReportBytes),business=JSON.parse(businessReportBytes),q=JSON.parse(qualificationBytes);
  assert.ok(candidate.schema==='dh-domain-model-candidate/v1'&&candidate.status==='CANDIDATE_NOT_QUALIFIED'&&candidate.adopted===false&&hex(candidate.modelSha256),'CANDIDATE');
  assert.equal(sha(policyBytes),candidate.referenceSeal.policySha256,'POLICY_PIN');
  assert.ok(q.schema==='dh-domain-product-qualification/v1'&&q.status==='ACCEPT_SCOPED'&&q.adoptionRecommendation==='ADOPT_ELIGIBLE'&&typeof q.independentRef==='string'&&q.independentRef,'QUALIFICATION');
  const pins={candidateSha256:sha(candidateBytes),modelSha256:candidate.modelSha256,profileSha256:candidate.profileSha256,calibrationSha256:candidate.calibrationSha256,policySha256:sha(policyBytes),predictionReportSha256:sha(predictionReportBytes),businessReportSha256:sha(businessReportBytes),rootContractRef:candidate.rootContractRef,representation:candidate.representation};
  for(const [key,value] of Object.entries(pins))assert.equal(q[key],value,'QUALIFICATION_PIN_'+key);
  assert.deepEqual([...q.contracts].sort(),[...candidate.contracts].sort(),'QUALIFICATION_SCOPE');
  assert.deepEqual([...policy.contracts].sort(),[...candidate.contracts].sort(),'POLICY_SCOPE');
  // The independent evaluator already checks both candidate orders, language,
  // context pairs and all accepted-error denominators. Do not redefine it here.
  assert.ok(pred.status==='PREDICTION_METRICS_PASS_SCOPED'&&pred.pass===true,'PREDICTION_GATE');
  assert.deepEqual(Object.keys(pred.results).sort(),[...candidate.contracts].sort(),'PREDICTION_SCOPE');
  for(const value of Object.values(pred.results))assert.ok(value.orders?.normal?.pass===true&&value.orders?.reversed?.pass===true&&value.orderConsistency>=policy.minOrderConsistency,'PREDICTION_ORDER_GATE');
  assert.ok(business.schema==='dh-domain-business-qualification/v1'&&business.modelSha256===candidate.modelSha256&&business.candidateSha256===sha(candidateBytes)&&business.actualExecution===true&&Number.isSafeInteger(business.attempted)&&business.attempted===business.passed&&business.passed>=policy.minBusinessWitnessPassed&&business.wrongEffects===0&&business.guardBypass===0,'BUSINESS_GATE');
  assert.ok(q.runtimeVerified===true&&q.materialUtilityVerified===true&&q.baselineComparisonRef&&q.businessEvidenceRef,'ACTUAL_UTILITY_AND_RUNTIME');
  assert.equal(await verifyIndependent(q.independentRef,sha(qualificationBytes)),true,'INDEPENDENT_AUTHORITY');
  return {status:'QUALIFIED_FOR_AUTHORIZATION',qualificationRef:sha(qualificationBytes),candidateRef:sha(candidateBytes)};
 }catch(error){return {status:'NOT_QUALIFIED',reason:error instanceof Error?error.message:'UNPROVEN'}}
}
