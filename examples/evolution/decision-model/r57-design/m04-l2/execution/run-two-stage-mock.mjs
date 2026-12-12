// End-to-end M04-L2 two-stage chain under the mock backend only.
// Reuses the frozen 64-scenario dev panel and 96-record source verbatim.
// No model inference, no training, no dispatch, no sealed evaluation access.
// Prints one receipt JSON to stdout; commit it as evidence.
import { readFileSync, writeFileSync } from 'node:fs';
import assert from 'node:assert/strict';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createModelBackend } from './model-backend.mjs';
import { buildReportStore, destroyReportStore, openReportSelector, fileSha256 } from './report-store.mjs';
import { runTwoStage } from './two-stage.mjs';
import { loadGate, classifyScenarios, evaluate, buildReceipt } from './evaluate.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const M04 = join(HERE, '..');
const read = n => JSON.parse(readFileSync(join(M04, n), 'utf-8'));

export function runMockEndToEnd({ records, scenarios, gate }) {
  const devPinsBefore = Object.fromEntries(['development-source.py', 'dev-input.json', 'dev-source.json', 'dev-reference.json']
    .map(n => [n, fileSha256(join(M04, n))]));
  const store = buildReportStore(records);
  const selector = openReportSelector(store);
  const backend = createModelBackend({ kind: 'mock' });
  let run, evaluation;
  try {
    run = runTwoStage({ scenarios, backend, selector });
    const shapes = classifyScenarios(scenarios, read('dev-reference.json'));
    evaluation = evaluate({ outcomes: run.outcomes, shapes, gate, guardViolations: run.guardViolations });
  } finally {
    selector.close();
    const frozenIntact = Object.fromEntries(['development-source.py', 'dev-input.json', 'dev-source.json', 'dev-reference.json']
      .map(n => [n, fileSha256(join(M04, n)) === devPinsBefore[n]]));
    destroyReportStore(store);
    assert.ok(Object.values(frozenIntact).every(Boolean), 'frozen dev files must be untouched');
  }
  return buildReceipt({
    backendKind: 'mock',
    run,
    evaluation,
    storeStats: { calls: selector.stats.calls },
  });
}

const invokedDirectly = process.argv[1] !== undefined &&
  import.meta.url === (await import('node:url')).pathToFileURL(process.argv[1]).href;
if (invokedDirectly) {
  const records = read('dev-source.json');
  const scenarios = read('dev-input.json');
  const receipt = runMockEndToEnd({ records, scenarios, gate: loadGate() });
  const out = join(HERE, 'mock-e2e-receipt.json');
  writeFileSync(out, JSON.stringify(receipt, null, 1) + '\n');
  console.log(JSON.stringify({
    receipt: out,
    status: receipt.status,
    scenarios: receipt.scenarios,
    toolCalls: receipt.toolCalls,
    overallGate: receipt.overallGate,
    metrics: receipt.metrics,
  }, null, 1));
}
