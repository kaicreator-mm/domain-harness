// Consumer-side bounded derivation handoff. This module never runs a trainer.
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,existsSync} from 'node:fs';
import {join,dirname} from 'node:path';
import {fileURLToPath} from 'node:url';
import {adaptiveInputDigest as H,pinAdaptiveDerivation,pinAdaptiveProfile} from '@kaicreator/dh-ext-model';
const sha=b=>createHash('sha256').update(b).digest('hex');
const pins=JSON.parse(readFileSync(join(dirname(fileURLToPath(import.meta.url)),'source-pins.json')));
export function readPinned(dir,name){
 assert(Object.hasOwn(pins,name),'UNKNOWN_PIN');
 const bytes=readFileSync(join(dir,name));assert.equal(sha(bytes),pins[name].sha256,'SOURCE_DIGEST_MISMATCH '+name);return bytes;
}
// A pin binds a request; host independently checks current admission and licence, not just a catalog entry.
export function prepareExternalHandoff(profile,feedback,request,trainerSha,authorize){
 assert.equal(typeof trainerSha,'string');assert(/^[a-f0-9]{64}$/.test(trainerSha));
 const pin=pinAdaptiveDerivation(profile,feedback,request);
 const key=H({dataset:request.datasetSha256,recipeRef:request.recipeRef,limits:request.limits,trainerSha});
 const descriptor=Object.freeze({schema:'dh-external-handoff/v1',requestRef:pin.ref,profileRef:profile.ref,feedbackRef:feedback.ref,admissionRef:request.admissionRef,datasetSha256:request.datasetSha256,recipeRef:request.recipeRef,trainerSha,fitKey:key,limits:Object.freeze({...request.limits}),authority:'HOST_RECHECK_REQUIRED'});
 if(typeof authorize!=='function'||authorize(descriptor)!==true)return {status:'STOP',reason:'HOST_AUTHORIZATION_REQUIRED',descriptor};
 return {status:'READY_FOR_EXTERNAL_HOST',descriptor}; // no rows, no spawn, no effect
}
export function resumeCachedFit(descriptor,cacheDir,identity,expectedReceipt){
 // Caller supplies verified descriptor and independently authorized cache location.
 // Missing or altered cache does not trigger any automatic fit.
 const path=join(cacheDir,descriptor.fitKey);assert(/^[a-f0-9]{64}$/.test(descriptor.fitKey));
 if(!existsSync(path))return {status:'STOP',reason:'CACHE_MISSING'};
 try{
  const receipt=JSON.parse(readFileSync(join(path,'fit.json'),'utf8'));
  const artifact=readFileSync(join(path,'model.json'));
  assert.equal(H(receipt),H(expectedReceipt),'CACHE_RECEIPT_CHANGED');
  assert.equal(receipt.status,'FIT_COMPLETE');assert.equal(receipt.fitKey,descriptor.fitKey);
  assert.equal(receipt.datasetSha256,descriptor.datasetSha256);assert.equal(receipt.recipeRef,descriptor.recipeRef);assert.equal(receipt.trainerSha,descriptor.trainerSha);
  assert.equal(sha(artifact),receipt.artifactSha256);assert.equal(receipt.artifactSha256,identity.artifactSha256);
  assert(artifact.length<=descriptor.limits.artifactBytes);
  assert(receipt.usage.cpuMs<=descriptor.limits.cpuMs&&receipt.usage.rssBytes<=descriptor.limits.memoryBytes);
  return {status:'RESUMED',fitKey:descriptor.fitKey,artifactSha256:receipt.artifactSha256,bytes:artifact.length};
 }catch{return {status:'STOP',reason:'CACHE_IDENTITY_OR_LIMIT_MISMATCH'};}
}
// Historical reference: re-pin public simulator receipt metadata only; no training data opened.
export function historicalHandoffs(dir){
 const receipt=JSON.parse(readPinned(dir,'receipt.json')),registry=JSON.parse(readPinned(dir,'registry.json'));
 assert.equal(registry.entries.length,2);assert.equal(registry.activeSelectionChanged,false);
 return receipt.result.results.map(item=>{
  const entry=registry.entries.find(x=>x.identity.id===item.identity.id);assert(entry);
  assert.equal(H(entry.identity),H(item.identity));assert.equal(entry.fitKey,item.fitKey);
  const profile=pinAdaptiveProfile(item.profile.value);assert.equal(profile.ref,item.profile.ref);
  const denied=prepareExternalHandoff(profile,item.feedback,item.request.value,item.fit.trainerSha,()=>false);
  assert.equal(denied.status,'STOP');assert.equal(denied.descriptor.fitKey,item.fitKey);
  // Existing immutable cache replay is a separate technical reference, not a new fit grant.
  return {item,entry,descriptor:denied.descriptor};
 });
}
