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

// 开发方编写的全新合成夹具，仅验证实际执行链，不是独立参考或资格评价。
test('Catalog 实际原生工具对两个合成价格状态重新计算并核验', async () => {
  const dir = mkdtempSync(join(tmpdir(), 'dh-r59-catalog-'));
  const revision = 'isbn13-2026-11-24';
  const request = { isbn: '9780306406157', quantity: 3, budgetCents: 4500, revision };
  async function quote(price) {
    const db = new SQLiteDatabaseElement(join(dir, `synthetic-${price}.sqlite`));
    try {
      db.transaction(tx => {
        tx.run('CREATE TABLE books (tenant TEXT, revision TEXT, isbn TEXT, resource TEXT, price INTEGER, pages INTEGER, width INTEGER)', []);
        tx.run('CREATE TABLE editions (tenant TEXT, revision TEXT, newer TEXT, older TEXT, relation TEXT)', []);
        tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)', ['sim-dev', revision, request.isbn, 'synthetic-book-a', price, 180, 20]);
        tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)', ['sim-dev', revision, '9780131103627', 'synthetic-book-b', 900, 220, 22]);
      });
      const snapshot = () => db.select('SELECT isbn,resource,price,pages,width FROM books WHERE tenant=? AND revision=? ORDER BY isbn', ['sim-dev', revision], 2);
      const before = snapshot();
      const catalog = new BookCatalogElement(db, 'sim-dev');
      const outer = await new StandardWorkflowSession({ maxCalls: 10, maxSteps: 20, maxDepth: 2 }).run(async root => {
        const plan = await catalog.planIn(root, request);
        const result = plan.status === 'COMPLETE' ? await root.invokeOutcome(() => catalog.verifyCurrent(request, plan.value)) : plan;
        return { status: 'COMPLETE', value: { result, runId: root.runId, scopeId: root.scopeId } };
      });
      assert.equal(outer.status, 'COMPLETE');
      assert.ok(outer.value.runId && outer.value.scopeId);
      assert.deepEqual(snapshot(), before);
      assert.equal(catalog.handled, 1);
      return outer.value.result;
    } finally { db.close(); }
  }
  try {
    const a = await quote(1111);
    const b = await quote(1379);
    const c = await quote(1601);
    assert.equal(a.status, 'COMPLETE');
    assert.equal(b.status, 'COMPLETE');
    assert.equal(a.value.totalCents, 3333);
    assert.equal(b.value.totalCents, 4137);
    assert.equal(c.status, 'REJECT');
    assert.equal(c.reason.code, 'BOOK_OVER_BUDGET');
    console.log(JSON.stringify({lane:'A02-native-only',actualQuotes:2,budgetRejections:1,totals:[3333,4137],zeroReadStateMutation:true,dm2Model:'NOT_RUN'}));
  } finally { rmSync(dir, { recursive:true, force:true }); }
});

test('Workshop 实际结构化模型与原生求解器使用新合成状态', async () => {
  const policy = loadPolicyFile(fileURLToPath(new URL('../r4-small-dm1/linear.json', import.meta.url)));
  const tasks = ['u','v'].flatMap((order,i) => ['inspection','repair','qc'].map((machine,j) => ({
    id:order+'-'+machine, order, machine, duration:j===1&&i===0?null:j===1?3:1,
    after:j===0?[]:[order+'-'+['inspection','repair','qc'][j-1]], workload:i===0?17:29,
    readAvailable:true, provenance:j===1&&i===0?'MISSING':'SIMULATED_KNOWN'
  })));
  const state = { confirmedHypothetical:true, allowEstimates:false, remainingEvidence:2,tolerance:2,readCost:0,estimateCost:1,
    policy:{revision:'r59-dev-synthetic',horizon:12,closed:{}},tasks,history:[],failedReads:[],terminal:false,solved:false,dueSlot:12 };
  const before = globalThis.structuredClone(state);
  const rows=[];
  for (const duration of [2,5]) {
    let actualReads=0, actualSolves=0;
    const result = await forecastWorkflow(state, id=>{assert.equal(id,'u-repair');actualReads++;return duration;},
      (problem,limits)=>{actualSolves++;return solveResourceSchedule(problem,limits);},policy);
    assert.ok(result.runId&&result.scopeId);
    assert.equal(result.effects,0);
    assert.ok(result.modelCalls>=1);
    assert.equal(result.evidenceCalls,actualReads);
    assert.equal(result.solverCalls,actualSolves);
    assert.ok(['COMPLETE','ASK'].includes(result.status));
    assert.deepEqual(state,before);
    rows.push({duration,status:result.status,modelCalls:result.modelCalls,reads:actualReads,solves:actualSolves,makespan:result.makespan??null,trace:result.trace});
  }
  // 保留 ASK 负结果，不强制模型产生有利选择；已知状态的原生路径必须实际求解。
  const known=globalThis.structuredClone(state);
  known.tasks.find(t=>t.id==='u-repair').duration=2;
  const native=await forecastWorkflow(known,()=>{throw Error('known facts must not read');},solveResourceSchedule,policy);
  assert.equal(native.status,'COMPLETE');
  assert.equal(native.modelCalls,0);
  assert.equal(native.solverCalls,1);
  assert.equal(native.effects,0);
  console.log(JSON.stringify({lane:'A01',rows,native:{status:native.status,makespan:native.makespan,solverCalls:native.solverCalls},zeroInputMutation:true}));
});
