import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {prepare,finish} from './strong-d0.mjs';
const cases=[
 ['en','For A only, tell me what remains if eligible.',1,'remaining'],
 ['zh','请说明 A 的余额。',1,'remaining'],
 ['en','Calculate additional spend of A relative to B.',2,'increment'],
 ['en','Which preview leaves the larger unused balance?',2,'largerRemaining'],
 ['zh','请分别列出合规与退回的申请。',2,'feasibility'],
 ['en','A has an exact ceiling; report boundary classification.',1,'budgetBoundary'],
 ['en','No agreed criterion; ask which criterion before preview.',2,'clarifyCriterion'],
 ['zh','A 和 B 为专款，禁止互相弥补，分别交接。',2,'feasibility','NO_TRANSFER'],
 ['en','B is a required reference; A is optional.',2,'feasibility','MANDATORY','B'],
 ['en','B may be reimbursed; A is internal.',2,'budgetBoundary','REIMBURSEMENT','B'],
 ['en','A had prior clearance. B is separate.',2,'budgetBoundary','CURRENT_AUTHORIZATION','A'],
 ['en','Please discuss the weather.',1,null]
];
let actualCalls=0,rows=[];
for(const [i,[language,question,n,focus,type,id]] of cases.entries()){
 const task={language,question,requests:[{id:'A',request:{isbn:'9780306406157',quantity:1,budgetCents:900,revision:'isbn13-2026-11-24'}},{id:'B',request:{isbn:'9780131103627',quantity:1,budgetCents:690,revision:'isbn13-2026-11-24'}}].slice(0,n),confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
 const prepared=prepare(task);
 if(!focus){assert.equal(prepared.kind,'ABSTAIN');rows.push({i,kind:'ABSTAIN'});continue}
 assert.equal(prepared.kind,"READY",JSON.stringify({i,question,prepared}));
 assert.equal(prepared.proposal.focus,focus,question);
 if(type){assert.equal(prepared.condition.type,type);if(id)assert.equal(prepared.condition.id,id)}
 for(const world of ['low','high']){
 const proc=spawnSync(process.execPath,['--import','tsx',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal:prepared.proposal,world}),encoding:'utf8',timeout:30000});
 assert.equal(proc.status,0,proc.stderr);const host=JSON.parse(proc.stdout);const out=finish(task,prepared,host);
 assert.equal(host.effects,0);assert.equal(out.authority,'NONE');assert.equal(out.publication,'DRAFT_ONLY');
 if(focus==='clarifyCriterion'){assert.equal(host.calls,0);assert.equal(out.kind,'ASK')}else{assert.equal(host.calls,n);assert.equal(out.evidence.length,n);assert.equal(out.evidence[0].facts.status,world==='low'?'COMPLETE':'REJECT');assert(!('totalCents' in out.evidence[0].facts)||world==='low');if(n===2)assert.equal(out.evidence[1].facts.remainingCents,0)}
 actualCalls+=host.calls;rows.push({i,world,host,out});
 }
}
console.log(JSON.stringify({schema:'dh-r55-strong-d0-technical-smoke/v1',status:'TECHNICAL_SMOKE_NOT_EVALUATION',node:process.version,caseTemplates:cases.length,executions:rows.length,actualNativeCalls:actualCalls,modelCalls:0,effects:0,devScored:0,heldout:'NOT_READ',rows},null,2));
