/** D04 (Issue #1976) TS reference scenarios for workflow-memory-context.ts (+ model.ts injection).
 *
 * Every case runs a declarative script of memory-context operations over a controlled fixture:
 * a `WorkflowMemoryAccess.read` double keyed by canonical ref identity (mirroring
 * projectMemoryRecords' snapshot/reparse behaviour), per-field registered codecs, a binding
 * ContextReader double that wraps `projectMemoryRecords` with a fixed WorkflowContextView and
 * revisions (the same shape DurableClientStore#projectLiveMemory attaches), a pass-through
 * artifact runner double for `attachDurableArtifacts`, and `ModelTurn` doubles registered in
 * M01's `turns` table. Roots are plain objects carrying runId/scopeId: workflow-memory-context
 * treats the root only as a WeakMap key plus identity fields, so no workflow runtime is needed
 * and the full `generateMemoryModel` success path (budget admission) stays out of scope here.
 *
 * Wire (case.input): [fixture, script]; both are plain TV data mirrored 1:1 by the Python side.
 * read/read-mem/reader/verify/credential invocations are counted through the built-in
 * `effect-counter` double (`fx`); a few cases log call arguments through `recording-log` (`log`).
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = ['workflow-memory-context', 'durable-contract', 'durable-artifact', 'durable-codec', 'model-wire'];

const FX = { fx: { name: 'effect-counter' } };
const FXLOG = { fx: { name: 'effect-counter' }, log: { name: 'recording-log' } };

// ---------------------------------------------------------------- fixture builders

const SCOPE = { kind: 'user', id: 'buyer' };
const ref = (id, fieldKey, codecId) => ({
  id, revision: 1, scope: SCOPE, fieldKey, domainId: 'cat', domainPin: 'p1', codecId, codecVersion: 1,
  location: { kind: 'local', runId: 'run-1', definitionId: 'def-1' },
});
const item = (label, r, value, extra = {}) => ({
  label, ref: r, value, status: extra.status ?? 'confirmed',
  sources: extra.sources ?? [r], provenance: [{ sourceId: 'src-' + r.id, revision: '1', scope: SCOPE }],
  ...(extra.validUntil !== undefined ? { validUntil: extra.validUntil } : {}),
  ...(extra.reply !== undefined ? { reply: extra.reply } : {}),
  ...(extra.actualRef !== undefined ? { actualRef: extra.actualRef } : {}),
  ...(extra.encoded !== undefined ? { encoded: extra.encoded } : {}),
});
const B1 = ref('b1', 'budget', 'quantity');
const N1 = ref('n1', 'note', 'text');
const N2 = ref('n2', 'note', 'text');
const baseItems = () => [item('b1', B1, 2400), item('n1', N1, 'paper'), item('n2', N2, 'ink')];
const VIEW = { runId: 'run-1', scopeId: 'scope-1', goal: 'goal-1', stage: 'stage-1', factRevision: 7, planRevision: 2, feedbackRevision: 4 };
const ROOTS = { r1: { runId: 'run-1', scopeId: 'scope-1' }, r2: { runId: 'run-9', scopeId: 'scope-9' } };
const MODELS = {
  std: {
    id: 'fixture-model', protocol: 'openai-chat', endpoint: 'http://127.0.0.1:1/chat/completions',
    model: 'fixture-model', tokenField: 'max_tokens',
    features: { tools: false, jsonSchema: false, toolsWithJsonSchema: false },
    limits: { requestBytes: 8192, responseBytes: 8192, maxOutputTokens: 32, timeoutMs: 1000 },
  },
};
const fix = (limits = {}, over = {}) => ({
  limits,
  fields: over.fields ?? { note: 'text', budget: 'quantity', broken: 'boom' },
  items: over.items ?? baseItems(),
  view: over.view ?? VIEW,
  rev: over.rev ?? { projection: 0, shared: 1 },
  roots: over.roots ?? ROOTS,
  models: over.models ?? MODELS,
  ...(over.stopped !== undefined ? { stopped: over.stopped } : {}),
});

// Derived byte constants for the two base facts (canonical JSON per durable-codec rules,
// UTF-8): partB1=586, partN1=575, partN2=573; text = '[' + parts joined with ',' + ']'.
const TWO_B1_N1 = 1164; // 2 + 586 + 1 + 575
const ONE_B1 = 588; // 2 + 586

const ARTIFACT = { id: 'q-1', owner: { kind: 'app', id: 'ctx' }, runId: 'run-1', occurrenceId: 'run-1', resourceKind: 'cat', version: 'v1' };
const USER_REQUEST = {
  system: 'Base prompt', input: [{ role: 'user', text: 'Quote two books' }], tools: [],
  output: { kind: 'text' }, maxOutputTokens: 16, requestKey: 'quote', action: 'initial', reason: 'quote',
};
const turnRequest = name => ({ ...USER_REQUEST, input: [{ role: 'assistant', turn: name }] });

// ---------------------------------------------------------------- world materialization

const CODECS = {
  text: { id: 'text', version: 1, encode: v => v, decode: () => ({ kind: 'accepted', value: null }) },
  quantity: { id: 'quantity', version: 1, encode: v => String(v), decode: () => ({ kind: 'accepted', value: null }) },
  boom: {
    id: 'boom', version: 1,
    encode: () => { throw new Error('CODEC_BOOM'); },
    decode: () => ({ kind: 'accepted', value: null }),
  },
};

function buildWorld(api, fixture, ctx) {
  const limits = Object.freeze({ ...api.defaultDurableStoreLimits(), ...fixture.limits });
  const canonRef = value => api.canonicalDurableJson(value, limits, limits.maxRecordBytes);
  const table = new Map();
  const labelOf = new Map();
  const byLabel = new Map();
  for (const entry of fixture.items) {
    const id = canonRef(entry.ref);
    table.set(id.kind === 'accepted' ? id.value : `uncanonical:${entry.label}`, entry);
    labelOf.set(entry.ref, entry.label);
    byLabel.set(entry.label, entry);
  }
  const fields = Object.fromEntries(
    Object.entries(fixture.fields).map(([key, name]) => [key, { codec: CODECS[name] }]),
  );
  const encodeOf = entry => {
    const field = fields[entry.ref.fieldKey];
    if (field === undefined) return { kind: 'rejected', code: 'SCOPE_DENIED' };
    try {
      const encoded = api.canonicalDurableJson(field.codec.encode(entry.value), limits, limits.maxRecordBytes);
      return encoded.kind === 'accepted' ? encoded : { kind: 'rejected', code: 'CODEC_INVALID' };
    } catch {
      return { kind: 'rejected', code: 'CODEC_INVALID' };
    }
  };
  const lookup = r => {
    const id = canonRef(r);
    return id.kind === 'accepted' ? table.get(id.value) : undefined;
  };
  const recordOf = entry => {
    if (entry === undefined || entry.reply !== undefined) {
      return { kind: 'rejected', code: entry?.reply ?? 'SCOPE_DENIED' };
    }
    const actual = entry.actualRef === undefined ? entry.ref : byLabel.get(entry.actualRef).ref;
    return {
      kind: 'accepted',
      record: {
        ref: actual, value: entry.value, status: entry.status, sources: entry.sources,
        provenance: entry.provenance,
        ...(entry.validUntil !== undefined ? { validUntil: entry.validUntil } : {}),
      },
    };
  };
  const readRecords = r => {
    ctx.doubles.fx.effect('read');
    const entry = lookup(r);
    ctx.doubles.log?.log('read', entry === undefined ? 'miss' : entry.label);
    if (entry === undefined || entry.reply !== undefined) {
      return { kind: 'rejected', code: entry?.reply ?? 'SCOPE_DENIED' };
    }
    const encoded = entry.encoded !== undefined
      ? { kind: 'accepted', value: entry.encoded }
      : encodeOf(entry);
    if (encoded.kind !== 'accepted') return encoded;
    const rec = recordOf(entry);
    return { kind: 'accepted', value: { record: rec.record, encoded: encoded.value } };
  };
  const readMemory = (key, r) => {
    ctx.doubles.fx.effect('read-mem');
    const entry = lookup(r);
    ctx.doubles.log?.log('read-mem', `key=${key} ref=${entry === undefined ? 'miss' : entry.label}`);
    const rec = recordOf(entry);
    return rec.kind === 'accepted' ? { kind: 'accepted', value: rec.record } : rec;
  };
  const world = {
    api, limits, fields, labelOf, table, byLabel, saved: {}, detachers: {}, artifactDetachers: {}, turns: {},
    readRecords,
    view: { ...fixture.view }, rev: { ...fixture.rev }, ctx, fixture,
    objects: {},
    canonOf: label => {
      const entry = byLabel.get(label);
      const id = entry === undefined ? undefined : canonRef(entry.ref);
      return id === undefined || id.kind !== 'accepted' ? `missing:${label}` : id.value;
    },
    root: label => {
      if (world.objects[label] === undefined) world.objects[label] = { ...fixture.roots[label] };
      return world.objects[label];
    },
    memObj: label => {
      if (world.objects['mem:' + label] === undefined) world.objects['mem:' + label] = { tag: 'memory-' + label };
      return world.objects['mem:' + label];
    },
    acc: label => {
      if (world.objects['acc:' + label] === undefined) world.objects['acc:' + label] = { read: readMemory };
      return world.objects['acc:' + label];
    },
    refs: labels => labels.map(label => (label === null ? null : byLabel.get(label).ref)),
    projection: (store, copy) => {
      const reply = world.saved[store];
      const value = reply.value;
      return copy === true ? { ...value } : value;
    },
    reader: (selection, maxItems, maxBytes) => {
      ctx.doubles.fx.effect('reader');
      ctx.doubles.log?.log('reader-args',
        `req=${selection.required.length} opt=${selection.optional.length} items=${maxItems} bytes=${maxBytes}`);
      if (fixture.stopped === true) return { kind: 'rejected', code: 'CONTROL_STOPPED' };
      const r = api.projectMemoryRecords(readRecords, selection, maxItems, maxBytes, limits);
      if (r.kind !== 'accepted') return r;
      return {
        kind: 'accepted',
        value: Object.freeze({
          ...r.value, current: { ...world.view }, projectionRevision: world.rev.projection, sharedRevision: world.rev.shared,
        }),
      };
    },
  };
  return world;
}

function materializeTurn(world, name) {
  if (world.turns[name] !== undefined) return world.turns[name];
  const turn = Object.freeze({
    requestId: 'req-' + name, attempt: 1, text: '', calls: [],
    usage: { input: null, output: null, total: null, kind: 'unavailable' },
  });
  if (name !== 'none') {
    const owner = name === 'foreign' ? world.root('r2') : world.root('r1');
    world.api.turns.set(turn, Object.freeze({
      profile: null, runId: owner.runId, scopeId: owner.scopeId, wire: {}, turn, stamp: 's', prefix: 'p',
    }));
  }
  world.turns[name] = turn;
  return turn;
}

const materializeRequest = (world, spec) => ({
  system: spec.system,
  input: spec.input.map(part => (part.role === 'assistant' && typeof part.turn === 'string'
    ? { role: 'assistant', turn: materializeTurn(world, part.turn) }
    : part)),
  tools: spec.tools ?? [],
  output: spec.output ?? { kind: 'text' },
  maxOutputTokens: spec.maxOutputTokens ?? 16,
  requestKey: spec.requestKey ?? 'fixture-request',
  action: spec.action ?? 'initial',
  reason: spec.reason ?? 'fixture',
});

// ---------------------------------------------------------------- mutations

function applyMutations(world, mutations = []) {
  for (const mutation of mutations) {
    if (mutation.what === 'record') {
      const key = world.canonOf(mutation.label);
      const entry = world.table.get(key);
      if (entry === undefined) throw new Error(`MUTATE_UNKNOWN_RECORD ${mutation.label}`);
      if (mutation.value !== undefined) entry.value = mutation.value;
      if (mutation.status !== undefined) entry.status = mutation.status;
      if (mutation.reply !== undefined) entry.reply = mutation.reply;
      if (mutation.actualRef !== undefined) entry.actualRef = mutation.actualRef;
    } else if (mutation.what === 'view') {
      Object.assign(world.view, mutation.patch);
    } else if (mutation.what === 'rev') {
      Object.assign(world.rev, mutation.patch);
    } else {
      throw new Error(`UNKNOWN_MUTATION ${mutation.what}`);
    }
  }
}

// ---------------------------------------------------------------- step execution

function summarizeProjection(world, op, reply) {
  if (reply.kind !== 'accepted') return { op, kind: reply.kind, code: reply.code };
  const v = reply.value;
  const out = {
    op, kind: 'accepted', text: v.text, complete: v.complete,
    memory: v.memory.map(r => world.labelOf.get(r) ?? 'unknown'),
    required: v.required.map(r => world.labelOf.get(r) ?? 'unknown'),
  };
  if (v.projectionRevision !== undefined) {
    out.pr = v.projectionRevision;
    out.sr = v.sharedRevision;
    out.current = { runId: v.current.runId, scopeId: v.current.scopeId, stage: v.current.stage, goal: v.current.goal };
  }
  return out;
}

async function execStep(world, step) {
  const api = world.api;
  switch (step.op) {
    case 'attach': {
      const detach = api.attachMemoryContext(world.root(step.root), world.memObj(step.memory),
        world.reader, step.maxRequestBytes);
      world.detachers[step.root] = detach;
      return { op: 'attach', kind: 'accepted' };
    }
    case 'detach': {
      world.detachers[step.root]?.();
      return { op: 'detach', kind: 'accepted' };
    }
    case 'select': {
      const reply = api.selectMemoryContext(world.root(step.root), world.memObj(step.memory),
        step.maxItems, step.maxBytes, { required: world.refs(step.required), optional: world.refs(step.optional) });
      if (step.store !== undefined) world.saved[step.store] = reply;
      return summarizeProjection(world, 'select', reply);
    }
    case 'project': {
      const hasRaw = Object.prototype.hasOwnProperty.call(step, 'rawSelection');
      const selection = hasRaw
        ? step.rawSelection
        : { required: world.refs(step.required), optional: world.refs(step.optional) };
      const reply = api.projectMemoryFacts(world.acc('acc'), world.fields, selection,
        step.maxItems, step.maxBytes, world.limits);
      return summarizeProjection(world, 'project', reply);
    }
    case 'project-records': {
      const reply = api.projectMemoryRecords(world.readRecords,
        { required: world.refs(step.required), optional: world.refs(step.optional) },
        step.maxItems, step.maxBytes, world.limits);
      return summarizeProjection(world, 'records', reply);
    }
    case 'compact': {
      const reply = api.compactMemoryContext(world.root(step.root), world.memObj(step.memory),
        world.projection(step.projection, step.copy), step.maxBytes);
      if (step.store !== undefined) world.saved[step.store] = reply;
      return summarizeProjection(world, 'compact', reply);
    }
    case 'current': {
      const value = api.currentMemoryContext(world.root(step.root), world.projection(step.projection, step.copy));
      return { op: 'current', value };
    }
    case 'artifact': {
      if (step.runner !== 'none') {
        const runners = {
          pass: async (refObj, verify) => verify(refObj),
          'mutate-before': async (refObj, verify) => {
            applyMutations(world, step.mutate);
            return verify(refObj);
          },
          'mutate-after': async (refObj, verify) => {
            const result = await verify(refObj);
            applyMutations(world, step.mutate);
            return result;
          },
        };
        world.artifactDetachers[step.root] = api.attachDurableArtifacts(world.root(step.root), runners[step.runner]);
      }
      const verify = async () => {
        world.ctx.doubles.fx.effect('verify');
        if (step.verify.mutate !== undefined) applyMutations(world, step.verify.mutate);
        return step.verify.kind === 'accept'
          ? { kind: 'accepted', value: step.verify.value }
          : { kind: 'rejected', code: step.verify.code };
      };
      const reply = await api.validateMemoryArtifact(world.root(step.root),
        world.projection(step.projection), step.ref, verify);
      if (reply.kind === 'accepted') return { op: 'artifact', kind: 'accepted', value: reply.value };
      return { op: 'artifact', kind: reply.kind, code: reply.code };
    }
    case 'assemble': {
      const reply = api.assembleMemoryModelRequest(world.root(step.root), world.memObj(step.memory),
        materializeRequest(world, step.request), world.projection(step.projection));
      if (step.store !== undefined) world.saved[step.store] = reply;
      if (reply.kind === 'accepted') return { op: 'assemble', kind: 'accepted', keys: Object.keys(reply.value) };
      return { op: 'assemble', kind: reply.kind, code: reply.code };
    }
    case 'prepared': {
      const handle = world.projection(step.handle, step.copy);
      const got = api.readPreparedMemoryRequest(world.root(step.root), handle);
      if (got === undefined) return { op: 'prepared', found: false };
      return { op: 'prepared', found: true, system: got.request.system, roles: got.request.input.map(part => part.role) };
    }
    case 'generate': {
      const model = new api.ModelElement({ ...world.fixture.models[step.model], credential: () => 'fixture-credential' });
      const outcome = await api.generateMemoryModel(world.root(step.root), model, world.projection(step.handle));
      if (outcome.status === 'FAILED') return { op: 'generate', status: outcome.status, code: outcome.reason.code };
      return { op: 'generate', status: outcome.status };
    }
    case 'mutate': {
      applyMutations(world, step.mutations);
      return { op: 'mutate', done: true };
    }
    default:
      throw new Error(`UNKNOWN_OP ${step.op}`);
  }
}

async function runMemoryCase(api, args, ctx) {
  const [fixture, script] = args;
  const world = buildWorld(api, fixture, ctx);
  const steps = [];
  for (const step of script) {
    try {
      steps.push(await execStep(world, step));
    } catch (error) {
      steps.push({ op: step.op, kind: 'threw', name: error?.name ?? 'Error', message: error?.message ?? String(error) });
    }
  }
  return { steps };
}

const memoryCase = (family, name, fixture, script, doubles = FX) => ({
  case: `${family}/${name}`,
  doubles,
  input: [E(fixture), E(script)],
  run: runMemoryCase,
});

const attach = (root, memory, maxRequestBytes) => ({ op: 'attach', root, memory, maxRequestBytes });
const mRecord = (label, patch) => ({ what: 'record', label, ...patch });
const mView = patch => ({ what: 'view', patch });
const mRev = patch => ({ what: 'rev', patch });

// ---------------------------------------------------------------- memory-select

const selectCases = [
  memoryCase('memory-select', 'required-only-accepted', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-select', 'required-then-optional-order', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'] },
  ]),
  memoryCase('memory-select', 'optional-only-accepted', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: [], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-select', 'dedup-required-listing-once-read', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1', 'b1'], optional: [] },
  ]),
  memoryCase('memory-select', 'dedup-across-groups-distinct-equal-objects', fix({ maxReturnItems: 4 }, {
    items: [item('b1prev', ref('b1', 'budget', 'quantity'), 2400), ...baseItems()],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: ['b1prev'] },
  ]),
  memoryCase('memory-select', 'empty-selection-complete-true', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 8, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'exact-max-items-complete', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'] },
  ]),
  memoryCase('memory-select', 'over-max-items-optional-truncated', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-select', 'required-count-equals-maxitems', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-select', 'required-count-over-maxitems', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, required: ['b1', 'n1'], optional: [] },
  ]),
  memoryCase('memory-select', 'examined-total-equals-limit', fix({ maxExaminedItems: 4 }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-select', 'examined-total-over-limit-no-reads', fix({ maxExaminedItems: 4 }, {
    items: [...baseItems(), item('n3', ref('n3', 'note', 'text'), 'ash'), item('n4', ref('n4', 'note', 'text'), 'oak')],
  }), [
    { op: 'project', maxItems: 5, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2', 'n3', 'n4'] },
  ]),
  memoryCase('memory-select', 'limit-maxitems-zero', fix(), [
    { op: 'project', maxItems: 0, maxBytes: 4096, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'limit-maxitems-over-store-limit', fix({ maxReturnItems: 2 }), [
    { op: 'project', maxItems: 3, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-select', 'limit-maxitems-negative', fix(), [
    { op: 'project', maxItems: -1, maxBytes: 4096, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'limit-maxitems-float', fix(), [
    { op: 'project', maxItems: 1.5, maxBytes: 4096, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'limit-maxbytes-one', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 1, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'limit-maxbytes-over-store-limit', fix({ maxLocalMemoryBytes: 512 }), [
    { op: 'project', maxItems: 1, maxBytes: 513, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'limit-maxbytes-float', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 7.5, required: [], optional: [] },
  ]),
  memoryCase('memory-select', 'bytes-exact-fit-two-items', fix(), [
    { op: 'project', maxItems: 2, maxBytes: TWO_B1_N1, required: ['b1'], optional: ['n1'] },
  ]),
  memoryCase('memory-select', 'bytes-one-short-optional-dropped', fix(), [
    { op: 'project', maxItems: 2, maxBytes: TWO_B1_N1 - 1, required: ['b1'], optional: ['n1'] },
  ]),
  memoryCase('memory-select', 'bytes-one-short-required-rejected', fix(), [
    { op: 'project', maxItems: 2, maxBytes: TWO_B1_N1 - 1, required: ['b1', 'n1'], optional: [] },
  ]),
  memoryCase('memory-select', 'single-part-over-own-budget-required', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('big', ref('big', 'note', 'text'), 'x'.repeat(200))],
  }), [
    { op: 'project', maxItems: 1, maxBytes: 600, required: ['big'], optional: [] },
  ]),
  memoryCase('memory-select', 'single-part-over-own-budget-optional', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('big', ref('big', 'note', 'text'), 'x'.repeat(200))],
  }), [
    { op: 'project', maxItems: 1, maxBytes: 600, required: [], optional: ['big'] },
  ]),
  memoryCase('memory-select', 'validuntil-key-in-part', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('v1', ref('v1', 'note', 'text'), 'fresh', { validUntil: 900 })],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['v1'], optional: [] },
  ]),
  memoryCase('memory-select', 'multibyte-value-byte-accounting', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('cn', ref('cn', 'note', 'text'), '偏好纸质书')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['cn'], optional: [] },
  ]),
  memoryCase('memory-select', 'codec-quantity-stringified-value', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-select', 'selection-extra-key-invalid-definition', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, rawSelection: { required: [], optional: [], marker: 'extra' } },
  ]),
  memoryCase('memory-select', 'selection-missing-optional-invalid-definition', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, rawSelection: { required: [] } },
  ]),
  memoryCase('memory-select', 'selection-array-invalid-definition', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, rawSelection: ['a', 'b'] },
  ]),
  memoryCase('memory-select', 'selection-negzero-codec-invalid', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, rawSelection: { required: [], optional: [], negzero: -0 } },
  ]),
  memoryCase('memory-select', 'selection-undefined-codec-invalid', fix(), [
    { op: 'project', maxItems: 1, maxBytes: 4096, rawSelection: undefined },
  ]),
  memoryCase('memory-select', 'records-direct-accepted-ok', fix(), [
    { op: 'project-records', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'] },
  ]),
  memoryCase('memory-select', 'records-encoded-field-wins-over-value', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 'IGNORED-VALUE', { encoded: '"ENCODED-WINS"' }), item('n1', N1, 'paper'), item('n2', N2, 'ink')],
  }), [
    { op: 'project-records', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-select', 'read-order-logged', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'] },
  ], FXLOG),
  memoryCase('memory-select', 'binding-reader-args-logged', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'] },
  ], FXLOG),
];

// ---------------------------------------------------------------- memory-required-fail

const requiredFailCases = [
  memoryCase('memory-required-fail', 'read-denied-owner-busy-passthrough', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400, { reply: 'OWNER_BUSY' }), item('n1', N1, 'paper'), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'read-revoked-scope-denied', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400, { reply: 'SCOPE_DENIED' }), item('n1', N1, 'paper'), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'ref-record-mismatch-scope-denied', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400, { actualRef: 'n1' }), item('n1', N1, 'paper'), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'status-inferred-scope-denied', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400, { status: 'inferred' }), item('n1', N1, 'paper'), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'required-null-ref-scope-denied', fix(), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: [null], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'identity-over-maxrecordbytes-bound-exceeded', fix({ maxRecordBytes: 64 }), [
    { op: 'project', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'unknown-fieldkey-scope-denied-no-read', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('x9', ref('x9', 'ghost', 'text'), 'boo')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['x9'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'codec-boom-required-codec-invalid', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('brk', ref('brk', 'broken', 'boom'), 'v')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['brk'], optional: [] },
  ]),
  memoryCase('memory-required-fail', 'required-failure-not-masked-by-optional-failure', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400, { reply: 'SCOPE_DENIED' }), item('n1', N1, 'paper', { reply: 'OWNER_BUSY' }), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
];

// ---------------------------------------------------------------- memory-optional-fail

const optionalFailCases = [
  memoryCase('memory-optional-fail', 'read-denied-continues-to-next', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400), item('n1', N1, 'paper', { reply: 'OWNER_BUSY' }), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 3, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'ref-record-mismatch-continues', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400), item('n1', N1, 'paper', { actualRef: 'n2' }), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 3, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'status-inferred-continues', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400), item('n1', N1, 'paper', { status: 'inferred' }), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 3, maxBytes: 4096, required: ['b1'], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'null-ref-continues', fix(), [
    { op: 'project', maxItems: 3, maxBytes: 4096, required: ['b1'], optional: [null, 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'fieldkey-missing-continues', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), { label: 'kf', ref: { id: 'kf', revision: 1, scope: SCOPE, domainId: 'cat', domainPin: 'p1', codecId: 'text', codecVersion: 1, location: { kind: 'local', runId: 'run-1', definitionId: 'def-1' } }, value: 'no-key', status: 'confirmed', sources: [], provenance: [] }],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: ['kf', 'n1'] },
  ]),
  memoryCase('memory-optional-fail', 'unknown-fieldkey-continues', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('x9', ref('x9', 'ghost', 'text'), 'boo')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: ['x9', 'n1'] },
  ]),
  memoryCase('memory-optional-fail', 'identity-over-maxrecordbytes-continues', fix({ maxRecordBytes: 64 }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: [], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'oversized-then-small-continues-not-break', fix({ maxReturnItems: 4 }, {
    items: [item('b1', B1, 2400), item('big', ref('big', 'note', 'text'), 'x'.repeat(200)), item('n2', N2, 'ink')],
  }), [
    { op: 'project', maxItems: 3, maxBytes: ONE_B1 + 1 + 600, required: ['b1'], optional: ['big', 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'all-fail-empty-memory-complete-false', fix({ maxReturnItems: 4 }, {
    items: [item('n1', N1, 'paper', { reply: 'OWNER_BUSY' }), item('n2', N2, 'ink', { reply: 'OWNER_BUSY' })],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: [], optional: ['n1', 'n2'] },
  ]),
  memoryCase('memory-optional-fail', 'codec-boom-continues', fix({ maxReturnItems: 4 }, {
    items: [...baseItems(), item('brk', ref('brk', 'broken', 'boom'), 'v')],
  }), [
    { op: 'project', maxItems: 4, maxBytes: 4096, required: ['b1'], optional: ['brk', 'n1'] },
  ]),
];

// ---------------------------------------------------------------- memory-compact

const compactCases = [
  memoryCase('memory-compact', 'compact-to-required-text-complete-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: ONE_B1 },
  ]),
  memoryCase('memory-compact', 'compact-generous-bytes-keeps-all', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: 4096 },
  ]),
  memoryCase('memory-compact', 'compact-original-incomplete-forces-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: TWO_B1_N1 - 1, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: 4096 },
  ]),
  memoryCase('memory-compact', 'compact-foreign-memory-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm2', projection: 'p1', maxBytes: 4096 },
  ]),
  memoryCase('memory-compact', 'compact-spread-copy-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: 4096, copy: true },
  ]),
  memoryCase('memory-compact', 'compact-maxbytes-too-small-bound-exceeded', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: 1 },
  ]),
  memoryCase('memory-compact', 'compact-result-reissued-current-true', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: ONE_B1, store: 'c1' },
    { op: 'current', root: 'r1', projection: 'c1' },
  ]),
  memoryCase('memory-compact', 'compact-reader-args-logged', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: ONE_B1 },
  ], FXLOG),
  memoryCase('memory-compact', 'compact-after-record-revoked-scope-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'mutate', mutations: [mRecord('b1', { reply: 'SCOPE_DENIED' })] },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: 4096 },
  ]),
];

// ---------------------------------------------------------------- memory-current

const currentCases = [
  memoryCase('memory-current', 'current-true-after-select', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-value-shrunk-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mRecord('b1', { value: 999 })] },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-value-grew-bound-exceeded-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mRecord('b1', { value: 100000 })] },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-revoked-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mRecord('b1', { reply: 'SCOPE_DENIED' })] },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-shared-revision-changed-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mRev({ shared: 2 })] },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-projection-revision-changed-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mRev({ projection: 1 })] },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-view-stage-changed-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mView({ stage: 'stage-2' })] },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-copy-projection-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'current', root: 'r1', projection: 'p1', copy: true },
  ]),
  memoryCase('memory-current', 'current-unbound-root-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'current', root: 'r2', projection: 'p1' },
  ]),
  memoryCase('memory-current', 'current-after-detach-false', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'detach', root: 'r1' },
    { op: 'current', root: 'r1', projection: 'p1' },
  ]),
];

// ---------------------------------------------------------------- memory-artifact

const artifactCases = [
  memoryCase('memory-artifact', 'artifact-accepted-counts-verify', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'pass', verify: { kind: 'accept', value: 'ok-2400' } },
  ]),
  memoryCase('memory-artifact', 'artifact-verify-rejected-passthrough', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'pass', verify: { kind: 'reject', code: 'OWNER_BUSY' } },
  ]),
  memoryCase('memory-artifact', 'artifact-stale-before-call-no-verify', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mView({ stage: 'stage-2' })] },
    { op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'pass', verify: { kind: 'accept', value: 'ok' } },
  ]),
  memoryCase('memory-artifact', 'artifact-stale-in-callback-runner-mutates-before', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    {
      op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'mutate-before',
      mutate: [mView({ stage: 'stage-2' })], verify: { kind: 'accept', value: 'ok' },
    },
  ]),
  memoryCase('memory-artifact', 'artifact-stale-after-verify-demoted', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    {
      op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'pass',
      verify: { kind: 'accept', value: 'ok', mutate: [mView({ stage: 'stage-2' })] },
    },
  ]),
  memoryCase('memory-artifact', 'artifact-stale-final-runner-mutates-after', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    {
      op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'mutate-after',
      mutate: [mView({ stage: 'stage-2' })], verify: { kind: 'accept', value: 'ok' },
    },
  ]),
  memoryCase('memory-artifact', 'artifact-no-runner-control-stopped', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'artifact', root: 'r1', projection: 'p1', ref: ARTIFACT, runner: 'none', verify: { kind: 'accept', value: 'ok' } },
  ]),
  memoryCase('memory-artifact', 'artifact-unbound-root-artifact-stale-first', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'artifact', root: 'r2', projection: 'p1', ref: ARTIFACT, runner: 'pass', verify: { kind: 'accept', value: 'ok' } },
  ]),
];

// ---------------------------------------------------------------- memory-request

const requestCases = [
  memoryCase('memory-request', 'assemble-ok-system-append-user-turn', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'prepared', root: 'r1', handle: 'h1' },
  ]),
  memoryCase('memory-request', 'assemble-ok-assistant-turn-carried', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: turnRequest('own'), store: 'h1' },
    { op: 'prepared', root: 'r1', handle: 'h1' },
  ]),
  memoryCase('memory-request', 'assemble-foreign-run-turn-invalid-definition', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: turnRequest('foreign') },
  ]),
  memoryCase('memory-request', 'assemble-unregistered-turn-invalid-definition', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: turnRequest('none') },
  ]),
  memoryCase('memory-request', 'assemble-oversize-system-invalid-definition', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: { ...USER_REQUEST, system: 'x'.repeat(100000) } },
  ]),
  memoryCase('memory-request', 'assemble-oversize-total-invalid-definition', fix(), [
    attach('r1', 'm1', 650),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST },
  ]),
  memoryCase('memory-request', 'assemble-unbound-root-scope-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r2', memory: 'm1', projection: 'p1', request: USER_REQUEST },
  ]),
  memoryCase('memory-request', 'assemble-stale-projection-scope-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'mutate', mutations: [mView({ stage: 'stage-2' })] },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST },
  ]),
  memoryCase('memory-request', 'prepared-foreign-root-not-found', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'prepared', root: 'r2', handle: 'h1' },
  ]),
  memoryCase('memory-request', 'prepared-copy-handle-not-found', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'prepared', root: 'r1', handle: 'h1', copy: true },
  ]),
  memoryCase('memory-request', 'prepared-stale-context-not-found', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'mutate', mutations: [mView({ stage: 'stage-2' })] },
    { op: 'prepared', root: 'r1', handle: 'h1' },
  ]),
  memoryCase('memory-request', 'prepared-after-compact-still-found', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: ['n1'], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'compact', root: 'r1', memory: 'm1', projection: 'p1', maxBytes: ONE_B1 },
    { op: 'prepared', root: 'r1', handle: 'h1' },
  ]),
  memoryCase('memory-request', 'generate-stale-context-failed', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'mutate', mutations: [mView({ stage: 'stage-2' })] },
    { op: 'generate', root: 'r1', handle: 'h1', model: 'std' },
  ]),
  memoryCase('memory-request', 'generate-token-mismatch-failed', fix(), [
    attach('r1', 'm1', 4096),
    attach('r2', 'm2', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'assemble', root: 'r1', memory: 'm1', projection: 'p1', request: USER_REQUEST, store: 'h1' },
    { op: 'generate', root: 'r2', handle: 'h1', model: 'std' },
  ]),
];

// ---------------------------------------------------------------- memory-scope

const scopeCases = [
  memoryCase('memory-scope', 'select-no-binding-scope-denied-reader-not-invoked', fix(), [
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-scope', 'select-wrong-memory-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm2', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-scope', 'attach-duplicate-throws', fix(), [
    attach('r1', 'm1', 4096),
    attach('r1', 'm2', 4096),
  ]),
  memoryCase('memory-scope', 'detach-then-select-denied', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'detach', root: 'r1' },
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
  memoryCase('memory-scope', 'detach-twice-idempotent', fix(), [
    attach('r1', 'm1', 4096),
    { op: 'detach', root: 'r1' },
    { op: 'detach', root: 'r1' },
  ]),
  memoryCase('memory-scope', 'two-roots-independent-bindings', fix(), [
    attach('r1', 'm1', 4096),
    attach('r2', 'm2', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'select', root: 'r2', memory: 'm2', maxItems: 2, maxBytes: 4096, required: ['n1'], optional: [], store: 'p2' },
  ]),
  memoryCase('memory-scope', 'cross-root-compact-denied', fix(), [
    attach('r1', 'm1', 4096),
    attach('r2', 'm2', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'compact', root: 'r2', memory: 'm2', projection: 'p1', maxBytes: 4096 },
  ]),
  memoryCase('memory-scope', 'cross-root-current-false', fix(), [
    attach('r1', 'm1', 4096),
    attach('r2', 'm2', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [], store: 'p1' },
    { op: 'current', root: 'r2', projection: 'p1' },
  ]),
  memoryCase('memory-scope', 'select-reader-rejected-passthrough', fix({}, { stopped: true }), [
    attach('r1', 'm1', 4096),
    { op: 'select', root: 'r1', memory: 'm1', maxItems: 2, maxBytes: 4096, required: ['b1'], optional: [] },
  ]),
];

// ---------------------------------------------------------------- scenario registry

export const scenarios = [
  { name: 'memory-select', cases: selectCases },
  { name: 'memory-required-fail', cases: requiredFailCases },
  { name: 'memory-optional-fail', cases: optionalFailCases },
  { name: 'memory-compact', cases: compactCases },
  { name: 'memory-current', cases: currentCases },
  { name: 'memory-artifact', cases: artifactCases },
  { name: 'memory-request', cases: requestCases },
  { name: 'memory-scope', cases: scopeCases },
];
