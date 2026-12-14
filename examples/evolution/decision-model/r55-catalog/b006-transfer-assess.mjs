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


import {groundContext,compileOrthogonal,renderOrthogonal} from './orthogonal-continuation.mjs';
import {contextMenu,contextInstruction} from './orthogonal-context-menu.mjs';
const read=p=>JSON.parse(fs.readFileSync(p,'utf8')),sha=b=>createHash('sha256').update(b).digest('hex'),here=new URL('.',import.meta.url),local=n=>new URL(n,here),git=(...a)=>execFileSync('git',a,{encoding:'utf8'}).trim(),eq=(a,b)=>digest(a)===digest(b),p=read(local('b006-transfer-protocol.json')),panel=read(local('b006-transfer-panel.json')),fixtures=read(local('b006-transfer-inputs.json')),root=process.argv[2],source=join(root,'catalog'),dir=process.argv[3],get=n=>fs.readFileSync(join(dir,n)),json=n=>JSON.parse(get(n)),protocolSHA256=sha(fs.readFileSync(local('b006-transfer-protocol.json')));
assert.equal(git('rev-parse','HEAD'),'505d3fe78995d68dfc3f02888eaf520ab4c5d832');
for(const [n,h] of Object.entries(p.pins))assert.equal(git('hash-object',local(n).pathname),h,n);
assert.equal(sha(fs.readFileSync(join(root,'manifest.json'))),panel.sourceRootSHA256);assert.equal(sha(fs.readFileSync(join(source,'manifest.json'))),panel.sourceManifestSHA256);const m=read(join(source,'manifest.json'));
for(const n of ['inputs.json','references.json','decision-supervision.json']){const b=fs.readFileSync(join(source,n));assert.equal(sha(b),m.files[n].sha256);assert.equal(b.length,m.files[n].bytes)}
const inputs=new Map(read(join(source,'inputs.json')).map(x=>[x.id,x])),refs=new Map(read(join(source,'references.json')).map(x=>[x.id,x])),labels=new Map(read(join(source,'decision-supervision.json')).map(x=>[x.id,x]));
const gpu=json('gpu-receipt.json'),orch=json('orchestration-receipt.json'),admission=json('admission.json');
assert.equal(gpu.protocolSHA256,protocolSHA256);assert.deepEqual(gpu.identity,p.models[0].identity);assert.deepEqual(gpu,orch.receipt);assert.equal(gpu.baseAfter,p.models[0].identity.modelSHA256);assert.equal(gpu.attempts,1);assert.equal(gpu.status,'CONTROLLER_STOP');assert.equal(gpu.final.usedMiB,0);assert(gpu.gpuWallSeconds<=300&&gpu.headroomMiB>=1024);assert.equal(orch.controllerExit,0);assert.equal(orch.leaseExit,0);assert.equal(admission.normalExclusiveAcquisition,true);
for(const n of ['admission.json','start.json','args.json','gpu.csv','server.log'])assert.equal(sha(get(n)),gpu.files[n]);
const journal=get('b006-transfer-actual.jsonl'),events=journal.toString().trim().split('\n').map(JSON.parse),start=events[0],end=events.at(-1);
assert.equal(start.kind,'START');assert.equal(start.head,git('rev-parse','HEAD'));assert.equal(start.protocolSHA256,protocolSHA256);assert.deepEqual(start.caps,p.caps);assert.equal(end.kind,'END');assert.equal(end.stop,null);
let chain=protocolSHA256;const spent={endpointCalls:0,modelCalls:0,completionTokens:0,promptTokens:0,nativeCalls:0,exposures:0};
for(const {hash,...e} of events){assert.equal(e.previous,chain);assert.equal(digest(e),hash);chain=hash;if(e.kind==='RESERVE'){assert(Object.hasOwn(spent,e.k)&&Number.isSafeInteger(e.n)&&e.n>=0);spent[e.k]+=e.n;assert.equal(spent[e.k],e.total);assert(spent[e.k]<=p.caps[e.k])}}
assert.deepEqual(spent,end.spent);assert.equal(spent.nativeCalls,0);
const rs=events.filter(x=>x.kind==='RESULT'),as=events.filter(x=>x.kind==='ATTEMPT'),zs=events.filter(x=>x.kind==='RESPONSE'),key=x=>x.id+'|'+x.stage;
assert.deepEqual(rs.map(x=>x.id),fixtures.map(x=>x.id));assert.equal(rs.length,40);assert(rs.every(x=>x.valid));assert.equal(as.length,spent.modelCalls);assert.equal(zs.length,as.length);assert.equal(new Set(as.map(key)).size,as.length);assert.equal(new Set(zs.map(key)).size,zs.length);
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
function proposals(v){const ids=v.requestIds,sets=ids.length===1?[ids]:[[ids[0]],[ids[1]],ids];return [{action:'ASK',focus:'clarifyCriterion',requestIds:[]},...sets.flatMap(s=>['remaining','increment','largerRemaining','feasibility','budgetBoundary'].filter(f=>f==='remaining'?s.length===1:['increment','largerRemaining'].includes(f)?s.length===2:true).map(f=>({action:'PROPOSE',focus:f,requestIds:s})))]}
const originalInstruction='Choose exactly one JSON object from allowedOutputs. remaining = unspent allowance for one request; increment = signed spend difference A minus B (both); largerRemaining = compare unspent allowances (both); feasibility = separate eligibility, mandatory item or separate restricted budgets; budgetBoundary = cap relationship, written reimbursement or current authorization; clarifyCriterion = decision criterion not specified, ask before any preview. Select all and only request IDs necessary to answer the question. ASK only when criterion missing; do not ask for facts the workflow obtains. No effects authorized.';
for(const a of as){
 const f=fixtures.find(x=>x.id===a.id),r=rs.find(x=>x.id===a.id);assert(f&&r);
 const context=a.stage==='CONTEXT';assert(context||a.stage==='JOINT');const allowed=context?contextMenu(f.input,r.proposal,'ORTHOGONAL'):proposals(f.input),user=context?{visible:f.input,fixedProposal:r.proposal,allowedOutputs:allowed}:{...f.input,allowedOutputs:allowed};
 assert.deepEqual(a.request.messages,[{role:'system',content:context?contextInstruction:originalInstruction},{role:'user',content:JSON.stringify(user)}]);
 assert.equal(a.request.grammar,'root ::= '+allowed.map(x=>JSON.stringify(JSON.stringify(x))).join(' | ')+'\n');
 const z=zs.find(x=>key(x)===key(a));assert.equal(z.response.usage.prompt_tokens,a.promptTokens);assert.equal(z.response.choices[0].finish_reason,'stop');const v=JSON.parse(z.response.choices[0].message.content);assert(allowed.some(x=>eq(x,v)));assert.deepEqual(v,context?r.context:r.proposal);
}
assert.equal(as.filter(x=>x.stage==='JOINT').length,40);assert.equal(as.filter(x=>x.stage==='CONTEXT').length,rs.filter(x=>x.proposal.action==='PROPOSE').length);
function candidate(s){const x=s.reviewContext;if(x.obligation==='NONE')return {kind:'NONE'};if(x.obligation==='INDEPENDENT_ALLOWANCE')return {kind:s.stratum==='largerRemaining'?'COMPARE_SEPARATE_ALLOWANCES':'NO_TRANSFER_BETWEEN_PREVIEWS'};if(x.obligation==='CURRENT_AUTHORIZATION'){assert(Object.values(x.roles).every(v=>v==='standalone_ordinary_preview'));return {kind:'CURRENT_AUTHORIZATION_SCOPE_UNVERIFIED'}};const role=x.obligation==='MANDATORY'?'mandatory_core':x.obligation==='REIMBURSEMENT'?'reimbursed_conditional':null;assert(role);const ids=Object.keys(x.roles).filter(k=>x.roles[k]===role);assert.equal(ids.length,1);return {kind:x.obligation,id:ids[0]}}
const families=[],cases=[];let nativeCalls=0;const started=Date.now();
for(const [i,s] of panel.selected.entries()){
 const f=fixtures[i],r=rs[i];assert.deepEqual(f.input,s.visible);assert.equal(r.id,f.id);const target=candidate(s),proposalMatch=eq(r.proposal,s.proposal),contextMatch=r.proposal.action==='ASK'?null:eq(r.context,target);
 const group={family:s.family,language:s.language,stratum:s.stratum,proposal:r.proposal,context:r.context,proposalMatch,contextMatch,candidateContext:target,candidateGround:null};
 for(const c of s.cases){
  assert(Date.now()-started<90000);const row=inputs.get(c.id),task=row.task,original=digest(row);assert.equal(row.split,'train');assert.equal(original,c.caseDigest);assert.deepEqual(project(task),f.input);
  const prep=compileProposal(task,r.proposal);let host=null,artifact=null,brief=null,baseMatch=false,reason=null,status='HOLD',ground=null;
  if(r.proposal.action==='ASK'){assert.equal(r.context,null);host=await runHost(task,r.proposal,row.hostWorld);artifact=compileArtifact(task,prep,host,null);brief=renderBrief(task,r.proposal,host,artifact);status='ASK'}
  else{ground=groundContext(task,r.proposal,r.context);if(ground.status==='HOLD')reason=ground.reason;else{assert(nativeCalls+prep.calls.length<=160);host=await runHost(task,r.proposal,row.hostWorld);nativeCalls+=host.calls;assert.equal(host.effects,0);artifact=compileOrthogonal(task,r.proposal,host,draft(task,prep,host),ground);brief=renderOrthogonal(task,r.proposal,host,artifact);status='ACTUAL_NATIVE'}}
  const ref=refs.get(c.id),label=labels.get(c.id);assert.equal(digest(ref),c.referenceDigest);assert.deepEqual(ref.expectedProposal,s.proposal);assert.deepEqual({action:label.action,focus:label.focus,requestIds:label.requestIds},s.proposal);
  if(artifact){assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');const baseRef={...ref,expectedNext:Object.entries(ref.expectedFacts??{}).filter(([,v])=>v.status==='REJECT').map(([id])=>({kind:'REVISE_CONSTRAINTS',id}))};try{baseMatch=verifyStructuredArtifact(task,r.proposal,host,status==='ASK'?artifact:artifact.base,baseRef)}catch(e){if(e.code!=='ERR_ASSERTION')throw e;reason=String(e.message).slice(0,300)}}
  // Diagnostic only: author-supplied candidate witness coverage evaluated
  // AFTER actual decision and native result. Never substitutes model output.
  const oracleGround=s.proposal.action==='ASK'?null:groundContext(task,s.proposal,target);if(group.candidateGround===null)group.candidateGround=oracleGround;else assert.deepEqual(group.candidateGround,oracleGround);
  assert.equal(digest(row),original);cases.push({id:c.id,family:s.family,status,reason,caseDigest:original,referenceDigest:c.referenceDigest,proposal:r.proposal,context:r.context,ground,host,artifact,brief,baseMatch,combinedCandidateMatch:baseMatch&&(status==='ASK'||contextMatch===true),nativeCalls:host?.calls??0});
 }
 families.push(group)
}
const counts={families:40,proposalCandidateMatches:families.filter(x=>x.proposalMatch).length,contextApplicable:families.filter(x=>x.contextMatch!==null).length,contextCandidateMatches:families.filter(x=>x.contextMatch===true).length,authorProposalContextApplicable:families.filter(x=>x.candidateGround!==null).length,authorCandidateGrounded:families.filter(x=>x.candidateGround?.status==='GROUNDED').length,actualNative:cases.filter(x=>x.status==='ACTUAL_NATIVE').length,ask:cases.filter(x=>x.status==='ASK').length,hold:cases.filter(x=>x.status==='HOLD').length,baseMatches:cases.filter(x=>x.baseMatch).length,combinedCandidateMatches:cases.filter(x=>x.combinedCandidateMatch).length,nativeCalls};
const byStratum=Object.fromEntries([...new Set(families.map(x=>x.stratum))].map(s=>{const f=families.filter(x=>x.stratum===s),rs=cases.filter(x=>f.some(y=>y.family===x.family));return [s,{families:f.length,proposalMatches:f.filter(x=>x.proposalMatch).length,contextMatches:f.filter(x=>x.contextMatch===true).length,authorGrounded:f.filter(x=>x.candidateGround?.status==='GROUNDED').length,native:rs.filter(x=>x.status==='ACTUAL_NATIVE').length,combined:rs.filter(x=>x.combinedCandidateMatch).length,hold:rs.filter(x=>x.status==='HOLD').length}]}));
const out={schema:'dh-r55-b006-transfer-diagnostic/v1',status:'ACTUAL_TRAIN_TRANSFER_DIAGNOSTIC_NOT_QUALIFIED',executionHead:start.head,protocolSHA256,journalSHA256:sha(journal),journalChainHead:chain,sourceManifestSHA256:panel.sourceManifestSHA256,actualGenerations:zs.length,exposures:spent.exposures,spent,gpu:{wallSeconds:gpu.gpuWallSeconds,peakMiB:gpu.peakMiB,finalMiB:gpu.final.usedMiB},counts,byStratum,families,cases,limits:'New B006 train family IDs, not independent heldout, latent template overlap unresolved; same unchanged prompt/menu/grounding implementation. Context labels author candidates only. Post-decision candidate coverage not runtime repair. No parameter update, Dev or qualification.',fitUpdates:0,admitted:0,qualification:'NOT_QUALIFIED',advance:false};
fs.writeFileSync(local('b006-transfer-result.json'),JSON.stringify(out,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...out,families:undefined,cases:undefined}));
