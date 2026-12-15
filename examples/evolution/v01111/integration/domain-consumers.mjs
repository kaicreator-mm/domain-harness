import assert from 'node:assert/strict';
import {isDeepStrictEqual} from 'node:util';
import {mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {SQLiteDatabaseElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {incumbent,prepare,digest,messages} from '../growth/incumbent.mjs';
import {composeContext} from '../growth/compose-context.mjs';
import {verifyFullPlan} from '../repair/verify-full-plan.mjs';
const snapshot=db=>digest({books:db.select('SELECT * FROM books ORDER BY tenant,revision,isbn',[],32),editions:db.select('SELECT * FROM editions ORDER BY tenant,revision,newer,older',[],32)});
async function withFixture(input,fn){const dir=mkdtempSync(join(tmpdir(),'dh-m04-catalog-'));const db=new SQLiteDatabaseElement(join(dir,'catalog.sqlite'));try{
 db.transaction(tx=>{tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);for(const b of input.books)tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',b);for(const e of input.editions??[])tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',e);});
 return await fn(db);
 }finally{db.close();rmSync(dir,{recursive:true,force:true});}}
async function invokeNative(limits,fn){let before,after,runId,scopeId;const session=new StandardWorkflowSession(limits);const result=await session.run(async root=>{runId=root.runId;scopeId=root.scopeId;before=root.remaining();const out=await fn(root);after=root.remaining();return out;});return {result,runId,scopeId,calls:before.calls-after.calls,steps:before.steps-after.steps};}
function summarizeAdvice(task,x,host){const ids=new Set(host.receipts.map(r=>'preview:'+r.requestId));const lines=x.context??[];const tags=lines.map(l=>l.tag).sort();const evidenceBound=new Set(tags).size===tags.length&&lines.every(l=>Object.hasOwn(messages,l.tag)&&l.text===messages[l.tag][task.language==='zh'?1:0]&&typeof l.witness==='string'&&task.question.includes(l.witness)&&l.evidenceIds.length===2&&l.evidenceIds.every(id=>ids.has(id)))&&(!x.brief||x.brief.authority==='NONE'&&x.brief.publication==='DRAFT_ONLY'&&x.brief.lines.every(l=>l.evidenceIds.every(id=>ids.has(id))));return {status:x.status,tags,quotes:x.quotes,authority:x.authority,publication:x.publication,evidenceBound,context:lines,brief:x.brief};}
const summarizePlan=x=>{if(x.status!=='COMPLETE')return{status:x.status};const {isbn,resource,quantity,totalCents,comparable,predecessor}=x.value;return{status:'COMPLETE',value:{isbn,resource,quantity,totalCents,comparable,predecessor}};};
/** Real bounded read-only native task on an isolated authoritative snapshot; caller passes no evaluator labels. */
export async function consumeCatalog(scope,mode,input){assert(['growth','repair'].includes(scope));assert(['incumbent','candidate'].includes(mode));return withFixture(input,async db=>{
 const catalog=new BookCatalogElement(db,input.tenant);
 if(scope==='growth'){
  const task=input.task,pre=snapshot(db),prepared=prepare(task),receipts=[],runs=[];const ask=prepared.kind==='READY'&&prepared.proposal.action==='ASK';
  for(const q of ask?[]:task.requests){const n=await invokeNative({maxCalls:2,maxSteps:8,maxDepth:1},root=>catalog.planIn(root,q.request));assert(['COMPLETE','REJECT'].includes(n.result.status));runs.push(n);receipts.push({requestId:q.id,requestDigest:digest(q.request),resultDigest:digest(n.result),runId:n.runId,scopeId:n.scopeId,result:n.result});}
  const host={effects:0,calls:receipts.length,receipts,status:ask?'ASK':'OBSERVED'};
  const adv=await invokeNative({maxCalls:2,maxSteps:8,maxDepth:0},root=>root.invoke(()=>{const base=incumbent(task,host,prepared);const value=mode==='candidate'?composeContext(task,host,base):base;if(mode==='candidate'){assert.deepEqual(value.quotes,base.quotes);assert(base.context.every(old=>value.context.some(l=>isDeepStrictEqual(old,l))));if(base.brief)assert.deepEqual(value.brief,base.brief);}return summarizeAdvice(task,value,host);}));
  assert.equal(adv.result.status,'COMPLETE');const calls=runs.reduce((n,r)=>n+r.calls,adv.calls),steps=runs.reduce((n,r)=>n+r.steps,adv.steps);assert(calls<=8&&steps<=30);assert.equal(snapshot(db),pre);assert.equal(new Set(receipts.map(r=>r.runId)).size,receipts.length);
  return {output:adv.result.value,actualRun:adv.runId,receipts,cost:{calls,steps,modelCalls:0},sourceUnchanged:true,effects:0};
 }
 const prior=await invokeNative({maxCalls:2,maxSteps:5,maxDepth:1},root=>catalog.planIn(root,input.input));assert.equal(prior.result.status,'COMPLETE');
 db.transaction(tx=>{for(const c of input.changes)tx.run(c.sql,c.args);});
 const pre=snapshot(db);const verified=await invokeNative({maxCalls:8,maxSteps:24,maxDepth:2},root=>mode==='candidate'?verifyFullPlan(root,catalog,input.verifyInput,prior.result.value):root.invokeOutcome(()=>catalog.verifyCurrent(input.verifyInput,prior.result.value)));assert.equal(snapshot(db),pre);assert(verified.calls<=8&&verified.steps<=24);
 return {output:summarizePlan(verified.result),actualRun:verified.runId,priorRun:prior.runId,priorRef:digest(prior.result),currentRef:digest(verified.result),cost:{calls:verified.calls,steps:verified.steps,setupCalls:prior.calls,modelCalls:0},sourceUnchanged:true,effects:0};
 });}
