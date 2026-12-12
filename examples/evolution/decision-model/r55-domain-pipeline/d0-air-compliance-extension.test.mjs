import fs from 'node:fs';
import assert from 'node:assert/strict';
import {extendAir,extendCompliance} from './d0-air-compliance-extension.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const overlay=read('./portfolio-pair-disposition.json');assert.equal(overlay.dispatch,false);
let negatives=0;const domains=[];
for(const d of ['air','compliance']){
 const dir='../r55-'+d+'/',rows=read(dir+'pilot-03-inputs.json'),native=read(dir+'pilot-03-native-check.json'),worlds=d==='compliance'?read(dir+'pilot-03-host-worlds.json'):null;
 const held=new Set(overlay.domains.find(x=>x.domain===d).heldCases),by=new Map(native.rows.map(x=>[x.id,x]));
 const train=rows.filter(x=>x.split==='train'&&!held.has(x.id)),counts={},artifacts=[];
 let bands=0,unverified=0,required=0,missing=0,pending=0,both=0,ready=0;
 const invoke=(r,n)=>d==='air'?extendAir(r,n.nativeResult,n.out):extendCompliance(r,n.result,n.normalized,worlds[r.id]);
 for(const r of train){
  const n=by.get(r.id),a=invoke(r,n),old=d==='air'?n.out:n.normalized;
  assert.equal(a.status,old.status);assert.equal(a.language,r.language);assert.deepEqual(a.evidence,old.evidence);
  assert.equal(a.authority,'NONE');assert.equal(a.publication,'DRAFT_ONLY');
  if(d==='air'){
   const {band,submittedObservation:s}=a.extension;
   if(a.status==='COMPLETE'){assert(band&&band.min<=band.index&&band.index<=band.max&&band.lowerInclusive&&band.upperInclusive);assert.equal(band.category,old.facts.category);bands++}
   else assert.equal(band,null);
   if(old.reasonCode==='AQI_FACT_UNRESOLVED'){assert(s&&s.verification==='UNRESOLVED'&&s.category===null);assert.equal(s.source,typeof r.task.request.observation.source==='string'?r.task.request.observation.source:null);unverified++}
   else assert.equal(s,null);
  }else{
   const f=a.extension.requirements;
   if(a.status==='COMPLETE'){
    assert(f&&f.certification==='NONE');required++;
    assert.equal(f.attachmentPresent,old.facts.missingAttachments.length===0);
    assert.equal(f.nextActions.includes('PROVIDE_REQUIRED_ATTACHMENT'),!f.attachmentPresent);
    assert.equal(f.nextActions.includes('OBTAIN_RECORDED_APPROVAL'),f.recordedApproval==='PENDING');
    assert.equal(f.nextActions.includes('SUBMIT_FOR_REVIEW'),f.readyForReview);
    if(!f.attachmentPresent)missing++;if(f.recordedApproval==='PENDING')pending++;
    if(!f.attachmentPresent&&f.recordedApproval==='PENDING')both++;
    if(f.readyForReview)ready++;
   }else assert.equal(f,null);
  }
  counts[a.status]=(counts[a.status]||0)+1;artifacts.push(a);
 }
 const r=train.find(x=>(by.get(x.id).out??by.get(x.id).normalized).status==='COMPLETE'),n=by.get(r.id),key=d==='air'?'out':'normalized';
 for(const bad of [{...n[key],authority:'APPROVED'},{...n[key],evidence:{...n[key].evidence,resultDigest:'0'.repeat(64)}}]){
  assert.throws(()=>invoke(r,{...n,[key]:bad}));negatives++;
 }
 if(d==='compliance'){
  const w=structuredClone(worlds[r.id]);w.tables.document_rules[0][0]='other';
  assert.throws(()=>extendCompliance(r,n.result,n.normalized,w));negatives++;
 }else{
  const changed=structuredClone(r);changed.task.request.observation.source='other';
  assert.throws(()=>invoke(changed,n));negatives++;
 }
 assert.equal(train.length,180);
 domains.push({domain:d,cases:train.length,counts,bands,unverified,required,missing,pending,both,ready,artifacts});
}
assert.deepEqual(domains.map(d=>[d.bands,d.unverified,d.required,d.ready]),[[92,32,0,0],[0,0,120,72]]);
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_EVIDENCE_EXTENSION_TECHNICAL_PASS',cases:360,negativeFixtures:negatives,newNativeCalls:0,semanticScored:0,modelCalls:0,dispatch:false,qualification:'NOT_QUALIFIED',domains},null,2));
