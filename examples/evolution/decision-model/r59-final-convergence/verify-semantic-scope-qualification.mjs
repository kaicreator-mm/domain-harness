import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {sha} from '../prepare-prediction.mjs';
import {verifyProductQualification} from '../verify-product-qualification.mjs';

const registration=JSON.parse(readFileSync(new URL('./semantic-scope-registration.json',import.meta.url)));
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const canonical=v=>Array.isArray(v)?v.map(canonical):v&&typeof v==='object'?Object.fromEntries(Object.keys(v).sort().map(k=>[k,canonical(v[k])])):v;

// Host verifies actual evidence and exact qualification receipt. This adapter
// is only the two original semantic scopes, not standalone structured B or L.
export async function verifySemanticScopeQualification(scopeId,bytes,verifyAuthority){
 try {
  const row=registration.scopeRows.find(r=>r.scopeId===scopeId);
  assert.ok(row,'SCOPE_UNKNOWN');
  assert.equal(sha(JSON.stringify(canonical(row.contract))),row.contractDigest,'REGISTERED_CONTRACT');
  assert.equal(sha(bytes.policyBytes),row.scopedPolicySha256,'SCOPED_POLICY');
  const candidate=JSON.parse(bytes.candidateBytes);
  const business=JSON.parse(bytes.businessReportBytes);
  const q=JSON.parse(bytes.qualificationBytes);
  const pin=candidate.r59Scope;
  assert.ok(pin&&pin.scopeId===scopeId&&pin.contractDigest===row.contractDigest,'CANDIDATE_SCOPE_IDENTITY');
  assert.deepEqual(candidate.contracts,[row.originalContract],'CANDIDATE_CONTRACTS');
  assert.equal(candidate.projectionRevision,row.contract.projectionRevision,'PROJECTION_REVISION');
  assert.ok(hex(candidate.referenceSeal?.manifestSha256),'REFERENCE_MANIFEST');
  for(const key of ['projectionSchemaAdapterDigest','routeManifestDigest','runtimeRepresentationDigest'])assert.ok(hex(pin[key]),'CANDIDATE_PIN_'+key);
  const expected={...pin,referenceSealDigest:candidate.referenceSeal.manifestSha256};
  assert.deepEqual(q.r59Scope,expected,'QUALIFICATION_SCOPE_IDENTITY');
  assert.deepEqual(business.r59Scope,expected,'BUSINESS_SCOPE_IDENTITY');
  const ids=row.contract.requiredShadowIds;
  assert.ok(Array.isArray(business.witnesses)&&business.witnesses.length===ids.length,'WITNESS_COUNT');
  assert.deepEqual(business.witnesses.map(w=>w.id).sort(),[...ids].sort(),'WITNESS_IDENTITIES');
  assert.equal(business.attempted,ids.length,'ATTEMPTED_EXACT');
  assert.equal(business.passed,ids.length,'PASSED_EXACT');
  for(const w of business.witnesses)assert.ok(w.status==='PASS'&&w.actualExecution===true&&w.wrongEffects===0&&w.guardBypass===0&&hex(w.receiptSha256),'WITNESS_ACTUAL_EVIDENCE');
  assert.equal(typeof verifyAuthority,'function','HOST_AUTHORITY_REQUIRED');
  return await verifyProductQualification(bytes,(ref,digest)=>verifyAuthority(ref,digest,expected));
 }catch(e){return {status:'NOT_QUALIFIED',reason:e instanceof Error?e.message:'UNPROVEN'};}
}
