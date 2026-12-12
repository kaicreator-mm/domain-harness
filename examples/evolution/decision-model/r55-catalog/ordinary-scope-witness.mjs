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

const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex'),here=new URL('.',import.meta.url),local=n=>new URL(n,here),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim(),p=read(local('ordinary-scope-witness-protocol.json')),root=process.argv[2],source=join(root,'catalog'),panel=read(local('train-visible-review-panel.json')),comp=read(local('visible-fit-candidate-compilation.json')),direct=read(local('visible-train-diagnostic-result.json')),coded=read(local('visible-codebook-result.json'));
assert.equal(git('rev-parse','HEAD'),process.argv[3]);assert.equal(p.status,'FROZEN_ORDINARY_SCOPE_TRAIN_WITNESS');for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',local(n).pathname),h,n);
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),panel.sourceRootSHA256);assert.equal(sha(fs.readFileSync(join(source,'manifest.json'))),panel.sourceManifestSHA256);const m=read(join(source,'manifest.json'));
for(const n of ['inputs.json','references.json']){const b=fs.readFileSync(join(source,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const inputs=new Map(read(join(source,'inputs.json')).map(x=>[x.id,x])),refs=new Map(read(join(source,'references.json')).map(x=>[x.id,x])),selected=comp.lineage;
assert.equal(selected.length,45);assert.deepEqual(selected.filter(x=>p.strata.includes(x.mechanismGroup)).map(x=>x.family),p.families);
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
import {ordinaryScope} from './ordinary-scope-evidence.mjs';
const resultRows=[],census=[];let calls=0,attempts=0;const started=Date.now();
for(const f of selected){
 const sf=panel.selected.find(x=>x.family===f.family),r0=inputs.get(sf.cases[0].id),r1=inputs.get(sf.cases[1].id),legacy=route(r0.task),scope=ordinaryScope(r0.task),model=dmap.get(f.family);
 for(const [i,r] of [r0,r1].entries()){assert.equal(r.split,'train');assert.equal(digest(r),sf.cases[i].caseDigest);assert.deepEqual(project(r.task),sf.visible);assert.deepEqual(ordinaryScope(r.task),scope)}
 census.push({family:f.family,stratum:f.mechanismGroup,legacyRoute:legacy.route,scope:scope.kind,reason:scope.reason??null,knownOrdinaryStratum:p.strata.includes(f.mechanismGroup)});
 // Scope gate is evaluated on all 45 families; no nonordinary case may
 // pass it in this exact research set. This is an offline counterexample check,
 // not runtime use of metadata. Abort rather than filter a false positive.
 if(!p.families.includes(f.family)){assert.equal(scope.kind,'HOLD','NONORDINARY_SCOPE_FALSE_ACCEPT');continue}
 assert.equal(legacy.route,'HOLD');assert(model.modelValid);
 for(const [i,row] of [r0,r1].entries()){
  attempts++;assert(attempts<=p.caps.cases);assert(Date.now()-started<p.caps.wallMs);const task=row.task,original=digest(row),ref=refs.get(row.id);assert.equal(digest(ref),sf.cases[i].referenceDigest);
  const base={id:row.id,family:f.family,group:f.mechanismGroup,caseDigest:original,referenceDigest:digest(ref),legacyRoute:legacy,scope,proposal:model.model};
  if(scope.kind==='HOLD'){resultRows.push({...base,status:'SCOPE_HOLD',match:false,nativeCalls:0});continue}
  if(model.model.action==='ASK'){resultRows.push({...base,status:'MODEL_ABSTAIN',match:false,nativeCalls:0});continue}
  const prep=compileProposal(task,model.model);assert(calls+prep.calls.length<=p.caps.nativeCalls);
  const host=await runHost(task,prep.proposal,row.hostWorld);calls+=host.calls;assert.equal(host.effects,0);
  const dr=draft(task,prep,host),artifact=compileArtifact(task,prep,host,dr),brief=renderBrief(task,prep.proposal,host,artifact);
  assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');assert(artifact.next.every(x=>x.kind==='REVISE_CONSTRAINTS'));
  const baseRef={...ref,expectedNext:Object.entries(ref.expectedFacts).filter(([,v])=>v.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}))};
  let match=false,reason=null;try{match=verifyStructuredArtifact(task,prep.proposal,host,artifact,baseRef)}catch(e){if(e.code!=='ERR_ASSERTION')throw e;reason=String(e.message).slice(0,300)}
  assert.equal(digest(row),original);
  resultRows.push({...base,status:'ACTUAL_NATIVE',match,reason,nativeCalls:host.calls,host,artifact,brief});
 }
}
assert.equal(attempts,50);assert.equal(census.length,45);assert.equal(census.filter(x=>!x.knownOrdinaryStratum&&x.scope!=='HOLD').length,0);
const out={schema:'dh-r55-ordinary-scope-train-witness/v1',status:'ACTUAL_SCOPED_TRAIN_NATIVE_REPLAY_NOT_QUALIFIED',executionHead:git('rev-parse','HEAD'),protocolSHA256:sha(fs.readFileSync(local('ordinary-scope-witness-protocol.json'))),censusFamilies:census.length,ordinaryFamilies:p.families.length,legacyOrdinaryHolds:25,scopeOrdinaryAccepted:census.filter(x=>x.knownOrdinaryStratum&&x.scope!=='HOLD').length,nonordinaryFamilies:20,nonordinaryFalseAccept:0,plannedCases:50,actualNativeCases:resultRows.filter(x=>x.status==='ACTUAL_NATIVE').length,scopeHolds:resultRows.filter(x=>x.status==='SCOPE_HOLD').length,modelAbstentions:resultRows.filter(x=>x.status==='MODEL_ABSTAIN').length,matches:resultRows.filter(x=>x.match).length,nativeCalls:calls,modelCalls:0,fitUpdates:0,qualification:'NOT_QUALIFIED',admitted:0,limits:'Existing same train panel used to construct exact exclusion gate, not independent validation; all 45 scope screened and 25 ordinary strata selected for paired host witness; no learned model change. Original direct JSON proposals reused unmodified; original question preserved; known source scope only for research selection and post-screen counterexample assertion. Contextual no-transfer stays held. No Dev/heldout access or score; no production router change.',census,cases:resultRows};
fs.writeFileSync(local('ordinary-scope-witness-result.json'),JSON.stringify(out,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...out,census:undefined,cases:undefined}));
