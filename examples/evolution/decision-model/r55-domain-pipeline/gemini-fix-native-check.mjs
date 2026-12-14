import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {join} from 'node:path';import {RepairQuoteElement} from '../../../native-domain-app/intent/repair-quote.ts';import {normalize,digest} from './pipeline.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex');
const root=process.argv[2],fix=read(new URL('gemini-b001-fix-intake.json',import.meta.url));
assert.equal(fix.status,'BLOCKED_FIX_SOURCE_BINDING_CONTENT_INSPECTED');assert.equal(fix.recoveredMarkdown,2);assert.equal(fix.reasonLabels,300);
const reports=[];
for(const domain of ['commercial-order','inventory-fulfillment']){
 const d=fix.domains.find(x=>x.domain===domain),p=join(root,domain),mb=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(mb),d.revisedManifestSHA256);
 const m=JSON.parse(mb);for(const n of ['inputs.json','references.json','host-worlds.json']){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
 const rows=new Map(read(join(p,'inputs.json')).map(x=>[x.id,x])),refs=new Map(read(join(p,'references.json')).map(x=>[x.id,x])),worlds=read(join(p,'host-worlds.json')),prior=read(new URL('gemini-b001-native-'+domain+'.json',import.meta.url));
 const outcomes=[];
 for(const x of prior.outcomes.filter(x=>x.comparison==='STATUS_MATCH_REFERENCE_REASON_MISSING')){
  const row=rows.get(x.id),ref=refs.get(x.id);assert.equal(digest(row),x.caseDigest);assert.equal(digest(worlds[x.id]),x.worldDigest);assert.equal(ref.expectedReason,d.reasonIds[x.id]);
  const old={...ref};delete old.expectedReason;assert.equal(digest(old),x.referenceDigest);
  assert(x.actual&&x.sourceUnchanged);const match=x.actualResult.status===ref.expectedStatus&&x.actualResult.reason?.code===ref.expectedReason;
  outcomes.push({id:x.id,caseDigest:x.caseDigest,worldDigest:x.worldDigest,oldReferenceDigest:x.referenceDigest,revisedReferenceDigest:digest(ref),observedReason:x.actualResult.reason?.code,expectedReason:ref.expectedReason,match});
 }
 assert.equal(outcomes.length,d.reasonLabels);
 reports.push({domain,actualPriorReceiptComparisons:outcomes.length,matches:outcomes.filter(x=>x.match).length,outcomes});
}
const domain='repair-quote',d=fix.domains.find(x=>x.domain===domain),p=join(root,domain),mb=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(mb),d.originalManifestSHA256);const m=JSON.parse(mb);
for(const n of ['inputs.json','references.json','generation-method.md']){const b=fs.readFileSync(join(p,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const rows=read(join(p,'inputs.json')),refs=new Map(read(join(p,'references.json')).map(x=>[x.id,x]));assert.deepEqual(rows.map(r=>r.id).sort(),d.structural.candidateIds);const outcomes=[];
for(const row of rows){
 const ref=refs.get(row.id);assert.equal(row.split,'train');assert(['shop-a','shop-b'].includes(row.hostScope));const before=digest(row);let result,normalized,error=null,comparison='EXECUTION_ERROR';
 try{const native=await new RepairQuoteElement(row.hostScope).run(row.task.request,{maxCalls:10,maxSteps:20,maxDepth:2});result=native.outcome??native;normalized=normalize(domain,row,native);assert.equal(digest(row),before,'INPUT_MUTATION');
 comparison=normalized.status!==ref.expectedStatus?'STATUS_MISMATCH':normalized.status==='COMPLETE'?(digest(normalized.facts)===digest(ref.expectedFacts)?'MATCH':'FACT_MISMATCH'):result.reason?.code===ref.expectedReason&&!Object.hasOwn(result,'value')?'MATCH':'REASON_MISMATCH'
 }catch(e){error=String(e.message??e).slice(0,240)}
 outcomes.push({id:row.id,family:row.family,caseDigest:before,referenceDigest:digest(ref),actualResult:result??null,comparison,inputUnchanged:digest(row)===before,error,...(comparison==='MATCH'?{}:{expected:ref})});
}
const counts=Object.fromEntries([...new Set(outcomes.map(x=>x.comparison))].map(k=>[k,outcomes.filter(x=>x.comparison===k).length]));
const receipt={schema:'dh-r55-gemini-b001-fix-native-check/v1',status:'ORIGINAL_BYTE_RECOVERY_AND_CORRECTION_INSPECTION_NOT_ADMITTED',fixRootSHA256:fix.rootManifestSHA256,bindingIssues:fix.bindingIssues.length,reasonComparisons:reports,repair:{domain,cases:rows.length,actualExecutions:outcomes.filter(x=>x.actualResult!==null).length,counts,inputUnchanged:outcomes.filter(x=>x.inputUnchanged).length,outcomes},admitted:0,dispatch:false,heldout:'NOT_READ'};
fs.writeFileSync(new URL('gemini-b001-fix-native-check.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');
console.log(JSON.stringify({reasonComparisons:reports.map(({outcomes,...r})=>r),repair:{cases:rows.length,counts,actualExecutions:receipt.repair.actualExecutions}}));
