import fs from 'node:fs';
import assert from 'node:assert/strict';
import {extendOrder,extendEnergy} from './d0-evidence-extension.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const policies={normal:read('../../../native-domain-app/data/order-policy.json'),strict:read('../../../native-domain-app/data/order-policy-strict.json')};
// paths are relative to examples/evolution/decision-model/r55-domain-pipeline
const overlay=read('./portfolio-pair-disposition.json');assert.equal(overlay.dispatch,false);
const results=[];let negatives=0;
for(const [d,fn] of [['order',extendOrder],['energy',extendEnergy]]){
 const dir='../r55-'+d+'/',rows=read(dir+'pilot-03-inputs.json'),worlds=read(dir+'pilot-03-host-worlds.json'),native=read(dir+'pilot-03-native-check.json');
 const held=new Set(overlay.domains.find(x=>x.domain===d).heldCases),by=new Map(native.rows.map(x=>[x.id,x]));
 const train=rows.filter(x=>x.split==='train'&&!held.has(x.id)),artifacts=[],counts={};let incomplete=0,equalityCases=0,missingCases=0,duplicateCases=0,invalidCases=0;
 for(const r of train){
  const n=by.get(r.id),w=worlds[r.id],a=fn(r,n.result,n.normalized,w,policies);
  assert.equal(a.status,n.normalized.status);assert.deepEqual(a.evidence,n.normalized.evidence);
  assert.equal(a.authority,'NONE');assert.equal(a.publication,'DRAFT_ONLY');
  if(d==='order'){
   const f=a.extension.comparison;assert.equal(f.total,r.task.request.amounts.reduce((x,y)=>x+y,0));
   assert.equal(f.approval,'NOT_GRANTED');
   if(a.status==='UNKNOWN'){assert.equal(f.meetsMinimum,null);assert.equal(f.minimum,null);incomplete++}
   if(a.status==='REJECT'){assert(f.shortfall>0&&f.meetsMinimum===false)}
  }else{
   const f=a.extension.measurement;
   if(a.status==='COMPLETE'){assert(f&&f.totalWh===n.result.value.totalWh);if(f.equalitySlots.length)equalityCases++;assert(f.equalitySlots.every(x=>!f.exceedanceSlots.includes(x)))}
   if(f&&a.status!=='COMPLETE'){
    incomplete++;assert([f.totalWh,f.peakWh,f.exceedanceSlots,f.equalitySlots].every(x=>x===null));
    if(f.missingSlots.length)missingCases++;if(f.duplicateSlots.length)duplicateCases++;if(f.invalidSlots.length)invalidCases++;
   }
  }
  counts[a.status]=(counts[a.status]||0)+1;artifacts.push(a);
 }
 const r=train.find(x=>by.get(x.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id];
 for(const receipt of [{...n.normalized,authority:'APPROVED'},{...n.normalized,evidence:{...n.normalized.evidence,worldDigest:'0'.repeat(64)}}]){
  assert.throws(()=>fn(r,n.result,receipt,w,policies));negatives++;
 }
 if(d==='energy'){
  const changed=structuredClone(w);changed.tables.meter_readings.splice(0,1);
  assert.throws(()=>fn(r,n.result,n.normalized,changed,policies));negatives++;
 }
 results.push({domain:d,cases:train.length,heldTrain:rows.filter(x=>x.split==='train'&&held.has(x.id)).length,counts,incomplete,equalityCases,missingCases,duplicateCases,invalidCases,artifacts});
}
assert.deepEqual(results.map(x=>x.cases),[218,180]);
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_EVIDENCE_EXTENSION_TECHNICAL_PASS',cases:398,negativeFixtures:negatives,semanticScored:0,modelCalls:0,dispatch:false,qualification:'NOT_QUALIFIED',domains:results},null,2));
