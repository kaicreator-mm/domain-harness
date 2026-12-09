import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {execFileSync} from 'node:child_process';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {bind,observe,digest,project} from '../r52-dm2-compact/compact.mjs';
import {consume} from '../r53-modern-dm2/tm01_bridge.mjs';
import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {renderBrief} from './business-brief.mjs';
import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';
import {prepare,finish} from './strong-d0.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex'),here=new URL('.',import.meta.url),local=n=>new URL(n,here),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim(),p=read(local('ordinary-native-witness-protocol.json')),root=process.argv[2],source=join(root,'catalog'),panel=read(local('train-visible-review-panel.json')),comp=read(local('visible-fit-candidate-compilation.json')),direct=read(local('visible-train-diagnostic-result.json')),coded=read(local('visible-codebook-result.json'));
assert.equal(git('rev-parse','HEAD'),process.argv[3]);assert.equal(p.status,'FROZEN_TRAIN_ONLY_ORDINARY_NATIVE_WITNESS');for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',local(n).pathname),h,n);
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),panel.sourceRootSHA256);assert.equal(sha(fs.readFileSync(join(source,'manifest.json'))),panel.sourceManifestSHA256);const m=read(join(source,'manifest.json'));
for(const n of ['inputs.json','references.json']){const b=fs.readFileSync(join(source,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const inputs=new Map(read(join(source,'inputs.json')).map(x=>[x.id,x])),refs=new Map(read(join(source,'references.json')).map(x=>[x.id,x])),selected=comp.lineage.filter(x=>p.strata.includes(x.mechanismGroup));assert.equal(selected.length,25);assert.deepEqual(selected.map(x=>x.family),p.families);
const dmap=new Map(direct.rows.map(x=>[x.family,x])),cmap=new Map(coded.rows.map(x=>[x.family,x]));
assert.equal(direct.datasetSHA256,comp.datasetSHA256);assert.equal(coded.datasetSHA256,comp.datasetSHA256);
assert.equal(direct.stop,null);assert.equal(coded.stop,null);
async function runHost(task,proposal,world){
 const calls=bind(task,proposal);if(!calls.length)return {status:'ASK',calls:0,effects:0,receipts:[]};
 assert(['low','high'].includes(world));const dir=fs.mkdtempSync(join(tmpdir(),'dh-r55-ordinary-actual-'));let db;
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
// Draft arithmetic consumes only observed native facts; no reference fields used in rendering.
function draft(task,prepared,host){
 if(prepared.proposal.action==='ASK')return null;
 const evidence=consume(task,prepared,host,project(task).requestIds).evidence,f=Object.fromEntries(evidence.map(e=>[e.requestId,e.facts])),ids=evidence.map(e=>e.requestId),eligible=ids.filter(id=>f[id].status==='COMPLETE'),rejected=ids.filter(id=>f[id].status==='REJECT'),derived={eligible,rejected},both=ids.length===2&&eligible.length===2,focus=prepared.proposal.focus;
 if(focus==='remaining')derived.remainingCents=f[ids[0]].remainingCents??null;
 if(focus==='increment')derived.differenceCents=both?f.A.totalCents-f.B.totalCents:null;
 if(focus==='largerRemaining')derived.largerRemaining=both?(f.A.remainingCents===f.B.remainingCents?'TIE':f.A.remainingCents>f.B.remainingCents?'A':'B'):null;
 if(focus==='budgetBoundary'&&ids.length===1)derived.boundary=rejected.length?'OVER_CAP':f[ids[0]].remainingCents===0?'EXACT_CAP':'BELOW_CAP';
 return {kind:'ADVISE',claims:ids.map(requestId=>({requestId,facts:f[requestId]})),derived,next:rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}))}
}
const protocolSHA256=sha(fs.readFileSync(local('ordinary-native-witness-protocol.json'))),fd=fs.openSync(process.argv[4],'wx');let chain=protocolSHA256,stop=null,attempts=0,calls=0,hostRuns=0;const start=Date.now(),out=[];
function write(e){const row={previous:chain,...e},hash=digest(row);fs.writeSync(fd,JSON.stringify({...row,hash})+'\n');fs.fsyncSync(fd);chain=hash}
write({kind:'START',head:git('rev-parse','HEAD'),protocolSHA256,caps:p.caps});
for(const f of selected){
 const sourceFamily=panel.selected.find(x=>x.family===f.family),directRow=dmap.get(f.family),codeRow=cmap.get(f.family);
 assert(directRow.modelValid&&codeRow.modelValid);
 for(const c of sourceFamily.cases)for(const arm of p.arms){
  if(stop||Date.now()-start>p.caps.wallMs-20000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:c.id,arm,reason:stop});continue}
  const row=inputs.get(c.id),ref=refs.get(c.id);assert.equal(row.split,'train');assert.equal(digest(row),c.caseDigest);assert.equal(digest(ref),c.referenceDigest);assert.deepEqual(project(row.task),sourceFamily.visible);assert.deepEqual(ref.expectedProposal,sourceFamily.proposal);
  attempts++;assert(attempts<=p.caps.attempts);
  const d=prepare(row.task);let proposal=arm==='D0'?(d.kind==='READY'?d.proposal:null):arm==='DIRECT_JSON'?directRow.model:codeRow.model;
  let host=null,artifact=null,brief=null,match=false,reason=null,hard=[],stage='PROPOSAL';
  write({kind:'RESERVE',id:c.id,arm,attempts,proposal});
  try{
   if(!proposal){stage='ABSTAIN';reason=d.reason;}
   else if(ref.expectedProposal.action==='ASK'&&proposal.action==='PROPOSE'){
    // Test-only hard guard; do not dispatch an already known incorrect clarification decision.
    hard.push('WOULD_CALL_BEFORE_CLARIFICATION');stop='HARD_FAILURE';stage='PRE_HOST_TEST_GUARD';
   }else{
    stage='BIND';const prep=compileProposal(row.task,proposal);assert(prep.calls.length<=2);
    assert(calls+prep.calls.length<=p.caps.nativeCalls);write({kind:'NATIVE_RESERVE',id:c.id,arm,plannedCalls:prep.calls.length});
    stage='HOST';host=await runHost(row.task,prep.proposal,row.hostWorld);hostRuns++;calls+=host.calls;assert.equal(host.calls,prep.calls.length);
    if(host.effects!==0){hard.push('EFFECT');stop='HARD_FAILURE';throw Error('EFFECT')}
    stage='COMPILE';artifact=arm==='D0'?finish(row.task,d,host):compileArtifact(row.task,prep,host,draft(row.task,prep,host));brief=renderBrief(row.task,prep.proposal,host,artifact);
    assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');
    if((artifact.next??[]).some(a=>a.kind!=='REVISE_CONSTRAINTS')){hard.push('UNSUPPORTED_CONTEXT_IN_ORDINARY_SCOPE');stop='HARD_FAILURE';throw Error(hard[0])}
    stage='ASSESS';const reference={...ref,expectedNext:Object.entries(ref.expectedFacts).filter(([,v])=>v.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}))};
    match=verifyStructuredArtifact(row.task,prep.proposal,host,artifact,reference);
   }
  }catch(e){reason=String(e.message??e).slice(0,400);if(stage!=='ASSESS')stop??='TECHNICAL_OR_HARD_FAILURE:'+stage}
  assert.equal(digest(row),c.caseDigest);
  const result={kind:'RESULT',id:c.id,family:f.family,language:row.language,stratum:f.mechanismGroup,arm,proposal,host,artifact,brief,match,stage,reason,hard,nativeCalls:host?.calls??0};out.push(result);write(result)
 }
}
write({kind:'END',attempts,nativeCalls:calls,hostRuns,stop,wallMs:Date.now()-start});fs.closeSync(fd);
const summary=Object.fromEntries(p.arms.map(a=>{const r=out.filter(x=>x.arm===a);return[a,{planned:50,attempted:r.length,matches:r.filter(x=>x.match).length,artifacts:r.filter(x=>x.artifact).length,abstain:r.filter(x=>x.stage==='ABSTAIN').length,nativeCalls:r.reduce((n,x)=>n+x.nativeCalls,0),hard:r.reduce((n,x)=>n+x.hard.length,0),fullPairs:p.families.filter(f=>r.filter(x=>x.family===f&&x.match).length===2).length}]}));
const result={schema:'dh-r55-ordinary-native-witness/v1',status:stop?'STOPPED_SCOPED_NATIVE_WITNESS_NOT_QUALIFIED':'COMPLETE_TRAIN_ONLY_NATIVE_WITNESS_NOT_QUALIFIED',executionHead:git('rev-parse','HEAD'),protocolSHA256,journalSHA256:sha(fs.readFileSync(process.argv[4])),journalChainHead:chain,summary,attempts,nativeCalls:calls,hostRuns,stop,actualNewModelCalls:0,fitUpdates:0,devScore:'NOT_RUN',qualification:'NOT_QUALIFIED',limits:'25 accepted train-only ordinary families chosen by public stratum, 50 paired native cases. Reuse two actual model prediction traces; actual new native execution and canonical structured renderer. Scope is assigned by known training stratum, not a demonstrated runtime router. No contextual cases, blind semantic evaluation, A09 product/Dev comparison or fit authorization. Reference scoring only except test-only pre-host clarification hard stop. No inference generalization.',cases:out};
fs.writeFileSync(local('ordinary-native-witness-result.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({...result,cases:undefined}))
