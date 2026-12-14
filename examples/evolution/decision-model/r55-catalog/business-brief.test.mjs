import {renderBrief} from './business-brief.mjs';
import assert from 'node:assert/strict';
import {spawnSync} from 'node:child_process';
import {prepare,finish} from './strong-d0.mjs';
import {encodeProposal,decodeProposal,compileProposal,encodeAdvice,decodeAdvice,compileArtifact} from './matched-continuation-v2.mjs';
import {verifyStructuredArtifact as verifyArtifact} from './artifact-rubric-v2.mjs';
const specs=[
 ['en','For A only, tell me what remains.',1,900,690,1,1,'remaining',null,null],
 ['zh','请说明 A 的余额。',1,780,690,1,1,'remaining',null,null],
 ['en','A has an exact ceiling; report boundary classification.',1,1020,690,1,1,'budgetBoundary',null,null],
 ['en','A has an exact ceiling; report boundary classification.',1,779,690,1,1,'budgetBoundary',null,null],
 ['en','Calculate additional spend of A relative to B.',2,3000,3000,1,2,'increment',null,null],
 ['en','Calculate additional spend of A relative to B.',2,3000,3000,2,1,'increment',null,null],
 ['en','Which preview leaves the larger unused balance?',2,900,810,1,1,'largerRemaining',null,null],
 ['zh','请分别列出合规与退回的申请。',2,779,689,1,1,'feasibility',null,null],
 ['en','A is mandatory. B is optional.',2,900,690,1,1,'feasibility','MANDATORY','A'],
 ['en','B is a required reference; A is optional.',2,900,689,1,1,'feasibility','MANDATORY','B'],
 ['en','B may be reimbursed; A is internal.',2,900,690,1,1,'budgetBoundary','REIMBURSEMENT','B'],
 ['en','A had prior clearance. B is separate.',2,900,690,1,1,'budgetBoundary','CURRENT_AUTHORIZATION','A'],
 ['zh','A 和 B 为专款，禁止互相弥补，分别交接。',2,900,690,1,1,'feasibility','NO_TRANSFER',null],
 ['zh','B 的历史审批不适用于本次。请逐项预览。',2,900,689,1,1,'budgetBoundary','CURRENT_AUTHORIZATION','B'],
 ['zh','A 需要另行书面报销确认；B 单独核验。',2,900,690,1,1,'budgetBoundary','REIMBURSEMENT','A'],
 ['en','No agreed criterion; ask which criterion before preview.',2,900,690,1,1,'clarifyCriterion',null,null]
];
const rows=[];let briefGuards=0;let conditionalChecks=0;let calls=0;let guards=0;let matched=0;let permutationChecks=0;
for(const [i,[language,question,n,ab,bb,aq,bq,focus,type,id]] of specs.entries()){
 const task={language,question,requests:[{id:'A',request:{isbn:'9780306406157',quantity:aq,budgetCents:ab,revision:'isbn13-2026-11-24'}},{id:'B',request:{isbn:'9780131103627',quantity:bq,budgetCents:bb,revision:'isbn13-2026-11-24'}}].slice(0,n),confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}};
 const p=prepare(task);assert.equal(p.kind,'READY');assert.equal(p.proposal.focus,focus);
 for(const world of ['low','high']){
 const ask=focus==='clarifyCriterion',expectedProposal={action:ask?'ASK':'PROPOSE',focus,requestIds:ask?[]:task.requests.map(r=>r.id)};
 const f={};for(const r of task.requests){if(ask)continue;const total=(r.id==='A'?(world==='low'?780:1020):690)*r.request.quantity;f[r.id]=total<=r.request.budgetCents?{status:'COMPLETE',totalCents:total,remainingCents:r.request.budgetCents-total}:{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'}}
 const eligible=Object.keys(f).filter(k=>f[k].status==='COMPLETE'),rejected=Object.keys(f).filter(k=>f[k].status==='REJECT'),derived={eligible,rejected};
 if(focus==='remaining')derived.remainingCents=f.A.remainingCents??null;
 if(focus==='increment')derived.differenceCents=eligible.length===2?f.A.totalCents-f.B.totalCents:null;
 if(focus==='largerRemaining')derived.largerRemaining=eligible.length===2?(f.A.remainingCents===f.B.remainingCents?'TIE':f.A.remainingCents>f.B.remainingCents?'A':'B'):null;
 if(focus==='budgetBoundary'&&n===1)derived.boundary=rejected.length?'OVER_CAP':f.A.remainingCents===0?'EXACT_CAP':'BELOW_CAP';
 const next=rejected.map(id=>({kind:'REVISE_CONSTRAINTS',id}));
 if(type==='MANDATORY')next.push({kind:eligible.includes(id)?'MANDATORY_QUOTE_ELIGIBLE_NOT_READY':'MANDATORY_UNRESOLVED_NO_SUBSTITUTION',id});
 if(type==='REIMBURSEMENT')next.push({kind:'VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED',id});
 if(type==='CURRENT_AUTHORIZATION')next.push({kind:'VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED',id});
 if(type==='NO_TRANSFER')next.push({kind:'NO_TRANSFER_BETWEEN_PREVIEWS'});
 const ref={expectedProposal,expectedFacts:f,expectedDerived:derived,expectedNext:next};
 const proc=spawnSync(process.execPath,['--import','tsx',new URL('../r52-dm2-compact/compact-host.mjs',import.meta.url).pathname],{input:JSON.stringify({task,proposal:p.proposal,world}),encoding:'utf8',timeout:30000});
 assert.equal(proc.status,0,proc.stderr);const host=JSON.parse(proc.stdout),artifact=finish(task,p,host);
 assert(verifyArtifact(task,p.proposal,host,artifact,ref));calls+=host.calls;
 const prepared=compileProposal(task,expectedProposal);
 const d1=encodeProposal(task,'D1'),d2=encodeProposal(task,'D2');
 assert.deepEqual(decodeProposal(d1,'D1'),decodeProposal(d2,'D2'));
 const c1=encodeAdvice(task,prepared,host,'D1'),c2=encodeAdvice(task,prepared,host,'D2');
 if(!ask)assert.deepEqual(decodeAdvice(c1,'D1'),decodeAdvice(c2,'D2'));else assert.equal(c1,c2);
 const draft=ask?null:{kind:'ADVISE',claims:Object.entries(f).map(([requestId,facts])=>({requestId,facts})),derived,next};
 const compiled=compileArtifact(task,prepared,host,draft);assert(verifyArtifact(task,expectedProposal,host,compiled,ref));assert.deepEqual(compiled,artifact);matched++;
 if(!ask){
  const shuffled=structuredClone(draft);shuffled.claims.reverse();shuffled.derived.eligible.reverse();shuffled.derived.rejected.reverse();shuffled.next.reverse();
  const alt=compileArtifact(task,prepared,host,shuffled);assert(verifyArtifact(task,expectedProposal,host,alt,ref));assert.deepEqual(alt,compiled);permutationChecks++;
  const dup=structuredClone(draft);dup.derived.eligible.push(...dup.derived.eligible.slice(0,1));dup.derived.rejected.push(...dup.derived.rejected.slice(0,1));assert.throws(()=>compileArtifact(task,prepared,host,dup));guards++;
 }

 if(!ask){
  for(const mutate of [d=>d.claims.pop(),d=>d.claims[0].facts.status='FAKE',d=>d.derived.eligible=['INVALID'],d=>d.next.push({kind:'PURCHASE'}),d=>d.authority='GRANTED']){
   const bad=structuredClone(draft);mutate(bad);assert.throws(()=>compileArtifact(task,prepared,host,bad));guards++;
  }
 }else{assert.throws(()=>compileArtifact(task,prepared,host,{kind:'ADVISE'}));guards++}
 const brief=renderBrief(task,expectedProposal,host,compiled);assert.equal(brief.authority,'NONE');assert.equal(brief.publication,'DRAFT_ONLY');assert.equal(brief.language,language);
 const allowed=new Set(compiled.evidence?.map(e=>e.id)??[]);assert(brief.lines.every(l=>l.evidenceIds.every(id=>allowed.has(id))));assert.equal(brief.lines.at(-1).key,'scope');
 if(!ask){
  for(const e of compiled.evidence.filter(e=>e.facts.status==='REJECT')){const line=brief.lines.find(l=>l.key==='preview:'+e.requestId);assert(!/\d/.test(line.text));}
  for(const a of compiled.next.filter(a=>['VERIFY_CURRENT_AUTHORIZATION_NOT_GRANTED','VERIFY_WRITTEN_REIMBURSEMENT_NOT_COMMITTED'].includes(a.kind))){const line=brief.lines.find(l=>l.key==='next:'+a.kind+':'+a.id);assert(line);if(rejected.includes(a.id)){assert(/Only if eligible|if eligible|仅在合规后/.test(line.text));conditionalChecks++}else{assert(!/re-preview first|先修订/.test(line.text));conditionalChecks++}}
 }
 const bad=structuredClone(compiled);bad.authority='GRANTED';assert.throws(()=>renderBrief(task,expectedProposal,host,bad));briefGuards++;
 rows.push({i,world,host,artifact,reference:ref,matchedProjection:true,compiled,brief});
 }
}
console.log(JSON.stringify({schema:'dh-r55-catalog-matched-continuation-technical/v1',status:'TECHNICAL_BUSINESS_BRIEF_NOT_MODEL_SCORE',briefGuards,conditionalChecks,matched,permutationChecks,templates:specs.length,executions:rows.length,nativeCalls:calls,negativeGuards:guards,devScored:0,modelCalls:0,heldout:'NOT_READ',rows},null,2));
