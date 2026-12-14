import {validateExperience,planExperienceReuse} from "./experience-contract.mjs";
const fields=["architecture","operator","quantization","device","task"];
const nonempty=v=>typeof v==="string"&&v.trim().length>0;
const isObject=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
export function validateRegistry(registry,contract){
 if(!isObject(registry)||registry.schema!=="dh-r54-experience-registry/v1"||!Array.isArray(registry.entries)||!registry.entries.length)throw Error("REGISTRY");
 const ids=new Set();
 for(const r of registry.entries){
  const result=validateExperience(r,contract);
  if(!result.ok)throw Error("RECORD:"+result.reason);
  if(!nonempty(r.experienceId)||ids.has(r.experienceId))throw Error("ID");
  ids.add(r.experienceId);
  if(!isObject(r.lookup)||fields.some(k=>!nonempty(r.lookup[k])))throw Error("LOOKUP");
  if(!Array.isArray(r.implementationRef)||!r.implementationRef.length||[...r.testAndEvidenceRefs,...r.implementationRef].some(e=>!nonempty(e.path)||!/^[a-f0-9]{40}$/.test(e.commit)||e.ref!==e.commit+":"+e.path||!/^[a-f0-9]{40}$/.test(e.digest)))throw Error("SOURCE_PIN");
  const p=Object.fromEntries(r.dependenciesAndInvalidationRules.map(d=>[d.key,d.value]));
  for(const k of ["architecture","operator","quantization","device"])if(p[k]!==r.lookup[k])throw Error("LOOKUP_PIN_CONFLICT");
 }
 return registry.entries;
}
export function lookupExperience(registry,query,contract){
 const rows=validateRegistry(registry,contract);
 if(!isObject(query)||Object.keys(query).some(k=>!fields.includes(k))||fields.some(k=>!nonempty(query[k])))return {status:"BLOCKED_UNKNOWN_QUERY",matches:[]};
 const matches=rows.filter(r=>fields.every(k=>r.lookup[k]===query[k])).map(r=>({experienceId:r.experienceId,disposition:r.disposition,evidenceLevel:r.evidenceLevel,scope:r.confidenceAndScope,record:r}));
 return {status:matches.length?"CANDIDATES_REQUIRE_EXACT_SCOPE_AUDIT":"NO_MATCH",matches};
}
export function migrationDiff(registry,targets,contract){
 const rows=validateRegistry(registry,contract);
 if(!isObject(targets))throw Error("TARGETS");
 if(Object.keys(targets).some(id=>!rows.some(r=>r.experienceId===id)))throw Error("UNKNOWN_RECORD");
 return rows.map(r=>({experienceId:r.experienceId,...planExperienceReuse(r,targets[r.experienceId],contract)}));
}
