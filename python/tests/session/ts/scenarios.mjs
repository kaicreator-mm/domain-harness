/** W02 TS reference scenarios for the session/budget layer (Issue #1968).
 *
 * Families (dispatch W02-prep step 2):
 *   session-route        routeWorkflowOutcome six-status mapping, missing exits, six-state preservation
 *   session-recognition  runRecognitionHandling success/budget/stop/throw/isolation table
 *   session-context      NativeWorkflowContext remaining/depth/leaf hooks/unjoined work/work()
 *   session-resource     managed root admission charges, parent-child last-budget race, deadlines
 *   session-node         managed node admission + executeNode phases and rejections
 *   session-runtime      completion policies, evidence/observe delivery, execution flow, views
 *
 * Every case carries its whole behaviour in a declarative canonical-JSON `plan` inside the
 * family double `session-plan` (params ["plan"]) so the Python replay consumes the exact same
 * serialized spec bytes. Projections are deterministic: random UUIDs are renamed bijectively
 * (`u1`, `u2`, ... in encounter order) and real-clock derived values are never projected.
 */

import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = ['native-workflow-composition'];

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u;
const ok = (value) => ({ status: 'COMPLETE', value });
const stop = (status, code, message) => ({ status, reason: { code, message } });

/** Rename random UUID strings bijectively so two independent processes agree byte for byte. */
function scrub(value, map) {
  if (typeof value === 'string') {
    if (!UUID_V4.test(value)) return value;
    let name = map.get(value);
    if (name === undefined) {
      name = `u${map.size + 1}`;
      map.set(value, name);
    }
    return name;
  }
  if (Array.isArray(value)) return value.map((item) => scrub(item, map));
  if (value !== null && typeof value === 'object') {
    const out = {};
    for (const [key, child] of Object.entries(value)) {
      if (key === 'elapsedMs') continue; // derived from performance.now(), never deterministic
      out[key] = scrub(child, map);
    }
    return out;
  }
  return value;
}

function projOutcome(result) {
  if (result === undefined || result === null || typeof result !== 'object' || result.status === undefined) {
    return { status: 'INVALID_OUTCOME' };
  }
  if (result.status === 'COMPLETE') return { status: 'COMPLETE', value: result.value === undefined ? null : result.value };
  return { status: result.status, code: result.reason.code, message: result.reason.message };
}

function projView(view) {
  return {
    stage: view.stage,
    goal: view.goal,
    factRevision: view.factRevision,
    progress: view.progress.map((item) => ({ instanceId: item.instanceId, definitionId: item.definitionId, state: item.state })),
    remaining: {
      calls: view.remaining.calls, steps: view.remaining.steps,
      maxDescendantDepth: view.remaining.maxDescendantDepth, work: view.remaining.work,
      events: view.remaining.events, localWork: view.remaining.localWork,
    },
  };
}

function projObservation(record) {
  const base = { kind: record.kind, seq: record.seq, factRevision: record.factRevision, stage: record.stage, reason: record.reason ?? null };
  if (record.kind === 'scope') {
    base.phase = record.phase;
    base.delivery = record.delivery;
    base.localQuiescent = record.localQuiescent;
    base.outcomeStatus = record.outcome ? record.outcome.status : null;
    base.outcomeCode = record.outcome && record.outcome.status !== 'COMPLETE' ? record.outcome.reason.code : null;
    if (record.candidateSeq !== undefined) base.candidateSeq = record.candidateSeq;
  } else if (record.kind === 'node') {
    base.phase = record.phase;
    base.definitionId = record.occurrence.definitionId;
    base.attempt = record.occurrence.attempt ?? null;
    base.entered = record.entered;
    base.acceptance = record.acceptance;
    base.post = record.post;
    base.effect = record.effect;
    base.delivery = record.delivery;
    if (record.receiptId !== undefined) base.receiptId = record.receiptId;
    base.detail = record.detail ?? null;
  }
  return base;
}

function projFlowRecord(record) {
  const out = { kind: record.kind, phase: record.phase, seq: record.seq, factRevision: record.factRevision };
  if (record.parentScopeId !== undefined) out.parentScopeId = record.parentScopeId;
  if (record.planRevision !== undefined) out.planRevision = record.planRevision;
  out.metadata = record.metadata === undefined ? null : record.metadata;
  return out;
}

// ---------------------------------------------------------------------------
// Declarative verb interpreter. Verbs are plain JSON objects taken from the plan.

/** Synchronous verb evaluation: guarded callbacks (validate/project/context) must never
 * return a Promise, so every verb used there evaluates without awaiting. */
function evalVerb(verb, arg, env) {
  if (verb === undefined || verb === null || verb === 'ok') return ok(undefined);
  switch (verb.v) {
    case 'ok': return ok(verb.value === undefined ? null : verb.value);
    case 'value': return verb.value === undefined ? null : verb.value;
    case 'raw': return verb.value === undefined ? null : verb.value;
    case 'outcome': return stop(verb.status, verb.code, verb.message);
    case 'throw': throw new Error(verb.message);
    case 'plus': return ok(arg + verb.add);
    case 'bump': {
      env.state.epoch += verb.by ?? 1;
      return evalVerb(verb.then, arg, env);
    }
    default: throw new Error(`unknown verb ${JSON.stringify(verb)}`);
  }
}

/** Awaitable verb evaluation for real async hooks ('turns' yields microtask turns). */
async function evalVerbAsync(verb, arg, env) {
  if (verb !== null && typeof verb === 'object' && verb.v === 'turns') {
    for (let i = 0; i < verb.n; i += 1) await Promise.resolve();
    return evalVerbAsync(verb.then, arg, env);
  }
  return evalVerb(verb, arg, env);
}

async function evalValueVerb(verb, arg, env) {
  const outcome = await evalVerbAsync(verb, arg, env);
  if (outcome === null || typeof outcome !== 'object' || outcome.status === undefined) return outcome;
  if (outcome.status !== 'COMPLETE') throw new Error(outcome.reason.code);
  return outcome.value;
}

/** Wrap a verb as an outcome-returning callback that also drives the effect counter. */
function outcomeCallback(verb, env, effectName) {
  return async (arg) => {
    env.fx.effect(effectName);
    env.log.log(effectName, {});
    return evalVerbAsync(verb, arg, env);
  };
}

/** Values that cannot travel in canonical JSON (NaN, Infinity, non-integer doubles,
 * integers beyond 2^53-1) ride as deterministic string markers and become real numbers
 * only at run time, right before the session or op consumes them. */
const NON_CANONICAL = { NAN: Number.NaN, INF: Number.POSITIVE_INFINITY, NEG_INF: Number.NEGATIVE_INFINITY };
function markerFor(value) {
  if (typeof value !== 'number') return value;
  if (Number.isNaN(value)) return 'NAN';
  if (value === Number.POSITIVE_INFINITY) return 'INF';
  if (value === Number.NEGATIVE_INFINITY) return 'NEG_INF';
  if (!Number.isSafeInteger(value)) return `NUM:${value}`;
  return value;
}
function fromMarker(value) {
  if (typeof value === 'string' && value.startsWith('NUM:')) return Number(value.slice(4));
  return NON_CANONICAL[value] ?? value;
}
function toLimits(raw) {
  const out = {};
  for (const [key, value] of Object.entries(raw)) out[key] = fromMarker(value);
  return out;
}

function makeFactState(plan) {
  const knowledge = plan.control?.knowledge ?? {};
  const revisions = new Map(Object.entries(knowledge.revisions ?? {}));
  return {
    epoch: knowledge.epoch ?? 0,
    scope: knowledge.scope ?? 'root',
    revisions,
    emitted: 0,
    currentOk: plan.control?.current !== false,
  };
}

function frameOf(state) {
  return { epoch: state.epoch, context: { scope: state.scope, revisions: state.revisions } };
}

function makeKnowledgePolicy(plan, state) {
  return {
    maxItems: plan.control?.knowledge?.maxItems ?? 0,
    current: () => frameOf(state),
    equal: Object.is,
  };
}

function makeControl(plan, state, log, fx) {
  const raw = plan.control ?? {};
  const control = {
    // HYG2：limits 逐字传递（键缺失 → {}），显式 null 原样保留（快照抛 V8 同文案 TypeError）；
    // 旧实现的 `{...raw.limits}` 会把 null 掩蔽成 {}，无法驱动账本/快照的 null 形态。
    limits: raw.limits === undefined ? {} : raw.limits,
    knowledge: makeKnowledgePolicy(plan, state),
    current: () => state.currentOk !== false,
  };
  const observeMode = raw.observe;
  if (observeMode === 'log') {
    control.observe = (record) => {
      fx.effect('observe');
      log.log('observe', { kind: record.kind, phase: record.phase ?? null, seq: record.seq, factRevision: record.factRevision, stage: record.stage, reason: record.reason ?? null });
    };
  } else if (observeMode === 'throw') {
    control.observe = () => {
      fx.effect('observe');
      throw new Error('observer secret failure');
    };
  } else if (observeMode === 'async') {
    control.observe = async (record) => {
      fx.effect('observe');
      log.log('observe', { kind: record.kind, phase: record.phase ?? null, seq: record.seq });
    };
  } else if (observeMode === 'null') {
    control.observe = null; // HYG2：显式 null 观察者（构造期校验拒绝 → run FAILED INVALID_LIMIT）
  }
  if (raw.evidence === undefined) {
    // 键缺失：不带 evidence。
  } else if (raw.evidence === null) {
    control.evidence = null; // HYG2：显式 null（快照归一 {} → 构造期校验拒绝）
  } else {
    const required = raw.evidence.required === true;
    const mode = raw.evidence.emit;
    control.evidence = {
      required,
      emit: (record) => {
        fx.effect('evidence-emit');
        if (mode === 'throw-after-first') {
          if (state.emitted > 0) throw new Error('evidence emit secret failure');
          state.emitted += 1;
        } else if (mode === 'throw') {
          throw new Error('evidence emit secret failure');
        } else if (mode === 'outcome') {
          return stop('REJECT', 'EVIDENCE_DECLINED', 'evidence emit refused');
        }
        log.log('evidence', { kind: record.kind, phase: record.phase ?? null, seq: record.seq });
        return ok(undefined);
      },
    };
  }
  if (raw.executionFlow === undefined) {
    // 键缺失：不带 executionFlow。
  } else if (raw.executionFlow === null) {
    control.executionFlow = null; // HYG2：显式 null（快照归一 {} → 构造期校验拒绝；flow 状态 incomplete）
  } else {
    control.executionFlow = { maxRecords: raw.executionFlow.maxRecords };
  }
  return control;
}

function makeCompletion(plan, env) {
  const raw = plan.completion;
  if (raw === undefined) return undefined;
  const policy = {
    goal: raw.goal,
    requiredKnowledge: raw.requiredKnowledge ?? [],
    terminalReads: raw.terminalReads ?? 0,
  };
  if (raw.validateAsync === true) {
    policy.validate = async () => ok(undefined);
  } else {
    policy.validate = (value, view) => {
      env.fx.effect('validate');
      if (raw.captureViews === true) env.views.push(projView(view));
      return evalVerb(raw.validate ?? 'ok', value, env); // sync: guarded rejects promises
    };
  }
  if (raw.observeMode !== undefined) {
    policy.observe = async (value, terminal) => {
      env.fx.effect('completion-observe');
      if (raw.observeMode === 'throw') throw new Error('completion observe secret failure');
      if (raw.observeMode === 'read-once') {
        const read = await terminal.read(() => {
          env.fx.effect('terminal-read');
          return ok(7);
        });
        env.fx.effect('completion-read-done');
        if (read.status !== 'COMPLETE') return read;
      }
      return ok(raw.observations ?? []);
    };
  }
  return policy;
}

function makeNodeDefinition(spec, env) {
  const definition = {
    id: spec.id ?? 'node',
    goal: spec.goal ?? 'node goal',
    requiredKnowledge: spec.requiredKnowledge ?? [],
  };
  if (spec.before !== 'none') {
    definition.before = async (input, scope, view) => {
      env.fx.effect('before');
      if (spec.captureViews === true) env.views.push(projView(view));
      return evalVerbAsync(spec.before ?? 'ok', input, env);
    };
  }
  definition.run = async (input, scope, view) => {
    env.fx.effect('run');
    if (spec.captureViews === true) env.views.push(projView(view));
    if (spec.run === undefined || spec.run.v === 'mirror') return ok(input);
    if (spec.run.v === 'mirror-times') return ok(input * spec.run.times);
    if (spec.run.v === 'bump-mirror') {
      env.state.epoch += spec.run.by ?? 1;
      return ok(input * (spec.run.times ?? 2));
    }
    return evalVerbAsync(spec.run, input, env);
  };
  if (spec.after !== 'none') {
    definition.after = async (input, actual, terminal) => {
      env.fx.effect('after');
      env.fx.effect(`actual-${actual.kind}`);
      if (spec.after?.v === 'terminal-read') {
        const read = await terminal.read(() => {
          env.fx.effect('terminal-read');
          return ok(1);
        });
        env.fx.effect('after-read-done');
        if (read.status !== 'COMPLETE') return read;
        return ok(undefined);
      }
      return evalVerbAsync(spec.after ?? 'ok', input, env);
    };
  }
  if (spec.cleanup !== 'none') {
    definition.cleanup = async (input, actual) => {
      env.fx.effect(`cleanup-${actual.kind}`);
      if (spec.cleanup === 'throw') throw new Error('cleanup secret failure');
    };
  }
  const projectSpec = spec.project ?? { effect: 'none' };
  if (projectSpec === 'throw') {
    definition.project = (actual) => {
      env.fx.effect('project');
      throw new Error(`project secret failure on ${actual.kind}`);
    };
  } else if (projectSpec === 'async') {
    definition.project = async (actual) => ({ effect: 'none', detail: actual.kind });
  } else if (projectSpec === 'invalid-effect') {
    definition.project = () => ({ effect: 'bogus', detail: null });
  } else {
    definition.project = () => {
      env.fx.effect('project');
      return {
        effect: projectSpec.effect,
        ...(projectSpec.receiptId === undefined ? {} : { receiptId: projectSpec.receiptId }),
        detail: projectSpec.detail ?? null,
      };
    };
  }
  if (spec.knowledgeObservations !== undefined) {
    definition.knowledge = async (input) => {
      env.fx.effect('knowledge');
      const outcome = await evalVerbAsync(spec.knowledgeOutcome ?? 'ok', input, env);
      if (outcome.status !== 'COMPLETE') return outcome;
      return ok(spec.knowledgeObservations);
    };
  }
  if (spec.contextSpec !== undefined) definition.context = () => spec.contextSpec;
  if (spec.terminalReads !== undefined) definition.terminalReads = spec.terminalReads;
  if (spec.replay !== undefined) definition.replay = spec.replay;
  return definition;
}

function makeNodeOptions(spec, state) {
  const raw = spec.options ?? {};
  return {
    knowledge: { maxItems: raw.maxItems ?? 0, current: () => frameOf(state), equal: Object.is },
    current: () => state.currentOk !== false,
  };
}

// ---------------------------------------------------------------------------
// Op interpreter. Ops run against env.ctxRef unless the op names a retained target.

async function runOps(ops, env, steps) {
  for (const op of ops ?? []) {
    await runOp(op, env, steps);
  }
}

async function runOp(op, env, steps) {
  const ctx = op.target === undefined ? env.ctxRef : env.retained.get(op.target);
  switch (op.op) {
    case 'log': env.log.log(op.name, op.detail ?? {}); return;
    case 'effect': env.fx.effect(op.name); return;
    case 'turns': for (let i = 0; i < op.n; i += 1) await Promise.resolve(); return;
    case 'bump': env.state.epoch += op.by ?? 1; return;
    case 'set-current': env.state.currentOk = op.value; return;
    case 'snapshot': steps.push({ op: 'remaining', ...ctx.remaining() }); return;
    case 'invoke': {
      env.fx.effect('invoke');
      const action = op.verb !== undefined && op.verb.v === 'value'
        ? () => op.verb.value
        : () => evalValueVerb(op.verb ?? 'ok', undefined, env);
      const result = await ctx.invoke(action);
      steps.push({ op: 'invoke', ...projOutcome(result) });
      return;
    }
    case 'invoke-outcome': {
      env.fx.effect('invoke-outcome');
      const result = await ctx.invokeOutcome(outcomeCallback(op.verb, env, 'invoke-outcome-action'));
      steps.push({ op: 'invoke-outcome', ...projOutcome(result) });
      return;
    }
    case 'child': {
      const parent = ctx;
      const result = await parent.child(fromMarker(op.depth), async (child) => {
        env.fx.effect('child-enter');
        if (op.retain !== undefined) env.retained.set(op.retain, child);
        const previous = env.ctxRef;
        env.ctxRef = child;
        await runOps(op.ops, env, steps);
        env.ctxRef = previous;
        return evalVerb(op.return ?? 'ok', null, env);
      });
      steps.push({ op: 'child', ...projOutcome(result) });
      return;
    }
    case 'leaf': {
      const hooks = {};
      for (const name of ['start', 'run', 'end']) {
        const verb = op.hooks?.[name];
        if (verb === undefined || verb === 'none') continue;
        hooks[name] = async (arg) => {
          env.fx.effect(name);
          env.log.log(name, {});
          if (name === 'run') return evalVerbAsync(verb, arg, env); // leaf run returns the Outcome
          await evalValueVerb(verb, arg, env);
          return undefined;
        };
      }
      const result = await ctx.leaf(hooks);
      steps.push({ op: 'leaf', ...projOutcome(result) });
      return;
    }
    case 'work': {
      const result = await ctx.work(fromMarker(op.units), async () => {
        env.fx.effect('work');
        return ok(op.value ?? null);
      });
      steps.push({ op: 'work', ...projOutcome(result) });
      return;
    }
    case 'node': {
      const definition = makeNodeDefinition(op, env);
      const options = makeNodeOptions(op, env.state);
      const result = await ctx.node(definition, op.input ?? 1, options);
      steps.push({ op: 'node', ...projOutcome(result) });
      return;
    }
    case 'nodes-parallel': {
      const results = await Promise.all(op.items.map((item) => {
        const definition = makeNodeDefinition(item, env);
        return ctx.node(definition, item.input ?? 1, makeNodeOptions(item, env.state));
      }));
      steps.push({ op: 'nodes-parallel', results: results.map(projOutcome) });
      return;
    }
    case 'record-decision': {
      const result = ctx.recordDecision(op.input);
      steps.push({ op: 'record-decision', result: result.status === 'COMPLETE' ? result.value ?? null : result.reason.code });
      return;
    }
    case 'record-model-decision': {
      const result = ctx.recordModelDecision(op.reason, op.action);
      steps.push({ op: 'record-model-decision', ...projOutcome(result) });
      return;
    }
    case 'fire': {
      env.fired.set(op.name, ctx.invoke(async () => {
        for (let i = 0; i < (op.turns ?? 4); i += 1) await Promise.resolve();
        env.fx.effect('fired');
        return op.value ?? null;
      }));
      steps.push({ op: 'fire', name: op.name });
      return;
    }
    case 'fire-child-leaf': {
      env.fired.set(op.name, ctx.child(0, (child) => child.leaf({
        start: async () => {
          env.fx.effect('start');
          for (let i = 0; i < (op.turns ?? 6); i += 1) await Promise.resolve();
        },
        run: async () => {
          env.fx.effect('run');
          return ok(1);
        },
        end: async () => {
          env.fx.effect('end');
        },
      })));
      steps.push({ op: 'fire-child-leaf', name: op.name });
      return;
    }
    case 'await-fired': {
      const result = await env.fired.get(op.name);
      steps.push({ op: 'await-fired', ...projOutcome(result) });
      return;
    }
    case 'borrow-workflow-scope': {
      const result = await env.api.borrowWorkflowScope(ctx, op.depth, async (child) => {
        env.fx.effect('borrow-enter');
        if (op.retain !== undefined) env.retained.set(op.retain, child);
        const previous = env.ctxRef;
        env.ctxRef = child;
        await runOps(op.ops, env, steps);
        env.ctxRef = previous;
        return evalVerb(op.return ?? 'ok', null, env);
      }, op.local);
      steps.push({ op: 'borrow-workflow-scope', ...projOutcome(result) });
      return;
    }
    case 'borrow-unregistered': {
      const result = await env.api.borrowWorkflowScope({}, op.depth ?? 0, async () => {
        env.fx.effect('borrow-action');
        return ok(1);
      });
      steps.push({ op: 'borrow-unregistered', ...projOutcome(result) });
      return;
    }
    case 'run-again': {
      const result = await env.session.run(async () => {
        env.fx.effect('rerun-root');
        return evalVerb(op.return ?? 'ok', null, env);
      });
      steps.push({ op: 'run-again', ...projOutcome(result) });
      return;
    }
    case 'model': {
      // profile 按 id 缓存：TS 以引用相等判断「同一 profile」（composition:351），
      // 真实调用方复用同一 profile 对象；driver 必须镜像该身份语义。
      let profile = env.modelProfiles.get(op.profile.id);
      if (profile === undefined) {
        profile = {
          id: op.profile.id, protocol: op.profile.protocol, endpoint: 'https://example.invalid/v1',
          model: op.profile.model,
          credential: () => 'test-credential',
          features: { tools: false, jsonSchema: false, toolsWithJsonSchema: false },
          limits: { requestBytes: op.profile.requestBytes, responseBytes: op.profile.responseBytes,
            maxOutputTokens: op.profile.maxOutputTokens, timeoutMs: 30000 },
        };
        env.modelProfiles.set(op.profile.id, profile);
      }
      const request = {
        system: 'test', input: [], tools: [], output: { kind: 'text' },
        maxOutputTokens: op.request.maxOutputTokens, requestKey: op.request.key,
        action: op.request.action, reason: op.request.reason,
      };
      const usage = op.usage ?? { input: null, output: null, total: null, kind: 'unavailable' };
      async function actionFn(id, attempt, check, signal, stamp, prepared) {
        env.fx.effect(`model-action-${op.request.action}`);
        if (op.actionVerbs) {
          const verb = op.actionVerbs[Math.min(attempt - 1, op.actionVerbs.length - 1)];
          if (verb.v === 'ok') return { outcome: ok(verb.value), usage, retryable: false };
          if (verb.v === 'overrun') return { outcome: stop('FAILED', 'MODEL_OUTPUT_OVERRUN', 'Model output overrun'), usage, retryable: false };
          return { outcome: stop('FAILED', verb.code, verb.message), usage, retryable: verb.retryable === true };
        }
        return { outcome: ok(null), usage, retryable: false };
      }
      const result = await env.api.managedModelCall(ctx, profile, request,
        (stampText, outputTokens) => {
          env.fx.effect('model-prepare');
          env.log.log('model-prepare', { outputTokens });
          return ok(null);
        },
        actionFn);
      steps.push({ op: 'model', ...projOutcome(result) });
      return;
    }
    case 'scope-info': {
      steps.push({
        op: 'scope-info',
        runIdSameAsRoot: ctx.runId === env.root.runId,
        scopeIdDiffersFromRoot: ctx.scopeId !== env.root.scopeId,
        signalAborted: ctx.signal.aborted,
      });
      return;
    }
    default: throw new Error(`unknown op ${op.op}`);
  }
}

// ---------------------------------------------------------------------------
// Exec modes

async function execPlainOrManaged(api, plan, log, fx) {
  const steps = [];
  const state = makeFactState(plan);
  const views = [];
  const env = {
    api, state, views, fx, log,
    retained: new Map(), fired: new Map(), session: undefined, root: undefined, ctxRef: undefined,
    modelProfiles: new Map(),
  };
  // 构造期快照语义：会话复制 seed 值；随后只改写运行时副本，计划本体保持构造期种子，
  // 因此参照序列化（doubles.plan）可以复现（R151：构造后改写不能越过已复制的上限）。
  const limitsObject = toLimits(plan.limits);
  // HYG2：`control` 键缺失传 undefined；显式 JSON null 原样传入（快照按 TS 属性读取顺序抛
  // V8 同文案 TypeError），其余经 makeControl 构建。
  const controlArg = plan.control === undefined ? undefined
    : plan.control === null ? null
      : makeControl(plan, state, log, fx);
  const session = new api.StandardWorkflowSession(limitsObject, controlArg);
  env.session = session;
  if (plan.mutateLimitsAfter !== undefined) {
    for (const [key, value] of Object.entries(plan.mutateLimitsAfter)) limitsObject[key] = value;
  }
  const result = await session.run(async (root) => {
    fx.effect('root-enter');
    env.root = root;
    env.ctxRef = root;
    env.retained.set('root', root);
    await runOps(plan.rootOps, env, steps);
    return evalVerb(plan.return ?? 'ok', null, env);
  }, makeCompletion(plan, env));
  const projection = { result: projOutcome(result), steps };
  if (views.length > 0) projection.views = views;
  if (plan.postOps !== undefined) {
    const postSteps = [];
    await runOps(plan.postOps, env, postSteps);
    projection.post = postSteps;
  }
  if (plan.projectDispositions === true) projection.dispositions = session.dispositions().map(projObservation);
  if (plan.projectFlow === true) {
    const flow = session.executionFlow();
    projection.flow = { status: flow.status, records: flow.records.map(projFlowRecord) };
  }
  return projection;
}

async function execRoute(api, plan, args, log) {
  const label = (name) => (outcome) => {
    log.log('route', { status: outcome.status, code: outcome.status === 'COMPLETE' ? null : outcome.reason.code });
    if (plan.handlerThrows === true) throw new Error('route handler secret failure');
    return `${name}:${outcome.status === 'COMPLETE' ? String(outcome.value) : outcome.reason.code}`;
  };
  const outcome = args[0] ?? plan.outcome;
  let exits;
  if (plan.exits === 'complete-only') exits = { COMPLETE: label('done') };
  else if (plan.exits === 'reject-only') exits = { REJECT: label('gate') };
  else if (plan.asyncHandler === true) {
    exits = {
      COMPLETE: async (o) => label('done')(o),
      REJECT: label('reject'), ASK: label('ask'), WAIT: label('wait'), UNKNOWN: label('unknown'), FAILED: label('failed'),
    };
  } else {
    exits = {
      COMPLETE: label('done'),
      REJECT: label('reject'), ASK: label('ask'), WAIT: label('wait'), UNKNOWN: label('unknown'), FAILED: label('failed'),
    };
  }
  const routed = await api.routeWorkflowOutcome(outcome, exits);
  return { routed };
}

async function execRecognition(api, plan, fx) {
  const env = { fx, log: { log: () => {} } };
  const steps = [];
  let recognizeFn = outcomeCallback(plan.recognize, { fx, log: { log: () => {} } }, 'recognize');
  if (plan.recognizeTurns !== undefined) {
    const inner = recognizeFn;
    recognizeFn = async () => {
      for (let i = 0; i < plan.recognizeTurns; i += 1) await Promise.resolve();
      return inner();
    };
  }
  const handleFn = outcomeCallback(plan.handle, { fx, log: { log: () => {} } }, 'handle');
  let pendingB;
  if (plan.parallelB !== undefined) {
    pendingB = api.runRecognitionHandling(
      toLimits(plan.parallelB.limits),
      outcomeCallback(plan.parallelB.recognize ?? 'ok', env, 'b-recognize'),
      outcomeCallback(plan.parallelB.handle ?? 'ok', env, 'b-handle'),
    );
  }
  const resultA = await api.runRecognitionHandling(toLimits(plan.limits), recognizeFn, handleFn);
  steps.push({ op: 'session-a', ...projOutcome(resultA) });
  if (pendingB !== undefined) {
    steps.push({ op: 'session-b', ...projOutcome(await pendingB) });
  }
  return { steps };
}

export const doubles = {
  'session-plan': (spec) => ({ plan: spec.plan }),
};

/** Expand size-marker strings into the exact boundary values the case needs. */
function expandMarkers(value) {
  if (value === 'GOAL_OVERSIZE') return 'g'.repeat(1025);
  if (value === 'UTF8_OVERSIZE') return 'é'.repeat(600); // 1200 UTF-8 bytes, 600 UTF-16 units
  if (value === 'DETAIL_OVERSIZE') return 'x'.repeat(65536);
  if (value === 'CONSTRAINTS_OVERSIZE') return Array.from({ length: 100 }, () => 'x'.repeat(1024));
  if (Array.isArray(value)) return value.map((item) => expandMarkers(item));
  if (value !== null && typeof value === 'object') {
    const out = {};
    for (const [key, child] of Object.entries(value)) out[key] = expandMarkers(child);
    return out;
  }
  return value;
}

/** Deeply replace the 'USE_ARG' marker with the decoded input value. */
function substitute(value, arg) {
  if (value === 'USE_ARG') return markerFor(arg);
  if (Array.isArray(value)) return value.map((item) => substitute(item, arg));
  if (value !== null && typeof value === 'object') {
    const out = {};
    for (const [key, child] of Object.entries(value)) out[key] = substitute(child, arg);
    return out;
  }
  return value;
}

function makeCase(family, name, rawPlan, argValue, useArg) {
  const plan = expandMarkers(useArg ? substitute(rawPlan, argValue) : rawPlan);
  return {
    case: `${family}/${name}`,
    input: useArg ? [E(argValue)] : [],
    doubles: {
      plan: { name: 'session-plan', plan },
      log: { name: 'recording-log' },
      fx: { name: 'effect-counter' },
    },
    run: runCase,
  };
}

export async function runCase(api, args, ctx) {
  const plan = ctx.doubles.plan.plan;
  const fx = ctx.doubles.fx;
  const log = ctx.doubles.log;
  let projection;
  if (plan.exec === 'route') projection = await execRoute(api, plan, args, log);
  else if (plan.exec === 'recognition') projection = await execRecognition(api, plan, fx);
  else projection = await execPlainOrManaged(api, plan, log, fx);
  return scrub(projection, new Map());
}

// ---------------------------------------------------------------------------
// Scenario table

const PLAIN = { maxCalls: 4, maxSteps: 7, maxDepth: 2 };
const MANAGED_LIMITS = { maxCalls: 10, maxSteps: 12, maxDepth: 3 };
const CONTROL = {
  limits: { maxWork: 2000000, maxEvents: 100, maxActiveScopes: 10, maxNoProgress: 5, maxActiveMs: 10000, maxSettlementMs: 1000 },
};
const COMPLETION_OK = { goal: 'actual goal', terminalReads: 0, validate: 'ok' };
const managed = (plan) => ({ ...plan, control: { ...CONTROL, ...plan.control }, completion: plan.completion ?? COMPLETION_OK });

const INVALID_NUMBERS = [
  ['nan', Number.NaN], ['inf', Number.POSITIVE_INFINITY], ['neg-inf', Number.NEGATIVE_INFINITY],
  ['negative', -1], ['fraction', 0.5], ['over-safe-integer', Number.MAX_SAFE_INTEGER + 1],
];

const stopStatuses = ['REJECT', 'ASK', 'WAIT', 'UNKNOWN', 'FAILED'];
const businessStop = (status) => ({ v: 'outcome', status, code: `BUSINESS_${status}`, message: 'Expected business outcome' });

export const scenarios = [
  {
    name: 'session-route',
    doubles,
    cases: [
      makeCase('session-route', 'complete-sync', { exec: 'route', outcome: ok(1) }),
      makeCase('session-route', 'reject-sync', { exec: 'route', outcome: stop('REJECT', 'NOT_AUTHORIZED', 'Denied') }),
      makeCase('session-route', 'ask-sync', { exec: 'route', outcome: stop('ASK', 'NEED_INPUT', 'Need human input') }),
      makeCase('session-route', 'wait-sync', { exec: 'route', outcome: stop('WAIT', 'WAIT_APPROVAL', 'Waiting for approval') }),
      makeCase('session-route', 'unknown-sync', { exec: 'route', outcome: stop('UNKNOWN', 'NOT_PROVEN', 'Cannot verify') }),
      makeCase('session-route', 'failed-sync', { exec: 'route', outcome: stop('FAILED', 'BIZ_FAILED', 'Domain failure') }),
      makeCase('session-route', 'handler-async-complete', { exec: 'route', outcome: ok(3), asyncHandler: true }),
      makeCase('session-route', 'handler-throws', { exec: 'route', outcome: ok(1), handlerThrows: true }),
      makeCase('session-route', 'missing-key-unknown', { exec: 'route', outcome: stop('UNKNOWN', 'NO_EVIDENCE', 'Unknown'), exits: 'complete-only' }),
      makeCase('session-route', 'missing-key-failed', { exec: 'route', outcome: stop('FAILED', 'NO_PATH', 'No path'), exits: 'reject-only' }),
      makeCase('session-route', 'partial-exits-sufficient', { exec: 'route', outcome: stop('REJECT', 'NO_PATH', 'No path'), exits: 'reject-only' }),
      makeCase('session-route', 'outcome-via-input-tv', { exec: 'route', outcome: ok(9) }, { status: 'COMPLETE', value: 12 }, true),
      makeCase('session-route', 'invoke-wraps-outcome-object', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 2, maxDepth: 0 },
        rootOps: [{ op: 'invoke', verb: { v: 'value', value: { status: 'FAILED', reason: { code: 'INNER', message: 'Plain value' } } } }],
      }),
      makeCase('session-route', 'invoke-outcome-preserves-reject', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 2, maxDepth: 0 },
        rootOps: [{ op: 'invoke-outcome', verb: businessStop('REJECT') }],
      }),
      ...stopStatuses.map((status) => makeCase('session-route', `leaf-end-throw-preserves-${status.toLowerCase()}`, {
        exec: 'plain', limits: { maxCalls: 2, maxSteps: 3, maxDepth: 0 },
        rootOps: [{
          op: 'leaf',
          hooks: { run: businessStop(status), end: { v: 'throw', message: 'PRIVATE_END_FAILURE' } },
        }],
      })),
    ],
  },
  {
    name: 'session-recognition',
    doubles,
    cases: [
      makeCase('session-recognition', 'success-sync-value-passing', {
        exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'ok', value: 2 }, handle: { v: 'plus', add: 1 },
      }),
      makeCase('session-recognition', 'success-async-both', {
        exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'turns', n: 2, then: { v: 'ok', value: 'intent' } },
        handle: { v: 'turns', n: 2, then: { v: 'ok', value: 'output' } },
      }),
      ...stopStatuses.map((status) => makeCase('session-recognition', `recognize-${status.toLowerCase()}-not-handled`, {
        exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'outcome', status, code: 'DOMAIN_REASON', message: 'Domain reason' },
        handle: { v: 'ok', value: 'incorrect' },
      })),
      ...stopStatuses.map((status) => makeCase('session-recognition', `handle-${status.toLowerCase()}-passthrough`, {
        exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'ok', value: 1 },
        handle: { v: 'outcome', status, code: 'HANDLE_STOP', message: 'Handle stop' },
      })),
      makeCase('session-recognition', 'recognize-throws', {
        exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'throw', message: 'PRIVATE_MARKER' }, handle: { v: 'ok', value: 'wrong' },
      }),
      makeCase('session-recognition', 'handle-throws', {
        exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'ok', value: 1 }, handle: { v: 'throw', message: 'PRIVATE_HANDLE_MARKER' },
      }),
      makeCase('session-recognition', 'budget-steps-zero', { exec: 'recognition', limits: { maxCalls: 2, maxSteps: 0, maxDepth: 1 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'budget-calls-zero', { exec: 'recognition', limits: { maxCalls: 0, maxSteps: 5, maxDepth: 1 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'budget-depth-zero', { exec: 'recognition', limits: { maxCalls: 2, maxSteps: 5, maxDepth: 0 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'budget-calls-one', { exec: 'recognition', limits: { maxCalls: 1, maxSteps: 5, maxDepth: 1 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'budget-steps-four', { exec: 'recognition', limits: { maxCalls: 2, maxSteps: 4, maxDepth: 1 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'budget-negative-invalid', { exec: 'recognition', limits: { maxCalls: -1, maxSteps: 5, maxDepth: 1 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'budget-nan-invalid', { exec: 'recognition', limits: { maxCalls: 2, maxSteps: 'NAN', maxDepth: 1 }, recognize: { v: 'ok', value: 1 }, handle: { v: 'ok', value: 2 } }),
      makeCase('session-recognition', 'independent-sessions-isolated', {
        exec: 'recognition', limits: { maxCalls: 1, maxSteps: 5, maxDepth: 1 },
        recognize: { v: 'ok', value: 'A' }, handle: { v: 'ok', value: 'A2' },
        recognizeTurns: 8,
        parallelB: { limits: { maxCalls: 2, maxSteps: 5, maxDepth: 1 }, recognize: { v: 'ok', value: 'B' }, handle: { v: 'ok', value: 'B2' } },
      }),
    ],
  },
  {
    name: 'session-context',
    doubles,
    cases: [
      makeCase('session-context', 'root-remaining-after-start', {
        exec: 'plain', limits: PLAIN, rootOps: [{ op: 'snapshot' }],
      }),
      makeCase('session-context', 'invoke-consumes-refusal-does-not', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 3, maxDepth: 0 },
        rootOps: [
          { op: 'invoke', verb: { v: 'ok', value: 1 } },
          { op: 'snapshot' },
          { op: 'invoke', verb: { v: 'ok', value: 2 } },
          { op: 'snapshot' },
        ],
      }),
      makeCase('session-context', 'invoke-async-action-value', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 2, maxDepth: 0 },
        rootOps: [{ op: 'invoke', verb: { v: 'turns', n: 3, then: { v: 'ok', value: 5 } } }],
      }),
      makeCase('session-context', 'depth-min-ancestor-chain', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 8, maxDepth: 4 },
        rootOps: [
          { op: 'child', depth: 1, ops: [
            { op: 'snapshot' },
            { op: 'child', depth: 8, ops: [
              { op: 'snapshot' },
              { op: 'child', depth: 0, ops: [{ op: 'effect', name: 'denied' }], return: { v: 'ok', value: 1 } },
              { op: 'snapshot' },
            ], return: { v: 'ok', value: 'ancestor' } },
          ], return: { v: 'ok', value: 'outer' } },
          { op: 'child', depth: 8, ops: [
            { op: 'snapshot' },
            { op: 'child', depth: 1, ops: [{ op: 'snapshot' }], return: { v: 'ok', value: 'local' } },
          ], return: { v: 'ok', value: 'wide' } },
          { op: 'snapshot' },
        ],
      }),
      ...INVALID_NUMBERS.map(([name, value]) => makeCase('session-context', `child-depth-invalid-${name}`, {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 4, maxDepth: 2 },
        rootOps: [{ op: 'child', depth: 'USE_ARG', ops: [{ op: 'effect', name: 'denied' }], return: { v: 'ok', value: 1 } }],
      }, value, true)),
      ...INVALID_NUMBERS.map(([name, value]) => makeCase('session-context', `run-limit-maxcalls-invalid-${name}`, {
        exec: 'plain', limits: { maxCalls: 'USE_ARG', maxSteps: 5, maxDepth: 2 },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      }, value, true)),
      makeCase('session-context', 'run-limit-maxsteps-invalid-nan', {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 'NAN', maxDepth: 2 },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      }),
      makeCase('session-context', 'run-limit-maxdepth-invalid-nan', {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 5, maxDepth: 'NAN' },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      }),
      makeCase('session-context', 'limits-nan-bypass-after-construct-denied', {
        exec: 'plain', limits: { maxCalls: 'NAN', maxSteps: 10, maxDepth: 1 },
        mutateLimitsAfter: { maxCalls: 1 },
        rootOps: [
          { op: 'invoke', verb: { v: 'ok', value: 1 } },
          { op: 'invoke', verb: { v: 'ok', value: 2 } },
          { op: 'invoke', verb: { v: 'ok', value: 3 } },
          { op: 'invoke', verb: { v: 'ok', value: 4 } },
        ],
      }),
      makeCase('session-context', 'limits-widen-after-construct-denied', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 3, maxDepth: 0 },
        mutateLimitsAfter: { maxCalls: 999, maxSteps: 999, maxDepth: 99 },
        rootOps: [
          { op: 'invoke', verb: { v: 'ok', value: 'first' } },
          { op: 'invoke', verb: { v: 'ok', value: 'second' } },
        ],
      }),
      makeCase('session-context', 'depth-widen-after-construct-denied', {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 4, maxDepth: 0 },
        mutateLimitsAfter: { maxDepth: 99 },
        rootOps: [{ op: 'child', depth: 99, ops: [{ op: 'effect', name: 'denied' }], return: { v: 'ok', value: 1 } }],
      }),
      makeCase('session-context', 'limits-shrink-after-construct-ignored', {
        exec: 'plain', limits: { maxCalls: 2, maxSteps: 3, maxDepth: 1 },
        mutateLimitsAfter: { maxCalls: 0, maxSteps: 0, maxDepth: 0 },
        rootOps: [{ op: 'child', depth: 0, ops: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }], return: { v: 'ok', value: 'child' } }],
      }),
      makeCase('session-context', 'leaf-hooks-budget-calls-short', {
        exec: 'plain', limits: { maxCalls: 2, maxSteps: 4, maxDepth: 0 },
        rootOps: [{ op: 'leaf', hooks: { start: 'ok', run: { v: 'ok', value: 1 }, end: 'ok' } }],
      }),
      makeCase('session-context', 'leaf-hooks-budget-steps-short', {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 3, maxDepth: 0 },
        rootOps: [{ op: 'leaf', hooks: { start: 'ok', run: { v: 'ok', value: 1 }, end: 'ok' } }],
      }),
      makeCase('session-context', 'leaf-start-throw-still-runs-end', {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 4, maxDepth: 0 },
        rootOps: [{ op: 'leaf', hooks: { start: { v: 'throw', message: 'start' }, run: { v: 'ok', value: 1 }, end: { v: 'throw', message: 'end' } } }],
      }),
      makeCase('session-context', 'leaf-end-throw-after-complete', {
        exec: 'plain', limits: { maxCalls: 2, maxSteps: 3, maxDepth: 0 },
        rootOps: [{ op: 'leaf', hooks: { run: { v: 'ok', value: 5 }, end: { v: 'throw', message: 'private fault' } } }],
      }),
      makeCase('session-context', 'leaf-end-throw-after-unknown-kept', {
        exec: 'plain', limits: { maxCalls: 2, maxSteps: 3, maxDepth: 0 },
        rootOps: [{ op: 'leaf', hooks: { run: { v: 'outcome', status: 'UNKNOWN', code: 'NO_EVIDENCE', message: 'not known' }, end: { v: 'throw', message: 'secret' } } }],
      }),
      makeCase('session-context', 'leaf-hooks-count-two-of-three', {
        exec: 'plain', limits: PLAIN,
        rootOps: [
          { op: 'leaf', hooks: { start: 'ok', run: { v: 'ok', value: 'done' } } },
          { op: 'snapshot' },
        ],
      }),
      makeCase('session-context', 'leaf-async-hooks-ordered', {
        exec: 'plain', limits: { maxCalls: 3, maxSteps: 4, maxDepth: 0 },
        rootOps: [{ op: 'leaf', hooks: { start: { v: 'turns', n: 1, then: 'ok' }, run: { v: 'ok', value: 7 }, end: { v: 'turns', n: 1, then: 'ok' } } }],
      }),
      makeCase('session-context', 'unjoined-child-work-not-masked', {
        exec: 'plain', limits: PLAIN,
        rootOps: [
          { op: 'child', depth: 0, ops: [{ op: 'fire', name: 'bg', turns: 4, value: 9 }], return: { v: 'ok', value: 'candidate' } },
          { op: 'await-fired', name: 'bg' },
        ],
      }),
      makeCase('session-context', 'unjoined-root-work-not-masked', {
        exec: 'plain', limits: PLAIN,
        rootOps: [{ op: 'fire', name: 'bg', turns: 4, value: 3 }],
        return: { v: 'ok', value: 1 },
      }),
      makeCase('session-context', 'retained-child-closed-all-methods-denied', {
        exec: 'plain', limits: PLAIN,
        rootOps: [{ op: 'child', depth: 0, ops: [], retain: 'kept', return: { v: 'ok', value: 2 } }],
        postOps: [
          { op: 'invoke', target: 'kept', verb: { v: 'ok', value: 1 } },
          { op: 'invoke-outcome', target: 'kept', verb: { v: 'ok', value: 2 } },
          { op: 'child', target: 'kept', depth: 0, ops: [], return: { v: 'ok', value: 3 } },
          { op: 'leaf', target: 'kept', hooks: { start: 'ok', run: { v: 'ok', value: 4 }, end: 'ok' } },
          { op: 'scope-info', target: 'kept' },
          { op: 'invoke', verb: { v: 'ok', value: 5 } },
        ],
      }),
      makeCase('session-context', 'retained-root-closed-after-run', {
        exec: 'plain', limits: PLAIN, rootOps: [],
        postOps: [
          { op: 'invoke', verb: { v: 'ok', value: 1 } },
          { op: 'child', depth: 0, ops: [], return: { v: 'ok', value: 2 } },
          { op: 'scope-info' },
        ],
      }),
      makeCase('session-context', 'ancestor-stop-fences-descendants', {
        exec: 'plain', limits: PLAIN,
        rootOps: [{ op: 'fire-child-leaf', name: 'bg', turns: 6 }],
        return: { v: 'outcome', status: 'UNKNOWN', code: 'REMOTE_UNKNOWN', message: 'Actual settlement unknown' },
        postOps: [{ op: 'await-fired', name: 'bg' }],
      }),
      makeCase('session-context', 'work-plain-session-invalid', {
        exec: 'plain', limits: PLAIN,
        rootOps: [{ op: 'work', units: 1, value: 5 }],
      }),
      makeCase('session-context', 'work-managed-ok', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'work', units: 3, value: 5 }, { op: 'snapshot' }],
      })),
      makeCase('session-context', 'work-invalid-units-zero', managed({
        exec: 'plain', limits: MANAGED_LIMITS, rootOps: [{ op: 'work', units: 0, value: 5 }],
      })),
      makeCase('session-context', 'work-invalid-units-negative', managed({
        exec: 'plain', limits: MANAGED_LIMITS, rootOps: [{ op: 'work', units: -2, value: 5 }],
      })),
      makeCase('session-context', 'work-invalid-units-fraction', managed({
        exec: 'plain', limits: MANAGED_LIMITS, rootOps: [{ op: 'work', units: 'NUM:1.5', value: 5 }],
      })),
      makeCase('session-context', 'scope-identity-root-vs-child', {
        exec: 'plain', limits: PLAIN,
        rootOps: [{ op: 'child', depth: 0, ops: [{ op: 'scope-info' }], return: { v: 'ok', value: 'child' } }, { op: 'scope-info' }],
        postOps: [{ op: 'scope-info' }],
      }),
    ],
  },
  {
    name: 'session-resource',
    doubles,
    cases: [
      makeCase('session-resource', 'deadline-active-zero', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, maxActiveMs: 0 } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'deadline-wall-zero', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, maxWallMs: 0 } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'clock-limit-invalid-negative', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, maxActiveMs: -1 } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'root-admission-calls-budget', managed({
        exec: 'plain', limits: { maxCalls: 0, maxSteps: 12, maxDepth: 3 },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'invoke-calls-budget-managed', managed({
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 12, maxDepth: 3 },
        rootOps: [
          { op: 'invoke', verb: { v: 'ok', value: 1 } },
          { op: 'invoke', verb: { v: 'ok', value: 2 } },
          { op: 'invoke', verb: { v: 'ok', value: 3 } },
        ],
      })),
      makeCase('session-resource', 'root-admission-steps-budget', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 1, maxDepth: 3 },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'invoke-steps-budget-managed', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 2, maxDepth: 3 },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'root-admission-work-budget-short-by-one', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 12, maxDepth: 3 },
        control: { limits: { ...CONTROL.limits, maxWork: 99110 } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'invoke-work-budget-after-exact-root', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 12, maxDepth: 3 },
        control: { limits: { ...CONTROL.limits, maxWork: 99111 } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-resource', 'child-events-budget-after-root', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 12, maxDepth: 3 },
        control: { limits: { ...CONTROL.limits, maxEvents: 5 } },
        rootOps: [{ op: 'child', depth: 0, ops: [], return: { v: 'ok', value: 'child' } }],
      })),
      makeCase('session-resource', 'parent-child-compete-last-local-budget', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 12, maxDepth: 3 },
        rootOps: [
          { op: 'borrow-workflow-scope', depth: 2, local: 99079, ops: [{ op: 'effect', name: 'denied' }], return: { v: 'ok', value: 0 } },
          { op: 'borrow-workflow-scope', depth: 2, local: 231267, ops: [{ op: 'node', input: 1 }], return: { v: 'ok', value: 0 } },
          { op: 'borrow-workflow-scope', depth: 2, local: 231268, ops: [{ op: 'node', input: 3, captureViews: true }], return: { v: 'ok', value: 6 } },
          { op: 'invoke', verb: { v: 'ok', value: 7 } },
          { op: 'snapshot' },
        ],
      })),
      makeCase('session-resource', 'nested-local-cap-inherits-ancestor', managed({
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 12, maxDepth: 3 },
        rootOps: [
          {
            op: 'borrow-workflow-scope', depth: 3, local: 99085,
            ops: [
              { op: 'borrow-workflow-scope', depth: 1, local: 198160, ops: [{ op: 'effect', name: 'denied' }], return: { v: 'ok', value: 0 } },
              { op: 'work', units: 1, value: 5 },
            ],
            return: { v: 'ok', value: 5 },
          },
        ],
      })),
      makeCase('session-resource', 'already-run-twice', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 3, maxDepth: 0 }, rootOps: [],
        postOps: [{ op: 'run-again' }, { op: 'run-again' }],
      }),
      makeCase('session-resource', 'unjoined-root-work-managed', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'fire', name: 'bg', turns: 4, value: 3 }],
        return: { v: 'ok', value: 1 },
      })),
    ],
  },
  {
    name: 'session-node',
    doubles,
    cases: [
      makeCase('session-node', 'success-minimal-projection', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true, projectFlow: true,
        rootOps: [{ op: 'node', input: 1, project: { effect: 'none' } }],
      })),
      makeCase('session-node', 'success-with-context-cleanup-views', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{
          op: 'node', input: 3, captureViews: true,
          contextSpec: { constraints: ['c1'], capabilities: ['cap1'], feedbackRevision: 0 },
          run: { v: 'mirror-times', times: 2 },
          project: { effect: 'committed', receiptId: 'receipt-1', detail: { n: 6 } },
        }],
        completion: { goal: 'actual goal', terminalReads: 0, validate: 'ok', captureViews: true },
      })),
      makeCase('session-node', 'before-reject-preserves-outcome', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, before: { v: 'outcome', status: 'REJECT', code: 'PRE_DENIED', message: 'Before refused' } }],
      })),
      makeCase('session-node', 'run-throws-exception-actual', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, run: { v: 'throw', message: 'run secret failure' }, project: { effect: 'none', receiptId: 'receipt-x' } }],
      })),
      makeCase('session-node', 'run-returns-reject-preserved', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, run: businessStop('REJECT') }],
      })),
      makeCase('session-node', 'after-throws-post-failed', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, after: { v: 'throw', message: 'after secret failure' } }],
      })),
      makeCase('session-node', 'cleanup-throws-cleanup-failed', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, cleanup: 'throw' }],
      })),
      makeCase('session-node', 'project-throw-invalid-projection', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, project: 'throw' }],
      })),
      makeCase('session-node', 'project-effect-unknown-rejected', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, project: { effect: 'unknown' } }],
      })),
      makeCase('session-node', 'project-async-guard-rejected', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, project: 'async' }],
      })),
      makeCase('session-node', 'project-invalid-effect-rejected', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, project: 'invalid-effect' }],
      })),
      makeCase('session-node', 'project-oversize-detail-rejected', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, project: { effect: 'committed', receiptId: 'receipt-real', detail: { large: 'DETAIL_OVERSIZE' } } }],
      })),
      makeCase('session-node', 'context-oversize-rejected-before-callbacks', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{
          op: 'node', input: 1,
          contextSpec: { constraints: ['CONSTRAINTS_OVERSIZE'], capabilities: [], feedbackRevision: 0 },
        }],
      })),
      makeCase('session-node', 'knowledge-non-complete-preserved', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{
          op: 'node', input: 1, options: { maxItems: 1 },
          knowledgeObservations: [],
          knowledgeOutcome: { v: 'outcome', status: 'REJECT', code: 'KNOWLEDGE_REJECT', message: 'Knowledge refused' },
        }],
      })),
      makeCase('session-node', 'knowledge-unresolved-requirement', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{
          op: 'node', input: 1, options: { maxItems: 1 },
          requiredKnowledge: [{ key: 'k', accepts: ['authority'] }],
          knowledgeObservations: [{ key: 'other', origin: 'authority', source: { id: 's1', scope: 'root', revision: 'r1' }, state: 'known', value: 1 }],
        }],
      })),
      makeCase('session-node', 'knowledge-resolves-and-runs', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { knowledge: { maxItems: 1, revisions: { s1: 'r1' } } },
        rootOps: [{
          op: 'node', input: 2, options: { maxItems: 1 },
          requiredKnowledge: [{ key: 'k', accepts: ['authority'] }],
          knowledgeObservations: [{ key: 'k', origin: 'authority', source: { id: 's1', scope: 'root', revision: 'r1' }, state: 'known', value: 7 }],
          run: { v: 'mirror-times', times: 2 },
        }],
      })),
      makeCase('session-node', 'required-knowledge-without-knowledge-fn', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, requiredKnowledge: [{ key: 'k', accepts: ['authority'] }] }],
      })),
      makeCase('session-node', 'id-empty-invalid', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, id: '' }],
      })),
      makeCase('session-node', 'goal-oversize-invalid', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, goal: 'GOAL_OVERSIZE' }],
      })),
      makeCase('session-node', 'run-stale-after-fact-bump', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, run: { v: 'bump-mirror', times: 2 } }],
      })),
      makeCase('session-node', 'after-terminal-read-ok', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, terminalReads: 1, after: { v: 'terminal-read' } }],
      })),
      makeCase('session-node', 'after-terminal-read-denied', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        rootOps: [{ op: 'node', input: 1, terminalReads: 0, after: { v: 'terminal-read' } }],
      })),
      makeCase('session-node', 'model-decision-ok-and-invalid-action', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectFlow: true,
        rootOps: [
          { op: 'record-model-decision', reason: 'No model required for this step', action: 'not-needed' },
          { op: 'record-model-decision', reason: 'No model required for this step', action: 'bogus' },
        ],
      })),
      makeCase('session-node', 'model-decision-invalid-reason', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'record-model-decision', reason: '', action: 'not-needed' }],
      })),
      makeCase('session-node', 'model-decision-oversize-utf8-reason', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'record-model-decision', reason: 'UTF8_OVERSIZE', action: 'unavailable' }],
      })),
      makeCase('session-node', 'record-decision-captures-seq', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectFlow: true,
        control: { executionFlow: { maxRecords: 64 } },
        rootOps: [{
          op: 'record-decision',
          input: { rule: 'route-rule', version: 'v1', applicability: 'always', selected: 'path-a', reason: 'policy match' },
        }],
      })),
      makeCase('session-node', 'record-decision-invalid-field-drops-flow', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectFlow: true,
        control: { executionFlow: { maxRecords: 64 } },
        rootOps: [{
          op: 'record-decision',
          input: { rule: 'route-rule', version: 'v1', applicability: 'always', selected: 'path-a', reason: 'policy match', verification: 'bogus' },
        }],
      })),
      makeCase('session-node', 'id-bytes-128-exact-passes', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, id: 'xx' + '漢'.repeat(42), project: { effect: 'none' } }],
      })),
      makeCase('session-node', 'id-bytes-129-over-invalid', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 1, id: 'xx' + '漢'.repeat(42) + 'y', project: { effect: 'none' } }],
      })),
      makeCase('session-node', 'receipt-bytes-128-exact-committed', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 2, project: { effect: 'committed', receiptId: 'rr' + '漢'.repeat(42), detail: null } }],
      })),
      makeCase('session-node', 'receipt-bytes-129-over-project-invalid', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'node', input: 2, project: { effect: 'committed', receiptId: 'rrr' + '漢'.repeat(42), detail: null } }],
      })),
      makeCase('session-node', 'model-decision-reason-1024-bytes-exact', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'record-model-decision', reason: 'x'.repeat(1024), action: 'not-needed' }],
      })),
      makeCase('session-node', 'model-decision-reason-1025-bytes-over', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'record-model-decision', reason: 'x'.repeat(1025), action: 'not-needed' }],
      })),
      makeCase('session-node', 'model-decision-reason-cjk-1024-bytes-exact', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'record-model-decision', reason: '漢'.repeat(341) + 'x', action: 'unavailable' }],
      })),
      makeCase('session-node', 'model-decision-reason-cjk-1025-bytes-over', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'record-model-decision', reason: '漢'.repeat(341) + 'xx', action: 'unavailable' }],
      })),
      makeCase('session-node', 'concurrent-nodes-distinct-progress', managed({
        exec: 'plain', limits: { maxCalls: 16, maxSteps: 20, maxDepth: 3 },
        rootOps: [{ op: 'nodes-parallel', items: [{ id: 'n1', input: 1 }, { id: 'n2', input: 2 }] }],
        completion: { goal: 'actual goal', terminalReads: 0, validate: 'ok', captureViews: true },
      })),
    ],
  },
  {
    name: 'session-runtime',
    doubles,
    cases: [
      makeCase('session-runtime', 'completion-required-missing', {
        exec: 'plain', limits: MANAGED_LIMITS, control: CONTROL, rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      }),
      makeCase('session-runtime', 'completion-invalid-goal-empty', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: '', terminalReads: 0, validate: 'ok' },
      })),
      makeCase('session-runtime', 'completion-invalid-goal-oversize', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'GOAL_OVERSIZE', terminalReads: 0, validate: 'ok' },
      })),
      makeCase('session-runtime', 'completion-invalid-validate-async', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'g', terminalReads: 0, validateAsync: true },
      })),
      makeCase('session-runtime', 'completion-invalid-required-without-observe', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'g', requiredKnowledge: [{ key: 'k', accepts: ['authority'] }], terminalReads: 0, validate: 'ok' },
      })),
      makeCase('session-runtime', 'completion-invalid-terminal-reads-negative', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'g', terminalReads: -1, validate: 'ok' },
      })),
      makeCase('session-runtime', 'managed-maxdepth-oversize-invalid', {
        exec: 'plain', limits: { maxCalls: 10, maxSteps: 12, maxDepth: 2147483648 }, control: CONTROL,
        completion: COMPLETION_OK, rootOps: [],
      }),
      makeCase('session-runtime', 'control-invalid-maxitems-oversize', {
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { ...CONTROL, knowledge: { maxItems: 4097 } },
        completion: COMPLETION_OK, rootOps: [],
      }),
      makeCase('session-runtime', 'validate-reject-preserved', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'actual goal', terminalReads: 0, validate: { v: 'outcome', status: 'REJECT', code: 'VETO', message: 'Validate refused' } },
      })),
      makeCase('session-runtime', 'validate-unknown-preserved', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'actual goal', terminalReads: 0, validate: { v: 'outcome', status: 'UNKNOWN', code: 'NOT_PROVEN', message: 'Validate unknown' } },
      })),
      makeCase('session-runtime', 'validate-throws-invalid', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        completion: { goal: 'actual goal', terminalReads: 0, validate: { v: 'throw', message: 'validate secret failure' } },
      })),
      makeCase('session-runtime', 'validate-captures-completion-view', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [],
        completion: { goal: 'actual goal', terminalReads: 0, validate: 'ok', captureViews: true },
      })),
      ...stopStatuses.map((status) => makeCase('session-runtime', `business-${status.toLowerCase()}-through-completion`, managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        return: businessStop(status),
      }))),
      makeCase('session-runtime', 'evidence-required-emit-throws', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { evidence: { required: true, emit: 'throw' } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'evidence-optional-emit-throws', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { evidence: { required: false, emit: 'throw' } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'evidence-required-emit-non-complete', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { evidence: { required: true, emit: 'outcome' } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'evidence-required-late-failure', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { evidence: { required: true, emit: 'throw-after-first' } },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'observe-throws-diagnostic-reason', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        control: { observe: 'throw' },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'observe-async-diagnostic-reason', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectDispositions: true,
        control: { observe: 'async' },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'execution-flow-disabled', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectFlow: true,
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'execution-flow-complete-root', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectFlow: true, projectDispositions: true,
        control: { executionFlow: { maxRecords: 64 } },
        rootOps: [],
      })),
      makeCase('session-runtime', 'execution-flow-overflow-incomplete', managed({
        exec: 'plain', limits: MANAGED_LIMITS, projectFlow: true,
        control: { executionFlow: { maxRecords: 2 } },
        rootOps: [],
      })),
      makeCase('session-runtime', 'invoke-currentness-lost-midflow', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'set-current', value: false }, { op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'root-admission-current-false', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { current: false },
        rootOps: [{ op: 'invoke', verb: { v: 'ok', value: 1 } }],
      })),
      makeCase('session-runtime', 'knowledge-frame-invalid-epoch', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { knowledge: { epoch: 'BAD_EPOCH' } },
        rootOps: [],
      })),
      makeCase('session-runtime', 'completion-observe-terminal-read-ok', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { knowledge: { maxItems: 1, revisions: { s1: 'r1' } } },
        rootOps: [],
        completion: {
          goal: 'actual goal', terminalReads: 1, validate: 'ok',
          requiredKnowledge: [{ key: 'k', accepts: ['authority'] }],
          observeMode: 'read-once',
          observations: [{ key: 'k', origin: 'authority', source: { id: 's1', scope: 'root', revision: 'r1' }, state: 'known', value: 'final' }],
        },
      })),
      makeCase('session-runtime', 'completion-observe-read-denied', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [],
        completion: {
          goal: 'actual goal', terminalReads: 0, validate: 'ok',
          observeMode: 'read-once', observations: [],
        },
      })),
      makeCase('session-runtime', 'completion-observation-invalid-key', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [],
        completion: {
          goal: 'actual goal', terminalReads: 1, validate: 'ok',
          observeMode: 'read-once',
          observations: [{ key: '', origin: 'authority', source: { id: 's1', scope: 'root', revision: 'r1' }, state: 'known', value: 1 }],
        },
      })),
      makeCase('session-runtime', 'completion-knowledge-missing', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { knowledge: { maxItems: 1 } },
        rootOps: [],
        completion: {
          goal: 'actual goal', terminalReads: 1, validate: 'ok',
          requiredKnowledge: [{ key: 'k', accepts: ['authority'] }],
          observeMode: 'read-once', observations: [],
        },
      })),
      makeCase('session-runtime', 'invalid-root-outcome-object', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [],
        return: { v: 'raw', value: 42 },
      })),
      makeCase('session-runtime', 'child-invalid-outcome-object', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        rootOps: [{ op: 'child', depth: 0, ops: [], return: { v: 'raw', value: 'KEEP_PLAIN' } }],
      })),
      makeCase('session-runtime', 'borrow-unregistered-root-scope-closed', {
        exec: 'plain', limits: { maxCalls: 1, maxSteps: 2, maxDepth: 0 }, rootOps: [],
        postOps: [{ op: 'borrow-unregistered' }],
      }),
      makeCase('session-runtime', 'borrow-plain-root-with-local-control-required', {
        exec: 'plain', limits: { maxCalls: 2, maxSteps: 4, maxDepth: 2 },
        rootOps: [{ op: 'borrow-workflow-scope', depth: 0, local: 5, ops: [], return: { v: 'ok', value: 1 } }],
      }),

      // ---------------------------------------------------------------- HYG2（CTRL-OBS-10）
      // 「键缺失 ≠ null」字段级参照负例：显式 null 穿透到 SDK（TS 行号见 manual 期望 note；
      // 形态先经 Node v22.23.3 对 dist@7775242a 实测：构造 TypeError / run FAILED
      // WORKFLOW_INVALID_LIMIT / snapshotControl 展开归一）。
      makeCase('session-runtime', 'hyg2-control-null-constructor-typeerror', {
        exec: 'plain', limits: MANAGED_LIMITS, control: null, rootOps: [],
      }),
      makeCase('session-runtime', 'hyg2-control-limits-null-constructor-typeerror', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: null },
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-control-limits-model-string-spread-normalized', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: 'x' } },
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-control-limits-model-null-spread-empty-object', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: null } },
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-control-executionflow-null-run-invalid-limit', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { executionFlow: null }, projectFlow: true,
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-control-executionflow-absent-flow-disabled', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        projectFlow: true,
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-control-evidence-null-run-invalid-limit', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { evidence: null },
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-control-observe-null-run-invalid-limit', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { observe: 'null' },
        rootOps: [],
      })),
      // HYG2-A1（CTRL-OBS-10 追加裁定）：`limits.maxWallMs: null` 是已提供的非法限额
      // （resource-control.ts:293-294 `maxWallMs !== undefined && !valid(...)`，Node W1/R5 实测
      // `Invalid workflow clock limit`）→ composition.ts:877 捕获 → WORKFLOW_INVALID_LIMIT；
      // 不得静默当作无 wall 放行。键缺失对照组：无 maxWallMs → 无 wall 照常完成（R6）。
      makeCase('session-runtime', 'hyg2-wallms-null-run-invalid-limit', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, maxWallMs: null } },
        rootOps: [],
      })),
      makeCase('session-runtime', 'hyg2-wallms-absent-no-wall-completes', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: (() => { const l = { ...CONTROL.limits }; delete l.maxWallMs; return l; })() },
        rootOps: [],
      })),
    ],
  },
  {
    name: 'session-model',
    doubles,
    cases: [
      makeCase('session-model', 'retry-success-after-retryable-failure', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'fail', code: 'PROVIDER_5XX', message: 'provider down', retryable: true }] },
          { op: 'snapshot' },
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'retry', maxOutputTokens: 16, reason: 'retry after provider outage' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
          { op: 'snapshot' },
        ],
      })),
      makeCase('session-model', 'fallback-success-on-different-profile', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'fail', code: 'PROVIDER_5XX', message: 'provider down', retryable: true }] },
          { op: 'model', profile: { id: 'p2', protocol: 'anthropic-messages', model: 'model-p2', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'fallback', maxOutputTokens: 16, reason: 'fall back to secondary' }, actionVerbs: [{ v: 'ok', value: 'fb' }] },
        ],
      })),
      makeCase('session-model', 'retry-requires-failed-retryable-previous', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'fail', code: 'NO_RETRY', message: 'not retryable', retryable: false }] },
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'retry', maxOutputTokens: 16, reason: 'retry' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'retry-requires-same-profile', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'fail', code: 'PROVIDER_5XX', message: 'provider down', retryable: true }] },
          { op: 'model', profile: { id: 'p2', protocol: 'anthropic-messages', model: 'model-p2', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'retry', maxOutputTokens: 16, reason: 'retry on p2' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'fallback-requires-different-profile', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'fail', code: 'PROVIDER_5XX', message: 'provider down', retryable: true }] },
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'fallback', maxOutputTokens: 16, reason: 'fallback on p1' }, actionVerbs: [{ v: 'ok', value: 'fb' }] },
        ],
      })),
      makeCase('session-model', 'initial-rejected-with-history', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'fail', code: 'PROVIDER_5XX', message: 'provider down', retryable: true }] },
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'initial again' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'invalid-request-zero-max-output-tokens', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 0, reason: 'need completion' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'output-overrun-stops-clock', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: 'need completion' }, actionVerbs: [{ v: 'overrun' }] },
          { op: 'invoke', verb: { v: 'ok', value: 1 } },
        ],
      })),
      // RV2-W02-6：reason.trim() 用 ECMAScript 空白集合（composition:345）——U+FEFF 被裁空
      // 判 MODEL_INVALID_REQUEST；U+0085 / U+001C 不在集合内故非空放行；普通空白裁后非空放行。
      makeCase('session-model', 'invalid-request-reason-bom-only', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: '\uFEFF' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'reason-nel-only-accepted', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: '\u0085' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'reason-fs-only-accepted', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: '\u001C' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
      makeCase('session-model', 'reason-padded-accepted', managed({
        exec: 'plain', limits: MANAGED_LIMITS,
        control: { limits: { ...CONTROL.limits, model: { maxCalls: 8, maxRetries: 4, maxOutputTokens: 100 } } },
        rootOps: [
          { op: 'model', profile: { id: 'p1', protocol: 'openai-chat', model: 'model-p1', requestBytes: 2048, responseBytes: 2048, maxOutputTokens: 100 }, request: { key: 'k1', action: 'initial', maxOutputTokens: 16, reason: '  need completion  ' }, actionVerbs: [{ v: 'ok', value: 'v2' }] },
        ],
      })),
    ],
  },
];