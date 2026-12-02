import assert from 'node:assert/strict';
import { CliElement } from '@kaicreator/domain-harness';
import type { ExecutionFlowSnapshot } from '@kaicreator/domain-harness';
import { buildWorkshopDiagnosticManifest } from './diagnostic-manifest.js';
import { baseline, SolverElement, WorkshopElement, validateSchedule, type Task } from './plan.js';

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

function oracle(input: readonly Task[]): number | null {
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
    for (let start = earliest; start + task.duration <= baseline.horizon; start++) {
      let valid = true;
      for (let slot = start; slot < start + task.duration; slot++) {
        if (occupied.has(task.machine + ':' + slot)) { valid = false; break; }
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
let snapshot: ExecutionFlowSnapshot | undefined;
const outcome = await new WorkshopElement(solver, baseline).run(tasks, {
  maxCalls: 4, maxSteps: 8, maxDepth: 2,
}, { executionFlow: value => { snapshot = value; } });
assert.equal(outcome.status, 'COMPLETE');
if (outcome.status !== 'COMPLETE') throw new Error('WORKSHOP_FIXTURE_SOLVER_FAILED');
assert.ok(snapshot);
const expected = oracle(tasks);
assert.equal(expected, 7);
assert.equal(outcome.value.makespan, expected);
assert.ok(validateSchedule(tasks, baseline, outcome.value.starts, outcome.value.makespan));

const evidence = buildWorkshopDiagnosticManifest({
  ...(process.env.CI_COMMIT_SHA ? { packagePin: 'git:' + process.env.CI_COMMIT_SHA } : {}),
  tasks,
  policy: baseline,
  outcome,
  snapshot: snapshot as ExecutionFlowSnapshot,
  solverCalls: solver.calls - before,
  solverRef: 'fixture-enumeration-v1',
  solverResultClass: 'FORMAL_RESULT',
  oracleMakespan: expected,
});
assert.equal(evidence.businessOutcome.planValidation, 'PASSED');
assert.equal(evidence.businessOutcome.solverOutcome, 'OPTIMAL');
assert.equal(evidence.businessOutcome.effectOutcome, 'NOT_APPLICABLE');
assert.equal(evidence.businessOutcome.reservationOutcome, 'NOT_REQUESTED');
assert.equal(evidence.invocations.length, 0);
assert.equal(evidence.contextManifests.length, 0);
assert.equal(evidence.toolExecutions.length, 1);
assert.equal(evidence.toolExecutions[0]?.status, 'OPTIMAL');
assert.ok(evidence.lineage.some(edge => edge.relation === 'passed_as_input' && edge.status === 'CONFIRMED'));
assert.ok(evidence.evidenceItems.some(item => item.truthClass === 'FORMAL_RESULT'));
assert.ok(evidence.evidenceItems.some(item => item.truthClass === 'DOMAIN_VALIDATION'));
assert.equal(evidence.completeness.status, 'PARTIAL');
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
