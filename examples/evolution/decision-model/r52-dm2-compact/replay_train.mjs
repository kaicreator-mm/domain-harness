// Technical teacher-forced train-only adapter replay; no model inference or heldout.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {StandardWorkflowSession,SQLiteDatabaseElement} from '@kaicreator/domain-harness';
import {BookCatalogElement} from '../../../native-domain-app/combined/book-catalog.ts';
import {compileTrainRow,project,bind,observe,digest} from './compact.mjs';
const [source,out]=process.argv.slice(2);assert(source&&out);
const sha=b=>createHash('sha256').update(b).digest('hex'),read=n=>readFileSync(join(source,n)),manifest=JSON.parse(read('manifest.json'));
function pinned(n){const b=read(n);assert.equal(sha(b),manifest.files['L/train/'+n].sha256);return JSON.parse(b)}
const rows=pinned('model-train.json'),audit=pinned('tool-audit.json');
assert.equal(sha(read('model-train.json')),'a061f7bd81b3d52cf0ea693e19506882afc1acd561f8f75d7ad3435fbcaa4d38');
assert.equal(rows.length,64);assert.equal(new Set(rows.map(r=>r.family)).size,32);assert.equal(audit.length,64);
const by=new Map(audit.map(r=>[r.id,r]));assert.equal(by.size,64);
const samples=[],receipts=[],runIds=new Set(),negative=[];
const reject=(name,fn)=>{assert.throws(fn);negative.push(name)};
const x=rows[0].input,p={action:'PROPOSE',focus:'remaining',requestIds:['A']};
for(const [k,v] of [['confirmed',false],['current',false],['readOnly',false]])reject(k,()=>project({...x,[k]:v}));
reject('invented-id',()=>bind(x,{...p,requestIds:['Z']}));
reject('duplicate-id',()=>bind(x,{...p,requestIds:['A','A']}));
reject('raw-args',()=>bind(x,{...p,args:x.requests[0].request}));
reject('wrong-ask',()=>bind(x,{...p,action:'ASK'}));
reject('unknown-focus',()=>bind(x,{...p,focus:'unknown'}));
reject('extra-call',()=>bind(x,{...p,requestIds:['A','B','C']}));
reject('early-result',()=>project({...x,observedQuoteFacts:{}}));
const stages={PROPOSE:0,ADVISE:0},languages={en:0,zh:0},counts={asks:0,calls:0,complete:0,reject:0,effects:0,parity:0},focusCounts={};
for(const row of rows){
 const a=by.get(row.id),compiled=compileTrainRow(row,a),proposal=compiled[0].completion,task=row.input;
 assert.deepEqual(Object.keys(compiled[0].prompt).sort(),['actionOptions','focusOptions','language','question','requestIds','stage']);
 assert(!('requests' in compiled[0].prompt));assert.deepEqual(compiled[0].prompt.requestIds,task.requests.map(q=>q.id));
 samples.push(...compiled);for(const s of compiled)stages[s.stage]++;
 languages[task.language]++;focusCounts[proposal.focus]=(focusCounts[proposal.focus]??0)+1;
 const calls=bind(task,proposal);
 if(!calls.length){counts.asks++;assert.equal(compiled.length,1);receipts.push({id:row.id,proposal,actual:[],effects:0});continue}
 const dir=mkdtempSync(join(tmpdir(),'dh-r52-dm2-'));let db;
 try{
  db=new SQLiteDatabaseElement(join(dir,'isolated.sqlite'));const rev=task.requests[0].request.revision;
  db.transaction(tx=>{
   tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
   tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
   for(const r of a.sourceRowsBefore)tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['oracle',rev,r.isbn,r.resource,r.price,r.pages,r.width]);
   tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['oracle',rev,'9780306406157','9780131103627','supersedes']);
  });
  const readback=()=>db.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? ORDER BY isbn',['oracle',rev],32);
  const before=readback(),catalog=new BookCatalogElement(db,'oracle'),actual=[];
  for(const c of calls){
   const outer=await new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2}).run(async root=>{
    const t=await catalog.planIn(root,c.args);
    const g=t.status==='COMPLETE'?await root.invokeOutcome(()=>catalog.verifyCurrent(c.args,t.value)):t;
    return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,result:g}};
   });
   assert.equal(outer.status,'COMPLETE');const r=outer.value;
   const result=r.result.status==='COMPLETE'?{status:'COMPLETE',value:r.result.value}:{status:r.result.status,reason:r.result.reason};
   const receipt={requestId:c.requestId,requestDigest:digest(c.args),resultDigest:digest(result),runId:r.runId,scopeId:r.scopeId,result};
   assert(!runIds.has(r.runId));runIds.add(r.runId);
   const old=a.receipts.find(z=>z.requestId===c.requestId);assert.equal(receipt.requestDigest,old.requestDigest);assert.equal(receipt.resultDigest,old.resultDigest);assert.deepEqual(result,old.result);
   actual.push(receipt);counts.calls++;counts.parity++;counts[result.status==='COMPLETE'?'complete':'reject']++;
  }
  assert.deepEqual(before,readback());const post=observe(task,proposal,actual);assert.deepEqual(post.input,compiled[1].prompt);
  receipts.push({id:row.id,proposal,actual,post:post.input,links:post.links,effects:0});
  if(row===rows[0]){
   reject('wrong-result-digest',()=>observe(task,proposal,[{...actual[0],resultDigest:'0'.repeat(64)}]));
   reject('missing-receipt',()=>observe(task,proposal,[]));
   reject('wrong-request-id',()=>observe(task,proposal,[{...actual[0],requestId:'Z'}]));
  }
 }finally{db?.close();rmSync(dir,{recursive:true,force:true})}
}
assert.deepEqual(stages,{PROPOSE:64,ADVISE:56});assert.deepEqual(languages,{en:32,zh:32});assert.equal(counts.asks,8);assert.equal(counts.calls,counts.parity);assert.equal(counts.calls,runIds.size);
mkdirSync(out,{recursive:false});const write=(n,x)=>{const b=JSON.stringify(x,null,2)+'\n';writeFileSync(join(out,n),b,{flag:'wx'});return sha(b)};
const report={schema:'dh-r52-dm2-compact-train-only-replay/v1',status:'ACTUAL_NATIVE_TECHNICAL_REPLAY_PASS_NO_MODEL',node:process.version,sourceRows:rows.length,families:32,stages,languages,focusCounts,counts,negativeRejected:negative,trainSha256:sha(read('model-train.json')),auditSha256:sha(read('tool-audit.json')),manifestSha256:sha(read('manifest.json')),sampleSha256:write('compact-train.json',samples),receiptSha256:write('actual-native-receipts.json',receipts),independentTest:'NOT_READ_NOT_RUN',modelInference:0,modelTraining:0,qualification:'NOT_QUALIFIED',limits:['Teacher-forced reference proposals from train only; actual existing SDK and isolated SQLite Catalog; not model decision performance.','New compact projection technical candidate; formal affected scope authorization/reference and model evaluation remain.','Semantic relevance of future model outputs requires evaluation; native verified facts are not model intelligence.']};
write('replay-summary.json',report);console.log(JSON.stringify(report));
