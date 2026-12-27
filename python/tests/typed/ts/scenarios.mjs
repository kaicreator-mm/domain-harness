/** M02 TS reference scenarios for standard-typed-decision.ts (TypedDecisionElement).
 *
 * Everything a Python replay needs is encoded in `case.input` (positional TVs):
 *   args[0] request            TypedDecisionRequest (plain JSON; `undef` tag for undefined fields)
 *   args[1] adapter spec       {id, revision, limits:{requestBytes,responseBytes,timeoutMs},
 *                              scoreSemantics?, infer:<descriptor>, noDecide?}
 *   args[2] root spec          {abortBefore?, admitDecision?, refuseOutcome?} — the fake host root
 *                              implements exactly the three members the element may use
 *                              (signal.aborted / invokeOutcome / recordDecision) plus applyAction,
 *                              the host-owned action-mapping hook the element must never call.
 *   args[3] current spec       {mode:'const',value} | {mode:'sequence',values} | {mode:'throw'}
 *
 * `run` builds the adapter/root/current from those descriptors and projects
 * `{outcome, counts}`; every host callback is counted through the built-in `effect-counter`
 * double (`fx`), every `recordDecision` payload (occurrenceRef normalized to its UUID-v4 shape,
 * the only nondeterministic value) and the projection handed to `infer` go through the built-in
 * `recording-log` double (`log`). The infer descriptor modes are:
 *   resolve      return the materialized value
 *   throw-sync   throw synchronously        reject: return a rejected promise
 *   wait-abort   await the combined AbortSignal (fires on root cancel or adapter timeout),
 *                then resolve `value` or throw when `then:'throw'`
 *   abort-root   abort the root signal first, await the combined signal, then resolve/throw
 *   late-cancel  await the combined signal (the adapter timeout fires first), then abort the
 *                root and resolve — both cancel sources have already happened when settle runs
 * Values the wire cannot carry (NaN, Infinity, cyclic objects, big strings) are `{$special}`
 * descriptors materialized on both ends by the same rules.
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = [];

const FXLOG = { fx: { name: 'effect-counter' }, log: { name: 'recording-log' } };

// ---------------------------------------------------------------- shared fixtures

const REQ = {
  decisionId: 'preview', revision: 'v1', goal: 'preview', factsRef: 'facts-v1', planRef: 'plan-v1',
  assetRefs: ['asset-v1'], context: { stock: 3 },
  candidates: [{ id: 'read', definition: 'read only' }, { id: 'ask', definition: 'clarify' }],
};
const LIM = { requestBytes: 4096, responseBytes: 1024, timeoutMs: 2147483647 };

const infResolve = value => ({ mode: 'resolve', value });
const infChoice = (candidateId, extra = {}) => infResolve({ kind: 'choice', candidateId, ...extra });
const infAbstain = () => infResolve({ kind: 'abstain' });
const infThrowSync = () => ({ mode: 'throw-sync', message: 'PRIVATE' });
const infReject = () => ({ mode: 'reject', message: 'PRIVATE' });
const infWaitAbort = (then, rest = {}) => ({ mode: 'wait-abort', then, ...rest });
const infAbortRoot = (then, rest = {}) => ({ mode: 'abort-root', then, ...rest });

const adapter = (infer, extra = {}) => ({ id: 'adapter-1', revision: 'r7', limits: LIM, infer, ...extra });
const sem = semantics => ({ scoreSemantics: semantics });

const curTrue = () => ({ mode: 'const', value: true });
const curFalse = () => ({ mode: 'const', value: false });
const curSeq = values => ({ mode: 'sequence', values });
const curThrow = () => ({ mode: 'throw' });

const typedCase = (family, name, request, adapterSpec, rootSpec = {}, currentSpec = curTrue()) => ({
  case: `${family}/${name}`,
  input: [E(request), E(adapterSpec), E(rootSpec), E(currentSpec)],
  doubles: FXLOG,
  run: runTyped,
});

// ---------------------------------------------------------------- runner

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u;
const whenAborted = signal => signal.aborted
  ? Promise.resolve()
  : new Promise(res => signal.addEventListener('abort', res, { once: true }));

const SPECIALS = {
  nan: () => Number.NaN,
  inf: () => Number.POSITIVE_INFINITY,
  undef: () => undefined,
  cyclic: () => { const o = {}; o.self = o; return o; },
  'big-string': spec => 'x'.repeat(spec.n),
};

function materialize(value) {
  if (Array.isArray(value)) return value.map(materialize);
  if (value !== null && typeof value === 'object') {
    if (typeof value.$special === 'string') {
      const build = SPECIALS[value.$special];
      if (!build) throw new Error(`UNKNOWN_SPECIAL ${value.$special}`);
      return build(value);
    }
    const out = {};
    for (const key of Object.keys(value)) out[key] = materialize(value[key]);
    return out;
  }
  return value;
}

function normalizeRecord(record) {
  return { ...record, occurrenceRef: UUID_V4.test(record.occurrenceRef) ? '<uuid-v4>' : record.occurrenceRef };
}

async function runTyped(api, args, ctx) {
  const [request, adapterSpec, rootSpec = {}, currentSpec = curTrue()] = args;
  const fx = ctx.doubles.fx;
  const log = ctx.doubles.log;
  const counts = { infer: 0, current: 0, recordDecision: 0, invokeOutcome: 0, applyAction: 0 };
  const hit = name => { counts[name] += 1; fx.effect(name); };
  const controller = new AbortController();
  if (rootSpec.abortBefore === true) controller.abort();

  const { infer: inferSpec, noDecide, ...adapterFields } = adapterSpec;
  const infer = (projection, signal) => {
    hit('infer');
    log.log('infer', {
      projection,
      frozen: Object.isFrozen(projection),
      candidateFrozen: projection.candidates.length > 0 ? Object.isFrozen(projection.candidates[0]) : false,
    });
    const settle = async () => {
      if (inferSpec.mode === 'abort-root') controller.abort();
      if (inferSpec.mode === 'wait-abort' || inferSpec.mode === 'abort-root' || inferSpec.mode === 'late-cancel') {
        await whenAborted(signal);
        // late-cancel：适配器超时定时器已先触发，这里再取消根——结算时两个取消源都已发生。
        if (inferSpec.mode === 'late-cancel') controller.abort();
        if (inferSpec.then === 'throw') throw new Error(inferSpec.message ?? 'PRIVATE');
        return materialize(inferSpec.value);
      }
      if (inferSpec.mode === 'throw-sync') throw new Error(inferSpec.message ?? 'PRIVATE');
      if (inferSpec.mode === 'reject') return Promise.reject(new Error(inferSpec.message ?? 'PRIVATE'));
      return materialize(inferSpec.value);
    };
    return settle();
  };
  const materializedAdapter = inferSpec === undefined ? { ...adapterFields } : { ...adapterFields, infer };
  const element = new api.TypedDecisionElement(materializedAdapter);
  if (noDecide === true) return { outcome: { status: 'CONSTRUCTED' }, counts };

  const root = {
    signal: controller.signal,
    recordDecision: record => {
      hit('recordDecision');
      log.log('record', normalizeRecord(record));
      return rootSpec.admitDecision === false
        ? { status: 'FAILED', reason: { code: 'WORKFLOW_CONTROL_REQUIRED', message: 'WORKFLOW_CONTROL_REQUIRED' } }
        : { status: 'COMPLETE', value: counts.recordDecision };
    },
    invokeOutcome: async fn => {
      hit('invokeOutcome');
      return rootSpec.refuseOutcome === true
        ? { status: 'FAILED', reason: { code: 'WORKFLOW_SCOPE_CLOSED', message: 'WORKFLOW_SCOPE_CLOSED' } }
        : fn();
    },
    applyAction: candidateId => {
      hit('applyAction');
      return { action: 'map-effect', candidateId };
    },
  };
  let call = 0;
  const current = () => {
    hit('current');
    if (currentSpec.mode === 'throw') throw new Error(currentSpec.message ?? 'PRIVATE');
    if (currentSpec.mode === 'sequence') {
      const values = currentSpec.values;
      const value = values[Math.min(call, values.length - 1)];
      call += 1;
      return value;
    }
    return currentSpec.value;
  };
  // AbortSignal.timeout 的定时器是 unref 的：没有 ref 句柄时事件循环空转，超时永远不会触发。
  const keepAlive = setInterval(() => {}, 5);
  try {
    const outcome = await element.decide(root, request, current);
    return { outcome, counts };
  } finally {
    clearInterval(keepAlive);
  }
}

// ---------------------------------------------------------------- typed-decision-valid

const validCases = [
  typedCase('typed-decision-valid', 'choice-without-score', REQ, adapter(infChoice('read'))),
  typedCase('typed-decision-valid', 'choice-with-score-and-semantics', REQ,
    adapter(infChoice('read', { score: 2.5 }), sem('utility-v1'))),
  typedCase('typed-decision-valid', 'abstain-single-key', REQ, adapter(infAbstain())),
  typedCase('typed-decision-valid', 'choice-negative-finite-score-with-semantics', REQ,
    adapter(infChoice('read', { score: -2.5 }), sem('utility-v1'))),
  typedCase('typed-decision-valid', 'choice-zero-score-with-semantics', REQ,
    adapter(infChoice('read', { score: 0 }), sem('utility-v1'))),
  typedCase('typed-decision-valid', 'request-id-1024-boundary',
    { ...REQ, decisionId: 'x'.repeat(1024) }, adapter(infAbstain())),
  typedCase('typed-decision-valid', 'request-whitespace-trimmed-id',
    { ...REQ, decisionId: '  preview  ' }, adapter(infAbstain())),
  typedCase('typed-decision-valid', 'context-null-accepted', { ...REQ, context: null }, adapter(infAbstain())),
  typedCase('typed-decision-valid', 'adapter-limits-safe-integer-max', REQ,
    adapter(infAbstain(), { limits: { requestBytes: 9007199254740991, responseBytes: 9007199254740991, timeoutMs: 2147483647 } })),
  typedCase('typed-decision-valid', 'projection-isolation-logged', REQ, adapter(infAbstain())),
];

// ---------------------------------------------------------------- typed-decision-unknown

const unknownCases = [
  typedCase('typed-decision-unknown', 'unknown-candidate-id', REQ, adapter(infChoice('foreign'))),
  typedCase('typed-decision-unknown', 'score-without-semantics', REQ, adapter(infChoice('read', { score: 1 }))),
  typedCase('typed-decision-unknown', 'score-nan-with-semantics', REQ,
    adapter(infChoice('read', { score: { $special: 'nan' } }), sem('utility-v1'))),
  typedCase('typed-decision-unknown', 'score-infinity-with-semantics', REQ,
    adapter(infChoice('read', { score: { $special: 'inf' } }), sem('utility-v1'))),
  typedCase('typed-decision-unknown', 'abstain-with-extra-key', REQ,
    adapter(infResolve({ kind: 'abstain', why: 'busy' }))),
  typedCase('typed-decision-unknown', 'choice-with-extra-key', REQ,
    adapter(infChoice('read', { score: 1, extra: 'x' }))),
  typedCase('typed-decision-unknown', 'choice-missing-candidate-id', REQ,
    adapter(infResolve({ kind: 'choice' }))),
  typedCase('typed-decision-unknown', 'result-kind-bogus', REQ, adapter(infResolve({ kind: 'maybe' }))),
  typedCase('typed-decision-unknown', 'null-result-inference-failed', REQ,
    adapter(infResolve(null))),
  typedCase('typed-decision-unknown', 'undefined-result-inference-failed', REQ,
    adapter(infResolve({ $special: 'undef' }))),
  typedCase('typed-decision-unknown', 'cyclic-result-inference-failed', REQ,
    adapter(infResolve({ $special: 'cyclic' }))),
  typedCase('typed-decision-unknown', 'response-bytes-overflow-inference-failed', REQ,
    adapter(infResolve({ kind: 'choice', candidateId: 'read', note: { $special: 'big-string', n: 64 } }),
      { limits: { requestBytes: 4096, responseBytes: 32, timeoutMs: 2147483647 } })),
];

// ---------------------------------------------------------------- typed-decision-adapter

const adapterCases = [
  typedCase('typed-decision-adapter', 'ctor-blank-adapter-id', REQ,
    adapter(infAbstain(), { id: '  ', noDecide: true })),
  typedCase('typed-decision-adapter', 'ctor-adapter-id-over-1024', REQ,
    adapter(infAbstain(), { id: 'x'.repeat(1025), noDecide: true })),
  typedCase('typed-decision-adapter', 'ctor-infer-missing', REQ,
    adapter(undefined, { noDecide: true })),
  typedCase('typed-decision-adapter', 'ctor-non-positive-limit', REQ,
    adapter(infAbstain(), { limits: { requestBytes: 0, responseBytes: 8, timeoutMs: 8 }, noDecide: true })),
  typedCase('typed-decision-adapter', 'ctor-non-integer-limit', REQ,
    adapter(infAbstain(), { limits: { requestBytes: 1.5, responseBytes: 8, timeoutMs: 8 }, noDecide: true })),
  typedCase('typed-decision-adapter', 'ctor-timeout-above-int32-max', REQ,
    adapter(infAbstain(), { limits: { requestBytes: 8, responseBytes: 8, timeoutMs: 2147483648 }, noDecide: true })),
  typedCase('typed-decision-adapter', 'ctor-blank-score-semantics', REQ,
    adapter(infAbstain(), { scoreSemantics: '  ', noDecide: true })),
  typedCase('typed-decision-adapter', 'infer-sync-throw', REQ, adapter(infThrowSync())),
  typedCase('typed-decision-adapter', 'infer-rejected-promise', REQ, adapter(infReject())),
  typedCase('typed-decision-adapter', 'stale-current-initial-false', REQ, adapter(infChoice('read')), {}, curFalse()),
  typedCase('typed-decision-adapter', 'stale-current-at-control', REQ, adapter(infChoice('read')), {},
    curSeq([true, false])),
  typedCase('typed-decision-adapter', 'stale-current-after-inference', REQ, adapter(infChoice('read')), {},
    curSeq([true, true, false])),
  typedCase('typed-decision-adapter', 'current-throws-treated-stale', REQ, adapter(infChoice('read')), {},
    curThrow()),
  typedCase('typed-decision-adapter', 'root-aborted-before-call', REQ, adapter(infChoice('read')),
    { abortBefore: true }),
  typedCase('typed-decision-adapter', 'root-aborted-during-inference', REQ,
    adapter(infAbortRoot('resolve', { value: { kind: 'abstain' } }))),
  typedCase('typed-decision-adapter', 'infer-throws-while-root-cancelled', REQ,
    adapter(infAbortRoot('throw', { message: 'PRIVATE' }))),
  typedCase('typed-decision-adapter', 'timeout-resolves-after-timer', REQ,
    adapter(infWaitAbort('resolve', { value: { kind: 'abstain' } }),
      { limits: { requestBytes: 4096, responseBytes: 1024, timeoutMs: 20 } })),
  typedCase('typed-decision-adapter', 'timeout-then-infer-throws', REQ,
    adapter(infWaitAbort('throw', { message: 'PRIVATE' }),
      { limits: { requestBytes: 4096, responseBytes: 1024, timeoutMs: 20 } })),
  typedCase('typed-decision-adapter', 'recorddecision-rejected-control-required', REQ, adapter(infChoice('read')),
    { admitDecision: false }),
  typedCase('typed-decision-adapter', 'root-refuses-outcome', REQ, adapter(infChoice('read')),
    { refuseOutcome: true }),
  // VAL-M02-1：超时先触发、随后根取消、适配器无视信号正常返回——结算时两个取消源都已发生。
  typedCase('typed-decision-adapter', 'timeout-then-root-cancel-returns-cancelled', REQ,
    adapter({ mode: 'late-cancel', value: { kind: 'abstain' } },
      { limits: { requestBytes: 4096, responseBytes: 1024, timeoutMs: 20 } })),
];

// ---------------------------------------------------------------- typed-decision-semantics

const semanticsCases = [
  typedCase('typed-decision-semantics', 'declared-positive-score', REQ,
    adapter(infChoice('read', { score: 2.5 }), sem('utility-v1'))),
  typedCase('typed-decision-semantics', 'declared-zero-score', REQ,
    adapter(infChoice('read', { score: 0 }), sem('utility-v1'))),
  typedCase('typed-decision-semantics', 'declared-negative-score', REQ,
    adapter(infChoice('read', { score: -2.5 }), sem('utility-v1'))),
  typedCase('typed-decision-semantics', 'declared-nan-score', REQ,
    adapter(infChoice('read', { score: { $special: 'nan' } }), sem('utility-v1'))),
  typedCase('typed-decision-semantics', 'declared-infinity-score', REQ,
    adapter(infChoice('read', { score: { $special: 'inf' } }), sem('utility-v1'))),
  typedCase('typed-decision-semantics', 'declared-boolean-score', REQ,
    adapter(infChoice('read', { score: true }), sem('utility-v1'))),
  typedCase('typed-decision-semantics', 'undeclared-positive-score', REQ,
    adapter(infChoice('read', { score: 2.5 }))),
  typedCase('typed-decision-semantics', 'undeclared-zero-score', REQ,
    adapter(infChoice('read', { score: 0 }))),
  typedCase('typed-decision-semantics', 'undeclared-negative-score', REQ,
    adapter(infChoice('read', { score: -2.5 }))),
];

// ---------------------------------------------------------------- typed-decision-effects

const effectsCases = [
  typedCase('typed-decision-effects', 'reject-unknown-no-actions', REQ, adapter(infChoice('foreign'))),
  typedCase('typed-decision-effects', 'reject-control-required-no-actions', REQ, adapter(infChoice('read')),
    { admitDecision: false }),
  typedCase('typed-decision-effects', 'reject-timeout-no-actions', REQ,
    adapter(infWaitAbort('resolve', { value: { kind: 'abstain' } }),
      { limits: { requestBytes: 4096, responseBytes: 1024, timeoutMs: 20 } })),
  typedCase('typed-decision-effects', 'reject-request-invalid-no-actions', { ...REQ, candidates: [] },
    adapter(infChoice('read'))),
  typedCase('typed-decision-effects', 'record-sequence-complete-choice', REQ, adapter(infChoice('read'))),
  typedCase('typed-decision-effects', 'record-sequence-failed-stale', REQ, adapter(infChoice('read')), {},
    curSeq([true, true, false])),
];

// ---------------------------------------------------------------- typed-decision-request

const requestCases = [
  typedCase('typed-decision-request', 'decision-id-blank', { ...REQ, decisionId: '   ' }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'decision-id-over-1024',
    { ...REQ, decisionId: 'x'.repeat(1025) }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'revision-blank', { ...REQ, revision: '' }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'goal-not-string', { ...REQ, goal: 42 }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'facts-ref-blank', { ...REQ, factsRef: '  ' }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'plan-ref-blank', { ...REQ, planRef: '  ' }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'asset-refs-not-array', { ...REQ, assetRefs: 'asset-v1' },
    adapter(infAbstain())),
  typedCase('typed-decision-request', 'asset-refs-item-invalid', { ...REQ, assetRefs: ['  '] },
    adapter(infAbstain())),
  typedCase('typed-decision-request', 'candidates-not-array',
    { ...REQ, candidates: { id: 'read', definition: 'read only' } }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'candidates-empty', { ...REQ, candidates: [] }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'candidates-item-null', { ...REQ, candidates: [null] },
    adapter(infAbstain())),
  typedCase('typed-decision-request', 'candidate-id-blank',
    { ...REQ, candidates: [{ id: '  ', definition: 'd' }] }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'candidate-definition-missing',
    { ...REQ, candidates: [{ id: 'read' }] }, adapter(infAbstain())),
  typedCase('typed-decision-request', 'duplicate-candidate-ids',
    { ...REQ, candidates: [{ id: 'read', definition: 'a' }, { id: 'read', definition: 'b' }] },
    adapter(infAbstain())),
  typedCase('typed-decision-request', 'context-undefined',
    { decisionId: 'preview', revision: 'v1', goal: 'preview', factsRef: 'facts-v1', planRef: 'plan-v1',
      assetRefs: ['asset-v1'], context: undefined,
      candidates: [{ id: 'read', definition: 'read only' }] },
    adapter(infAbstain())),
  // RV2-M02-4：缺 context 键——快照对缺失键原样放行（model-json.ts:81 只拒 undefined 值），
  // 在 :74 的 r.context===undefined（缺键读出 undefined）被拒；与 context-undefined 路径不同。
  typedCase('typed-decision-request', 'context-key-missing',
    { decisionId: 'preview', revision: 'v1', goal: 'preview', factsRef: 'facts-v1', planRef: 'plan-v1',
      assetRefs: ['asset-v1'], candidates: [{ id: 'read', definition: 'read only' }] },
    adapter(infAbstain())),
  typedCase('typed-decision-request', 'request-undefined', undefined, adapter(infAbstain())),
  typedCase('typed-decision-request', 'request-null', null, adapter(infAbstain())),
  typedCase('typed-decision-request', 'request-bytes-overflow',
    { ...REQ, context: { stock: 'x'.repeat(100) } },
    adapter(infAbstain(), { limits: { requestBytes: 64, responseBytes: 1024, timeoutMs: 2147483647 } })),
];

// ---------------------------------------------------------------- typed-decision-id (RV-M02-1)

// id()（standard-typed-decision.ts:45）三条件逐项边界：typeof string、trim 后非空（ECMAScript
// 空白集合：去 U+FEFF、不去 U+0085 与 U+001C–U+001F）、长度按 UTF-16 码元且量未裁剪的原串。
const EMOJI = '\u{1F642}';

const idCases = [
  // 构造期（adapter.id / revision / scoreSemantics）
  typedCase('typed-decision-id', 'adapter-id-512-emoji-ok', REQ,
    adapter(infAbstain(), { id: EMOJI.repeat(512) })),                       // UTF-16 1024，合法
  typedCase('typed-decision-id', 'adapter-id-513-emoji-invalid', REQ,
    adapter(infAbstain(), { id: EMOJI.repeat(513), noDecide: true })),       // UTF-16 1026，拒
  typedCase('typed-decision-id', 'adapter-id-bom-only-invalid', REQ,
    adapter(infAbstain(), { id: '\uFEFF', noDecide: true })),                // trim 后为空，拒
  typedCase('typed-decision-id', 'adapter-id-bom-wrapped-ok', REQ,
    adapter(infAbstain(), { id: '\uFEFFa\uFEFF' })),                         // trim 后非空、原串 3，合法
  typedCase('typed-decision-id', 'adapter-id-nel-only-ok', REQ,
    adapter(infAbstain(), { id: '\u0085' })),                                // ECMAScript trim 不去 NEL，合法
  typedCase('typed-decision-id', 'adapter-id-file-separator-only-ok', REQ,
    adapter(infAbstain(), { id: '\u001C' })),                                // 同上（U+001C 不在集合），合法
  typedCase('typed-decision-id', 'adapter-revision-trailing-spaces-1024-ok', REQ,
    adapter(infAbstain(), { revision: `a${' '.repeat(1023)}` })),            // 原串 1024，合法
  typedCase('typed-decision-id', 'adapter-revision-trailing-spaces-1025-invalid', REQ,
    adapter(infAbstain(), { revision: `a${' '.repeat(1024)}`, noDecide: true })), // 原串 1025，拒
  typedCase('typed-decision-id', 'adapter-score-semantics-bom-only-invalid', REQ,
    adapter(infAbstain(), { scoreSemantics: '\uFEFF', noDecide: true })),    // trim 后为空，拒
  typedCase('typed-decision-id', 'adapter-score-semantics-bom-wrapped-ok', REQ,
    adapter(infAbstain(), { scoreSemantics: '\uFEFFutility-v1\uFEFF' })),    // trim 后非空，合法
  // HYG2（CTRL-OBS-10）：`adapter.scoreSemantics !== undefined`（standard-typed-decision.ts:58）
  // 只豁免缺失；显式 null 是「已声明但非法」→ 构造即抛（Node v22.23.3 实测 T1；:60 的展开
  // 因 :58 先抛而不可达）。
  typedCase('typed-decision-id', 'adapter-score-semantics-null-invalid', REQ,
    adapter(infAbstain(), { scoreSemantics: null, noDecide: true })),        // 显式 null，拒
  // 请求期（decisionId / goal / 候选 id）
  typedCase('typed-decision-id', 'decision-id-512-emoji-ok',
    { ...REQ, decisionId: EMOJI.repeat(512) }, adapter(infAbstain())),       // UTF-16 1024，合法
  typedCase('typed-decision-id', 'decision-id-513-emoji-request-invalid',
    { ...REQ, decisionId: EMOJI.repeat(513) }, adapter(infAbstain())),       // UTF-16 1026，拒
  typedCase('typed-decision-id', 'decision-id-bom-wrapped-ok',
    { ...REQ, decisionId: '\uFEFFpreview\uFEFF' }, adapter(infAbstain())),   // 合法且原串进元数据
  typedCase('typed-decision-id', 'decision-id-trailing-spaces-1025-request-invalid',
    { ...REQ, decisionId: `a${' '.repeat(1024)}` }, adapter(infAbstain())),  // 原串 1025，拒
  typedCase('typed-decision-id', 'goal-bom-wrapped-ok',
    { ...REQ, goal: '\uFEFFpreview\uFEFF' }, adapter(infAbstain())),         // 合法且原串进投影
  typedCase('typed-decision-id', 'candidate-id-nel-only-ok',
    { ...REQ, candidates: [{ id: '\u0085', definition: 'd' }] },
    adapter(infChoice('\u0085'))),                                           // NEL 候选 id 合法并被接纳
];

// ---------------------------------------------------------------- registry

export const scenarios = [
  { name: 'typed-decision-valid', cases: validCases },
  { name: 'typed-decision-unknown', cases: unknownCases },
  { name: 'typed-decision-adapter', cases: adapterCases },
  { name: 'typed-decision-id', cases: idCases },
  { name: 'typed-decision-semantics', cases: semanticsCases },
  { name: 'typed-decision-effects', cases: effectsCases },
  { name: 'typed-decision-request', cases: requestCases },
];
