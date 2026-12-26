/** W01 TS reference scenarios for standard-workflow.ts (Issue #1966).
 *
 * Each case carries a declarative, canonical-JSON `plan` inside its `doubles` spec
 * (family double `actor-plan`), plus standard `recording-log`, `effect-counter` and
 * `fake-ids` doubles. `run` reads `plan` back from `ctx.doubles.plan.plan` so both the
 * TS recorder and the Python replay consume the exact same serialized plan bytes.
 *
 * State-table cases build an XState `createMachine` from `plan.machine`; Python builds
 * its native `create_machine` state table from the identical `plan.machine` spec.
 */

import { types } from 'node:util';
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

export const extraModules = [];

const ok = (value) => ({ status: 'COMPLETE', value });
const nonComplete = (status, code, message) => ({ status, reason: { code, message } });
const failExec = () => nonComplete('FAILED', 'WORKFLOW_EXECUTION_FAILED', 'Workflow execution failed');
const mgFail = (code) => nonComplete('FAILED', code, 'Managed workflow did not complete');

const UUID_V4 = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u;
const isUuidV4 = (s) => typeof s === 'string' && UUID_V4.test(s);

const normVal = (x) => (x === undefined || x === null ? null : x);

function makeError(message, name = 'Error') {
  const e = new Error(message);
  if (name && name !== 'Error') e.name = name;
  return e;
}

function isSafeInt(v) {
  return typeof v === 'number' && Number.isSafeInteger(v);
}

/** ValueSpec closed expression language, mirrored 1:1 in Python test driver. */
function evalVal(spec, env) {
  if (spec === null || typeof spec === 'number' || typeof spec === 'string' || typeof spec === 'boolean') {
    return spec;
  }
  if (Array.isArray(spec)) return spec.map((s) => evalVal(s, env));
  if (typeof spec !== 'object') return undefined;
  const keys = Object.keys(spec);
  if (keys.length === 1) {
    const k = keys[0];
    const v = spec[k];
    switch (k) {
      case '$undef': return undefined;
      case '$input': return env.input;
      case '$arg': return env.args[v];
      case '$ctx': return env.context == null ? undefined : env.context[v];
      case '$event': {
        let cur = env.event;
        for (const part of String(v).split('.')) {
          if (cur === null || cur === undefined || typeof cur !== 'object') { cur = undefined; break; }
          cur = cur[part];
        }
        return cur;
      }
      case '$lit': return v;
      case '$const': return v;
      case '$add': return evalVal(v[0], env) + evalVal(v[1], env);
      case '$sub': return evalVal(v[0], env) - evalVal(v[1], env);
      case '$mul': return evalVal(v[0], env) * evalVal(v[1], env);
      case '$concat': return v.map((s) => String(evalVal(s, env))).join('');
      case '$arr': return v.map((s) => evalVal(s, env));
      case '$obj': {
        const out = {};
        for (const [key, sub] of Object.entries(v)) out[key] = evalVal(sub, env);
        return out;
      }
      default: break;
    }
  }
  const out = {};
  for (const [key, sub] of Object.entries(spec)) out[key] = evalVal(sub, env);
  return out;
}

function isTruthy(v) {
  if (v === undefined || v === null || v === false) return false;
  if (typeof v === 'number') return v !== 0 && !Number.isNaN(v);
  if (typeof v === 'string') return v.length > 0;
  return true;
}

/** Consume a Promise's rejection without altering the outcome (mirrors TS line 130). */
function observeRejectionOnly(value) {
  if (value && typeof value.then === 'function') {
    void Promise.prototype.then.call(Promise.resolve(value), undefined, () => undefined);
  }
}

/** Shared microtask drain (deterministic, no wall-clock timers). */
async function drain(turns) {
  const n = Math.max(1, turns || 8);
  for (let i = 0; i < n; i += 1) await Promise.resolve();
}

/** Fake AttachedActorScope implementing the narrow W01 Protocol with declarative knobs. */
function makeAttached(cfg, controller, projectBudget, env) {
  const { log, fx, uuidMap } = env;
  const state = {
    admissible: cfg.admissibleInitially !== false,
    remaining: projectBudget,
  };
  const signalInner = controller.signal;
  const signal = {
    get aborted() { return signalInner.aborted; },
    addEventListener(type, listener, options) {
      fx.effect('signal.add');
      log.log('signal.add', { type: String(type) });
      signalInner.addEventListener(type, listener, { once: Boolean(options && options.once) });
    },
    removeEventListener(type, listener) {
      fx.effect('signal.remove');
      log.log('signal.remove', { type: String(type) });
      signalInner.removeEventListener(type, listener);
    },
  };

  const attached = {
    signal,
    input(factory) {
      fx.effect('scope.input');
      log.log('scope.input.begin', {});
      if (cfg.inputCheckAdmission !== false && !state.admissible) {
        throw makeError('WORKFLOW_SCOPE_CLOSED');
      }
      const value = factory();
      if (cfg.guardAsyncInput !== false && value && typeof value.then === 'function') {
        observeRejectionOnly(value);
        throw makeError('WORKFLOW_ASYNC_POLICY');
      }
      log.log('scope.input.end', { value: normVal(value) });
      return value;
    },
    project(definitionId, callback) {
      fx.effect('scope.project');
      let token = uuidMap.get(definitionId);
      if (token === undefined) {
        token = `def-${uuidMap.size}`;
        uuidMap.set(definitionId, token);
      }
      log.log('scope.project', { definitionId: token, uuidOk: isUuidV4(definitionId), remaining: state.remaining });
      if ((cfg.projectCheckAdmission !== false && !state.admissible)
        || state.remaining <= 0 || cfg.projectForceFalse === true) {
        fx.effect('project.reject');
        return false;
      }
      state.remaining -= 1;
      let detail;
      try {
        detail = callback();
      } catch (err) {
        fx.effect('project.error');
        log.log('scope.project.error', { message: String(err && err.message !== undefined ? err.message : err) });
        return false;
      }
      if (detail && typeof detail.then === 'function') {
        observeRejectionOnly(detail);
        fx.effect('project.async');
        log.log('scope.project.async', {});
        return false;
      }
      if (cfg.projectSizeLimit !== -1) {
        const text = JSON.stringify(detail === undefined ? null : detail);
        if (text.length > cfg.projectSizeLimit) {
          fx.effect('project.oversize');
          log.log('scope.project.oversize', { length: text.length });
          return false;
        }
      }
      fx.effect('project.ok');
      log.log('scope.project.ok', { detail: normVal(detail) });
      return true;
    },
    map(callback) {
      fx.effect('scope.map');
      log.log('scope.map.begin', {});
      if (cfg.mapCheckAdmission !== false && !state.admissible) {
        log.log('scope.map.closed', {});
        return mgFail('WORKFLOW_SCOPE_CLOSED');
      }
      const value = callback();
      if (cfg.mapGuardAsync === true && value && typeof value.then === 'function') {
        observeRejectionOnly(value);
        throw makeError('WORKFLOW_ASYNC_POLICY');
      }
      if (cfg.mapValidateOutcome === true) {
        const valid = value !== null && typeof value === 'object' && (
          (value.status === 'COMPLETE' && Object.hasOwn(value, 'value'))
          || (['REJECT', 'ASK', 'WAIT', 'UNKNOWN', 'FAILED'].includes(String(value.status))
            && value.reason && typeof value.reason === 'object'
            && typeof value.reason.code === 'string' && typeof value.reason.message === 'string')
        );
        if (!valid) return mgFail('WORKFLOW_INVALID_OUTCOME');
        if (value.status === 'COMPLETE') return { status: 'COMPLETE', value: value.value };
        return { status: value.status, reason: { code: value.reason.code, message: value.reason.message } };
      }
      log.log('scope.map.end', { status: value && typeof value === 'object' ? String(value.status) : 'non-object' });
      return value;
    },
    stop(cancel) {
      fx.effect('attached.stop');
      log.log('attached.stop', { cancel: Boolean(cancel), aborted: signalInner.aborted });
      if (cfg.closeAdmissionOnStop !== false) state.admissible = false;
      if (cancel && cfg.stopAbortsSignal !== false && !signalInner.aborted) {
        controller.abort();
      }
    },
  };
  return { attached, state };
}

function makeFakeRoot(scopeCfg, controller, env, scopeKind = 'borrow') {
  const { log, fx, ctx } = env;
  return {
    borrow_actor_scope(maxProjections, action) {
      return (async () => {
        fx.effect('borrow');
        log.log('borrow.begin', { maxProjections: normVal(maxProjections) });
        if (scopeKind === 'plain' || scopeCfg.borrowBehavior === 'invalid-limit'
          || !isSafeInt(maxProjections) || maxProjections < 1 || maxProjections > 65536) {
          log.log('borrow.invalid-limit', {});
          return mgFail('WORKFLOW_INVALID_LIMIT');
        }
        if (scopeCfg.borrowBehavior === 'admission-fail') {
          log.log('borrow.admission-fail', {});
          return mgFail('WORKFLOW_ACTOR_ADMISSION');
        }
        const scopeLabel = ctx.doubles.ids.next();
        log.log('borrow.child', { scopeId: scopeLabel });
        const { attached, state } = makeAttached(scopeCfg, controller, maxProjections, env);
        const childScope = { tag: 'fake-child-scope', label: scopeLabel };
        let result;
        try {
          result = await action(childScope, attached);
        } catch (err) {
          if (scopeCfg.borrowBehavior === 'propagate') {
            log.log('borrow.propagate', {});
            throw err;
          }
          log.log('borrow.action-error', {});
          result = { status: 'FAILED', reason: { code: 'WORKFLOW_EXECUTION_FAILED', message: 'Workflow could not complete' } };
        }
        // Mirror ScopeLifetime.close(): closes admission after action settles (not via attached.stop).
        log.log('borrow.close', { admissibleBefore: state.admissible });
        state.admissible = false;
        return result;
      })();
    },
  };
}

function instrumentActor(rawSelf, plan, env, captured) {
  if (captured.instrumented) return;
  captured.instrumented = true;
  captured.actor = rawSelf;
  const { log, fx } = env;
  const origStop = rawSelf.stop.bind(rawSelf);
  rawSelf.stop = () => {
    const snap = rawSelf.getSnapshot();
    const st = snap && snap.status !== undefined ? snap.status : 'unknown';
    fx.effect('actor.stop');
    log.log('actor.stop', { status: String(st) });
    if (plan.actor.stopThrows) {
      throw makeError(plan.actor.stopMessage);
    }
    return origStop();
  };
  const origSubscribe = rawSelf.subscribe.bind(rawSelf);
  rawSelf.subscribe = (observer) => {
    fx.effect('subscribe');
    log.log('actor.subscribe', {});
    if (plan.actor.subscribeThrows) {
      throw makeError('injected subscribe failure');
    }
    captured.observer = observer;
    const wrapped = {
      next: (s) => {
        fx.effect('notify.next');
        const st = s && typeof s === 'object' && s.status !== undefined ? String(s.status) : 'non-object';
        log.log('notify.next', { status: st });
        if (observer && observer.next) observer.next(s);
      },
      error: (err) => {
        fx.effect('notify.error');
        log.log('notify.error', {});
        if (observer && observer.error) observer.error(err);
      },
      complete: () => {
        fx.effect('notify.complete');
        log.log('notify.complete', {});
        if (observer && observer.complete) observer.complete();
      },
    };
    const sub = origSubscribe(wrapped);
    return {
      unsubscribe: () => {
        fx.effect('unsubscribe');
        log.log('actor.unsubscribe', {});
        return sub.unsubscribe();
      },
    };
  };
}

function wrapLogic(baseLogic, plan, env, captured) {
  const wrapped = {
    getInitialSnapshot: (scope, input) => {
      instrumentActor(scope.self, plan, env, captured);
      return baseLogic.getInitialSnapshot(scope, input);
    },
    transition: (snapshot, event, scope) => baseLogic.transition(snapshot, event, scope),
  };
  if (baseLogic.start) {
    wrapped.start = (snapshot, scope) => baseLogic.start(snapshot, scope);
  }
  return wrapped;
}

function execInlineOp(a, env) {
  const { actor, context, event, input, args, log, fx, callbacks } = env;
  switch (a.op) {
    case 'log':
      log.log(a.name, evalVal(a.detail !== undefined ? a.detail : { $lit: null }, { context, event, input, args }));
      return;
    case 'effect':
      fx.effect(a.name);
      return;
    case 'stop':
      actor.stop();
      return;
    case 'throw':
      throw makeError(a.message || 'scripted throw', a.errorName || 'Error');
    case 'send':
      actor.send(evalVal(a.event, { context, event, input, args }));
      return;
    case 'microtask':
      queueMicrotask(() => {
        for (const sub of a.actions || []) execInlineOp(sub, env);
      });
      return;
    case 'callback': {
      const cb = callbacks[a.name];
      if (cb) cb(env);
      return;
    }
    default:
      throw new Error(`unknown inline op ${a.op}`);
  }
}

function makeMachineConfig(xstate, spec, ref, args, log, fx, callbacks) {
  const evalEnv = (context, event) => ({ context, event, input: ref.value, args });
  const compileAction = (a) => {
    if (a.op === 'assign') {
      return xstate.assign({ [a.key]: ({ context, event }) => evalVal(a.value, evalEnv(context, event)) });
    }
    if (a.op === 'raise') {
      return xstate.raise(({ context, event }) => evalVal(a.event, evalEnv(context, event)));
    }
    return ({ self, context, event }) => {
      execInlineOp(a, { actor: self, context, event, input: ref.value, args, log, fx, callbacks });
    };
  };
  const compileActions = (list) => (list || []).map(compileAction);
  const compileTransition = (t) => {
    const tr = {};
    if (t.target !== undefined && t.target !== null && t.target !== '') tr.target = t.target;
    if (t.guard !== undefined && t.guard !== null) {
      tr.guard = ({ context, event }) => isTruthy(evalVal(t.guard, evalEnv(context, event)));
    }
    if (t.actions && t.actions.length) tr.actions = compileActions(t.actions);
    return tr;
  };
  const states = {};
  for (const [name, s] of Object.entries(spec.states)) {
    const node = {};
    if (s.type) node.type = s.type;
    if (s.entry && s.entry.length) node.entry = compileActions(s.entry);
    if (s.exit && s.exit.length) node.exit = compileActions(s.exit);
    if (s.output !== undefined) {
      node.output = ({ context, event }) => evalVal(s.output, evalEnv(context, event));
    }
    if (s.on) {
      const on = {};
      for (const [evType, trs] of Object.entries(s.on)) {
        const list = Array.isArray(trs) ? trs : [trs];
        on[evType] = list.map(compileTransition);
      }
      node.on = on;
    }
    if (s.always && s.always.length) node.always = s.always.map(compileTransition);
    states[name] = node;
  }
  const cfg = {
    id: spec.id || 'w01-machine',
    initial: spec.initial,
    states,
  };
  if (spec.context !== undefined) {
    cfg.context = ({ input }) => {
      ref.value = input;
      return evalVal(spec.context, { context: {}, event: { type: 'xstate.init', input }, input, args });
    };
  }
  if (spec.output !== undefined) {
    cfg.output = ({ context, event }) => evalVal(spec.output, evalEnv(context, event));
  }
  return cfg;
}

function buildLogic(api, plan, args, log, fx, callbacks, captured) {
  const ref = { value: undefined };
  let base;
  if (plan.logicKind === 'machine') {
    base = api.xstate.createMachine(makeMachineConfig(api.xstate, plan.machine, ref, args, log, fx, callbacks));
  } else if (plan.logicKind === 'scripted') {
    const sc = plan.scripted;
    base = {
      getInitialSnapshot: (_scope, input) => ({
        status: sc.initialStatus,
        output: evalVal(sc.initialOutput, { context: {}, event: null, input, args }),
        error: undefined,
        input,
      }),
      start: (state, scope) => {
        for (const a of sc.startActions || []) {
          execInlineOp(a, {
            actor: scope.self, context: {}, event: { type: 'script.start' },
            input: state.input, args, log, fx, callbacks,
          });
        }
      },
      transition: (state, event) => {
        const tr = sc.transitions[event.type];
        if (!tr) return state;
        const next = { ...state };
        for (const key of ['status', 'value', 'output']) {
          if (Object.hasOwn(tr, key)) {
            next[key] = evalVal(tr[key], { context: state, event, input: state.input, args });
          }
        }
        return next;
      },
    };
  } else if (plan.logicKind === 'promise') {
    const pc = plan.promise;
    const gate = callbacks.gate;
    base = api.xstate.fromPromise(async ({ input }) => {
      if (pc.mode === 'input-times') return Number(input) * pc.factor;
      if (pc.mode === 'echo-input') return input;
      if (pc.mode === 'reject') throw makeError(pc.message);
      if (pc.mode === 'resolve-value') return evalVal(pc.value, { context: {}, event: null, input, args });
      if (pc.mode === 'gate-resolve') {
        await gate.promise;
        return evalVal(pc.value, { context: {}, event: null, input, args });
      }
      if (pc.mode === 'gate-reject') {
        await gate.promise;
        throw makeError(pc.message);
      }
      throw new Error(`unknown promise mode ${pc.mode}`);
    });
  } else if (plan.logicKind === 'null') {
    return null;
  } else if (plan.logicKind === 'empty') {
    return {};
  } else {
    throw new Error(`unknown logicKind ${plan.logicKind}`);
  }
  return wrapLogic(base, plan, { log, fx }, captured);
}

function makeMapper(mapperPlan, fx) {
  const kind = mapperPlan.kind;
  if (kind === 'async') {
    return async (out) => { fx.effect('map'); return ok(out); };
  }
  return (out) => {
    fx.effect('map');
    switch (kind) {
      case 'complete-output':
        return ok(normVal(out));
      case 'complete-raw':
        return ok(out);
      case 'complete-const':
        return ok(mapperPlan.value);
      case 'outcome':
        return mapperPlan.outcome;
      case 'wait-input':
        return { status: 'WAIT', reason: { code: 'WAIT_APPROVAL', message: String(out) } };
      case 'typed-or-unknown':
        return typeof out === 'number'
          ? ok(out)
          : nonComplete('UNKNOWN', mapperPlan.code, mapperPlan.message);
      case 'reject-promise':
        return (async () => {
          fx.effect('map_promise_body');
          throw makeError('synthetic mapper rejection');
        })();
      case 'resolve-promise':
        return (async () => {
          fx.effect('map_promise_body');
          return ok(99);
        })();
      case 'throw':
        throw makeError(mapperPlan.throwMessage);
      default:
        throw new Error(`unknown mapper kind ${kind}`);
    }
  };
}

function makeProject(projectMode, plan) {
  if (projectMode === 'not-fn') return 'not-a-function';
  if (projectMode === 'async-fn') {
    return async (snap) => ({ status: snap.status });
  }
  return (snap) => {
    if (projectMode === 'status') return { status: snap.status };
    if (projectMode === 'status-value') return { status: snap.status, value: normVal(snap.value) };
    if (projectMode === 'status-output') return { status: snap.status, output: normVal(snap.output) };
    if (projectMode === 'throw') throw makeError(plan.runIn.projectThrowMessage);
    if (projectMode === 'promise') {
      return (async () => ({ status: snap.status }))();
    }
    throw new Error(`unknown projectMode ${projectMode}`);
  };
}

function buildRunInOptions(plan, args, projectFn) {
  const ri = plan.runIn;
  if (ri.optionsMode === 'missing' || ri.optionsMode === 'undef') return undefined;
  if (ri.optionsMode === 'null') return null;
  if (ri.optionsMode === 'empty') return {};
  if (ri.optionsMode === 'no-project') return { maxProjections: ri.maxProjections };
  if (ri.optionsMode === 'noncallable-project') return { project: 'nope', maxProjections: ri.maxProjections };
  return {
    project: projectFn,
    maxProjections: ri.maxProjectionsArg ? args[0] : ri.maxProjections,
  };
}

function buildRunInInputArg(plan, baseInput, args, env) {
  const ri = plan.runIn;
  if (ri.inputMode === 'not-fn') return 123;
  if (ri.inputMode === 'async-fn') {
    return async () => {
      env.fx.effect('input.called');
      return evalVal(ri.inputValueSpec, { context: {}, event: null, input: baseInput, args });
    };
  }
  if (ri.inputMode === 'throw') {
    return () => {
      env.fx.effect('input.called');
      throw makeError(ri.inputError);
    };
  }
  if (ri.inputFactoryPromise === true) {
    return () => {
      env.fx.effect('input.called');
      return Promise.resolve('async-input-value');
    };
  }
  return (scope) => {
    env.fx.effect('input.called');
    env.log.log('input.factory', { scopeTag: scope && scope.tag ? String(scope.tag) : 'unknown' });
    return evalVal(ri.inputValueSpec, { context: {}, event: null, input: baseInput, args });
  };
}

async function execStep(step, i, ctxObj) {
  const { log, captured, controller, gate, attachedHolder, turns } = ctxObj;
  log.log('step', { i, kind: step.kind, hasObserver: captured.observer !== undefined && captured.observer !== null });
  switch (step.kind) {
    case 'abort':
      controller.abort();
      return;
    case 'resolveGate':
      gate.resolve(step.value !== undefined ? evalVal(step.value, { context: {}, event: null, input: undefined, args: [] }) : true);
      return;
    case 'actorStop':
      if (captured.actor) captured.actor.stop();
      return;
    case 'send':
      if (captured.actor) captured.actor.send(step.event);
      return;
    case 'rawNext':
      if (captured.observer) captured.observer.next(evalVal(step.value, { context: {}, event: null, input: undefined, args: [] }));
      return;
    case 'rawComplete':
      if (captured.observer) captured.observer.complete();
      return;
    case 'rawError':
      if (captured.observer) captured.observer.error(makeError(step.message || 'late error'));
      return;
    case 'closeAdmission':
      if (attachedHolder.state) attachedHolder.state.admissible = false;
      return;
    case 'drain':
      await drain(turns);
      return;
    default:
      throw new Error(`unknown step kind ${step.kind}`);
  }
}

function makeGate() {
  let resolveFn;
  let rejectFn;
  const promise = new Promise((res, rej) => { resolveFn = res; rejectFn = rej; });
  return { promise, resolve: resolveFn, reject: rejectFn };
}

export const doubles = {
  'actor-plan': (spec) => ({ plan: spec.plan }),
};

function normPlan(raw) {
  const mapper = { kind: 'complete-output', value: null, outcome: null, code: 'OUTPUT_UNKNOWN', message: 'Output type not established', throwMessage: 'mapper secret error', ...(raw.mapper || {}) };
  const actor = { stopThrows: false, stopMessage: 'injected stop failure', subscribeThrows: false, ...(raw.actor || {}) };
  const runIn = {
    usePublic: false,
    optionsMode: 'valid',
    inputMode: 'factory',
    inputError: 'input factory secret',
    inputValueSpec: { $arg: 0 },
    maxProjections: 3,
    maxProjectionsArg: false,
    projectMode: 'status',
    projectThrowMessage: 'projection secret error',
    ...(raw.runIn || {}),
  };
  const scope = {
    remaining: 3,
    preAborted: false,
    admissibleInitially: true,
    inputCheckAdmission: true,
    guardAsyncInput: true,
    projectCheckAdmission: true,
    projectForceFalse: false,
    projectSizeLimit: 64512,
    mapCheckAdmission: true,
    mapGuardAsync: false,
    mapValidateOutcome: false,
    closeAdmissionOnStop: true,
    stopAbortsSignal: true,
    borrowBehavior: 'mirror',
    ...(raw.scope || {}),
  };
  const scripted = {
    initialStatus: 'active', initialOutput: { $undef: true }, startActions: [], transitions: {},
    ...(raw.scripted || {}),
  };
  const logicKind = raw.logicKind || (raw.machine ? 'machine' : 'scripted');
  return {
    logicKind,
    machine: raw.machine ?? null,
    promise: null,
    exec: 'run',
    inputSpec: { $arg: 0 },
    drainTurns: 10,
    steps: [],
    ...raw,
    logicKind,
    actor,
    mapper,
    runIn,
    scope,
    scripted,
  };
}

function makeCase(caseName, rawPlan, argValue = null) {
  const plan = normPlan(rawPlan);
  return {
    case: `actor/${caseName}`,
    input: [E(argValue)],
    doubles: {
      plan: { name: 'actor-plan', plan },
      log: { name: 'recording-log' },
      fx: { name: 'effect-counter' },
      ids: { name: 'fake-ids', sequence: ['child-scope-1', 'child-scope-2'] },
    },
    run: runCase,
  };
}

export async function runCase(api, args, ctx) {
  const plan = ctx.doubles.plan.plan;
  const log = ctx.doubles.log;
  const fx = ctx.doubles.fx;
  const controller = new AbortController();
  const gate = makeGate();
  const captured = {};
  const callbacks = { gate };

  const env = { log, fx, ctx, uuidMap: new Map() };
  const mapper = makeMapper(plan.mapper, fx);
  const element = new api.XStateWorkflowElement(
    buildLogic(api, plan, args, log, fx, callbacks, captured),
    mapper,
  );
  const baseInput = evalVal(plan.inputSpec, { context: {}, event: null, input: undefined, args });
  const attachedHolder = {};
  let promise;

  if (plan.exec === 'run') {
    promise = element.run(baseInput);
  } else if (plan.exec === 'attached') {
    const { attached, state } = makeAttached(plan.scope, controller, plan.scope.remaining, env);
    attachedHolder.state = state;
    if (plan.scope.preAborted) controller.abort();
    const projectFn = makeProject(plan.runIn.projectMode, plan);
    promise = element.runActor(baseInput, attached, projectFn);
  } else if (plan.exec === 'run_in') {
    const ri = plan.runIn;
    const projectFn = makeProject(ri.projectMode, plan);
    const options = buildRunInOptions(plan, args, projectFn);
    const inputArg = buildRunInInputArg(plan, baseInput, args, env);
    if (ri.usePublic) {
      // Real TS runIn + real borrowActorScope; {} is not a NativeWorkflowContext in scopeBorrowers.
      if (plan.scope.preAborted) controller.abort();
      promise = element.runIn(inputArg, {}, options);
    } else {
      const fakeRoot = makeFakeRoot(plan.scope, controller, env, 'borrow');
      if (plan.scope.preAborted) controller.abort();
      // Mirror standard-workflow.ts:68-76 with deterministic fake root borrow entry.
      const runInMirror = () => {
        if (!options || typeof inputArg !== 'function' || typeof projectFn !== 'function'
          || types.isAsyncFunction(inputArg) || types.isAsyncFunction(projectFn)) {
          return Promise.resolve(failExec());
        }
        const { project, maxProjections } = options;
        return fakeRoot.borrow_actor_scope(maxProjections, async (scope, attached) => {
          const actualInput = attached.input(() => inputArg(scope));
          return element.runActor(actualInput, attached, project);
        });
      };
      promise = runInMirror();
    }
  } else {
    throw new Error(`unknown exec ${plan.exec}`);
  }

  const stepEnv = { log, captured, controller, gate, attachedHolder, turns: plan.drainTurns };
  await drain(plan.drainTurns);
  for (let i = 0; i < plan.steps.length; i += 1) {
    await execStep(plan.steps[i], i, stepEnv);
    await drain(plan.drainTurns);
  }
  await drain(plan.drainTurns);
  const result = await promise;
  return result;
}

const raiseGo = { op: 'raise', event: { type: 'GO' } };
const logStep = (name, detail) => (detail === undefined ? { op: 'log', name } : { op: 'log', name, detail });

function syncDoneMachine(extra = {}) {
  const goTransition = {
    target: 'done',
    actions: [{ op: 'assign', key: 'n', value: { $add: [{ $ctx: 'n' }, 10] } }],
  };
  return {
    id: 'sync-done',
    initial: 's0',
    context: { n: { $add: [{ $input: true }, 1] } },
    output: { $mul: [{ $ctx: 'n' }, 2] },
    states: {
      s0: { entry: [raiseGo], on: { GO: [goTransition] } },
      done: { type: 'final' },
    },
    ...extra,
  };
}

export const scenarios = [
  {
    name: 'actor',
    doubles,
    cases: [
      // ---------------- group A: public run() ----------------
      makeCase('run/sync-done-via-raise', {
        logicKind: 'machine', machine: syncDoneMachine(), inputSpec: { $arg: 0 },
      }, 3),
      makeCase('run/initial-final-void-output', {
        logicKind: 'machine',
        machine: { id: 'void-complete', initial: 'finished', states: { finished: { type: 'final' } } },
        inputSpec: { $undef: true },
        mapper: { kind: 'complete-const', value: 'void-complete' },
      }, null),
      makeCase('run/entry-self-send-two-snapshots', {
        logicKind: 'machine',
        machine: {
          id: 'self-send', initial: 'idle',
          context: { n: 0 },
          output: { $event: 'output' },
          states: {
            idle: {
              entry: [{ op: 'send', event: { type: 'GO' } }, logStep('entry:idle')],
              on: { GO: [{ target: 'done', actions: [logStep('trans:GO')] }] },
            },
            done: { type: 'final', output: { $const: 'from-done' } },
          },
        },
        inputSpec: { $undef: true },
        mapper: { kind: 'complete-output' },
      }, null),
      makeCase('run/promise-input-times', {
        logicKind: 'promise', promise: { mode: 'input-times', factor: 3, value: null, message: '' },
        mapper: { kind: 'typed-or-unknown' },
      }, 7),
      makeCase('run/promise-echo-non-number-unknown', {
        logicKind: 'promise', promise: { mode: 'echo-input', factor: 1, value: null, message: '' },
        mapper: { kind: 'typed-or-unknown' },
      }, 'not-a-number'),
      makeCase('run/promise-reject-sensitive', {
        logicKind: 'promise', promise: { mode: 'reject', value: null, message: 'sensitive upstream detail' },
      }, 1),
      makeCase('run/promise-gate-resolve-late', {
        logicKind: 'promise', promise: { mode: 'gate-resolve', factor: 1, value: { $add: [{ $arg: 0 }, 5] }, message: '' },
        steps: [{ kind: 'resolveGate' }],
      }, 10),
      makeCase('run/promise-gate-reject', {
        logicKind: 'promise', promise: { mode: 'gate-reject', factor: 1, value: null, message: 'async secret reject' },
        steps: [{ kind: 'resolveGate' }],
      }, 1),
      makeCase('run/entry-throw-sync', {
        logicKind: 'machine',
        machine: { id: 'bad', initial: 'bad', states: { bad: { entry: [{ op: 'throw', message: 'SECRET_ENTRY_MARKER' }] } } },
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/transition-action-throw', {
        logicKind: 'machine',
        machine: {
          id: 't-throw', initial: 'idle',
          states: { idle: { on: { BOOM: [{ target: '', actions: [{ op: 'throw', message: 'boom in transition' }] }] } } },
        },
        steps: [{ kind: 'send', event: { type: 'BOOM' } }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/self-stop-sync-in-entry', {
        logicKind: 'machine',
        machine: { id: 'self-stop', initial: 'active', states: { active: { entry: [{ op: 'stop' }] } } },
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/self-stop-microtask', {
        logicKind: 'machine',
        machine: { id: 'async-stop', initial: 'active', states: { active: { entry: [{ op: 'microtask', actions: [{ op: 'stop' }] }] } } },
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/done-maps-reject', {
        logicKind: 'machine', machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'r' } } },
        inputSpec: { $undef: true },
        mapper: { kind: 'outcome', outcome: nonComplete('REJECT', 'BIZ_REJECT', 'rejected by business') },
      }, null),
      makeCase('run/done-maps-ask', {
        logicKind: 'machine', machine: { id: 'm', initial: 'done', states: { done: { type: 'final' } } },
        inputSpec: { $undef: true },
        mapper: { kind: 'outcome', outcome: nonComplete('ASK', 'NEED_INPUT', 'need human input') },
      }, null),
      makeCase('run/done-maps-wait-approval', {
        logicKind: 'machine',
        machine: {
          id: 'm', initial: 's', context: { v: { $input: true } }, output: { $ctx: 'v' },
          states: { s: { entry: [raiseGo], on: { GO: [{ target: 'done' }] } }, done: { type: 'final' } },
        },
        inputSpec: { $arg: 0 },
        mapper: { kind: 'wait-input' },
      }, 'review'),
      makeCase('run/done-maps-unknown', {
        logicKind: 'machine', machine: { id: 'm', initial: 'done', states: { done: { type: 'final' } } },
        inputSpec: { $undef: true },
        mapper: { kind: 'outcome', outcome: nonComplete('UNKNOWN', 'NOT_PROVEN', 'cannot verify') },
      }, null),
      makeCase('run/done-maps-business-failed', {
        logicKind: 'machine', machine: { id: 'm', initial: 'done', states: { done: { type: 'final' } } },
        inputSpec: { $undef: true },
        mapper: { kind: 'outcome', outcome: nonComplete('FAILED', 'BIZ_FAILED', 'domain failure, not actor error') },
      }, null),
      makeCase('run/map-async-fn-not-started', {
        logicKind: 'promise', promise: { mode: 'echo-input', factor: 1, value: null, message: '' },
        mapper: { kind: 'async' },
      }, 7),
      makeCase('run/map-reject-promise', {
        logicKind: 'promise', promise: { mode: 'echo-input', factor: 1, value: null, message: '' },
        mapper: { kind: 'reject-promise' },
      }, 7),
      makeCase('run/map-resolve-promise', {
        logicKind: 'promise', promise: { mode: 'echo-input', factor: 1, value: null, message: '' },
        mapper: { kind: 'resolve-promise' },
      }, 7),
      makeCase('run/map-throws-sync', {
        logicKind: 'promise', promise: { mode: 'echo-input', factor: 1, value: null, message: '' },
        mapper: { kind: 'throw', throwMessage: 'mapper secret text' },
      }, 7),
      makeCase('run/late-callbacks-after-complete', {
        logicKind: 'machine', machine: { id: 'm', initial: 'done', output: { $event: 'output' }, states: { done: { type: 'final', output: 'first' } } },
        mapper: { kind: 'complete-raw' },
        steps: [
          { kind: 'rawNext', value: { $lit: { status: 'done', output: 'late-output' } } },
          { kind: 'rawComplete' },
          { kind: 'rawError', message: 'late error' },
          { kind: 'rawNext', value: { $lit: null } },
          { kind: 'rawNext', value: { $lit: 'not-an-object' } },
          { kind: 'rawNext', value: { $lit: 42 } },
        ],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/non-object-and-non-done-status-callbacks', {
        logicKind: 'scripted',
        scripted: {
          initialStatus: 'active', initialOutput: { $undef: true }, startActions: [],
          transitions: { FINISH: { status: 'done', output: { $lit: 'scripted-done' } } },
        },
        mapper: { kind: 'complete-raw' },
        steps: [
          { kind: 'rawNext', value: { $lit: null } },
          { kind: 'rawNext', value: { $lit: 'string-snap' } },
          { kind: 'rawNext', value: { $lit: 0 } },
          { kind: 'rawNext', value: { $lit: false } },
          { kind: 'rawNext', value: { $lit: { status: 'active' } } },
          { kind: 'send', event: { type: 'FINISH' } },
        ],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/observe-error-status-direct-next', {
        logicKind: 'scripted',
        scripted: { initialStatus: 'active', initialOutput: { $undef: true }, startActions: [], transitions: {} },
        steps: [{ kind: 'rawNext', value: { $lit: { status: 'error', error: 'x' } } }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/observe-stopped-status-direct-next', {
        logicKind: 'scripted',
        scripted: { initialStatus: 'active', initialOutput: { $undef: true }, startActions: [], transitions: {} },
        steps: [{ kind: 'rawNext', value: { $lit: { status: 'stopped' } } }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/scripted-error-transition-uses-error-channel', {
        logicKind: 'scripted',
        scripted: {
          initialStatus: 'active', initialOutput: { $undef: true }, startActions: [],
          transitions: { FAIL: { status: 'error', output: { $lit: 'should-not-map' } } },
        },
        steps: [{ kind: 'send', event: { type: 'FAIL' } }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/external-actor-stop', {
        logicKind: 'scripted',
        scripted: { initialStatus: 'active', initialOutput: { $undef: true }, startActions: [], transitions: {} },
        steps: [{ kind: 'actorStop' }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('run/null-logic', {
        logicKind: 'null', inputSpec: { $undef: true },
      }, null),
      makeCase('run/empty-logic-object', {
        logicKind: 'empty', inputSpec: { $undef: true },
      }, null),

      // ---------------- group B: runActor with attached ----------------
      makeCase('attached/sync-done-complete-projects-once', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', output: { $event: 'output' }, states: { done: { type: 'final', output: { $lit: 21 } } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status-output' },
        scope: { remaining: 2 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/self-send-two-snapshots-budget2', {
        exec: 'attached',
        logicKind: 'machine',
        machine: {
          id: 'm', initial: 'a',
          output: { $event: 'output' },
          states: {
            a: { entry: [{ op: 'send', event: { type: 'GO' } }], on: { GO: [{ target: 'b' }] } },
            b: { type: 'final', output: { $lit: 99 } },
          },
        },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status-output' },
        scope: { remaining: 2 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/self-send-two-snapshots-budget1-fails-before-map', {
        exec: 'attached',
        logicKind: 'machine',
        machine: {
          id: 'm', initial: 'a',
          output: { $event: 'output' },
          states: {
            a: { entry: [{ op: 'send', event: { type: 'GO' } }], on: { GO: [{ target: 'b' }] } },
            b: { type: 'final', output: { $lit: 99 } },
          },
        },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 1 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/self-stop-budget2-workflow-stopped', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'a', states: { a: { entry: [{ op: 'stop' }] } } },
        mapper: { kind: 'complete-const', value: 'wrong' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 2 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/self-stop-budget1-exhausts-on-stopped-snapshot', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'a', states: { a: { entry: [{ op: 'stop' }] } } },
        mapper: { kind: 'complete-const', value: 'wrong' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 1 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/entry-throw-projects-error-snapshot-on-error', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'bad', states: { bad: { entry: [{ op: 'throw', message: 'attached secret entry' }] } } },
        mapper: { kind: 'complete-const', value: 'wrong' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/stop-throws-complete-becomes-execution-failed', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'ok' } } },
        actor: { stopThrows: true, stopMessage: 'injected stop failure' },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/stop-throws-in-entry-and-finish-non-complete-keeps-failed', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'a', states: { a: { entry: [{ op: 'stop' }] } } },
        actor: { stopThrows: true, stopMessage: 'injected stop failure on stop' },
        mapper: { kind: 'complete-const', value: 'wrong' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/stop-throws-on-abort-keeps-workflow-stopped', {
        exec: 'attached',
        logicKind: 'scripted',
        scripted: { initialStatus: 'active', initialOutput: { $undef: true }, startActions: [], transitions: {} },
        actor: { stopThrows: true, stopMessage: 'stop failure after abort' },
        mapper: { kind: 'complete-const', value: 'wrong' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3 },
        steps: [{ kind: 'abort' }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/pre-aborted-signal-stops-before-subscribe', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'never' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, preAborted: true },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/cancel-while-active-stops-and-stops-map', {
        exec: 'attached',
        logicKind: 'promise',
        promise: { mode: 'gate-resolve', factor: 1, value: { $lit: 'late-value' }, message: '' },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3 },
        steps: [{ kind: 'abort' }, { kind: 'resolveGate' }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/late-callbacks-after-attached-complete-no-reproject', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', output: { $event: 'output' }, states: { done: { type: 'final', output: 'done-1' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status-output' },
        scope: { remaining: 5 },
        steps: [
          { kind: 'rawNext', value: { $lit: { status: 'done', output: 'late' } } },
          { kind: 'rawComplete' },
          { kind: 'rawError' },
        ],
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/project-callback-throws-fails-execution', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'throw', projectThrowMessage: 'project secret boom' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/project-returns-promise-fails-execution', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'promise' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/project-async-fn-guarded-fails-execution', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'async-fn' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/project-force-false-fails-execution', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, projectForceFalse: true },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/oversize-projection-fails-execution', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status-output' },
        scope: { remaining: 3, projectSizeLimit: 2 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/map-returns-promise-when-unguarded-fails-execution', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'resolve-promise' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, mapGuardAsync: false },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/map-guards-promise-throws-caught-by-observe', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        mapper: { kind: 'reject-promise' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, mapGuardAsync: true },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/admission-closed-before-done-map-returns-scope-closed', {
        exec: 'attached',
        logicKind: 'scripted',
        scripted: {
          initialStatus: 'active', initialOutput: { $undef: true }, startActions: [],
          transitions: { GO: { status: 'done', output: { $lit: 5 } } },
        },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, mapCheckAdmission: true, projectCheckAdmission: false },
        steps: [{ kind: 'closeAdmission' }, { kind: 'send', event: { type: 'GO' } }],
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/map-invalid-outcome-normalized-when-validating', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 1 } } },
        mapper: { kind: 'outcome', outcome: { status: 'COMPLETE' } },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, mapValidateOutcome: true },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/map-genuine-wait-outcome-with-admission-stop-cancel-true', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 1 } } },
        mapper: { kind: 'outcome', outcome: nonComplete('WAIT', 'WAIT_MORE', 'still waiting') },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3, mapValidateOutcome: true },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/subscribe-throws-fails-execution-and-stops', {
        exec: 'attached',
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', states: { done: { type: 'final', output: 'x' } } },
        actor: { subscribeThrows: true },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status' },
        scope: { remaining: 3 },
        inputSpec: { $undef: true },
      }, null),
      makeCase('attached/cancel-then-late-done-settles-once-stopped', {
        exec: 'attached',
        logicKind: 'scripted',
        scripted: {
          initialStatus: 'active', initialOutput: { $undef: true }, startActions: [],
          transitions: { GO: { status: 'done', output: { $lit: 'done-after-cancel' } } },
        },
        mapper: { kind: 'complete-output' },
        runIn: { projectMode: 'status-output' },
        scope: { remaining: 4 },
        steps: [
          { kind: 'abort' },
          { kind: 'rawNext', value: { $lit: { status: 'done', output: 'late-direct' } } },
          { kind: 'send', event: { type: 'GO' } },
        ],
        inputSpec: { $undef: true },
      }, null),

      // ---------------- group C: run() stop() throws ----------------
      makeCase('run/stop-throws-does-not-overturn-complete', {
        logicKind: 'machine',
        machine: { id: 'm', initial: 'done', output: { $event: 'output' }, states: { done: { type: 'final', output: 'keep-me' } } },
        actor: { stopThrows: true, stopMessage: 'stop boom ignored in run' },
        mapper: { kind: 'complete-output' },
        inputSpec: { $undef: true },
      }, null),

      // ---------------- group D: public run_in pre-check and real borrowActorScope passthrough ----------------
      makeCase('run_in/public-options-missing', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'missing', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-options-null', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'null', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-options-empty-project-missing', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'empty', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-options-no-project', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'no-project', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-project-non-function', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'noncallable-project', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-input-not-function', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', inputMode: 'not-fn', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-input-async-fn-rejected-before-borrow', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', inputMode: 'async-fn', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-project-async-fn-rejected-before-borrow', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', projectMode: 'async-fn', inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-valid-options-unregistered-root-invalid-limit', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', maxProjections: 2, inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-max-projections-zero-invalid-limit', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', maxProjections: 0, inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-max-projections-too-large-invalid-limit', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', maxProjections: 65537, inputValueSpec: { $arg: 0 } },
      }, 4),
      makeCase('run_in/public-max-projections-float-via-input-invalid-limit', {
        exec: 'run_in',
        runIn: { usePublic: true, optionsMode: 'valid', maxProjectionsArg: true, inputValueSpec: { $arg: 0 } },
      }, 1.5),

      // ---------------- group E: run_in mirror (Python public run_in <-> TS mirror of runIn body) ----------------
      makeCase('run_in/mirror-sync-complete', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: {
          id: 'ri', initial: 's', context: { v: { $add: [{ $input: true }, 2] } }, output: { $ctx: 'v' },
          states: { s: { entry: [{ op: 'send', event: { type: 'GO' } }], on: { GO: [{ target: 'done' }] } }, done: { type: 'final' } },
        },
        mapper: { kind: 'complete-output' },
        runIn: { maxProjections: 3, projectMode: 'status', inputValueSpec: { $arg: 0 } },
        inputSpec: { $arg: 0 },
      }, 5),
      makeCase('run_in/mirror-input-factory-throw-mirror-borrow-wraps', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        runIn: { inputMode: 'throw', inputError: 'input factory secret failure' },
        scope: { borrowBehavior: 'mirror' },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-input-factory-throw-propagate-borrow', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        runIn: { inputMode: 'throw', inputError: 'input factory raw secret' },
        scope: { borrowBehavior: 'propagate' },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-input-factory-returns-promise-guard-rejects', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        runIn: { inputMode: 'factory', inputValueSpec: { $lit: 'unused' }, inputFactoryPromise: true },
        scope: { borrowBehavior: 'propagate' },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-borrow-admission-failure-passthrough', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        scope: { borrowBehavior: 'admission-fail' },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-borrow-invalid-limit-zero', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        runIn: { maxProjections: 0 },
        scope: { borrowBehavior: 'mirror' },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-pre-aborted-root-signal-stops-before-subscribe', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        scope: { preAborted: true },
        runIn: { maxProjections: 2 },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-project-throw-consumed-by-borrow-scope', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final', output: 3 } } },
        runIn: { projectMode: 'throw', projectThrowMessage: 'proj secret detail' },
        inputSpec: { $arg: 0 },
      }, 1),
      makeCase('run_in/mirror-project-async-fn-rejected-at-run-in-precheck', {
        exec: 'run_in',
        logicKind: 'machine',
        machine: { id: 'ri', initial: 'done', states: { done: { type: 'final' } } },
        runIn: { projectMode: 'async-fn' },
        scope: { borrowBehavior: 'propagate' },
        inputSpec: { $arg: 0 },
      }, 1),
    ],
  },
];
