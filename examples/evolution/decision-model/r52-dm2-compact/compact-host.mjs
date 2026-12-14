// Isolated technical Catalog host. Never reads reference labels or a data split.
import assert from 'node:assert/strict';
import {readFileSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {bind,observe,digest} from './compact.mjs';
const {task,proposal,world}=JSON.parse(readFileSync(0,'utf8'));
const reject=reason=>({status:'REJECT',reason,calls:0,effects:0,receipts:[]});
let calls;try{calls=bind(task,proposal)}catch(e){console.log(JSON.stringify(reject(String(e.message))));process.exit(0)}
if(!calls.length){console.log(JSON.stringify({status:'ASK',calls:0,effects:0,receipts:[]}));process.exit(0)}
assert(['low','high'].includes(world));
const dir=mkdtempSync(join(tmpdir(),'dh-m116-catalog-'));let db;
try{
 db=new SQLiteDatabaseElement(join(dir,'isolated.sqlite'));
 const rev=task.requests[0].request.revision;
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
   const t=await catalog.planIn(root,c.args);
   const g=t.status==='COMPLETE'?await root.invokeOutcome(()=>catalog.verifyCurrent(c.args,t.value)):t;
   return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,result:g}};
  });
  assert.equal(outer.status,'COMPLETE');const r=outer.value;
  const result=r.result.status==='COMPLETE'?{status:'COMPLETE',value:r.result.value}:{status:r.result.status,reason:r.result.reason};
  receipts.push({requestId:c.requestId,requestDigest:digest(c.args),resultDigest:digest(result),runId:r.runId,scopeId:r.scopeId,result});
 }
 assert.deepEqual(before,snapshot());
 const post=observe(task,proposal,receipts);
 console.log(JSON.stringify({status:'OBSERVED',calls:calls.length,effects:0,receipts,post:post.input,links:post.links}));
}finally{db?.close();rmSync(dir,{recursive:true,force:true})}
