import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {sha} from '../prepare-prediction.mjs';
import {verifySemanticScopeQualification} from './verify-semantic-scope-qualification.mjs';
const read=p=>readFileSync(new URL(p,import.meta.url));
const registry=JSON.parse(read('./semantic-scope-registration.json'));
const old=JSON.parse(read('./a01-structured-db-shadow-receipt.json'));
const byte=v=>JSON.stringify(v);
let positiveContractControls=0,denials=0,historicalHolds=0;
for(const row of registry.scopeRows){
 const policyBytes=read('./'+row.scopedPolicyPath.split('/').at(-1));
 const policy=JSON.parse(policyBytes);
 assert.equal(sha(policyBytes),row.scopedPolicySha256);
 const pin={scopeId:row.scopeId,contractDigest:row.contractDigest,projectionSchemaAdapterDigest:'a'.repeat(64),routeManifestDigest:'b'.repeat(64),runtimeRepresentationDigest:'c'.repeat(64)};
 const candidate={schema:'dh-domain-model-candidate/v1',status:'CANDIDATE_NOT_QUALIFIED',adopted:false,modelSha256:'d'.repeat(64),profileSha256:'e'.repeat(64),calibrationSha256:'f'.repeat(64),rootContractRef:'contract-control-only',representation:'fixture',projectionRevision:row.contract.projectionRevision,referenceSeal:{policySha256:sha(policyBytes),manifestSha256:'1'.repeat(64)},contracts:[row.originalContract],r59Scope:pin};
 const scope={...pin,referenceSealDigest:candidate.referenceSeal.manifestSha256};
 const pred={status:'PREDICTION_METRICS_PASS_SCOPED',pass:true,results:{[row.originalContract]:{orders:{normal:{pass:true},reversed:{pass:true}},orderConsistency:1}}};
 const business={schema:'dh-domain-business-qualification/v1',modelSha256:candidate.modelSha256,candidateSha256:sha(byte(candidate)),actualExecution:true,attempted:5,passed:5,wrongEffects:0,guardBypass:0,r59Scope:scope,witnesses:row.contract.requiredShadowIds.map((id,i)=>({id,status:'PASS',actualExecution:true,wrongEffects:0,guardBypass:0,receiptSha256:String(i+2).repeat(64)}))};
 const make=(cand=candidate,biz=business,pr=pred,pol=policyBytes)=>{
  const candidateBytes=byte(cand),businessReportBytes=byte(biz),predictionReportBytes=byte(pr);
  const q={schema:'dh-domain-product-qualification/v1',status:'ACCEPT_SCOPED',adoptionRecommendation:'ADOPT_ELIGIBLE',independentRef:'SYNTHETIC_CONTRACT_CONTROL_ONLY',candidateSha256:sha(candidateBytes),modelSha256:cand.modelSha256,profileSha256:cand.profileSha256,calibrationSha256:cand.calibrationSha256,policySha256:sha(pol),predictionReportSha256:sha(predictionReportBytes),businessReportSha256:sha(businessReportBytes),rootContractRef:cand.rootContractRef,representation:cand.representation,contracts:cand.contracts,runtimeVerified:true,materialUtilityVerified:true,baselineComparisonRef:'fixture-only',businessEvidenceRef:'fixture-only',r59Scope:scope};
  return {candidateBytes,policyBytes:pol,businessReportBytes,predictionReportBytes,qualificationBytes:byte(q)};
 };
 // Positive schema control only: never a real authority or actual Q.
 const fixture=make();
 let calls=0;
 const auth=async(ref,digest,identity)=>{calls++;assert.equal(ref,'SYNTHETIC_CONTRACT_CONTROL_ONLY');assert.equal(digest,sha(fixture.qualificationBytes));assert.deepEqual(identity,scope);return true;};
 assert.equal((await verifySemanticScopeQualification(row.scopeId,fixture,auth)).status,'QUALIFIED_FOR_AUTHORIZATION');
 assert.equal(calls,1);positiveContractControls++;
 const other=registry.scopeRows.find(x=>x.scopeId!==row.scopeId);
 const otherPolicy=read('./'+other.scopedPolicyPath.split('/').at(-1));
 const bads=[make(candidate,{...business,witnesses:business.witnesses.slice(0,4)}),make(candidate,{...business,witnesses:business.witnesses.map((w,i)=>i===4?business.witnesses[0]:w)}),make(candidate,{...business,witnesses:business.witnesses.map((w,i)=>i===0?{...w,actualExecution:false}:w)}),make(candidate,{...business,witnesses:business.witnesses.map((w,i)=>i===0?{...w,wrongEffects:1}:w)}),make({...candidate,contracts:registry.scopeRows.map(r=>r.originalContract)}),make(candidate,business,pred,otherPolicy),make(candidate,business,{...pred,pass:false})];
 for(const bad of bads){let invalidCalls=0;assert.equal((await verifySemanticScopeQualification(row.scopeId,bad,async()=>{invalidCalls++;return true;})).status,'NOT_QUALIFIED');assert.equal(invalidCalls,0,'INVALID_AUTHORITY_NOT_REACHED');denials++;}
 assert.equal((await verifySemanticScopeQualification(row.scopeId,fixture,async()=>false)).status,'NOT_QUALIFIED');denials++;
 // Actual prior historical structured DB shadow is not the semantic business report.
 const hist=make(candidate,old);
 let historicalCalls=0;assert.equal((await verifySemanticScopeQualification(row.scopeId,hist,async()=>{historicalCalls++;return true;})).status,'NOT_QUALIFIED');assert.equal(historicalCalls,0,'HISTORICAL_AUTHORITY_NOT_REACHED');historicalHolds++;
}
assert.equal(registry.cumulative.requiredWitnessIds.length,10);assert.equal(new Set(registry.cumulative.requiredWitnessIds).size,10);
console.log(JSON.stringify({status:'SEMANTIC_SCOPE_ADAPTER_CONTRACT_CONTROL_PASS_ONLY',scopes:2,positiveContractControls,denials,historicalHolds,cumulativeWitnessIds:10,actualModelCalls:0,invalidAuthorityCalls:0,actualQualification:false,adoption:false}));
