import { createHash } from 'node:crypto';
import type { ModelRequest, ModelTurn, WorkflowObservation } from '@kaicreator/domain-harness';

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
      item.usage = turn.usage;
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
      ...item,
      context: Object.freeze({ ...item.context,
        selectedRefs: Object.freeze([...item.context.selectedRefs]),
        requiredRefs: Object.freeze([...item.context.requiredRefs]),
      }),
      toolNames: item.toolNames ? Object.freeze([...item.toolNames]) : undefined,
      observationRefs: Object.freeze([...item.observationRefs]),
    })));
  }
}
