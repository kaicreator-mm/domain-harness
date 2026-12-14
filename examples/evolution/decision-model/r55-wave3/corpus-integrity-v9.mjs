import fs from 'node:fs';import assert from 'node:assert/strict';
import {inspect,digest} from '../r55-domain-pipeline/pipeline.mjs';
import {inspectCandidates} from '../r55-catalog/candidate-admission.mjs';
const read=(dir,name)=>JSON.parse(fs.readFileSync(new URL('../'+dir+'/'+name,import.meta.url)));
const results=[];
const cat='r55-catalog',catRows=['pilot-01-inputs.json','pilot-02-cal-inputs.json','pilot-02-dev-inputs.json','pilot-03-train-inputs.json','pilot-04-inputs.json'].flatMap(n=>read(cat,n)),catRefs=['pilot-01-candidate-references.json','pilot-02-cal-references.json','pilot-02-dev-references.json','pilot-03-train-references.json','pilot-04-references.json'].flatMap(n=>read(cat,n));
const ci=inspectCandidates(read(cat,'family-plan.json'),catRows,read(cat,'semantic-review-hold-04.json'));
assert.equal(catRefs.length,catRows.length);assert.equal(new Set(catRefs.map(x=>x.id)).size,catRows.length);for(const r of catRows)assert(catRefs.some(x=>x.id===r.id&&x.family===r.family));
results.push({domain:'catalog',cases:catRows.length,excluded:ci.excludedIds.length,candidateNativeChecks:296,semanticStatus:'REVIEW_HOLD_NOT_SEALED'});
for(const [dir,count,hasWorlds] of [['r55-repair',3,false],['r55-air',3,false],['r55-water',3,true],['r55-workshop',3,true],['r55-inventory',3,true],['r55-order',3,true],['r55-transport',3,true],['r55-education',3,true],['r55-support',3,true],['r55-energy',3,true],['r55-compliance',3,true]]){
 const rows=[],refs=[],worlds={};let verified=0,digests=0;
 for(let i=1;i<=count;i++){
  const prefix='pilot-0'+i+'-',inputs=read(dir,prefix+'inputs.json'),rr=read(dir,prefix+'references.json'),receipt=read(dir,prefix+'native-check.json');
  if(hasWorlds)Object.assign(worlds,read(dir,prefix+'host-worlds.json'));
  assert.equal(receipt.actualWorkflowExecutions,inputs.length);
  const actual=new Map(receipt.rows.map(r=>[r.id,r]));assert.equal(actual.size,inputs.length);
  for(const r of inputs){const a=actual.get(r.id),ref=rr.find(x=>x.id===r.id);assert(a&&ref);
   // Pilot01 Repair/Air receipts store raw native result; subsequent receipts carry normalized output.
   const n=a.normalized??a.out;
   const result=a.result?.outcome??a.result;
   assert.equal(n?.status??result?.status,ref.expectedStatus,r.id);
   if(n){assert.equal(n.authority,'NONE');assert.equal(n.publication,'DRAFT_ONLY');if(a.result){assert.equal(n.evidence.resultDigest,digest(a.result));digests++}}
   verified++;
  }
  rows.push(...inputs);refs.push(...rr);
 }
 const q=inspect(read(dir,'family-plan.json'),rows,refs,hasWorlds?worlds:undefined);
 results.push({domain:dir,cases:q.cases,families:q.families,excluded:0,candidateNativeChecks:verified,resultDigestChecks:digests,semanticStatus:'NOT_ESTABLISHED'});
}
const total=results.reduce((n,r)=>n+r.cases,0),excluded=results.reduce((n,r)=>n+r.excluded,0),native=results.reduce((n,r)=>n+r.candidateNativeChecks,0);assert.equal(total,5400);assert.equal(excluded,338);assert.equal(native,5246);
console.log(JSON.stringify({schema:'dh-r55-candidate-corpus-integrity/v1',status:'TECHNICAL_INTEGRITY_NOT_SEMANTIC_SEAL',total,excluded,remaining:total-excluded,candidateNativeChecks:native,results,heldout:'NOT_READ',modelCalls:0},null,2));
