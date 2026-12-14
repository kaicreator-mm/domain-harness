import assert from 'node:assert/strict';
import fs from 'node:fs';
import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';
import {AirQualityElement} from '../../../native-domain-app/intent/air-quality.ts';
import {inspect,normalize} from './pipeline.mjs';
const read=(dir,name)=>JSON.parse(fs.readFileSync(new URL('../'+dir+'/'+name,import.meta.url)));
const limits={maxCalls:10,maxSteps:20,maxDepth:2},report=[];
for(const [domain,dir] of [['repair-quote','r55-repair'],['air-quality','r55-air']]){
 const plan=read(dir,'family-plan.json'),rows=read(dir,'pilot-01-inputs.json'),refs=read(dir,'pilot-01-references.json'),checks=[];
 const ck=(name,fn)=>{fn();checks.push(name)};
 const inspection=inspect(plan,rows,refs);assert.equal(inspection.cases,40);
 ck('missing pair rejected',()=>assert.throws(()=>inspect(plan,rows.slice(1),refs.slice(1)),/PAIR_INCOMPLETE/));
 ck('reference leakage rejected',()=>{const a=structuredClone(rows);a[0].task.expectedStatus='COMPLETE';assert.throws(()=>inspect(plan,a,refs),/REFERENCE_IN_TASK/)});
 ck('duplicate reference rejected',()=>assert.throws(()=>inspect(plan,rows,[...refs,refs[0]]),/DUPLICATE_REFERENCE/));
 ck('slot drift rejected',()=>{const a=structuredClone(rows);a[0].split='dev';assert.throws(()=>inspect(plan,a,refs),/FROZEN_SLOT/)});
 ck('identical pair rejected',()=>{const a=structuredClone(rows);a[1].task=a[0].task;assert.throws(()=>inspect(plan,a,refs),/PAIR_NO_CHANGE/)});
 const actual=[];
 for(const row of rows){
  const native=domain==='repair-quote'?await new RepairQuoteElement(row.hostScope).run(row.task.request,limits):await new AirQualityElement(row.hostScope).run(row.task.request,limits);
  const out=normalize(domain,row,native),ref=refs.find(r=>r.id===row.id);
  assert.equal(out.status,ref.expectedStatus);if(ref.expectedCategory)assert.equal(out.facts.category,ref.expectedCategory);
  assert.equal(out.authority,'NONE');assert(!Object.hasOwn(out.facts??{},'approved'));
  if(out.status!=='COMPLETE')assert(!Object.hasOwn(out,'facts'));
  actual.push({native,out});
 }
 const i=actual.findIndex(r=>r.out.status==='COMPLETE');
 ck('tampered native fact rejected',()=>{const n=structuredClone(actual[i].native);if(domain==='repair-quote')n.outcome.value.quote+=1;else n.value.index+=1;assert.throws(()=>normalize(domain,rows[i],n),/BINDING/)});
 ck('unsupported outcome rejected',()=>assert.throws(()=>normalize(domain,rows[0],domain==='repair-quote'?{outcome:{status:'OTHER'}}:{status:'OTHER'}),/UNSUPPORTED_OUTCOME/));
 report.push({domain,inspection,checks,actualWorkflowExecutions:actual.length,rows:actual.map(x=>x.out)});
}
console.log(JSON.stringify({status:'TECHNICAL_CANDIDATE_PIPELINE_NOT_SEALED_OR_SCORED',actualWorkflowExecutions:80,modelCalls:0,heldout:'NOT_READ',domains:report},null,2));
