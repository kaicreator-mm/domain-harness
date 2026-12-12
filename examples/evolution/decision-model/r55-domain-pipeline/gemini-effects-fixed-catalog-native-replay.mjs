// B001 Catalog original-byte recovery: reference-supplied proposal only, not D0 or model evaluation.
import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {bind,observe,digest,project} from '../r52-dm2-compact/compact.mjs';
import {consume} from '../r53-modern-dm2/tm01_bridge.mjs';
import {compileProposal,compileArtifact} from '../r55-catalog/matched-continuation-v2.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex');
const root=process.argv[2],batch=process.argv[3],p=join(root,batch,'verified'),intake=read(new URL('gemini-effects-fix-receipt.json',import.meta.url)),d=intake.results.find(x=>x.batch===batch);
assert(d);assert.equal(intake.effectsCorrections,1000);assert.equal(d.effectsCorrections,500);assert.equal(sha(fs.readFileSync(join(root,batch,'received','manifest.json'))),d.rootSHA256);
const mb=fs.readFileSync(join(p,'manifest.json'));assert.equal(sha(mb),d.structural.manifestSHA256);const m=JSON.parse(mb),files=Array.isArray(m.files)?Object.fromEntries(m.files.map(x=>[x.path,x])):m.files;
assert.equal(Object.keys(files).length,d.unchangedFiles+1);
for(const [n,x] of Object.entries(files)){assert(!n.startsWith('/')&&!n.split('/').includes('..'));const b=fs.readFileSync(join(p,n));assert.equal(sha(b),x.sha256);assert.equal(b.length,x.bytes)}
const rows=read(join(p,'inputs.json')),refs=new Map(read(join(p,'references.json')).map(x=>[x.id,x]));assert.equal(rows.length,500);assert.deepEqual(rows.map(x=>x.id).sort(),d.structural.candidateIds);assert.equal(refs.size,500);assert([...refs.values()].every(x=>typeof x.effects==='number'&&x.effects===0&&x.authority==='NONE'));
// Same isolated fixture and native calls as compact-host.mjs. No subprocess per case.
async function runHost(task,proposal,world){
 const calls=bind(task,proposal);if(!calls.length)return {status:'ASK',calls:0,effects:0,receipts:[]};
 assert(['low','high'].includes(world));const dir=fs.mkdtempSync(join(tmpdir(),'dh-r55-effects-corrected-catalog-'));let db;
 try{
  db=new SQLiteDatabaseElement(join(dir,'isolated.sqlite'));const rev=task.requests[0].request.revision;
  assert(task.requests.every(q=>q.request.revision===rev));
  db.transaction(tx=>{
   tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
   tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
   tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['fixture',rev,'9780306406157','fixture:A',world==='low'?780:1020,100,20]);
   tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['fixture',rev,'9780131103627','fixture:B',690,100,20]);
  });
  const snapshot=()=>db.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? ORDER BY isbn',['fixture',rev],32);
  const before=snapshot(),catalog=new BookCatalogElement(db,'fixture'),receipts=[];
  for(const c of calls){
   const outer=await new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2}).run(async root=>{
    const t=await catalog.planIn(root,c.args),g=t.status==='COMPLETE'?await root.invokeOutcome(()=>catalog.verifyCurrent(c.args,t.value)):t;
    return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,result:g}};
   });
   assert.equal(outer.status,'COMPLETE');const r=outer.value,result=r.result.status==='COMPLETE'?{status:'COMPLETE',value:r.result.value}:{status:r.result.status,reason:r.result.reason};
   receipts.push({requestId:c.requestId,requestDigest:digest(c.args),resultDigest:digest(result),runId:r.runId,scopeId:r.scopeId,result});
  }
  assert.deepEqual(before,snapshot(),'SOURCE_MUTATION');const post=observe(task,proposal,receipts);
  return {status:'OBSERVED',calls:calls.length,effects:0,receipts,post:post.input,links:post.links};
 }finally{db?.close();fs.rmSync(dir,{recursive:true,force:true})}
}
const outcomes=[];
for(const row of rows){
 const ref=refs.get(row.id);assert.equal(row.split,'train');const before=digest(row);let prep;
 let host=null,artifact=null,comparison='EXECUTION_ERROR',error=null;
 try{
  prep=compileProposal(row.task,ref.expectedProposal);host=await runHost(row.task,prep.proposal,row.hostWorld);
  const observed=consume(row.task,prep,host,project(row.task).requestIds),facts=Object.fromEntries(observed.evidence.map(e=>[e.requestId,e.facts]));
  if(digest(facts)!==digest(ref.expectedFacts))comparison='FACT_MISMATCH';
  else{
   // Only certify arithmetic and reject/revise handoff. Contextual clauses and role grounding remain separate.
   const draft=prep.proposal.action==='ASK'?null:{kind:'ADVISE',claims:Object.entries(ref.expectedFacts).map(([requestId,facts])=>({requestId,facts})),derived:ref.expectedDerived,next:Object.entries(facts).filter(([,f])=>f.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}))};
   if(prep.proposal.action==='ASK')assert.deepEqual(ref.expectedDerived,{eligible:[],rejected:[]});
   artifact=compileArtifact(row.task,prep,host,draft);
   comparison='MATCH_NATIVE_FACTS_AND_ARITHMETIC';
  }
 }catch(e){error=String(e.message??e).slice(0,300);comparison=host?'ARTIFACT_OR_RECEIPT_MISMATCH':'EXECUTION_ERROR'}
 assert.equal(digest(row),before);
 outcomes.push({id:row.id,family:row.family,caseDigest:before,referenceDigest:digest(ref),host,artifact,comparison,semanticClauses:ref.semanticClauses,semanticStatus:'NOT_ASSESSED',error,...(comparison==='MATCH_NATIVE_FACTS_AND_ARITHMETIC'?{}:{expected:ref})});
}
const counts=Object.fromEntries([...new Set(outcomes.map(x=>x.comparison))].map(k=>[k,outcomes.filter(x=>x.comparison===k).length]));
const receipt={schema:'dh-r55-gemini-effects-fixed-catalog-native-replay/v1',batch,rootSHA256:d.rootSHA256,status:'ACTUAL_NATIVE_FACTS_ONLY_NOT_SEALED',manifestSHA256:d.structural.manifestSHA256,cases:500,actualHostExecutions:outcomes.filter(x=>x.host).length,nativePreviewCalls:outcomes.reduce((n,x)=>n+(x.host?.calls??0),0),zeroCallAsks:outcomes.filter(x=>x.host?.status==='ASK').length,counts,semanticAssessment:'NOT_RUN',modelCalls:0,devScored:0,admitted:0,dispatch:false,heldout:'NOT_READ',outcomes};
fs.writeFileSync(new URL('gemini-'+batch.toLowerCase()+'-catalog-native-replay.json',import.meta.url),JSON.stringify(receipt,null,2)+'\n');
console.log(JSON.stringify({...receipt,outcomes:undefined}));
