import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';import {tmpdir} from 'node:os';import {join} from 'node:path';import {performance} from 'node:perf_hooks';
import {SQLiteDatabaseElement,StandardWorkflowSession} from '@kaicreator/domain-harness';
import {BookCatalogElement} from './book-catalog.ts';
import {verifyFullPlan} from './verify-full-plan.mjs';
import {roster,budgets} from './reference.mjs';import {score,summarize} from './score.mjs';
async function run(catalog,input,prior,action){let before,after;const start=performance.now();const session=new StandardWorkflowSession(budgets);const result=await session.run(async root=>{before=root.remaining();const r=await action(root,catalog,input,prior);after=root.remaining();return r;});return {output:summarize(result),before,after,handled:catalog.handled,elapsedMs:performance.now()-start};}
const rows=[];for(const row of roster.filter(x=>x.group==='eval')){
 const folder=mkdtempSync(join(tmpdir(),'dh-rfe11-catalog-'));const db=new SQLiteDatabaseElement(join(folder,'catalog.sqlite'));try{
  db.transaction(tx=>{tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);for(const b of row.books)tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',b);for(const e of row.editions)tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',e);});
  const beforeCatalog=new BookCatalogElement(db,row.tenant);
  const original=await beforeCatalog.plan(row.input,{maxCalls:2,maxSteps:5,maxDepth:1});assert.equal(original.status,'COMPLETE',row.family);
  db.transaction(tx=>{for(const c of row.changes)tx.run(c.sql,c.args);});
  const incumbent=await run(new BookCatalogElement(db,row.tenant),row.verifyInput,original.value,(root,catalog,input,prior)=>root.invokeOutcome(()=>catalog.verifyCurrent(input,prior)));
  const candidate=await run(new BookCatalogElement(db,row.tenant),row.verifyInput,original.value,verifyFullPlan);
  rows.push({family:row.family,change:row.change,incumbent:incumbent.output,candidate:candidate.output,incumbentCost:{before:incumbent.before,after:incumbent.after,handled:incumbent.handled,elapsedMs:incumbent.elapsedMs},candidateCost:{before:candidate.before,after:candidate.after,handled:candidate.handled,elapsedMs:candidate.elapsedMs}});
 }finally{db.close();rmSync(folder,{recursive:true,force:true});}
}
const result=score(rows);console.log(JSON.stringify({status:'ACTUAL_MATCHED_CATALOG_REPAIR_RESEARCH',result,rows,scope:'same-author non-blind synthetic evaluation, isolated read-only snapshots; no production or independent qualification',futureExecuted:0,externalEffects:0}));assert(result.pass,JSON.stringify(result));
