import { createHash } from 'node:crypto';
import type { ExecutionFlowSnapshot, StandardWorkflowOutcome } from '@kaicreator/domain-harness';
import { validateSchedule } from './plan.js';
import type { Plan, Policy, Task } from './plan.js';

const record = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (record(value)) return '{' + Object.keys(value).sort().map(key => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}';
  return JSON.stringify(value) ?? 'undefined';
}
const digest = (value: unknown): string => createHash('sha256').update(canonical(value)).digest('hex');

export interface WorkshopDiagnosticManifest {
  readonly schemaVersion: '0.1';
  readonly domainAppRef: 'examples/qualification/workshop';
  readonly packagePin?: string;
  readonly businessOutcome: Readonly<{
    workflowStatus: string;
    planValidation: 'PASSED' | 'FAILED' | 'UNKNOWN' | 'NOT_APPLICABLE';
    solverOutcome: 'OPTIMAL' | 'INFEASIBLE' | 'UNKNOWN' | 'NOT_RUN';
    effectOutcome: 'NOT_APPLICABLE';
    reservationOutcome: 'NOT_REQUESTED';
  }>;
  readonly execution: Readonly<{
    snapshotStatus: ExecutionFlowSnapshot['status'];
    recordCount: number;
    runRefs: readonly string[];
    scopeRefs: readonly string[];
    decisionRefs: readonly string[];
    observationRefs: readonly string[];
  }>;
  readonly assets: readonly Readonly<{
    assetRef: string;
    assetKind: 'Workflow' | 'Policy' | 'Function';
    revision?: string;
    digest?: string;
    relation: 'used' | 'selected';
  }>[];
  readonly invocations: readonly [];
  readonly contextManifests: readonly [];
  readonly toolExecutions: readonly Readonly<{
    toolRef: string;
    phase: 'tool-actual';
    status: string;
    inputDigest: string;
    resultDigest?: string;
  }>[];
  readonly lineage: readonly Readonly<{
    fromRef: string;
    toRef: string;
    relation: 'scope_parent' | 'passed_as_input';
    status: 'CONFIRMED' | 'UNKNOWN';
    evidenceRef?: string;
  }>[];
  readonly evidenceItems: readonly Readonly<{
    evidenceRef: string;
    truthClass: 'FACT' | 'FORMAL_RESULT' | 'EMPIRICAL_RESULT' | 'DOMAIN_VALIDATION';
    sourceRef: string;
    digest?: string;
  }>[];
  readonly completeness: Readonly<{
    status: 'PARTIAL';
    limitations: readonly string[];
  }>;
}

export function buildWorkshopDiagnosticManifest(input: Readonly<{
  packagePin?: string;
  tasks: readonly Task[];
  policy: Policy;
  outcome: StandardWorkflowOutcome<Plan>;
  snapshot: ExecutionFlowSnapshot;
  solverCalls: number;
  solverRef: string;
  solverResultClass: 'FORMAL_RESULT' | 'EMPIRICAL_RESULT';
  oracleMakespan: number | null;
}>): WorkshopDiagnosticManifest {
  const records = input.snapshot.records;
  const runRefs = Object.freeze([...new Set(records.map(item => item.runId))]);
  const scopeRefs = Object.freeze([...new Set(records.map(item => item.scopeId))]);
  const decisionRecords = records.filter(item => item.kind === 'decision');
  const decisionRef = (item: typeof decisionRecords[number]) =>
    item.runId + '/' + item.scopeId + '/' + String(item.seq);
  const decisionRefs = Object.freeze(decisionRecords.map(decisionRef));
  const observationRefs = Object.freeze(records.map(item => item.runId + '/' + item.scopeId + '/' + String(item.seq)));
  const inputDigest = digest({ tasks: input.tasks, policy: input.policy });
  const plan = input.outcome.status === 'COMPLETE' ? input.outcome.value : undefined;
  const solverOutcome = input.solverCalls === 0 ? 'NOT_RUN' as const :
    plan ? 'OPTIMAL' as const :
    input.outcome.status === 'REJECT' && input.outcome.reason.code === 'NO_FEASIBLE_PLAN' ? 'INFEASIBLE' as const : 'UNKNOWN' as const;
  const scheduleValid = plan ? validateSchedule(input.tasks, input.policy, plan.starts, plan.makespan) &&
    input.oracleMakespan !== null && plan.makespan === input.oracleMakespan : false;
  const planValidation = plan ? scheduleValid ? 'PASSED' as const : 'FAILED' as const :
    solverOutcome === 'INFEASIBLE' && input.oracleMakespan === null ? 'NOT_APPLICABLE' as const :
    solverOutcome === 'INFEASIBLE' ? 'FAILED' as const : 'UNKNOWN' as const;
  const resultDigest = input.solverCalls === 0 ? undefined : plan
    ? digest({ starts: plan.starts, makespan: plan.makespan, solver: plan.solver })
    : digest({ solverOutcome, inputDigest, solverRef: input.solverRef });
  const solverInvocationRef = 'solver-invocation:' + input.solverCalls;
  const toolExecutions = input.solverCalls > 0 ? [{
    toolRef: input.solverRef,
    phase: 'tool-actual' as const,
    status: solverOutcome,
    inputDigest,
    ...(resultDigest ? { resultDigest } : {}),
  }] : [];
  const lineage: WorkshopDiagnosticManifest['lineage'][number][] = [];
  const seen = new Set<string>();
  for (const item of records) {
    if (!item.parentScopeId) continue;
    const edge = item.parentScopeId + '>' + item.scopeId;
    if (seen.has(edge)) continue;
    seen.add(edge);
    lineage.push({
      fromRef: 'scope:' + item.parentScopeId,
      toRef: 'scope:' + item.scopeId,
      relation: 'scope_parent',
      status: 'CONFIRMED',
      evidenceRef: item.runId + '/' + item.scopeId + '/' + String(item.seq),
    });
  }
  if (input.solverCalls > 0) lineage.push({
    fromRef: 'workshop-input:' + inputDigest,
    toRef: solverInvocationRef,
    relation: 'passed_as_input',
    status: 'CONFIRMED',
    evidenceRef: solverInvocationRef,
  });
  const executionSummary = { snapshotStatus: input.snapshot.status, recordCount: records.length, runRefs, scopeRefs, decisionRefs, observationRefs };
  const evidenceItems: WorkshopDiagnosticManifest['evidenceItems'][number][] = [{
    evidenceRef: 'execution-flow-snapshot',
    truthClass: 'FACT',
    sourceRef: 'WorkflowObservation/ExecutionFlowSnapshot',
    digest: digest(executionSummary),
  }];
  if (resultDigest) evidenceItems.push({
    evidenceRef: solverInvocationRef,
    truthClass: input.solverResultClass,
    sourceRef: input.solverRef,
    digest: resultDigest,
  });
  if (plan) evidenceItems.push({
    evidenceRef: 'independent-ts-oracle',
    truthClass: 'DOMAIN_VALIDATION',
    sourceRef: 'workshop.verify.ts:oracle+validateSchedule',
    digest: digest({ oracleMakespan: input.oracleMakespan, solverMakespan: plan.makespan, scheduleValid }),
  });
  else if (solverOutcome === 'INFEASIBLE') evidenceItems.push({
    evidenceRef: 'independent-ts-oracle',
    truthClass: 'DOMAIN_VALIDATION',
    sourceRef: 'workshop.verify.ts:oracle',
    digest: digest({ oracleMakespan: input.oracleMakespan, solverOutcome, agreement: input.oracleMakespan === null }),
  });
  return Object.freeze({
    schemaVersion: '0.1',
    domainAppRef: 'examples/qualification/workshop',
    ...(input.packagePin ? { packagePin: input.packagePin } : {}),
    businessOutcome: Object.freeze({
      workflowStatus: input.outcome.status,
      planValidation,
      solverOutcome,
      effectOutcome: 'NOT_APPLICABLE',
      reservationOutcome: 'NOT_REQUESTED',
    }),
    execution: Object.freeze({ snapshotStatus: input.snapshot.status, recordCount: records.length, runRefs, scopeRefs, decisionRefs, observationRefs }),
    assets: Object.freeze([
      Object.freeze({ assetRef: 'workflow:workshop', assetKind: 'Workflow' as const, ...(input.packagePin ? { revision: input.packagePin } : {}), relation: 'used' as const }),
      Object.freeze({ assetRef: 'policy:' + input.policy.revision, assetKind: 'Policy' as const, revision: input.policy.revision, digest: digest(input.policy), relation: 'used' as const }),
      Object.freeze({ assetRef: 'function:' + input.solverRef, assetKind: 'Function' as const, relation: input.solverCalls > 0 ? 'used' as const : 'selected' as const }),
    ]),
    invocations: Object.freeze([]),
    contextManifests: Object.freeze([]),
    toolExecutions: Object.freeze(toolExecutions.map(item => Object.freeze(item))),
    lineage: Object.freeze(lineage.map(item => Object.freeze(item))),
    evidenceItems: Object.freeze(evidenceItems.map(item => Object.freeze(item))),
    completeness: Object.freeze({
      status: 'PARTIAL',
      limitations: Object.freeze([
        'No ModelInvocation or LLM ContextManifest is applicable to this deterministic Consumer',
        'Raw solver stdout/stderr is not persisted; only exact input and result digests are retained',
        'The manifest captures scope ancestry and solver input digest, not every internal Child slot value',
      ]),
    }),
  });
}
