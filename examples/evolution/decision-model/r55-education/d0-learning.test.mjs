import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderLearning,verifyLearning} from './d0-learning.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-learning-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='education').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},languages={},readiness={},answerChecks={};
for(const r of train){
 const n=by.get(r.id),w=worlds[r.id];assert(n&&n.sourceUnchanged===true);
 assert.deepEqual(verifyLearning(r,w),n.result,r.id);
 const a=renderLearning(r,n.result,n.normalized,digest(w));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  const k=a.facts.ready?'ready':'missing';readiness[k]=(readiness[k]||0)+1;
  answerChecks[a.facts.answerCheck]=(answerChecks[a.facts.answerCheck]||0)+1;
 }
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,180);assert.equal(counts.COMPLETE,122);
const r=train.find(r=>by.get(r.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id],wd=digest(w);
const u=train.find(r=>by.get(r.id).result.status==='UNKNOWN'),z=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,grade:'PASS'}},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,ready:!n.result.value.ready}},wd],
 [r,{...n.result,value:{...n.result.value,missing:['not-in-syllabus']}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,questionId:'other'}},n.normalized,wd],
 [u,z.result,{...z.normalized,facts:{ready:true}},uw],
 [u,z.result,{...z.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderLearning(a,b,c,d));negativeFixtures++}
const cycle=structuredClone(w);cycle.tables.prerequisites.push([r.task.request.topic,r.task.request.topic]);
assert.equal(verifyLearning(r,cycle).reason.code,'PREREQUISITE_CYCLE');negativeFixtures++;
const missing=structuredClone(w);missing.tables.questions=missing.tables.questions.filter(q=>q[1]!==r.task.request.questionId);
assert.equal(verifyLearning(r,missing).reason.code,'QUESTION_UNRESOLVED');negativeFixtures++;
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_LEARNING_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,readiness,answerChecks,hostGraphReplays:train.length,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Frozen small synthetic syllabus graphs and integer answers. Independent host graph traversal on observed fixtures, not general bounded graph equivalence, real teaching assessment or independent semantic evaluation. Renderer receives only receipt and world digest.',artifacts},null,2));
