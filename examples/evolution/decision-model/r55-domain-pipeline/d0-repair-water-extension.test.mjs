import fs from 'node:fs';
import assert from 'node:assert/strict';
import {extendRepair,extendWater} from './d0-repair-water-extension.mjs';
const read=n=>JSON.parse(fs.readFileSync(new URL(n,import.meta.url)));
const overlay=read('./portfolio-pair-disposition.json');assert.equal(overlay.dispatch,false);
const artifacts={},summary={};
for(const domain of ['repair','water']){
 const rows=read('../r55-'+domain+'/pilot-03-inputs.json');
 const native=read('../r55-'+domain+'/pilot-03-native-check.json');
 const worlds=domain==='water'?read('../r55-water/pilot-03-host-worlds.json'):null;
 const held=new Set(overlay.domains.find(x=>x.domain===domain).heldCases);
 const by=new Map(native.rows.map(n=>[n.id,n]));
 const train=rows.filter(r=>r.split==='train'&&!held.has(r.id));
 const counts={complete:0,held:rows.filter(r=>r.split==='train'&&held.has(r.id)).length,overLimit:0,queryEvidenceMissing:0,nearest:0,directedPaths:0};
 artifacts[domain]=train.map(row=>{
  const n=by.get(row.id);assert(n);
  const a=domain==='repair'?extendRepair(row,n.nativeResult,n.out):extendWater(row,n.result,n.normalized,worlds[row.id]);
  assert.equal(a.authority,'NONE');assert.equal(a.publication,'DRAFT_ONLY');
  if(a.status==='COMPLETE')counts.complete++;
  if(domain==='repair'){
   assert.equal(a.operationalApproval,'NOT_GRANTED');
   const q=a.extension.quoteEvidence;
   if(q){assert.equal(q.applicableRuleCount,null);counts.queryEvidenceMissing++}
   if(a.reasonCode==='REPAIR_QUOTE_OVER_LIMIT'){assert.equal(q.verifiedCeiling,null);assert.equal(q.submittedQuote,row.task.request.quote);counts.overLimit++}
  }else{
   const o=a.extension.observation;
   assert.equal(Boolean(o),a.status==='COMPLETE');
   if(o){assert.equal(o.drinkingSafety,'NOT_ASSESSED');assert(a.text.includes(row.language==='en'?'Reconstructed from the bound synthetic snapshot; original native path identity not retained.':'路径见证由绑定的模拟快照重建，未保留原生路径身份。')); if(o.nearest)counts.nearest++;counts.directedPaths+=o.directedWitnesses.length;}
  }
  return a;
 });
 assert.equal(train.length,domain==='repair'?168:180);
 summary[domain]={train:train.length,...counts};
 const row=train.find(r=>(by.get(r.id).out??by.get(r.id).normalized).status==='COMPLETE'),n=by.get(row.id);
 if(domain==='repair'){
  assert.throws(()=>extendRepair(row,{...n.nativeResult,status:'UNKNOWN'},n.out));
  assert.throws(()=>extendRepair(row,{...n.nativeResult,value:{...n.nativeResult.value,ceiling:n.nativeResult.value.ceiling+1}},n.out));
  assert.throws(()=>extendRepair(row,n.nativeResult,{...n.out,authority:'APPROVED'}));
 }else{
  const world=worlds[row.id];
  assert.throws(()=>extendWater(row,n.result,n.normalized,{...world,network:'other'}));
  assert.throws(()=>extendWater(row,n.result,{...n.normalized,authority:'APPROVED'},world));
  assert.throws(()=>extendWater(row,{...n.result,value:{...n.result.value,similar:['other']}},n.normalized,world));
 }
}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_TECHNICAL_PASS',summary,negativeFixtures:6,modelCalls:0,newNativeCalls:0,semanticScored:0,qualification:'NOT_QUALIFIED'},null,2));
