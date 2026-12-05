import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtemp,mkdir,writeFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {sha} from './prepare-prediction.mjs';
import {parseSystemOne,inferPanel} from './infer-systemone.mjs';
import {checkpointInventory,checkpointIdentity,buildFloatCandidate} from './build-model-candidate.mjs';
import {makeReviewQueue} from './build-review-queue.mjs';
const req={state:'visible context',questions:{choice:{type:'choice',instructions:'Choose',criteria:{a:'A',b:'B',abstain:'Ask'}}}};
const response={answers:{choice:{type:'choice',choice:'a',probabilities:{a:.8,b:.1,abstain:.1}}}};
test('SystemOne actual protocol contract maps stable IDs, rejects incomplete scores',async()=>{
 assert.deepEqual(parseSystemOne(req,response),{a:.8,b:.1,abstain:.1});
 assert.throws(()=>parseSystemOne(req,{answers:{choice:{...response.answers.choice,probabilities:{a:1}}}}),/CONTRACT/);
 assert.throws(()=>parseSystemOne(req,{answers:{choice:{...response.answers.choice,choice:'b'}}}),/CHOICE_ID/);
 const p={schema:'dh-decision-prediction-input/v1',profileSha256:'p',inputSha256:'i',split:'calibration',mode:'conditioned',rows:[{id:'row',normal:req,reversed:req}]};
 const seen=[];const result=await inferPanel(p,'a'.repeat(64),async r=>{seen.push(r);return response});
 assert.equal(seen.length,2);assert.equal(result.trace.length,2);assert.equal(result.rows[0].normal.a,.8);assert.equal(result.status,'INFERENCE_COMPLETED_NOT_QUALIFIED');
 await assert.rejects(inferPanel(p,'a'.repeat(64),async()=>({})),/CONTRACT/);
});
test('candidate inventory proves checkpoint bytes and binds plan, calibration, root and fallback',async()=>{
 const dir=await mkdtemp(join(tmpdir(),'dh-candidate-'));
 try{
  await mkdir(join(dir,'tokenizer'));for(const p of ['model.safetensors','tokenizer/tokenizer.json','rl_agent_config.json'])await writeFile(join(dir,p),p);
  const files=await checkpointInventory(dir),modelSha256=checkpointIdentity(files);
  const profile={projectionRevision:'1',contracts:[{id:'d'}],referenceSeal:{policySha256:'policy'}},profileBytes=JSON.stringify(profile);
  const plan={schema:'dh-domain-train-plan/v1',profileSha256:sha(profileBytes),trainSha256:'train',contracts:['d'],backend:{kind:'laya-native',trainerSha256:'trainer',baseWeightsSha256:'base'}},planBytes=JSON.stringify(plan);
  const receipt={status:'DOMAIN_TRAIN_RELOAD_PASS_NOT_QUALIFIED',quality:'NOT_QUALIFIED',adopted:false,plan_sha256:sha(planBytes),profile_sha256:sha(profileBytes),train_sha256:'train',actual_updates:1,planned_updates:1,skipped_updates:0,changed_tensors:1,finite:true,reload_finite:true,trainer_sha256:'trainer',runner_sha256:'a'.repeat(64),base_files:{'model.safetensors':'base'},checkpoint_files:Object.fromEntries(files.map(f=>[f.path,f.sha256]))};
  const calibration={status:'CALIBRATION_READY_NOT_QUALIFIED',modelSha256,profileSha256:sha(profileBytes),mode:'conditioned',policySha256:'policy',contracts:{d:{}}};
  const args={profileBytes,planBytes,receiptBytes:JSON.stringify(receipt),calibrationBytes:JSON.stringify(calibration),checkpointDir:dir,rootContractRef:'root/v1',baselineRef:'base/v1'};
  const c=await buildFloatCandidate(args);assert.equal(c.status,'CANDIDATE_NOT_QUALIFIED');assert.equal(c.modelSha256,modelSha256);assert.equal(c.adopted,false);
  await assert.rejects(buildFloatCandidate({...args,calibrationBytes:JSON.stringify({...calibration,modelSha256:'wrong'})}),/CALIBRATION_IDENTITY/);
  await writeFile(join(dir,'model.safetensors'),'changed');await assert.rejects(buildFloatCandidate(args),/CHECKPOINT_READBACK/);
 }finally{await rm(dir,{recursive:true,force:true})}
});
test('execution observation never becomes gold or a proposed target',()=>{
 const profile={id:'d',contracts:[{id:'d',contextKeys:['utterance'],requiredContextKeys:['utterance']}]};
 const evidence={schema:'dh-decision-evidence/v1',states:[{id:'x',labelStatus:'UNLABELED',split:'unassigned',sourceFamily:'f',input:{decisionId:'d',goal:'Choose',context:{utterance:'yes'},candidates:[]},observations:[{runRef:'r',occurrenceRef:'o',evidenceDigest:'a'.repeat(64),originalChoice:'a',terminal:'COMPLETE'}]}]};
 const q=makeReviewQueue(profile,evidence);assert.equal(q.supervisedLabels,0);assert.equal(q.items[0].reviewStatus,'UNLABELED');assert.equal('target'in q.items[0],false);assert.equal('originalChoice'in q.items[0].evidenceRefs[0],false);
 assert.throws(()=>makeReviewQueue(profile,{...evidence,states:[{...evidence.states[0],labelStatus:'ACCEPTED'}]}),/EVIDENCE_STATE/);
});
