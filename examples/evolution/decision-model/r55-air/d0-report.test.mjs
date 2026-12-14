import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {renderReport} from './d0-report.mjs';
const here=n=>new URL(n,import.meta.url);
const read=n=>JSON.parse(fs.readFileSync(here(n)));
const sha=n=>createHash('sha256').update(fs.readFileSync(here(n))).digest('hex');
const p=read('./d0-report-protocol.json');
for(const [n,z] of Object.entries(p.pins))assert.equal(sha(n),z,n);
const inputs=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='air').heldCases);
const by=new Map(native.rows.map(r=>[r.id,r])),rows=inputs.filter(r=>r.split==='train'&&!held.has(r.id));
const counts={},languages={},reasons={},artifacts=[];
for(const row of rows){
 const n=by.get(row.id);assert(n);
 const a=renderReport(row,n.nativeResult,n.out);
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY'&&a.text.length>0);
 assert.equal(a.status,n.out.status);assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;
 if(a.reasonCode)reasons[a.reasonCode]=(reasons[a.reasonCode]||0)+1;
 artifacts.push(a);
}
assert.equal(Object.keys(counts).length,5);
const r=rows.find(r=>by.get(r.id).out.status==='COMPLETE'),n=by.get(r.id);
const w=rows.find(r=>by.get(r.id).out.status==='WAIT'),v=by.get(w.id);
let negativeFixtures=0;
for(const [a,b,c] of [
 [r,n.nativeResult,{...n.out,caseId:'other'}],
 [r,n.nativeResult,{...n.out,authority:'APPROVED'}],
 [r,n.nativeResult,{...n.out,evidence:{...n.out.evidence,resultDigest:'0'.repeat(64)}}],
 [r,n.nativeResult,{...n.out,facts:{...n.out.facts,category:'GOOD'}}],
 [{...r,task:{...r.task,request:{...r.task.request,requestedDay:999999}}},n.nativeResult,n.out],
 [w,v.nativeResult,{...v.out,facts:{index:25}}],
 [w,v.nativeResult,{...v.out,reasonCode:'AQI_OBSERVATION_REQUIRED'}],
 [w,v.nativeResult,{...v.out,status:'COMPLETE'}],
]){assert.throws(()=>renderReport(a,b,c));negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_REPORT_TECHNICAL_PASS',trainCases:rows.length,heldTrainCases:inputs.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,reasons,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',artifacts},null,2));
