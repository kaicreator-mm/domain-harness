/** D02 TS reference scenarios for durable-operation.ts (Issue #1974, operation intent and
 * authoritative readback).
 *
 * Families: operation-intent (operationIntent), operation-classify (classifyOperation),
 * operation-route (attachDurableOperations + executeDurableOperation + operationUnknown),
 * operation-recovery (reply lost, then recovery reuses the original identity).
 *
 * The api is `dist/index.js` merged with the module-internal exports of `dist/durable-operation.js`
 * (operationIntent/classifyOperation/attachDurableOperations/operationUnknown are not re-exported
 * from index). Wire inputs stay declarative JSON data: `args[0]` is a dispatch key, the adapter and
 * runner are materialized from plain spec objects by `buildAdapter`/the runner closures below, and
 * the Python harness mirrors the same dispatch table 1:1 (`operation/_support.py`, next phase).
 * Adapters must be plain objects with own enumerable data properties because
 * DurableRebindManifest.declare snapshots them; the manifest is declared around the very adapter
 * object that is later passed to operationIntent (identity, not structure, is what
 * registeredOperationAdapter checks). Module-level WeakMap state in durable-operation.ts is keyed
 * per-case fresh root objects, so cases never observe each other. Call counting uses the built-in
 * `effect-counter` double (`fx`): `runner` counts runner invocations, `dispatch` counts dispatches.
 * Deterministic digests (sha256 hex over canonical JSON text) are projected verbatim so a/b records
 * and the Python replay compare byte-for-byte.
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const FX = { fx: { name: 'effect-counter' } };

// ---------------------------------------------------------------- doubles -> runtime values

const CLASSIFY_KINDS = {
  committed: 'committed',
  'no-effect': 'authoritative-no-effect',
  'never-committed': 'definitively-never-committed',
  'bogus-kind': 'fulfilled',
  'tamper-status': 'committed',
  'tamper-delete-value': 'committed',
  'tamper-reflect-delete': 'committed',
};

function buildCodec(spec) {
  const mode = spec.mode ?? 'identity';
  const ok = value => ({ kind: 'accepted', value });
  let encode = value => value;
  let decode = value => ok(value);
  if (mode === 'encode-throw') {
    encode = () => { throw new Error('PRIVATE'); };
  } else if (mode === 'encode-undefined') {
    encode = value => ({ ...value, bad: undefined });
  } else if (mode === 'decode-reject') {
    decode = () => ({ kind: 'rejected', code: 'OWNER_BUSY' });
  } else if (mode === 'decode-add-field') {
    decode = value => ok({ ...value, extra: 1 });
  } else if (mode === 'flip-after-two') {
    let calls = 0;
    encode = value => {
      calls += 1;
      return calls <= 2 ? value : { ...value, flipped: true };
    };
  }
  return { id: spec.id, version: spec.version, encode, decode };
}

function constantGetter(value, message) {
  if (typeof value === 'string') return () => value;
  return () => { throw new Error(message); };
}

function buildClassify(spec) {
  const mode = spec.mode ?? 'committed';
  const receipt = spec.receipt ?? 'receipt-1';
  return (original, observed) => {
    if (mode === 'throw') throw new Error('PRIVATE');
    if (mode === 'rejected') return { kind: 'rejected', code: spec.code ?? 'OWNER_UNPROVEN' };
    if (mode === 'unknown') {
      return { kind: 'accepted', value: { kind: 'unknown', operationId: original.original.operationId, code: spec.code ?? 'PROVIDER_UNKNOWN' } };
    }
    if (mode === 'unknown-kind') {
      // The classification VALUE carries kind 'unknown' while every other guard condition is
      // clean (operationId matches the original, receiptRef is a valid key): only the
      // `c.kind === 'unknown'` guard at durable-operation.ts:38 may fire — UNKNOWN must never
      // be packaged as an authoritative conclusion.
      return { kind: 'accepted', value: { kind: 'unknown', operationId: original.original.operationId, receiptRef: receipt } };
    }
    if (mode === 'wrong-id') {
      return { kind: 'accepted', value: { kind: 'committed', operationId: 'other-op-id', receiptRef: receipt } };
    }
    if (mode === 'tamper-status') {
      // snapshotOutcome freezes the shell: the first assignment throws in TS strict mode. Without
      // freezing, both writes succeed and would wrongly promote UNKNOWN to an accepted committed.
      observed.status = 'COMPLETE';
      observed.value = { remaining: 17 };
    }
    if (mode === 'tamper-delete-value') {
      // Strict-mode delete of a non-configurable frozen property throws TypeError.
      delete observed.value;
    }
    if (mode === 'tamper-reflect-delete') {
      // Reflect.deleteProperty instead returns false without throwing or changing the snapshot.
      Reflect.deleteProperty(observed, 'value');
    }
    return { kind: 'accepted', value: { kind: CLASSIFY_KINDS[mode], operationId: original.original.operationId, receiptRef: receipt } };
  };
}

function buildAdapter(spec) {
  const adapter = {
    providerId: spec.providerId,
    adapterId: spec.adapterId,
    adapterPin: spec.adapterPin,
    replay: spec.replay ?? 'never',
    resourceNamespace: constantGetter(spec.resourceNamespace, 'PRIVATE_NAMESPACE'),
    resourceKey: constantGetter(spec.resourceKey, 'PRIVATE_RESOURCE_KEY'),
    input: buildCodec(spec.input),
    descriptor: buildCodec(spec.descriptor),
    output: buildCodec(spec.output),
    makeReadback: spec.makeReadback === 'throw'
      ? () => { throw new Error('PRIVATE_READBACK'); }
      : ref => ({ original: ref, descriptor: { ...spec.descriptorValue } }),
    dispatch: async () => { throw new Error('PRIVATE_DISPATCH'); },
    readback: async () => { throw new Error('PRIVATE_READBACK_CALL'); },
    classify: buildClassify(spec.classify ?? {}),
  };
  if (spec.mutatePinTo !== undefined) {
    const stable = adapter.input.encode;
    adapter.input.encode = value => {
      adapter.adapterPin = spec.mutatePinTo;
      return stable(value);
    };
  }
  return adapter;
}

function declareManifest(api, spec, adapter) {
  if (spec.emptyManifest === true) return api.DurableRebindManifest.declare(() => {});
  return api.DurableRebindManifest.declare(registry => { registry.operation(adapter); });
}

// ---------------------------------------------------------------- dispatch table (mirrored in Python)

async function run(api, args, ctx) {
  const limits = api.defaultDurableStoreLimits();
  switch (args[0]) {
    case 'intent': {
      const [spec, rootId, occurrenceId, slot, input] = args.slice(1);
      const adapter = buildAdapter(spec);
      const manifest = declareManifest(api, spec, adapter);
      const subject = spec.passClone === true ? { ...adapter } : adapter;
      return api.operationIntent(manifest, rootId, occurrenceId, slot, input, subject, limits);
    }
    case 'intent-compare': {
      const [spec, tripleA, tripleB, input] = args.slice(1);
      const adapter = buildAdapter(spec);
      const manifest = declareManifest(api, spec, adapter);
      const project = triple => {
        const reply = api.operationIntent(manifest, triple[0], triple[1], triple[2], input, adapter, limits);
        if (reply.kind !== 'accepted') return { kind: reply.kind, code: reply.code };
        return {
          operationId: reply.value.ref.operationId,
          inputDigest: reply.value.ref.inputDigest,
          descriptorDigest: reply.value.descriptorDigest,
          descriptorCodec: reply.value.descriptorCodec,
        };
      };
      const a = project(tripleA);
      const b = project(tripleB);
      return {
        a,
        b,
        sameOperationId: a.operationId === b.operationId,
        sameInputDigest: a.inputDigest === b.inputDigest,
      };
    }
    case 'classify': {
      const [spec, originalSpec, outcome] = args.slice(1);
      const adapter = buildAdapter(spec);
      const seen = [];
      const classify = adapter.classify;
      adapter.classify = (original, observed) => {
        seen.push({ operationId: original.original.operationId, observed });
        return classify(original, observed);
      };
      const original = { original: originalSpec.ref, descriptor: originalSpec.descriptor };
      return { reply: api.classifyOperation(adapter, original, outcome, limits), seen };
    }
    case 'route-execute': {
      const [spec, runnerSpec, slot, input, executions] = args.slice(1);
      const adapter = buildAdapter(spec);
      const outcomes = runnerSpec.outcomes ?? [];
      let call = 0;
      const runner = async () => {
        ctx.doubles.fx.effect('runner');
        if (runnerSpec.dispatchEffect !== undefined) ctx.doubles.fx.effect(runnerSpec.dispatchEffect);
        const outcome = outcomes[Math.min(call, outcomes.length - 1)];
        call += 1;
        return outcome;
      };
      const root = { role: 'route-root' };
      api.attachDurableOperations(root, runner);
      const results = [];
      for (let index = 0; index < executions; index += 1) {
        results.push(await api.executeDurableOperation(root, slot, input, adapter));
      }
      return { results };
    }
    case 'route-unattached': {
      const [spec, slot, input] = args.slice(1);
      const root = { role: 'unattached-root' };
      return api.executeDurableOperation(root, slot, input, buildAdapter(spec));
    }
    case 'route-unknown-constant': {
      return api.operationUnknown();
    }
    case 'route-attach-twice': {
      // args[1] (adapter spec) rides the wire as fixture documentation; attaching only needs the runner.
      const runnerSpec = args[2];
      const runner = async () => runnerSpec.outcomes[0];
      const root = { role: 'attach-twice-root' };
      api.attachDurableOperations(root, runner);
      api.attachDurableOperations(root, runner);
      return { attached: true };
    }
    case 'route-detach': {
      const [spec, runnerSpec, slot, input] = args.slice(1);
      const adapter = buildAdapter(spec);
      const runner = async () => {
        ctx.doubles.fx.effect('runner');
        return runnerSpec.outcomes[0];
      };
      const root = { role: 'detach-root' };
      const detach = api.attachDurableOperations(root, runner);
      detach();
      detach();
      return { result: await api.executeDurableOperation(root, slot, input, adapter) };
    }
    case 'route-runner-throw': {
      const [spec, runnerSpec, slot, input] = args.slice(1);
      const adapter = buildAdapter(spec);
      const root = { role: 'runner-throw-root' };
      api.attachDurableOperations(root, async () => { throw new Error(runnerSpec.throwMessage); });
      return api.executeDurableOperation(root, slot, input, adapter);
    }
    case 'route-falsy-runner': {
      // `runner ?` at durable-operation.ts:55 is JS truthiness: a FALSY registered runner
      // (declarative `runnerSpec.falsy`, e.g. `false`) resolves to operationUnknown() exactly
      // like an unattached root, instead of calling it.
      const [spec, runnerSpec, slot, input] = args.slice(1);
      const adapter = buildAdapter(spec);
      const root = { role: 'falsy-runner-root' };
      api.attachDurableOperations(root, runnerSpec.falsy);
      return { result: await api.executeDurableOperation(root, slot, input, adapter) };
    }
    case 'recovery': {
      const [spec, rootId, occurrenceId, slot, input] = args.slice(1);
      const adapter = buildAdapter(spec);
      const manifest = api.DurableRebindManifest.declare(registry => { registry.operation(adapter); });
      const intents = [];
      const classifications = [];
      let call = 0;
      const runner = async (runnerSlot, runnerInput, runnerAdapter) => {
        ctx.doubles.fx.effect('runner');
        const intent = api.operationIntent(manifest, rootId, occurrenceId, runnerSlot, runnerInput, runnerAdapter, limits);
        if (intent.kind !== 'accepted') {
          classifications.push({ kind: 'intent-rejected', code: intent.code });
          return { status: 'FAILED', reason: { code: 'DH_INTENT_REJECTED', message: intent.code } };
        }
        intents.push({ operationId: intent.value.ref.operationId, inputDigest: intent.value.ref.inputDigest });
        call += 1;
        ctx.doubles.fx.effect('dispatch');
        const outcome = call === 1
          ? { status: 'UNKNOWN', reason: { code: 'COMMIT_UNKNOWN', message: 'provider reply lost' } }
          : { status: 'COMPLETE', value: { remaining: 17 } };
        const classification = api.classifyOperation(runnerAdapter, intent.value.descriptor, outcome, limits);
        classifications.push(classification);
        if (classification.kind === 'accepted') return { status: 'COMPLETE', value: classification.value.value };
        if (classification.kind === 'unknown') return api.operationUnknown();
        return { status: 'FAILED', reason: { code: classification.code, message: 'not authoritatively settled' } };
      };
      const root = { role: 'recovery-root' };
      api.attachDurableOperations(root, runner);
      const first = await api.executeDurableOperation(root, slot, input, adapter);
      const second = await api.executeDurableOperation(root, slot, input, adapter);
      return {
        first,
        second,
        operationIds: [intents[0].operationId, intents[1].operationId],
        inputDigests: [intents[0].inputDigest, intents[1].inputDigest],
        sameOperationId: intents[0].operationId === intents[1].operationId,
        sameInputDigest: intents[0].inputDigest === intents[1].inputDigest,
        classifications,
      };
    }
    default:
      throw new Error(`UNKNOWN_DISPATCH ${args[0]}`);
  }
}

// ---------------------------------------------------------------- shared fixtures

const SPEC = (over = {}) => ({
  providerId: 'prov-1',
  adapterId: 'adapter-1',
  adapterPin: 'pin-1',
  replay: 'never',
  input: { id: 'op-input-v1', version: 1, mode: 'identity' },
  descriptor: { id: 'op-desc-v1', version: 1, mode: 'identity' },
  output: { id: 'op-out-v1', version: 1, mode: 'identity' },
  resourceNamespace: 'ns-1',
  resourceKey: 'key-1',
  descriptorValue: { entity: 'ticket', op: 'create' },
  classify: { mode: 'committed', receipt: 'receipt-1' },
  ...over,
});

const ORIGINAL = (over = {}) => ({
  ref: {
    operationId: 'op-1',
    providerId: 'prov-1',
    resourceNamespace: 'ns-1',
    inputDigest: 'dig-1',
    resourceKey: 'key-1',
    operationSlot: 'slot-1',
    ...over.ref,
  },
  descriptor: over.descriptor ?? { entity: 'ticket', op: 'create' },
});

const AMOUNT_INPUT = { amount: 7 };
const oversizeOccurrence = 'x'.repeat(257);
const oversizeBlob = 'y'.repeat(70000);

// ---------------------------------------------------------------- case builders

const intentCase = (name, spec, rootId, occurrenceId, slot, input) => ({
  case: `operation-intent/${name}`,
  input: [E('intent'), E(spec), E(rootId), E(occurrenceId), E(slot), E(input)],
  run,
});
const compareCase = (name, spec, tripleA, tripleB, input) => ({
  case: `operation-intent/${name}`,
  input: [E('intent-compare'), E(spec), E(tripleA), E(tripleB), E(input)],
  run,
});
const classifyCase = (name, spec, original, outcome) => ({
  case: `operation-classify/${name}`,
  input: [E('classify'), E(spec), E(original), E(outcome)],
  run,
});
const routeCase = (name, key, args, doubles, family = 'operation-route') => ({
  case: `${family}/${name}`,
  input: [E(key), ...args.map(item => E(item))],
  doubles,
  run,
});
const recoveryCase = (name, spec, rootId, occurrenceId, slot, input) => ({
  case: `operation-recovery/${name}`,
  input: [E('recovery'), E(spec), E(rootId), E(occurrenceId), E(slot), E(input)],
  doubles: FX,
  run,
});

// ---------------------------------------------------------------- operation-intent (26)

const intentCases = [
  intentCase('success-full-projection', SPEC(), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  compareCase('same-triple-same-operation-id', SPEC(),
    ['run-1', 'occ-1', 'slot-1'], ['run-1', 'occ-1', 'slot-1'], AMOUNT_INPUT),
  compareCase('different-slot-different-operation-id', SPEC(),
    ['run-1', 'occ-1', 'slot-1'], ['run-1', 'occ-1', 'slot-2'], AMOUNT_INPUT),
  compareCase('different-root-id-different-operation-id', SPEC(),
    ['run-1', 'occ-1', 'slot-1'], ['run-2', 'occ-1', 'slot-1'], AMOUNT_INPUT),
  compareCase('different-occurrence-id-different-operation-id', SPEC(),
    ['run-1', 'occ-1', 'slot-1'], ['run-1', 'occ-2', 'slot-1'], AMOUNT_INPUT),
  intentCase('unicode-value-byte-digest', SPEC(), 'run-1', 'occ-1', 'slot-1', { label: '值' }),
  intentCase('adapter-not-registered', SPEC({ passClone: true }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('manifest-without-operation-entry', SPEC({ emptyManifest: true }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('blank-root-id', SPEC(), '   ', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('nul-byte-in-slot', SPEC(), 'run-1', 'occ-1', 'slot\0-1', AMOUNT_INPUT),
  intentCase('oversize-occurrence-id', SPEC(), 'run-1', oversizeOccurrence, 'slot-1', AMOUNT_INPUT),
  intentCase('non-string-root-id', SPEC(), 7, 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('key-check-precedes-input-encode', SPEC({ input: { id: 'op-input-v1', version: 1, mode: 'encode-throw' } }),
    'run-1', 'occ-1', '   ', AMOUNT_INPUT),
  intentCase('input-encode-throws', SPEC({ input: { id: 'op-input-v1', version: 1, mode: 'encode-throw' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('input-encode-undefined-field', SPEC({ input: { id: 'op-input-v1', version: 1, mode: 'encode-undefined' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('input-decode-rejected', SPEC({ input: { id: 'op-input-v1', version: 1, mode: 'decode-reject' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('input-decode-re-encode-mismatch', SPEC({ input: { id: 'op-input-v1', version: 1, mode: 'decode-add-field' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('blank-resource-namespace', SPEC({ resourceNamespace: '   ' }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('nul-byte-in-resource-key', SPEC({ resourceKey: 'key\0-1' }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('resource-namespace-throws', SPEC({ resourceNamespace: { mode: 'throw' } }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('make-readback-throws', SPEC({ makeReadback: 'throw' }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('unstable-re-encode-pin-mismatch', SPEC({ input: { id: 'op-input-v1', version: 1, mode: 'flip-after-two' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('adapter-mutated-mid-flight', SPEC({ mutatePinTo: 'pin-2' }), 'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('descriptor-encode-throws', SPEC({ descriptor: { id: 'op-desc-v1', version: 1, mode: 'encode-throw' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('descriptor-decode-rejected', SPEC({ descriptor: { id: 'op-desc-v1', version: 1, mode: 'decode-reject' } }),
    'run-1', 'occ-1', 'slot-1', AMOUNT_INPUT),
  intentCase('input-oversize-bound-exceeded', SPEC(), 'run-1', 'occ-1', 'slot-1', { blob: oversizeBlob }),
];

// ---------------------------------------------------------------- operation-classify (16; +1 appended guard case at file end, see scenarios export)

const CLASSIFY_OUTCOME = { status: 'COMPLETE', value: { remaining: 17 } };

const classifyCases = [
  classifyCase('committed-complete-success', SPEC(), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('authoritative-no-effect-success', SPEC({ classify: { mode: 'no-effect' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('definitively-never-committed-success', SPEC({ classify: { mode: 'never-committed' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('wrong-operation-id-unknown', SPEC({ classify: { mode: 'wrong-id' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('unknown-observation-unknown', SPEC({ classify: { mode: 'unknown' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('blank-receipt-ref-unknown', SPEC({ classify: { mode: 'committed', receipt: '   ' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('nul-receipt-ref-unknown', SPEC({ classify: { mode: 'committed', receipt: 'r\0-1' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('failed-outcome-unknown', SPEC(), ORIGINAL(),
    { status: 'FAILED', reason: { code: 'PROVIDER_DOWN', message: 'dispatch failed' } }),
  classifyCase('unknown-outcome-dispatch-not-evidence', SPEC(), ORIGINAL(),
    { status: 'UNKNOWN', reason: { code: 'COMMIT_UNKNOWN', message: 'lost', extra: 'x' } }),
  classifyCase('malformed-outcome-missing-value-unknown', SPEC(), ORIGINAL(), { status: 'COMPLETE' }),
  classifyCase('adapter-rejected-passthrough', SPEC({ classify: { mode: 'rejected', code: 'OWNER_UNPROVEN' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('adapter-throw-unknown', SPEC({ classify: { mode: 'throw' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('output-encode-throws-codec-invalid', SPEC({ output: { id: 'op-out-v1', version: 1, mode: 'encode-throw' } }),
    ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('output-decode-mismatch-codec-invalid', SPEC({ output: { id: 'op-out-v1', version: 1, mode: 'decode-add-field' } }),
    ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('bogus-kind-passes-through', SPEC({ classify: { mode: 'bogus-kind' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  classifyCase('complete-undefined-value-output-invalid', SPEC(), ORIGINAL(), { status: 'COMPLETE', value: undefined }),
];

// ---------------------------------------------------------------- operation-route (10)

const COMPLETE_OUTCOME = { status: 'COMPLETE', value: { remaining: 17 } };

const routeCases = [
  routeCase('unknown-without-runner', 'route-unattached', [SPEC(), 'slot-1', AMOUNT_INPUT]),
  routeCase('operation-unknown-constant', 'route-unknown-constant', []),
  routeCase('complete-two-calls-runner-counted', 'route-execute',
    [SPEC(), { outcomes: [COMPLETE_OUTCOME] }, 'slot-1', AMOUNT_INPUT, 2], FX),
  routeCase('reject-passthrough', 'route-execute',
    [SPEC(), { outcomes: [{ status: 'REJECT', reason: { code: 'DENIED', message: 'rejected by host policy' } }] }, 'slot-1', AMOUNT_INPUT, 1], FX),
  routeCase('ask-passthrough', 'route-execute',
    [SPEC(), { outcomes: [{ status: 'ASK', reason: { code: 'NEEDS_INPUT', message: 'ask the user' } }] }, 'slot-1', AMOUNT_INPUT, 1], FX),
  routeCase('wait-passthrough', 'route-execute',
    [SPEC(), { outcomes: [{ status: 'WAIT', reason: { code: 'EVENT_PENDING', message: 'waiting for event' } }] }, 'slot-1', AMOUNT_INPUT, 1], FX),
  routeCase('failed-passthrough', 'route-execute',
    [SPEC(), { outcomes: [{ status: 'FAILED', reason: { code: 'PROVIDER_DOWN', message: 'provider failed' } }] }, 'slot-1', AMOUNT_INPUT, 1], FX),
  routeCase('attach-twice-throws-scope-error', 'route-attach-twice', [SPEC(), { outcomes: [COMPLETE_OUTCOME] }]),
  routeCase('detach-hook-restores-unknown', 'route-detach', [SPEC(), { outcomes: [COMPLETE_OUTCOME] }, 'slot-1', AMOUNT_INPUT], FX),
  routeCase('runner-throw-surfaces', 'route-runner-throw', [SPEC(), { throwMessage: 'PRIVATE_RUNNER' }, 'slot-1', AMOUNT_INPUT]),
];

// ---------------------------------------------------------------- operation-recovery (2)

const recoveryCases = [
  recoveryCase('reply-lost-then-authoritative-recovery', SPEC(), 'run-1', 'occ-1', 'reservation', AMOUNT_INPUT),
  // dispatch-alone-never-completes uses the route-execute dispatcher with a dispatch effect marker;
  // it lives in the recovery family because it pins "dispatch success alone never yields COMPLETE".
  routeCase('dispatch-alone-never-completes', 'route-execute',
    [SPEC(), {
      outcomes: [{ status: 'UNKNOWN', reason: { code: 'COMMIT_UNKNOWN', message: 'provider reply lost' } }],
      dispatchEffect: 'dispatch',
    }, 'slot-1', AMOUNT_INPUT, 1], FX, 'operation-recovery'),
];

export const scenarios = [
  { name: 'operation-intent', cases: intentCases },
  { name: 'operation-classify', cases: classifyCases },
  { name: 'operation-route', cases: routeCases },
  { name: 'operation-recovery', cases: recoveryCases },
  // Protocol A′/B′ append (review round: `c.kind === 'unknown'` guard coverage gap): the
  // adapter-kind-unknown case is a trailing block of the same operation-classify family so the
  // re-record appends exactly one line at the FILE end and the original 54 records keep their
  // exact byte order (case id, scenario field and family accounting all stay consistent).
  { name: 'operation-classify', cases: [
    classifyCase('adapter-kind-unknown',
      SPEC({ classify: { mode: 'unknown-kind', receipt: 'receipt-1' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  ] },
  // Protocol A″/B″ append (second review round: `runner ?` truthiness coverage): same
  // trailing-block pattern — one more line at the file end, everything before byte-identical.
  { name: 'operation-route', cases: [
    routeCase('falsy-runner-unknown', 'route-falsy-runner',
      [SPEC(), { falsy: false }, 'slot-1', AMOUNT_INPUT]),
  ] },
  // Protocol A‴/B‴ append (independent-review RV-D02-1): frozen snapshot tamper forms. Keep all
  // 56 earlier records byte-identical and append these three operation-classify records at EOF.
  { name: 'operation-classify', cases: [
    classifyCase('adapter-tamper-status-unknown-outcome',
      SPEC({ classify: { mode: 'tamper-status', receipt: 'receipt-1' } }), ORIGINAL(),
      { status: 'UNKNOWN', reason: { code: 'COMMIT_UNKNOWN', message: 'lost' } }),
    classifyCase('adapter-tamper-delete-value',
      SPEC({ classify: { mode: 'tamper-delete-value', receipt: 'receipt-1' } }), ORIGINAL(), CLASSIFY_OUTCOME),
    classifyCase('adapter-tamper-reflect-delete-value',
      SPEC({ classify: { mode: 'tamper-reflect-delete', receipt: 'receipt-1' } }), ORIGINAL(), CLASSIFY_OUTCOME),
  ] },
];
