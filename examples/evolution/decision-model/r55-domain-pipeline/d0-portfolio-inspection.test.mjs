import fs from 'node:fs';
import assert from 'node:assert/strict';
import {execFileSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {domains,createD0Inspection} from './d0-portfolio-inspection.mjs';
const read=(d,n)=>JSON.parse(fs.readFileSync(new URL('../r55-'+d+'/'+n,import.meta.url)));
let regressionPasses=0;
for(const [domain,stem] of Object.entries(domains)){
 const test=fileURLToPath(new URL('../r55-'+domain+'/d0-'+stem+'.test.mjs',import.meta.url));
 const rerun=execFileSync(process.execPath,[test],{encoding:'utf8',maxBuffer:16*1024*1024});
 assert.deepEqual(JSON.parse(rerun),read(domain,'d0-'+stem+'-result.json'),domain);regressionPasses++;
}
const c=createD0Inspection(),s=c.summary();assert.equal(s.domains.length,11);assert.equal(s.cases,2086);assert.equal(s.heldTrain,14);
let roundTrips=0,crossDomainRejections=0,negativeFixtures=0;
for(const [domain,stem] of Object.entries(domains)){
 const artifacts=read(domain,'d0-'+stem+'-result.json').artifacts;
 for(const a of artifacts){assert.deepEqual(c.inspect(domain,a.caseId),a);roundTrips++}
 const first=artifacts[0],other=Object.keys(domains).find(d=>d!==domain);
 assert.throws(()=>c.inspect(other,first.caseId));crossDomainRejections++;
 const rows=read(domain,'pilot-03-inputs.json');
 for(const split of ['cal','dev']){
  const row=rows.find(r=>r.split===split);assert(row);assert.throws(()=>c.inspect(domain,row.id));negativeFixtures++;
 }
 for(const purpose of ['SCORE','FIT','DISPATCH']){assert.throws(()=>c.inspect(domain,first.caseId,purpose));negativeFixtures++}
 const out=c.inspect(domain,first.caseId);out.authority='MUTATED';assert.equal(c.inspect(domain,first.caseId).authority,'NONE');negativeFixtures++;
}
for(const domain of ['repair','order']){
 const ids=new Set(read(domain,'d0-'+domains[domain]+'-result.json').artifacts.map(a=>a.caseId));
 for(const row of read(domain,'pilot-03-inputs.json').filter(r=>r.split==='train'&&!ids.has(r.id))){assert.throws(()=>c.inspect(domain,row.id));negativeFixtures++}
}
assert.throws(()=>c.inspect('catalog','unknown'));negativeFixtures++;
assert.throws(()=>c.inspect('unknown','unknown'));negativeFixtures++;
console.log(JSON.stringify({...s,regressionPasses,roundTrips,crossDomainRejections,portfolioNegativeFixtures:negativeFixtures,newNativeCalls:0,modelCalls:0,semanticScored:0,limits:'Regression of existing train candidate artifacts; existing admission inspected structurally. No Cal/Dev scoring, no heldout or prospective access, no new native or solver runs. No semantic qualification.'},null,2));
