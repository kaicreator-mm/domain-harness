// R5.4 candidate research contract helpers. Pure structure/readiness probes, not a production scheduler or authority.
export function validateExperience(record, contract) {
  const reject=(reason)=>({ok:false,reason});
  if (!record||typeof record!=="object"||!contract) return reject("INPUT");
  const present=v=>typeof v==="string"?v.trim().length>0:Array.isArray(v)?v.length>0:v!==null&&typeof v==="object"?Object.keys(v).length>0:v!==undefined&&v!==null;
  for (const key of contract.requiredFields) if(!present(record[key])) return reject("MISSING_"+key);
  if (!contract.types.includes(record.type)) return reject("UNKNOWN_TYPE");
  if (!contract.evidenceLevels.includes(record.evidenceLevel)) return reject("UNKNOWN_LEVEL");
  if (!["POSITIVE","NEGATIVE","PARTIAL","BLOCKED","NOT_APPLICABLE"].includes(record.disposition)) return reject("UNKNOWN_DISPOSITION");
  if (!Array.isArray(record.testAndEvidenceRefs)||record.testAndEvidenceRefs.some(e=>!e||typeof e.ref!=="string"||!e.ref.trim()||!/^[a-f0-9]{40}$|^[a-f0-9]{64}$/.test(e.digest))) return reject("EVIDENCE_PIN");
  const deps=record.dependenciesAndInvalidationRules;
  if(!Array.isArray(deps)||deps.some(d=>!d||typeof d.key!=="string"||!d.key.trim()||typeof d.value!=="string"||!d.value.trim())||new Set(deps.map(d=>d.key)).size!==deps.length) return reject("DEPENDENCY_PIN");
  if(record.disposition!=="POSITIVE"&&(!record.failureSignatureAndRecovery||typeof record.failureSignatureAndRecovery!=="object"||!present(record.failureSignatureAndRecovery.signature)||!present(record.failureSignatureAndRecovery.recovery))) return reject("NEGATIVE_RECOVERY");
  if (["NATIVE_TECH_ACTUAL","BUSINESS_ACTUAL","INDEPENDENT_QUALIFIED"].includes(record.evidenceLevel)&&!record.testAndEvidenceRefs.some(e=>e.kind==="ACTUAL_NATIVE_RECEIPT"||e.kind==="ACTUAL_BUSINESS_RECEIPT")) return reject("ACTUAL_RECEIPT_REQUIRED");
  if (["BUSINESS_ACTUAL","INDEPENDENT_QUALIFIED"].includes(record.evidenceLevel)&&!record.testAndEvidenceRefs.some(e=>e.kind==="ACTUAL_BUSINESS_RECEIPT")) return reject("BUSINESS_RECEIPT_REQUIRED");
  if(record.evidenceLevel==="INDEPENDENT_QUALIFIED"&&!record.testAndEvidenceRefs.some(e=>e.kind==="INDEPENDENT_QUALIFICATION"))return reject("QUALIFICATION_RECEIPT_REQUIRED");
  return {ok:true,state:"STRUCTURE_ONLY_REQUIRES_EXACT_SOURCE_AND_EVIDENCE_AUDIT",experienceId:record.experienceId};
}

export function planExperienceReuse(record, targetPins, contract) {
  const validation=validateExperience(record,contract);
  if(!validation.ok)return {decision:"BLOCKED_INVALID_RECORD",reason:validation.reason};
  if(!targetPins||typeof targetPins!=="object")return {decision:"BLOCKED_UNKNOWN_TARGET"};
  const missing=[],changed=[];
  for(const {key,value} of record.dependenciesAndInvalidationRules){
    if(!Object.prototype.hasOwnProperty.call(targetPins,key)||typeof targetPins[key]!=="string"||!targetPins[key].trim())missing.push(key);
    else if(targetPins[key]!==value)changed.push(key);
  }
  if(missing.length)return {decision:"BLOCKED_UNKNOWN_TARGET",missing,changed};
  if(changed.length)return {decision:"REVALIDATE_AFFECTED",changed,experienceId:record.experienceId};
  return {decision:"EXACT_DEPENDENCIES_MATCH_REQUIRES_SCOPE_AUDIT",experienceId:record.experienceId,disposition:record.disposition,evidenceLevel:record.evidenceLevel};
}

export function scopeReadiness({active=false,techDispatch=false,weightVerified=false,techStatus="UNKNOWN",domainStatus="UNKNOWN",businessDispatch=false,compilerReady=false,evalFrozen=false,baselineTerminal=false,causalFitGap="UNKNOWN",fitDispatch=false,commonCompareReady=false,exactCandidateEvidence=false,originalWitness=false,measuredTarget=false}={}) {
  const pending="BLOCKED";
  if(!active)return {technical:pending,business:pending,fit:pending,comparison:pending,qualificationHandoff:pending};
  const technical=techDispatch&&weightVerified?"READY_TECH_ONLY":pending;
  const business=domainStatus==="D0_SUFFICIENT"?"SKIPPED_NO_MODEL":techStatus==="TECH_NO_GO"?"SKIPPED_TECH_NO_GO":domainStatus==="RESIDUAL_ADMITTED"&&techStatus==="TECH_PASS"&&businessDispatch&&compilerReady&&evalFrozen?"READY_BUSINESS_BASELINE":pending;
  let fit=pending;
  if(business.startsWith("SKIPPED"))fit=business;
  else if(business==="READY_BUSINESS_BASELINE"&&baselineTerminal)fit=causalFitGap===false?"SKIPPED_NO_FIT":causalFitGap===true&&fitDispatch?"READY_BOUNDED_BUSINESS_FIT":pending;
  const comparison=commonCompareReady&&domainStatus==="D0_SUFFICIENT"?"READY_NATIVE_ONLY":commonCompareReady&&domainStatus==="RESIDUAL_ADMITTED"&&((business==="READY_BUSINESS_BASELINE"&&baselineTerminal)||business==="SKIPPED_TECH_NO_GO")?"READY_SCOPED_COMPARISON":pending;
  const qualificationHandoff=comparison==="READY_SCOPED_COMPARISON"&&business==="READY_BUSINESS_BASELINE"&&exactCandidateEvidence&&originalWitness&&measuredTarget?"READY_FOR_ORIGINAL_QUALIFICATION_NOT_ADOPTED":pending;
  return {technical,business,fit,comparison,qualificationHandoff};
}

export function selfTest(contract){
 const a=[];const check=(name,ok)=>a.push({name,pass:!!ok});
 const fixture=Object.fromEntries(contract.requiredFields.map(k=>[k,"fixture-only"]));
 Object.assign(fixture,{experienceId:"FIXTURE-01",type:"RUNTIME_RECIPE",evidenceLevel:"FIXTURE_TEST",disposition:"POSITIVE",testAndEvidenceRefs:[{kind:"FIXTURE",ref:"fixture",digest:"a".repeat(40)}],dependenciesAndInvalidationRules:[{key:"arch",value:"fixture-v1"},{key:"runtime",value:"r1"}]});
 check("valid fixture structure",validateExperience(fixture,contract).ok);
 for(const k of contract.requiredFields){const x={...fixture};delete x[k];check("missing "+k,!validateExperience(x,contract).ok)}
 check("unknown type",!validateExperience({...fixture,type:"BOGUS"},contract).ok);
 check("unknown evidence level",!validateExperience({...fixture,evidenceLevel:"BOGUS"},contract).ok);
 check("fixture cannot become actual",!validateExperience({...fixture,evidenceLevel:"NATIVE_TECH_ACTUAL"},contract).ok);
 check("fixture cannot become independent",!validateExperience({...fixture,evidenceLevel:"INDEPENDENT_QUALIFIED"},contract).ok);
 check("negative requires recovery",!validateExperience({...fixture,disposition:"NEGATIVE"},contract).ok);
 check("negative with recovery",validateExperience({...fixture,disposition:"NEGATIVE",failureSignatureAndRecovery:{signature:"fixture failure",recovery:"fixture fallback"}},contract).ok);
 check("unknown dependency blocks",planExperienceReuse(fixture,{arch:"fixture-v1"},contract).decision==="BLOCKED_UNKNOWN_TARGET");
 check("same pins need scope audit",planExperienceReuse(fixture,{arch:"fixture-v1",runtime:"r1",newUnrelatedModel:"fixture-4"},contract).decision==="EXACT_DEPENDENCIES_MATCH_REQUIRES_SCOPE_AUDIT");
 check("runtime drift targets dependent record",planExperienceReuse(fixture,{arch:"fixture-v1",runtime:"r2"},contract).changed[0]==="runtime");
 check("new arch not blindly reused",planExperienceReuse(fixture,{arch:"fixture-v2",runtime:"r1"},contract).decision==="REVALIDATE_AFFECTED");
 check("candidate inactive holds all",Object.values(scopeReadiness({active:false,techDispatch:true,weightVerified:true})).every(x=>x==="BLOCKED"));
 check("tech independent domain",scopeReadiness({active:true,techDispatch:true,weightVerified:true}).technical==="READY_TECH_ONLY");
 check("unknown domain blocks business",scopeReadiness({active:true,techStatus:"TECH_PASS",compilerReady:true,evalFrozen:true}).business==="BLOCKED");
 check("native only no model",scopeReadiness({active:true,domainStatus:"D0_SUFFICIENT",commonCompareReady:true}).comparison==="READY_NATIVE_ONLY");
 check("technical negative not fit",scopeReadiness({active:true,domainStatus:"RESIDUAL_ADMITTED",techStatus:"TECH_NO_GO",fitDispatch:true}).fit==="SKIPPED_TECH_NO_GO");
 const ready={active:true,domainStatus:"RESIDUAL_ADMITTED",techStatus:"TECH_PASS",businessDispatch:true,compilerReady:true,evalFrozen:true,baselineTerminal:true,commonCompareReady:true};
 check("business current dispatch required",scopeReadiness({...ready,businessDispatch:false}).business==="BLOCKED");
 check("one model scoped comparison",scopeReadiness(ready).comparison==="READY_SCOPED_COMPARISON");
 check("unknown fit gap blocked",scopeReadiness(ready).fit==="BLOCKED");
 check("no fit justified",scopeReadiness({...ready,causalFitGap:false}).fit==="SKIPPED_NO_FIT");
 check("fit separate authority",scopeReadiness({...ready,causalFitGap:true}).fit==="BLOCKED");
 check("actual fit readiness",scopeReadiness({...ready,causalFitGap:true,fitDispatch:true}).fit==="READY_BOUNDED_BUSINESS_FIT");
 check("no actual witness no qualification",scopeReadiness({...ready,exactCandidateEvidence:true,measuredTarget:true}).qualificationHandoff==="BLOCKED");
 check("qualification handoff only",scopeReadiness({...ready,exactCandidateEvidence:true,originalWitness:true,measuredTarget:true}).qualificationHandoff==="READY_FOR_ORIGINAL_QUALIFICATION_NOT_ADOPTED");
 return a;
}
