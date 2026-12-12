import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';import {normalize,digest} from './pipeline.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex');
const root=process.argv[2],batch=process.argv[3];assert(['b002','b003'].includes(batch));
const intake=batch==='b002'?read(new URL('gemini-current-delivery-receipt.json',import.meta.url)):read(new URL('gemini-b003-intake-receipt.json',import.meta.url));
const rootSHA256=batch==='b002'?intake.roots['BATCH-002'].manifest.sha256:intake.root.sha256,domainIntake=batch==='b002'?intake.results['BATCH-002']:intake.domains;
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),rootSHA256);
const domain='repair-quote',d=domainIntake.find(x=>x.domain===domain).structural,p=join(root,domain),mb=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(mb),d.manifestSHA256);const m=JSON.parse(mb),files=Array.isArray(m.files)?Object.fromEntries(m.files.map(x=>[x.path,x])):m.files;
for(const n of ['inputs.json','references.json','generation-method.md']){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),files[n].sha256);assert.equal(b.length,files[n].bytes)}
const rows=read(join(p,'inputs.json')),refs=new Map(read(join(p,'references.json')).map(x=>[x.id,x]));assert.deepEqual(rows.map(r=>r.id).sort(),d.candidateIds);const outcomes=[];
for(const row of rows){
 const ref=refs.get(row.id);assert.equal(row.split,'train');assert(['shop-a','shop-b'].includes(row.hostScope));const before=digest(row);let result,normalized,error=null,comparison='EXECUTION_ERROR';
 try{const native=await new RepairQuoteElement(row.hostScope).run(row.task.request,{maxCalls:10,maxSteps:20,maxDepth:2});result=native.outcome??native;normalized=normalize(domain,row,native);assert.equal(digest(row),before,'INPUT_MUTATION');
 comparison=normalized.status!==ref.expectedStatus?'STATUS_MISMATCH':normalized.status==='COMPLETE'?(digest(normalized.facts)===digest(ref.expectedFacts)?'MATCH':'FACT_MISMATCH'):result.reason?.code===ref.expectedReason&&!Object.hasOwn(result,'value')?'MATCH':'REASON_MISMATCH'
 }catch(e){error=String(e.message??e).slice(0,240)}
 outcomes.push({id:row.id,family:row.family,caseDigest:before,referenceDigest:digest(ref),actualResult:result??null,comparison,inputUnchanged:digest(row)===before,error,...(comparison==='MATCH'?{}:{expected:ref})});
}
const counts=Object.fromEntries([...new Set(outcomes.map(x=>x.comparison))].map(k=>[k,outcomes.filter(x=>x.comparison===k).length]));
const receipt={schema:'dh-r55-gemini-native-replay/v1',batch,rootSHA256,domain,status:'QUARANTINED_NATIVE_REPLAY_NOT_SEALED',manifestSHA256:d.manifestSHA256,cases:rows.length,actualWorkflowExecutions:outcomes.filter(x=>x.actualResult!==null).length,counts,sourceUnchanged:outcomes.filter(x=>x.inputUnchanged).length,outcomes,admitted:0,dispatch:false,heldout:'NOT_READ'};
fs.writeFileSync(new URL('gemini-'+batch+'-native-repair-quote.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify({...receipt,outcomes:undefined}));
