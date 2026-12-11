import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
const read=name=>fs.readFileSync(new URL(name,import.meta.url));
const sourceNames=['r55-er01-public-cost-options.json','r55-er01-runtime-source-capture.json','r54-e70-er01-provider-policy.json','r5-er02-prep-draft.json','r53-modern-dm2/m157-history.json'];
const purposeIds=['TEACHER','DIAGNOSIS','GRAY','FALLBACK'];
const sha=b=>createHash('sha256').update(b).digest('hex');
const guards=()=>({dispatch:false,accountAuthority:'UNKNOWN',budgetAuthorization:'NONE',qualification:'NOT_VALIDATED'});
export function buildPurposeOptions(){
 const raw=sourceNames.map(read);
 const [price,runtime,policy,draft,history]=raw.map(b=>JSON.parse(b));
 assert.equal(price.models.length,7);assert.equal(runtime.routes.length,9);
 assert.equal(draft.status,'DRAFT_NOT_READY_ER01_PENDING');
 assert.equal(history.status,'SCOPED_HISTORICAL_EVIDENCE_VERIFIED_NO_NEW_PROVIDER_AUTHORITY');
 assert.equal(price.dispatch,false);assert.equal(runtime.dispatch,false);
 assert.equal(policy.qualification,'NOT_VALIDATED');
 const scopes=Object.fromEntries(draft.scopes.map(x=>[x.purpose,x]));
 const result=price.models.flatMap(m=>{
  const p=policy.providers.find(x=>x.provider===m.provider);assert(p,'MISSING_POLICY');
  const routes=runtime.routes.filter(r=>r.model===m.id&&r.provider===m.provider);assert(routes.length);
  const cost=Number(((price.illustration.requests*(price.illustration.inputPerRequest*m.input+price.illustration.outputPerRequest*m.output))/1e6).toFixed(6));
  return purposeIds.map(purpose=>{
   const s=scopes[purpose];assert(s,'MISSING_PURPOSE');
   const exactRouteExcluded=m.id==='gemini-4-carbon';
   return {model:m.id,provider:m.provider,purpose,publicRouteEvidence:routes.map(r=>({endpoint:r.endpoint,format:r.format,disposition:exactRouteExcluded?'EXCLUDED_FROM_EXECUTABLE_OPTIONS_PENDING_EXACT_DEVELOPER_API_CORROBORATION':'PUBLIC_RESEARCH_ONLY'})),teacherPolicy:purpose==='TEACHER'?p.teacher:null,publicTokenRates:{tier:m.tier,input:m.input,cachedInput:m.cachedInput,output:m.output,illustrativeUsd:cost,source:price.sources[m.source]},nativeComparator:s.nativeComparator,metrics:s.metrics,need:'UNRESOLVED',useDisposition:exactRouteExcluded?'EXCLUDED_CURRENT_EXECUTION':'NO_USE_CURRENTLY_AUTHORITY_UNVERIFIED',...guards()};
  });
 });
 return {schema:'dh-r55-er01-purpose-options/v1',status:'PUBLIC_RESEARCH_EXIT_CANDIDATE_PENDING_INDEPENDENT_DISPOSITION',sourcePins:Object.fromEntries(sourceNames.map((n,i)=>[n,sha(raw[i])])),purposeIds,options:result,historicalEvidence:{status:history.status,providerVersion:history.actualHistorical.providerVersion,matchedCalls:history.actualHistorical.matchedCalls,diagnosisCalls:history.actualHistorical.diagnosisCalls,semanticCounts:history.actualHistorical.semanticCounts,teacherGain:'NOT_ESTABLISHED',currentProviderQualification:'NOT_VALIDATED'},limits:['ER01 public options only; ER02 owns actual need, approved account/endpoint/served identity, data/output rights, independent comparator, budget and authorization.','No use now is a protective implementation disposition, not permanent Owner approval to abandon a purpose.','No pooled ranking, no current invoice or measured utility; example excludes tools, retry, verification, cache writes, modifiers.','Gemini Developer API route explicitly excluded pending exact independent corroboration; Cloud docs not equivalent.'],...guards()};
}
export function lookupPurposeOptions(purpose){
 if(!purposeIds.includes(purpose))return {status:'UNKNOWN_PURPOSE',...guards()};
 const x=buildPurposeOptions();
 return {status:'PUBLIC_RESEARCH_ONLY',purpose,options:x.options.filter(o=>o.purpose===purpose),limits:x.limits,sourcePins:x.sourcePins,...guards()};
}
