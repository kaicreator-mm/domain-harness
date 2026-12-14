import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {createReadStream,readFileSync,readdirSync,lstatSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {pathToFileURL} from 'node:url';
import {sha} from './prepare-prediction.mjs';
const hex=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const fileHash=async p=>{const h=createHash('sha256');for await(const chunk of createReadStream(p))h.update(chunk);return h.digest('hex')};
export async function checkpointInventory(dir){
 const entries=[];
 async function walk(relative){
  for(const name of readdirSync(join(dir,relative)).sort()){
   assert.ok(name!=='.cache'&&!name.includes('\\'),'CHECKPOINT_PATH');
   const path=relative?relative+'/'+name:name,full=join(dir,path),st=lstatSync(full);
   if(st.isDirectory())await walk(path);
   else {assert.ok(st.isFile()&&!st.isSymbolicLink(),'CHECKPOINT_REGULAR_FILE');entries.push({path,bytes:st.size,sha256:await fileHash(full)})}
  }
 }
 assert.ok(lstatSync(dir).isDirectory(),'CHECKPOINT_DIRECTORY');await walk('');
 assert.ok(entries.length>0);return entries.sort((a,b)=>a.path<b.path?-1:a.path>b.path?1:0);
}
export function checkpointIdentity(entries){return sha(JSON.stringify(entries))}
export async function buildFloatCandidate({profileBytes,planBytes,receiptBytes,calibrationBytes,checkpointDir,rootContractRef,baselineRef}){
 const profile=JSON.parse(profileBytes),plan=JSON.parse(planBytes),receipt=JSON.parse(receiptBytes),cal=JSON.parse(calibrationBytes);
 assert.ok(typeof rootContractRef==='string'&&rootContractRef&&typeof baselineRef==='string'&&baselineRef,'ROOT_BASELINE_IDENTITY');
 assert.ok(plan.schema==='dh-domain-train-plan/v1'&&plan.profileSha256===sha(profileBytes),'PLAN_PROFILE');
 assert.ok(receipt.status==='DOMAIN_TRAIN_RELOAD_PASS_NOT_QUALIFIED'&&receipt.quality==='NOT_QUALIFIED'&&receipt.adopted===false&&receipt.plan_sha256===sha(planBytes)&&receipt.profile_sha256===sha(profileBytes)&&receipt.train_sha256===plan.trainSha256,'TRAIN_RECEIPT_IDENTITY');
 assert.ok(Number.isSafeInteger(receipt.actual_updates)&&receipt.actual_updates>0&&receipt.actual_updates===receipt.planned_updates&&receipt.skipped_updates===0&&receipt.changed_tensors>0&&receipt.finite===true&&receipt.reload_finite===true,'TRAIN_RECEIPT_NOT_PROVEN');
 assert.equal(receipt.trainer_sha256,plan.backend.trainerSha256,'TRAINER_IDENTITY');
 assert.equal(receipt.base_files?.['model.safetensors'],plan.backend.baseWeightsSha256,'BASE_IDENTITY');
 assert.ok(hex(receipt.runner_sha256),'RUNNER_IDENTITY');
 assert.deepEqual(plan.contracts,profile.contracts.map(c=>c.id),'CONTRACT_SCOPE');
 const files=await checkpointInventory(checkpointDir),digest=checkpointIdentity(files);
 assert.ok(files.some(f=>f.path==='model.safetensors')&&files.some(f=>f.path==='tokenizer/tokenizer.json')&&files.some(f=>f.path==='rl_agent_config.json'),'CHECKPOINT_COMPONENTS');
 assert.deepEqual(Object.fromEntries(files.map(f=>[f.path,f.sha256])),receipt.checkpoint_files,'CHECKPOINT_READBACK');
 assert.ok(cal.status==='CALIBRATION_READY_NOT_QUALIFIED'&&cal.modelSha256===digest&&cal.profileSha256===sha(profileBytes)&&cal.mode==='conditioned'&&cal.policySha256===profile.referenceSeal.policySha256,'CALIBRATION_IDENTITY');
 assert.deepEqual(Object.keys(cal.contracts).sort(),[...plan.contracts].sort(),'CALIBRATION_SCOPE');
 return {schema:'dh-domain-model-candidate/v1',status:'CANDIDATE_NOT_QUALIFIED',quality:'NOT_QUALIFIED',adopted:false,rootContractRef,baselineRef,profileSha256:sha(profileBytes),planSha256:sha(planBytes),receiptSha256:sha(receiptBytes),calibrationSha256:sha(calibrationBytes),referenceSeal:profile.referenceSeal,projectionRevision:profile.projectionRevision,contracts:plan.contracts,backend:plan.backend.kind,representation:'native-float-checkpoint',modelSha256:digest,files,bytes:files.reduce((n,f)=>n+f.bytes,0)};
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
 const [profile,plan,receipt,calibration,checkpointDir,rootContractRef,baselineRef,out]=process.argv.slice(2);
 assert.ok(profile&&plan&&receipt&&calibration&&checkpointDir&&rootContractRef&&baselineRef&&out);
 const candidate=await buildFloatCandidate({profileBytes:readFileSync(profile),planBytes:readFileSync(plan),receiptBytes:readFileSync(receipt),calibrationBytes:readFileSync(calibration),checkpointDir,rootContractRef,baselineRef});
 writeFileSync(out,JSON.stringify(candidate,null,2)+'\n',{flag:'wx'});
 console.log(JSON.stringify({status:candidate.status,modelSha256:candidate.modelSha256,bytes:candidate.bytes}));
}
