import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderPlan,verifyPlan} from './d0-plan.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-plan-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);const held=new Set(overlay.domains.find(x=>x.domain==='workshop').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},languages={};
let verifiedPlans=0,closedWindowPlans=0;
for(const r of train){
 const n=by.get(r.id);assert(n);const a=renderPlan(r,n.result,n.normalized,digest(worlds[r.id]));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');assert.equal(Object.hasOwn(a,'timeline'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){verifiedPlans++;assert.equal(a.facts.dispatch,'NOT_GRANTED');if(Object.values(r.task.request.policy.closed).some(v=>v.length))closedWindowPlans++}
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,220);assert.equal(verifiedPlans,122);
const r=train.find(r=>by.get(r.id).result.status==='COMPLETE'),n=by.get(r.id),q=r.task.request,v=n.result.value,wd=digest(worlds[r.id]);
const t=q.tasks.find(t=>t.after.length),first=t.after[0],same=q.tasks.filter(x=>x.machine===t.machine);
let negativeFixtures=0;
for(const fn of [
 ()=>renderPlan(r,n.result,{...n.normalized,authority:'APPROVED'},wd),
 ()=>renderPlan(r,n.result,n.normalized,'0'.repeat(64)),
 ()=>renderPlan(r,n.result,{...n.normalized,facts:{...n.normalized.facts,dispatch:'GRANTED'}},wd),
 ()=>verifyPlan(q,{...v,makespan:v.makespan+1}),
 ()=>verifyPlan(q,{...v,starts:{...v.starts,[t.id]:v.starts[first]}}),
 ()=>verifyPlan(q,{...v,starts:{...v.starts,[same[1].id]:v.starts[same[0].id]}}),
 ()=>verifyPlan({...q,policy:{...q.policy,closed:{...q.policy.closed,[t.machine]:[v.starts[t.id]]}}},v),
 ()=>verifyPlan(q,{...v,impact:['not-a-task']}),
 ()=>verifyPlan(q,{...v,revision:'other'}),
]){assert.throws(fn);negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_PLAN_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,verifiedPlans,closedWindowPlans,negativeFixtures,newSolverCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',artifacts},null,2));
