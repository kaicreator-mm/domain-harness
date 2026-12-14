import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderOrder} from './d0-order.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
const protocol=read('./d0-order-protocol.json');
for(const [n,z] of Object.entries(protocol.pins))assert.equal(sha(n),z,n);
const policies={normal:read('../../../native-domain-app/data/order-policy.json'),strict:read('../../../native-domain-app/data/order-policy-strict.json')};
assert.deepEqual(policies,{normal:{id:'order-policy-allow',minimumTotal:10},strict:{id:'order-policy-strict',minimumTotal:11}});
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='order').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},modes={},languages={};
let exactMinimum=0,oneBelow=0,hypotheticalComplete=0;
for(const r of train){
 const n=by.get(r.id);assert(n);
 const a=renderOrder(r,n.result,n.normalized,digest(worlds[r.id]),policies);
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  assert.equal(a.facts.approval,'NOT_GRANTED');
  if(a.facts.total===a.minimumTotal)exactMinimum++;
  if(a.facts.hypothetical)hypotheticalComplete++;
 }
 if(a.reasonCode==='ORDER_POLICY_THRESHOLD'&&r.task.request.amounts.reduce((a,b)=>a+b,0)===policies[r.task.request.policy].minimumTotal-1)oneBelow++;
 counts[a.status]=(counts[a.status]||0)+1;modes[a.policyMode]=(modes[a.policyMode]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,218);assert.equal(counts.COMPLETE,131);assert.equal(hypotheticalComplete,31);
assert.equal(rows.filter(r=>r.split==='train'&&held.has(r.id)).length,2);
const r=train.find(r=>by.get(r.id).normalized.status==='COMPLETE'),n=by.get(r.id),wd=digest(worlds[r.id]);
const s=train.find(r=>by.get(r.id).normalized.facts?.hypothetical),v=by.get(s.id),sw=digest(worlds[s.id]);
const u=train.find(r=>by.get(r.id).normalized.status==='UNKNOWN'),q=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,approval:'GRANTED'}},wd],
 [r,{...n.result,value:{...n.result.value,total:n.result.value.total+1}},n.normalized,wd],
 [s,v.result,{...v.normalized,facts:{...v.normalized.facts,hypothetical:false}},sw],
 [s,{...v.result,value:{...v.result.value,policyId:policies.normal.id}},v.normalized,sw],
 [{...r,task:{...r.task,request:{...r.task.request,amounts:[0]}}},n.result,n.normalized,wd],
 [u,q.result,{...q.normalized,facts:{total:0}},uw],
 [u,q.result,{...q.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderOrder(a,b,c,d,policies));negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_ORDER_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:2,counts,modes,languages,exactMinimum,oneBelow,hypotheticalComplete,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Frozen fixture policy files and historical native receipts, integer amounts only. Recomputed totals and thresholds, no source authentication, policy mutation, order approval or independent semantic evaluation.',artifacts},null,2));
