import fs from 'node:fs';import assert from 'node:assert/strict';import {createHash} from 'node:crypto';import {execFileSync} from 'node:child_process';import {tmpdir} from 'node:os';import {join} from 'node:path';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {bind,observe,digest,project} from '../r52-dm2-compact/compact.mjs';
import {consume} from '../r53-modern-dm2/tm01_bridge.mjs';
import {compileProposal,compileArtifact} from './matched-continuation-v2.mjs';
import {renderBrief} from './business-brief.mjs';
import {verifyStructuredArtifact} from './artifact-rubric-v2.mjs';
import {prepare,finish} from './strong-d0.mjs';
import {route} from './hybrid-routing.mjs';
import {visibleWitnessCandidates,compileContextualArtifact,renderContextualBrief} from './contextual-brief-extension.mjs';

const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex'),here=new URL('.',import.meta.url),local=n=>new URL(n,here),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim(),p=read(local('orthogonal-native-protocol.json')),root=process.argv[2],source=join(root,'catalog'),panel=read(local('train-visible-review-panel.json')),comp=read(local('visible-fit-candidate-compilation.json')),direct=read(local('visible-train-diagnostic-result.json')),coded=read(local('visible-codebook-result.json'));
assert.equal(git('rev-parse','HEAD'),process.argv[3]);assert.equal(p.status,'FROZEN_ORTHOGONAL_NATIVE_WITNESS');for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',local(n).pathname),h,n);
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),panel.sourceRootSHA256);assert.equal(sha(fs.readFileSync(join(source,'manifest.json'))),panel.sourceManifestSHA256);const m=read(join(source,'manifest.json'));
for(const n of ['inputs.json','references.json']){const b=fs.readFileSync(join(source,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const inputs=new Map(read(join(source,'inputs.json')).map(x=>[x.id,x])),refs=new Map(read(join(source,'references.json')).map(x=>[x.id,x])),selected=comp.lineage;
assert.equal(selected.length,45);assert.deepEqual(selected.map(x=>x.family),p.families);
const dmap=new Map(direct.rows.map(x=>[x.family,x])),cmap=new Map(coded.rows.map(x=>[x.family,x]));
assert.equal(direct.datasetSHA256,comp.datasetSHA256);assert.equal(coded.datasetSHA256,comp.datasetSHA256);assert.equal(direct.stop,null);assert.equal(coded.stop,null);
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
import {groundContext,compileOrthogonal,renderOrthogonal} from './orthogonal-continuation.mjs';
const trace=read(local('orthogonal-context-result.json'));
assert.equal(trace.datasetSHA256,comp.datasetSHA256);assert.equal(trace.stop,null);assert.equal(trace.rows.length,45);
const byFamily=new Map(trace.rows.map(r=>[r.family,r]));
const journal=fs.openSync(process.argv[4],'wx'),protocolSHA256=sha(fs.readFileSync(local('orthogonal-native-protocol.json')));let chain=protocolSHA256,stop=null,calls=0,attempts=0,guards=0;const started=Date.now(),out=[];
function write(x){const e={previous:chain,...x},hash=digest(e);fs.writeSync(journal,JSON.stringify({...e,hash})+'\n');fs.fsyncSync(journal);chain=hash}
write({kind:'START',head:git('rev-parse','HEAD'),protocolSHA256,caps:p.caps});
for(const f of selected){
 const sf=panel.selected.find(x=>x.family===f.family),model=byFamily.get(f.family);
 assert.deepEqual(model.fixedProposal,dmap.get(f.family).model);
 for(const c of sf.cases)for(const arm of p.arms){
  if(stop||Date.now()-started>p.caps.wallMs-10000){stop??='WALL_CAP';write({kind:'NOT_RUN',id:c.id,arm,reason:stop});continue}
  const row=inputs.get(c.id),original=digest(row),task=row.task;assert.equal(row.split,'train');assert.equal(original,c.caseDigest);assert.deepEqual(project(task),sf.visible);
  const proposal=model.fixedProposal,context=model.outcomes[arm].context;
  attempts++;assert(attempts<=p.caps.exposures);write({kind:'RESERVE',id:c.id,arm,proposal,context});
  let host=null,artifact=null,brief=null,ground=null,baseMatch=false,candidateAgreement=false,status='HOLD',reason=null;
  try{
   const prep=compileProposal(task,proposal);
   if(proposal.action==='ASK'){
    assert.equal(context,null);assert.equal(prep.calls.length,0);
    // Fixed ASK is recorded, not dispatched as a native preview.
    host=await runHost(task,proposal,row.hostWorld);artifact=compileArtifact(task,prep,host,null);brief=renderBrief(task,proposal,host,artifact);status='ASK';
   }else{
    ground=groundContext(task,proposal,context);
    if(ground.status==='HOLD')reason=ground.reason;
    else{
     assert(calls+prep.calls.length<=p.caps.nativeCalls);
     write({kind:'NATIVE_RESERVE',id:c.id,arm,calls:prep.calls.length});
     host=await runHost(task,proposal,row.hostWorld);calls+=host.calls;assert.equal(host.calls,prep.calls.length);assert.equal(host.effects,0);
     const dr=draft(task,prep,host);artifact=compileOrthogonal(task,proposal,host,dr,ground);brief=renderOrthogonal(task,proposal,host,artifact);status='ACTUAL_NATIVE';
     const tampered=structuredClone(artifact);tampered.ground.visibleDigest='tampered';
     assert.throws(()=>renderOrthogonal(task,proposal,host,tampered));guards++;
     assert.throws(()=>compileOrthogonal(task,proposal,host,{...dr,next:[...dr.next,{kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id:'A'}]},ground));guards++;
     const shifted=structuredClone(ground);shifted.witnesses[0].start++;
     assert.throws(()=>compileOrthogonal(task,proposal,host,dr,shifted));guards++;
    }
   }
   // References and author candidate labels are read only AFTER dispatch decision.
   const ref=refs.get(c.id);assert.equal(digest(ref),c.referenceDigest);
   if(artifact){
    assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');
    const baseRef={...ref,expectedNext:Object.entries(ref.expectedFacts??{}).filter(([,v])=>v.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}))};
    try{baseMatch=verifyStructuredArtifact(task,proposal,host,status==='ASK'?artifact:artifact.base,baseRef)}catch(e){if(e.code!=='ERR_ASSERTION')throw e;reason=String(e.message).slice(0,300)}
   }
   candidateAgreement=status==='ACTUAL_NATIVE'&&model.outcomes[arm].agree;
   assert.equal(digest(row),original);
  }catch(e){stop='TECHNICAL_OR_HARD_FAILURE';reason=String(e.stack??e).slice(0,700);status='STOPPED'}
  const result={kind:'RESULT',id:c.id,family:f.family,arm,proposal,context,status,reason,baseMatch,candidateAgreement,combinedCandidateMatch:baseMatch&&(status==='ASK'||candidateAgreement),caseDigest:original,ground,host,artifact,brief,nativeCalls:host?.calls??0};out.push(result);write(result)
 }
}
write({kind:'END',attempts,nativeCalls:calls,guards,stop,wallMs:Date.now()-started});fs.closeSync(journal);
const summary=Object.fromEntries(p.arms.map(arm=>{const r=out.filter(x=>x.arm===arm);return [arm,{planned:90,attempted:r.length,native:r.filter(x=>x.status==='ACTUAL_NATIVE').length,ask:r.filter(x=>x.status==='ASK').length,hold:r.filter(x=>x.status==='HOLD').length,baseMatches:r.filter(x=>x.baseMatch).length,contextCandidateMatches:r.filter(x=>x.candidateAgreement).length,combinedCandidateMatches:r.filter(x=>x.combinedCandidateMatch).length,nativeCalls:r.reduce((n,x)=>n+x.nativeCalls,0),holdsByReason:Object.fromEntries([...new Set(r.filter(x=>x.status==='HOLD').map(x=>x.reason))].map(reason=>[reason,r.filter(x=>x.status==='HOLD'&&x.reason===reason).length]))}]}));
const result={schema:'dh-r55-orthogonal-native-witness/v1',status:stop?'STOPPED_SCOPED_WITNESS':'ACTUAL_TRAIN_ONLY_ORTHOGONAL_NATIVE_WITNESS_NOT_QUALIFIED',executionHead:git('rev-parse','HEAD'),protocolSHA256,journalSHA256:sha(fs.readFileSync(process.argv[4])),journalChainHead:chain,attempts,nativeCalls:calls,guards,summary,stop,modelCalls:0,fitUpdates:0,admitted:0,qualification:'NOT_QUALIFIED',limits:'Same construction train panel; narrow literal evidence grammar, not a generalized parser. Both previous actual model traces fixed; no output repaired or reference-driven dispatch. Base structural match separate from unsealed author context agreement. No new generation/Dev/heldout/fit or production activation.',cases:out};
fs.writeFileSync(local('orthogonal-native-witness-result.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...result,cases:undefined}));
