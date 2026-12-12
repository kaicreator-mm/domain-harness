import fs from 'node:fs';
import assert from 'node:assert/strict';
import {extendInventory,extendWorkshop} from './d0-workshop-inventory-extension.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const overlay=read('./portfolio-pair-disposition.json');assert.equal(overlay.dispatch,false);
const domains=[];let negativeFixtures=0;
for(const [domain,fn] of [['workshop',extendWorkshop],['inventory',extendInventory]]){
 const dir='../r55-'+domain+'/',rows=read(dir+'pilot-03-inputs.json'),worlds=read(dir+'pilot-03-host-worlds.json'),native=read(dir+'pilot-03-native-check.json');
 const held=new Set(overlay.domains.find(x=>x.domain===domain).heldCases),by=new Map(native.rows.map(x=>[x.id,x]));
 const train=rows.filter(x=>x.split==='train'&&!held.has(x.id)),counts={},details={};
 const inc=k=>details[k]=(details[k]||0)+1;
 for(const r of train){
  const n=by.get(r.id),a=fn(r,n.result,n.normalized,worlds[r.id]);
  assert.equal(a.status,n.normalized.status);assert.deepEqual(a.evidence,n.normalized.evidence);
  assert.equal(a.authority,'NONE');assert.equal(a.publication,'DRAFT_ONLY');assert.equal(a.language,r.language);
  counts[a.status]=(counts[a.status]||0)+1;
  if(domain==='inventory'){
   const f=a.extension.inventory;
   if(f){assert.equal(f.reservation,'NOT_GRANTED');assert.equal(f.permissionConsumed,null);
    if(f.recordState==='ABSENT'){assert.equal(f.stock,null);inc('absent')}
    else{assert.equal(f.stock,n.normalized.facts.stock);inc(f.stock===0?'zero':'positive')}
   }else assert(!['COMPLETE','STOCK_UNKNOWN'].includes(n.result.reason?.code??n.result.status));
  }else{
   const f=a.extension.schedule;
   if(f){assert.equal(f.dispatch,'NOT_GRANTED');inc(f.disposition);
    if(f.disposition==='FEASIBLE_DRAFT'){assert.equal(f.timeline.length,6);assert.deepEqual(f.closed,r.task.request.policy.closed);assert.equal(f.makespan,n.result.value.makespan)}
    else{assert.equal(f.timeline,null);if(f.budget){assert.equal(f.budget.actualConsumption,null);assert(Object.values(f.budget.shortfall).every(v=>v===null||v>=0));}}
   }else assert.notEqual(a.status,'COMPLETE');
  }
 }
 const r=train.find(x=>by.get(x.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id];
 for(const bad of [{...n.normalized,authority:'APPROVED'},{...n.normalized,evidence:{...n.normalized.evidence,worldDigest:'0'.repeat(64)}}]){
  assert.throws(()=>fn(r,n.result,bad,w));negativeFixtures++;
 }
 assert.throws(()=>fn(r,n.result,n.normalized,{...w,unexpected:true}));negativeFixtures++;
 assert.equal(train.length,220);
 assert.equal(counts.COMPLETE,domain==='workshop'?122:162);
 domains.push({domain,cases:train.length,counts,details});
}
assert.equal(domains[1].details.zero,22);assert(domains[1].details.absent>0);
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_EVIDENCE_EXTENSION_TECHNICAL_PASS',cases:440,negativeFixtures,domains,newNativeCalls:0,semanticScored:0,modelCalls:0,dispatch:false,qualification:'NOT_QUALIFIED'},null,2));
