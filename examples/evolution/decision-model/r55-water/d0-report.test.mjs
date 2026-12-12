import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderReport} from './d0-report.mjs';
const here=n=>new URL(n,import.meta.url),read=n=>JSON.parse(fs.readFileSync(here(n)));
const sha=n=>createHash('sha256').update(fs.readFileSync(here(n))).digest('hex');
const p=read('./d0-report-protocol.json');
for(const [n,z] of Object.entries(p.pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json');
const overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='water').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},languages={},categories={};
let distinctRelations=0,emptyDownstream=0;
for(const r of train){
 const n=by.get(r.id);assert(n&&n.sourceRowsUnchanged===true);
 const wd=digest(worlds[r.id]);const a=renderReport(r,n.result,n.normalized,wd);
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  assert.equal(a.relationSemantics.safety,'NOT_ASSESSED');
  assert.deepEqual(a.facts.similar,n.result.value.similar);assert.deepEqual(a.facts.downstream,n.result.value.downstream);
  if(digest(a.facts.similar)!==digest(a.facts.downstream))distinctRelations++;
  if(!a.facts.downstream.length)emptyDownstream++;
  categories[a.facts.category]=(categories[a.facts.category]||0)+1;
 }
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,180);assert.equal(Object.keys(counts).length,4);
const r=train.find(r=>by.get(r.id).normalized.status==='COMPLETE'),n=by.get(r.id),wd=digest(worlds[r.id]);
const u=train.find(r=>by.get(r.id).normalized.status==='UNKNOWN'),z=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,{...n.normalized,caseId:'other'},wd],
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,{...n.normalized,evidence:{...n.normalized.evidence,resultDigest:'0'.repeat(64)}},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,category:'other'}},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,downstream:['not-in-receipt']}},wd],
 [{...r,task:{...r.task,request:{...r.task.request,day:999999}}},n.result,n.normalized,wd],
 [u,z.result,{...z.normalized,facts:{sample:'S00'}},uw],
 [u,z.result,{...z.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderReport(a,b,c,d));negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_RELATION_REPORT_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,categories,distinctRelations,emptyDownstream,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Existing native receipts; world digest recomputed by test harness, not world contents exposed to renderer. No graph recomputation or source authentication; no drinking safety, semantic evaluation or product qualification.',artifacts},null,2));
