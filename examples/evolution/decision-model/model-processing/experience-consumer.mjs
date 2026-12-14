// E69: read-only research consumer, with pinned default extension and explicit shared scope.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {loadExtendedRegistry} from './experience-registry-loader.mjs';
import {lookupExperience,migrationDiff} from './experience-registry.mjs';
import {validateProfiles} from './model-profile-registry.mjs';
const modelKeys=['modelSHA256','revision','architecture','quantization','runtimeCommit','serverSHA256','linkageReceiptSHA256'];
const pins=r=>Object.fromEntries(r.dependenciesAndInvalidationRules.map(d=>[d.key,d.value]));
export function loadCurrentExperience(contract){
 const bytes=readFileSync(new URL('./experience-registry.json',import.meta.url));
 const ext=JSON.parse(readFileSync(new URL('./experience-registry-e68.json',import.meta.url)));
 return loadExtendedRegistry(bytes,ext,contract);
}
export function bindExperienceProfiles(registry,profiles){
 const byId=new Map(validateProfiles(profiles).map(p=>[p.id,p]));
 for(const r of registry.entries){
  if(r.modelAndRevision.id==='NO_MODEL_EXECUTED'){
   assert(r.evidenceLevel==='FIXTURE_TEST'&&r.lookup.architecture==='shared-protocol'&&r.lookup.device==='CPU','SHARED_SCOPE');
   continue;
  }
  const p=byId.get(r.modelAndRevision.id);assert(p&&p.kind==='REAL_HISTORICAL','MODEL_SCOPE');
  const v=pins(r);for(const k of modelKeys)assert.equal(v[k],p.identity[k],r.experienceId+':'+k);
  assert.equal(r.modelAndRevision.ggufRevision,p.identity.revision,'REVISION');
  assert(v.device===p.identity.device||(r.type==='DATA_COMPILER'&&v.device==='CPU_V100_HOST'&&r.runtimeAndHardwareIdentity.device==='CPU_V100_HOST'),'DEVICE_SCOPE');
 }
 return registry;
}
export function planExperienceMigration(registry,before,after,contract,overrides={}){
 bindExperienceProfiles(registry,before);
 const byId=new Map(validateProfiles(after).map(p=>[p.id,p]));
 assert(overrides&&typeof overrides==='object'&&!Array.isArray(overrides),'OVERRIDES');
 assert(Object.keys(overrides).every(id=>registry.entries.some(r=>r.experienceId===id)),'UNKNOWN_RECORD');
 const targets={};
 for(const r of registry.entries){
  const old=pins(r),p=byId.get(r.modelAndRevision.id),shared=r.modelAndRevision.id==='NO_MODEL_EXECUTED';
  if(!shared&&(!p||p.kind!=='REAL_HISTORICAL'))continue;
  const target={...old};
  if(!shared){for(const k of modelKeys)target[k]=p.identity[k];if(old.device===before.profiles.find(x=>x.id===r.modelAndRevision.id).identity.device)target.device=p.identity.device;}
  const change=overrides[r.experienceId]??{};
  assert(change&&typeof change==='object'&&!Array.isArray(change),'OVERRIDE');
  assert(Object.keys(change).every(k=>Object.hasOwn(old,k)&&(shared||(!modelKeys.includes(k)&&k!=='device'))),'OVERRIDE_PIN');
  targets[r.experienceId]={...target,...change};
 }
 return {authority:'NONE',qualification:'NOT_QUALIFIED',rows:migrationDiff(registry,targets,contract)};
}
export function queryCurrentExperience(query,contract){return lookupExperience(loadCurrentExperience(contract),query,contract)}
