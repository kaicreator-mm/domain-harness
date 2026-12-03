import { createHash } from 'node:crypto';
import type { ExecutionFlowSnapshot, ModelRequest, ModelTurn, WorkflowObservation } from '@kaicreator/domain-harness';

export interface CatalogInvocationContext {
  readonly kind: 'explicit-model-request' | 'tool-result-continuation' | 'workflow-region-projection';
  readonly selectedRefs: readonly string[];
  readonly requiredRefs: readonly string[];
  readonly factRevision?: number;
  readonly planRevision?: number;
}

export interface CatalogInvocationEvidence {
  readonly invocationRef: string;
  readonly requestKey: string;
  readonly action: ModelRequest['action'];
  readonly reason: string;
  readonly requestDigest: string;
  readonly promptDigest: string;
  readonly toolSchemaDigest: string;
  readonly outputSchemaDigest: string;
  readonly context: Readonly<{
    kind: CatalogInvocationContext['kind'];
    selectedRefs: readonly string[];
    requiredRefs: readonly string[];
    omissionCoverage: 'NOT_CAPTURED';
    semanticCompleteness: 'UNKNOWN';
    factRevision?: number;
    planRevision?: number;
  }>;
  readonly requestId?: string;
  readonly attempt?: number;
  readonly profileId?: string;
  readonly observedModel?: string;
  readonly protocol?: string;
  readonly responseKind?: 'text' | 'json' | 'tool_calls';
  readonly responseDigest?: string;
  readonly toolNames?: readonly string[];
  readonly usage?: ModelTurn['usage'];
  readonly status: 'PENDING' | 'COMPLETE' | 'FAILED';
  readonly resultCode?: string;
  readonly observationRefs: readonly string[];
}

type MutableInvocation = {
  -readonly [K in keyof CatalogInvocationEvidence]:
    CatalogInvocationEvidence[K] extends readonly (infer T)[] ? T[] :
    CatalogInvocationEvidence[K] extends object ? { -readonly [P in keyof CatalogInvocationEvidence[K]]: CatalogInvocationEvidence[K][P] } :
    CatalogInvocationEvidence[K]
};

const isRecord = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

function canonical(value: unknown): string {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (isRecord(value)) return '{' + Object.keys(value).sort()
    .map(key => JSON.stringify(key) + ':' + canonical(value[key])).join(',') + '}';
  return JSON.stringify(value) ?? 'undefined';
}

function digest(value: unknown): string {
  return createHash('sha256').update(canonical(value)).digest('hex');
}

/**
 * App-owned sidecar recorder. It stores references, digests and result metadata only;
 * it never persists the original prompt, context, tool arguments or model response.
 * This example recorder assumes sequential invocations. SHA-256 digests are not anonymization;
 * production callers must exclude secrets/low-entropy sensitive values or use keyed digests.
 */
export class CatalogDiagnosticRecorder {
  readonly #items: MutableInvocation[] = [];
  #active: MutableInvocation | undefined;

  begin(request: ModelRequest, context: CatalogInvocationContext): string {
    const invocationRef = 'catalog-model-invocation-' + String(this.#items.length + 1).padStart(3, '0');
    const item: MutableInvocation = {
      invocationRef,
      requestKey: request.requestKey,
      action: request.action,
      reason: request.reason,
      requestDigest: digest(request),
      promptDigest: digest({ system: request.system, input: request.input }),
      toolSchemaDigest: digest(request.tools),
      outputSchemaDigest: digest(request.output),
      context: {
        kind: context.kind,
        selectedRefs: [...context.selectedRefs],
        requiredRefs: [...context.requiredRefs],
        omissionCoverage: 'NOT_CAPTURED',
        semanticCompleteness: 'UNKNOWN',
        ...(context.factRevision === undefined ? {} : { factRevision: context.factRevision }),
        ...(context.planRevision === undefined ? {} : { planRevision: context.planRevision }),
      },
      status: 'PENDING',
      observationRefs: [],
    };
    this.#items.push(item);
    this.#active = item;
    return invocationRef;
  }

  finish(invocationRef: string, outcome: Readonly<{
    status: string;
    value?: ModelTurn;
    reason?: Readonly<{ code?: string }>;
  }>): void {
    const item = this.#items.find(candidate => candidate.invocationRef === invocationRef);
    if (!item) return;
    if (outcome.status !== 'COMPLETE' || !outcome.value) {
      item.status = 'FAILED';
      if (outcome.reason?.code) item.resultCode = outcome.reason.code;
    } else {
      const turn = outcome.value;
      item.status = 'COMPLETE';
      item.requestId = turn.requestId;
      item.attempt = turn.attempt;
      item.responseKind = turn.calls.length > 0 ? 'tool_calls' : turn.json === undefined ? 'text' : 'json';
      item.responseDigest = digest({ text: turn.text, json: turn.json, calls: turn.calls });
      item.toolNames = turn.calls.map(call => call.name);
      if (turn.usage !== undefined) item.usage = turn.usage;
    }
    if (this.#active?.invocationRef === invocationRef) this.#active = undefined;
  }

  fail(invocationRef: string, code: string): void {
    const item = this.#items.find(candidate => candidate.invocationRef === invocationRef);
    if (item) {
      item.status = 'FAILED';
      item.resultCode = code;
    }
    if (this.#active?.invocationRef === invocationRef) this.#active = undefined;
  }

  observe(event: WorkflowObservation): void {
    if (event.kind !== 'model' || !('requestId' in event) || !this.#active) return;
    const item = this.#active;
    item.requestId ??= event.requestId;
    item.attempt ??= event.attempt;
    item.profileId ??= event.profileId;
    item.observedModel ??= event.model;
    item.protocol ??= event.protocol;
    const ref = event.runId + '/' + event.scopeId + '/' + String(event.seq);
    if (!item.observationRefs.includes(ref)) item.observationRefs.push(ref);
  }

  snapshot(): readonly CatalogInvocationEvidence[] {
    return Object.freeze(this.#items.map(item => Object.freeze({
      invocationRef: item.invocationRef,
      requestKey: item.requestKey,
      action: item.action,
      reason: item.reason,
      requestDigest: item.requestDigest,
      promptDigest: item.promptDigest,
      toolSchemaDigest: item.toolSchemaDigest,
      outputSchemaDigest: item.outputSchemaDigest,
      context: Object.freeze({
        kind: item.context.kind,
        selectedRefs: Object.freeze([...item.context.selectedRefs]),
        requiredRefs: Object.freeze([...item.context.requiredRefs]),
        omissionCoverage: item.context.omissionCoverage,
        semanticCompleteness: item.context.semanticCompleteness,
        ...(item.context.factRevision === undefined ? {} : { factRevision: item.context.factRevision }),
        ...(item.context.planRevision === undefined ? {} : { planRevision: item.context.planRevision }),
      }),
      ...(item.requestId === undefined ? {} : { requestId: item.requestId }),
      ...(item.attempt === undefined ? {} : { attempt: item.attempt }),
      ...(item.profileId === undefined ? {} : { profileId: item.profileId }),
      ...(item.observedModel === undefined ? {} : { observedModel: item.observedModel }),
      ...(item.protocol === undefined ? {} : { protocol: item.protocol }),
      ...(item.responseKind === undefined ? {} : { responseKind: item.responseKind }),
      ...(item.responseDigest === undefined ? {} : { responseDigest: item.responseDigest }),
      ...(item.toolNames === undefined ? {} : { toolNames: Object.freeze([...item.toolNames]) }),
      ...(item.usage === undefined ? {} : { usage: item.usage }),
      status: item.status,
      ...(item.resultCode === undefined ? {} : { resultCode: item.resultCode }),
      observationRefs: Object.freeze([...item.observationRefs]),
    })));
  }
}


export interface CatalogDiagnosticManifest {
  readonly schemaVersion: '0.1';
  readonly domainAppRef: 'examples/native-domain-app/combined';
  readonly packagePin?: string;
  readonly businessOutcome: Readonly<{
    workflowStatus: string;
    reasonCode?: string;
    planValidation: 'PASSED' | 'FAILED' | 'UNKNOWN';
    reservationOutcome: 'COMMITTED' | 'DECLINED' | 'STALE' | 'REJECTED' | 'UNCONFIRMED' | 'NOT_REQUESTED' | 'NOT_REACHED';
    /** Actual App effect-boundary observation, independent of trace completeness. */
    reservationBoundary: 'NOT_CONFIGURED' | 'NOT_ENTERED' | 'ENTERED';
    reservationReasonCode?: string;
    effectOutcome: 'COMMITTED' | 'NONE' | 'UNKNOWN' | 'NOT_APPLICABLE';
    receiptRef?: string;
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
    assetKind: 'Workflow' | 'Rule' | 'Prompt' | 'ToolSchema' | 'OutputSchema' | 'ModelProfile' | 'Function';
    revision?: string;
    digest?: string;
    relation: 'used' | 'selected';
  }>[];
  readonly invocations: readonly CatalogInvocationEvidence[];
  readonly contextManifests: readonly Readonly<{
    contextManifestRef: string;
    invocationRef: string;
    kind: CatalogInvocationContext['kind'];
    selectedRefs: readonly string[];
    requiredRefs: readonly string[];
    omissionCoverage: 'NOT_CAPTURED';
    semanticCompleteness: 'UNKNOWN';
    factRevision?: number;
    planRevision?: number;
  }>[];
  readonly toolExecutions: readonly Readonly<{
    executionRef: string;
    requestRef?: string;
    occurrenceRef?: string;
    toolRef: string;
    phase: 'tool-proposed' | 'tool-actual';
    outcomeStatus?: string;
    decisionRef: string;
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
    truthClass: 'FACT' | 'MODEL_CLAIM' | 'DOMAIN_VALIDATION';
    sourceRef: string;
    digest?: string;
  }>[];
  readonly completeness: Readonly<{
    status: 'PARTIAL' | 'UNKNOWN';
    limitations: readonly string[];
  }>;
}

const metadataRecord = (value: unknown): Record<string, unknown> =>
  isRecord(value) ? value : {};

const distinct = (values: readonly string[]): readonly string[] =>
  Object.freeze([...new Set(values)]);

export function buildCatalogDiagnosticManifest(input: Readonly<{
  packagePin?: string;
  workflowOutcome: Readonly<{ status: string; reasonCode?: string }>;
  snapshot: ExecutionFlowSnapshot;
  observations: readonly WorkflowObservation[];
  invocations: readonly CatalogInvocationEvidence[];
  selectedRuleRevision?: string;
  receiptRef?: string;
  reservationBoundary: 'NOT_CONFIGURED' | 'NOT_ENTERED' | 'ENTERED';
}>): CatalogDiagnosticManifest {
  const records = input.snapshot.records;
  const decisions = records.filter(item => item.kind === 'decision');
  const verifyDecision = decisions.find(item => {
    const meta = metadataRecord(item.metadata);
    return item.phase === 'verification' && meta.selected === 'catalog-verify';
  });
  const verifyMetadata = verifyDecision ? metadataRecord(verifyDecision.metadata) : {};
  const planValidation = !verifyDecision ? 'UNKNOWN' as const :
    verifyMetadata.outcomeStatus === 'COMPLETE' ? 'PASSED' as const : 'FAILED' as const;
  const reservationDecision = decisions.find(item => {
    const meta = metadataRecord(item.metadata);
    return item.phase === 'verification' && meta.selected === 'catalog-reservation';
  });
  const reservationMetadata = reservationDecision ? metadataRecord(reservationDecision.metadata) : {};
  const reservationReasonCode = typeof reservationMetadata.reason === 'string' ? reservationMetadata.reason : undefined;
  const reservationStatus = typeof reservationMetadata.outcomeStatus === 'string' ? reservationMetadata.outcomeStatus : undefined;
  // Absence of a trace record is not proof that the effect boundary was never entered.
  const reservationOutcome = !reservationDecision ?
    input.reservationBoundary === 'NOT_CONFIGURED' ? 'NOT_REQUESTED' as const :
      input.reservationBoundary === 'NOT_ENTERED' ? 'NOT_REACHED' as const : 'UNCONFIRMED' as const :
    reservationStatus === 'COMPLETE' ? 'COMMITTED' as const :
    reservationReasonCode === 'USER_DECLINED' ? 'DECLINED' as const :
    reservationReasonCode === 'STALE_APPROVAL' ? 'STALE' as const :
    reservationStatus === 'REJECT' ? 'REJECTED' as const : 'UNCONFIRMED' as const;
  // Only reservation-specific terminal evidence counts. These two codes are emitted before a command exists.
  const effectOutcome = reservationOutcome === 'COMMITTED' && input.receiptRef ? 'COMMITTED' as const :
    reservationOutcome === 'DECLINED' || reservationOutcome === 'STALE' || reservationOutcome === 'NOT_REACHED' ? 'NONE' as const :
    reservationOutcome === 'NOT_REQUESTED' ? 'NOT_APPLICABLE' as const : 'UNKNOWN' as const;
  const decisionRef = (item: typeof decisions[number]): string =>
    item.runId + '/' + item.scopeId + '/' + String(item.seq);
  const decisionRefs = decisions.map(decisionRef);
  const observationRefs = records.map(item => item.runId + '/' + item.scopeId + '/' + String(item.seq));
  const runRefs = distinct(records.map(item => item.runId));
  const scopeRefs = distinct(records.map(item => item.scopeId));
  const assets: CatalogDiagnosticManifest['assets'][number][] = [
    { assetRef: 'workflow:catalog-reasoning', assetKind: 'Workflow', ...(input.packagePin ? { revision: input.packagePin } : {}), relation: 'used' },
  ];
  if (input.selectedRuleRevision) assets.push({
    assetRef: 'rule:catalog-isbn',
    assetKind: 'Rule',
    revision: input.selectedRuleRevision,
    relation: 'selected',
  });
  for (const invocation of input.invocations) {
    assets.push({
      assetRef: 'prompt:' + invocation.requestKey,
      assetKind: 'Prompt',
      ...(input.packagePin ? { revision: input.packagePin } : {}),
      digest: invocation.promptDigest,
      relation: 'used',
    });
    if (invocation.toolNames && invocation.toolNames.length > 0) assets.push({
      assetRef: 'tool-schema:' + invocation.requestKey,
      assetKind: 'ToolSchema',
      digest: invocation.toolSchemaDigest,
      relation: 'used',
    });
    assets.push({
      assetRef: 'output-schema:' + invocation.requestKey,
      assetKind: 'OutputSchema',
      digest: invocation.outputSchemaDigest,
      relation: 'used',
    });
  }
  for (const profileId of distinct(input.invocations.map(item => item.profileId).filter((item): item is string => Boolean(item)))) {
    assets.push({ assetRef: 'model-profile:' + profileId, assetKind: 'ModelProfile', relation: 'used' });
  }
  const toolExecutions = decisions.flatMap(item => {
    if (item.phase !== 'tool-proposed' && item.phase !== 'tool-actual') return [];
    const meta = metadataRecord(item.metadata);
    const ref = decisionRef(item);
    return [{
      executionRef: ref,
      ...(typeof meta.requestRef === 'string' ? { requestRef: meta.requestRef } : {}),
      ...(typeof meta.occurrenceRef === 'string' ? { occurrenceRef: meta.occurrenceRef } : {}),
      toolRef: typeof meta.selected === 'string' ? meta.selected : 'unknown-tool',
      phase: item.phase,
      ...(typeof meta.outcomeStatus === 'string' ? { outcomeStatus: meta.outcomeStatus } : {}),
      decisionRef: ref,
    }];
  });
  const actualToolNames = new Set(toolExecutions.filter(item => item.phase === 'tool-actual').map(item => item.toolRef));
  for (const toolName of distinct(input.invocations.flatMap(item => item.toolNames ?? []))) {
    assets.push({ assetRef: 'function:' + toolName, assetKind: 'Function', ...(input.packagePin ? { revision: input.packagePin } : {}), relation: actualToolNames.has(toolName) ? 'used' : 'selected' });
  }
  const lineage: CatalogDiagnosticManifest['lineage'][number][] = [];
  const seenScopeEdges = new Set<string>();
  for (const item of records) {
    if (!item.parentScopeId) continue;
    const edge = item.parentScopeId + '>' + item.scopeId;
    if (seenScopeEdges.has(edge)) continue;
    seenScopeEdges.add(edge);
    lineage.push({
      fromRef: 'scope:' + item.parentScopeId,
      toRef: 'scope:' + item.scopeId,
      relation: 'scope_parent',
      status: 'CONFIRMED',
      evidenceRef: item.runId + '/' + item.scopeId + '/' + String(item.seq),
    });
  }
  if (verifyDecision) lineage.push({
    fromRef: 'workflow:catalog-plan/value',
    toRef: 'workflow:catalog-verify/value',
    relation: 'passed_as_input',
    status: 'CONFIRMED',
    evidenceRef: decisionRef(verifyDecision),
  });
  lineage.push({
    fromRef: 'catalog-planIn/input',
    toRef: 'catalog-recognize-and-handle-child/input',
    relation: 'passed_as_input',
    status: 'UNKNOWN',
  });
  const evidenceItems: CatalogDiagnosticManifest['evidenceItems'][number][] = [];
  const executionSummary = {
    snapshotStatus: input.snapshot.status,
    recordCount: records.length,
    runRefs,
    scopeRefs,
    decisionRefs: distinct(decisionRefs),
    observationRefs: distinct(observationRefs),
  };
  evidenceItems.push({
    evidenceRef: 'execution-flow-snapshot',
    truthClass: 'FACT',
    sourceRef: 'WorkflowObservation/ExecutionFlowSnapshot',
    digest: digest(executionSummary),
  });
  for (const toolExecution of toolExecutions) {
    evidenceItems.push({
      evidenceRef: toolExecution.executionRef,
      truthClass: toolExecution.phase === 'tool-proposed' ? 'MODEL_CLAIM' : 'FACT',
      sourceRef: toolExecution.phase === 'tool-proposed'
        ? 'model-tool-proposal'
        : 'catalog-tool-execution',
      digest: digest({
        toolRef: toolExecution.toolRef,
        phase: toolExecution.phase,
        ...(toolExecution.requestRef ? { requestRef: toolExecution.requestRef } : {}),
        ...(toolExecution.occurrenceRef ? { occurrenceRef: toolExecution.occurrenceRef } : {}),
        ...(toolExecution.outcomeStatus ? { outcomeStatus: toolExecution.outcomeStatus } : {}),
      }),
    });
  }
  for (const invocation of input.invocations) {
    if (invocation.responseDigest) evidenceItems.push({
      evidenceRef: invocation.invocationRef + '/response',
      truthClass: 'MODEL_CLAIM',
      sourceRef: invocation.invocationRef,
      digest: invocation.responseDigest,
    });
  }
  if (verifyDecision) {
    const meta = metadataRecord(verifyDecision.metadata);
    evidenceItems.push({
      evidenceRef: decisionRef(verifyDecision),
      truthClass: 'DOMAIN_VALIDATION',
      sourceRef: 'catalog.verifyCurrent',
      digest: digest({
        selected: meta.selected,
        outcomeStatus: meta.outcomeStatus,
        verification: meta.verification,
        ...(typeof meta.resultRef === 'string' ? { resultRef: meta.resultRef } : {}),
      }),
    });
  }
  if (reservationDecision) evidenceItems.push({
    evidenceRef: decisionRef(reservationDecision),
    truthClass: 'FACT',
    sourceRef: 'catalog-reservation',
    digest: digest({
      selected: reservationMetadata.selected,
      outcomeStatus: reservationStatus,
      reasonCode: reservationReasonCode,
      verification: reservationMetadata.verification,
    }),
  });
  if (input.receiptRef) evidenceItems.push({
    evidenceRef: 'receipt:' + input.receiptRef,
    truthClass: 'DOMAIN_VALIDATION',
    sourceRef: 'catalog-reservation-readback',
  });
  const limitations = [
    'prepared provider wire digest is not exposed by the current SDK observation contract',
    'Context omission reasons are not captured by this Consumer sidecar; semantic completeness remains UNKNOWN',
    'generic Child input/output data lineage is not emitted as a persistent source reference',
    'SHA-256 digests are integrity/comparison aids, not anonymization; exclude secrets and low-entropy sensitive values or use keyed digests',
    'this App-side recorder assumes sequential ModelElement invocations; concurrent calls require explicit correlation IDs',
    'authority readback status/ref is not separately exposed for unconfirmed reservations; effect finality remains UNKNOWN',
    'ModelProfile identity is observed, but its effective configuration revision/digest is not exposed by this Consumer',
    'no standalone Knowledge or Strategy asset participates in this catalog fixture; do not infer coverage for those asset types',
  ];
  if (!input.packagePin) limitations.push('Domain App immutable package pin was not supplied by the caller');
  if (input.snapshot.status !== 'complete') limitations.push('ExecutionFlow snapshot is ' + input.snapshot.status);
  return Object.freeze({
    schemaVersion: '0.1',
    domainAppRef: 'examples/native-domain-app/combined',
    ...(input.packagePin ? { packagePin: input.packagePin } : {}),
    businessOutcome: Object.freeze({
      workflowStatus: input.workflowOutcome.status,
      ...(input.workflowOutcome.reasonCode ? { reasonCode: input.workflowOutcome.reasonCode } : {}),
      planValidation,
      reservationOutcome,
      reservationBoundary: input.reservationBoundary,
      ...(reservationReasonCode ? { reservationReasonCode } : {}),
      effectOutcome,
      ...(input.receiptRef ? { receiptRef: input.receiptRef } : {}),
    }),
    execution: Object.freeze({
      snapshotStatus: input.snapshot.status,
      recordCount: records.length,
      runRefs,
      scopeRefs,
      decisionRefs: distinct(decisionRefs),
      observationRefs: distinct(observationRefs),
    }),
    assets: Object.freeze(assets.map(item => Object.freeze(item))),
    invocations: Object.freeze([...input.invocations]),
    contextManifests: Object.freeze(input.invocations.map(invocation => Object.freeze({
      contextManifestRef: 'context:' + invocation.invocationRef,
      invocationRef: invocation.invocationRef,
      kind: invocation.context.kind,
      selectedRefs: Object.freeze([...invocation.context.selectedRefs]),
      requiredRefs: Object.freeze([...invocation.context.requiredRefs]),
      omissionCoverage: invocation.context.omissionCoverage,
      semanticCompleteness: invocation.context.semanticCompleteness,
      ...(invocation.context.factRevision === undefined ? {} : { factRevision: invocation.context.factRevision }),
      ...(invocation.context.planRevision === undefined ? {} : { planRevision: invocation.context.planRevision }),
    }))),
    toolExecutions: Object.freeze(toolExecutions.map(item => Object.freeze(item))),
    lineage: Object.freeze(lineage.map(item => Object.freeze(item))),
    evidenceItems: Object.freeze(evidenceItems.map(item => Object.freeze(item))),
    completeness: Object.freeze({ status: 'PARTIAL', limitations: Object.freeze(limitations) }),
  });
}
