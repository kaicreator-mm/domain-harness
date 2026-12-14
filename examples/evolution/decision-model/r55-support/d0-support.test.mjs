import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderSupport,verifySupport} from './d0-support.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-support-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='support').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},languages={},states={};
let escalationCandidates=0,atThreshold=0,nonOpenAtOrAboveThreshold=0;
for(const r of train){
 const n=by.get(r.id),w=worlds[r.id];assert(n&&n.sourceUnchanged===true);
 assert.deepEqual(verifySupport(r,w),n.result,r.id);
 const a=renderSupport(r,n.result,n.normalized,digest(w));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  const f=a.facts;states[f.state]=(states[f.state]||0)+1;
  if(f.escalationCandidate)escalationCandidates++;
  if(f.elapsed===f.threshold)atThreshold++;
  if(f.state!=='OPEN'&&f.elapsed>=f.threshold){assert(!f.escalationCandidate);nonOpenAtOrAboveThreshold++}
 }
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,180);assert.equal(counts.COMPLETE,128);assert.equal(escalationCandidates,74);
const r=train.find(r=>by.get(r.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id],wd=digest(w);
const u=train.find(r=>by.get(r.id).result.status==='UNKNOWN'),z=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,externalCommitment:'PROMISED'}},wd],
 [r,{...n.result,value:{...n.result.value,escalationCandidate:!n.result.value.escalationCandidate}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,ticketId:'other'}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,threshold:0}},n.normalized,wd],
 [u,z.result,{...z.normalized,facts:{escalationCandidate:true}},uw],
 [u,z.result,{...z.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderSupport(a,b,c,d));negativeFixtures++}
const dup=structuredClone(w);dup.tables.tickets.push(dup.tables.tickets.find(t=>t[0]===r.task.request.ticketId));
assert.equal(verifySupport(r,dup).reason.code,'TICKET_UNRESOLVED');negativeFixtures++;
const missing=structuredClone(w);missing.tables.sla=[];
assert.equal(verifySupport(r,missing).reason.code,'POLICY_UNRESOLVED');negativeFixtures++;
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_SUPPORT_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,states,escalationCandidates,atThreshold,nonOpenAtOrAboveThreshold,hostReplays:train.length,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Frozen synthetic ticket tables and revision v1; host-side arithmetic and lookup replay, not live SLA, external commitment or independent semantic evaluation. Renderer receives only receipt and world digest.',artifacts},null,2));
