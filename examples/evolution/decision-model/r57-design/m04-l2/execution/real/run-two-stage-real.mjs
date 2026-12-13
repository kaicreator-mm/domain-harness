// Live M04-L2 two-stage execution behind the owner-admitted pinned-bundle
// backend. The frozen sync runner (../two-stage.mjs) is untouched; this module
// mirrors its exact per-scenario semantics with awaits (route -> one
// parameterized read-only tool call -> decision from the actual returned report
// only) and pins the equivalence with a parity test over the frozen scenarios
// using the mock backend (real-backend.test.mjs). Receipts carry honest labels;
// a passing gate is NOT a qualification claim.
// Usage:
//   node run-two-stage-real.mjs --arm typed-head --scorer http://127.0.0.1:PORT
//        --out receipt-typed-head.json
import assert from 'node:assert/strict';
import { writeFileSync, readFileSync } from 'node:fs';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createModelBackend, OWNER_RECEIPT_SHA256, validateRoute, validateTypes, validateDecision } from '../model-backend.mjs';
import { buildReportStore, destroyReportStore, openReportSelector } from '../report-store.mjs';
import { loadGate, classifyScenarios, evaluate } from '../evaluate.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const M04 = join(HERE, '..', '..'); // m04-l2: frozen dev inputs, references, scope proposal
const ASSETS = {
  'typed-head': { typed: '1c2ed325e21fb60ea923333cc1de05da758436619f58a6b4b7f97a9da092f4ba', margin: 0 },
  'typed-lora': { typed: 'e7c3b2c995dd3dac38a8d2f4c48e7017fa5fcb016ab36410159d1ebf21905907', margin: 0 },
};
const EVIDENCE = { sha256: '4bf2e7410c2a07c36f9ffe0e32d52095240b979d9826e015b99de1e61cd7813e', margin: 2 };

function parseArgs(argv) {
  const get = name => {
    const i = argv.indexOf(name);
    assert.ok(i >= 0 && argv[i + 1], `missing ${name} argument`);
    return argv[i + 1];
  };
  const arm = get('--arm');
  assert.ok(arm in ASSETS, `--arm must be one of ${Object.keys(ASSETS)}`);
  const scorer = get('--scorer');
  assert.match(scorer, /^http:\/\/127\.0\.0\.1:\d+$/, '--scorer must be a loopback http endpoint');
  const out = get('--out');
  return { arm, scorer, out: resolve(out) };
}

// Async mirror of the frozen runTwoStage: identical outcome shape, guard
// semantics and stage boundary; the only difference is awaiting the backend.
export async function runTwoStageAsync({ scenarios, backend, selector }) {
  assert.ok(Array.isArray(scenarios) && scenarios.length > 0, 'scenarios required');
  const outcomes = [];
  let guardViolations = 0;
  for (const scenario of scenarios) {
    const types = validateTypes(scenario.availableTypes);
    let route;
    try {
      route = validateRoute(await backend.route({ request: scenario.request, availableTypes: types }), types);
    } catch (error) {
      guardViolations += 1;
      outcomes.push({ family: scenario.family, valid: false, violation: String(error.message) });
      continue;
    }
    const asked = route.action === 'ask';
    let tool = { called: false, found: null };
    let decision = null;
    let consumedResult = false;
    if (!asked) {
      const result = selector.selectReport({ record: scenario.recordKey, type: route.type });
      tool = { called: true, found: result.found };
      decision = validateDecision((await backend.decide({ found: result.found, report: result.report })).decision);
      consumedResult = true;
    } else {
      decision = 2;
    }
    outcomes.push({
      family: scenario.family,
      valid: true,
      route: asked ? { action: 'ask', reason: route.reason } : { action: 'select', type: route.type },
      tool,
      decision,
      consumedResult,
    });
  }
  return { outcomes, guardViolations };
}

export async function runRealArm({ arm, scorerUrl, scenarios, references, records }) {
  const gate = loadGate();
  const backend = createModelBackend({ kind: 'pinned-bundle', scorerUrl });
  const switched = await backend.selectTypedAsset(arm === 'typed-head' ? 'typed-head' : 'typed-lora');
  const store = buildReportStore(records);
  const selector = openReportSelector(store);
  let run, evaluation, shapes, receipt, scorerStats = null;
  const startedAt = new Date().toISOString();
  try {
    run = await runTwoStageAsync({ scenarios, backend, selector });
    shapes = classifyScenarios(scenarios, references);
    evaluation = evaluate({ outcomes: run.outcomes, shapes, gate, guardViolations: run.guardViolations });
    try { scorerStats = await backend.getStats(); }
    catch (error) { scorerStats = { status: 'MEASUREMENT_FETCH_FAILED', error: String(error.message || error) }; }
  } finally {
    const storeStats = { ...selector.stats };
    selector.close();
    destroyReportStore(store);
    receipt = {
      schema: 'dh-r57-m04-l2-two-stage-eval/v1',
      status: 'REAL_PINNED_BUNDLE_EXECUTION_RESEARCH_ONLY',
      backendKind: `pinned-bundle-fp16:${arm}`,
      mock: false,
      authority: 'RESEARCH_ONLY_OWNER_ADMITTED_SINGLE_OPERATION',
      arm,
      calibratedMargins: { typed: ASSETS[arm].margin, evidence: EVIDENCE.margin },
      assets: { typed: ASSETS[arm].typed, evidence: EVIDENCE.sha256 },
      admissionReceiptSha256: OWNER_RECEIPT_SHA256,
      scorerEndpointKind: 'loopback-model-scorer-v100-host',
      startedAt,
      scenarios: run === undefined ? null : run.outcomes.length,
      guardViolations: run === undefined ? null : run.guardViolations,
      toolCalls: storeStats.calls,
      metrics: evaluation === undefined ? null : evaluation.metrics,
      gate: evaluation === undefined ? null : evaluation.gateRows,
      overallGate: evaluation === undefined ? null : evaluation.overallGate,
      // A passing gate is a research result on the frozen dev panel; it is not
      // production qualification, adoption, or a release claim.
      qualificationClaim: false,
      dispatch: false,
      productionAuthorized: false,
      comparatorArm: { kind: 'train-only CPU lexical control', status: 'NOT_RUN', reason: 'comparator-only arm; does not affect the frozen gate evaluation of the model arms' },
      resources: {
        measuredByScorer: switched,
        backend: backend.scorerMeasurements(),
        store: storeStats,
        scorerStats,
      },
    };
  }
  return receipt;
}

export async function main(argv) {
  const { arm, scorer, out } = parseArgs(argv);
  const read = n => JSON.parse(readFileSync(join(M04, n), 'utf-8'));
  const scenarios = read('dev-input.json');
  const references = read('dev-reference.json');
  const records = read('dev-source.json');
  const receipt = await runRealArm({ arm, scorerUrl: scorer, scenarios, references, records });
  writeFileSync(out, JSON.stringify(receipt, null, 1));
  console.log(JSON.stringify({
    arm, overallGate: receipt.overallGate, metrics: receipt.metrics, toolCalls: receipt.toolCalls,
    resources: receipt.resources, out,
  }, null, 1));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main(process.argv.slice(2)).catch(error => { console.error(String(error && error.stack || error)); process.exit(1); });
}
