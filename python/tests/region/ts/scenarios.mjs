/** W03 (Issue #1973) TS reference scenarios for the slot / dynamic-region surface:
 * workflow-slots.ts, workflow-capabilities.ts, workflow-region-contract.ts,
 * workflow-region.ts and workflow-region-proposal.ts.
 *
 * Families: region-slot, region-slot-write, region-slot-read, region-bind,
 * region-run, region-proposal, region-model, region-failure-channels.
 *
 * Determinism: randomUUID values (runId, scopeId, node instance ids, interaction
 * ids) never enter a projection. Every uuid-shaped string is replaced by a stable
 * token (#1, #2, ...) assigned in first-appearance order, and `isUuidV4` keeps the
 * shape assertion in the recorded payload. Wall-clock derived view fields
 * (`remaining`) are never projected. Node run counts go through the whitelisted
 * `effect-counter` double, region events through `recording-log`.
 *
 * `extraModules` lists the dist modules (beyond index.js) that ts/record.mjs must
 * compose into the api: internal constructors the Python driver mirrors.
 */

export const extraModules = ['workflow-slots', 'workflow-capabilities', 'workflow-region-proposal', 'model-wire'];

// ---------------------------------------------------------------- tagged input helpers

const S = v => ({ t: 'str', v });

// ---------------------------------------------------------------- generic helpers

const ok = value => ({ status: 'COMPLETE', value });
const deny = () => ({ status: 'REJECT', reason: { code: 'DOMAIN_DENIED', message: 'domain denied' } });

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u;
const isUuidV4 = v => typeof v === 'string' && UUID_V4.test(v);

/** First-appearance order token map; stable across runs because the call order is. */
const namer = () => {
  const map = new Map();
  return value => {
    if (!map.has(value)) map.set(value, `#${map.size + 1}`);
    return map.get(value);
  };
};

const normDeep = name => node => {
  if (typeof node === 'string') return isUuidV4(node) ? name(node) : node;
  if (Array.isArray(node)) return node.map(normDeep(name));
  if (node !== null && typeof node === 'object') {
    return Object.fromEntries(Object.entries(node).map(([k, v]) => [k, normDeep(name)(v)]));
  }
  return node;
};

/** Project an already computed Outcome as status/code without business values. */
const codeOf = r => (r !== undefined && r !== null && r.status === 'COMPLETE'
  ? { status: 'COMPLETE' } : { status: r?.status, code: r?.reason?.code });

/** Run a thunk that returns an Outcome; project status/code (or a caught throw). */
const outcomeCode = fn => {
  try { return codeOf(fn()); } catch (e) { return { threw: true, message: e.message }; }
};

/** Run a thunk expected to throw; project the error message (this module's failure
 * codes travel as Error messages). */
const throwInfo = fn => {
  try { fn(); return { threw: false }; } catch (e) { return { threw: true, message: e.message }; }
};

/** Parametrized case expander: one case per mode, same run body. */
const paramCase = (prefix, run, modes, doubles) => modes.map(mode => ({
  case: `${prefix}/${mode}`,
  input: [S(mode)],
  ...(doubles ? { doubles } : {}),
  run,
}));

// ---------------------------------------------------------------- slot lease environment

/** SlotLeaseScope environment: no session needed, fully synchronous (the frame is
 * plain mutable state, mirroring tests/core/workflow-slots.test.ts). */
function slotEnv(api) {
  let epoch = 1, scope = 'shop', revision = '1', asOf = 1;
  const current = () => ({ epoch, context: { scope, revisions: new Map([['authority', revision]]), asOf } });
  const leases = new api.SlotLeaseScope(current);
  const resolution = keys => api.resolveEvidence(
    keys.map(key => ({ key, accepts: ['authority'] })),
    keys.map(key => ({ key, state: 'known', origin: 'authority', value: key,
      source: { id: 'authority', scope, revision, validity: { from: 0, until: 5 } } })),
    current().context, { equal: Object.is }, 16);
  return {
    leases, current, resolution,
    bump: () => { epoch += 1; },
    reRev: () => { revision = '2'; },
    expire: () => { asOf = 5; },
    foreign: () => { scope = 'other'; },
  };
}

/** Project a slot entry field-wise: entries carry the slot object (not representable). */
const entryOut = e => ({
  value: e.value,
  epoch: e.epoch,
  scope: e.scope,
  evidenceKeys: [...e.evidenceKeys],
  sources: e.sources.map(s => ({ id: s.id, scope: s.scope, revision: s.revision })),
});

const bigintSlot = api => api.createWorkflowSlot('count', v => typeof v === 'bigint');
const dateSlot = api => api.createWorkflowSlot('date', v => v instanceof Date);
const numberSlot = api => api.createWorkflowSlot('score', v => typeof v === 'number' && Number.isSafeInteger(v));

/** Stage (unwrapped) with one bigint under key `count`. */
function stageOne(api, e, slot) {
  const stage = e.leases.write({ count: slot }, 1, w => w.put('count', slot, 9007199254740993n));
  if (stage.status !== 'COMPLETE') throw Error(`stage failed: ${stage.reason.code}`);
  return stage.value;
}

// ---------------------------------------------------------------- region environment

const LIMITS = { maxWork: 20000000, maxDescendantDepth: 3, maxCandidateBytes: 16384, maxJsonDepth: 16,
  maxJsonItems: 1024, maxNodes: 40, maxBindings: 32, maxEdits: 8, maxProjectionBytes: 16384 };
const ROOT = { maxCalls: 1000, maxSteps: 1500, maxDepth: 5 };
const CONTROL = { maxWork: 30000000, maxEvents: 400, maxActiveScopes: 32, maxActiveMs: 30000,
  maxSettlementMs: 2000, maxNoProgress: 3 };

const regionDoubles = { log: { name: 'recording-log' }, fx: { name: 'effect-counter' } };

/** Region end-to-end environment (mirrors tests/core/workflow-region.test.ts). */
function regionEnv(api, ctx) {
  let epoch = 1, quoteRev = '1', quote = 5;
  const name = namer();
  const trace = [];
  const log = ctx.doubles.log;
  const fx = ctx.doubles.fx;
  const policy = { maxItems: 2, equal: Object.is,
    current: () => ({ epoch, context: { scope: 'shop', revisions: new Map([['vehicle', '1'], ['quote', quoteRev]]) } }) };
  const requirements = [{ key: 'vehicle', accepts: ['authority'] }, { key: 'quote', accepts: ['authority'] }];
  const observations = () => [
    { key: 'vehicle', origin: 'authority', state: 'known', value: 7, source: { id: 'vehicle', scope: 'shop', revision: '1' } },
    { key: 'quote', origin: 'authority', state: 'known', value: quote, source: { id: 'quote', scope: 'shop', revision: quoteRev } }];
  const session = (patch = {}) => new api.StandardWorkflowSession(ROOT, {
    limits: CONTROL, knowledge: policy, current: () => true,
    observe: r => {
      trace.push(r);
      if (log && r.kind === 'region') {
        log.log('region', { seq: r.seq, action: r.action, reason: r.reason, before: r.beforeRevision,
          after: r.afterRevision, factRevision: r.factRevision, planRevision: r.planRevision,
          detail: normDeep(name)(r.detail) });
      }
    },
    ...patch });
  const integer = api.createWorkflowSlot('integer', v => typeof v === 'number' && Number.isSafeInteger(v));
  const region = (patch = {}) => ({
    id: 'region', goal: 'actual goal', limits: LIMITS, capabilities: [], constraints: [],
    knowledge: policy, current: () => true, requiredKnowledge: requirements, optionalKnowledge: [],
    contextSlots: { vehicle: integer, quote: integer }, layout: [], replay: 'pure-read-only',
    refresh: (_input, _root, _prev, w) => {
      const a = w.put('vehicle', integer, 7);
      if (a.status !== 'COMPLETE') return a;
      const b = w.put('quote', integer, quote);
      if (b.status !== 'COMPLETE') return b;
      return ok({ changed: [], dependencies: requirements.map(r => ({ key: r.key, dependsOn: [] })),
        observations: observations(), slotEvidence: { vehicle: ['vehicle'], quote: ['quote'] } });
    },
    plan: view => result(view, 'finish'),
    admit: () => ok(undefined), canSkip: () => ok(undefined), canRebind: () => ok(undefined),
    complete: () => deny(), ...patch });
  return { policy, session, trace, region, log, fx, integer,
    change: (v = 3) => { epoch += 1; quoteRev = String(epoch); quote = v; } };
}

const result = (view, action, edits = []) => ok({ source: 'native', proposal: {
  runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
  factRevision: view.factRevision, action, edits } });

const idOf = (view, definition) => {
  const found = view.progress.find(n => n.definitionId === definition);
  if (found === undefined) throw Error('missing node');
  return found.instanceId;
};
const accepted = (view, definition) => view.progress.some(n => n.definitionId === definition && n.state === 'accepted');
const literal = value => ({ kind: 'literal', value });
const ctxRef = slot => ({ kind: 'context', slot });
const ref = (node, slot = 'value') => ({ kind: 'result', node, slot });

/** Region capability whose run is counted through the effect-counter double. */
function capability(env, name, action, opts = {}) {
  return env.api.bindWorkflowFunction({
    id: name, description: name, inputs: { value: env.integer }, outputs: { value: env.integer },
    input: r => r.read('value', env.integer),
    node: { id: name, goal: name, requiredKnowledge: [], replay: 'pure-read-only',
      before: () => ok(undefined),
      run: v => { env.fx.effect(name); return ok(action(v)); },
      after: () => ok(undefined),
      project: () => (opts.effect === 'committed'
        ? { effect: 'committed', receiptId: 'receipt-1', detail: null } : { effect: 'none', detail: null }) },
    output: (v, w) => w.put('value', env.integer, v) });
}

const completion = verify => ({ goal: 'actual goal', requiredKnowledge: [], terminalReads: 0,
  validate: value => (verify(value) ? ok(undefined) : deny()) });

/** Project the session outcome; COMPLETE keeps the (representable) value. */
const regionOutcome = r => (r.status === 'COMPLETE'
  ? { status: 'COMPLETE', value: r.value }
  : { status: r.status, code: r.reason.code });

/** Field-wise node dispositions: occurrence ids are randomUUID and stay out. */
const nodeRuns = s => s.dispositions()
  .filter(r => r.kind === 'node' && r.phase === 'disposition')
  .map(r => ({ definition: r.occurrence.definitionId, attempt: r.occurrence.attempt ?? 0,
    acceptance: r.acceptance, effect: r.effect }));
const skipCount = s => s.dispositions().filter(r => r.kind === 'node' && r.phase === 'skip').length;

/** Deterministic region event trajectory (no seq, no ids, no detail): the fallback
 * points and audit trail the contract pins. */
const regionTrace = env => env.trace.filter(r => r.kind === 'region')
  .map(r => ({ action: r.action, reason: r.reason, before: r.beforeRevision, after: r.afterRevision }));

// ---------------------------------------------------------------- family: region-slot

const slotIdentity = {
  case: 'region-slot/create-and-identity',
  input: [],
  run(api) {
    const guard = v => typeof v === 'bigint';
    const a = api.createWorkflowSlot('count', guard);
    const b = api.createWorkflowSlot('count', guard);
    const forged = { id: a.id, accepts: guard };
    return {
      sameObject: a === b,
      id: a.id,
      acceptsOk: a.accepts(1n) === true && a.accepts(1) === false,
      declaredIsA: api.slotDeclarations({ n: a }, 8).get('n') === a,
      forgedDeclaration: throwInfo(() => api.slotDeclarations({ n: forged }, 8)),
    };
  },
};

const slotNameModes = paramCase('region-slot/create-name', (api, args) => {
  const name = args[0] === 'empty' ? '' : args[0] === 'blank' ? '   ' : args[0] === 'slash' ? 'a/b'
    : 'x'.repeat(args[0] === 'long129' ? 129 : 128);
  try {
    const slot = api.createWorkflowSlot(name, v => typeof v === 'bigint');
    return { created: true, idChars: slot.id.length };
  } catch (e) { return { created: false, message: e.message }; }
}, ['empty', 'blank', 'slash', 'long129', 'long128']);

const slotAcceptsModes = paramCase('region-slot/create-accepts', (api, args) => {
  try {
    const slot = args[0] === 'not-function'
      ? api.createWorkflowSlot('count', null)
      : api.createWorkflowSlot('count', async () => true);
    return { created: true, frozen: Object.isFrozen(slot) };
  } catch (e) { return { created: false, message: e.message }; }
}, ['not-function', 'async-function']);

const slotThrow = {
  case: 'region-slot/create-async-throws',
  input: [],
  run(api) { api.createWorkflowSlot('count', async () => true); },
};

const slotFrozen = {
  case: 'region-slot/slot-frozen',
  input: [],
  run(api) {
    const slot = api.createWorkflowSlot('count', v => typeof v === 'bigint');
    return { frozen: Object.isFrozen(slot), keys: Object.keys(slot) };
  },
};

const slotDeclarationModes = paramCase('region-slot/declarations', (api, args) => {
  const slot = api.createWorkflowSlot('count', v => typeof v === 'bigint');
  const accessor = {};
  Object.defineProperty(accessor, 'a', { enumerable: true, get: () => slot });
  const foreign = Object.create({ inherited: slot });
  const protoKey = {};
  Object.defineProperty(protoKey, '__proto__', { value: slot, enumerable: true, configurable: true, writable: true });
  const table = {
    'max-zero': () => api.slotDeclarations({ a: slot }, 0),
    'max-negative': () => api.slotDeclarations({ a: slot }, -1),
    'max-over': () => api.slotDeclarations({ a: slot }, 2049),
    'max-ok': () => api.slotDeclarations({ a: slot }, 1),
    unregistered: () => api.slotDeclarations({ a: { id: slot.id, accepts: slot.accepts } }, 8),
    accessor: () => api.slotDeclarations(accessor, 8),
    'foreign-proto': () => api.slotDeclarations(foreign, 8),
    'array-input': () => api.slotDeclarations([slot], 8),
    'null-input': () => api.slotDeclarations(null, 8),
    'proto-key': () => api.slotDeclarations(protoKey, 8),
    'handles-ok': () => api.slotDeclarations({ 'a/b': slot }, 8, true),
    'handles-off': () => api.slotDeclarations({ 'a/b': slot }, 8),
    'handles-bad-part': () => api.slotDeclarations({ 'a//b': slot }, 8, true),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  try {
    const out = fn();
    return { size: out.size };
  } catch (e) { return { threw: true, message: e.message }; }
}, ['max-zero', 'max-negative', 'max-over', 'max-ok', 'unregistered', 'accessor', 'foreign-proto',
  'array-input', 'null-input', 'proto-key', 'handles-ok', 'handles-off', 'handles-bad-part']);

const regionSlotCases = [slotIdentity, ...slotNameModes, ...slotAcceptsModes, slotThrow, slotFrozen,
  ...slotDeclarationModes];

// ---------------------------------------------------------------- family: region-slot-write

const writeStageClose = {
  case: 'region-slot-write/stage-and-late-put',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    let saved;
    let lateCalls = 0;
    const stage = e.leases.write({ count }, 1, w => {
      saved = w;
      const put = w.put('count', count, 1n);
      if (put.status !== 'COMPLETE') return put;
      return ok('payload');
    }, false, () => { lateCalls += 1; });
    const afterClose = saved.put('count', count, 2n);
    return {
      stage: stage.status === 'COMPLETE' ? { result: stage.value.result } : { code: stage.reason.code },
      latePut: outcomeCode(() => afterClose),
      lateCalls,
    };
  },
};

const writeConflictModes = paramCase('region-slot-write/put-conflicts', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const sameName = api.createWorkflowSlot('count', v => typeof v === 'bigint');
  const runs = {
    twice: () => e.leases.write({ count }, 1, w => {
      const first = w.put('count', count, 1n);
      if (first.status !== 'COMPLETE') return first;
      return w.put('count', count, 2n);
    }),
    undeclared: () => e.leases.write({ count }, 1, w => w.put('other', count, 1n)),
    'guard-reject': () => e.leases.write({ count }, 1, w => w.put('count', count, 1)),
    'forged-token': () => e.leases.write({ count: sameName }, 1, w => w.put('count', count, 1n)),
  };
  const fn = runs[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return { stage: outcomeCode(() => fn()) };
}, ['twice', 'undeclared', 'guard-reject', 'forged-token']);

// Same-name double put with maxBindings = 2 headroom: the LIMIT branch (workflow-slots.ts:262)
// cannot pre-empt values.has(name) (:265), so the values.has rejection is what fires.
const writeTwiceHeadroom = {
  case: 'region-slot-write/put-conflicts/twice-with-headroom',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const score = numberSlot(api);
    const inner = [];
    const stage = e.leases.write({ count, score }, 2, w => {
      const first = w.put('count', count, 1n);
      inner.push(codeOf(first));
      if (first.status !== 'COMPLETE') return first;
      const second = w.put('count', count, 2n);
      inner.push(codeOf(second));
      return second;
    });
    return { inner, stage: outcomeCode(() => stage) };
  },
};

const writeLimit = {
  case: 'region-slot-write/put-limit',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const score = numberSlot(api);
    let third;
    const stage = e.leases.write({ count, score }, 2, w => {
      const first = w.put('count', count, 1n);
      if (first.status !== 'COMPLETE') return first;
      const second = w.put('score', score, 2);
      if (second.status !== 'COMPLETE') return second;
      third = w.put('count', count, 9n);
      return ok('x');
    });
    return { thirdPut: outcomeCode(() => third), stage: outcomeCode(() => stage) };
  },
};

const writeAsyncModes = paramCase('region-slot-write/async-callback', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  let entered = 0;
  const callback = args[0] === 'async-function'
    ? (async () => { entered += 1; return ok(1); })
    : () => { entered += 1; return Promise.reject(Error('private marker')); };
  const stage = e.leases.write({ count }, 1, callback);
  return { stage: outcomeCode(() => stage), entered };
}, ['async-function', 'promise-return']);

const writeThrows = {
  case: 'region-slot-write/callback-throws',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const stage = e.leases.write({ count }, 1, () => { throw Error('boom'); });
    return { stage: outcomeCode(() => stage) };
  },
};

const writeReentry = {
  case: 'region-slot-write/guard-reentry',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    let inner;
    const reentry = api.createWorkflowSlot('reentry', v => {
      inner = e.leases.write({ count }, 1, w => w.put('count', count, 1n));
      return typeof v === 'number';
    });
    const outer = e.leases.write({ reentry }, 1, w => w.put('reentry', reentry, 1));
    return { inner: outcomeCode(() => inner), outer: outcomeCode(() => outer) };
  },
};

const writeClosed = {
  case: 'region-slot-write/scope-closed',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    e.leases.close();
    const stage = e.leases.write({ count }, 1, w => w.put('count', count, 1n));
    return { stage: outcomeCode(() => stage) };
  },
};

const writeFrameModes = paramCase('region-slot-write/passthrough-and-currentness', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const score = numberSlot(api);
  const runs = {
    'reject-passthrough': () => e.leases.write({ count }, 1, () => deny()),
    'frame-change': () => e.leases.write({ count }, 1, w => {
      const put = w.put('count', count, 1n);
      if (put.status !== 'COMPLETE') return put;
      e.bump();
      return ok('r');
    }),
    'require-all-short': () => e.leases.write({ count, score }, 2, w => w.put('count', count, 1n), true),
  };
  const fn = runs[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return { stage: outcomeCode(() => fn()) };
}, ['reject-passthrough', 'frame-change', 'require-all-short']);

const writeStageOneShot = {
  case: 'region-slot-write/stage-one-shot',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const stage = stageOne(api, e, count);
    const resolution = e.resolution(['quantity']);
    const first = e.leases.contextEntries(stage, { count: ['quantity'] }, resolution);
    const second = e.leases.contextEntries(stage, { count: ['quantity'] }, resolution);
    return {
      first: first.status === 'COMPLETE'
        ? { size: first.value.size, entry: entryOut(first.value.get('count')) }
        : { code: first.reason.code },
      second: outcomeCode(() => second),
    };
  },
};

const regionSlotWriteCases = [writeStageClose, ...writeConflictModes, writeTwiceHeadroom, writeLimit, ...writeAsyncModes,
  writeThrows, writeReentry, writeClosed, ...writeFrameModes, writeStageOneShot];

// ---------------------------------------------------------------- family: region-slot-read

function stagePair(api, e) {
  const count = bigintSlot(api);
  const date = dateSlot(api);
  const when = new Date(0);
  const stage = e.leases.write({ count, date }, 2, w => {
    const a = w.put('count', count, 9007199254740993n);
    if (a.status !== 'COMPLETE') return a;
    return w.put('date', date, when);
  });
  if (stage.status !== 'COMPLETE') throw Error(`stage failed: ${stage.reason.code}`);
  return { count, date, when, stage: stage.value };
}

const readContextEntriesSuccess = {
  case: 'region-slot-read/context-entries-success',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const { count, when, stage } = stagePair(api, e);
    const entries = e.leases.contextEntries(stage, { count: ['quantity'], date: ['when'] },
      e.resolution(['quantity', 'when']));
    if (entries.status !== 'COMPLETE') return { entries: { code: entries.reason.code } };
    return {
      count: entryOut(entries.value.get('count')),
      date: { value: entries.value.get('date').value, epoch: entries.value.get('date').epoch },
      frozen: Object.isFrozen(entries.value.get('count')),
      dateValue: when,
    };
  },
};

const readContextEntriesModes = paramCase('region-slot-read/context-entries-invalid', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const stage = stageOne(api, e, count);
  const resolution = args[0] === 'duplicate-resolution'
    ? api.resolveEvidence(
      [{ key: 'quantity', accepts: ['authority'] }, { key: 'quantity', accepts: ['authority'] }],
      [{ key: 'quantity', origin: 'authority', state: 'known', value: 1,
        source: { id: 'authority', scope: 'shop', revision: '1' } }],
      e.current().context, { equal: Object.is }, 16)
    : e.resolution(['quantity']);
  const unknownState = api.resolveEvidence(
    [{ key: 'quantity', accepts: ['authority'] }],
    [{ key: 'quantity', origin: 'authority', state: 'unknown',
      source: { id: 'authority', scope: 'shop', revision: '1' } }],
    e.current().context, { equal: Object.is }, 16);
  const table = {
    'unknown-key': () => e.leases.contextEntries(stage, { count: ['not-declared'] }, resolution),
    'no-slot-evidence': () => e.leases.contextEntries(stage, {}, resolution),
    'extra-name': () => e.leases.contextEntries(stage, { count: ['quantity'], extra: ['quantity'] }, resolution),
    'duplicate-resolution': () => e.leases.contextEntries(stage, { count: ['quantity'] }, resolution),
    'empty-keys': () => e.leases.contextEntries(stage, { count: [] }, resolution),
    'unknown-state': () => e.leases.contextEntries(stage, { count: ['quantity'] }, unknownState),
    'array-evidence': () => e.leases.contextEntries(stage, ['count'], resolution),
    'null-evidence': () => e.leases.contextEntries(stage, null, resolution),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return { entries: outcomeCode(() => fn()) };
}, ['unknown-key', 'no-slot-evidence', 'extra-name', 'duplicate-resolution', 'empty-keys',
  'unknown-state', 'array-evidence', 'null-evidence']);

const readSuccess = {
  case: 'region-slot-read/read-success-roundtrip',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const { count, date, when, stage } = stagePair(api, e);
    const entries = e.leases.contextEntries(stage, { count: ['quantity'], date: ['when'] },
      e.resolution(['quantity', 'when']));
    if (entries.status !== 'COMPLETE') throw Error('entries failed');
    const read = e.leases.read({ count, date }, entries.value, 2,
      r => {
        const a = r.read('count', count);
        if (a.status !== 'COMPLETE') return a;
        const b = r.read('date', date);
        return b.status !== 'COMPLETE' ? b : ok({ count: a.value, date: b.value });
      }, true);
    return read.status === 'COMPLETE'
      ? { status: 'COMPLETE', count: read.value.count, dateMs: read.value.date.getTime(), sameDate: read.value.date === when }
      : { status: read.status, code: read.reason.code };
  },
};

const readTokenModes = paramCase('region-slot-read/read-token-mismatches', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const stage = stageOne(api, e, count);
  const entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
  if (entries.status !== 'COMPLETE') throw Error('entries failed');
  let entered = 0;
  const sameName = api.createWorkflowSlot('count', v => typeof v === 'bigint');
  const forged = { id: count.id, accepts: count.accepts };
  const runs = {
    'same-name-slot': () => e.leases.read({ count: sameName }, entries.value, 1,
      r => { entered += 1; return r.read('count', sameName); }),
    'forged-declared': () => e.leases.read({ count: forged }, entries.value, 1,
      r => { entered += 1; return r.read('count', forged); }),
    'undeclared-read': () => e.leases.read({ count }, entries.value, 1,
      r => { entered += 1; const v = r.read('missing', count); return v.status !== 'COMPLETE' ? v : ok(1); }),
    'missing-entry': () => e.leases.read({ count }, new Map(), 1,
      r => { entered += 1; return r.read('count', count); }),
  };
  const fn = runs[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return { read: outcomeCode(() => fn()), entered };
}, ['same-name-slot', 'forged-declared', 'undeclared-read', 'missing-entry']);

const readLimit = {
  case: 'region-slot-read/read-over-limit',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const stage = stageOne(api, e, count);
    const entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
    if (entries.status !== 'COMPLETE') throw Error('entries failed');
    const read = e.leases.read({ count }, entries.value, 1, r => {
      const a = r.read('count', count);
      if (a.status !== 'COMPLETE') return a;
      return r.read('count', count);
    });
    return { read: outcomeCode(() => read) };
  },
};

const readCurrentnessModes = paramCase('region-slot-read/read-currentness', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const score = numberSlot(api);
  const mode = args[0];
  let entries;
  if (mode === 'require-all-short') {
    const staged = e.leases.write({ count, score }, 2, w => {
      const a = w.put('count', count, 1n);
      if (a.status !== 'COMPLETE') return a;
      return w.put('score', score, 2);
    });
    entries = e.leases.contextEntries(staged.value, { count: ['quantity'], score: ['quantity'] },
      e.resolution(['quantity']));
  } else {
    const stage = stageOne(api, e, count);
    entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
  }
  if (entries.status !== 'COMPLETE') throw Error('entries failed');
  let entered = 0;
  const deferred = ['source-stale', 'expiry', 'revision', 'foreign'].includes(mode);
  const runRead = () => e.leases.read({ count: mode === 'require-all-short' ? count : count,
    ...(mode === 'require-all-short' ? { score } : {}) }, entries.value, mode === 'require-all-short' ? 2 : 1,
  r => {
    entered += 1;
    if (mode === 'frame-change') e.bump();
    return r.read('count', count);
  }, mode === 'require-all-short');
  if (deferred) {
    runRead();
    if (mode === 'source-stale') e.bump();
    if (mode === 'expiry') e.expire();
    if (mode === 'revision') e.reRev();
    if (mode === 'foreign') e.foreign();
    const again = e.leases.read({ count }, entries.value, 1, r => r.read('count', count));
    return { read: outcomeCode(() => again), entered };
  }
  return { read: outcomeCode(() => runRead()), entered };
}, ['require-all-short', 'frame-change', 'source-stale', 'expiry', 'revision', 'foreign']);

const readClosedModes = paramCase('region-slot-read/read-closed', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const stage = stageOne(api, e, count);
  const entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
  if (entries.status !== 'COMPLETE') throw Error('entries failed');
  if (args[0] === 'scope-closed') {
    e.leases.close();
    const read = e.leases.read({ count }, entries.value, 1, r => r.read('count', count));
    return { read: outcomeCode(() => read) };
  }
  if (args[0] === 'closed-during') {
    const read = e.leases.read({ count }, entries.value, 1, r => {
      const v = r.read('count', count);
      e.leases.close();
      return v;
    });
    return { read: outcomeCode(() => read) };
  }
  let saved;
  const read = e.leases.read({ count }, entries.value, 1, r => { saved = r; return r.read('count', count); });
  const after = saved.read('count', count);
  return { read: outcomeCode(() => read), afterClose: outcomeCode(() => after) };
}, ['scope-closed', 'closed-during', 'reader-after-close']);

const readAsyncModes = paramCase('region-slot-read/async-callback', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const stage = stageOne(api, e, count);
  const entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
  if (entries.status !== 'COMPLETE') throw Error('entries failed');
  let entered = 0;
  const callback = args[0] === 'async-function'
    ? (async () => { entered += 1; return ok(1); })
    : () => { entered += 1; return Promise.reject(Error('private marker')); };
  const read = e.leases.read({ count }, entries.value, 1, callback);
  return { read: outcomeCode(() => read), entered };
}, ['async-function', 'promise-return']);

const readPassthrough = {
  case: 'region-slot-read/outcome-passthrough',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const stage = stageOne(api, e, count);
    const entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
    if (entries.status !== 'COMPLETE') throw Error('entries failed');
    const read = e.leases.read({ count }, entries.value, 1, () => deny());
    return { read: outcomeCode(() => read) };
  },
};

const readFrameModes = paramCase('region-slot-read/frame-missing', (api, args) => {
  const epoch = args[0] === 'epoch-zero' ? 0 : args[0] === 'epoch-not-int' ? 1.5 : 1;
  const current = () => (args[0] === 'current-undefined' ? undefined
    : { epoch, context: { scope: 'shop', revisions: new Map([['authority', '1']]), asOf: 1 } });
  const leases = new api.SlotLeaseScope(current);
  const count = bigintSlot(api);
  if (args[0] === 'epoch-zero') {
    const staged = leases.write({ count }, 1, w => w.put('count', count, 1n));
    if (staged.status !== 'COMPLETE') return { stage: outcomeCode(() => staged) };
    const resolution = api.resolveEvidence(
      [{ key: 'quantity', accepts: ['authority'] }],
      [{ key: 'quantity', origin: 'authority', state: 'known', value: 1,
        source: { id: 'authority', scope: 'shop', revision: '1' } }],
      current().context, { equal: Object.is }, 16);
    const entries = leases.contextEntries(staged.value, { count: ['quantity'] }, resolution);
    if (entries.status !== 'COMPLETE') throw Error('entries failed');
    const read = leases.read({ count }, entries.value, 1, r => r.read('count', count));
    return { read: outcomeCode(() => read) };
  }
  if (args[0] === 'current-undefined') {
    const read = leases.read({ count }, new Map(), 1, r => r.read('count', count));
    return { read: outcomeCode(() => read) };
  }
  // viewLease calls frame() outside execute: the CURRENTNESS code surfaces as a throw
  const lease = leases.viewLease(new Map(), 8, fn => fn());
  return { viewLease: 'open', valid: lease.valid() };
}, ['current-undefined', 'epoch-zero', 'epoch-not-int']);

const literalModes = paramCase('region-slot-read/literal-rules', (api, args) => {
  const e = slotEnv(api);
  const count = bigintSlot(api);
  const forged = { id: count.id, accepts: count.accepts };
  const runs = {
    ok: () => e.leases.literal(count, 5n),
    'unregistered-slot': () => e.leases.literal(forged, 5n),
    'guard-reject': () => e.leases.literal(count, 1),
    'frame-change': () => {
      const sneaky = api.createWorkflowSlot('sneaky', v => {
        e.bump();
        return typeof v === 'bigint';
      });
      return e.leases.literal(sneaky, 1n);
    },
  };
  const fn = runs[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  const literalOutcome = fn();
  if (literalOutcome.status !== 'COMPLETE') return { literal: codeOf(literalOutcome) };
  const entry = literalOutcome.value;
  const read = e.leases.read({ count }, new Map([['count', entry]]), 1, r => r.read('count', count));
  return { literal: { entry: entryOut(entry) }, read: outcomeCode(() => read) };
}, ['ok', 'unregistered-slot', 'guard-reject', 'frame-change']);

const retainAndCurrent = {
  case: 'region-slot-read/retain-and-entries-current',
  input: [],
  run(api) {
    const e = slotEnv(api);
    const count = bigintSlot(api);
    const stage = stageOne(api, e, count);
    const entries = e.leases.contextEntries(stage, { count: ['quantity'] }, e.resolution(['quantity']));
    if (entries.status !== 'COMPLETE') throw Error('entries failed');
    const before = e.leases.entriesCurrent(entries.value, e.current());
    e.bump();
    const after = e.leases.entriesCurrent(entries.value, e.current());
    const hit = e.leases.retain(entries.value, new Set(['quantity']));
    const fresh = e.leases.retain(entries.value, new Set());
    const read = fresh.status === 'COMPLETE'
      ? e.leases.read({ count }, fresh.value, 1, r => r.read('count', count)) : { status: 'FAILED' };
    let view = null;
    if (fresh.status === 'COMPLETE') {
      const lease = e.leases.viewLease(fresh.value, 8, fn => fn());
      const good = lease.reader.read('count', count);
      const validAfterGood = lease.valid();
      const bad = lease.reader.read('missing', count);
      view = { validAfterGood, validAfterBad: lease.valid(),
        good: outcomeCode(() => good), bad: outcomeCode(() => bad) };
    }
    const overLimit = throwInfo(() => e.leases.viewLease(entries.value, 0, fn => fn()));
    return {
      currentBefore: before,
      currentAfterBump: after,
      evidenceHit: outcomeCode(() => hit),
      retain: outcomeCode(() => fresh),
      readAfterRetain: outcomeCode(() => read),
      viewLease: view,
      viewLeaseOverLimit: overLimit,
    };
  },
};

const regionSlotReadCases = [readContextEntriesSuccess, ...readContextEntriesModes, readSuccess,
  ...readTokenModes, readLimit, ...readCurrentnessModes, ...readClosedModes, ...readAsyncModes,
  readPassthrough, ...readFrameModes, ...literalModes, retainAndCurrent];

// ---------------------------------------------------------------- family: region-bind

/** Session run helper for capability-level cases (no region layout involved). */
async function bindSession(api, fn, verify = () => true) {
  const policy = { maxItems: 4, equal: Object.is,
    current: () => ({ epoch: 1, context: { scope: 'shop', revisions: new Map([['authority', '1']]), asOf: 1 } }) };
  const s = new api.StandardWorkflowSession({ maxCalls: 200, maxSteps: 300, maxDepth: 3 },
    { limits: CONTROL, knowledge: policy, current: () => true });
  const r = await s.run(fn, completion(verify));
  return { r, s };
}

/** Input entries with one number under key `value` (provenance via `quote`). */
function numberEntries(api) {
  const e = slotEnv(api);
  const value = api.createWorkflowSlot('value', v => typeof v === 'number' && Number.isSafeInteger(v));
  const staged = e.leases.write({ value }, 1, w => w.put('value', value, 5));
  if (staged.status !== 'COMPLETE') throw Error('stage failed');
  const resolution = api.resolveEvidence(
    [{ key: 'quote', accepts: ['authority'] }],
    [{ key: 'quote', origin: 'authority', state: 'known', value: 1,
      source: { id: 'authority', scope: 'shop', revision: '1' } }],
    e.current().context, { equal: Object.is }, 4);
  const entries = e.leases.contextEntries(staged.value, { value: ['quote'] }, resolution);
  if (entries.status !== 'COMPLETE') throw Error('entries failed');
  return { e, value, entries: entries.value };
}

const bindInvokeSuccess = {
  case: 'region-bind/function-invoke-success',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const { e, value, entries } = numberEntries(api);
    const env = { api, fx: ctx.doubles.fx, integer: value };
    const cap = capability(env, 'calc', v => v + 1);
    const options = { knowledge: { maxItems: 4, equal: Object.is, current: e.current }, current: () => true };
    const { r } = await bindSession(api, root =>
      api.invokeCapability(cap, [cap], { root, leases: e.leases, inputs: entries, maxBindings: 2, options }));
    if (r.status !== 'COMPLETE') return { status: r.status, code: r.reason.code };
    const staged = r.value;
    const back = e.leases.read({ value }, staged, 1, reader => reader.read('value', value));
    return {
      status: 'COMPLETE',
      output: back.status === 'COMPLETE' ? { value: back.value } : { code: back.reason.code },
      evidenceKeys: [...(staged.get('value')?.evidenceKeys ?? [])],
      sources: (staged.get('value')?.sources ?? []).map(s => ({ id: s.id, scope: s.scope, revision: s.revision })),
    };
  },
};

const bindIdentityModes = paramCase('region-bind/capability-identity', async (api, args, ctx) => {
  const { e, value, entries } = numberEntries(api);
  const env = { api, fx: ctx.doubles.fx, integer: value };
  const first = capability(env, 'dup', v => v);
  const second = capability(env, 'dup', v => v + 1);
  const forged = { ...first };
  const options = { knowledge: { maxItems: 4, equal: Object.is, current: e.current }, current: () => true };
  const invoke = (cap, allowed) => bindSession(api, root =>
    api.invokeCapability(cap, allowed, { root, leases: e.leases, inputs: entries, maxBindings: 2, options }));
  if (args[0] === 'forged') {
    const { r } = await invoke(forged, [forged]);
    return { dataMissing: api.capabilityData(forged) === undefined, invoke: codeOf(r) };
  }
  if (args[0] === 'same-name') {
    const { r } = await invoke(second, [first]);
    return { distinct: first !== second, invoke: codeOf(r) };
  }
  const { r } = await invoke(first, []);
  return { invoke: codeOf(r) };
}, ['forged', 'same-name', 'empty-allowed'], regionDoubles);

const bindThrowModes = paramCase('region-bind/bind-invalid', (api, args) => {
  const integer = api.createWorkflowSlot('integer', v => typeof v === 'number' && Number.isSafeInteger(v));
  const base = { id: 'calc', description: 'add one', inputs: { value: integer }, outputs: { value: integer },
    input: r => r.read('value', integer),
    node: { id: 'calc', goal: 'calc', requiredKnowledge: [], before: () => ok(undefined),
      run: v => ok(v), after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
    output: (v, w) => w.put('value', integer, v) };
  const patch = {
    'id-slash': { id: 'a/b' },
    'id-long': { id: 'x'.repeat(129) },
    'description-empty': { description: '  ' },
    'input-async': { input: async () => ok(1) },
    'output-async': { output: async () => ok(undefined) },
    'model-describe-empty': { model: { schema: {}, describe: '' } },
    'required-knowledge-missing': { node: { id: 'calc', goal: 'calc', before: () => ok(undefined),
      run: v => ok(v), after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) } },
    'required-knowledge-over': { node: { id: 'calc', goal: 'calc',
      requiredKnowledge: Array.from({ length: 4097 }, (_, i) => ({ key: `k${i}`, accepts: ['authority'] })),
      before: () => ok(undefined), run: v => ok(v), after: () => ok(undefined),
      project: () => ({ effect: 'none', detail: null }) } },
  };
  const regionCreateAsync = () => api.bindWorkflowRegion({
    id: 'child', description: 'child', inputs: {}, outputs: {}, input: () => ok(1), output: () => ok(undefined),
    node: { id: 'child', goal: 'child', requiredKnowledge: [], before: () => ok(undefined),
      after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
    create: async () => ok({}) });
  try {
    if (args[0] === 'region-create-async') regionCreateAsync();
    else api.bindWorkflowFunction({ ...base, ...patch[args[0]] });
    return { threw: false };
  } catch (e) { return { threw: true, message: e.message }; }
}, ['id-slash', 'id-long', 'description-empty', 'input-async', 'output-async', 'model-describe-empty',
  'required-knowledge-missing', 'required-knowledge-over', 'region-create-async']);

const bindRegionRequired = {
  case: 'region-bind/region-required-runner',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const { e, value } = numberEntries(api);
    const env = { api, fx: ctx.doubles.fx, integer: value };
    capability(env, 'leaf', v => v);
    const region = api.bindWorkflowRegion({
      id: 'child', description: 'child factory', inputs: {}, outputs: {},
      input: () => ok(1), output: () => ok(undefined),
      node: { id: 'child', goal: 'child', requiredKnowledge: [], before: () => ok(undefined),
        after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
      create: () => { ctx.doubles.fx.effect('create'); return ok({}); } });
    const options = { knowledge: { maxItems: 4, equal: Object.is, current: e.current }, current: () => true };
    const { r } = await bindSession(api, root =>
      api.invokeCapability(region, [region], { root, leases: e.leases, inputs: new Map(), maxBindings: 0, options }));
    return { result: codeOf(r) };
  },
};

const bindRegionDelegated = {
  case: 'region-bind/region-unauthorized-delegated',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const { e, value } = numberEntries(api);
    const env = { api, fx: ctx.doubles.fx, integer: value };
    const child = capability(env, 'leaf', v => v);
    let ran = 0;
    const region = api.bindWorkflowRegion({
      id: 'child', description: 'child factory', inputs: {}, outputs: {},
      input: () => ok(1), output: () => ok(undefined),
      node: { id: 'child', goal: 'child', requiredKnowledge: [], before: () => ok(undefined),
        after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
      create: () => { ctx.doubles.fx.effect('create'); return ok({
        id: 'child-def', goal: 'child', limits: { ...LIMITS, maxDescendantDepth: 0 },
        capabilities: [child], constraints: [], knowledge: { maxItems: 4, equal: Object.is,
          current: () => ({ epoch: 1, context: { scope: 'shop', revisions: new Map() } }) },
        current: () => true, requiredKnowledge: [], optionalKnowledge: [], contextSlots: {}, layout: [],
        refresh: () => ok({ changed: [], dependencies: [], observations: [], slotEvidence: {} }),
        plan: view => result(view, 'finish'), admit: () => ok(undefined),
        canSkip: () => ok(undefined), canRebind: () => ok(undefined), replay: 'never', complete: () => ok(1) }); } });
    const options = { knowledge: { maxItems: 4, equal: Object.is, current: e.current }, current: () => true };
    const { r } = await bindSession(api, root =>
      api.invokeCapability(region, [region], { root, leases: e.leases, inputs: new Map(), maxBindings: 0,
        options, delegated: [], runRegion: () => { ran += 1; return ok(undefined); } }));
    return { result: codeOf(r), ran };
  },
};

const bindRegionRunSuccess = {
  case: 'region-bind/region-runner-proof-required',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const { e, value } = numberEntries(api);
    const env = { api, fx: ctx.doubles.fx, integer: value };
    const options = { knowledge: { maxItems: 4, equal: Object.is, current: e.current }, current: () => true };
    const region = api.bindWorkflowRegion({
      id: 'child', description: 'child factory', inputs: {}, outputs: { value },
      input: () => ok(1), output: (v, w) => w.put('value', value, v),
      node: { id: 'child', goal: 'child', requiredKnowledge: [], before: () => ok(undefined),
        after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
      create: () => { ctx.doubles.fx.effect('create'); return ok({
        id: 'child-def', goal: 'child', limits: { ...LIMITS, maxDescendantDepth: 0 },
        capabilities: [], constraints: [], knowledge: options.knowledge, current: () => true,
        requiredKnowledge: [], optionalKnowledge: [], contextSlots: {}, layout: [],
        refresh: () => ok({ changed: [], dependencies: [], observations: [], slotEvidence: {} }),
        plan: view => result(view, 'finish'), admit: () => ok(undefined),
        canSkip: () => ok(undefined), canRebind: () => ok(undefined), replay: 'never', complete: () => ok(7) }); } });
    // runWorkflowRegion's public signature has no receiveProof, so a runner built on it
    // cannot hand the child proof to the factory: region-kind encode must fail closed.
    const { r } = await bindSession(api, root =>
      api.invokeCapability(region, [region], { root, leases: e.leases, inputs: new Map(), maxBindings: 2,
        options, delegated: [], runRegion: (childRoot, definition, input) =>
          api.runWorkflowRegion(childRoot, definition, input) }));
    return { result: codeOf(r) };
  },
};

const bindDataShape = {
  case: 'region-bind/capability-data-shape',
  input: [],
  run(api) {
    const integer = api.createWorkflowSlot('integer', v => typeof v === 'number' && Number.isSafeInteger(v));
    const cap = api.bindWorkflowFunction({
      id: 'calc', description: 'calc', inputs: { value: integer }, outputs: { value: integer },
      input: r => r.read('value', integer),
      node: { id: 'calc', goal: 'calc', requiredKnowledge: [], replay: 'pure-read-only',
        before: () => ok(undefined), run: v => ok(v), after: () => ok(undefined),
        project: () => ({ effect: 'none', detail: null }) },
      output: (v, w) => w.put('value', integer, v),
      model: { schema: { type: 'object' }, describe: 'model-backed' } });
    const data = api.capabilityData(cap);
    return {
      capability: { id: cap.id, kind: cap.kind, frozen: Object.isFrozen(cap) },
      replay: data.replay,
      inputsFrozen: Object.isFrozen(data.inputs),
      inputNames: Object.keys(data.inputs),
      modelFrozen: Object.isFrozen(data.model),
      modelDescribe: data.model.describe,
      invokeIsFunction: typeof data.invoke === 'function',
    };
  },
};

const regionBindCases = [bindInvokeSuccess, ...bindIdentityModes, ...bindThrowModes, bindRegionRequired,
  bindRegionDelegated, bindRegionRunSuccess, bindDataShape];

// ---------------------------------------------------------------- family: region-run

const runAnchorFinish = {
  case: 'region-run/anchor-finish',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v + 1);
    const d = env.region({ capabilities: [read], layout: [
      { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }],
      plan: view => result(view, accepted(view, 'read') ? 'finish' : 'continue'),
      complete: view => view.reader.read(`${idOf(view, 'read')}/value`, env.integer) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 6));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const runInsertRebind = {
  case: 'region-run/insert-rebind-edit',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v + 1);
    const double = capability(env, 'double', v => v * 2);
    const final = capability(env, 'final', v => v + 1);
    let edited = false;
    const d = env.region({
      capabilities: [read, double, final],
      layout: [
        { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } },
        { kind: 'gap', id: 'flex', templates: [], seed: [] },
        { kind: 'anchor', id: 'final', node: { alias: 'c', capability: 'final', input: { value: ref('a') } } }],
      plan: view => {
        if (!edited && accepted(view, 'read')) {
          edited = true;
          return result(view, 'continue', [
            { kind: 'insert', gap: 'flex', node: { alias: 'b', capability: 'double', input: { value: ref(idOf(view, 'read')) } } },
            { kind: 'rebind', node: idOf(view, 'final'), input: 'value', to: ref('b') }]);
        }
        return result(view, accepted(view, 'final') ? 'finish' : 'continue');
      },
      complete: view => view.reader.read(`${idOf(view, 'final')}/value`, env.integer) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 13));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const runReuseMoveSkipRemove = {
  case: 'region-run/reuse-move-skip-remove',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v + 1);
    const extra = capability(env, 'extra', v => v * 3);
    const final = capability(env, 'final', v => v + 1);
    let edited = false;
    const d = env.region({
      capabilities: [read, extra, final],
      layout: [
        { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } },
        { kind: 'gap', id: 'flex', templates: [{ alias: 'template', capability: 'extra', input: { value: literal(2) } }], seed: ['template'] },
        { kind: 'anchor', id: 'final', node: { alias: 'c', capability: 'final', input: { value: ctxRef('quote') } } }],
      plan: view => {
        if (!edited) {
          edited = true;
          const seed = idOf(view, 'extra');
          return result(view, 'continue', [
            { kind: 'reuse', gap: 'flex', template: 'template', alias: 'one' },
            { kind: 'reuse', gap: 'flex', template: 'template', alias: 'two', before: 'one' },
            { kind: 'move', node: 'one', before: 'two' },
            { kind: 'skip', node: seed },
            { kind: 'remove', node: 'two' },
            { kind: 'rebind', node: idOf(view, 'final'), input: 'value', to: ref('one') }]);
        }
        return result(view, accepted(view, 'final') ? 'finish' : 'continue');
      },
      complete: view => view.reader.read(`${idOf(view, 'final')}/value`, env.integer) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 7));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

/** Real interaction submit; the clarify feedback must be observed by the region. */
function clarifyInteraction(api, env, value) {
  return async (_view, root) => {
    const interaction = new api.InteractionElement({ onPrompt: (p, actual) => {
      setImmediate(() => actual.submit({ intentId: p.intentId, revision: p.revision,
        decisionKey: p.decisionKey, action: 'submit', values: { quote: value } }));
    } });
    const response = await interaction.runIn(root, scope => scope.resolve(0, (_s, event) => {
      if (event.kind === 'initial') {
        return ok({ kind: 'clarify', state: 1, prompt: { decisionKey: 'quote', title: 'quote',
          actions: ['submit'], fields: [{ id: 'quote', kind: 'number', label: 'quote', required: true }] } });
      }
      if (event.response.action !== 'submit' || typeof event.response.values.quote !== 'number') return deny();
      return ok({ kind: 'ready', intent: event.response.values.quote });
    }));
    if (response.status !== 'COMPLETE') return response;
    env.change(response.value);
    return ok(undefined);
  };
}

const runFeedbackReopens = {
  case: 'region-run/feedback-reopens-affected',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const vehicle = capability(env, 'vehicle', v => v);
    const quote = capability(env, 'quote', v => v * 2);
    const final = capability(env, 'final', v => v + 1);
    let asked = false;
    const d = env.region({
      capabilities: [vehicle, quote, final],
      layout: [
        { kind: 'anchor', id: 'vehicle', node: { alias: 'a', capability: 'vehicle', input: { value: ctxRef('vehicle') } } },
        { kind: 'anchor', id: 'quote', node: { alias: 'b', capability: 'quote', input: { value: ctxRef('quote') } } },
        { kind: 'anchor', id: 'final', node: { alias: 'c', capability: 'final', input: { value: ref('b') } } }],
      plan: view => {
        if (accepted(view, 'final') && !asked) { asked = true; return result(view, 'clarify'); }
        return result(view, accepted(view, 'final') ? 'finish' : 'continue');
      },
      clarify: clarifyInteraction(api, env, 3),
      complete: view => view.reader.read(`${idOf(view, 'final')}/value`, env.integer) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 7));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const runNestedRegions = {
  case: 'region-run/nested-child-regions',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const bundle = api.createWorkflowSlot('bundle', v => typeof v === 'object' && v !== null
      && 'quantity' in v && typeof v.quantity === 'bigint' && 'date' in v && v.date instanceof Date);
    const value = { quantity: 9007199254740993n, date: new Date(0) };
    const leaf = api.bindWorkflowFunction({
      id: 'leaf', description: 'native leaf', inputs: { value: bundle }, outputs: { value: bundle },
      input: r => r.read('value', bundle),
      node: { id: 'leaf', goal: 'native leaf', requiredKnowledge: [], before: () => ok(undefined),
        run: v => { ctx.doubles.fx.effect('leaf'); return ok(v); }, after: () => ok(undefined),
        project: () => ({ effect: 'none', detail: null }) },
      output: (v, w) => w.put('value', bundle, v) });
    const make = (name, inner, delegated, depth) => ({
      ...env.region({}), id: name, goal: name, current: () => true,
      limits: { ...LIMITS, maxDescendantDepth: depth }, capabilities: delegated,
      contextSlots: { value: bundle },
      layout: [{ kind: 'anchor', id: 'call', node: { alias: 'call', capability: inner.id, input: { value: ctxRef('value') } } }],
      refresh: (input, _root, _prev, w) => {
        const written = w.put('value', bundle, input);
        return written.status !== 'COMPLETE' ? written : ok({
          changed: [], dependencies: [{ key: 'vehicle', dependsOn: [] }, { key: 'quote', dependsOn: [] }],
          observations: [
            { key: 'vehicle', origin: 'authority', state: 'known', value: input, source: { id: 'vehicle', scope: 'shop', revision: '1' } },
            { key: 'quote', origin: 'authority', state: 'known', value: 5, source: { id: 'quote', scope: 'shop', revision: '1' } }],
          slotEvidence: { value: ['vehicle'] } });
      },
      plan: view => result(view, accepted(view, inner.id) ? 'finish' : 'continue'),
      complete: view => view.reader.read(`${idOf(view, inner.id)}/value`, bundle) });
    const wrap = (name, inner, delegated, depth) => api.bindWorkflowRegion({
      id: name, description: name, inputs: { value: bundle }, outputs: { value: bundle },
      input: r => r.read('value', bundle), output: (v, w) => w.put('value', bundle, v),
      node: { id: name, goal: name, requiredKnowledge: [], before: () => ok(undefined),
        after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
      create: () => { ctx.doubles.fx.effect(name); return ok(make(name, inner, delegated, depth)); } });
    const grandchild = wrap('grandchild', leaf, [leaf], 0);
    const child = wrap('child', grandchild, [grandchild, leaf], 1);
    const d = make('outer', child, [child, grandchild, leaf], 2);
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, value), completion(v => v === value));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const runInitialSeed = {
  case: 'region-run/initial-seed-after-gap',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v + 1);
    const d = env.region({
      capabilities: [read],
      layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: view => result(view, accepted(view, 'read') ? 'finish' : 'continue'),
      complete: view => view.reader.read(`${idOf(view, 'read')}/value`, env.integer) });
    const s = env.session();
    const initial = [{ alias: 'x', capability: 'read', input: { value: literal(3) } }];
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined, initial), completion(v => v === 4));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const runNoProgress = {
  case: 'region-run/no-progress-limit',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    const d = env.region({ plan: view => result(view, 'continue') });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env) };
  },
};

const runClarifyNoCallback = {
  case: 'region-run/clarify-without-callback',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    const d = env.region({ plan: view => result(view, 'clarify') });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env) };
  },
};

const runPrematureFinish = {
  case: 'region-run/premature-finish',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v);
    const d = env.region({ capabilities: [read], layout: [
      { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }],
      plan: view => result(view, 'finish') });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const runDefinitionModes = paramCase('region-run/definition-invalid', async (api, args, ctx) => {
  const env = regionEnv(api, ctx);
  const badLimits = { ...LIMITS, maxCandidateBytes: 0 };
  const table = {
    'limits-bad': () => env.region({ limits: badLimits }),
    'missing-callback': () => { const d = env.region({}); delete d.admit; return d; },
    'knowledge-oversize': () => env.region({ requiredKnowledge: [
      { key: 'a', accepts: ['authority'] }, { key: 'b', accepts: ['authority'] }, { key: 'c', accepts: ['authority'] }] }),
    'bad-replay': () => env.region({ replay: 'sometimes' }),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  const d = fn();
  const s = env.session();
  const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
  return { ...regionOutcome(r), trace: regionTrace(env) };
}, ['limits-bad', 'missing-callback', 'knowledge-oversize', 'bad-replay']);

const runWorkBudget = {
  case: 'region-run/work-budget-starved',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    const d = env.region({});
    // refresh alone needs ~206k work units (structural+view+3*graph+scans); 150000 starves it
    // after the root admission (~99k) already succeeded.
    const s = new api.StandardWorkflowSession({ maxCalls: 10, maxSteps: 10, maxDepth: 2 },
      { limits: { ...CONTROL, maxWork: 150000 }, knowledge: env.policy, current: () => true });
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env) };
  },
};

const runAbortMidRun = {
  case: 'region-run/abort-mid-run',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const controller = new AbortController();
    let seen = 0;
    const read = capability(env, 'read', v => v + 1);
    const double = capability(env, 'double', v => v * 2);
    let edited = false;
    const d = env.region({
      capabilities: [read, double],
      layout: [
        { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } },
        { kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: view => {
        if (!edited && accepted(view, 'read')) {
          edited = true;
          return result(view, 'continue', [
            { kind: 'insert', gap: 'flex', node: { alias: 'b', capability: 'double', input: { value: ref(idOf(view, 'read')) } } }]);
        }
        return result(view, accepted(view, 'double') ? 'finish' : 'continue');
      },
      complete: view => view.reader.read(`${idOf(view, 'double')}/value`, env.integer) });
    const s = new api.StandardWorkflowSession(ROOT, {
      limits: CONTROL, knowledge: env.policy, current: () => true, signal: controller.signal,
      observe: r => {
        env.trace.push(r);
        if (env.log && r.kind === 'region') {
          seen += 1;
          env.log.log('region', { seq: r.seq, action: r.action, reason: r.reason });
          controller.abort();
        }
      } });
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), eventsSeen: seen, runs: nodeRuns(s), skips: skipCount(s) };
  },
};

// RV-W03-1: async refresh whose puts run in the sync prefix (before the first await)
// execute inside the still-open write lease (workflow-region.ts:273-283, JS async semantics).
const runAsyncRefreshSyncPrefix = {
  case: 'region-run/async-refresh-sync-prefix',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const d = env.region({
      refresh: async (_input, _root, _prev, w) => {
        const a = w.put('vehicle', env.integer, 7);
        if (a.status !== 'COMPLETE') return a;
        const b = w.put('quote', env.integer, 5);
        if (b.status !== 'COMPLETE') return b;
        return ok({ changed: [], dependencies: [{ key: 'vehicle', dependsOn: [] }, { key: 'quote', dependsOn: [] }],
          observations: [
            { key: 'vehicle', origin: 'authority', state: 'known', value: 7, source: { id: 'vehicle', scope: 'shop', revision: '1' } },
            { key: 'quote', origin: 'authority', state: 'known', value: 5, source: { id: 'quote', scope: 'shop', revision: '1' } }],
          slotEvidence: { vehicle: ['vehicle'], quote: ['quote'] } });
      },
      plan: view => result(view, 'finish'),
      complete: () => ok(7) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 7));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

// RV-W03-1 counterpart: puts after an await land on a closed writer -> late ->
// refresh fails WORKFLOW_SLOT_CLOSED (workflow-slots.ts:261, workflow-region.ts:284).
const runAsyncRefreshLatePut = {
  case: 'region-run/async-refresh-late-put',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const d = env.region({
      refresh: async (_input, _root, _prev, w) => {
        await new Promise(res => setImmediate(res));
        const a = w.put('vehicle', env.integer, 7);
        if (a.status !== 'COMPLETE') return a;
        return ok({ changed: [], dependencies: [{ key: 'vehicle', dependsOn: [] }],
          observations: [
            { key: 'vehicle', origin: 'authority', state: 'known', value: 7, source: { id: 'vehicle', scope: 'shop', revision: '1' } },
            { key: 'quote', origin: 'authority', state: 'known', value: 5, source: { id: 'quote', scope: 'shop', revision: '1' } }],
          slotEvidence: { vehicle: ['vehicle'], quote: ['quote'] } });
      },
      plan: view => result(view, 'finish'),
      complete: () => ok(7) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

// RV-W03-2: a sync refresh that throws has no catch in the write callback
// (workflow-region.ts:273-281): the exception escapes through the write execute
// (WORKFLOW_SLOT_INVALID) and refresh maps the incomplete stage to WORKFLOW_SLOT_CLOSED.
const runSyncRefreshThrow = {
  case: 'region-run/sync-refresh-throw',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    const d = env.region({ refresh: () => { throw Error('WORKFLOW_REGION_KNOWLEDGE'); },
      plan: view => result(view, 'finish'), complete: () => ok(7) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const regionRunCases = [runAnchorFinish, runInsertRebind, runReuseMoveSkipRemove, runFeedbackReopens,
  runNestedRegions, runInitialSeed, runNoProgress, runClarifyNoCallback, runPrematureFinish,
  ...runDefinitionModes, runWorkBudget, runAbortMidRun, runAsyncRefreshSyncPrefix,
  runAsyncRefreshLatePut, runSyncRefreshThrow];

// ---------------------------------------------------------------- family: region-proposal

const proposalCopy = {
  case: 'region-proposal/candidate-copy',
  input: [],
  run(api) {
    const out = api.candidate({ a: 1, b: [true, null, 'x'] }, LIMITS);
    return {
      frozen: Object.isFrozen(out),
      arrayFrozen: Object.isFrozen(out.b),
      nullProto: Object.getPrototypeOf(out) === null,
      equal: out.a === 1 && out.b[0] === true && out.b[1] === null && out.b[2] === 'x',
    };
  },
};

const proposalLimitModes = paramCase('region-proposal/candidate-limits', (api, args) => {
  const table = {
    bytes: () => api.candidate({ s: 'x'.repeat(20000) }, LIMITS),
    'bytes-sum': () => api.candidate(Object.fromEntries(
      Array.from({ length: 2000 }, (_, i) => [`k${i}`, 'y'.repeat(16)])), LIMITS),
    depth: () => {
      let node = 1;
      for (let i = 0; i < 20; i += 1) node = [node];
      return api.candidate(node, LIMITS);
    },
    items: () => api.candidate(Array.from({ length: 2000 }, (_, i) => i), LIMITS),
    'array-oversize': () => api.candidate({ n: 2000, list: Array.from({ length: 2000 }, (_, i) => i) }, LIMITS),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return throwInfo(() => fn());
}, ['bytes', 'bytes-sum', 'depth', 'items', 'array-oversize']);

const proposalCycleModes = paramCase('region-proposal/candidate-cycle', (api, args) => {
  if (args[0] === 'self') {
    const obj = { v: 1 };
    obj.self = obj;
    return throwInfo(() => api.candidate(obj, LIMITS));
  }
  const shared = { v: 1 };
  return throwInfo(() => api.candidate({ a: shared, b: shared }, LIMITS));
}, ['self', 'sibling-reuse']);

const proposalValueModes = paramCase('region-proposal/candidate-values', (api, args) => {
  const accessor = {};
  Object.defineProperty(accessor, 'x', { enumerable: true, get: () => 1 });
  const table = {
    function: () => api.candidate({ f: () => 1 }, LIMITS),
    proxy: () => api.candidate(new Proxy({}, {}), LIMITS),
    accessor: () => api.candidate(accessor, LIMITS),
    undefined: () => api.candidate({ x: undefined }, LIMITS),
    bigint: () => api.candidate({ x: 1n }, LIMITS),
    nonfinite: () => api.candidate({ x: Number.POSITIVE_INFINITY }, LIMITS),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return throwInfo(() => fn());
}, ['function', 'proxy', 'accessor', 'undefined', 'bigint', 'nonfinite']);

const proposalKeyModes = paramCase('region-proposal/candidate-unsafe-keys', (api, args) => {
  const protoKey = {};
  Object.defineProperty(protoKey, '__proto__', { value: 1, enumerable: true, configurable: true, writable: true });
  const longKey = { [`k${'x'.repeat(20000)}`]: 1 };
  const table = {
    constructor: () => api.candidate({ constructor: 1 }, LIMITS),
    prototype: () => api.candidate({ prototype: 1 }, LIMITS),
    'proto-define': () => api.candidate(protoKey, LIMITS),
    'proto-parse': () => api.candidate(JSON.parse('{"__proto__": 1}'), LIMITS),
    'long-key': () => api.candidate(longKey, LIMITS),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  return throwInfo(() => fn());
}, ['constructor', 'prototype', 'proto-define', 'proto-parse', 'long-key']);

const proposalFieldModes = paramCase('region-proposal/proposal-fields', (api, args) => {
  const base = { runId: 'run-1', regionId: 'region-1', planRevision: 0, factRevision: 1, edits: [], action: 'continue' };
  const table = {
    ok: () => api.proposal(base, LIMITS),
    'missing-field': () => api.proposal({ ...base, factRevision: undefined }, LIMITS),
    'extra-field': () => api.proposal({ ...base, oops: 1 }, LIMITS),
    'bad-action': () => api.proposal({ ...base, action: 'pause' }, LIMITS),
    'edits-over': () => api.proposal({ ...base, edits: Array.from({ length: 9 }, () => ({ kind: 'skip', node: 'n1' })) }, LIMITS),
    'plan-not-int': () => api.proposal({ ...base, planRevision: 1.5 }, LIMITS),
    'runid-not-opaque': () => api.proposal({ ...base, runId: 'has space' }, LIMITS),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  try {
    const out = fn();
    return { ok: true, action: out.action, frozen: Object.isFrozen(out) };
  } catch (e) { return { ok: false, message: e.message }; }
}, ['ok', 'missing-field', 'extra-field', 'bad-action', 'edits-over', 'plan-not-int', 'runid-not-opaque']);

const proposalBindingModes = paramCase('region-proposal/slot-binding-rules', (api, args) => {
  const base = { runId: 'run-1', regionId: 'region-1', planRevision: 0, factRevision: 1, action: 'continue' };
  const to = {
    'literal-ok': { kind: 'literal', value: 5 },
    'context-proto-name': { kind: 'context', slot: '__proto__' },
    'context-slash': { kind: 'context', slot: 'a/b' },
    'unknown-kind': { kind: 'mystery' },
    'context-extra-field': { kind: 'context', slot: 'q', extra: 1 },
    'result-bad-node': { kind: 'result', node: 'not ok!', slot: 'v' },
    'result-ok': { kind: 'result', node: 'n1', slot: 'v' },
  };
  try {
    const out = api.proposal({ ...base,
      edits: [{ kind: 'rebind', node: 'n1', input: 'value', to: to[args[0]] }] }, LIMITS);
    return { ok: true, to: out.edits[0].to };
  } catch (e) { return { ok: false, message: e.message }; }
}, ['literal-ok', 'context-proto-name', 'context-slash', 'unknown-kind', 'context-extra-field',
  'result-bad-node', 'result-ok']);

const proposalNodeModes = paramCase('region-proposal/node-proposal-rules', (api, args) => {
  const table = {
    ok: () => api.nodeProposal({ alias: 'a', capability: 'c', input: {} }, LIMITS),
    'alias-not-opaque': () => api.nodeProposal({ alias: 'bad alias', capability: 'c', input: {} }, LIMITS),
    'input-not-object': () => api.nodeProposal({ alias: 'a', capability: 'c', input: [] }, LIMITS),
    'initial-nested': () => api.nodeProposal({ alias: 'r', capability: 'region', input: {},
      initial: [{ alias: 'x', capability: 'leaf', input: {} }] }, LIMITS),
    'initial-over-max': () => api.nodeProposal({ alias: 'r', capability: 'region', input: {},
      initial: Array.from({ length: 41 }, (_, i) => ({ alias: `x${i}`, capability: 'leaf', input: {} })) }, LIMITS),
  };
  const fn = table[args[0]];
  if (fn === undefined) throw Error(`unknown mode ${args[0]}`);
  try {
    const out = fn();
    return { ok: true, alias: out.alias, initial: out.initial === undefined ? null : out.initial.length };
  } catch (e) { return { ok: false, message: e.message }; }
}, ['ok', 'alias-not-opaque', 'input-not-object', 'initial-nested', 'initial-over-max']);

// RV-W03-3: nodeProposal input keys pass slotName (workflow-region-proposal.ts:78):
// 'a/b' and over-128-byte keys reject the whole proposal.
const proposalNodeInputKeyModes = paramCase('region-proposal/node-input-key', (api, args) => {
  const key = args[0] === 'slash' ? 'a/b' : 'k'.repeat(200);
  const base = { runId: 'run-1', regionId: 'region-1', planRevision: 0, factRevision: 1, action: 'continue' };
  return throwInfo(() => api.proposal({ ...base,
    edits: [{ kind: 'insert', gap: 'g', node: { alias: 'a', capability: 'x',
      input: { [key]: { kind: 'literal', value: 1 } } } }] }, LIMITS));
}, ['slash', 'long']);

const proposalBatchAtomic = {
  case: 'region-proposal/invalid-batch-atomic',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v);
    const final = capability(env, 'final', v => v);
    const d = env.region({
      capabilities: [read, final],
      layout: [
        { kind: 'gap', id: 'flex', templates: [{ alias: 'seed', capability: 'read', input: { value: ctxRef('quote') } }], seed: ['seed'] },
        { kind: 'anchor', id: 'anchor', node: { alias: 'b', capability: 'final', input: { value: ref('seed') } } }],
      plan: view => result(view, 'continue', [
        { kind: 'reuse', gap: 'flex', template: 'seed', alias: 'new' },
        { kind: 'remove', node: idOf(view, 'read') }]),
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const proposalEditModes = paramCase('region-proposal/edit-rejections', async (api, args, ctx) => {
  const env = regionEnv(api, ctx);
  env.api = api;
  const read = capability(env, 'read', v => v);
  const extra = capability(env, 'extra', v => v * 3);
  const layout = args[0] === 'gap-behind-cursor'
    ? [
      { kind: 'gap', id: 'early', templates: [{ alias: 't', capability: 'extra', input: { value: literal(1) } }], seed: [] },
      { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }]
    : [
      { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } },
      { kind: 'gap', id: 'flex', templates: [{ alias: 't', capability: 'extra', input: { value: literal(1) } }], seed: ['t'] }];
  const edits = view => {
    // per-mode lazy construction: idOf only for modes whose layout has the node
    const mode = args[0];
    if (mode === 'gap-behind-cursor') {
      return [{ kind: 'insert', gap: 'early', node: { alias: 'n', capability: 'extra', input: { value: literal(1) } } }];
    }
    if (mode === 'template-missing') {
      return [{ kind: 'reuse', gap: 'flex', template: 'nope', alias: 'n' }];
    }
    if (mode === 'skip-required') {
      return [{ kind: 'skip', node: idOf(view, 'read') }];
    }
    if (mode === 'move-stale') {
      return [{ kind: 'skip', node: idOf(view, 'extra') }, { kind: 'move', node: idOf(view, 'extra') }];
    }
    if (mode === 'rebind-missing-input') {
      return [{ kind: 'rebind', node: idOf(view, 'read'), input: 'nope', to: literal(1) }];
    }
    return [{ kind: 'insert', gap: 'flex', before: idOf(view, 'read'),
      node: { alias: 'n', capability: 'extra', input: { value: literal(1) } } }];
  };
  const d = env.region({
    capabilities: [read, extra], layout,
    plan: view => (accepted(view, 'read')
      ? result(view, 'continue', edits(view))
      : result(view, 'continue')),
    complete: () => ok(1) });
  const s = env.session();
  const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
  return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
}, ['gap-behind-cursor', 'template-missing', 'skip-required', 'move-stale', 'rebind-missing-input',
  'before-not-pending'], regionDoubles);

const regionProposalCases = [proposalCopy, ...proposalLimitModes, ...proposalCycleModes,
  ...proposalValueModes, ...proposalKeyModes, ...proposalFieldModes, ...proposalBindingModes,
  ...proposalNodeModes, ...proposalNodeInputKeyModes, proposalBatchAtomic, ...proposalEditModes];

// ---------------------------------------------------------------- family: region-model

/** Capability carrying a model declaration (required for model access projection). */
function modelCapability(env, name, action) {
  return env.api.bindWorkflowFunction({
    id: name, description: name, inputs: { value: env.integer }, outputs: { value: env.integer },
    input: r => r.read('value', env.integer),
    node: { id: name, goal: name, requiredKnowledge: [], replay: 'pure-read-only',
      before: () => ok(undefined),
      run: v => { env.fx.effect(name); return ok(action(v)); },
      after: () => ok(undefined), project: () => ({ effect: 'none', detail: null }) },
    output: (v, w) => w.put('value', env.integer, v),
    model: { schema: { type: 'object' }, describe: 'model-backed calculator' } });
}

const modelNativeSuccess = {
  case: 'region-model/native-plan-success',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const calc = modelCapability(env, 'calc', v => v + 1);
    const d = env.region({ capabilities: [calc], layout: [
      { kind: 'anchor', id: 'calc', node: { alias: 'a', capability: 'calc', input: { value: ctxRef('quote') } } }],
      plan: view => result(view, accepted(view, 'calc') ? 'finish' : 'continue'),
      complete: view => view.reader.read(`${idOf(view, 'calc')}/value`, env.integer) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 6));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const modelPlanSuccess = {
  case: 'region-model/model-plan-success',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const calc = modelCapability(env, 'calc', v => v + 1);
    let planned = false;
    const d = env.region({
      capabilities: [calc],
      layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: (view, root) => {
        if (planned) return result(view, accepted(view, 'calc') ? 'finish' : 'continue');
        planned = true;
        const raw = { runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
          factRevision: view.factRevision, action: 'continue', edits: [
            { kind: 'insert', gap: 'flex', node: { alias: 'm', capability: 'calc', input: { value: literal(1) } } }] };
        api.registerModelJson({ json: raw, requestId: 'req-1', attempt: 1 }, root.runId, root.scopeId, api.modelPlan(root));
        return ok({ source: 'model', proposal: raw,
          access: { capabilities: ['calc'], contextSlots: ['quote'], resultSlots: [] } });
      },
      complete: view => view.reader.read(`${idOf(view, 'calc')}/value`, env.integer) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(v => v === 2));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const modelAccessModes = paramCase('region-model/model-access-denied', async (api, args, ctx) => {
  const env = regionEnv(api, ctx);
  env.api = api;
  const calc = modelCapability(env, 'calc', v => v + 1);
  const d = env.region({
    capabilities: [calc],
    layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
    plan: (view, root) => {
      const raw = { runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
        factRevision: view.factRevision, action: 'continue', edits: [
          { kind: 'insert', gap: 'flex', node: { alias: 'm', capability: 'calc',
            input: { value: args[0] === 'unprojected-slot' ? ctxRef('quote') : literal(1) } } }] };
      api.registerModelJson({ json: raw, requestId: 'req-1', attempt: 1 }, root.runId, root.scopeId, api.modelPlan(root));
      return ok({ source: 'model', proposal: raw, access: {
        capabilities: args[0] === 'unprojected-capability' ? [] : ['calc'],
        contextSlots: args[0] === 'unprojected-slot' ? [] : ['quote'],
        resultSlots: [] } });
    },
    complete: () => ok(1) });
  const s = env.session();
  const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
  return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
}, ['unprojected-capability', 'unprojected-slot'], regionDoubles);

const modelRelabeled = {
  case: 'region-model/relabeled-native-model-json',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const calc = modelCapability(env, 'calc', v => v);
    const d = env.region({
      capabilities: [calc],
      layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: (view, root) => {
        const raw = { runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
          factRevision: view.factRevision, action: 'finish', edits: [] };
        api.registerModelJson({ json: raw, requestId: 'req-1', attempt: 1 }, root.runId, root.scopeId, api.modelPlan(root));
        return ok({ source: 'native', proposal: raw });
      },
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const modelForged = {
  case: 'region-model/forged-model-object',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const calc = modelCapability(env, 'calc', v => v);
    const d = env.region({
      capabilities: [calc],
      layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: view => ok({ source: 'model', proposal: {
        runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
        factRevision: view.factRevision, action: 'finish', edits: [] },
        access: { capabilities: ['calc'], contextSlots: ['quote'], resultSlots: [] } }),
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const modelSingleConsumption = {
  case: 'region-model/model-json-single-consumption',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const calc = modelCapability(env, 'calc', v => v + 1);
    let raw = null;
    let planned = 0;
    const d = env.region({
      capabilities: [calc],
      layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: (view, root) => {
        planned += 1;
        if (planned === 1) {
          raw = { runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
            factRevision: view.factRevision, action: 'continue', edits: [
              { kind: 'insert', gap: 'flex', node: { alias: 'm', capability: 'calc', input: { value: literal(1) } } }] };
          api.registerModelJson({ json: raw, requestId: 'req-1', attempt: 1 }, root.runId, root.scopeId, api.modelPlan(root));
          return ok({ source: 'model', proposal: raw,
            access: { capabilities: ['calc'], contextSlots: ['quote'], resultSlots: [] } });
        }
        // same object, never re-registered: already consumed by the first choose
        return ok({ source: 'model', proposal: raw,
          access: { capabilities: ['calc'], contextSlots: ['quote'], resultSlots: [] } });
      },
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), planned, runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const modelForeignScope = {
  case: 'region-model/model-json-foreign-run',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const calc = modelCapability(env, 'calc', v => v);
    const d = env.region({
      capabilities: [calc],
      layout: [{ kind: 'gap', id: 'flex', templates: [], seed: [] }],
      plan: (view, root) => {
        const raw = { runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
          factRevision: view.factRevision, action: 'finish', edits: [] };
        api.registerModelJson({ json: raw, requestId: 'req-1', attempt: 1 }, 'other-run', root.scopeId, api.modelPlan(root));
        return ok({ source: 'model', proposal: raw,
          access: { capabilities: ['calc'], contextSlots: ['quote'], resultSlots: [] } });
      },
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const regionModelCases = [modelNativeSuccess, modelPlanSuccess, ...modelAccessModes, modelRelabeled,
  modelForged, modelSingleConsumption, modelForeignScope];

// ---------------------------------------------------------------- family: region-failure-channels

const failureStop = {
  case: 'region-failure-channels/controlled-failed-stop',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v);
    const d = env.region({ capabilities: [read], layout: [
      { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }],
      plan: view => result(view, 'stop') });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const failureSwallowModes = paramCase('region-failure-channels/sync-throw-swallowed', async (api, args, ctx) => {
  const env = regionEnv(api, ctx);
  env.api = api;
  const read = capability(env, 'read', v => v);
  const d = args[0] === 'layout-bad-kind'
    ? env.region({ capabilities: [read], layout: [
      { kind: 'circle', id: 'weird', node: { alias: 'a', capability: 'read', input: {} } }],
      complete: () => ok(1) })
    : env.region({ capabilities: [read], plan: view => ok({ source: 'native', proposal: {
      runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
      factRevision: view.factRevision, action: 'finish' } }), complete: () => ok(1) });
  const s = env.session();
  const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
  return { ...regionOutcome(r), trace: regionTrace(env) };
}, ['layout-bad-kind', 'proposal-malformed']);

const failureStaleRevision = {
  case: 'region-failure-channels/stale-wrong-fact-revision',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v);
    const d = env.region({ capabilities: [read], layout: [
      { kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }],
      plan: view => ok({ source: 'native', proposal: {
        runId: view.runId, regionId: view.regionId, planRevision: view.planRevision ?? 0,
        factRevision: view.factRevision + 1, action: 'finish', edits: [] } }),
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const failureCommittedStale = {
  case: 'region-failure-channels/committed-effect-stale-unknown',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v, { effect: 'committed' });
    let asked = false;
    const d = env.region({
      capabilities: [read],
      layout: [{ kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }],
      plan: view => {
        if (accepted(view, 'read') && !asked) { asked = true; return result(view, 'clarify'); }
        return result(view, 'continue');
      },
      clarify: clarifyInteraction(api, env, 3),
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    const receipts = s.dispositions()
      .filter(x => x.kind === 'node' && x.phase === 'disposition' && x.receiptId === 'receipt-1').length;
    return { ...regionOutcome(r), trace: regionTrace(env), receipts, runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const failureFeedbackNotObserved = {
  case: 'region-failure-channels/feedback-not-observed',
  input: [],
  doubles: regionDoubles,
  async run(api, _args, ctx) {
    const env = regionEnv(api, ctx);
    env.api = api;
    const read = capability(env, 'read', v => v);
    let asked = false;
    const d = env.region({
      capabilities: [read],
      layout: [{ kind: 'anchor', id: 'read', node: { alias: 'a', capability: 'read', input: { value: ctxRef('quote') } } }],
      plan: view => {
        if (accepted(view, 'read') && !asked) { asked = true; return result(view, 'clarify'); }
        return result(view, 'continue');
      },
      // fake feedback: changes facts directly without a real interaction observation
      clarify: (_view, _root) => { env.change(3); return ok(undefined); },
      complete: () => ok(1) });
    const s = env.session();
    const r = await s.run(root => api.runWorkflowRegion(root, d, undefined), completion(() => true));
    return { ...regionOutcome(r), trace: regionTrace(env), runs: nodeRuns(s), skips: skipCount(s) };
  },
};

const regionFailureCases = [failureStop, ...failureSwallowModes, failureStaleRevision,
  failureCommittedStale, failureFeedbackNotObserved];

// ---------------------------------------------------------------- registry

export const scenarios = [
  { name: 'region-slot', cases: regionSlotCases },
  { name: 'region-slot-write', cases: regionSlotWriteCases },
  { name: 'region-slot-read', cases: regionSlotReadCases },
  { name: 'region-bind', cases: regionBindCases },
  { name: 'region-run', cases: regionRunCases },
  { name: 'region-proposal', cases: regionProposalCases },
  { name: 'region-model', cases: regionModelCases },
  { name: 'region-failure-channels', cases: regionFailureCases },
];
