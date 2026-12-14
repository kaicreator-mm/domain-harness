import fs from 'node:fs';
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {renderHandoff} from './d0-handoff.mjs';
const here=n=>new URL(n,import.meta.url);
const read=n=>JSON.parse(fs.readFileSync(here(n)));
const sha=n=>createHash('sha256').update(fs.readFileSync(here(n))).digest('hex');
const protocol=read('./d0-handoff-protocol.json');
for(const [n,z] of Object.entries(protocol.pins))assert.equal(sha(n),z,n);
const inputs=read('./pilot-03-inputs.json'),native=read('./pilot-03-native-check.json');
const overlay=read('../r55-domain-pipeline/portfolio-pair-disposition.json');
assert.equal(overlay.dispatch,false);
const holds=new Set(overlay.domains.find(x=>x.domain==='repair').heldCases);
const by=new Map(native.rows.map(r=>[r.id,r]));
const train=inputs.filter(r=>r.split==='train'&&!holds.has(r.id));
const result=[],counts={},languages={};
for(const row of train){
 const n=by.get(row.id);assert(n&&n.out.caseId===row.id);
 assert.equal(n.nativeResult.status,n.out.status);
 if(n.out.status==='COMPLETE'){
  const v=n.nativeResult.value,f=n.out.facts;
  assert.equal(v.tenant,row.hostScope);assert.equal(v.quote,f.quote);assert.equal(v.ceiling,f.ceiling);assert.equal(v.ruleId,f.ruleId);
 }else assert.equal(n.nativeResult.reason.code,n.out.reasonCode);
 const a=renderHandoff(row,n.out);assert.equal(a.status,n.out.status);assert.equal(a.operationalApproval,'NOT_GRANTED');assert.equal(a.authority,'NONE');assert.equal(a.publication,'DRAFT_ONLY');
 assert(a.text.length>0);assert.deepEqual(a.evidence,n.out.evidence);
 counts[a.status]=(counts[a.status]||0)+1;languages[a.language]=(languages[a.language]||0)+1;result.push(a);
}
assert(train.length>0&&Object.keys(counts).length===5);
const row=train.find(r=>by.get(r.id).out.status==='COMPLETE'),receipt=by.get(row.id).out;
const wait=train.find(r=>by.get(r.id).out.status==='WAIT'),w=by.get(wait.id).out;
let negatives=0;
for(const [a,b] of [
 [row,{...receipt,caseId:'other'}],
 [row,{...receipt,evidence:{...receipt.evidence,requestDigest:'0'.repeat(64)}}],
 [row,{...receipt,authority:'APPROVED'}],
 [row,{...receipt,facts:{...receipt.facts,quote:receipt.facts.ceiling+1}}],
 [row,{...receipt,facts:{...receipt.facts,operationalApproval:'GRANTED'}}],
 [wait,{...w,reasonCode:'UNKNOWN_CODE'}],
 [wait,{...w,facts:{quote:1}}],
 [wait,{...w,status:'REJECT'}],
]){assert.throws(()=>renderHandoff(a,b));negatives++}
console.log(JSON.stringify({status:'TRAIN_CANDIDATE_D0_RENDER_TECHNICAL_PASS',trainCandidateCases:train.length,heldTrainCases:inputs.filter(r=>r.split==='train'&&holds.has(r.id)).length,counts,languages,negativeFixtures:negatives,actualModelCalls:0,newNativeCalls:0,semanticScored:0,qualification:'NOT_QUALIFIED',limits:'Existing hash-bound pilot03 native receipts, no fresh native calls. Result digest format and receipt file identity checked; usedRule not retained in every raw result so cannot independently recompute resultDigest. No semantic question interpretation or independent artifact reference. No Cal/Dev scoring or dispatch.',artifacts:result},null,2));
