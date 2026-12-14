import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
import {renderEnergy,verifyEnergy} from './d0-energy.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const sha=n=>createHash('sha256').update(fs.readFileSync(new URL(n,import.meta.url))).digest('hex');
for(const [n,z] of Object.entries(read('./d0-energy-protocol.json').pins))assert.equal(sha(n),z,n);
const rows=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json'),worlds=read('./pilot-03-host-worlds.json'),overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const held=new Set(overlay.domains.find(x=>x.domain==='energy').heldCases),by=new Map(native.rows.map(r=>[r.id,r]));
const train=rows.filter(r=>r.split==='train'&&!held.has(r.id)),artifacts=[],counts={},languages={};
let exceedanceCases=0,equalityCases=0,exceedanceSlots=0;
for(const r of train){
 const n=by.get(r.id),w=worlds[r.id];assert(n&&n.sourceUnchanged===true);
 assert.deepEqual(verifyEnergy(r,w),n.result,r.id);
 const a=renderEnergy(r,n.result,n.normalized,digest(w));
 assert(a.authority==='NONE'&&a.publication==='DRAFT_ONLY');
 assert.equal(Object.hasOwn(a,'facts'),a.status==='COMPLETE');
 if(a.status==='COMPLETE'){
  const f=a.facts;if(f.exceedanceSlots.length)exceedanceCases++;
  exceedanceSlots+=f.exceedanceSlots.length;if(f.peakWh===f.thresholdWh){assert.equal(f.exceedanceSlots.length,0);equalityCases++}
 }
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;artifacts.push(a);
}
assert.equal(train.length,180);assert.equal(counts.COMPLETE,118);
const r=train.find(r=>by.get(r.id).result.status==='COMPLETE'),n=by.get(r.id),w=worlds[r.id],wd=digest(w);
const u=train.find(r=>by.get(r.id).result.status==='UNKNOWN'),z=by.get(u.id),uw=digest(worlds[u.id]);
let negativeFixtures=0;
for(const [a,b,c,d] of [
 [r,n.result,n.normalized,'0'.repeat(64)],
 [r,n.result,{...n.normalized,authority:'APPROVED'},wd],
 [r,n.result,{...n.normalized,facts:{...n.normalized.facts,deviceAction:'EXECUTED'}},wd],
 [r,{...n.result,value:{...n.result.value,totalWh:-1}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,exceedanceSlots:[r.task.request.end+1]}},n.normalized,wd],
 [r,{...n.result,value:{...n.result.value,meter:'other'}},n.normalized,wd],
 [u,z.result,{...z.normalized,facts:{totalWh:0}},uw],
 [u,z.result,{...z.normalized,status:'COMPLETE'},uw]
]){assert.throws(()=>renderEnergy(a,b,c,d));negativeFixtures++}
for(const change of [
 x=>x.tables.meter_readings.splice(0,1),
 x=>x.tables.meter_readings.push([...x.tables.meter_readings[0]]),
 x=>x.tables.meter_readings[0][3]='kWh',
]){const copy=structuredClone(w);change(copy);assert.equal(verifyEnergy(r,copy).reason.code,'MISSING_OR_INVALID_MEASUREMENT');negativeFixtures++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_ENERGY_TECHNICAL_PASS',trainCases:train.length,heldTrainCases:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,counts,languages,exceedanceCases,equalityCases,exceedanceSlots,hostReplays:train.length,negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,dispatch:false,qualification:'NOT_QUALIFIED',limits:'Frozen synthetic meter tables and revision v1. Independent host arithmetic and slot validation, not real energy monitoring, device control or independent semantic evaluation. Renderer consumes receipt and world digest only.',artifacts},null,2));
