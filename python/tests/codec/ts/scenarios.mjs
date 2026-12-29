/** D01 (Issue #1975) TS reference scenarios for the durable contract surfaces:
 * durable-contract.ts, durable-codec.ts, durable-artifact.ts (TS baseline 7775242a).
 *
 * Families: codec-contract (DurableReply channel + the full closed DurableErrorCode set),
 * codec-canonical (canonicalDurableJson byte-level rules), codec-digest (durableDigest, policy
 * digest, decodePolicy), codec-pin (snapshotDefinitionPin/definitionPinDigest), codec-limits
 * (defaultDurableStoreLimits/resolveDurableLimits/intersectDurableLimits), codec-value
 * (encodeDurableValue/decodeDurableValue), codec-rebind (DurableRebindManifest declare/inspect/
 * lookups), codec-definition (definition digest + bindDurableDefinition), codec-artifact
 * (artifactIdentity/attachDurableArtifacts/validateArtifactReference).
 *
 * Declarative specs travel in `input` as TV data; `run` materializes the same object graph on both
 * ends. Callback-bearing fixtures (codecs, wait sources, memory domains, operation adapters, slots,
 * capabilities, definitions) are built by the mirroring helpers below; a Python replay mirrors each
 * helper 1:1 from the same spec. Unrepresentable results (objects holding functions, WeakMap-backed
 * identities) are projected to plain data before returning; reference-identity checks are projected
 * as booleans via `===`. No clock or random source is consumed anywhere in these surfaces, so
 * recordings are deterministic without fake-clock/fake-ids doubles. This source file is ASCII-only;
 * non-ASCII fixture text is written with escape sequences.
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = [];

// ---------------------------------------------------------------- shared data / materializers

/** DurableErrorCode members in durable-contract.ts:18-23 declaration order. */
const CODES = [
  'INVALID_DEFINITION', 'PIN_MISMATCH', 'CODEC_INVALID', 'BOUND_EXCEEDED', 'SCOPE_DENIED',
  'REVISION_CONFLICT', 'OWNER_UNPROVEN', 'OWNER_BUSY', 'STALE_EPOCH', 'CONTROL_STOPPED',
  'WAIT_MISMATCH', 'WAIT_EXPIRED', 'CONFLICT_ACTIVE', 'STORE_UNADMITTED', 'STORE_CORRUPT',
  'STORE_IO', 'STORE_BUSY', 'COMMIT_UNKNOWN', 'RESTORE_UNPROVEN', 'PROVIDER_UNKNOWN',
  'MODEL_UNKNOWN', 'ARTIFACT_STALE', 'CLOCK_UNPROVEN', 'DEADLINE_EXPIRED', 'BUDGET_EXHAUSTED',
];
const kebab = name => name.toLowerCase().replace(/_/gu, '-');
const LOG_FX = { log: { name: 'recording-log' }, fx: { name: 'effect-counter' } };
const DEFAULT_BOUNDS = { maxDepth: 64, maxJsonItems: 16384, maxKeyBytes: 256 };
const boundsInput = () => [E(DEFAULT_BOUNDS), E(1000)];
const NUL = String.fromCharCode(0);
const CJK_TWO = '\u7f05\u7538';
const CJK_ONE = '\u4e2d';
const ASTRAL_ONE = '\ud83d\ude42';
const ASTRAL_TWO = '\ud83d\udca9';
const BMP_MAX = '\uffff';

/** Rebuild a DurableReply as a plain projection (accepted values must already be plain data). */
const reply = r => (r.kind === 'accepted' ? { kind: 'accepted', value: r.value } : { kind: r.kind, code: r.code });
/** Frozen limits/pin objects are plain data; spread into a fresh normal object for TV. */
const plain = value => ({ ...value });
const identityCodec = api => ({ id: 'string-v1', version: 1, encode: v => v, decode: v => (typeof v === 'string' ? api.accepted(v) : api.rejected('CODEC_INVALID')) });

const codecFromSpec = (api, spec) => {
  switch (spec.$codec) {
    case 'identity-str':
      return { id: spec.id, version: spec.version, encode: v => v, decode: v => (typeof v === 'string' ? api.accepted(v) : api.rejected('CODEC_INVALID')) };
    case 'identity-int':
      return { id: spec.id, version: spec.version, encode: v => v, decode: v => (typeof v === 'number' && Number.isInteger(v) ? api.accepted(v) : api.rejected('CODEC_INVALID')) };
    case 'bigint':
      return { id: spec.id, version: spec.version, encode: v => v.toString(), decode: v => (typeof v === 'string' && /^-?\d+$/u.test(v) ? api.accepted(BigInt(v)) : api.rejected('CODEC_INVALID')) };
    case 'str2num':
      return { id: spec.id, version: spec.version, encode: v => (typeof v === 'number' ? String(v) : v), decode: v => (typeof v === 'string' && /^-?\d+$/u.test(v) ? api.accepted(Number(v)) : api.rejected('CODEC_INVALID')) };
    case 'decode-double':
      return { id: spec.id, version: spec.version, encode: v => v, decode: v => (typeof v === 'number' ? api.accepted(v * 2) : api.rejected('CODEC_INVALID')) };
    case 'encode-throw':
      return { id: spec.id, version: spec.version, encode: () => { throw new Error(spec.message ?? 'CODEC_BOOM'); }, decode: v => api.accepted(v) };
    case 'decode-throw':
      return { id: spec.id, version: spec.version, encode: v => v, decode: () => { throw new Error(spec.message ?? 'DEC_BOOM'); } };
    case 'decode-reject':
      return { id: spec.id, version: spec.version, encode: v => v, decode: () => api.rejected('CODEC_INVALID') };
    case 'encode-nonfinite':
      return { id: spec.id, version: spec.version, encode: () => Number.NaN, decode: v => api.accepted(v) };
    default:
      throw new Error(`UNKNOWN_CODEC_SPEC ${spec.$codec}`);
  }
};

const waitFromSpec = (api, ctx, spec) => ({
  id: spec.id,
  pin: spec.pin,
  codec: codecFromSpec(api, spec.codec),
  verify: async event => {
    ctx.doubles.fx?.effect('verify');
    ctx.doubles.log?.log('verify', { waitId: event.waitId, eventId: event.eventId, correlation: event.correlation });
    if (spec.verify === 'accept-current') {
      return api.accepted({ value: event.payload, sourceRevision: 'rev-1', evidenceRef: 'ev-1' });
    }
    return api.rejected('SCOPE_DENIED');
  },
});

const memoryFromSpec = (api, ctx, spec) => {
  const fields = {};
  for (const field of spec.fields) {
    fields[field.key] = {
      codec: codecFromSpec(api, field.codec),
      scopes: field.scopes,
      maxEntries: field.maxEntries,
      retentionMs: field.retentionMs,
      confirm: candidate => {
        ctx.doubles.fx?.effect('confirm');
        if (field.confirm === 'accept-value') {
          const source = candidate.provenance.length > 0 ? candidate.provenance[0] : { sourceId: 's', revision: 'r', scope: { kind: 'app', id: 'a' } };
          return api.accepted({ value: candidate.value, confirmation: { status: 'confirmed', source } });
        }
        return api.rejected('SCOPE_DENIED');
      },
    };
  }
  return { id: spec.id, pin: spec.pin, fields };
};

const operationFromSpec = (api, ctx, spec) => ({
  providerId: spec.providerId,
  adapterId: spec.adapterId,
  adapterPin: spec.adapterPin,
  resourceNamespace: () => 'catalog',
  input: codecFromSpec(api, { $codec: 'identity-str', id: 'op-input', version: 1 }),
  descriptor: codecFromSpec(api, { $codec: 'identity-str', id: 'op-descriptor', version: 1 }),
  output: codecFromSpec(api, { $codec: 'identity-str', id: 'op-output', version: 1 }),
  makeReadback: (_ref, input) => input,
  resourceKey: input => input,
  replay: spec.replay,
  dispatch: async (_ref, input) => ({ status: 'COMPLETE', value: input }),
  readback: async original => ({ status: 'COMPLETE', value: original.descriptor }),
  classify: original => {
    ctx.doubles.fx?.effect('classify');
    if (spec.classify === 'unknown-provider') {
      return api.accepted({ kind: 'unknown', operationId: original.original.operationId, code: 'PROVIDER_UNKNOWN' });
    }
    return api.rejected('CODEC_INVALID');
  },
});

const slotFromSpec = (api, spec) => api.createWorkflowSlot(spec.slotId, spec.accepts === 'any' ? () => true : value => typeof value === 'string');

const pinnedOf = (id, packageId, digestHex) => ({
  definitionId: id, version: '1', packageId, packageDigest: 'a'.repeat(64),
  schemaVersion: 1, codecId: 'string-v1', codecVersion: 1, codecManifestDigest: digestHex,
});

/** Minimal durable workflow definition fixture: one codec, one continuation, no memory fields. */
const defFromSpec = (api, spec, manifest) => {
  const codec = codecFromSpec(api, { $codec: 'identity-str', id: 'string-v1', version: 1 });
  const def = {
    pin: pinnedOf(spec.definitionId, spec.packageId ?? 'public-fixture', '0'.repeat(64)),
    input: codec, state: codec, output: codec, memory: {}, manifest,
    limits: { maxCalls: 10, maxSteps: 10, maxDepth: 4 },
    control: () => ({
      limits: { maxWork: 1000, maxActiveMs: 1000, maxSettlementMs: 100, maxNoProgress: 10, maxEvents: 100, maxActiveScopes: 4 },
      knowledge: { current: () => ({ epoch: 0, context: { scope: 'fixture', revisions: new Map() } }), equal: (_k, a, b) => a === b, maxItems: 10 },
      current: () => true,
    }),
    completion: {
      goal: spec.goal ?? spec.definitionId,
      requiredKnowledge: spec.requiredKnowledge ?? [],
      terminalReads: spec.terminalReads ?? 0,
      validate: () => ({ status: 'COMPLETE', value: undefined }),
      ...(spec.withObserve ? { observe: () => ({}) } : {}),
    },
    initialize: v => ({ next: 'go', state: v }),
    continuations: spec.continuations === 'sync'
      ? { go: () => ({ kind: 'complete', outcome: { status: 'COMPLETE', value: 1 } }) }
      : { go: async () => ({ kind: 'complete', outcome: { status: 'COMPLETE', value: 1 } }) },
  };
  if (spec.durableLimits !== undefined) def.durableLimits = spec.durableLimits;
  if (spec.limits !== undefined) def.limits = spec.limits;
  if (spec.operationRecovery !== undefined) def.operationRecovery = spec.operationRecovery;
  return def;
};

/** Two-pass digest: describe with a placeholder pin digest, then patch the pin in place. */
const defWithDigest = (api, spec, manifest, limits) => {
  const def = defFromSpec(api, spec, manifest);
  def.pin.codecManifestDigest = api.definitionManifestDigest(def, limits).value;
  return def;
};

const projBound = bound => (bound.kind === 'accepted'
  ? { kind: 'accepted', pin: plain(bound.value.pin), key: bound.value.key, limits: plain(bound.value.limits), current: bound.value.current() }
  : { kind: bound.kind, code: bound.code });

/** Values a Python replay cannot build from plain TV (non-plain prototypes, proxies, accessors). */
const EXOTIC = {
  proxy: () => new Proxy({}, {}),
  loop: () => { const o = {}; o.self = o; return o; },
  accessor: () => { const o = {}; Object.defineProperty(o, 'x', { get: () => 1, enumerable: true }); return o; },
  'non-enum': () => { const o = {}; Object.defineProperty(o, 'x', { value: 1, enumerable: false }); return o; },
  'proto-object': () => { const o = Object.create({ inherited: 1 }); o.own = 2; return o; },
  'class-instance': () => new (class Thing { constructor() { this.a = 1; } })(),
  'array-extra-key': () => { const a = [1, 2]; a.extra = 3; return a; },
  'array-symbol': () => { const a = [1]; a[Symbol('s')] = 1; return a; },
  'big-holey': () => new Array(100000000),
  'symbol-root': () => Symbol('s'),
  sparse: () => { const a = new Array(3); a[2] = 1; return a; },
};
const exotic = name => {
  const build = EXOTIC[name];
  if (!build) throw new Error(`UNKNOWN_EXOTIC ${name}`);
  return build();
};

const limitsWith = (api, overrides) => ({ ...api.defaultDurableStoreLimits(), ...overrides });

/** resolveDurableLimits with the module defaults as base; level defaults to 'store'. */
const resolveRun = (api, a) => reply(api.resolveDurableLimits(a[0], api.defaultDurableStoreLimits(), a.length > 1 ? a[1] : 'store'));
const cross = (name, overrides) => ({
  case: `codec-limits/cross-${name}`,
  input: [E(overrides)],
  run: resolveRun,
});

// ---------------------------------------------------------------- families

/** codec-contract: the result channel and the full closed DurableErrorCode set. */
const replyFamily = {
  name: 'codec-contract',
  cases: [
    {
      case: 'codec-contract/accepted-value',
      input: [E('payload-1')],
      run: (api, args) => reply(api.accepted(args[0])),
    },
    {
      case: 'codec-contract/code-list',
      input: [],
      run: api => CODES.map(code => reply(api.rejected(code))),
    },
    ...CODES.map(code => ({
      case: `codec-contract/rejected-${kebab(code)}`,
      input: [E(code)],
      run: (api, args) => reply(api.rejected(args[0])),
    })),
  ],
};

/** codec-canonical: every canonicalDurableJson rule, byte-exact on the accepted side. */
const canonicalFamily = {
  name: 'codec-canonical',
  cases: [
    { case: 'codec-canonical/null-root', input: [E(null), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/bool-true', input: [E(true), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/bool-false', input: [E(false), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/num-zero', input: [E(0), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/num-negative', input: [E(-12.5), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/num-exponent', input: [E(1e21), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/num-small-exponent', input: [E(1e-7), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/num-max-safe', input: [E(9007199254740991), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/num-two-power-53', input: [E({ $num: '9007199254740992' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(Number(a[0].$num), a[1], a[2])) },
    { case: 'codec-canonical/string-cjk', input: [E(CJK_TWO), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    {
      case: 'codec-canonical/string-escapes',
      input: [...boundsInput()],
      run: (api, a) => {
        const text = `${NUL}${String.fromCharCode(31)}\t"\\${String.fromCharCode(127)}${String.fromCharCode(0xd800)}${CJK_ONE}`;
        return reply(api.canonicalDurableJson(text, a[0], a[1]));
      },
    },
    { case: 'codec-canonical/string-astral', input: [E(`${ASTRAL_ONE}${ASTRAL_TWO}`), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/empty-object', input: [E({}), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/empty-array', input: [E([]), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/nested-mixed', input: [E({ z: [1, { b: [], a: null }], a: true }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/obj-key-sort-basic', input: [E({ b: 2, a: 1, c: 3 }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/obj-key-sort-numeric-like', input: [{ t: 'obj', v: [['2', E(1)], ['10', E(2)], ['1', E(3)]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/obj-key-sort-nul', input: [{ t: 'obj', v: [[`a${NUL}`, E(1)], ['ab', E(2)], ['a', E(3)]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/obj-key-sort-astral', input: [{ t: 'obj', v: [['a', E(1)], [ASTRAL_ONE, E(2)], [BMP_MAX, E(3)], ['z', E(4)]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/obj-key-sort-astral-pair', input: [{ t: 'obj', v: [[ASTRAL_ONE, E(1)], [ASTRAL_TWO, E(2)]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/obj-key-sort-cjk', input: [{ t: 'obj', v: [[CJK_TWO, E(1)], [CJK_ONE, E(2)], ['a', E(3)]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/array-of-objects', input: [E([{ b: 1, a: 2 }]), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/own-proto-key', input: [{ t: 'obj', v: [['__proto__', E(1)]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-prototype-key', input: [E({ prototype: 1 }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-constructor-key', input: [E({ constructor: 1 }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-negative-zero', input: [{ t: 'num', v: '8000000000000000' }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-nan', input: [{ t: 'num', v: '7ff8000000000000' }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-infinity', input: [{ t: 'num', v: '7ff0000000000000' }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-nested-infinity', input: [{ t: 'obj', v: [['x', { t: 'num', v: 'fff0000000000000' }]] }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-bigint', input: [{ t: 'int', v: '1' }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-date', input: [{ t: 'date', v: '0' }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-undefined-root', input: [{ t: 'undef', v: null }, ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/reject-sparse-array', input: [E({ $v: 'sparse' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-cycle', input: [E({ $v: 'loop' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-proxy', input: [E({ $v: 'proxy' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-accessor', input: [E({ $v: 'accessor' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-non-enumerable', input: [E({ $v: 'non-enum' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-inherited-proto', input: [E({ $v: 'proto-object' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-class-instance', input: [E({ $v: 'class-instance' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-array-extra-key', input: [E({ $v: 'array-extra-key' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-array-symbol', input: [E({ $v: 'array-symbol' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-holey-big-array', input: [E({ $v: 'big-holey' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    { case: 'codec-canonical/reject-symbol-root', input: [E({ $v: 'symbol-root' }), ...boundsInput()], run: (api, a) => reply(api.canonicalDurableJson(exotic(a[0].$v), a[1], a[2])) },
    {
      case: 'codec-canonical/proto-null-object',
      input: [...boundsInput()],
      run: (api, a) => {
        const o = Object.create(null);
        o.b = 1;
        o.a = 2;
        return reply(api.canonicalDurableJson(o, a[0], a[1]));
      },
    },
    { case: 'codec-canonical/depth-exact-two', input: [E([[1]]), E({ ...DEFAULT_BOUNDS, maxDepth: 2 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/depth-over-two', input: [E([[[1]]]), E({ ...DEFAULT_BOUNDS, maxDepth: 2 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/depth-over-one', input: [E([[1]]), E({ ...DEFAULT_BOUNDS, maxDepth: 1 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/depth-zero-bound-invalid', input: [E(1), E({ ...DEFAULT_BOUNDS, maxDepth: 0 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/items-object-exact', input: [E({ a: 1, b: 2, c: 3 }), E({ ...DEFAULT_BOUNDS, maxJsonItems: 4 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/items-object-over', input: [E({ a: 1, b: 2, c: 3 }), E({ ...DEFAULT_BOUNDS, maxJsonItems: 3 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/items-array-exact', input: [E([1, 2, 3, 4, 5]), E({ ...DEFAULT_BOUNDS, maxJsonItems: 6 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/items-array-over', input: [E([1, 2, 3, 4, 5]), E({ ...DEFAULT_BOUNDS, maxJsonItems: 5 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/key-bytes-exact', input: [E({ '12345': 1 }), E({ ...DEFAULT_BOUNDS, maxKeyBytes: 5 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/key-bytes-over', input: [E({ '12345': 1 }), E({ ...DEFAULT_BOUNDS, maxKeyBytes: 4 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/key-bytes-cjk-three', input: [{ t: 'obj', v: [[CJK_ONE, E(1)]] }, E({ ...DEFAULT_BOUNDS, maxKeyBytes: 3 }), E(1000)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/text-bytes-exact', input: [E('ab'), E(DEFAULT_BOUNDS), E(4)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/text-bytes-over', input: [E('ab'), E(DEFAULT_BOUNDS), E(3)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/output-bytes-exact', input: [E({ a: 'b' }), E(DEFAULT_BOUNDS), E(9)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/output-bytes-over', input: [E({ a: 'b' }), E(DEFAULT_BOUNDS), E(8)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/bounds-float-max-bytes', input: [E(1), E(DEFAULT_BOUNDS), E(1.5)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/bounds-zero-max-bytes', input: [E(1), E(DEFAULT_BOUNDS), E(0)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
    { case: 'codec-canonical/bounds-max-bytes-over-two-power-53', input: [E(1), E(DEFAULT_BOUNDS), E({ $num: '9007199254740992' })], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], Number(a[2].$num))) },
    { case: 'codec-canonical/bounds-max-bytes-at-two-power-53-minus-one', input: [E(1), E(DEFAULT_BOUNDS), E(9007199254740991)], run: (api, a) => reply(api.canonicalDurableJson(a[0], a[1], a[2])) },
  ],
};

/** codec-digest: deterministic digests and the decodePolicy corruption matrix. */
const digestFamily = {
  name: 'codec-digest',
  cases: [
    { case: 'codec-digest/empty-text', input: [E('')], run: (api, a) => ({ digest: api.durableDigest(a[0]) }) },
    { case: 'codec-digest/utf8-text', input: [E(`${CJK_TWO}a${ASTRAL_ONE}`)], run: (api, a) => ({ digest: api.durableDigest(a[0]) }) },
    { case: 'codec-digest/canonical-policy-defaults', input: [], run: api => ({ text: api.canonicalPolicy(api.defaultDurableStoreLimits()) }) },
    { case: 'codec-digest/policy-digest-defaults', input: [], run: api => ({ digest: api.policyDigest(api.defaultDurableStoreLimits()) }) },
    {
      case: 'codec-digest/policy-digest-override',
      input: [E({ maxRecordBytes: 32768, maxReturnItems: 100 })],
      run: (api, a) => {
        const resolved = api.resolveDurableLimits(a[0], api.defaultDurableStoreLimits(), 'store');
        return resolved.kind === 'accepted' ? { digest: api.policyDigest(resolved.value) } : reply(resolved);
      },
    },
    { case: 'codec-digest/decode-defaults-ok', input: [], run: api => { const p = api.defaultDurableStoreLimits(); return reply(api.decodePolicy(api.canonicalPolicy(p), api.policyDigest(p))); } },
    {
      case: 'codec-digest/decode-value-full',
      input: [E({ maxRecordBytes: 32768, maxReturnItems: 100 })],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const resolved = api.resolveDurableLimits(a[0], p, 'store');
        if (resolved.kind !== 'accepted') return reply(resolved);
        return reply(api.decodePolicy(api.canonicalPolicy(resolved.value), api.policyDigest(resolved.value)));
      },
    },
    { case: 'codec-digest/decode-wrong-digest', input: [], run: api => { const p = api.defaultDurableStoreLimits(); return reply(api.decodePolicy(api.canonicalPolicy(p), '0'.repeat(64))); } },
    { case: 'codec-digest/decode-reordered-keys', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const o = JSON.parse(api.canonicalPolicy(p)); const reversed = {}; for (const k of Object.keys(o).reverse()) reversed[k] = o[k]; return reply(api.decodePolicy(JSON.stringify(reversed), api.policyDigest(p))); } },
    { case: 'codec-digest/decode-spaced', input: [], run: api => { const p = api.defaultDurableStoreLimits(); return reply(api.decodePolicy(JSON.stringify(JSON.parse(api.canonicalPolicy(p)), null, 1), api.policyDigest(p))); } },
    { case: 'codec-digest/decode-missing-key', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const o = JSON.parse(api.canonicalPolicy(p)); delete o.maxRuns; return reply(api.decodePolicy(JSON.stringify(o), api.policyDigest(p))); } },
    { case: 'codec-digest/decode-extra-key', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const o = JSON.parse(api.canonicalPolicy(p)); o.zz = 1; return reply(api.decodePolicy(JSON.stringify(o), api.policyDigest(p))); } },
    { case: 'codec-digest/decode-null', input: [], run: api => reply(api.decodePolicy('null', '0'.repeat(64))) },
    { case: 'codec-digest/decode-array', input: [], run: api => reply(api.decodePolicy('[]', '0'.repeat(64))) },
    { case: 'codec-digest/decode-broken-json', input: [], run: api => reply(api.decodePolicy('{', '0'.repeat(64))) },
    { case: 'codec-digest/decode-nonstring', input: [E(99)], run: (api, a) => reply(api.decodePolicy(a[0], '0'.repeat(64))) },
    { case: 'codec-digest/decode-oversize', input: [], run: api => reply(api.decodePolicy('x'.repeat(8193), '0'.repeat(64))) },
    { case: 'codec-digest/decode-string-value', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const o = JSON.parse(api.canonicalPolicy(p)); o.maxRuns = '1000'; return reply(api.decodePolicy(JSON.stringify(o), api.policyDigest(p))); } },
    { case: 'codec-digest/decode-run-level-ok', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const original = api.resolveDurableLimits({ maxReturnItems: 10, maxRecordBytes: 32768 }, p, 'run'); return original.kind === 'accepted' ? reply(api.decodePolicy(api.canonicalPolicy(original.value), api.policyDigest(original.value), 'run')) : reply(original); } },
    { case: 'codec-digest/decode-run-policy-at-store', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const original = api.resolveDurableLimits({ maxReturnItems: 10, maxRecordBytes: 32768 }, p, 'run'); return original.kind === 'accepted' ? reply(api.decodePolicy(api.canonicalPolicy(original.value), api.policyDigest(original.value), 'store')) : reply(original); } },
    { case: 'codec-digest/decode-store-uncapped', input: [E({ maxRuns: 2000 })], run: (api, a) => { const heavy = limitsWith(api, a[0]); return reply(api.decodePolicy(api.canonicalPolicy(heavy), api.policyDigest(heavy), 'store')); } },
  ],
};

/** codec-pin: snapshotDefinitionPin and definitionPinDigest boundaries. */
const BASE_PIN = {
  definitionId: 'catalog-order', version: '1', packageId: 'catalog', packageDigest: 'a'.repeat(64),
  schemaVersion: 1, codecId: 'catalog-state', codecVersion: 1, codecManifestDigest: 'b'.repeat(64),
};
const pinEntry = (overrides, maxKeyBytes) => ({ t: 'obj', v: Object.entries({ ...BASE_PIN, ...overrides }).map(([k, v]) => [k, E(v)]) });
const pinFamily = {
  name: 'codec-pin',
  cases: [
    { case: 'codec-pin/snapshot-ok', input: [pinEntry({}, 0), E(256)], run: (api, a) => { const r = api.snapshotDefinitionPin(a[0], a[1]); return r.kind === 'accepted' ? { kind: 'accepted', value: plain(r.value), frozen: Object.isFrozen(r.value) } : reply(r); } },
    { case: 'codec-pin/snapshot-padded-id', input: [pinEntry({ definitionId: ' ok ' }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/digest-ok', input: [pinEntry({}, 0), E(256)], run: (api, a) => reply(api.definitionPinDigest(a[0], a[1])) },
    { case: 'codec-pin/digest-key-order-insensitive', input: [{ t: 'obj', v: Object.entries(BASE_PIN).reverse().map(([k, v]) => [k, E(v)]) }, E(256)], run: (api, a) => reply(api.definitionPinDigest(a[0], a[1])) },
    { case: 'codec-pin/digest-version-change', input: [pinEntry({ version: '2' }, 0), E(256)], run: (api, a) => reply(api.definitionPinDigest(a[0], a[1])) },
    { case: 'codec-pin/digest-package-change', input: [pinEntry({ packageId: 'repair' }, 0), E(256)], run: (api, a) => reply(api.definitionPinDigest(a[0], a[1])) },
    { case: 'codec-pin/reject-uppercase-digest', input: [pinEntry({ codecManifestDigest: 'B'.repeat(64) }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-short-digest', input: [pinEntry({ packageDigest: 'a'.repeat(63) }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-extra-key', input: [{ t: 'obj', v: [...Object.entries(BASE_PIN).map(([k, v]) => [k, E(v)]), ['zz', E(1)]] }, E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-missing-key', input: [{ t: 'obj', v: Object.entries(BASE_PIN).filter(([k]) => k !== 'definitionId').map(([k, v]) => [k, E(v)]) }, E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-codec-version-zero', input: [pinEntry({ codecVersion: 0 }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-codec-version-over-int31', input: [pinEntry({ codecVersion: 2147483648 }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-schema-float', input: [pinEntry({ schemaVersion: 1.5 }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-version-number-type', input: [{ t: 'obj', v: Object.entries({ ...BASE_PIN, version: 1 }).map(([k, v]) => [k, E(v)]) }, E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-empty-string', input: [pinEntry({ definitionId: '' }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-blank-string', input: [pinEntry({ definitionId: '   ' }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-nul-string', input: [pinEntry({ definitionId: `a${NUL}b` }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/key-bytes-exact', input: [pinEntry({ definitionId: 'a'.repeat(256) }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/key-bytes-over', input: [pinEntry({ definitionId: 'a'.repeat(257) }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/key-bytes-cjk-exact', input: [pinEntry({ definitionId: CJK_ONE.repeat(85) }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/key-bytes-cjk-over', input: [pinEntry({ definitionId: CJK_ONE.repeat(86) }, 0), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-max-key-bytes-zero', input: [pinEntry({}, 0), E(0)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-max-key-bytes-float', input: [pinEntry({}, 0), E(1.5)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-null-pin', input: [{ t: 'null', v: null }, E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-array-pin', input: [E([1]), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(a[0], a[1])) },
    { case: 'codec-pin/reject-proxy-pin', input: [E({ $v: 'proxy' }), E(256)], run: (api, a) => reply(api.snapshotDefinitionPin(exotic(a[0].$v), a[1])) },
    {
      case: 'codec-pin/reject-accessor-pin',
      input: [E(256)],
      run: (api, a) => {
        const pin = { ...BASE_PIN };
        Object.defineProperty(pin, 'version', { get: () => '1', enumerable: true });
        return reply(api.snapshotDefinitionPin(pin, a[0]));
      },
    },
  ],
};

/** codec-limits: defaults, resolve levels, every cross constraint at exact/+1, intersection. */
const limitsFamily = {
  name: 'codec-limits',
  cases: [
    { case: 'codec-limits/defaults-frozen', input: [], run: api => { const p = api.defaultDurableStoreLimits(); return { values: plain(p), frozen: Object.isFrozen(p) }; } },
    { case: 'codec-limits/store-raise-ok', input: [E({ maxRecordBytes: 131072, maxRuns: 2000, busyTimeoutMs: 500 })], run: resolveRun },
    { case: 'codec-limits/store-nonbyte-at-int31', input: [E({ maxRuns: 2147483647, maxStageSubjects: 2147483647 })], run: resolveRun },
    { case: 'codec-limits/reject-nonbyte-over-int31', input: [E({ maxRuns: 2147483648, maxStageSubjects: 2147483648 })], run: resolveRun },
    { case: 'codec-limits/accept-bytekey-above-int31', input: [E({ maxPayloadBytes: 4294967296, maxPhysicalBytes: 4294967296 })], run: resolveRun },
    { case: 'codec-limits/reject-run-storeonly', input: [E({ maxRuns: 1 }), E('run')], run: resolveRun },
    { case: 'codec-limits/reject-workflow-storeonly', input: [E({ maxRuns: 1 }), E('workflow')], run: resolveRun },
    { case: 'codec-limits/reject-run-above-base', input: [E({ maxRecordBytes: 65537 }), E('run')], run: resolveRun },
    { case: 'codec-limits/reject-workflow-above-base', input: [E({ maxRecordBytes: 65537 }), E('workflow')], run: resolveRun },
    { case: 'codec-limits/accept-run-below-base', input: [E({ maxRecordBytes: 32768 }), E('run')], run: (api, a) => { const r = api.resolveDurableLimits(a[0], api.defaultDurableStoreLimits(), a[1]); return r.kind === 'accepted' ? { kind: 'accepted', maxRecordBytes: r.value.maxRecordBytes } : reply(r); } },
    { case: 'codec-limits/reject-run-reconcile-storeonly', input: [E({ maxReconcileSubjectsPerCall: 100, maxReturnItems: 10 }), E('run')], run: resolveRun },
    { case: 'codec-limits/override-null', input: [{ t: 'null', v: null }], run: resolveRun },
    { case: 'codec-limits/override-array', input: [E([1])], run: resolveRun },
    { case: 'codec-limits/override-string', input: [E('x')], run: resolveRun },
    { case: 'codec-limits/override-number', input: [E(5)], run: resolveRun },
    { case: 'codec-limits/unknown-key', input: [{ t: 'obj', v: [['unexpected', E(1)]] }], run: resolveRun },
    { case: 'codec-limits/value-nan', input: [{ t: 'obj', v: [['maxRuns', { t: 'num', v: '7ff8000000000000' }]] }], run: resolveRun },
    { case: 'codec-limits/value-infinity', input: [{ t: 'obj', v: [['maxRuns', { t: 'num', v: '7ff0000000000000' }]] }], run: resolveRun },
    { case: 'codec-limits/value-negative', input: [E({ maxRuns: -1 })], run: resolveRun },
    { case: 'codec-limits/value-zero', input: [E({ maxRuns: 0 })], run: resolveRun },
    { case: 'codec-limits/value-unsafe', input: [E({ maxRuns: 9007199254740993 })], run: resolveRun },
    { case: 'codec-limits/value-undefined', input: [{ t: 'obj', v: [['maxRecordBytes', { t: 'undef', v: null }]] }], run: resolveRun },
    { case: 'codec-limits/value-string', input: [E({ maxRuns: '1000' })], run: resolveRun },
    { case: 'codec-limits/value-bool', input: [E({ maxRuns: true })], run: resolveRun },
    { case: 'codec-limits/min-zero-accept-retries', input: [E({ maxSafeRetries: 0 })], run: (api, a) => { const r = api.resolveDurableLimits(a[0], api.defaultDurableStoreLimits(), 'store'); return r.kind === 'accepted' ? { kind: 'accepted', maxSafeRetries: r.value.maxSafeRetries } : reply(r); } },
    { case: 'codec-limits/min-zero-accept-backups', input: [E({ maxRetainedBackups: 0 })], run: (api, a) => { const r = api.resolveDurableLimits(a[0], api.defaultDurableStoreLimits(), 'store'); return r.kind === 'accepted' ? { kind: 'accepted', maxRetainedBackups: r.value.maxRetainedBackups } : reply(r); } },
    { case: 'codec-limits/min-zero-reject-retries', input: [E({ maxSafeRetries: -1 })], run: resolveRun },
    { case: 'codec-limits/cross-backups-over-files', input: [E({ maxManagedFiles: 1 })], run: resolveRun },
    cross('depth-exact', { maxDepth: 1000 }),
    cross('depth-over', { maxDepth: 1001 }),
    cross('return-exact', { maxReturnItems: 1000 }),
    cross('return-over', { maxReturnItems: 1001 }),
    cross('reconcile-exact', { maxReconcileSubjectsPerCall: 100, maxReturnItems: 100 }),
    cross('reconcile-over', { maxReconcileSubjectsPerCall: 101 }),
    cross('record-exact', { maxRecordBytes: 1048576 }),
    cross('record-over', { maxRecordBytes: 1048577 }),
    cross('checkpoint-exact', { maxCheckpointBytes: 268435456 }),
    cross('checkpoint-over', { maxCheckpointBytes: 268435457 }),
    cross('localmem-exact', { maxLocalMemoryBytes: 268435456 }),
    cross('localmem-over', { maxLocalMemoryBytes: 268435457 }),
    cross('payload-exact', { maxPayloadBytes: 536870912 }),
    cross('payload-over', { maxPayloadBytes: 536870913 }),
    cross('key-exact', { maxKeyBytes: 65536 }),
    cross('key-over', { maxKeyBytes: 65537 }),
    cross('stage-exact', { maxStageSubjects: 10000 }),
    cross('stage-over', { maxMemoryRecords: 20001 }),
    cross('backups-exact', { maxRetainedBackups: 32 }),
    cross('backups-over', { maxRetainedBackups: 33 }),
    cross('slice-exact', { activeSliceMs: 2000 }),
    cross('slice-over', { activeSliceMs: 2001 }),
    cross('busy-exact', { busyTimeoutMs: 2000 }),
    cross('busy-over', { busyTimeoutMs: 2001 }),
    {
      case: 'codec-limits/intersect-tightens',
      input: [E({ maxReturnItems: 10, maxRecordBytes: 32768 }), E({ maxRecordBytes: 131072, maxReturnItems: 5, maxReconcileSubjectsPerCall: 5 })],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const original = api.resolveDurableLimits(a[0], p, 'run');
        const changed = api.resolveDurableLimits(a[1], p, 'store');
        if (original.kind !== 'accepted' || changed.kind !== 'accepted') return { original: reply(original), changed: reply(changed) };
        const effective = api.intersectDurableLimits(original.value, changed.value);
        return effective.kind === 'accepted' ? { kind: 'accepted', value: plain(effective.value), frozen: Object.isFrozen(effective.value) } : reply(effective);
      },
    },
    {
      case: 'codec-limits/intersect-no-grant',
      input: [E({ maxRuns: 5000 })],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const effective = api.intersectDurableLimits(p, limitsWith(api, a[0]));
        return effective.kind === 'accepted' ? { kind: 'accepted', maxRuns: effective.value.maxRuns } : reply(effective);
      },
    },
    {
      case: 'codec-limits/intersect-invalid-original',
      input: [E({ maxSafeRetries: -1 })],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        return reply(api.intersectDurableLimits({ ...p, ...a[0] }, p));
      },
    },
  ],
};

/** codec-value: encode/decode round trips, canonical-text enforcement, codec fault handling. */
const STR_CODEC = { $codec: 'identity-str', id: 'string-v1', version: 1 };
const INT_CODEC = { $codec: 'identity-int', id: 'int-v1', version: 1 };
const valueCase = (name, codecSpec, text, bounds, maxBytes) => ({
  case: `codec-value/${name}`,
  input: [E(codecSpec), E(text), E(bounds), E(maxBytes)],
  run: (api, a) => reply(api.decodeDurableValue(codecFromSpec(api, a[0]), a[1], a[2], a[3])),
});
const encodeCase = (name, codecSpec, value, bounds, maxBytes) => ({
  case: `codec-value/${name}`,
  input: [E(codecSpec), E(value), E(bounds), E(maxBytes)],
  run: (api, a) => reply(api.encodeDurableValue(codecFromSpec(api, a[0]), a[1], a[2], a[3])),
});
const valueFamily = {
  name: 'codec-value',
  cases: [
    encodeCase('encode-string', STR_CODEC, CJK_TWO, DEFAULT_BOUNDS, 1000),
    encodeCase('encode-object', STR_CODEC, { b: 2, a: 1 }, DEFAULT_BOUNDS, 1000),
    encodeCase('encode-nonfinite-through-codec', { $codec: 'encode-nonfinite', id: 'nf', version: 1 }, 'x', DEFAULT_BOUNDS, 1000),
    encodeCase('encode-throw', { $codec: 'encode-throw', id: 'te', version: 1, message: 'CODEC_BOOM' }, 'x', DEFAULT_BOUNDS, 1000),
    encodeCase('encode-throw-preempts-bound', { $codec: 'encode-throw', id: 'te', version: 1, message: 'CODEC_BOOM' }, 'x', DEFAULT_BOUNDS, 2),
    encodeCase('encode-bound', STR_CODEC, 'ab', DEFAULT_BOUNDS, 3),
    valueCase('decode-roundtrip', STR_CODEC, '"x"', DEFAULT_BOUNDS, 1000),
    valueCase('decode-leading-space', STR_CODEC, ' "x"', DEFAULT_BOUNDS, 1000),
    valueCase('decode-trailing-space', STR_CODEC, '"x" ', DEFAULT_BOUNDS, 1000),
    valueCase('decode-float-one-point-zero', INT_CODEC, '1.0', DEFAULT_BOUNDS, 1000),
    valueCase('decode-exponent-one-e-two', INT_CODEC, '1e2', DEFAULT_BOUNDS, 1000),
    valueCase('decode-unsorted-keys', STR_CODEC, '{"b":1,"a":2}', DEFAULT_BOUNDS, 1000),
    valueCase('decode-spaced-object', STR_CODEC, '{"a":1, "b":2}', DEFAULT_BOUNDS, 1000),
    valueCase('decode-nonstring', STR_CODEC, 5, DEFAULT_BOUNDS, 1000),
    valueCase('decode-over-max-bytes', STR_CODEC, '"aaaaaaaa"', DEFAULT_BOUNDS, 8),
    valueCase('decode-exact-max-bytes', STR_CODEC, '"aaaaaaaa"', DEFAULT_BOUNDS, 10),
    valueCase('decode-broken-json', STR_CODEC, '{', DEFAULT_BOUNDS, 1000),
    valueCase('decode-inner-bound-becomes-codec-invalid', INT_CODEC, '[1,[2]]', { ...DEFAULT_BOUNDS, maxDepth: 1 }, 1000),
    valueCase('decode-codec-rejects', { $codec: 'decode-reject', id: 'rd', version: 1 }, '"x"', DEFAULT_BOUNDS, 1000),
    valueCase('decode-codec-throws', { $codec: 'decode-throw', id: 'td', version: 1, message: 'DEC_BOOM' }, '"x"', DEFAULT_BOUNDS, 1000),
    valueCase('decode-reencode-mismatch', { $codec: 'decode-double', id: 'dd', version: 1 }, '21', DEFAULT_BOUNDS, 1000),
    valueCase('decode-type-changing-roundtrip', { $codec: 'str2num', id: 's2n', version: 1 }, '"1"', DEFAULT_BOUNDS, 1000),
    {
      case: 'codec-value/bigint-encode',
      input: [{ t: 'int', v: '1234567890123456789' }, E(DEFAULT_BOUNDS), E(1000)],
      run: (api, a) => reply(api.encodeDurableValue(codecFromSpec(api, { $codec: 'bigint', id: 'quantity', version: 1 }), a[0], a[1], a[2])),
    },
    {
      case: 'codec-value/bigint-decode-roundtrip',
      input: [E('1234567890123456789'), E(DEFAULT_BOUNDS), E(1000)],
      run: (api, a) => reply(api.decodeDurableValue(codecFromSpec(api, { $codec: 'bigint', id: 'quantity', version: 1 }), a[0], a[1], a[2])),
    },
    valueCase('bigint-decode-leading-zero', { $codec: 'bigint', id: 'quantity', version: 1 }, '"01"', DEFAULT_BOUNDS, 1000),
  ],
};

/** codec-rebind: declare, one-shot registrar, inspect, memory-only, identity-bound lookups. */
const WAIT_SPEC = { id: 'approval', pin: 'source-v1', codec: { $codec: 'identity-str', id: 'string-v1', version: 1 }, verify: 'reject-scope' };
const WAIT_SPEC_B = { id: 'external-job', pin: 'source-v1', codec: { $codec: 'identity-str', id: 'string-v1', version: 1 }, verify: 'reject-scope' };
const MEMORY_SPEC = {
  id: 'preferences', pin: 'v1',
  fields: [{ key: 'preference', codec: { $codec: 'identity-str', id: 'string-v1', version: 1 }, scopes: ['workflow', 'user'], maxEntries: 2, retentionMs: 1000, confirm: 'reject-scope' }],
};
const OPERATION_SPEC = { $op: { providerId: 'provider', adapterId: 'catalog', adapterPin: 'v1', replay: 'never', classify: 'unknown-provider' } };
const NO_CTX = { doubles: {} };
const rebindFamily = {
  name: 'codec-rebind',
  cases: [
    { case: 'codec-rebind/declare-empty-inspect', input: [], run: api => { const m = api.DurableRebindManifest.declare(() => {}); return reply(api.inspectRebindManifest(m, api.defaultDurableStoreLimits())); } },
    { case: 'codec-rebind/declare-empty-memory-only', input: [], run: api => api.memoryOnlyManifest(api.DurableRebindManifest.declare(() => {})) },
    {
      case: 'codec-rebind/declare-order-independent',
      input: [E(WAIT_SPEC), E(WAIT_SPEC_B)],
      run: (api, a) => {
        const wa = waitFromSpec(api, NO_CTX, a[0]);
        const wb = waitFromSpec(api, NO_CTX, a[1]);
        const first = api.DurableRebindManifest.declare(r => { r.wait(wa); r.wait(wb); });
        const second = api.DurableRebindManifest.declare(r => { r.wait(wb); r.wait(wa); });
        const p = api.defaultDurableStoreLimits();
        const d1 = api.inspectRebindManifest(first, p);
        const d2 = api.inspectRebindManifest(second, p);
        return { first: reply(d1), second: reply(d2), equal: d1.kind === 'accepted' && d2.kind === 'accepted' && d1.value === d2.value };
      },
    },
    { case: 'codec-rebind/single-wait-digest', input: [E(WAIT_SPEC)], run: (api, a) => { const w = waitFromSpec(api, NO_CTX, a[0]); const m = api.DurableRebindManifest.declare(r => r.wait(w)); return reply(api.inspectRebindManifest(m, api.defaultDurableStoreLimits())); } },
    { case: 'codec-rebind/late-registrar-throws', input: [E(WAIT_SPEC)], run: api => { let late; api.DurableRebindManifest.declare(r => { late = r; }); late.wait(waitFromSpec(api, NO_CTX, { ...WAIT_SPEC, id: 'late' })); return 'no-throw'; } },
    { case: 'codec-rebind/duplicate-throws', input: [E(WAIT_SPEC)], run: api => { const w = waitFromSpec(api, NO_CTX, WAIT_SPEC); api.DurableRebindManifest.declare(r => { r.wait(w); r.wait(w); }); return 'no-throw'; } },
    { case: 'codec-rebind/duplicate-caught-still-throws', input: [E(WAIT_SPEC)], run: api => { const w = waitFromSpec(api, NO_CTX, WAIT_SPEC); api.DurableRebindManifest.declare(r => { r.wait(w); try { r.wait(w); } catch { /* duplicate inside build stays fatal via the failed flag */ } }); return 'no-throw'; } },
    { case: 'codec-rebind/same-id-different-pin-throws', input: [E(WAIT_SPEC)], run: api => { const w = waitFromSpec(api, NO_CTX, WAIT_SPEC); api.DurableRebindManifest.declare(r => { r.wait(w); r.wait({ ...w, pin: 'wrong' }); }); return 'no-throw'; } },
    { case: 'codec-rebind/build-returns-value-throws', input: [], run: api => { api.DurableRebindManifest.declare(() => 42); return 'no-throw'; } },
    { case: 'codec-rebind/build-returns-promise-throws', input: [], run: api => { api.DurableRebindManifest.declare(() => Promise.resolve()); return 'no-throw'; } },
    { case: 'codec-rebind/async-build-throws', input: [], run: api => { api.DurableRebindManifest.declare(async () => {}); return 'no-throw'; } },
    { case: 'codec-rebind/build-raw-error-propagates', input: [], run: api => { api.DurableRebindManifest.declare(() => { throw new Error('BOOM'); }); return 'no-throw'; } },
    { case: 'codec-rebind/constructor-token-guard', input: [], run: api => { void new api.DurableRebindManifest(Symbol('foreign')); return 'no-throw'; } },
    { case: 'codec-rebind/inspect-prototype-only-object', input: [], run: api => reply(api.inspectRebindManifest(Object.create(api.DurableRebindManifest.prototype), api.defaultDurableStoreLimits())) },
    {
      case: 'codec-rebind/inspect-mutation-and-restore',
      input: [E(WAIT_SPEC)],
      run: (api, a) => {
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const m = api.DurableRebindManifest.declare(r => r.wait(w));
        const p = api.defaultDurableStoreLimits();
        const before = reply(api.inspectRebindManifest(m, p));
        w.pin = 'modified';
        const after = reply(api.inspectRebindManifest(m, p));
        w.pin = a[0].pin;
        const restored = reply(api.inspectRebindManifest(m, p));
        return { before, after, restored };
      },
    },
    { case: 'codec-rebind/inspect-long-key-pin-mismatch', input: [E({ ...WAIT_SPEC, id: 'x'.repeat(300) })], run: (api, a) => { const w = waitFromSpec(api, NO_CTX, a[0]); const m = api.DurableRebindManifest.declare(r => r.wait(w)); return reply(api.inspectRebindManifest(m, api.defaultDurableStoreLimits())); } },
    { case: 'codec-rebind/inspect-max-stage-subjects', input: [E(WAIT_SPEC)], run: (api, a) => { const p = api.defaultDurableStoreLimits(); const w1 = waitFromSpec(api, NO_CTX, a[0]); const w2 = waitFromSpec(api, NO_CTX, { ...WAIT_SPEC, id: 'w2' }); const w3 = waitFromSpec(api, NO_CTX, { ...WAIT_SPEC, id: 'w3' }); const m = api.DurableRebindManifest.declare(r => { r.wait(w1); r.wait(w2); r.wait(w3); }); return reply(api.inspectRebindManifest(m, { ...p, maxStageSubjects: 2 })); } },
    { case: 'codec-rebind/inspect-max-checkpoint-bytes', input: [E({ ...WAIT_SPEC, pin: 'y'.repeat(2000) })], run: (api, a) => { const p = api.defaultDurableStoreLimits(); const w = waitFromSpec(api, NO_CTX, a[0]); const m = api.DurableRebindManifest.declare(r => r.wait(w)); return reply(api.inspectRebindManifest(m, { ...p, maxCheckpointBytes: 1024 })); } },
    {
      case: 'codec-rebind/memory-only-kinds',
      input: [E(MEMORY_SPEC)],
      run: (api, a) => {
        const domain = memoryFromSpec(api, NO_CTX, a[0]);
        const w = waitFromSpec(api, NO_CTX, WAIT_SPEC);
        const only = api.DurableRebindManifest.declare(r => r.memory(domain));
        const mixed = api.DurableRebindManifest.declare(r => { r.memory(domain); r.wait(w); });
        const none = api.DurableRebindManifest.declare(() => {});
        return { memoryOnly: api.memoryOnlyManifest(only), mixed: api.memoryOnlyManifest(mixed), empty: api.memoryOnlyManifest(none) };
      },
    },
    {
      case: 'codec-rebind/registered-memory-identity',
      input: [E(MEMORY_SPEC)],
      run: (api, a) => {
        const domain = memoryFromSpec(api, NO_CTX, a[0]);
        const m = api.DurableRebindManifest.declare(r => r.memory(domain));
        const p = api.defaultDurableStoreLimits();
        const ok = api.registeredMemoryDomain(m, domain, p);
        const copy = api.registeredMemoryDomain(m, { ...domain }, p);
        return { ok: { kind: ok.kind, sameObject: ok.kind === 'accepted' && ok.value === domain }, copy: reply(copy) };
      },
    },
    {
      case: 'codec-rebind/lookup-memory-by-id-pin',
      input: [E(MEMORY_SPEC)],
      run: (api, a) => {
        const domain = memoryFromSpec(api, NO_CTX, a[0]);
        const m = api.DurableRebindManifest.declare(r => r.memory(domain));
        const p = api.defaultDurableStoreLimits();
        const ok = api.lookupRegisteredMemoryDomain(m, 'preferences', 'v1', p);
        const wrongPin = api.lookupRegisteredMemoryDomain(m, 'preferences', 'nope', p);
        const unknown = api.lookupRegisteredMemoryDomain(m, 'zzz', 'v1', p);
        return {
          ok: ok.kind === 'accepted' ? { kind: 'accepted', id: ok.value.id, pin: ok.value.pin } : reply(ok),
          wrongPin: reply(wrongPin),
          unknown: reply(unknown),
        };
      },
    },
    {
      case: 'codec-rebind/lookup-operation-adapter',
      input: [E(OPERATION_SPEC)],
      run: (api, a) => {
        const adapter = operationFromSpec(api, NO_CTX, a[0].$op);
        const m = api.DurableRebindManifest.declare(r => r.operation(adapter));
        const p = api.defaultDurableStoreLimits();
        const ok = api.lookupOperationAdapter(m, 'provider', 'catalog', 'v1', p);
        const wrongPin = api.lookupOperationAdapter(m, 'provider', 'catalog', 'bad', p);
        const unknown = api.lookupOperationAdapter(m, 'provider', 'zz', 'v1', p);
        return {
          ok: ok.kind === 'accepted' ? { kind: 'accepted', providerId: ok.value.providerId, adapterId: ok.value.adapterId, adapterPin: ok.value.adapterPin } : reply(ok),
          wrongPin: reply(wrongPin),
          unknown: reply(unknown),
          registered: api.registeredOperationAdapter(m, adapter, p),
          copyRegistered: api.registeredOperationAdapter(m, { ...adapter }, p),
        };
      },
    },
    {
      case: 'codec-rebind/registered-wait-identity',
      input: [E(WAIT_SPEC)],
      run: (api, a) => {
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const m = api.DurableRebindManifest.declare(r => r.wait(w));
        const p = api.defaultDurableStoreLimits();
        return { registered: api.registeredWaitSource(m, w, p), copy: api.registeredWaitSource(m, { ...w }, p) };
      },
    },
    {
      case: 'codec-rebind/lookup-wait-and-verify',
      input: [E(WAIT_SPEC), E({ waitId: 'run-1', eventId: 'e-1', expectedRevision: 1, correlation: 'c-1', sourceId: 'approval', decisionKey: 'd-1', expectedControlRevision: 0, payload: 'hi' })],
      doubles: LOG_FX,
      run: async (api, a, ctx) => {
        const w = waitFromSpec(api, ctx, a[0]);
        const m = api.DurableRebindManifest.declare(r => r.wait(w));
        const p = api.defaultDurableStoreLimits();
        const ok = api.lookupWaitSource(m, 'approval', p);
        const unknown = api.lookupWaitSource(m, 'zz', p);
        const verified = ok.kind === 'accepted' ? await ok.value.verify(a[1]) : null;
        return {
          ok: ok.kind === 'accepted' ? { kind: 'accepted', id: ok.value.id, pin: ok.value.pin } : reply(ok),
          unknown: reply(unknown),
          verified: verified === null ? null : reply(verified),
        };
      },
    },
    {
      case: 'codec-rebind/lookup-slot-by-key-and-token',
      input: [E({ slotId: 'catalog-key', accepts: 'str' }), E({ key: 'catalog-quantity' })],
      run: (api, a) => {
        const slot = slotFromSpec(api, a[0]);
        const declaration = { key: a[1].key, slot, codec: identityCodec(api) };
        const m = api.DurableRebindManifest.declare(r => r.slot(declaration));
        const p = api.defaultDurableStoreLimits();
        const byKey = api.lookupPersistentSlot(m, 'catalog-quantity', p);
        const byKeyUnknown = api.lookupPersistentSlot(m, 'nope', p);
        const byToken = api.lookupSlotByToken(m, slot, p);
        const fresh = slotFromSpec(api, { slotId: 'fresh', accepts: 'any' });
        const byTokenUnknown = api.lookupSlotByToken(m, fresh, p);
        const two = api.DurableRebindManifest.declare(r => { r.slot({ key: 'a', slot, codec: declaration.codec }); r.slot({ key: 'b', slot, codec: declaration.codec }); });
        const ambiguous = api.lookupSlotByToken(two, slot, p);
        return {
          byKey: byKey.kind === 'accepted' ? { kind: 'accepted', key: byKey.value.key, slotId: byKey.value.slot.id, codecId: byKey.value.codec.id } : reply(byKey),
          byKeyUnknown: reply(byKeyUnknown),
          byToken: byToken.kind === 'accepted' ? { kind: 'accepted', key: byToken.value.key } : reply(byToken),
          byTokenUnknown: reply(byTokenUnknown),
          ambiguous: reply(ambiguous),
        };
      },
    },
    {
      case: 'codec-rebind/lookup-occurrence-child',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const child = defWithDigest(api, { definitionId: 'maintenance' }, api.DurableRebindManifest.declare(() => {}), p);
        const slotDecl = { key: 'maintenance-step', pin: child.pin, input: child.input, output: child.output };
        const m = api.DurableRebindManifest.declare(r => r.child(slotDecl, child));
        const ok = api.lookupOccurrenceDeclaration(m, 'child', 'maintenance-step', p);
        const wrongKey = api.lookupOccurrenceDeclaration(m, 'child', 'zz', p);
        const wrongKind = api.lookupOccurrenceDeclaration(m, 'actor', 'maintenance-step', p);
        return {
          ok: ok.kind === 'accepted' ? { kind: 'accepted', pin: plain(ok.value.pin), hasChildManifest: 'childManifest' in ok.value, hasChildDefinition: 'childDefinition' in ok.value } : reply(ok),
          wrongKey: reply(wrongKey),
          wrongKind: reply(wrongKind),
        };
      },
    },
    {
      case: 'codec-rebind/lookup-occurrence-actor',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const nested = defWithDigest(api, { definitionId: 'nested' }, api.DurableRebindManifest.declare(() => {}), p);
        const actor = {
          key: 'actor', pin: nested.pin, input: nested.input, output: nested.output,
          stages: ['prepare', 'finish'],
          validateStage: () => api.accepted(undefined),
          runStage: async () => ({ status: 'COMPLETE', value: 1 }),
        };
        const m = api.DurableRebindManifest.declare(r => r.actor(actor));
        const ok = api.lookupOccurrenceDeclaration(m, 'actor', 'actor', p);
        return ok.kind === 'accepted'
          ? { kind: 'accepted', pin: plain(ok.value.pin), stages: ok.value.stages, hasValidateStage: 'validateStage' in ok.value }
          : reply(ok);
      },
    },
    {
      case: 'codec-rebind/lookup-occurrence-region',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const nested = defWithDigest(api, { definitionId: 'nested' }, api.DurableRebindManifest.declare(() => {}), p);
        const slot = slotFromSpec(api, { slotId: 'value', accepts: 'str' });
        const regionDef = regionDefinitionFixture(slot);
        const region = { key: 'region', pin: nested.pin, input: nested.input, output: nested.output, definition: regionDef };
        const m = api.DurableRebindManifest.declare(r => r.region(region));
        const ok = api.lookupOccurrenceDeclaration(m, 'region', 'region', p);
        return ok.kind === 'accepted'
          ? { kind: 'accepted', pin: plain(ok.value.pin), hasRegionDefinition: 'regionDefinition' in ok.value }
          : reply(ok);
      },
    },
    ...[
      ['fake-slot-rejected', (api, r) => r.slot({ key: 'k', slot: { id: 's' }, codec: identityCodec(api) })],
      ['actor-duplicate-stages', (api, r) => r.actor(actorFixture(api, pinnedOf('p', 'pkg', 'c'.repeat(64)), ['x', 'x'], () => api.accepted(undefined)))],
      ['actor-empty-stages', (api, r) => r.actor(actorFixture(api, pinnedOf('p', 'pkg', 'c'.repeat(64)), [], () => api.accepted(undefined)))],
      ['actor-async-validate-stage', (api, r) => r.actor(actorFixture(api, pinnedOf('p', 'pkg', 'c'.repeat(64)), ['x'], async () => api.accepted(undefined)))],
      ['memory-duplicate-scopes', (api, r) => r.memory(memoryFixture(api, ['user', 'user']))],
      ['memory-unknown-scope', (api, r) => r.memory(memoryFixture(api, ['galaxy']))],
      ['memory-async-confirm', (api, r) => r.memory(memoryFixture(api, ['app'], async () => api.rejected('SCOPE_DENIED')))],
      ['operation-bad-replay', (api, r) => r.operation(operationFixture(api, 'always', () => api.accepted({ kind: 'unknown', operationId: 'o', code: 'PROVIDER_UNKNOWN' })))],
      ['operation-async-classify', (api, r) => r.operation(operationFixture(api, 'never', async () => api.accepted({ kind: 'unknown', operationId: 'o', code: 'PROVIDER_UNKNOWN' })))],
      ['wait-async-verify-allowed', (api, r) => r.wait({ id: 'w', pin: 'p', codec: identityCodec(api), verify: async () => api.rejected('SCOPE_DENIED') })],
      ['region-fake-capability', (api, r, slot, capability) => r.region({ key: 'k', pin: pinnedOf('p', 'pkg', 'c'.repeat(64)), input: identityCodec(api), output: identityCodec(api), definition: regionDefinitionFixture(slot, [{ ...capability }]) })],
      ['region-bad-replay', (api, r, slot) => r.region({ key: 'k', pin: pinnedOf('p', 'pkg', 'c'.repeat(64)), input: identityCodec(api), output: identityCodec(api), definition: regionDefinitionFixture(slot, [], { replay: 'sometimes' }) })],
      ['region-missing-knowledge', (api, r, slot) => r.region({ key: 'k', pin: pinnedOf('p', 'pkg', 'c'.repeat(64)), input: identityCodec(api), output: identityCodec(api), definition: { ...regionDefinitionFixture(slot), knowledge: undefined } })],
      ['region-async-current', (api, r, slot) => r.region({ key: 'k', pin: pinnedOf('p', 'pkg', 'c'.repeat(64)), input: identityCodec(api), output: identityCodec(api), definition: regionDefinitionFixture(slot, [], { asyncCurrent: true }) })],
      ['region-knowledge-max-items-over', (api, r, slot) => r.region({ key: 'k', pin: pinnedOf('p', 'pkg', 'c'.repeat(64)), input: identityCodec(api), output: identityCodec(api), definition: regionDefinitionFixture(slot, [], { maxItems: 4097 }) })],
      ['region-constraints-non-json', (api, r, slot) => r.region({ key: 'k', pin: pinnedOf('p', 'pkg', 'c'.repeat(64)), input: identityCodec(api), output: identityCodec(api), definition: regionDefinitionFixture(slot, [], { constraints: () => 1 }) })],
    ].map(([label, build]) => ({
      case: `codec-rebind/${label}`,
      input: [],
      run: api => {
        const slot = slotFromSpec(api, { slotId: 'value', accepts: 'str' });
        const capability = bindCapability(api, slot);
        api.DurableRebindManifest.declare(r => build(api, r, slot, capability));
        return 'no-throw';
      },
    })),
    {
      case: 'codec-rebind/child-pin-mismatch-throws',
      input: [],
      run: api => {
        const child = defWithDigest(api, { definitionId: 'kid' }, api.DurableRebindManifest.declare(() => {}), api.defaultDurableStoreLimits());
        const slot = { key: 'kid', pin: { ...child.pin, version: '2' }, input: child.input, output: child.output };
        api.DurableRebindManifest.declare(r => r.child(slot, child));
        return 'no-throw';
      },
    },
    {
      case: 'codec-rebind/child-codec-identity-throws',
      input: [],
      run: api => {
        const child = defWithDigest(api, { definitionId: 'kid' }, api.DurableRebindManifest.declare(() => {}), api.defaultDurableStoreLimits());
        const slot = { key: 'kid', pin: child.pin, input: { id: 'string-v1', version: 1, encode: v => v, decode: v => api.accepted(v) }, output: child.output };
        api.DurableRebindManifest.declare(r => r.child(slot, child));
        return 'no-throw';
      },
    },
  ],
};

const actorFixture = (api, pin, stages, validateStage) => ({
  key: 'a', pin, input: identityCodec(api), output: identityCodec(api), stages, validateStage,
  runStage: async () => ({ status: 'COMPLETE', value: 1 }),
});
const memoryFixture = (api, scopes, confirm = () => api.rejected('SCOPE_DENIED')) => ({
  id: 'm', pin: 'v1',
  fields: { f: { codec: identityCodec(api), scopes, maxEntries: 1, retentionMs: 1, confirm } },
});
const operationFixture = (api, replay, classify) => ({
  providerId: 'p', adapterId: 'a', adapterPin: 'pin', resourceNamespace: () => 'n',
  input: identityCodec(api), descriptor: identityCodec(api), output: identityCodec(api),
  makeReadback: () => 1, resourceKey: () => 'k', replay, classify,
  dispatch: async () => ({ status: 'COMPLETE', value: 1 }),
  readback: async () => ({ status: 'COMPLETE', value: 1 }),
});
const bindCapability = (api, slot) => api.bindWorkflowFunction({
  id: 'lookup', description: 'lookup', inputs: { value: slot }, outputs: { value: slot },
  input: reader => reader.read('value', slot),
  node: {
    id: 'lookup', goal: 'lookup', requiredKnowledge: [], replay: 'pure-read-only',
    before: () => ({ status: 'COMPLETE', value: undefined }),
    run: v => ({ status: 'COMPLETE', value: v }),
    after: () => ({ status: 'COMPLETE', value: undefined }),
    project: () => ({ effect: 'none', detail: null }),
  },
  output: (v, writer) => writer.put('value', slot, v),
});
const regionDefinitionFixture = (slot, capabilities, overrides = {}) => ({
  id: 'region', goal: 'query', constraints: overrides.constraints ?? [],
  limits: { maxWork: 100, maxDescendantDepth: 1, maxCandidateBytes: 1024, maxJsonDepth: 8, maxJsonItems: 100, maxNodes: 2, maxBindings: 2, maxEdits: 1, maxProjectionBytes: 1024 },
  capabilities: capabilities ?? [],
  knowledge: overrides.asyncCurrent
    ? { maxItems: overrides.maxItems ?? 1, equal: Object.is, current: async () => ({}) }
    : { maxItems: overrides.maxItems ?? 1, equal: Object.is, current: () => ({}) },
  current: overrides.asyncCurrent ? async () => true : () => true,
  requiredKnowledge: [], optionalKnowledge: [], contextSlots: { value: slot }, layout: [],
  replay: overrides.replay ?? 'pure-read-only',
  refresh: () => ({ status: 'COMPLETE', value: { changed: [], dependencies: [], observations: [], slotEvidence: {} } }),
  plan: v => ({ status: 'COMPLETE', value: { source: 'native', proposal: { runId: v.runId, regionId: v.regionId, planRevision: v.planRevision ?? 0, factRevision: v.factRevision, action: 'finish', edits: [] } } }),
  admit: () => ({ status: 'COMPLETE', value: undefined }),
  canSkip: () => ({ status: 'COMPLETE', value: undefined }),
  canRebind: () => ({ status: 'COMPLETE', value: undefined }),
  complete: () => ({ status: 'COMPLETE', value: 'done' }),
});

/** codec-definition: describeDefinition rules, static alias, bindDurableDefinition traversal. */
const WAIT_FOR_DEFS = { id: 'approval', pin: 'source-v1', codec: { $codec: 'identity-str', id: 'string-v1', version: 1 }, verify: 'reject-scope' };
const definitionFamily = {
  name: 'codec-definition',
  cases: [
    {
      case: 'codec-definition/digest-static-alias',
      input: [E(WAIT_FOR_DEFS)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        const viaStatic = api.DurableRebindManifest.definitionDigest(def, p);
        const viaInternal = api.definitionManifestDigest(def, p);
        return { static: reply(viaStatic), internal: reply(viaInternal), equal: viaStatic.kind === 'accepted' && viaInternal.kind === 'accepted' && viaStatic.value === viaInternal.value };
      },
    },
    {
      case: 'codec-definition/digest-schema-two',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const def = defWithDigest(api, { definitionId: 's2' }, api.DurableRebindManifest.declare(() => {}), p);
        def.pin.schemaVersion = 2;
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    {
      case: 'codec-definition/digest-state-codec-mismatch',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const def = defWithDigest(api, { definitionId: 'sm' }, api.DurableRebindManifest.declare(() => {}), p);
        def.state = { id: 'other', version: 1, encode: v => v, decode: v => api.accepted(v) };
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    { case: 'codec-definition/reject-continuations-empty', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'ce' }, api.DurableRebindManifest.declare(() => {}), p); def.continuations = {}; return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-continuation-bad-name', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'bn' }, api.DurableRebindManifest.declare(() => {}), p); def.continuations = { ' ': async () => ({ kind: 'complete', outcome: { status: 'COMPLETE', value: 1 } }) }; return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-async-initialize', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'ai' }, api.DurableRebindManifest.declare(() => {}), p); def.initialize = async v => ({ next: 'go', state: v }); return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-async-control', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'ac' }, api.DurableRebindManifest.declare(() => {}), p); def.control = async () => ({}); return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-limits-two-keys', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'l2' }, api.DurableRebindManifest.declare(() => {}), p); def.limits = { maxCalls: 10, maxSteps: 10 }; return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-native-depth-over', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'nd' }, api.DurableRebindManifest.declare(() => {}), p); def.limits = { maxCalls: 10, maxSteps: 10, maxDepth: 65 }; def.durableLimits = { maxDepth: 64 }; return reply(api.definitionManifestDigest(def, p)); } },
    {
      case: 'codec-definition/accept-native-depth-equal',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const def = defWithDigest(api, { definitionId: 'ne', durableLimits: { maxDepth: 64 } }, api.DurableRebindManifest.declare(() => {}), p);
        def.limits = { maxCalls: 10, maxSteps: 10, maxDepth: 64 };
        def.pin.codecManifestDigest = api.definitionManifestDigest(def, p).value;
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    { case: 'codec-definition/reject-durable-limits-storeonly', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'dl' }, api.DurableRebindManifest.declare(() => {}), p); def.durableLimits = { maxRuns: 10 }; return reply(api.definitionManifestDigest(def, p)); } },
    {
      case: 'codec-definition/accept-async-validate-and-observe',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const def = defFromSpec(api, { definitionId: 'ao' }, api.DurableRebindManifest.declare(() => {}));
        def.completion = { goal: 'ao', requiredKnowledge: [], terminalReads: 0, validate: async () => ({ status: 'COMPLETE', value: undefined }), observe: async () => ({}) };
        def.pin.codecManifestDigest = api.definitionManifestDigest(def, p).value;
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    {
      case: 'codec-definition/accept-required-knowledge-junk',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const def = defWithDigest(api, { definitionId: 'rk', requiredKnowledge: [{ bad: 1 }] }, api.DurableRebindManifest.declare(() => {}), p);
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    { case: 'codec-definition/accept-sync-continuation', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'sc', continuations: 'sync' }, api.DurableRebindManifest.declare(() => {}), p); return reply(api.definitionManifestDigest(def, p)); } },
    {
      case: 'codec-definition/operation-recovery-ok',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, WAIT_FOR_DEFS);
        const def = defFromSpec(api, { definitionId: 'rec' }, api.DurableRebindManifest.declare(r => r.wait(w)));
        def.continuations = { go: async () => ({ kind: 'complete', outcome: { status: 'COMPLETE', value: 1 } }), go2: async () => ({ kind: 'complete', outcome: { status: 'COMPLETE', value: 2 } }) };
        def.operationRecovery = { go: { slot: 'k', resume: 'go2' } };
        def.pin.codecManifestDigest = api.definitionManifestDigest(def, p).value;
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    { case: 'codec-definition/reject-operation-recovery-empty', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 're0', operationRecovery: {} }, api.DurableRebindManifest.declare(() => {}), p); return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-operation-recovery-unknown-continuation', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'reu', operationRecovery: { zz: { slot: 'k', resume: 'go' } } }, api.DurableRebindManifest.declare(() => {}), p); return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-operation-recovery-resume-self', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'rrs', operationRecovery: { go: { slot: 'k', resume: 'go' } } }, api.DurableRebindManifest.declare(() => {}), p); return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-operation-recovery-extra-key', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'rex', operationRecovery: { go: { slot: 'k', resume: 'go2', zz: 1 } } }, api.DurableRebindManifest.declare(() => {}), p); return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-goal-empty', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'ge' }, api.DurableRebindManifest.declare(() => {}), p); def.completion = { goal: '', requiredKnowledge: [], terminalReads: 0, validate: () => ({ status: 'COMPLETE', value: undefined }) }; return reply(api.definitionManifestDigest(def, p)); } },
    { case: 'codec-definition/reject-terminal-reads-negative', input: [], run: api => { const p = api.defaultDurableStoreLimits(); const def = defWithDigest(api, { definitionId: 'tr' }, api.DurableRebindManifest.declare(() => {}), p); def.completion = { goal: 'tr', requiredKnowledge: [], terminalReads: -1, validate: () => ({ status: 'COMPLETE', value: undefined }) }; return reply(api.definitionManifestDigest(def, p)); } },
    {
      case: 'codec-definition/accept-memory-field',
      input: [E(MEMORY_SPEC)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const domain = memoryFromSpec(api, NO_CTX, a[0]);
        const def = defFromSpec(api, { definitionId: 'mf' }, api.DurableRebindManifest.declare(r => r.memory(domain)));
        def.memory = domain.fields;
        def.pin.codecManifestDigest = api.definitionManifestDigest(def, p).value;
        return reply(api.definitionManifestDigest(def, p));
      },
    },
    {
      case: 'codec-definition/bind-ok',
      input: [E(WAIT_FOR_DEFS), E({ ...WAIT_FOR_DEFS, id: 'other' })],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const other = waitFromSpec(api, NO_CTX, a[1]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        const registry = api.DurableRebindManifest.declare(r => { r.wait(w); r.wait(other); });
        return projBound(api.bindDurableDefinition(def, registry, p));
      },
    },
    {
      case: 'codec-definition/bind-wrong-pin-digest',
      input: [E(WAIT_FOR_DEFS)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        const registry = api.DurableRebindManifest.declare(r => r.wait(w));
        const wrong = { ...def, pin: { ...def.pin, codecManifestDigest: 'f'.repeat(64) } };
        return projBound(api.bindDurableDefinition(wrong, registry, p));
      },
    },
    {
      case: 'codec-definition/bind-substitute-manifest',
      input: [E(WAIT_FOR_DEFS)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        const substitute = api.DurableRebindManifest.declare(r => r.wait({ ...w }));
        return projBound(api.bindDurableDefinition(def, substitute, p));
      },
    },
    {
      case: 'codec-definition/bind-empty-registry',
      input: [E(WAIT_FOR_DEFS)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        return projBound(api.bindDurableDefinition(def, api.DurableRebindManifest.declare(() => {}), p));
      },
    },
    {
      case: 'codec-definition/bind-limits-changed',
      input: [E(WAIT_FOR_DEFS)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        const registry = api.DurableRebindManifest.declare(r => r.wait(w));
        const changed = { ...def, limits: { ...def.limits, maxSteps: 11 } };
        return projBound(api.bindDurableDefinition(changed, registry, p));
      },
    },
    {
      case: 'codec-definition/bind-current-after-mutation',
      input: [E(WAIT_FOR_DEFS)],
      run: (api, a) => {
        const p = api.defaultDurableStoreLimits();
        const w = waitFromSpec(api, NO_CTX, a[0]);
        const def = defWithDigest(api, { definitionId: 'catalog' }, api.DurableRebindManifest.declare(r => r.wait(w)), p);
        const registry = api.DurableRebindManifest.declare(r => r.wait(w));
        const bound = api.bindDurableDefinition(def, registry, p);
        if (bound.kind !== 'accepted') return projBound(bound);
        const before = bound.value.current();
        w.pin = 'modified';
        const during = bound.value.current();
        w.pin = a[0].pin;
        const after = bound.value.current();
        return { before, during, after };
      },
    },
    {
      case: 'codec-definition/bind-twin-pin-identity-conflict',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const gc = defWithDigest(api, { definitionId: 'gc' }, api.DurableRebindManifest.declare(() => {}), p);
        const slotC = { key: 'c', pin: gc.pin, input: gc.input, output: gc.output };
        const defX = defWithDigest(api, { definitionId: 'dupe' }, api.DurableRebindManifest.declare(r => r.child(slotC, gc)), p);
        const defY = defWithDigest(api, { definitionId: 'dupe' }, api.DurableRebindManifest.declare(r => r.child(slotC, gc)), p);
        const slotX = { key: 'x', pin: defX.pin, input: defX.input, output: defX.output };
        const slotY = { key: 'y', pin: defY.pin, input: defY.input, output: defY.output };
        const holder = defWithDigest(api, { definitionId: 'holder' }, api.DurableRebindManifest.declare(r => { r.child(slotX, defX); r.child(slotY, defY); }), p);
        const registry = api.DurableRebindManifest.declare(r => { r.child(slotX, defX); r.child(slotY, defY); r.child(slotC, gc); });
        const digestX = api.definitionManifestDigest(defX, p).value;
        const digestY = api.definitionManifestDigest(defY, p).value;
        return { sameDigest: digestX === digestY, bind: projBound(api.bindDurableDefinition(holder, registry, p)) };
      },
    },
    {
      case: 'codec-definition/bind-unregistered-child',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const child = defWithDigest(api, { definitionId: 'maintenance' }, api.DurableRebindManifest.declare(() => {}), p);
        const slotDecl = { key: 'maintenance-step', pin: child.pin, input: child.input, output: child.output };
        const parent = defWithDigest(api, { definitionId: 'parent' }, api.DurableRebindManifest.declare(r => r.child(slotDecl, child)), p);
        return projBound(api.bindDurableDefinition(parent, api.DurableRebindManifest.declare(() => {}), p));
      },
    },
    {
      case: 'codec-definition/bind-child-chain',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const child = defWithDigest(api, { definitionId: 'maintenance' }, api.DurableRebindManifest.declare(() => {}), p);
        const slotDecl = { key: 'maintenance-step', pin: child.pin, input: child.input, output: child.output };
        const parent = defWithDigest(api, { definitionId: 'parent' }, api.DurableRebindManifest.declare(r => r.child(slotDecl, child)), p);
        const registry = api.DurableRebindManifest.declare(r => r.child(slotDecl, child));
        return projBound(api.bindDurableDefinition(parent, registry, p));
      },
    },
    {
      case: 'codec-definition/bind-chain-depth-bound',
      input: [],
      run: api => {
        const built = buildChain(api);
        return {
          default: projBound(api.bindDurableDefinition(built.root, built.registry, api.defaultDurableStoreLimits())),
          maxDepthThree: projBound(api.bindDurableDefinition(built.root, built.registry, { ...api.defaultDurableStoreLimits(), maxDepth: 3 })),
          maxDepthFour: projBound(api.bindDurableDefinition(built.root, built.registry, { ...api.defaultDurableStoreLimits(), maxDepth: 4 })),
        };
      },
    },
    {
      case: 'codec-definition/bind-chain-stage-subjects',
      input: [],
      run: api => {
        const built = buildChain(api);
        const p = api.defaultDurableStoreLimits();
        return {
          maxSubjectsFour: projBound(api.bindDurableDefinition(built.root, built.registry, { ...p, maxStageSubjects: 4 })),
          maxSubjectsFive: projBound(api.bindDurableDefinition(built.root, built.registry, { ...p, maxStageSubjects: 5 })),
        };
      },
    },
    {
      case: 'codec-definition/bind-self-child-cycle',
      input: [],
      run: api => {
        const p = api.defaultDurableStoreLimits();
        const def = defFromSpec(api, { definitionId: 'selfy' }, null);
        const slotSelf = { key: 'me', pin: def.pin, input: def.input, output: def.output };
        def.manifest = api.DurableRebindManifest.declare(r => r.child(slotSelf, def));
        const registry = api.DurableRebindManifest.declare(r => r.child(slotSelf, def));
        def.pin.codecManifestDigest = api.definitionManifestDigest(def, p).value;
        return { inspect: reply(api.inspectRebindManifest(def.manifest, p)), bind: projBound(api.bindDurableDefinition(def, registry, p)) };
      },
    },
  ],
};

/** Five-level definition chain with shared slot declaration objects (identity-checked by bind). */
const buildChain = api => {
  const p = api.defaultDurableStoreLimits();
  const chain = [];
  const slots = [];
  for (let i = 4; i >= 0; i -= 1) {
    const childIdx = i + 1;
    const slotDecl = childIdx < 5 ? { key: `child-${childIdx}`, pin: chain[childIdx].pin, input: chain[childIdx].input, output: chain[childIdx].output } : undefined;
    slots[i] = slotDecl;
    const manifest = childIdx < 5 ? api.DurableRebindManifest.declare(r => r.child(slotDecl, chain[childIdx])) : api.DurableRebindManifest.declare(() => {});
    chain[i] = defWithDigest(api, { definitionId: `level-${i}` }, manifest, p);
  }
  const registry = api.DurableRebindManifest.declare(r => {
    for (let i = 0; i < 4; i += 1) r.child(slots[i], chain[i + 1]);
  });
  return { root: chain[0], registry };
};

/** codec-artifact: artifactIdentity normalization, attach scope, validateArtifactReference delegation. */
const BASE_REF = { id: 'a1', owner: { kind: 'app', id: 'app-scope' }, runId: 'r1', occurrenceId: 'r1', resourceKind: 'file', version: 'v1' };
const artifactFamily = {
  name: 'codec-artifact',
  cases: [
    { case: 'codec-artifact/identity-ok', input: [E(BASE_REF), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-with-digest-ok', input: [E({ ...BASE_REF, digest: 'd'.repeat(64) }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-extra-field', input: [E({ ...BASE_REF, note: 'x' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-wrong-owner-kind', input: [E({ ...BASE_REF, owner: { kind: 'user', id: 'app-scope' } }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-wrong-scope', input: [E({ ...BASE_REF, owner: { kind: 'app', id: 'other' } }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-wrong-run', input: [E({ ...BASE_REF, runId: 'r2' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-wrong-occurrence', input: [E({ ...BASE_REF, occurrenceId: 'r2' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-empty-id', input: [E({ ...BASE_REF, id: '' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-blank-id', input: [E({ ...BASE_REF, id: '   ' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-nul-id', input: [E(`a${NUL}b`), E('r1'), E('app-scope')], run: (api, a) => { const ref = { ...BASE_REF }; Object.defineProperty(ref, 'id', { value: a[0], enumerable: true, writable: true, configurable: true }); return reply(api.artifactIdentity(ref, a[1], a[2], api.defaultDurableStoreLimits())); } },
    { case: 'codec-artifact/identity-id-exact-key-bytes', input: [E({ ...BASE_REF, id: 'a'.repeat(256) }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-id-over-key-bytes', input: [E({ ...BASE_REF, id: 'a'.repeat(257) }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-digest-empty', input: [E({ ...BASE_REF, digest: '' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-canonical-bound-passthrough', input: [E({ ...BASE_REF, version: 'v'.repeat(100) }), E('r1'), E('app-scope'), E({ maxRecordBytes: 32 })], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], limitsWith(api, a[3]))) },
    { case: 'codec-artifact/identity-ref-number', input: [E(5), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-ref-string', input: [E('zz'), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-ref-array', input: [E([1]), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(a[0], a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/identity-ref-proxy-canonical-invalid', input: [E({ $v: 'proxy' }), E('r1'), E('app-scope')], run: (api, a) => reply(api.artifactIdentity(exotic(a[0].$v), a[1], a[2], api.defaultDurableStoreLimits())) },
    { case: 'codec-artifact/attach-twice-throws', input: [], run: api => { const root = {}; api.attachDurableArtifacts(root, async () => api.rejected('ARTIFACT_STALE')); api.attachDurableArtifacts(root, async () => api.rejected('ARTIFACT_STALE')); return 'no-throw'; } },
    {
      case: 'codec-artifact/validate-delegates',
      input: [E(BASE_REF)],
      doubles: LOG_FX,
      run: async (api, a, ctx) => {
        const root = {};
        const detach = api.attachDurableArtifacts(root, async (ref, verify) => {
          ctx.doubles.log.log('runner', { id: ref.id });
          const result = await verify(ref);
          ctx.doubles.log.log('runner-done', { kind: result.kind });
          return result;
        });
        const outcome = await api.validateArtifactReference(root, a[0], async ref => {
          ctx.doubles.log.log('verify', { id: ref.id });
          return api.accepted('current');
        });
        detach();
        const detached = await api.validateArtifactReference(root, a[0], async () => api.accepted('x'));
        return { outcome: reply(outcome), detached: reply(detached) };
      },
    },
    { case: 'codec-artifact/validate-no-runner', input: [E(BASE_REF)], run: async (api, a) => reply(await api.validateArtifactReference({}, a[0], async () => api.accepted('x'))) },
    {
      case: 'codec-artifact/validate-runner-rejects-without-verify',
      input: [E(BASE_REF)],
      doubles: LOG_FX,
      run: async (api, a, ctx) => {
        const root = {};
        const detach = api.attachDurableArtifacts(root, async () => {
          ctx.doubles.log.log('runner-only', {});
          return api.rejected('ARTIFACT_STALE');
        });
        const outcome = await api.validateArtifactReference(root, a[0], async () => {
          ctx.doubles.log.log('verify-must-not-run', {});
          return api.accepted('x');
        });
        detach();
        return reply(outcome);
      },
    },
    {
      case: 'codec-artifact/verify-throw-propagates',
      input: [E(BASE_REF)],
      run: async (api, a) => {
        const root = {};
        const detach = api.attachDurableArtifacts(root, async (ref, verify) => verify(ref));
        try {
          const outcome = await api.validateArtifactReference(root, a[0], async () => { throw new Error('VERIFY_BOOM'); });
          detach();
          return reply(outcome);
        } catch (error) {
          detach();
          throw error;
        }
      },
    },
  ],
};

export const scenarios = [
  replyFamily,
  canonicalFamily,
  digestFamily,
  pinFamily,
  limitsFamily,
  valueFamily,
  rebindFamily,
  definitionFamily,
  artifactFamily,
];
