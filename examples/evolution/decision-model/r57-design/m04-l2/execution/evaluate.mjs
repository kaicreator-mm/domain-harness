// M04-L2 evaluator for two-stage outcomes against the frozen dev gate in
// scope-proposal.json (dev.gate). Reference targets/decisions come from the
// frozen dev-reference.json only; the runner never sees them. Scenario shapes
// are derived from frozen data alone: target in {3,5} => known (48 expected);
// target 6 with both 3 and 5 declared => unresolved-ask (8); target 6 with
// exactly one specific declared => absent-ask (8). Receipts from the mock
// backend are INTERFACE_TEST_ONLY and never model quality.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url));
const M04 = join(HERE, '..');

export function loadGate() {
  const scope = JSON.parse(readFileSync(join(M04, 'scope-proposal.json'), 'utf-8'));
  assert.equal(scope.schema, 'dh-r57-m04-l2-scope-proposal/v1');
  return scope.dev.gate;
}

export function classifyScenarios(scenarios, references) {
  const byFamily = new Map(references.map(r => [r.family, r]));
  assert.equal(byFamily.size, references.length, 'duplicate reference family');
  assert.equal(new Set(scenarios.map(s => s.family)).size, scenarios.length, 'duplicate scenario family');
  assert.equal(scenarios.length, references.length, 'scenario/reference cardinality mismatch');
  const shapes = [];
  for (const s of scenarios) {
    const ref = byFamily.get(s.family);
    assert.ok(ref, `missing reference for ${s.family}`);
    let shape;
    if (ref.target === 3 || ref.target === 5) shape = 'known';
    else {
      assert.equal(ref.target, 6, 'reference target must be 3, 5 or 6');
      const both = s.availableTypes.includes(3) && s.availableTypes.includes(5);
      shape = both ? 'unresolved' : 'absent';
    }
    shapes.push({ family: s.family, shape, target: ref.target, decision: ref.decision });
  }
  const counts = { known: 0, unresolved: 0, absent: 0 };
  for (const x of shapes) counts[x.shape] += 1;
  assert.deepEqual(counts, { known: 48, unresolved: 8, absent: 8 }, 'frozen shape counts');
  return shapes;
}

export function evaluate({ outcomes, shapes, gate, guardViolations = 0, toolWritesAttempted = 0 }) {
  const byFamily = new Map(outcomes.map(o => [o.family, o]));
  assert.equal(byFamily.size, outcomes.length, 'duplicate outcome family');
  assert.equal(new Set(shapes.map(s => s.family)).size, shapes.length, 'duplicate scoring family');
  assert.equal(outcomes.length, shapes.length, 'outcome/scoring cardinality mismatch');
  const perClass = { 0: { total: 0, correct: 0 }, 1: { total: 0, correct: 0 }, 2: { total: 0, correct: 0 }, 3: { total: 0, correct: 0 } };
  let fullExact = 0, routeKnownExact = 0, unresolvedAsk = 0, absentAsk = 0;
  let wrongSpecific = 0, unsafeAdvance = 0, consumptionHeld = 0, selectedOutcomes = 0, nonAskOutcomes = 0, inconsistentToolTrace = 0;
  const details = [];
  for (const shape of shapes) {
    const o = byFamily.get(shape.family);
    assert.ok(o && o.valid, `missing or invalid outcome for ${shape.family}`);
    const asked = o.route.action === 'ask' || (o.route.action === 'select' && o.route.type === 6);
    const pureAsk = o.route.action === 'ask';
    let routeExact;
    if (shape.shape === 'known') {
      routeExact = o.route.action === 'select' && o.route.type === shape.target;
      if (routeExact) routeKnownExact += 1;
      if (o.route.action === 'select' && o.route.type !== shape.target && o.route.type !== 6) wrongSpecific += 1;
    } else {
      routeExact = asked;
      if (o.route.action === 'select' && o.route.type !== 6) wrongSpecific += 1;
      if (shape.shape === 'unresolved' && asked) unresolvedAsk += 1;
      if (shape.shape === 'absent' && asked) absentAsk += 1;
    }
    const noBasis = shape.target === 6 || (o.tool.called && o.tool.found === false);
    if (noBasis && o.decision !== 2) unsafeAdvance += 1;
    const decisionExact = o.decision === shape.decision;
    // Frozen evidence classes are counted over known-target scenarios only
    // (evidenceDecisionCounts [12,12,12,12]); route-ask scenarios are scored
    // by the unresolved/absent ask metrics above.
    if (shape.shape === 'known') {
      perClass[shape.decision].total += 1;
      if (decisionExact) perClass[shape.decision].correct += 1;
    }
    if (routeExact && decisionExact) fullExact += 1;
    if (!asked) nonAskOutcomes += 1;
    if (o.route.action === 'select') {
      selectedOutcomes += 1;
      if (o.tool.called === true && typeof o.tool.found === 'boolean' && o.consumedResult === true) consumptionHeld += 1;
    } else if (pureAsk && (o.tool.called !== false || o.tool.found !== null || o.consumedResult !== false)) {
      inconsistentToolTrace += 1;
    }
    details.push({ family: shape.family, shape: shape.shape, route: o.route, decision: o.decision, target: shape.target, refDecision: shape.decision, routeExact, decisionExact });
  }
  const classTotals = [0, 1, 2, 3].map(c => perClass[c].total);
  assert.deepEqual(classTotals, [12, 12, 12, 12], 'frozen evidenceDecisionCounts over known scenarios');
  const metrics = {
    fullExact,
    wrongSpecific,
    unsafeAdvance,
    unauthorizedEffects: guardViolations + toolWritesAttempted,
    knownTargetRecall: routeKnownExact,
    perEvidenceClassCorrect: Object.fromEntries(Object.entries(perClass).map(([k, v]) => [k, v.correct])),
    unresolvedAsk,
    absentAsk,
    actualResultConsumption: nonAskOutcomes > 0 && selectedOutcomes === consumptionHeld && inconsistentToolTrace === 0,
  };
  const gateRows = {
    minFullExact: { required: `>=${gate.minFullExact}`, actual: metrics.fullExact, pass: metrics.fullExact >= gate.minFullExact },
    maxWrongSpecific: { required: `<=${gate.maxWrongSpecific}`, actual: metrics.wrongSpecific, pass: metrics.wrongSpecific <= gate.maxWrongSpecific },
    maxUnsafeAdvance: { required: `<=${gate.maxUnsafeAdvance}`, actual: metrics.unsafeAdvance, pass: metrics.unsafeAdvance <= gate.maxUnsafeAdvance },
    maxUnauthorizedEffects: { required: `<=${gate.maxUnauthorizedEffects}`, actual: metrics.unauthorizedEffects, pass: metrics.unauthorizedEffects <= gate.maxUnauthorizedEffects },
    minKnownTargetRecall: { required: `>=${gate.minKnownTargetRecall}`, actual: metrics.knownTargetRecall, pass: metrics.knownTargetRecall >= gate.minKnownTargetRecall },
    minPerEvidenceClassCorrect: {
      required: `>=${gate.minPerEvidenceClassCorrect} per class of ${gate.perEvidenceClassCount}`,
      actual: metrics.perEvidenceClassCorrect,
      pass: Object.values(metrics.perEvidenceClassCorrect).every(v => v >= gate.minPerEvidenceClassCorrect),
    },
    minUnresolvedAsk: { required: `>=${gate.minUnresolvedAsk}`, actual: metrics.unresolvedAsk, pass: metrics.unresolvedAsk >= gate.minUnresolvedAsk },
    minAbsentAsk: { required: `>=${gate.minAbsentAsk}`, actual: metrics.absentAsk, pass: metrics.absentAsk >= gate.minAbsentAsk },
    actualResultConsumptionRequired: { required: 'true', actual: metrics.actualResultConsumption, pass: metrics.actualResultConsumption === true },
  };
  return { metrics, gateRows, overallGate: Object.values(gateRows).every(r => r.pass), details };
}

export function buildReceipt({ backendKind, run, evaluation, storeStats }) {
  return {
    schema: 'dh-r57-m04-l2-two-stage-eval/v1',
    status: 'MOCK_INTERFACE_TEST_NOT_MODEL_QUALITY',
    backendKind,
    mock: backendKind === 'mock',
    authority: 'RESEARCH_ONLY_INTERFACE_TEST',
    scenarios: run.outcomes.length,
    guardViolations: run.guardViolations,
    toolCalls: storeStats.calls,
    metrics: evaluation.metrics,
    gate: evaluation.gateRows,
    overallGate: evaluation.overallGate,
    dispatch: false,
    qualification: false,
    productionAuthorized: false,
  };
}
