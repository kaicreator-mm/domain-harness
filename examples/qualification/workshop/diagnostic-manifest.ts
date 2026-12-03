import { createHash } from 'node:crypto';
import type { ExecutionFlowSnapshot, StandardWorkflowOutcome } from '@kaicreator/domain-harness';
import { validateSchedule, validateTasks } from './plan.js';
import type { Plan, Policy, Task, SolverInvocationCapture } from './plan.js';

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
  readonly invocations: readonly never[];
  readonly contextManifests: readonly never[];
  readonly toolExecutions: readonly Readonly<{
    executionRef: string;
    toolRef: string;
    phase: 'tool-actual';
    status: string;
    resultClass: 'FORMAL_RESULT' | 'EMPIRICAL_RESULT';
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

export interface WorkshopEvidencePreflight {
  readonly status: 'READY_SCOPED' | 'INCOMPLETE';
  readonly analysisAllowed: boolean;
  readonly verifiedFacts: readonly string[];
  readonly unresolved: readonly string[];
  readonly blockers: readonly string[];
  readonly analysisScope: string;
}

export function preflightWorkshopEvidence(bundle: WorkshopDiagnosticManifest, trustedSource?: Parameters<typeof buildWorkshopDiagnosticManifest>[0]): WorkshopEvidencePreflight {
  const blockers: string[] = [];
  const verifiedFacts: string[] = [];
  const unresolved: string[] = [];
  const sha256 = /^[a-f0-9]{64}$/;
  // A serialized bundle cannot establish its own authenticity. Rebuild from the actual
  // caller-owned snapshot, captured invocation, policy and independently checked oracle.
  if (!trustedSource?.packagePin || !trustedSource.actualInvocation ||
      trustedSource.packagePin !== bundle?.packagePin) blockers.push('trusted_consumer_source_missing_or_mismatched');
  else {
    try {
      if (digest(buildWorkshopDiagnosticManifest(trustedSource)) !== digest(bundle))
        blockers.push('trusted_consumer_source_missing_or_mismatched');
    } catch { blockers.push('trusted_consumer_source_unreadable'); }
  }
  if (!bundle?.execution || !Array.isArray(bundle.assets) || !Array.isArray(bundle.toolExecutions) ||
      !Array.isArray(bundle.lineage) || !Array.isArray(bundle.evidenceItems) ||
      !Array.isArray(bundle.invocations) || !Array.isArray(bundle.contextManifests) ||
      !bundle.completeness || !bundle.businessOutcome) {
    return {status:'INCOMPLETE',analysisAllowed:false,verifiedFacts:[],unresolved:[],blockers:[...blockers,'required_evidence_missing'],analysisScope:'Invalid evidence'};
  }
  if (bundle.schemaVersion !== '0.1' || bundle.domainAppRef !== 'examples/qualification/workshop') {
    blockers.push('unsupported_schema_or_consumer');
  }
  if (!bundle.packagePin || !/^git:[a-f0-9]{40}$/.test(bundle.packagePin)) blockers.push('exact_package_pin_missing');
  else verifiedFacts.push('consumer_package_exact_revision_pinned');

  if (bundle.execution.snapshotStatus !== 'complete' || bundle.execution.recordCount < 1 ||
      bundle.execution.runRefs.length < 1 || bundle.execution.scopeRefs.length < 1 ||
      bundle.execution.observationRefs.length < 1) {
    blockers.push('execution_snapshot_incomplete_or_unlinked');
  } else verifiedFacts.push('execution_snapshot_complete_and_linked');

  const workflow = bundle.assets.find(item => item.assetKind === 'Workflow' && item.assetRef === 'workflow:workshop');
  const policy = bundle.assets.find(item => item.assetKind === 'Policy');
  const solver = bundle.assets.find(item => item.assetKind === 'Function');
  if (!workflow?.revision || workflow.revision !== bundle.packagePin ||
      !policy?.revision || !policy.digest || !sha256.test(policy.digest) ||
      !solver?.revision || solver.revision !== bundle.packagePin || !solver.digest || !sha256.test(solver.digest) ||
      solver.assetRef !== 'function:' + bundle.toolExecutions[0]?.toolRef) {
    blockers.push('workflow_policy_or_solver_asset_pin_incomplete');
  } else verifiedFacts.push('workflow_policy_and_solver_assets_identified');

  if (bundle.invocations.length !== 0 || bundle.contextManifests.length !== 0 ||
      !bundle.completeness.limitations.some(item => item.includes('No ModelInvocation or LLM ContextManifest is applicable'))) {
    blockers.push('non_applicable_model_context_not_explicit');
  } else verifiedFacts.push('model_and_context_fields_explicitly_not_applicable');

  if (bundle.toolExecutions.length !== 1) blockers.push('solver_actual_execution_missing_or_ambiguous');
  const execution = bundle.toolExecutions[0];
  if (!execution || !execution.executionRef || execution.phase !== 'tool-actual' ||
      !['FORMAL_RESULT', 'EMPIRICAL_RESULT'].includes(execution.resultClass) ||
      !sha256.test(execution.inputDigest) || !execution.resultDigest || !sha256.test(execution.resultDigest)) {
    blockers.push('solver_execution_digest_or_result_missing');
  } else if (execution.resultClass !== 'EMPIRICAL_RESULT') {
    blockers.push('workshop_solver_result_must_be_empirical');
  } else verifiedFacts.push('solver_actual_execution_input_and_result_digested');

  if (execution) {
    const edge = bundle.lineage.find(item => item.relation === 'passed_as_input' &&
      item.fromRef === 'workshop-input:' + execution.inputDigest &&
      item.toRef === execution.executionRef && item.status === 'CONFIRMED' &&
      item.evidenceRef === item.toRef);
    if (!edge) blockers.push('solver_input_lineage_not_confirmed');
    else verifiedFacts.push('solver_input_lineage_confirmed');

    const result = bundle.evidenceItems.find(item => item.evidenceRef === execution.executionRef &&
      item.sourceRef === execution.toolRef && item.truthClass === execution.resultClass &&
      item.digest === execution.resultDigest);
    if (!result) blockers.push('solver_result_truth_class_or_digest_not_linked');
    else verifiedFacts.push('solver_result_truth_class_and_digest_linked');
  }

  const outcome = bundle.businessOutcome;
  if (outcome.effectOutcome !== 'NOT_APPLICABLE' || outcome.reservationOutcome !== 'NOT_REQUESTED') {
    blockers.push('deterministic_consumer_claims_non_applicable_effect');
  }
  if (outcome.solverOutcome === 'OPTIMAL') {
    if (outcome.workflowStatus !== 'COMPLETE' || outcome.planValidation !== 'PASSED' || execution?.status !== 'OPTIMAL') {
      blockers.push('optimal_solver_outcome_not_independently_validated');
    } else verifiedFacts.push('optimal_plan_passed_independent_domain_validation');
  } else if (outcome.solverOutcome === 'INFEASIBLE') {
    if (outcome.workflowStatus !== 'REJECT' || outcome.planValidation !== 'NOT_APPLICABLE' || execution?.status !== 'INFEASIBLE') {
      blockers.push('infeasible_solver_outcome_misclassified');
    } else verifiedFacts.push('infeasible_result_preserved_without_fabricating_a_plan');
  } else {
    blockers.push('solver_outcome_not_terminal');
  }

  const domainValidation = bundle.evidenceItems.find(item => item.truthClass === 'DOMAIN_VALIDATION' &&
    /^(verify|verify-diagnostic)\.ts:oracle/.test(item.sourceRef) && item.digest && sha256.test(item.digest));
  if (!domainValidation) blockers.push('independent_domain_validation_evidence_missing');
  else verifiedFacts.push('independent_domain_validation_evidence_present');

  if (bundle.completeness.status !== 'PARTIAL' || bundle.completeness.limitations.length === 0) {
    blockers.push('evidence_limitations_not_explicit');
  } else unresolved.push('internal_child_slot_values_and_raw_solver_stream_are_not_persisted');

  return Object.freeze({
    status: blockers.length === 0 ? 'READY_SCOPED' : 'INCOMPLETE',
    analysisAllowed: blockers.length === 0,
    verifiedFacts: Object.freeze(blockers.length === 0 ? verifiedFacts : []),
    unresolved: Object.freeze(unresolved),
    blockers: Object.freeze(blockers),
    analysisScope: 'This deterministic Workshop fixture only; no production solver or generic SDK capability claim.',
  });
}

export function buildWorkshopDiagnosticManifest(input: Readonly<{
  packagePin?: string;
  tasks: readonly Task[];
  policy: Policy;
  outcome: StandardWorkflowOutcome<Plan>;
  snapshot: ExecutionFlowSnapshot;
  solverCalls: number;
  actualInvocation: SolverInvocationCapture;
  solverRef: string;
  solverResultClass: 'FORMAL_RESULT' | 'EMPIRICAL_RESULT';
  domainValidationSourceRef: string;
  toolEnvironmentDigest?: string;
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
  const actualInput: unknown = JSON.parse(input.actualInvocation.inputJSON);
  const actualResult: unknown = JSON.parse(input.actualInvocation.resultJSON);
  const validated = validateTasks(input.tasks,input.policy);
  if (validated.status !== 'COMPLETE' || input.solverCalls !== 1 ||
      canonical(actualInput) !== canonical({tasks:validated.value,horizon:input.policy.horizon,closed:input.policy.closed}) ||
      !record(actualResult)) throw Error('WORKSHOP_ACTUAL_SOLVER_SOURCE_MISMATCH');
  const inputDigest = digest({ actualInput, policy: input.policy, toolRef: input.solverRef, toolEnvironmentDigest: input.toolEnvironmentDigest ?? null });
  const plan = input.outcome.status === 'COMPLETE' ? input.outcome.value : undefined;
  const solverOutcome = input.solverCalls === 0 ? 'NOT_RUN' as const :
    plan ? 'OPTIMAL' as const :
    input.outcome.status === 'REJECT' && input.outcome.reason.code === 'NO_FEASIBLE_PLAN' ? 'INFEASIBLE' as const : 'UNKNOWN' as const;
  const scheduleValid = plan ? validateSchedule(input.tasks, input.policy, plan.starts, plan.makespan) &&
    input.oracleMakespan !== null && plan.makespan === input.oracleMakespan : false;
  const planValidation = plan ? scheduleValid ? 'PASSED' as const : 'FAILED' as const :
    solverOutcome === 'INFEASIBLE' && input.oracleMakespan === null ? 'NOT_APPLICABLE' as const :
    solverOutcome === 'INFEASIBLE' ? 'FAILED' as const : 'UNKNOWN' as const;
  if (actualResult.status !== solverOutcome || (plan && canonical({starts:actualResult.starts,makespan:actualResult.makespan,solver:actualResult.solver}) !== canonical({starts:plan.starts,makespan:plan.makespan,solver:plan.solver})))
    throw Error('WORKSHOP_ACTUAL_SOLVER_RESULT_MISMATCH');
  const resultDigest = digest(actualResult);
  const solverExecutionRef = 'tool-execution:' + digest({ runRefs, observationRefs, solverRef: input.solverRef, inputDigest, occurrence:input.actualInvocation.sequence });
  const toolExecutions = input.solverCalls > 0 ? [{
    executionRef: solverExecutionRef,
    toolRef: input.solverRef,
    phase: 'tool-actual' as const,
    status: solverOutcome,
    resultClass: input.solverResultClass,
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
    toRef: solverExecutionRef,
    relation: 'passed_as_input',
    status: 'CONFIRMED',
    evidenceRef: solverExecutionRef,
  });
  const executionSummary = { snapshotStatus: input.snapshot.status, recordCount: records.length, runRefs, scopeRefs, decisionRefs, observationRefs };
  const evidenceItems: WorkshopDiagnosticManifest['evidenceItems'][number][] = [{
    evidenceRef: 'execution-flow-snapshot',
    truthClass: 'FACT',
    sourceRef: 'WorkflowObservation/ExecutionFlowSnapshot',
    digest: digest(executionSummary),
  }];
  if (resultDigest) evidenceItems.push({
    evidenceRef: solverExecutionRef,
    truthClass: input.solverResultClass,
    sourceRef: input.solverRef,
    digest: resultDigest,
  });
  if (plan) evidenceItems.push({
    evidenceRef: 'independent-ts-oracle',
    truthClass: 'DOMAIN_VALIDATION',
    sourceRef: input.domainValidationSourceRef,
    digest: digest({ executionRef:solverExecutionRef,inputDigest,resultDigest,oracleMakespan: input.oracleMakespan, solverMakespan: plan.makespan, scheduleValid }),
  });
  else if (solverOutcome === 'INFEASIBLE') evidenceItems.push({
    evidenceRef: 'independent-ts-oracle',
    truthClass: 'DOMAIN_VALIDATION',
    sourceRef: input.domainValidationSourceRef,
    digest: digest({ executionRef:solverExecutionRef,inputDigest,resultDigest,oracleMakespan: input.oracleMakespan, solverOutcome, agreement: input.oracleMakespan === null }),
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
      Object.freeze({ assetRef: 'function:' + input.solverRef, assetKind: 'Function' as const, ...(input.packagePin ? { revision: input.packagePin } : {}), digest: input.toolEnvironmentDigest ?? digest({ toolRef: input.solverRef, packagePin: input.packagePin ?? null }), relation: input.solverCalls > 0 ? 'used' as const : 'selected' as const }),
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
        'Raw solver stdout/stderr is not persisted; canonical input and normalized-result digests are retained',
        'The manifest captures scope ancestry and solver input digest, not every internal Child slot value',
      ]),
    }),
  });
}
