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

export function technicalPrerequisite({acquisition="UNKNOWN",preflight="UNKNOWN",common="UNKNOWN",terminalEvidenceExact=false}={}){
 const states=[acquisition,preflight,common];
 if(states.some(x=>x==="NO_GO")&&terminalEvidenceExact)return "TECH_NO_GO";
 if(acquisition==="VERIFIED"&&preflight==="PASS"&&common==="PASS")return "PREREQUISITES_PASS";
 return "BLOCKED";
}

export function comparisonReadiness({scopeId,expectedModels,receipts,domainStatus,commonCompareReady}={}){
 if(!commonCompareReady||typeof scopeId!=="string"||!scopeId||!Array.isArray(expectedModels)||!expectedModels.length||expectedModels.some(x=>typeof x!=="string"||!x)||new Set(expectedModels).size!==expectedModels.length||!Array.isArray(receipts))return "BLOCKED";
 if(domainStatus==="D0_SUFFICIENT")return "READY_NATIVE_ONLY";
 if(domainStatus!=="RESIDUAL_ADMITTED")return "BLOCKED";
 const current=receipts.filter(x=>x?.scopeId===scopeId&&expectedModels.includes(x.modelId)&&x.exact===true&&["BASELINE_TERMINAL","TECH_NO_GO"].includes(x.status));
 if(new Set(current.map(x=>x.modelId)).size!==current.length)return "BLOCKED";
 if(current.some(x=>x.status==="BASELINE_TERMINAL"))return "READY_SCOPED_COMPARISON";
 if(expectedModels.every(id=>current.some(x=>x.modelId===id&&x.status==="TECH_NO_GO")))return "READY_ALL_TECH_NO_GO";
 if(current.some(x=>x.status==="TECH_NO_GO"))return "PARTIAL_TECH_NEGATIVE_ONLY";
 return "BLOCKED";
}

export function scopeReadiness({active=false,techDispatch=false,acquisition="UNKNOWN",preflight="UNKNOWN",common="UNKNOWN",terminalEvidenceExact=false,techStatus="UNKNOWN",domainStatus="UNKNOWN",businessDispatch=false,compilerReady=false,evalFrozen=false,scopeId,modelId,expectedModels=[],receipts=[],causalFitGap="UNKNOWN",fitDispatch=false,commonCompareReady=false,exactCandidateEvidence=false,originalWitness=false,measuredTarget=false}={}){
 const pending="BLOCKED";
 if(!active)return {technical:pending,business:pending,fit:pending,comparison:pending,qualificationHandoff:pending};
 const prereq=technicalPrerequisite({acquisition,preflight,common,terminalEvidenceExact});
 const terminalNoGo=techStatus==="TECH_NO_GO"&&terminalEvidenceExact||prereq==="TECH_NO_GO";
 const techPass=techStatus==="TECH_PASS"&&prereq==="PREREQUISITES_PASS"&&terminalEvidenceExact;
 const technical=terminalNoGo?"TECH_NO_GO_TERMINAL":techPass?"TECH_PASS_TERMINAL":techDispatch&&prereq==="PREREQUISITES_PASS"&&techStatus==="PENDING"?"READY_TECH_ONLY":pending;
 const identity=typeof scopeId==="string"&&!!scopeId&&typeof modelId==="string"&&expectedModels.includes(modelId);
 const localRows=identity?receipts.filter(x=>x?.scopeId===scopeId&&x.modelId===modelId&&x.exact===true&&["BASELINE_TERMINAL","TECH_NO_GO"].includes(x.status)):[];
 const baselineRows=localRows.filter(x=>x.status==="BASELINE_TERMINAL");
 const noGoRows=localRows.filter(x=>x.status==="TECH_NO_GO");
 // A current model/scope terminal may not contradict its current technical prerequisites.
 // Historical/foreign receipts must already be excluded by exact scope/identity.
 // Hold the affected route and comparison until the current evidence is reconciled.
 const conflict=localRows.length>1||(baselineRows.length>0&&!techPass)||(noGoRows.length>0&&!terminalNoGo)||(techStatus==="TECH_PASS"&&prereq==="TECH_NO_GO");
 if(conflict)return {technical:"BLOCKED_CONFLICT",business:"BLOCKED",fit:"BLOCKED",comparison:"BLOCKED",qualificationHandoff:"BLOCKED"};
 const baselineTerminal=identity&&baselineRows.length===1;
 const business=domainStatus==="D0_SUFFICIENT"?"SKIPPED_NO_MODEL":terminalNoGo?"SKIPPED_TECH_NO_GO":domainStatus==="RESIDUAL_ADMITTED"&&techPass&&identity&&compilerReady&&evalFrozen?(baselineTerminal?"BASELINE_TERMINAL":businessDispatch?"READY_BUSINESS_BASELINE":pending):pending;
 let fit=pending;
 if(business.startsWith("SKIPPED"))fit=business;
 else if(business==="BASELINE_TERMINAL")fit=causalFitGap===false?"SKIPPED_NO_FIT":causalFitGap===true&&fitDispatch?"READY_BOUNDED_BUSINESS_FIT":pending;
 const comparison=comparisonReadiness({scopeId,expectedModels,receipts,domainStatus,commonCompareReady});
 const qualificationHandoff=comparison==="READY_SCOPED_COMPARISON"&&business==="BASELINE_TERMINAL"&&exactCandidateEvidence&&originalWitness&&measuredTarget?"READY_FOR_ORIGINAL_QUALIFICATION_NOT_ADOPTED":pending;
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
 const pins={acquisition:"VERIFIED",preflight:"PASS",common:"PASS"};
 const ids=["a","b","c"],scopeId="scope-1",modelId="a",identity={scopeId,modelId,expectedModels:ids};
 const baseline={scopeId,modelId,status:"BASELINE_TERMINAL",exact:true};
 const noGo=id=>({scopeId,modelId:id,status:"TECH_NO_GO",exact:true});
 check("candidate inactive holds all",Object.values(scopeReadiness({active:false,techDispatch:true,...pins})).every(x=>x==="BLOCKED"));
 check("tech independent domain",scopeReadiness({active:true,techDispatch:true,techStatus:"PENDING",...pins}).technical==="READY_TECH_ONLY");
 check("interrupted acquisition blocked",technicalPrerequisite({acquisition:"BLOCKED",preflight:"PASS",common:"PASS"})==="BLOCKED");
 check("exhausted acquisition terminal",technicalPrerequisite({acquisition:"NO_GO",terminalEvidenceExact:true})==="TECH_NO_GO");
 check("unproved no-go blocked",technicalPrerequisite({acquisition:"NO_GO"})==="BLOCKED");
 check("incompatible preflight terminal",technicalPrerequisite({acquisition:"VERIFIED",preflight:"NO_GO",terminalEvidenceExact:true})==="TECH_NO_GO");
 check("common incompatibility terminal",technicalPrerequisite({common:"NO_GO",terminalEvidenceExact:true})==="TECH_NO_GO");
 check("normal prerequisite pass",technicalPrerequisite(pins)==="PREREQUISITES_PASS");
 check("terminal pass no redispatch",scopeReadiness({active:true,techDispatch:true,...pins,techStatus:"TECH_PASS",terminalEvidenceExact:true}).technical==="TECH_PASS_TERMINAL");
 check("terminal no-go no redispatch",scopeReadiness({active:true,techDispatch:true,...pins,techStatus:"TECH_NO_GO",terminalEvidenceExact:true}).technical==="TECH_NO_GO_TERMINAL");
 check("blocked runtime no redispatch",scopeReadiness({active:true,techDispatch:true,...pins,techStatus:"BLOCKED"}).technical==="BLOCKED");
 check("unknown runtime no redispatch",scopeReadiness({active:true,techDispatch:true,...pins}).technical==="BLOCKED");
 check("no weight no native dispatch",scopeReadiness({active:true,techDispatch:true,techStatus:"PENDING",acquisition:"NO_GO",terminalEvidenceExact:true}).technical==="TECH_NO_GO_TERMINAL");
 check("unknown domain blocks business",scopeReadiness({active:true,...pins,techStatus:"TECH_PASS",terminalEvidenceExact:true,compilerReady:true,evalFrozen:true}).business==="BLOCKED");
 check("native only no model",scopeReadiness({active:true,...identity,domainStatus:"D0_SUFFICIENT",commonCompareReady:true}).comparison==="READY_NATIVE_ONLY");
 check("technical negative not fit",scopeReadiness({active:true,domainStatus:"RESIDUAL_ADMITTED",techStatus:"TECH_NO_GO",terminalEvidenceExact:true,fitDispatch:true}).fit==="SKIPPED_TECH_NO_GO");
 const ready={active:true,...identity,...pins,domainStatus:"RESIDUAL_ADMITTED",techStatus:"TECH_PASS",terminalEvidenceExact:true,businessDispatch:true,compilerReady:true,evalFrozen:true,commonCompareReady:true,receipts:[baseline]};
 check("business current dispatch required",scopeReadiness({...ready,receipts:[],businessDispatch:false}).business==="BLOCKED");
 check("baseline terminal no redispatch",scopeReadiness(ready).business==="BASELINE_TERMINAL");
 check("one model scoped comparison",scopeReadiness(ready).comparison==="READY_SCOPED_COMPARISON");
 check("single NO_GO is partial only",scopeReadiness({...ready,techStatus:"TECH_NO_GO",receipts:[noGo("a")]}).comparison==="PARTIAL_TECH_NEGATIVE_ONLY");
 check("all exact NO_GO",scopeReadiness({...ready,techStatus:"TECH_NO_GO",receipts:ids.map(noGo)}).comparison==="READY_ALL_TECH_NO_GO");
 check("missing candidate not all NO_GO",scopeReadiness({...ready,techStatus:"TECH_NO_GO",receipts:[noGo("a"),noGo("b")]}).comparison==="PARTIAL_TECH_NEGATIVE_ONLY");
 check("foreign scope baseline blocked",scopeReadiness({...ready,receipts:[{...baseline,scopeId:"other"}]}).comparison==="BLOCKED");
 check("unverified baseline blocked",scopeReadiness({...ready,receipts:[{...baseline,exact:false}]}).comparison==="BLOCKED");
 check("foreign candidate excluded",scopeReadiness({...ready,receipts:[{...baseline,modelId:"other"}]}).comparison==="BLOCKED");
 check("missing scope blocks comparison",scopeReadiness({...ready,scopeId:undefined}).comparison==="BLOCKED");
 check("contradictory same candidate blocked",scopeReadiness({...ready,receipts:[baseline,noGo("a")]}).comparison==="BLOCKED");
 check("local no-go versus baseline conflict",Object.values(scopeReadiness({...ready,techStatus:"TECH_NO_GO"})).every(x=>x==="BLOCKED"||x==="BLOCKED_CONFLICT"));
 check("prerequisite no-go versus baseline conflict",scopeReadiness({...ready,acquisition:"NO_GO"}).comparison==="BLOCKED");
 check("unknown technical status cannot consume local baseline",scopeReadiness({...ready,techStatus:"UNKNOWN"}).comparison==="BLOCKED");
 check("local pass versus no-go receipt conflict",scopeReadiness({...ready,receipts:[noGo("a")]}).technical==="BLOCKED_CONFLICT");
 check("pending cannot redispatch with current terminal receipt",scopeReadiness({...ready,techStatus:"PENDING",techDispatch:true}).technical==="BLOCKED_CONFLICT");
 check("unrelated candidate baseline remains scoped",scopeReadiness({...ready,techStatus:"TECH_NO_GO",receipts:[noGo("a"),{...baseline,modelId:"b"}]}).comparison==="READY_SCOPED_COMPARISON");
 check("current prerequisite conflict without baseline",scopeReadiness({...ready,acquisition:"NO_GO",receipts:[]}).technical==="BLOCKED_CONFLICT");
 check("unknown fit gap blocked",scopeReadiness(ready).fit==="BLOCKED");
 check("no fit justified",scopeReadiness({...ready,causalFitGap:false}).fit==="SKIPPED_NO_FIT");
 check("fit separate authority",scopeReadiness({...ready,causalFitGap:true}).fit==="BLOCKED");
 check("actual fit readiness",scopeReadiness({...ready,causalFitGap:true,fitDispatch:true}).fit==="READY_BOUNDED_BUSINESS_FIT");
 check("no actual witness no qualification",scopeReadiness({...ready,exactCandidateEvidence:true,measuredTarget:true}).qualificationHandoff==="BLOCKED");
 check("other model baseline cannot qualify current",scopeReadiness({...ready,receipts:[{...baseline,modelId:"b"}],exactCandidateEvidence:true,originalWitness:true,measuredTarget:true}).qualificationHandoff==="BLOCKED");
 check("qualification handoff only",scopeReadiness({...ready,exactCandidateEvidence:true,originalWitness:true,measuredTarget:true}).qualificationHandoff==="READY_FOR_ORIGINAL_QUALIFICATION_NOT_ADOPTED");
 return a;
}
