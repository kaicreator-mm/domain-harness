import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
import {prepareDomainRun} from './compile-domain.mjs';
const hex=(x,n)=>typeof x==='string'&&x.length===n&&/^[a-f0-9]+$/.test(x);
const unchanged=['calibration/inputs.json','calibration/references.json','validation/inputs.json','validation/references.json','independent-test/inputs.json','independent-test/references.json','business/inputs.json','business/references.json','quality-policy.json','check-reference.mjs'];
const byId=rows=>{const m=new Map(rows.map(r=>[r.id,r]));assert.equal(m.size,rows.length,'DUPLICATE_ID');return m};
// The controller must verify the actual independent GitHub seal receipt and
// exact successor commit. This utility validates pinned content, not authority.
export function prepareSuccessorProfile({profileBytes,oldManifestBytes,newManifestBytes,oldInputBytes,oldReferenceBytes,newInputBytes,newReferenceBytes,proposalBytes,successorHead,profileId}){
 const old=JSON.parse(profileBytes),oldManifest=JSON.parse(oldManifestBytes),next=JSON.parse(newManifestBytes),proposals=JSON.parse(proposalBytes);
 assert.ok(hex(successorHead,40)&&successorHead!==old.referenceSeal.head&&typeof profileId==='string'&&profileId&&profileId!==old.id,'SUCCESSOR_IDENTITY');
 assert.equal(sha(oldManifestBytes),old.referenceSeal.manifestSha256,'OLD_MANIFEST');
 assert.ok(next.status==='SEALED_SCOPED'&&next.role==='OTHER_CONVERSATION_INDEPENDENT_DATA_AND_ORACLE_AUTHOR','SUCCESSOR_SEAL_REQUIRED');
 assert.deepEqual(next.predecessorSeal,{head:old.referenceSeal.head,manifestSha256:sha(oldManifestBytes)},'PREDECESSOR_SEAL');
 assert.equal(next.targetedProposalSha256,sha(proposalBytes),'PROPOSAL_PIN');
 assert.equal(next.qualityPolicySha256,old.referenceSeal.policySha256,'UNCHANGED_POLICY');
 for(const f of unchanged)assert.equal(next.files[f]?.sha256,oldManifest.files[f]?.sha256,'UNCHANGED_'+f);
 assert.equal(sha(oldInputBytes),old.referenceSeal.trainInputsSha256);assert.equal(sha(oldReferenceBytes),old.referenceSeal.trainReferencesSha256);
 assert.equal(sha(newInputBytes),next.files['train/inputs.json'].sha256);assert.equal(sha(newReferenceBytes),next.files['train/references.json'].sha256);
 const baseRows=byId(JSON.parse(oldInputBytes)),baseRefs=byId(JSON.parse(oldReferenceBytes)),rows=byId(JSON.parse(newInputBytes)),refs=byId(JSON.parse(newReferenceBytes)),queue=byId(proposals.rows);
 assert.ok(rows.size>baseRows.size&&refs.size===rows.size,'TRAIN_DELTA');
 for(const [id,row] of baseRows){assert.deepEqual(rows.get(id),row,'ORIGINAL_TRAIN_INPUT_CHANGED');assert.deepEqual(refs.get(id),baseRefs.get(id),'ORIGINAL_REFERENCE_CHANGED')}
 const acceptedFamilies=new Map();
 for(const [id,row] of rows){
  if(baseRows.has(id))continue;
  const p=queue.get(id);
  assert.ok(p&&row.split==='train'&&row.family===p.family&&row.sourceGroup===p.sourceGroup&&row.language===p.language&&row.sourceKind===p.sourceKind,'PROPOSAL_IDENTITY');
  assert.deepEqual(row.input,p.input,'PROPOSAL_INPUT_CHANGED');
  const ref=refs.get(id);assert.ok(ref?.status==='ACCEPTED'&&ref.synthetic===true&&typeof ref.reason==='string'&&ref.reason&&ref.inputSha256===sha(JSON.stringify(row.input)),'INDEPENDENT_REFERENCE');
  acceptedFamilies.set(row.family,(acceptedFamilies.get(row.family)??0)+1);
 }
 for(const [family,count] of acceptedFamilies)assert.equal(count,proposals.rows.filter(r=>r.family===family).length,'PARTIAL_FAMILY');
 const b=old.backend.config,stepsPerEpoch=n=>Math.ceil(Math.ceil(n/b.micro_batch)/b.grad_accum),baselineUpdates=stepsPerEpoch(baseRows.size)*b.epochs;
 const epochs=Math.max(1,Math.round(baselineUpdates/stepsPerEpoch(rows.size)));
 const profile={...old,id:profileId,referenceSeal:{head:successorHead,manifestSha256:sha(newManifestBytes),policySha256:old.referenceSeal.policySha256,trainInputsSha256:sha(newInputBytes),trainReferencesSha256:sha(newReferenceBytes)},backend:{...old.backend,config:{...b,epochs}}};
 const out=JSON.stringify(profile,null,2)+'\n';
 const prepared=prepareDomainRun(out,newInputBytes,newReferenceBytes);
 const updates=stepsPerEpoch(rows.size)*epochs;
 return {profileBytes:out,receipt:{schema:'dh-successor-training-preparation/v1',status:'PREPARED_NOT_TRAINED',profileSha256:sha(out),baselineRows:baseRows.size,newRows:rows.size,acceptedAddedRows:rows.size-baseRows.size,acceptedAddedFamilies:acceptedFamilies.size,baselineEpochs:b.epochs,epochs,baselineUpdates,plannedUpdates:updates,updateDelta:updates-baselineUpdates,trainSha256:prepared.plan.trainSha256,projectionRevision:profile.projectionRevision,independentSealAuthority:'CONTROLLER_MUST_VERIFY_ACTUAL_RECEIPT',quality:'NOT_QUALIFIED'}};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [p,om,nm,oi,or,ni,nr,q,head,id,out,receipt]=process.argv.slice(2);assert.ok(receipt);
 const result=prepareSuccessorProfile({profileBytes:readFileSync(p),oldManifestBytes:readFileSync(om),newManifestBytes:readFileSync(nm),oldInputBytes:readFileSync(oi),oldReferenceBytes:readFileSync(or),newInputBytes:readFileSync(ni),newReferenceBytes:readFileSync(nr),proposalBytes:readFileSync(q),successorHead:head,profileId:id});
 writeFileSync(out,result.profileBytes,{flag:'wx'});writeFileSync(receipt,JSON.stringify(result.receipt,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(result.receipt));
}
