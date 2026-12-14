import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
import {project,bind,focus} from './compact.mjs';
import {loadTechnicalRows,balancedContext,nativeProposal,nativeFacts,screenAdvice} from './research_routes.mjs';
const bytes=readFileSync(new URL('./m113-compact-train.json',import.meta.url)),rows=loadTechnicalRows(bytes);
let checks=0;const check=(id,fn)=>{fn();checks++};
const A={id:'A',request:{isbn:'9780306406157',revision:'isbn13-2026-11-24',quantity:2,budgetCents:1800}},B={id:'B',request:{isbn:'9780131103627',revision:'isbn13-2026-11-24',quantity:1,budgetCents:1800}};
const task=(language,question,requests)=>({language,question,requests,confirmed:true,current:true,readOnly:true,limits:{maxDistinctTools:2,maxModelTurns:3}});
const tech=[task('en','For the confirmed lot, how much money is left for packaging after buying the books?',[A]),task('zh','从方案甲换到乙要多花多少钱？数量已经确认。',[A,B]),task('en','zxq unrelated unknown request',[A,B])];
const selections=[],native=[];
check('pin-reject',()=>assert.throws(()=>loadTechnicalRows(Buffer.concat([bytes,Buffer.from(' ')]))));
for(const t of tech){
 const p=project(t),c=balancedContext(rows,p);check('balanced-six',()=>{assert.deepEqual(c.audit.map(x=>x.group),focus);assert.equal(new Set(c.audit.map(x=>x.family)).size,6);assert.equal(c.examples.length,6);assert(c.examples.every(e=>e.input.language===p.language&&e.input.question!==p.question&&!Object.hasOwn(e,'id')&&!Object.hasOwn(e,'family')&&!Object.hasOwn(e.input,'observedQuoteFacts')));assert.deepEqual(c,balancedContext(rows,p))});
 selections.push({question:t.question,audit:c.audit});
 const n=nativeProposal(rows,t);bind(t,n.proposal);native.push({question:t.question,...n});
}
check('native same information',()=>{assert.equal(native[0].proposal.focus,'remaining');assert.equal(native[0].status,'RULE_MATCH');assert.equal(native[1].proposal.focus,'increment');assert.equal(native[1].status,'RULE_MATCH');assert.equal(native[2].status,'ABSTAIN')});
const host=(t,p,world)=>{const z=spawnSync(process.execPath,['--experimental-transform-types',fileURLToPath(new URL('./compact-host.mjs',import.meta.url))],{input:JSON.stringify({task:t,proposal:p,world}),encoding:'utf8',timeout:30000});assert.equal(z.status,0,z.stderr);return JSON.parse(z.stdout)};
const outputs=[],runIds=new Set();
for(const world of ['low','high'])for(let i=0;i<tech.length;i++){
 const t=tech[i],n=native[i],h=host(t,n.proposal,world);
 check('native actual authority',()=>{assert.equal(h.effects,0);assert.equal(h.calls,n.proposal.requestIds.length);assert.equal(h.status,n.status==='ABSTAIN'?'ASK':'OBSERVED');for(const r of h.receipts){assert(!runIds.has(r.runId));runIds.add(r.runId)}});
 if(h.status==='OBSERVED'){
  const rendered=nativeFacts(h.post),s=screenAdvice(h.post,{focus:h.post.focus,explanation:rendered.explanation});
  check('native deterministic rendering',()=>{assert.equal(s.status,'SEMANTIC_REVIEW_REQUIRED');assert.deepEqual(s.verifiedFacts,h.post.observedQuoteFacts);assert.equal(s.authoritativeText,rendered.explanation);assert.equal(s.semanticStatus,'NOT_REVIEWED')});
  const context=balancedContext(rows,h.post);check('post context',()=>{assert(context.examples.every(x=>x.input.stage==='ADVISE'&&x.input.language===h.post.language&&x.input.focus===h.post.focus&&x.input.question!==h.post.question));assert.equal(new Set(context.audit.map(x=>x.family)).size,context.audit.length)});
  outputs.push({world,fixture:i,host:h,native:rendered,postContext:context.audit});
 }else outputs.push({world,fixture:i,host:h});
}
assert.equal(runIds.size,6);
const low=outputs.find(x=>x.fixture===0&&x.world==='low').host.post,high=outputs.find(x=>x.fixture===0&&x.world==='high').host.post;
check('changed actual result',()=>{assert.equal(low.observedQuoteFacts.A.remainingCents,240);assert.deepEqual(high.observedQuoteFacts.A,{status:'REJECT',reasonCode:'BOOK_OVER_BUDGET'});assert.notEqual(nativeFacts(low).explanation,nativeFacts(high).explanation)});
const bad=[
 [low,{focus:'remaining',explanation:'A has 999 cents left.'},'UNBOUND_NUMBER_OR_CURRENCY'],
 [low,{focus:'remaining',explanation:'A: verified book spend 240 cents; remaining 1560 cents.'},'UNBOUND_NUMBER_OR_CURRENCY'],
 [high,{focus:'remaining',explanation:'A: verified book spend 1560 cents; remaining 240 cents.'},'UNBOUND_NUMBER_OR_CURRENCY'],
 [high,{focus:'remaining',explanation:'金额为１２３分。'},'UNBOUND_NUMBER_OR_CURRENCY'],
 [high,{focus:'remaining',explanation:'$ unknown'},'UNBOUND_NUMBER_OR_CURRENCY'],
 [low,{focus:'feasibility',explanation:'A is fine'},'SCHEMA_OR_FOCUS'],
 [low,{focus:'remaining',explanation:'',facts:{}},'SCHEMA_OR_FOCUS']
];
for(const [p,o,reason] of bad)check('reject '+reason,()=>{const s=screenAdvice(p,o);assert.equal(s.status,'REJECT');assert.equal(s.reason,reason);assert.equal(s.authoritativeText,nativeFacts(p).explanation)});
check('number words not proven',()=>{const s=screenAdvice(high,{focus:'remaining',explanation:'There are twenty cents left.'});assert.equal(s.status,'SEMANTIC_REVIEW_REQUIRED');assert.equal(s.semanticStatus,'NOT_REVIEWED');assert.equal(s.authoritativeText,nativeFacts(high).explanation)});
let trainPost={review:0,reject:0};
for(const r of rows.filter(r=>r.stage==='ADVISE')){
 const v=screenAdvice(r.prompt,r.completion);assert.deepEqual(v.verifiedFacts,r.prompt.observedQuoteFacts);trainPost[v.status==='REJECT'?'reject':'review']++;
}
console.log(JSON.stringify({status:'PASS_TECHNICAL_ROUTES',node:process.version,checks,technicalTrainRows:rows.length,balancedSelections:selections,nativeBaseline:native,actualNativeCalls:runIds.size,actualCases:outputs.length,outputs,trainingPostScreen:trainPost,formalFit:0,referenceAccess:'NONE',limits:'technical fixture only; conservative numeric screen is not semantic verification; no independent data or model performance'}));
