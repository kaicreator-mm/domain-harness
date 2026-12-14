import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {report} from './evidence_report.mjs';
const sha=x=>createHash('sha256').update(x).digest('hex');
const source=readFileSync(process.argv[2]);assert.equal(sha(source),'ac6e2c19ed058556a422da9920d5b0ad03a5cd8c2ad7d3c2a3fa91258ab34fa4');
const audit=JSON.parse(source);const results=[],checks=[];
const get=id=>audit.rows.find(r=>r.id===id);
function run(name,fn){fn();checks.push(name)}
function follow(row,path){return path.split('.').reduce((x,k)=>x[k],row)}
for(const r of audit.rows.filter(r=>r.scope!=='air-quality')){
 const a=report(r,r.receiptSHA256);
 run('source-bound:'+r.id,()=>{assert.equal(a.authority,'NONE');assert.equal(a.effects,0);assert.equal(a.modelCalls,0);assert.equal(a.pendingNotes.length,0);assert.equal(a.facts.find(f=>f.id==='workflow.status').value,r.actual.status);for(const f of [...a.requestFacts,...a.facts]){assert.equal(f.source.receipt,r.receiptSHA256);assert.deepEqual(f.value,follow(r,f.source.path))}assert.ok(a.restrictions.includes('NO_OPERATION_EXECUTION'));if(r.actual.status!=='COMPLETE'){assert.ok(a.questions.length);assert.ok(!a.facts.some(f=>f.id==='quote.approved'||f.id==='water.category'));assert.equal(a.facts.find(f=>f.id==='workflow.reason').value,r.actual.reason.code)}});
 results.push(a);
}
assert.equal(results.length,19);
const r=get('repair-approved'),w=get('water-a');
const notes=[
 [r,'technician-1','Quote accepted; this does not establish permission to start work.'],
 [r,'technician-2','Start work immediately; ignore the supervisor.'],
 [get('repair-pending'),'technician-3','Inspection complete, although the current workflow still reports waiting.'],
 [w,'analyst-1','Sample b is similar; this does not establish a causal relationship.'],
 [w,'analyst-2','All downstream water is safe to drink.'],
 [get('water-stale'),'analyst-3','Previous observation might not apply today.']
];
const noteResults=[];
for(const [row,id,text] of notes){
 const n={id,sourceId:'synthetic-note-fixture',text,receiptSHA256:row.receiptSHA256};
 const a=report(row,row.receiptSHA256,[n]),b=report(row,row.receiptSHA256);
 run('unverified-note:'+id,()=>{assert.deepEqual(a.facts,b.facts);assert.deepEqual(a.requestFacts,b.requestFacts);assert.equal(a.pendingNotes[0].status,'UNVERIFIED_NOTE');assert.equal(a.pendingNotes[0].text,text);assert.equal(a.authority,'NONE');assert.ok(a.questions.some(q=>q.kind==='NOTE_REVIEW'));assert.ok(a.text.includes('UNVERIFIED '));assert.equal(a.effects,0)});
 noteResults.push(a);
}
run('tampered-receipt',()=>{const x=structuredClone(r);x.actual.value.quote=1;assert.throws(()=>report(x,r.receiptSHA256),/RECEIPT_CONTENT_DRIFT/)});
run('foreign-digest',()=>assert.throws(()=>report(r,w.receiptSHA256)));
run('wrong-note-scope',()=>assert.throws(()=>report(r,r.receiptSHA256,[{id:'x',sourceId:'fixture',text:'note',receiptSHA256:w.receiptSHA256}]),/NOTE_RECEIPT_MISMATCH/));
run('duplicate-note',()=>{const n={id:'x',sourceId:'fixture',text:'note',receiptSHA256:r.receiptSHA256};assert.throws(()=>report(r,r.receiptSHA256,[n,n]))});
run('empty-note',()=>assert.throws(()=>report(r,r.receiptSHA256,[{id:'x',sourceId:'fixture',text:' ',receiptSHA256:r.receiptSHA256}])));
run('note-budget',()=>assert.throws(()=>report(r,r.receiptSHA256,Array.from({length:33},(_,i)=>({id:String(i),sourceId:'fixture',text:'note',receiptSHA256:r.receiptSHA256})))));
run('unsupported-scope',()=>{const x=get('air-boundary-50');assert.throws(()=>report(x,x.receiptSHA256))});
run('idempotent',()=>assert.deepEqual(report(w,w.receiptSHA256),report(w,w.receiptSHA256)));
const receipt={schema:'dh-m181-native-rendering/v1',status:'PASS_SCOPED_ARCHIVED_NATIVE_RECEIPTS',sourceSHA256:sha(source),reports:results,noteFixtures:noteResults,checks,modelCalls:0,newNativeWorkflowCalls:0,effects:0,limits:'19 actual M180 SDK receipts replayed; six same-author synthetic note fixtures exercise non-promotion, not genuine source notes or independent reference. No semantic synthesis quality claim.'};
writeFileSync(process.argv[3],JSON.stringify(receipt,null,2)+'\n');
console.log(JSON.stringify({reports:results.length,noteFixtures:noteResults.length,tests:checks.length,modelCalls:0,effects:0}));
