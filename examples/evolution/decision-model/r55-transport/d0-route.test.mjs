import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderRoute,verifyRoute} from './d0-route.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-route-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='transport').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},reasons={},languages={};let atCapacity=0,atDeadline=0;
for(const r of train){
 const n=by.get(r.id),w=worlds[r.id];assert(n&&n.sourceUnchanged===true);
 assert.deepEqual(verifyRoute(r,w),n.result,r.id);
 const a=renderRoute(r,n.result,n.normalized,digest(w));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  if(a.facts.capacity===r.task.request.load)atCapacity++;
  if(a.facts.arrival===r.task.request.deadline)atDeadline++;
 }else reasons[a.reasonCode]=(reasons[a.reasonCode]||0)+1;
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,180);assert.equal(counts.COMPLETE,82);
const r=train.find(r=>by.get(r.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id],wd=digest(w);
const u=train.find(r=>by.get(r.id).result.status==='UNKNOWN'),z=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,commitment:'BOOKED'}},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,distance:n.result.value.distance+1}},wd],
 [r,{...n.result,value:{...n.result.value,arrival:r.task.request.deadline+1}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,capacity:r.task.request.load-1}},n.normalized,wd],
 [u,z.result,{...z.normalized,facts:{distance:0}},uw],
 [u,z.result,{...z.normalized,status:'COMPLETE'},uw],
]){assert.throws(()=>renderRoute(a,b,c,d));negativeFixtures++}
const bad=structuredClone(w);bad.tables.routes=bad.tables.routes.filter(e=>e[0]!==r.task.request.route[0]||e[1]!==r.task.request.route[1]);
assert.equal(verifyRoute(r,bad).reason.code,'SEGMENT_UNRESOLVED');negativeFixtures++;
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_ROUTE_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,reasons,languages,atCapacity,atDeadline,independentArithmeticReplays:train.length,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Frozen synthetic directed table and revision v1 only; independent host-side arithmetic replay, not independent semantic evaluation or live route availability. Renderer receives only receipt and world digest.',artifacts},null,2));
