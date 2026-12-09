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

const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex'),here=new URL('.',import.meta.url),local=n=>new URL(n,here),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim(),p=read(local('general-auth-train-witness-protocol.json')),root=process.argv[2],source=join(root,'catalog'),panel=read(local('train-visible-review-panel.json')),comp=read(local('visible-fit-candidate-compilation.json')),direct=read(local('visible-train-diagnostic-result.json')),coded=read(local('visible-codebook-result.json'));
assert.equal(git('rev-parse','HEAD'),process.argv[3]);assert.equal(p.status,'FROZEN_GENERAL_AUTH_TRAIN_WITNESS');for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',local(n).pathname),h,n);
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),panel.sourceRootSHA256);assert.equal(sha(fs.readFileSync(join(source,'manifest.json'))),panel.sourceManifestSHA256);const m=read(join(source,'manifest.json'));
for(const n of ['inputs.json','references.json']){const b=fs.readFileSync(join(source,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const inputs=new Map(read(join(source,'inputs.json')).map(x=>[x.id,x])),refs=new Map(read(join(source,'references.json')).map(x=>[x.id,x])),selected=comp.lineage;
assert.equal(selected.length,45);assert.deepEqual(selected.filter(x=>x.mechanismGroup==='priorClearance').map(x=>x.family),p.families);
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
const census=[],cases=[];let calls=0,guards=0,attempts=0;const start=Date.now(),kind='CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED';
// Existing train-only projection and source-bound prior traces. Reference is
// used only for post-decision comparison, never to select proposal or witness.
for(const f of selected){
 const sf=panel.selected.find(x=>x.family===f.family),r0=inputs.get(sf.cases[0].id),r1=inputs.get(sf.cases[1].id);
 for(const [i,r] of [r0,r1].entries()){assert.equal(r.split,'train');assert.equal(digest(r),sf.cases[i].caseDigest);assert.deepEqual(project(r.task),sf.visible)}
 const old=route(r0.task),d=dmap.get(f.family),c=cmap.get(f.family);
 census.push({family:f.family,group:f.mechanismGroup,route:old.route,reason:old.reason??null,d0Proposal:old.proposal??null,directProposal:d.model,codedProposal:c.model,directMatch:d.modelMatch,codedMatch:c.modelMatch});
 if(!p.families.includes(f.family))continue;
 for(const [i,row] of [r0,r1].entries()){
  assert(Date.now()-start<p.caps.wallMs);attempts++;assert(attempts<=p.caps.cases);
  const task=row.task,original=digest(row),v=project(task),quotes=visibleWitnessCandidates(task,kind);
  // The existing extension is narrow: literal general-auth clause plus both
  // visible request IDs. No reference-based role or model-output replacement.
  const ref=refs.get(row.id);assert.equal(digest(ref),sf.cases[i].referenceDigest);
  if(quotes.length!==1||v.requestIds.length!==2||v.requestIds.join(',')!=='A,B'){
   cases.push({id:row.id,family:f.family,status:'HOLD_NO_UNIQUE_GENERAL_AUTH_WITNESS'});continue
  }
  const proposal={action:'PROPOSE',focus:'budgetBoundary',requestIds:[...v.requestIds]},prepared=compileProposal(task,proposal);
  assert(calls+prepared.calls.length<=p.caps.nativeCalls);
  const host=await runHost(task,prepared.proposal,row.hostWorld);calls+=host.calls;assert.equal(host.calls,2);assert.equal(host.effects,0);
  const dr=draft(task,prepared,host),ext={kind,quote:quotes[0]},art=compileContextualArtifact(task,prepared.proposal,host,dr,ext),brief=renderContextualBrief(task,prepared.proposal,host,art);
  assert.equal(art.authority,'NONE');assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');
  assert.deepEqual(art.base.next,dr.next);assert.equal(brief.lines.filter(x=>x.key==='context:'+kind).length,1);
  const baseRef={...ref,expectedNext:Object.entries(ref.expectedFacts).filter(([,v])=>v.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}))};
  const factsMatch=verifyStructuredArtifact(task,prepared.proposal,host,art.base,baseRef);
  for(const bad of [{...ext,id:'A'},{...ext,quote:'not present'},{...ext,kind:'MANDATORY'}]){assert.throws(()=>compileContextualArtifact(task,proposal,host,dr,bad));guards++}
  const bad=structuredClone(art);bad.context.questionDigest='modified';assert.throws(()=>renderContextualBrief(task,proposal,host,bad));guards++;
  assert.throws(()=>compileContextualArtifact(task,proposal,host,{...dr,next:[...dr.next,{kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id:'B'}]},ext));guards++;
  assert.equal(digest(row),original);
  cases.push({id:row.id,family:f.family,status:'ACTUAL_GENERAL_AUTH_EXTENSION_RENDERED',caseDigest:original,referenceDigest:digest(ref),legacyRoute:old,proposal,priorDirectProposal:d.model,priorCodebookProposal:c.model,host,artifact:art,brief,factsMatch});
 }
}
const result={schema:'dh-r55-general-auth-train-witness/v1',status:'SCOPED_TRAIN_CONTRACT_WITNESS_NOT_QUALIFIED',executionHead:git('rev-parse','HEAD'),protocolSHA256:sha(fs.readFileSync(local('general-auth-train-witness-protocol.json'))),sourceManifestSHA256:panel.sourceManifestSHA256,censusFamilies:census.length,censusRoutes:Object.fromEntries([...new Set(census.map(x=>x.route))].map(k=>[k,census.filter(x=>x.route===k).length])),selectedFamilies:p.families.length,attempts,rendered:cases.filter(x=>x.status==='ACTUAL_GENERAL_AUTH_EXTENSION_RENDERED').length,factsMatched:cases.filter(x=>x.factsMatch).length,guards,nativeCalls:calls,modelCalls:0,fitUpdates:0,qualification:'NOT_QUALIFIED',admitted:0,limits:'Known train priorClearance stratum used to select cases. Existing literal general authorization extension, not general semantic router. Proposal uses public extension focus contract, not prior model output, and native reference checks only after execution. No model improvement or blind generalization claimed. No Dev or heldout access. Context labels independently accepted only at proposal scope; full semantic qualification remains required.',census,cases};
fs.writeFileSync(local('general-auth-train-witness-result.json'),JSON.stringify(result,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...result,census:undefined,cases:undefined}));
