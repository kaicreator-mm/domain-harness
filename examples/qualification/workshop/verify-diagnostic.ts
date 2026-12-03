import assert from 'node:assert/strict';
import { CliElement } from '@kaicreator/domain-harness';
import type { ExecutionFlowSnapshot } from '@kaicreator/domain-harness';
import { buildWorkshopDiagnosticManifest, preflightWorkshopEvidence } from './diagnostic-manifest.js';
import { baseline, SolverElement, WorkshopElement, validateSchedule, type Task, type Policy } from './plan.js';

const tasks: readonly Task[] = Object.freeze([
  { id: 'a-inspect', order: 'a', stage: 'inspection', machine: 'inspection', duration: 2, after: [] },
  { id: 'a-repair', order: 'a', stage: 'repair', machine: 'repair', duration: 3, after: ['a-inspect'] },
  { id: 'a-qc', order: 'a', stage: 'qc', machine: 'qc', duration: 1, after: ['a-repair'] },
  { id: 'b-inspect', order: 'b', stage: 'inspection', machine: 'inspection', duration: 1, after: [] },
  { id: 'b-repair', order: 'b', stage: 'repair', machine: 'repair', duration: 2, after: ['b-inspect'] },
  { id: 'b-qc', order: 'b', stage: 'qc', machine: 'qc', duration: 2, after: ['b-repair'] },
].map(task => Object.freeze({ ...task, after: Object.freeze([...task.after]) })));

const exactSolver = [
  "const input = JSON.parse(process.argv[1]);",
  "const pending = [...input.tasks];",
  "const ordered = [];",
  "while (pending.length) {",
  "  const index = pending.findIndex(task => task.after.every(id => ordered.some(previous => previous.id === id)));",
  "  if (index < 0) { console.log(JSON.stringify({ status: 'UNKNOWN', solver: 'fixture-enumeration-v1' })); process.exit(0); }",
  "  ordered.push(pending.splice(index, 1)[0]);",
  "}",
  "const byId = new Map(input.tasks.map(task => [task.id, task]));",
  "const starts = {}; const occupied = new Set(); let best = Infinity; let bestStarts;",
  "function visit(index, makespan) {",
  "  if (makespan >= best) return;",
  "  if (index === ordered.length) { best = makespan; bestStarts = { ...starts }; return; }",
  "  const task = ordered[index];",
  "  const earliest = Math.max(0, ...task.after.map(id => starts[id] + byId.get(id).duration));",
  "  for (let start = earliest; start + task.duration <= input.horizon; start++) {",
  "    let valid = true;",
  "    for (let slot = start; slot < start + task.duration; slot++) { if ((input.closed[task.machine] || []).includes(slot) || occupied.has(task.machine + ':' + slot)) { valid = false; break; } }",
  "    if (!valid) continue;",
  "    for (let slot = start; slot < start + task.duration; slot++) occupied.add(task.machine + ':' + slot);",
  "    starts[task.id] = start; visit(index + 1, Math.max(makespan, start + task.duration)); delete starts[task.id];",
  "    for (let slot = start; slot < start + task.duration; slot++) occupied.delete(task.machine + ':' + slot);",
  "  }",
  "}",
  "visit(0, 0);",
  "console.log(JSON.stringify(Number.isFinite(best) ? { status: 'OPTIMAL', starts: bestStarts, makespan: best, solver: 'fixture-enumeration-v1' } : { status: 'INFEASIBLE', solver: 'fixture-enumeration-v1' }));",
].join('\n');

function oracle(input: readonly Task[], policy: Policy): number | null {
  const pending = [...input];
  const ordered: Task[] = [];
  while (pending.length) {
    const index = pending.findIndex(task => task.after.every(id => ordered.some(previous => previous.id === id)));
    if (index < 0) throw new Error('ORACLE_PRECEDENCE_CYCLE');
    ordered.push(pending.splice(index, 1)[0]!);
  }
  const byId = new Map(input.map(task => [task.id, task]));
  const starts: Record<string, number> = {};
  const occupied = new Set<string>();
  let best = Infinity;
  const visit = (index: number, makespan: number): void => {
    if (makespan >= best) return;
    if (index === ordered.length) { best = makespan; return; }
    const task = ordered[index]!;
    const earliest = Math.max(0, ...task.after.map(id => starts[id]! + byId.get(id)!.duration));
    for (let start = earliest; start + task.duration <= policy.horizon; start++) {
      let valid = true;
      for (let slot = start; slot < start + task.duration; slot++) {
        if ((policy.closed[task.machine] ?? []).includes(slot) || occupied.has(task.machine + ':' + slot)) { valid = false; break; }
      }
      if (!valid) continue;
      for (let slot = start; slot < start + task.duration; slot++) occupied.add(task.machine + ':' + slot);
      starts[task.id] = start;
      visit(index + 1, Math.max(makespan, start + task.duration));
      delete starts[task.id];
      for (let slot = start; slot < start + task.duration; slot++) occupied.delete(task.machine + ':' + slot);
    }
  };
  visit(0, 0);
  return Number.isFinite(best) ? best : null;
}

const solver = new SolverElement(new CliElement(10_000), process.execPath, ['-e', exactSolver]);
const before = solver.calls;
const reorderedTasks = [...tasks].reverse();
let snapshot: ExecutionFlowSnapshot | undefined;
const outcome = await new WorkshopElement(solver, baseline).run(reorderedTasks, {
  maxCalls: 10, maxSteps: 30, maxDepth: 6,
}, { executionFlow: value => { snapshot = value; } });
assert.equal(outcome.status, 'COMPLETE');
if (outcome.status !== 'COMPLETE') throw new Error('WORKSHOP_FIXTURE_SOLVER_FAILED');
assert.ok(snapshot);
assert.notEqual(JSON.stringify(JSON.parse(solver.lastExecution!.inputJSON).tasks),JSON.stringify(reorderedTasks));
const expected = oracle(tasks, baseline);
assert.equal(expected, 7);
assert.equal(outcome.value.makespan, expected);
assert.ok(validateSchedule(tasks, baseline, outcome.value.starts, outcome.value.makespan));

const source = {
  ...(process.env.CI_COMMIT_SHA ? { packagePin: 'git:' + process.env.CI_COMMIT_SHA } : {}),
  tasks: reorderedTasks,
  policy: baseline,
  outcome,
  snapshot: snapshot as ExecutionFlowSnapshot,
  actualInvocation:solver.lastExecution!, solverCalls:solver.calls - before,
  solverRef: 'fixture-enumeration-v1',
  solverResultClass: 'EMPIRICAL_RESULT' as const,
  domainValidationSourceRef: 'verify-diagnostic.ts:oracle+validateSchedule',
  oracleMakespan: expected,
};
const evidence = buildWorkshopDiagnosticManifest(source);
assert.equal(evidence.businessOutcome.planValidation, 'PASSED');
assert.equal(evidence.businessOutcome.solverOutcome, 'OPTIMAL');
assert.equal(evidence.businessOutcome.effectOutcome, 'NOT_APPLICABLE');
assert.equal(evidence.businessOutcome.reservationOutcome, 'NOT_REQUESTED');
assert.equal(evidence.invocations.length, 0);
assert.equal(evidence.contextManifests.length, 0);
assert.equal(evidence.toolExecutions.length, 1);
assert.equal(evidence.toolExecutions[0]?.status, 'OPTIMAL');
assert.equal(evidence.toolExecutions[0]?.resultClass, 'EMPIRICAL_RESULT');
assert.ok(evidence.lineage.some(edge => edge.relation === 'passed_as_input' && edge.status === 'CONFIRMED' && edge.toRef === evidence.toolExecutions[0]?.executionRef));
assert.ok(evidence.evidenceItems.some(item => item.truthClass === 'EMPIRICAL_RESULT'));
assert.ok(evidence.evidenceItems.some(item => item.truthClass === 'DOMAIN_VALIDATION'));
assert.equal(evidence.completeness.status, 'PARTIAL');
const preflight = preflightWorkshopEvidence(evidence,source);
assert.deepEqual(preflight.blockers, []);
assert.equal(preflight.status, 'READY_SCOPED');
assert.equal(preflight.analysisAllowed, true);
assert.ok(preflight.verifiedFacts.includes('model_and_context_fields_explicitly_not_applicable'));
const falselyFormal = {
  ...evidence,
  toolExecutions: evidence.toolExecutions.map(item => ({ ...item, resultClass: 'FORMAL_RESULT' as const })),
  evidenceItems: evidence.evidenceItems.map(item => item.truthClass === 'EMPIRICAL_RESULT'
    ? { ...item, truthClass: 'FORMAL_RESULT' as const }
    : item),
};
assert.ok(preflightWorkshopEvidence(falselyFormal,source).blockers.includes('workshop_solver_result_must_be_empirical'));
assert.ok(preflight.verifiedFacts.includes('solver_input_lineage_confirmed'));
assert.ok(preflight.verifiedFacts.includes('optimal_plan_passed_independent_domain_validation'));
assert.equal(preflightWorkshopEvidence(evidence).analysisAllowed,false);
assert.equal(preflightWorkshopEvidence({...evidence, packagePin:'git:'+'0'.repeat(40)},source).analysisAllowed,false);
assert.equal(preflightWorkshopEvidence({...evidence, toolExecutions:evidence.toolExecutions.map(t=>({...t,inputDigest:'0'.repeat(64)}))},source).analysisAllowed,false);
assert.equal(preflightWorkshopEvidence({...evidence, execution:undefined!},source).analysisAllowed,false);
const missingPin = preflightWorkshopEvidence({ ...evidence, packagePin: '' },source);
assert.equal(missingPin.status, 'INCOMPLETE');
assert.ok(missingPin.blockers.includes('exact_package_pin_missing'));
console.log(JSON.stringify({
  status: 'PASS_WORKSHOP_EVIDENCE_BUNDLE',
  snapshot: evidence.execution.snapshotStatus,
  records: evidence.execution.recordCount,
  solverCalls: solver.calls - before,
  solverOutcome: evidence.businessOutcome.solverOutcome,
  oracleMakespan: expected,
  modelInvocations: evidence.invocations.length,
  contextManifests: evidence.contextManifests.length,
  toolExecutions: evidence.toolExecutions.length,
  completeness: evidence.completeness.status,
}));

const impossible: Policy = { revision: 'shop-closed', horizon: 8, closed: { repair: [0, 1, 2, 3, 4, 5, 6, 7] } };
const infeasibleBefore = solver.calls;
let infeasibleSnapshot: ExecutionFlowSnapshot | undefined;
const infeasible = await new WorkshopElement(solver, impossible).run(tasks, {
  maxCalls: 10, maxSteps: 30, maxDepth: 6,
}, { executionFlow: value => { infeasibleSnapshot = value; } });
assert.equal(infeasible.status, 'REJECT');
if (infeasible.status !== 'REJECT') throw new Error('WORKSHOP_INFEASIBLE_FIXTURE_FAILED');
assert.equal(infeasible.reason.code, 'NO_FEASIBLE_PLAN');
assert.equal(oracle(tasks, impossible), null);
assert.ok(infeasibleSnapshot);
const infeasibleSource = {
  ...(process.env.CI_COMMIT_SHA ? { packagePin: 'git:' + process.env.CI_COMMIT_SHA } : {}),
  tasks,
  policy: impossible,
  outcome: infeasible,
  snapshot: infeasibleSnapshot as ExecutionFlowSnapshot,
  actualInvocation:solver.lastExecution!, solverCalls:solver.calls - infeasibleBefore,
  solverRef: 'fixture-enumeration-v1',
  solverResultClass: 'EMPIRICAL_RESULT' as const,
  domainValidationSourceRef: 'verify-diagnostic.ts:oracle',
  oracleMakespan: null,
};
const infeasibleEvidence = buildWorkshopDiagnosticManifest(infeasibleSource);
assert.equal(infeasibleEvidence.businessOutcome.workflowStatus, 'REJECT');
assert.equal(infeasibleEvidence.businessOutcome.planValidation, 'NOT_APPLICABLE');
assert.equal(infeasibleEvidence.businessOutcome.solverOutcome, 'INFEASIBLE');
assert.equal(infeasibleEvidence.businessOutcome.effectOutcome, 'NOT_APPLICABLE');
assert.equal(infeasibleEvidence.toolExecutions[0]?.status, 'INFEASIBLE');
assert.notEqual(infeasibleEvidence.toolExecutions[0]?.executionRef,evidence.toolExecutions[0]?.executionRef);
assert.ok(infeasibleEvidence.toolExecutions[0]?.resultDigest);
assert.ok(infeasibleEvidence.evidenceItems.some(item => item.truthClass === 'EMPIRICAL_RESULT'));
assert.ok(infeasibleEvidence.evidenceItems.some(item => item.truthClass === 'DOMAIN_VALIDATION'));
const infeasiblePreflight = preflightWorkshopEvidence(infeasibleEvidence,infeasibleSource);
assert.equal(infeasiblePreflight.status, 'READY_SCOPED');
assert.equal(infeasiblePreflight.analysisAllowed, true);
assert.ok(infeasiblePreflight.verifiedFacts.includes('infeasible_result_preserved_without_fabricating_a_plan'));
console.log(JSON.stringify({
  status: 'PASS_WORKSHOP_INFEASIBLE_EVIDENCE',
  solverOutcome: infeasibleEvidence.businessOutcome.solverOutcome,
  oracleMakespan: null,
  planValidation: infeasibleEvidence.businessOutcome.planValidation,
  resultDigestPresent: Boolean(infeasibleEvidence.toolExecutions[0]?.resultDigest),
}));
