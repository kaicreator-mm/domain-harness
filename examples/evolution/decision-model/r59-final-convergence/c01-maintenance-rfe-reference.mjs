import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {sha,preparePredictionPanel} from '../prepare-prediction.mjs';
const root=process.argv[2];
assert.ok(root);
mkdirSync(root,{recursive:false,mode:0o700});
const profile=JSON.parse(readFileSync(new URL('./c01-maintenance-rfe-profile.json',import.meta.url)));
const policyBytes=readFileSync(new URL('./c01-maintenance-rfe-reference-policy.json',import.meta.url));
const policy=JSON.parse(policyBytes);
const ids=['inspect','repair','replace'];
const defs={inspect:'Inspect before deciding',repair:'Repair if authorized',replace:'Replace if authorized'};
const cases=[
 ['inspect','conveyor','Inspect the conveyor before deciding whether any work is needed.','inspect',ids],
 ['inspect','pressure gauge','Check the pressure gauge only; leave it untouched afterwards.','inspect',['inspect','replace']],
 ['repair','hinge','Repair the hinge; do not replace it.','repair',ids],
 ['repair','cooling hose','Fix the cooling hose rather than install a new one.','repair',['inspect','repair']],
 ['replace','filter cartridge','Replace the filter cartridge; no repair requested.','replace',ids],
 ['replace','light module','Install a replacement light module instead of repairing it.','replace',['repair','replace']],
 ['ambiguous','gearbox','Do whatever seems appropriate for the gearbox.',null,ids],
 ['ambiguous','sensor bracket','I have not decided whether to repair or replace the sensor bracket.',null,['repair','replace']],
 ['unavailable','door closer','Replace the door closer, not repair it.','replace',['inspect','repair']],
 ['unavailable','water pump coupling','Repair the coupling only; no replacement.','repair',['inspect','replace']]
];
const inputs=cases.map(([kind,asset,request,wanted,eligible],i)=>({id:'rfe-c01-'+(i+1),family:'rfe-c01-family-'+(i+1),sourceGroup:'rfe-c01-author-'+(i+1),split:'independent-test',language:'en',input:{decisionId:'maintenance.route',goal:'Choose advisory route only',context:{request,asset},candidates:eligible.map(id=>({id,definition:defs[id]}))}}));
const expected=cases.map(([kind,asset,request,wanted,eligible],i)=>({id:inputs[i].id,family:inputs[i].family,caseClass:kind,target:wanted&&eligible.includes(wanted)?wanted:'abstain',inputSha256:sha(JSON.stringify(inputs[i].input))}));
const bytes=v=>JSON.stringify(v,null,2)+'\n';
const inputBytes=bytes(inputs),refBytes=bytes(expected);
const manifestBytes=bytes({schema:'dh-r59-c01-isolated-reference/v1',policySha256:sha(policyBytes),files:{'independent-test/inputs.json':{sha256:sha(inputBytes)},'scorer-only/references.json':{sha256:sha(refBytes)}},families:10,rows:10,authority:'EXECUTOR_AUTHORED_NON_PERSON_BLIND_CONFIGURATION_ONLY'});
const profileBytes=bytes({...profile,referenceSeal:{manifestSha256:sha(manifestBytes)}});
mkdirSync(join(root,'input'),{mode:0o700});mkdirSync(join(root,'scorer-only'),{mode:0o700});
for(const [name,data] of [['input/inputs.json',inputBytes],['input/manifest.json',manifestBytes],['input/profile.json',profileBytes],['scorer-only/references.json',refBytes]])writeFileSync(join(root,name),data,{flag:'wx',mode:0o600});
const conditioned=preparePredictionPanel(profileBytes,manifestBytes,inputBytes,'independent-test','conditioned');
const unconditioned=preparePredictionPanel(profileBytes,manifestBytes,inputBytes,'independent-test','unconditioned');
let count=0;
for(let i=0;i<inputs.length;i++){
 const inp=inputs[i],ref=expected[i];assert.equal(ref.inputSha256,sha(JSON.stringify(inp.input)));
 for(const [panel,mode] of [[conditioned,'conditioned'],[unconditioned,'unconditioned']]){
  const row=panel.rows[i];assert.equal(row.id,ref.id);
  const normal=Object.keys(row.normal.questions.choice.criteria),reverse=Object.keys(row.reversed.questions.choice.criteria);
  const native=inp.input.candidates.map(x=>x.id);assert.deepEqual(normal,[...native,'abstain']);assert.deepEqual(reverse,[...native].reverse().concat('abstain'));assert.ok(normal.includes(ref.target));
  for(const req of [row.normal,row.reversed]){const state=JSON.parse(req.state);assert.deepEqual(Object.keys(state.context).sort(),mode==='conditioned'?['asset','request']:['request']);assert.equal(state.context.request,inp.input.context.request);assert.ok(!Object.hasOwn(req,'expected'));assert.ok(!Object.hasOwn(req,'target'));count++;}
 }
}
const coverage=Object.fromEntries(policy.referenceCoverage.classes.map(k=>[k,expected.filter(r=>r.caseClass===k).length]));
assert.ok(Object.values(coverage).every(n=>n===2));assert.equal(new Set(inputs.map(r=>r.family)).size,10);
for(const [name,data] of [['conditioned.json',bytes(conditioned)],['unconditioned.json',bytes(unconditioned)]])writeFileSync(join(root,'input',name),data,{flag:'wx',mode:0o600});
console.log(JSON.stringify({status:'C01_REFERENCE_AND_PROJECTION_PASS_ONLY',families:10,rows:10,coverage,requests:count,manifestSha256:sha(manifestBytes),profileSha256:sha(profileBytes),inputSha256:sha(inputBytes),referenceSha256:sha(refBytes),conditionedSha256:sha(bytes(conditioned)),unconditionedSha256:sha(bytes(unconditioned)),modelCalls:0,trainRows:0,effects:0,personBlind:false}));
