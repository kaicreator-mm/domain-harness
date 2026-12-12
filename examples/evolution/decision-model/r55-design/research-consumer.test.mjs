import assert from 'node:assert/strict';
import fs from 'node:fs';
import {readResearchDisposition} from './research-consumer.mjs';
const dag=JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
const h='a'.repeat(64),s={scopeClass:'SYNTHETIC_DOMAIN_RESEARCH',scopeId:'fixture',contract:h,plan:h,protocol:h,d01:true,d03:true,d0ExactActual:true,domain:'RESEARCH_RESIDUAL_ADMITTED',compareReady:true,dispatch:true,models:[{id:'a',identity:h,selected:true,tech:'TECH_PASS',techExact:true,compilerReady:true}],receipts:[]};
assert.equal(readResearchDisposition({...dag,status:'ACTIVE_R5_4'},'A09',s).status,'BLOCKED');
assert.equal(readResearchDisposition(dag,'A09',{...s,scopeClass:'ORIGINAL'}).status,'BLOCKED');
assert.equal(readResearchDisposition(dag,'UNREGISTERED',s).status,'BLOCKED');
const wrong=structuredClone(dag);wrong.r5_5DM2.review.candidateBlob='0'.repeat(40);
assert.equal(readResearchDisposition(wrong,'A09',s).status,'BLOCKED');
for(const c of dag.r5_5DM2.researchConsumer.consumers){const r=readResearchDisposition(dag,c,s);assert.equal(r.status,'RESEARCH_DISPOSITION_ONLY');assert.equal(r.disposition.cells[0].baseline,'BLOCKED');assert.equal(r.authority,'NONE');assert.equal(r.dispatch,false);assert.equal(r.adopt,false)}
const d0=readResearchDisposition(dag,'D02',{...s,domain:'RESEARCH_D0_SUFFICIENT'});assert.equal(d0.disposition.cells[0].baseline,'SKIPPED_NO_MODEL');assert.equal(d0.disposition.comparison,'READY_NATIVE_ONLY');
console.log('RESEARCH_CONSUMER_CHECKS='+String(dag.r5_5DM2.researchConsumer.consumers.length+5));
