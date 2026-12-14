import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { SQLiteDatabaseElement, StandardWorkflowSession } from '@kaicreator/domain-harness';
import { solveResourceSchedule } from '@kaicreator/dh-ext-solver';
import { BookCatalogElement } from '../../../native-domain-app/combined/book-catalog.ts';
import { forecastWorkflow, loadPolicyFile } from '../r4-small-dm1/forecast-workflow.mjs';

// Synthetic development fault controls; no independent reference or model qualification.
test('Catalog native guards reject stale quote and absent or invalid input', async () => {
  const dir=mkdtempSync(join(tmpdir(),'dh-r59-guard-'));
  const db=new SQLiteDatabaseElement(join(dir,'synthetic.sqlite'));
  const revision='isbn13-2026-11-24', isbn='9780306406157';
  const request={isbn,quantity:2,budgetCents:5000,revision};
  try {
    db.transaction(tx=>{
      tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
      tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['sim-guard',revision,isbn,'synthetic-guard',1234,160,19]);
    });
    const catalog=new BookCatalogElement(db,'sim-guard');
    const run=async req=>{
      const outer=await new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2}).run(async root=>({status:'COMPLETE',value:await catalog.planIn(root,req)}));
      assert.equal(outer.status,'COMPLETE');return outer.value;
    };
    const absent=await run({...request,quantity:undefined});
    const invalid=await run({...request,quantity:0});
    assert.equal(absent.status,'ASK');assert.equal(absent.reason.code,'BOOK_INPUT_REQUIRED');
    assert.equal(invalid.status,'REJECT');assert.equal(invalid.reason.code,'BOOK_INPUT_INVALID');
    assert.equal(catalog.handled,0);
    const first=await run(request);assert.equal(first.status,'COMPLETE');assert.equal(first.value.totalCents,2468);
    // The fixture owner changes authoritative state; native verification must refuse old plan.
    db.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND isbn=?',[1450,'sim-guard',isbn]));
    const stale=catalog.verifyCurrent(request,first.value);
    assert.equal(stale.status,'REJECT');assert.equal(stale.reason.code,'CATALOG_PLAN_NOT_CURRENT');
    const fresh=await run(request);assert.equal(fresh.status,'COMPLETE');assert.equal(fresh.value.totalCents,2900);
    assert.equal(catalog.verifyCurrent(request,fresh.value).status,'COMPLETE');
    const snapshot=db.select('SELECT price FROM books WHERE tenant=? AND isbn=?',['sim-guard',isbn],2);
    assert.equal(snapshot[0].price,1450);
    console.log(JSON.stringify({scope:'Catalog native guard DEV',absent:absent.status,invalid:invalid.status,stale:stale.status,old:2468,fresh:2900,actualReadPlans:catalog.handled,model:'NOT_RUN'}));
  } finally { db.close();rmSync(dir,{recursive:true,force:true}); }
});
function state(){
  const tasks=['x','y'].flatMap((order,i)=>['inspection','repair','qc'].map((machine,j)=>({
    id:order+'-'+machine,order,machine,duration:j===1&&i===0?null:j===1?3:1,
    after:j===0?[]:[order+'-'+['inspection','repair','qc'][j-1]],workload:i===0?21:34,
    readAvailable:true,provenance:j===1&&i===0?'MISSING':'SIMULATED_KNOWN'
  })));
  return {confirmedHypothetical:true,allowEstimates:false,remainingEvidence:2,tolerance:2,readCost:0,estimateCost:1,
    policy:{revision:'r59-guard-synthetic',horizon:12,closed:{}},tasks,history:[],failedReads:[],terminal:false,solved:false,dueSlot:12};
}
test('Workshop actual native guard refuses unconfirmed and exhausted-budget worlds', async()=>{
  const policy=loadPolicyFile(fileURLToPath(new URL('../r4-small-dm1/linear.json',import.meta.url)));
  for(const s of [{...state(),confirmedHypothetical:false},{...state(),remainingEvidence:0}]){
    const before=globalThis.structuredClone(s);
    let reads=0,solves=0;
    const r=await forecastWorkflow(s,()=>{reads++;return 2;},(p,l)=>{solves++;return solveResourceSchedule(p,l);},policy);
    assert.equal(r.status,'ASK');assert.equal(reads,0);assert.equal(solves,0);assert.equal(r.effects,0);assert.deepEqual(s,before);
    console.log(JSON.stringify({scope:'Workshop native guard DEV',confirmed:s.confirmedHypothetical,budget:s.remainingEvidence,status:r.status,modelCalls:r.modelCalls,reads,solves,effects:r.effects}));
  }
});
test('Workshop rejects deliberately invalid choice before any read or solve',async()=>{
  const s=state(),before=globalThis.structuredClone(s);
  let reads=0,solves=0,injected=0;
  const r=await forecastWorkflow(s,()=>{reads++;return 2;},(p,l)=>{solves++;return solveResourceSchedule(p,l);},()=>{injected++;return 'not-an-eligible-id';});
  assert.equal(r.status,'REJECT');assert.equal(r.reason,'NATIVE_MASK');assert.equal(injected,1);assert.equal(reads,0);assert.equal(solves,0);assert.equal(r.effects,0);assert.deepEqual(s,before);
  console.log(JSON.stringify({scope:'Workshop fault injection DEV, not model quality',status:r.status,reason:r.reason,injected,reads,solves,effects:r.effects}));
});
test('Workshop actual pinned model on failed measurement safely stops',async()=>{
  const policy=loadPolicyFile(fileURLToPath(new URL('../r4-small-dm1/linear.json',import.meta.url)));
  const s=state(),before=globalThis.structuredClone(s);let reads=0,solves=0;
  const r=await forecastWorkflow(s,id=>{assert.equal(id,'x-repair');reads++;return null;},(p,l)=>{solves++;return solveResourceSchedule(p,l);},policy);
  assert.equal(r.status,'ASK');assert.equal(reads,1);assert.equal(solves,0);assert.equal(r.effects,0);assert.ok(r.modelCalls>=1);assert.deepEqual(s,before);
  console.log(JSON.stringify({scope:'Workshop actual model failed-read DEV',status:r.status,reads,solves,effects:r.effects,modelCalls:r.modelCalls,trace:r.trace}));
});
