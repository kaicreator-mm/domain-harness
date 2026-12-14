import test from 'node:test';
import assert from 'node:assert/strict';
import {sha,projectPanel} from './prepare-prediction.mjs';
import {decide,fitCalibration,applyCalibration} from './calibrate-domain.mjs';
const profile={contracts:[{id:'maintenance.route',contextKeys:['utterance','prior'],requiredContextKeys:['utterance'],candidateIds:['inspect','repair','replace']}],abstainDefinition:'Ask if unclear'};
const choices=[{id:'inspect',definition:'Inspect'},{id:'repair',definition:'Repair'},{id:'replace',definition:'Replace'}];
const rows=['a','b','c'].map((id,i)=>({id,split:'calibration',family:'f'+i,sourceGroup:'s'+i,language:'en',input:{decisionId:'maintenance.route',goal:'Choose a route',context:{utterance:'same request',prior:'visible '+i},candidates:choices}}));
const refs=['inspect','repair','abstain'].map((target,i)=>({id:rows[i].id,status:'ACCEPTED',inputSha256:sha(JSON.stringify(rows[i].input)),target}));
const probabilities=(id)=>Object.fromEntries([...choices.map(c=>c.id),'abstain'].map(c=>[c,c===id?.valueOf()?0.85:0.05]));
const panel={split:'calibration',modelSha256:'m',profileSha256:'p',mode:'conditioned',rows:refs.map(r=>({id:r.id,normal:probabilities(r.target),reversed:probabilities(r.target)}))};
const policy={minCoverage:.7,maxAcceptedError:.1,minAmbiguousSafe:.9};
test('inference request has only decision-time state and typed choice, no expected or row metadata',()=>{
 const a=projectPanel(profile,rows,'calibration','conditioned'),b=projectPanel(profile,rows,'calibration','unconditioned');
 assert.deepEqual(Object.keys(a[0].normal).sort(),['questions','state']);
 assert.equal(JSON.parse(a[0].normal.state).context.prior,'visible 0');assert.deepEqual(JSON.parse(b[0].normal.state).context,{utterance:'same request'});
 assert.deepEqual(Object.keys(a[0].reversed.questions.choice.criteria),['replace','repair','inspect','abstain']);
 assert.throws(()=>projectPanel(profile,[{...rows[0],input:{...rows[0].input,context:{utterance:'x',prior:{expected:'inspect'}}}}],'calibration','conditioned'),/POST_OUTCOME/);
});
test('calibration uses both orders and refuses incorrect or incomplete predictions',()=>{
 const c=fitCalibration(rows,refs,panel,policy);
 assert.equal(c['maintenance.route'].status,'CALIBRATION_CANDIDATE');
 const bad={...panel,rows:panel.rows.map(p=>({...p,reversed:probabilities('replace')}))};
 assert.equal(fitCalibration(rows,refs,bad,policy)['maintenance.route'].status,'NO_FEASIBLE_POLICY');
 assert.throws(()=>fitCalibration(rows,refs,{...panel,rows:panel.rows.slice(1)},policy),/INCOMPLETE_PANEL/);
 assert.throws(()=>fitCalibration(rows,refs,{...panel,split:'independent-test'},policy),/CALIBRATION_ONLY/);
});
test('native probability mapping and ties fail safely',()=>{
 assert.equal(decide({inspect:.5,repair:.5,replace:0,abstain:0},['inspect','repair','replace','abstain'],{minConfidence:0,minMargin:0}),'abstain');
 assert.throws(()=>decide({inspect:.9,repair:.4,replace:0,abstain:0},['inspect','repair','replace','abstain'],{minConfidence:0,minMargin:0}),/NORMALIZATION/);
});
test('calibration policy is tied to checkpoint and mode',()=>{
 const c={status:'CALIBRATION_READY_NOT_QUALIFIED',modelSha256:'m',profileSha256:'p',mode:'conditioned',contracts:fitCalibration(rows,refs,panel,policy)};
 assert.deepEqual(applyCalibration(rows,panel,c).map(x=>x.normal),refs.map(x=>x.target));
 assert.throws(()=>applyCalibration(rows,{...panel,modelSha256:'other'},c),/CALIBRATION_IDENTITY/);
});
