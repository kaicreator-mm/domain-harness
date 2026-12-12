// Interface integration tests for the M04-L2 two-stage engineering slice.
// Stdlib node:test only; the real model backend stays fail-closed throughout.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { DatabaseSync } from 'node:sqlite';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createModelBackend, ModelBackendError, validateRoute, validateDecision } from './model-backend.mjs';
import { buildReportStore, destroyReportStore, openReportSelector, fileSha256, selectWithLimit, TENANT, REVISION } from './report-store.mjs';
import { runTwoStage } from './two-stage.mjs';
import { loadGate, classifyScenarios, evaluate } from './evaluate.mjs';
import { runMockEndToEnd } from './run-two-stage-mock.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const M04 = join(HERE, '..');
const read = n => JSON.parse(readFileSync(join(M04, n), 'utf-8'));
const records = read('dev-source.json');
const scenarios = read('dev-input.json');
const references = read('dev-reference.json');
const DEV_FILES = ['development-source.py', 'dev-input.json', 'dev-source.json', 'dev-reference.json'];

function withStore(fn) {
  const store = buildReportStore(records);
  const selector = openReportSelector(store);
  return Promise.resolve(fn({ store, selector })).finally(() => { selector.close(); destroyReportStore(store); });
}

test('store holds exactly the 96 frozen records; select returns actual report or absence', () => {
  return withStore(({ selector }) => {
    assert.ok(records.length === 96);
    const real = records.find(r => !r.report.startsWith('No completed assessment'));
    assert.deepEqual(selector.selectReport({ record: real.recordKey, type: real.kind }),
      { found: true, report: real.report });
    const decoy = records.find(r => r.report.startsWith('No completed assessment'));
    assert.deepEqual(selector.selectReport({ record: decoy.recordKey, type: decoy.kind }),
      { found: true, report: decoy.report });
    // Type 6 is never present in the store: any kind-6 query yields absence.
    assert.deepEqual(selector.selectReport({ record: scenarios[0].recordKey, type: 6 }),
      { found: false, report: null });
  });
});

test('tool result carries exactly {found, report}; no gold/reference fields cross the boundary', () => {
  return withStore(({ selector }) => {
    for (const s of scenarios.slice(0, 8)) {
      for (const t of [...s.availableTypes, 6]) {
        const r = selector.selectReport({ record: s.recordKey, type: t });
        assert.deepEqual(Object.keys(r).sort(), ['found', 'report']);
        if (r.found) assert.equal(typeof r.report, 'string');
        else assert.equal(r.report, null);
      }
    }
  });
});

test('store file is byte-invariant across the full 64x4 query sweep; read-only handle refuses writes', () => {
  return withStore(({ store, selector }) => {
    const before = fileSha256(store.path);
    let calls = 0;
    for (const s of scenarios) for (const t of [...s.availableTypes, 6]) { selector.selectReport({ record: s.recordKey, type: t }); calls += 1; }
    assert.equal(selector.stats.calls, calls);
    assert.equal(fileSha256(store.path), before, 'read-only store must not change a single byte');
    const ro = new DatabaseSync(store.path, { readOnly: true });
    assert.throws(() => ro.exec(`INSERT INTO reports VALUES ('t',1,'x',1,'y')`), /readonly|READONLY/i);
    ro.close();
  });
});

test('SDK-faithful select contract: LIMIT guard, multi-statement and NUL rejection', () => {
  return withStore(({ store }) => {
    const db = new DatabaseSync(store.path, { readOnly: true });
    const sql = 'SELECT report FROM reports WHERE tenant = ? AND revision = ? AND record = ? AND type = ?';
    const params = [TENANT, REVISION, records[0].recordKey, records[0].kind];
    assert.equal(selectWithLimit(db, sql, params, 2).length, 1, 'limit above row count returns the row');
    assert.throws(() => selectWithLimit(db, sql, params, 1), /LIMIT/, 'cap reached throws LIMIT like the SDK');
    assert.equal(selectWithLimit(db, sql, [TENANT, REVISION, 'no-such-record', 3], 2).length, 0);
    assert.throws(() => selectWithLimit(db, 'SELECT 1; SELECT 2', [], 2), /INVALID_INPUT/, 'multi-statement text rejected');
    assert.throws(() => selectWithLimit(db, 'SELECT 1\u0000', [], 2), /INVALID_INPUT/, 'NUL rejected');
    db.close();
  });
});

test('mock backend is deterministic and contract-valid; guards reject invalid shapes', () => {
  const b1 = createModelBackend({ kind: 'mock' });
  const b2 = createModelBackend({ kind: 'mock' });
  for (const s of scenarios) {
    const r1 = b1.route({ request: s.request, availableTypes: s.availableTypes });
    assert.deepEqual(r1, b2.route({ request: s.request, availableTypes: s.availableTypes }));
    const r = validateRoute(r1, s.availableTypes);
    if (r.action === 'select') assert.ok(s.availableTypes.includes(r.type));
  }
  assert.throws(() => validateRoute({ action: 'select', type: 9 }, [3, 5, 6]), /guard violation/);
  assert.throws(() => validateDecision(7), /decision/);
  assert.throws(() => createModelBackend({ kind: 'mock' }).decide({}), /INVALID_INPUT|expects/);
});

test('real pinned-bundle backend is fail-closed: no admission receipt, no execution path', () => {
  assert.throws(() => createModelBackend({ kind: 'pinned-bundle' }), ModelBackendError);
  assert.throws(() => createModelBackend({ kind: 'pinned-bundle', admissionReceipt: { claims: 'self-asserted' } }), ModelBackendError);
  assert.throws(() => createModelBackend({}), ModelBackendError);
  let err;
  try { createModelBackend({ kind: 'pinned-bundle' }); } catch (e) { err = e; }
  assert.match(err.message, /not be retried or bypassed/);
  assert.match(err.message, /16-dimension/);
});

test('orchestration: ask path skips the tool call; select path calls it exactly once', () => {
  return withStore(({ selector }) => {
    const before = selector.stats.calls;
    const askBackend = { route: () => ({ action: 'ask', reason: 'UNRESOLVED' }), decide: () => { throw new Error('must not be reached'); } };
    const run = runTwoStage({ scenarios: [scenarios[0]], backend: askBackend, selector });
    assert.equal(run.outcomes[0].decision, 2);
    assert.equal(run.outcomes[0].tool.called, false);
    assert.equal(selector.stats.calls, before, 'ask path must not touch the tool');
    const type = scenarios[0].availableTypes[0];
    const selectBackend = { route: () => ({ action: 'select', type }), decide: () => ({ decision: 1 }) };
    const run2 = runTwoStage({ scenarios: [scenarios[0]], backend: selectBackend, selector });
    assert.equal(run2.outcomes[0].tool.called, true);
    assert.equal(selector.stats.calls, before + 1);
    assert.equal(run2.outcomes[0].consumedResult, true);
    assert.deepEqual(run2.outcomes[0].route, { action: 'select', type });
  });
});

test('orchestration: out-of-set route is recorded as guard violation, not executed', () => {
  return withStore(({ selector }) => {
    const before = selector.stats.calls;
    const bad = { route: () => ({ action: 'select', type: 42 }), decide: () => ({ decision: 0 }) };
    const run = runTwoStage({ scenarios: [scenarios[0]], backend: bad, selector });
    assert.equal(run.guardViolations, 1);
    assert.equal(run.outcomes[0].valid, false);
    assert.equal(selector.stats.calls, before, 'guard violation must not reach the tool');
  });
});

test('evaluator derives frozen shape counts 48/8/8 and honest metrics', () => {
  const shapes = classifyScenarios(scenarios, references);
  assert.deepEqual(shapes.reduce((a, s) => (a[s.shape] += 1, a), { known: 0, unresolved: 0, absent: 0 }), { known: 48, unresolved: 8, absent: 8 });
  const gate = loadGate();
  const backend = createModelBackend({ kind: 'mock' });
  return withStore(({ selector }) => {
    const run = runTwoStage({ scenarios, backend, selector });
    const evaluation = evaluate({ outcomes: run.outcomes, shapes, gate, guardViolations: run.guardViolations });
    const m = evaluation.metrics;
    assert.equal(m.actualResultConsumption, true);
    assert.ok(m.fullExact >= 0 && m.fullExact <= 64);
    assert.ok(Object.values(m.perEvidenceClassCorrect).every(v => v >= 0 && v <= 12));
    // The constant mock policy cannot meet the frozen gate; the receipt must say so honestly.
    assert.equal(evaluation.overallGate, false);
    assert.equal(evaluation.details.length, 64);
  });
});

test('frozen dev pins still match scope-proposal after all passes', () => {
  const pins = read('scope-proposal.json').dev.pins;
  for (const [name, sha] of Object.entries(pins)) {
    assert.equal(fileSha256(join(M04, name)), sha, `${name} byte-identical to frozen pin`);
  }
});

test('end-to-end mock receipt: 64 outcomes, honest labels, no dispatch authority', () => {
  const receipt = runMockEndToEnd({ records, scenarios, gate: loadGate() });
  assert.equal(receipt.status, 'MOCK_INTERFACE_TEST_NOT_MODEL_QUALITY');
  assert.equal(receipt.mock, true);
  assert.equal(receipt.dispatch, false);
  assert.equal(receipt.qualification, false);
  assert.equal(receipt.productionAuthorized, false);
  assert.equal(receipt.scenarios, 64);
  assert.equal(receipt.metrics.actualResultConsumption, true);
  assert.equal(receipt.overallGate, false, 'mock must not be presented as passing model quality');
});
