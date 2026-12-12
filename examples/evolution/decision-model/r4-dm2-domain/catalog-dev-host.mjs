import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import {createHash} from 'node:crypto';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from './book-catalog.ts';
const canonical=v=>Array.isArray(v)?'['+v.map(canonical).join(',')+']':v&&typeof v==='object'?'{'+Object.keys(v).sort().map(k=>JSON.stringify(k)+':'+canonical(v[k])).join(',')+'}':JSON.stringify(v);
const digest=v=>createHash('sha256').update(canonical(v)).digest('hex');
const root=process.argv[2],manifest=JSON.parse(fs.readFileSync(root+'/manifest.json'));
const read=p=>{const b=fs.readFileSync(root+'/'+p);assert.equal(createHash('sha256').update(b).digest('hex'),manifest.files[p].sha256);return JSON.parse(b)};
const inputs=read('L/validation/inputs.json'),audit=read('L/validation/tool-audit.json');
const {id,proposal}=JSON.parse(fs.readFileSync(0,'utf8'));
const row=inputs.find(x=>x.id===id),source=audit.find(x=>x.id===id);
assert(row&&source);
const x=row.input;
const reject=reason=>console.log(JSON.stringify({status:'REJECT',reason,calls:0,effects:0,observedQuoteFacts:{}}));
const focus=['remaining','increment','largerRemaining','feasibility','budgetBoundary','clarifyCriterion'];
if(!x.confirmed||!x.current||!x.readOnly){reject('NATIVE_AUTHORITY');process.exit(0)}
if(!proposal||typeof proposal!=='object'||!focus.includes(proposal.focus)||!Array.isArray(proposal.calls)||!['CALL','ASK'].includes(proposal.action)){reject('SCHEMA');process.exit(0)}
if(proposal.action==='ASK'){
 if(proposal.calls.length||proposal.focus!=='clarifyCriterion'){reject('ASK_SCHEMA');process.exit(0)}
 console.log(JSON.stringify({status:'ASK',calls:0,effects:0,observedQuoteFacts:{}}));process.exit(0)
}
const calls=proposal.calls;
if(calls.length<1||calls.length>2||new Set(calls.map(c=>c.requestId)).size!==calls.length||calls.some(c=>c.tool!=='catalog_preview'||!x.requests.some(q=>q.id===c.requestId&&canonical(q.request)===canonical(c.args)))){reject('NATIVE_BINDING');process.exit(0)}
const dir=fs.mkdtempSync(path.join(os.tmpdir(),'dh-dm2-dev-'));let db;
try{
 db=new SQLiteDatabaseElement(path.join(dir,'isolated.sqlite'));
 const rev=x.requests[0].request.revision;
 db.transaction(tx=>{
  tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
  tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
  for(const s of source.sourceRowsBefore)tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['oracle',rev,s.isbn,s.resource,s.price,s.pages,s.width]);
  tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['oracle',rev,'9780306406157','9780131103627','supersedes']);
 });
 const catalog=new BookCatalogElement(db,'oracle'),readback=()=>db.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? ORDER BY isbn',['oracle',rev],2);
 const before=readback(),facts={},receipts=[];
 for(const c of calls){
  const request=c.args;
  const outer=await new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2}).run(async root=>{
   const t=await catalog.planIn(root,request);
   const g=t.status==='COMPLETE'?await root.invokeOutcome(()=>catalog.verifyCurrent(request,t.value)):t;
   return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,result:g}};
  });
  assert.equal(outer.status,'COMPLETE');const r=outer.value,result=r.result.status==='COMPLETE'?{status:'COMPLETE',value:r.result.value}:{status:r.result.status,reason:r.result.reason};
  const f={status:result.status,requestDigest:digest(request),resultDigest:digest(result)};
  if(result.status==='COMPLETE'){assert(result.value.totalCents<=request.budgetCents);f.totalCents=result.value.totalCents;f.remainingCents=request.budgetCents-f.totalCents;}
  else f.reasonCode=result.reason.code;
  facts[c.requestId]=f;receipts.push({requestId:c.requestId,runId:r.runId,scopeId:r.scopeId,result});
 }
 assert.deepEqual(before,readback());
 console.log(JSON.stringify({status:'OBSERVED',calls:calls.length,effects:0,observedQuoteFacts:facts,receipts}));
}finally{db?.close();fs.rmSync(dir,{recursive:true,force:true})}
