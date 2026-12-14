import fs from 'node:fs';
import assert from 'node:assert/strict';
import {extendRoute,extendLearning} from './d0-route-learning-extension.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const overlay=read('./portfolio-pair-disposition.json');assert.equal(overlay.dispatch,false);
const domains=[];let negatives=0;
for(const [domain,fn] of [['transport',extendRoute],['education',extendLearning]]){
 const dir='../r55-'+domain+'/',rows=read(dir+'pilot-03-inputs.json'),worlds=read(dir+'pilot-03-host-worlds.json'),native=read(dir+'pilot-03-native-check.json');
 const held=new Set(overlay.domains.find(x=>x.domain===domain).heldCases),by=new Map(native.rows.map(x=>[x.id,x]));
 const train=rows.filter(x=>x.split==='train'&&!held.has(x.id)),artifacts=[],counts={},details={};let retainedFailureEvidence=0;
 for(const r of train){
  const n=by.get(r.id),w=worlds[r.id],a=fn(r,n.result,n.normalized,w);
  assert.equal(a.status,n.normalized.status);assert.deepEqual(a.evidence,n.normalized.evidence);
  assert.equal(a.authority,'NONE');assert.equal(a.publication,'DRAFT_ONLY');
  if(domain==='transport'){
   const f=a.extension.route;
   if(f){assert.equal(f.feasible,a.status==='COMPLETE');assert.equal(f.commitment,'NONE');assert.equal(f.feasibleArrival,f.feasible?f.nominalArrival:null);
    assert.equal(f.legs.length,r.task.request.route.length-1);
    if(!f.feasible){retainedFailureEvidence++;details[f.firstViolation]=(details[f.firstViolation]||0)+1;assert.equal(f.firstViolation,n.result.reason.code)}
   }
  }else{
   const f=a.extension.learning;
   if(f){assert.equal(f.grade,'NOT_ASSIGNED');assert.equal(f.prerequisiteReady,f.missing.length===0);
    assert(!Object.hasOwn(f,'answerKey'));if(a.status!=='COMPLETE'){retainedFailureEvidence++;assert.equal(f.answerCheck,null);details[n.result.reason.code]=(details[n.result.reason.code]||0)+1}
   }
  }
  counts[a.status]=(counts[a.status]||0)+1;artifacts.push(a);
 }
 const r=train.find(x=>by.get(x.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id];
 for(const receipt of [{...n.normalized,authority:'APPROVED'},{...n.normalized,evidence:{...n.normalized.evidence,worldDigest:'0'.repeat(64)}}]){
  assert.throws(()=>fn(r,n.result,receipt,w));negatives++;
 }
 const changed=structuredClone(w);
 if(domain==='transport')changed.tables.routes=[];
 else changed.tables.topics=[];
 assert.throws(()=>fn(r,n.result,n.normalized,changed));negatives++;
 domains.push({domain,cases:train.length,heldTrain:rows.filter(x=>x.split==='train'&&held.has(x.id)).length,counts,retainedFailureEvidence,details,artifacts});
}
assert.deepEqual(domains.map(x=>x.cases),[180,180]);
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_EVIDENCE_EXTENSION_TECHNICAL_PASS',cases:360,negativeFixtures:negatives,semanticScored:0,modelCalls:0,dispatch:false,qualification:'NOT_QUALIFIED',domains},null,2));
