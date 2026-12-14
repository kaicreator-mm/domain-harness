import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { SQLiteDatabaseElement, StandardWorkflowSession } from '@kaicreator/domain-harness';
import { BookCatalogElement } from '../../../native-domain-app/combined/book-catalog.ts';

// B01 native serialized boundary DEV; not semantic model or independent qualification.
test('serialized catalog plans preserve tenant and quantity binding', async () => {
  const dir=mkdtempSync(join(tmpdir(),'dh-r59-serialized-'));
  const db=new SQLiteDatabaseElement(join(dir,'synthetic.sqlite'));
  const revision='isbn13-2026-11-24',isbn='9780306406157';
  const request={isbn,quantity:3,budgetCents:9000,revision};
  try {
    db.transaction(tx=>{
      tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)',[]);
      tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)',[]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['sim-a',revision,isbn,'resource-a',1100,160,19]);
      tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['sim-b',revision,isbn,'resource-b',1500,160,19]);
    });
    const a=new BookCatalogElement(db,'sim-a'), b=new BookCatalogElement(db,'sim-b');
    const snapshot=()=>db.select('SELECT tenant,resource,price FROM books ORDER BY tenant',[],2);
    const before=snapshot();
    const run=async catalog=>{
      const result=await new StandardWorkflowSession({maxCalls:10,maxSteps:20,maxDepth:2}).run(async root=>{
        const plan=await catalog.planIn(root,request);
        return {status:'COMPLETE',value:{plan,runId:root.runId,scopeId:root.scopeId}};
      });
      assert.equal(result.status,'COMPLETE');
      assert.equal(result.value.plan.status,'COMPLETE');
      assert.ok(result.value.runId&&result.value.scopeId);
      return result.value;
    };
    const x=await run(a),y=await run(b);
    assert.notEqual(x.runId,y.runId);
    const wire=JSON.parse(JSON.stringify(x.plan.value));
    assert.equal(wire.totalCents,3300);assert.equal(y.plan.value.totalCents,4500);
    assert.equal(a.verifyCurrent(request,wire).status,'COMPLETE');
    const cross=b.verifyCurrent(request,wire);
    const quantity=a.verifyCurrent({...request,quantity:2},wire);
    const tampered=a.verifyCurrent(request,{...wire,totalCents:1});
    for(const r of [cross,quantity,tampered]){
      assert.equal(r.status,'REJECT');assert.equal(r.reason.code,'CATALOG_PLAN_NOT_CURRENT');
    }
    assert.equal(a.handled,1);assert.equal(b.handled,1);
    assert.deepEqual(snapshot(),before);
    console.log(JSON.stringify({scope:'B01 native serialization DEV',roundTrip:'COMPLETE',crossTenant:cross.status,changedQuantity:quantity.status,tamperedTotal:tampered.status,totals:[3300,4500],zeroReadStateMutation:true}));
  } finally {db.close();rmSync(dir,{recursive:true,force:true});}
});
