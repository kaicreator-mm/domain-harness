import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderFulfillment} from './d0-fulfillment.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-fulfillment-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='inventory').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},actions={},languages={};
for(const r of train){
 const n=by.get(r.id);assert(n);
 const a=renderFulfillment(r,n.result,n.normalized,digest(worlds[r.id]));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  assert.equal(a.facts.reservation,'NOT_GRANTED');
  assert.equal(a.facts.shortage+a.facts.possiblePartial,r.task.request.quantity);
 }
 counts[a.status]=(counts[a.status]||0)+1;actions[a.action]=(actions[a.action]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,220);assert.equal(counts.COMPLETE,162);
assert.equal(actions.REPORT_FULL_QUANTITY_POSSIBLE,88);assert.equal(actions.REPORT_PARTIAL_POSSIBLE,52);assert.equal(actions.REPORT_NO_STOCK,22);
const r=train.find(r=>by.get(r.id).normalized.status==='COMPLETE'),n=by.get(r.id),wd=digest(worlds[r.id]);
const u=train.find(r=>by.get(r.id).normalized.status==='UNKNOWN'),v=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,reservation:'GRANTED'}},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,shortage:999}},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,possiblePartial:999}},wd],
 [{...r,task:{...r.task,request:{...r.task.request,quantity:0}}},n.result,n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,resource:'foreign:C'}},n.normalized,wd],
 [u,v.result,{...v.normalized,facts:{stock:0}},uw],
 [u,v.result,{...v.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderFulfillment(a,b,c,d));negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_FULFILLMENT_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,actions,languages,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Existing synthetic stock receipts; quantities independently recomputed from snapshot, no fresh stock lookup or reservation. Host supplies verified world digest; not source authentication or independent semantic evaluation.',artifacts},null,2));
