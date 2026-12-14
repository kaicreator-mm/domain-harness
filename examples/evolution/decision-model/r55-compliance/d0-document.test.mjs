import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderDocument,verifyDocument} from './d0-document.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-document-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='compliance').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},languages={};
let ready=0,missingAttachments=0,pendingApproval=0;
for(const r of train){
 const n=by.get(r.id),w=worlds[r.id];assert(n&&n.sourceUnchanged===true);
 assert.deepEqual(verifyDocument(r,w),n.result,r.id);
 const a=renderDocument(r,n.result,n.normalized,digest(w));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  const f=a.facts;if(f.readyForReview)ready++;
  if(f.missingAttachments.length)missingAttachments++;
  if(f.recordedApproval==='PENDING')pendingApproval++;
 }
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,180);assert.equal(counts.COMPLETE,120);assert.equal(ready,72);
const r=train.find(r=>by.get(r.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id],wd=digest(w);
const u=train.find(r=>by.get(r.id).result.status==='UNKNOWN'),z=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,certification:'GRANTED'}},wd],
 [r,{...n.result,value:{...n.result.value,readyForReview:!n.result.value.readyForReview}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,documentId:'other'}},n.normalized,wd],
 [u,z.result,{...z.normalized,facts:{readyForReview:true}},uw],
 [u,z.result,{...z.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderDocument(a,b,c,d));negativeFixtures++}
const key=w.tables.documents.find(x=>x[0]===r.task.request.documentId)[1];
for(const [change,code] of [
 [x=>delete x.files[key],'DOCUMENT_OR_RULE_UNRESOLVED'],
 [x=>x.files[key]='{invalid','FILE_INVALID'],
 [x=>x.files[key].documentId='other','DOCUMENT_IDENTITY_MISMATCH'],
 [x=>delete x.files[key].owner,'REQUIRED_FIELD_MISSING']
]){const copy=structuredClone(w);change(copy);assert.equal(verifyDocument(r,copy).reason.code,code);negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_DOCUMENT_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,readyForReview:ready,missingAttachments,pendingApproval,hostReplays:train.length,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Frozen synthetic documents and revision v1. Host-side identity, field and attachment replay, not legal compliance, source authentication, real approval or certification. Renderer consumes receipt and world digest only.',artifacts},null,2));
