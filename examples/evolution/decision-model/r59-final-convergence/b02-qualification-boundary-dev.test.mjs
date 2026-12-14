import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {sha} from '../prepare-prediction.mjs';
import {verifyProductQualification} from '../verify-product-qualification.mjs';

const read=name=>JSON.parse(readFileSync(new URL(name,import.meta.url),'utf8'));
const cross=read('./successor-threshold-inheritance-preparation.json');
const historic=read('./a01-workshop-identity-and-witness-handoff.json');
const dev=read('./simulated-witness-dev-receipt.json');
const ledger=read('./delivery-ledger.json');

// Developer metadata/control test only: never creates Q, grants, or adoption.
test('current R5.9 records cannot release post-adoption collection',async()=>{
  assert.equal(cross.rows.length,4);
  assert.ok(cross.rows.every(r=>r.successorReferenceSeal===null&&r.candidateDigest===null));
  assert.equal(historic.identity.scopeId,'workshop.forecast-evidence-policy/v1');
  assert.equal(historic.actualBusiness.status,'BLOCKED');
  assert.equal(dev.qualification,false);assert.equal(dev.adoption,false);
  assert.equal(ledger.adoption,false);
  const b02=ledger.units.find(u=>u.id==='B02');
  assert.equal(b02.status,'SIMULATED_PREPARATION_READY_ACTUAL_CONSUMPTION_BLOCKED_PENDING_ADOPTION');
  let calls=0;
  const outcome=await verifyProductQualification({
    candidateBytes:JSON.stringify(historic.identity),
    policyBytes:JSON.stringify(cross),predictionReportBytes:'{}',
    businessReportBytes:JSON.stringify(dev),qualificationBytes:'{}'
  },async()=>{calls++;return false;});
  assert.equal(outcome.status,'NOT_QUALIFIED');assert.equal(outcome.reason,'CANDIDATE');
  assert.equal(calls,0);
  console.log(JSON.stringify({scope:'B02 current metadata negative control',result:outcome.status,reason:outcome.reason,authorityCalls:calls,postAdoptionCollection:false}));
});

test('legacy joint qualification checker rejects five-shadow substitution and cross-scope candidate',async()=>{
  // Synthetic metadata-only negative fixtures use the inherited joint minimum.
  // This legacy checker is not a replacement for independent R5.9 scoped Q.
  const contracts=cross.rows.filter(r=>r.scopeType==='ORIGINAL_SEMANTIC_SUCCESSOR').map(r=>r.originalContract);
  const policy={contracts,minOrderConsistency:cross.rows[0].metrics.minOrderConsistency,minBusinessWitnessPassed:cross.sharedOriginal.minimumShadowPass};
  assert.equal(policy.minBusinessWitnessPassed,10);
  const bytes=JSON.stringify,policyBytes=bytes(policy);
  function make(candidateContracts,passed){
    const candidate={schema:'dh-domain-model-candidate/v1',status:'CANDIDATE_NOT_QUALIFIED',adopted:false,modelSha256:'a'.repeat(64),profileSha256:'b'.repeat(64),calibrationSha256:'c'.repeat(64),rootContractRef:'synthetic-control',representation:'fixture-only',referenceSeal:{policySha256:sha(policyBytes)},contracts:candidateContracts};
    const candidateBytes=bytes(candidate);
    const pred={status:'PREDICTION_METRICS_PASS_SCOPED',pass:true,results:Object.fromEntries(candidateContracts.map(c=>[c,{orders:{normal:{pass:true},reversed:{pass:true}},orderConsistency:1}]))};
    const business={schema:'dh-domain-business-qualification/v1',modelSha256:candidate.modelSha256,candidateSha256:sha(candidateBytes),actualExecution:true,attempted:passed,passed,wrongEffects:0,guardBypass:0};
    const predictionReportBytes=bytes(pred),businessReportBytes=bytes(business);
    const q={schema:'dh-domain-product-qualification/v1',status:'ACCEPT_SCOPED',adoptionRecommendation:'ADOPT_ELIGIBLE',independentRef:'synthetic-negative-only',candidateSha256:sha(candidateBytes),modelSha256:candidate.modelSha256,profileSha256:candidate.profileSha256,calibrationSha256:candidate.calibrationSha256,policySha256:sha(policyBytes),predictionReportSha256:sha(predictionReportBytes),businessReportSha256:sha(businessReportBytes),rootContractRef:candidate.rootContractRef,representation:candidate.representation,contracts:candidateContracts,runtimeVerified:true,materialUtilityVerified:true,baselineComparisonRef:'fixture',businessEvidenceRef:'fixture'};
    return {candidateBytes,policyBytes,predictionReportBytes,businessReportBytes,qualificationBytes:bytes(q)};
  }
  let calls=0;
  const deny=async()=>{calls++;return false;};
  const short=await verifyProductQualification(make(contracts,5),deny);
  const scope=await verifyProductQualification(make([historic.identity.scopeId],10),deny);
  const untrusted=await verifyProductQualification(make(contracts,10),deny);
  assert.equal(short.status,'NOT_QUALIFIED');assert.equal(short.reason,'BUSINESS_GATE');
  assert.equal(scope.status,'NOT_QUALIFIED');assert.match(scope.reason,/^POLICY_SCOPE\b/u);
  assert.equal(untrusted.status,'NOT_QUALIFIED');assert.match(untrusted.reason,/^INDEPENDENT_AUTHORITY\b/u);
  assert.equal(calls,1);
  console.log(JSON.stringify({scope:'B02 legacy gate negative controls',fiveShadow:short.reason,otherScope:scope.reason,untrustedAuthority:untrusted.reason,qualified:0}));
});
