// Local tests for the owner-admitted real pinned-bundle path. No GPU and no
// model weights here: the factory admission identity, the async runner's
// equivalence with the frozen sync runner (mock backend over the frozen
// scenarios), and the live loop against an in-process fixture scorer are
// verified locally. Fixture responses are REPLAY_FIXTURE data, never model
// quality evidence.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { createServer } from 'node:http';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createModelBackend, ModelBackendError, OWNER_RECEIPT_SHA256 } from '../model-backend.mjs';
import { runTwoStage } from '../two-stage.mjs';
import { buildReportStore, destroyReportStore, openReportSelector, fileSha256 } from '../report-store.mjs';
import { loadGate, classifyScenarios, evaluate } from '../evaluate.mjs';
import { runTwoStageAsync, runRealArm } from './run-two-stage-real.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const M04 = join(HERE, '..', '..'); // m04-l2 frozen data dir
const read = n => JSON.parse(readFileSync(join(M04, n), 'utf-8'));
const scenarios = read('dev-input.json');
const references = read('dev-reference.json');
const records = read('dev-source.json');

function withStore(fn) {
  const store = buildReportStore(records);
  const selector = openReportSelector(store);
  return Promise.resolve(fn({ store, selector })).finally(() => { selector.close(); destroyReportStore(store); });
}

function fixtureServer(handler) {
  const server = createServer((req, res) => {
    let body = '';
    req.on('data', c => { body += c; });
    req.on('end', () => handler(req, res, body ? JSON.parse(body) : {}));
  });
  return new Promise(resolve => server.listen(0, '127.0.0.1', () => resolve(server)));
}
const close = server => new Promise(resolve => server.close(resolve));

test('factory admits pinned-bundle only on intact receipt identity plus loopback endpoint', () => {
  assert.throws(() => createModelBackend({ kind: 'pinned-bundle' }), ModelBackendError);
  let err;
  try { createModelBackend({ kind: 'pinned-bundle' }); } catch (e) { err = e; }
  assert.match(err.message, /must not be retried or bypassed/);
  assert.match(err.message, /16-dimension/);
  assert.match(err.message, /loopback scorer endpoint/);
  // Caller-supplied receipt objects are never consulted; admission identity is
  // the on-disk receipt file pinned by OWNER_RECEIPT_SHA256.
  const backend = createModelBackend({ kind: 'pinned-bundle', admissionReceipt: { claims: 'self-asserted' }, scorerUrl: 'http://127.0.0.1:1' });
  assert.equal(backend.kind, 'pinned-bundle');
  assert.deepEqual(backend.stats, { routeCalls: 0, decideCalls: 0, buildLoadUnloadAttempts: 0, adapterValueSwitches: 0 });
  assert.throws(() => createModelBackend({ kind: 'pinned-bundle', scorerUrl: 'http://10.0.0.5:9' }), /loopback/);
  assert.ok(/^[0-9a-f]{64}$/.test(OWNER_RECEIPT_SHA256));
});

test('async runner is outcome-identical to the frozen sync runner (mock backend, frozen scenarios)', () => {
  return withStore(({ selector }) => {
    const backend = createModelBackend({ kind: 'mock' });
    const sync = runTwoStage({ scenarios, backend, selector });
    return withStore(async ({ selector: selector2 }) => {
      const async_ = await runTwoStageAsync({ scenarios, backend: createModelBackend({ kind: 'mock' }), selector: selector2 });
      assert.deepEqual(async_.outcomes, sync.outcomes);
      assert.equal(async_.guardViolations, sync.guardViolations);
      assert.equal(selector2.stats.calls, selector.stats.calls, 'identical tool-call trace');
    });
  });
});

test('live loop over frozen store against fixture scorer: honest real receipt, unchanged pins', async () => {
  const pinsBefore = Object.fromEntries(Object.entries(read('scope-proposal.json').dev.pins).map(([n, h]) => [n, h]));
  const server = await fixtureServer((req, res, body) => {
    const reply = obj => { res.writeHead(200, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj)); };
    if (req.url === '/use-typed') reply({ switched: true, buildLoadUnloadAttempts: 2, adapterValueSwitches: 0 });
    else if (req.url === '/route') { assert.ok(typeof body.text === 'string' && body.text); reply({ goal: 3, margin: 0 }); }
    else if (req.url === '/decide') { assert.ok(typeof body.text === 'string' && body.text); reply({ decision: 0, margin: 2 }); }
    else { res.writeHead(404); res.end('{}'); }
  });
  try {
    const receipt = await runRealArm({
      arm: 'typed-head', scorerUrl: `http://127.0.0.1:${server.address().port}`,
      scenarios, references, records,
    });
    assert.equal(receipt.status, 'REAL_PINNED_BUNDLE_EXECUTION_RESEARCH_ONLY');
    assert.equal(receipt.mock, false);
    assert.equal(receipt.backendKind, 'pinned-bundle-fp16:typed-head');
    assert.equal(receipt.admissionReceiptSha256, OWNER_RECEIPT_SHA256);
    assert.equal(receipt.dispatch, false);
    assert.equal(receipt.productionAuthorized, false);
    assert.equal(receipt.qualificationClaim, false);
    assert.equal(receipt.scenarios, 64);
    assert.equal(receipt.metrics.actualResultConsumption, true, 'fixture routes type 3: store always has kind-3 reports');
    assert.equal(receipt.resources.backend.routeCalls, 64);
    // Fixture goal 3 is only bindable in scenarios declaring type 3; the rest
    // ask (ABSENT) and must not touch the tool. Of the selecting scenarios,
    // only those with a (recordKey, 3) record get a scorer decide call; the
    // others find no actual report and decide 2 locally without a POST.
    const declarable = scenarios.filter(s => s.availableTypes.includes(3)).length;
    const findable = scenarios.filter(s => s.availableTypes.includes(3)
      && records.some(r => r.recordKey === s.recordKey && r.kind === 3)).length;
    assert.equal(receipt.resources.backend.decideCalls, findable);
    assert.equal(receipt.resources.store.calls, declarable);
    assert.equal(receipt.toolCalls, declarable);
    assert.equal(receipt.comparatorArm.status, 'NOT_RUN');
    for (const [name, sha] of Object.entries(pinsBefore)) {
      assert.equal(fileSha256(join(M04, name)), sha, `${name} byte-identical after live loop`);
    }
  } finally { await close(server); }
});

test('scorer faults surface as guard violations, not silent failures', async () => {
  const server = await fixtureServer((req, res) => { res.writeHead(500); res.end('{"error":"fixture fault"}'); });
  try {
    const backend = createModelBackend({ kind: 'pinned-bundle', scorerUrl: `http://127.0.0.1:${server.address().port}` });
    await withStore(async ({ selector }) => {
      const run = await runTwoStageAsync({ scenarios: [scenarios[0]], backend, selector });
      assert.equal(run.guardViolations, 1);
      assert.equal(run.outcomes[0].valid, false);
      assert.match(run.outcomes[0].violation, /SCORER_ERROR/);
      assert.equal(selector.stats.calls, 0, 'faulted route must not reach the tool');
    });
  } finally { await close(server); }
});

test('gate classification and frozen shapes still bind the real receipt path', () => {
  const gate = loadGate();
  const shapes = classifyScenarios(scenarios, references);
  assert.equal(shapes.filter(s => s.shape === 'known').length, 48);
  const evaluation = evaluate({
    outcomes: scenarios.map(s => ({ family: s.family, valid: true, route: { action: 'ask', reason: 'UNRESOLVED' }, tool: { called: false, found: null }, decision: 2, consumedResult: false })),
    shapes, gate, guardViolations: 0,
  });
  assert.equal(evaluation.metrics.actualResultConsumption, false, 'all-ask trace is not actual consumption');
  assert.equal(evaluation.overallGate, false, 'all-ask cannot pass the frozen gate');
});
