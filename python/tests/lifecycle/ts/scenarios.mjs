/** Lifecycle (B01) TS reference scenarios (PROTOCOL.md §4, §7).
 *
 * Inputs are wire TV values; doubles come only from A01's whitelist (`recording-log` under role
 * `log`, `effect-counter` under role `fx`). `recording-log` receives logger records as `['log', TV]`
 * and causal trace labels as `['trace', TV]` (plus explicit `state` payloads). Non-wire values
 * (classes, closures, gates, logger objects) are built inside `run`, never encoded into `input`.
 */
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const lfDoubles = () => ({ log: { name: 'recording-log' }, fx: { name: 'effect-counter' } });

const trace = (ctx, label) => ctx.doubles.log.log('trace', label);
const fx = (ctx, name) => ctx.doubles.fx.effect(name);
const defLogger = (ctx) => ({ error: (record) => ctx.doubles.log.log('log', record) });

function gate() {
  let resolve;
  const promise = new Promise((r) => { resolve = r; });
  return { promise, release: () => resolve() };
}

function makeCore(id, order, { start, exit, ctorError, noInit } = {}) {
  const packageMeta = { id, role: 'core', order };
  if (noInit) return { packageMeta };
  class Init {
    constructor() {
      if (ctorError) throw ctorError();
    }
    start(initCtx) {
      this._initCtx = initCtx;
      return start ? start(initCtx) : undefined;
    }
  }
  if (exit !== undefined) {
    Init.prototype[Symbol.asyncDispose] = function () { return exit(this._initCtx); };
  }
  return { packageMeta, Init };
}

function tracedCore(dc, id, order, opts = {}) {
  const label = opts.label ?? id;
  const start = opts.start ?? ((initCtx) => {
    trace(dc, 'start:' + label);
    fx(dc, label + ':start');
    if (opts.failInit) throw new Error(opts.initMessage ?? ('Init failure: ' + label));
  });
  const exit = opts.noExit ? undefined : (opts.exit ?? (() => {
    trace(dc, 'exit:' + label);
    fx(dc, label + ':exit');
    if (opts.failExit) throw new Error(opts.exitMessage ?? ('Exit failure: ' + label));
  }));
  return makeCore(opts.metaId ?? id, order, { start, exit, ctorError: opts.ctorError, noInit: opts.noInit });
}

function makeElem(label, { start, exit } = {}) {
  class Elem {
    start(ctx) {
      if (start) return start(ctx);
      return undefined;
    }
  }
  if (exit !== undefined) Elem.prototype[Symbol.asyncDispose] = function () { return exit(); };
  return new Elem();
}

const cases = [
  {
    case: 'lifecycle/order-skip-reverse-exit',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'business', 6),
        tracedCore(ctx, 'no-init', 3, { noInit: true }),
        tracedCore(ctx, 'kdp', 0),
        tracedCore(ctx, 'sdk', 4, { failExit: true, exitMessage: 'sensitive-sdk-exit-token' }),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      const result = await kernel.run({ appId: 'reference-app' }, () => {
        trace(ctx, 'business');
        fx(ctx, 'business:run');
        return 41;
      });
      await kernel[Symbol.asyncDispose]();
      return result;
    },
  },
  {
    case: 'lifecycle/stable-order-ties',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [tracedCore(ctx, 'b', 1), tracedCore(ctx, 'a', 1), tracedCore(ctx, 'z', 0)];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      await kernel.start({ appId: 'ties' });
      const value = await kernel.execute(() => ({ total: 3, label: 'ok' }));
      await kernel[Symbol.asyncDispose]();
      return value;
    },
  },
  {
    case: 'lifecycle/empty-cores',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([], defLogger(ctx));
      const value = await kernel.run({ appId: 'empty' }, () => 7);
      return value;
    },
  },
  {
    case: 'lifecycle/no-init-only-cores',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [tracedCore(ctx, 'c1', 1, { noInit: true }), tracedCore(ctx, 'c2', 0, { noInit: true })];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      const value = await kernel.run({ appId: 'no-init' }, () => 'done');
      return value;
    },
  },
  {
    case: 'lifecycle/context-spread-and-enter-fallback',
    input: [E({ appId: 'app-ctx', extra: 'kept', enter: 'spoofed' })],
    doubles: lfDoubles(),
    run: async (api, [context], ctx) => {
      class ExtensionInit {
        start() {
          trace(ctx, 'ext:start');
          fx(ctx, 'ExtensionInit:start');
        }
        [Symbol.asyncDispose]() {
          trace(ctx, 'ext:exit');
          fx(ctx, 'ExtensionInit:exit');
          throw new Error('ext secret exit');
        }
      }
      const parent = makeCore('parent', 0, {
        start: async (c) => {
          ctx.doubles.log.log('state', { appId: c.appId, extra: c.extra, enterIsFunction: typeof c.enter === 'function' });
          await c.enter(new ExtensionInit());
        },
        exit: () => { trace(ctx, 'parent:exit'); fx(ctx, 'parent:exit'); },
      });
      parent.packageMeta.id = 'parent-core';
      const kernel = new api.KernelLifecycle([parent], defLogger(ctx));
      return await kernel.run(context, () => 'ok');
    },
  },
  {
    case: 'lifecycle/component-id-sanitize',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const ids = [
        'good.Name-1_x',
        '',
        'bad id/space',
        'x'.repeat(101),
        'bad\n',
        'y'.repeat(100),
        '中文-组件',
      ];
      const children = ids.map((cid, i) => makeElem('c' + i, {
        start: () => { trace(ctx, 'child-start:' + i); },
        exit: () => {
          trace(ctx, 'child-exit:' + i);
          fx(ctx, 'child:exit:' + i);
          throw new Error('child secret exit ' + i);
        },
      }));
      const parent = makeCore('parent', 0, {
        start: async (c) => {
          for (let i = 0; i < children.length; i += 1) {
            await c.enter(children[i], ids[i]);
          }
        },
        exit: () => { trace(ctx, 'parent:exit'); },
      });
      const kernel = new api.KernelLifecycle([parent], defLogger(ctx));
      return await kernel.run({ appId: 'sanitize' }, () => 'done');
    },
  },
  {
    case: 'lifecycle/three-packages-second-start-fails',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'first', 1),
        tracedCore(ctx, 'second', 2, { failInit: true, initMessage: 'SECRET_TOKEN_INIT_42' }),
        tracedCore(ctx, 'third', 3),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      let failure;
      try {
        await kernel.start({ appId: 'three' });
      } catch (error) {
        failure = error;
      }
      await kernel[Symbol.asyncDispose]();
      throw failure;
    },
  },
  {
    case: 'lifecycle/init-constructor-throws-unentered',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'a', 1),
        tracedCore(ctx, 'b', 2, { ctorError: () => new Error('ctor boom secret 999') }),
        tracedCore(ctx, 'c', 3),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      return await kernel.start({ appId: 'ctor-fail' });
    },
  },
  {
    case: 'lifecycle/init-async-reject-rich-error',
    input: [{
      t: 'err',
      v: {
        name: 'TypeError',
        message: 'async init detail secret-key',
        fields: [['code', { t: 'str', v: 'E_INIT' }], ['flag', { t: 'bool', v: true }]],
      },
    }],
    doubles: lfDoubles(),
    run: async (api, [rootError], ctx) => {
      const cores = [
        tracedCore(ctx, 'a', 0),
        tracedCore(ctx, 'b', 1, {
          start: async (c) => {
            trace(ctx, 'start:b');
            fx(ctx, 'b:start');
            await Promise.resolve();
            throw rootError;
          },
        }),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      await kernel.start({ appId: 'rich-err' });
      return 'unreachable';
    },
  },
  {
    case: 'lifecycle/nested-child-enter-fails',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const root = new Error('nested Init failed');
      class NestedChild {
        start() { trace(ctx, 'child:init'); throw root; }
        [Symbol.asyncDispose]() { trace(ctx, 'child:exit'); }
      }
      class ParentInit {
        async start(c) { trace(ctx, 'parent:init'); await c.enter(new NestedChild()); }
        [Symbol.asyncDispose]() { trace(ctx, 'parent:exit'); }
      }
      const kernel = new api.KernelLifecycle([
        { packageMeta: { id: 'kdp', role: 'core', order: 0 }, Init: ParentInit },
      ], defLogger(ctx));
      await kernel.start({ appId: 'nested' });
      return 'unreachable';
    },
  },
  {
    case: 'lifecycle/concurrent-close-during-start',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const gateA = gate();
      const enteredB = gate();
      const cores = [
        tracedCore(ctx, 'A', 0),
        tracedCore(ctx, 'B', 1, {
          start: async (c) => {
            trace(ctx, 'start:B');
            fx(ctx, 'B:start');
            enteredB.release();
            await gateA.promise;
            trace(ctx, 'finish:B');
          },
        }),
        tracedCore(ctx, 'C', 2),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      const startOutcome = kernel.start({ appId: 'conc' }).then(
        () => ({ ok: true }),
        (e) => ({ ok: false, name: e.name, message: e.message }),
      );
      await enteredB.promise;
      const closeP = kernel[Symbol.asyncDispose]();
      trace(ctx, 'aclose-called');
      gateA.release();
      await closeP;
      return await startOutcome;
    },
  },
  {
    case: 'lifecycle/concurrent-close-second-fails-l3',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const rootCause = new Error('p2 root secret token');
      const failGate = gate();
      const enteredB = gate();
      const logs = [];
      const cores = [
        tracedCore(ctx, 'p1', 1),
        tracedCore(ctx, 'p2', 2, {
          start: async () => {
            trace(ctx, 'start:p2');
            fx(ctx, 'p2:start');
            enteredB.release();
            await failGate.promise;
            throw rootCause;
          },
        }),
        tracedCore(ctx, 'p3', 3),
      ];
      const kernel = new api.KernelLifecycle(cores, {
        error: (r) => { logs.push(r); fx(ctx, 'logger:' + r.event); },
      });
      const startP = kernel.start({ appId: 'l3' }).then(() => 'ok', (e) => e);
      await enteredB.promise;
      const closeP = kernel[Symbol.asyncDispose]();
      trace(ctx, 'aclose-called');
      failGate.release();
      const s = await startP;
      await closeP;
      await kernel[Symbol.asyncDispose]();
      return { startSameRoot: s === rootCause, startMessage: s.message, logs };
    },
  },
  {
    case: 'lifecycle/close-during-suspended-init-blocks',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const gateP = gate();
      const entered = gate();
      class SuspendedInit {
        async start() {
          trace(ctx, 'A:start');
          fx(ctx, 'A:start');
          entered.release();
          await gateP.promise;
          trace(ctx, 'A:finish');
        }
        [Symbol.asyncDispose]() { trace(ctx, 'A:exit'); fx(ctx, 'A:exit'); }
      }
      const kernel = new api.KernelLifecycle([
        { packageMeta: { id: 'kdp', role: 'core', order: 0 }, Init: SuspendedInit },
        tracedCore(ctx, 'B', 1),
      ], defLogger(ctx));
      const running = kernel.run({ appId: 'block' }, () => { trace(ctx, 'business'); });
      const failure = running.then(() => null, (error) => error);
      await entered.promise;
      let closed = false;
      const closing = kernel[Symbol.asyncDispose]().then(() => { closed = true; });
      await Promise.resolve();
      const closedBeforeRelease = closed;
      gateP.release();
      await closing;
      const result = await failure;
      return { closedBeforeRelease, runName: result.name, runMessage: result.message };
    },
  },
  {
    case: 'lifecycle/parallel-children-grandchild-rejected',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cause = new Error('first nested failure');
      const gateP = gate();
      const childStarted = gate();
      const logs = [];
      class FailedChild {
        start() { trace(ctx, 'failed:init'); throw cause; }
        [Symbol.asyncDispose]() { trace(ctx, 'failed:exit'); }
      }
      class GrandChild {
        start() { trace(ctx, 'grand:init'); }
      }
      class SlowChild {
        start(c) {
          trace(ctx, 'slow:init');
          childStarted.release();
          return (async () => {
            await gateP.promise;
            try {
              await c.enter(new GrandChild(), 'grand-child');
              trace(ctx, 'grand:accepted');
            } catch {
              trace(ctx, 'grand:rejected');
            }
          })();
        }
        [Symbol.asyncDispose]() { trace(ctx, 'slow:exit'); }
      }
      class Parent {
        start(c) {
          trace(ctx, 'parent:init');
          return Promise.all([
            c.enter(new FailedChild(), 'failed-child'),
            c.enter(new SlowChild(), 'slow-child'),
          ]).then(() => undefined);
        }
        [Symbol.asyncDispose]() { trace(ctx, 'parent:exit'); }
      }
      const kernel = new api.KernelLifecycle([
        { packageMeta: { id: 'kdp', role: 'core', order: 0 }, Init: Parent },
      ], { error: (r) => { logs.push(r); } });
      const starting = kernel.start({ appId: 'parallel' });
      const observed = starting.then(() => null, (error) => error);
      await childStarted.promise;
      const closeP = kernel[Symbol.asyncDispose]();
      gateP.release();
      await closeP;
      const failure = await observed;
      return { rootSame: failure === cause, logs };
    },
  },
  {
    case: 'lifecycle/concurrent-execute-close-barrier',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      let exited = false;
      const firstGate = gate();
      const secondGate = gate();
      const kernel = new api.KernelLifecycle([makeCore('kdp', 0, {
        start: () => { trace(ctx, 'init'); },
        exit: () => { trace(ctx, 'exit'); exited = true; },
      })], defLogger(ctx));
      await kernel.start({ appId: 'long-lived' });
      const first = kernel.execute(() => {
        trace(ctx, 'first:start');
        return (async () => {
          await firstGate.promise;
          trace(ctx, 'first:end');
          return 1;
        })();
      });
      const second = kernel.execute(() => {
        trace(ctx, 'second:start');
        return (async () => {
          await secondGate.promise;
          trace(ctx, 'second:end');
          return 2;
        })();
      });
      let closed = false;
      const closing = kernel[Symbol.asyncDispose]().then(() => { closed = true; });
      const thirdOutcome = await kernel.execute(() => { trace(ctx, 'must-not-enter'); return 0; }).then(
        () => 'resolved',
        (e) => { trace(ctx, 'third:rejected'); return e.name; },
      );
      await Promise.resolve();
      const closedAfterTick = closed;
      secondGate.release();
      const secondValue = await second;
      const closedAfterSecond = closed;
      const exitedAfterSecond = exited;
      firstGate.release();
      const firstValue = await first;
      await closing;
      await kernel[Symbol.asyncDispose]();
      return { thirdOutcome, closedAfterTick, closedAfterSecond, exitedAfterSecond, firstValue, secondValue };
    },
  },
  {
    case: 'lifecycle/close-waits-failing-business-keeps-root',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const rootCause = new Error('business private root failure');
      const started = gate();
      const gateP = gate();
      const logs = [];
      const kernel = new api.KernelLifecycle([
        tracedCore(ctx, 'resource', 0, { label: 'resource' }),
      ], { error: (log) => { logs.push(log); } });
      const running = kernel.run({ appId: 'biz-close' }, async () => {
        trace(ctx, 'business:started');
        started.release();
        await gateP.promise;
        throw rootCause;
      });
      const captured = running.then(() => null, (error) => error);
      await started.promise;
      const closing = kernel[Symbol.asyncDispose]();
      const logCountBeforeRelease = logs.length;
      gateP.release();
      await closing;
      const err = await captured;
      return { rootSame: err === rootCause, logCountBeforeRelease, logs };
    },
  },
  {
    case: 'lifecycle/exit-errors-continue-sanitized',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([
        tracedCore(ctx, 'kdp', 0, { failExit: true, exitMessage: 'sensitive kdp password=abc' }),
        tracedCore(ctx, 'sdk', 1, { failExit: true, exitMessage: 'sensitive sdk token=def' }),
        tracedCore(ctx, 'biz', 2, { failExit: true, exitMessage: 'sensitive biz key=ghi' }),
      ], defLogger(ctx));
      return await kernel.run({ appId: 'exit-fail' }, () => 'biz-value');
    },
  },
  {
    case: 'lifecycle/reentrant-and-repeated-close',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const owner = {};
      const a = makeCore('A', 0, {
        start: () => { trace(ctx, 'A:init'); fx(ctx, 'A:start'); },
        exit: () => { trace(ctx, 'A:exit'); fx(ctx, 'A:exit'); owner.kernel[Symbol.asyncDispose](); },
      });
      const b = makeCore('B', 2, {
        start: () => { trace(ctx, 'B:init'); fx(ctx, 'B:start'); },
        exit: () => { trace(ctx, 'B:exit'); fx(ctx, 'B:exit'); owner.kernel[Symbol.asyncDispose](); },
      });
      const kernel = new api.KernelLifecycle([a, b], defLogger(ctx));
      owner.kernel = kernel;
      await kernel.start({ appId: 'reentrant' });
      await Promise.all([
        kernel[Symbol.asyncDispose](),
        kernel[Symbol.asyncDispose](),
        kernel[Symbol.asyncDispose](),
      ]);
      await kernel[Symbol.asyncDispose]();
      return 'closed';
    },
  },
  {
    case: 'lifecycle/same-element-twice-disposed-once',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      class SharedChild {
        start() { trace(ctx, 'child:init'); }
        [Symbol.asyncDispose]() { trace(ctx, 'child:exit'); fx(ctx, 'child:exit'); throw new Error('child exit secret'); }
      }
      class Parent {
        async start(c) {
          trace(ctx, 'parent:init');
          const el = new SharedChild();
          await c.enter(el, 'first-name');
          await c.enter(el, 'second-name');
        }
        [Symbol.asyncDispose]() { trace(ctx, 'parent:exit'); }
      }
      const kernel = new api.KernelLifecycle([
        { packageMeta: { id: 'kdp', role: 'core', order: 0 }, Init: Parent },
      ], defLogger(ctx));
      await kernel.start({ appId: 'dup' });
      await kernel[Symbol.asyncDispose]();
      return 'done';
    },
  },
  {
    case: 'lifecycle/optional-exit-absent',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'plain1', 0, { noExit: true }),
        tracedCore(ctx, 'withExit', 1),
        tracedCore(ctx, 'plain2', 2, { noExit: true }),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      const value = await kernel.run({ appId: 'opt-exit' }, () => 'ok');
      const after = await kernel.execute(() => 1).then(() => null, (e) => e.name);
      return { value, after };
    },
  },
  {
    case: 'lifecycle/start-twice-rejected',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([tracedCore(ctx, 'kdp', 0)], defLogger(ctx));
      await kernel.start({ appId: 'first' });
      try {
        await kernel.start({ appId: 'second' });
      } catch (error) {
        await kernel[Symbol.asyncDispose]();
        throw error;
      }
      throw new Error('second start unexpectedly resolved');
    },
  },
  {
    case: 'lifecycle/start-after-close-still-start-once',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([tracedCore(ctx, 'kdp', 0)], defLogger(ctx));
      await kernel[Symbol.asyncDispose]();
      const s = await kernel.start({ appId: 'late' }).then(() => null, (e) => e);
      const x = await kernel.execute(() => 1).then(() => null, (e) => e);
      return { startError: { name: s.name, message: s.message }, execError: { name: x.name, message: x.message } };
    },
  },
  {
    case: 'lifecycle/execute-outside-running-rejected',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      let bizCalls = 0;
      const business = () => { bizCalls += 1; trace(ctx, 'must-not-run'); return 0; };
      const kernel = new api.KernelLifecycle([tracedCore(ctx, 'kdp', 0)], defLogger(ctx));
      const before = await kernel.execute(business).then(() => null, (e) => ({ name: e.name, message: e.message }));
      await kernel.start({ appId: 'ok' });
      const during = await kernel.execute(() => 5);
      await kernel[Symbol.asyncDispose]();
      const after = await kernel.execute(business).then(() => null, (e) => ({ name: e.name, message: e.message }));
      return { before, during, after, bizCalls };
    },
  },
  {
    case: 'lifecycle/execute-sync-throw-root-passthrough',
    input: [E({ appId: 'biz' }), {
      t: 'err',
      v: {
        name: 'Error',
        message: 'business secret sk-live-777',
        fields: [['code', { t: 'str', v: 'E_PAY' }], ['stage', { t: 'str', v: 'charge' }]],
      },
    }],
    doubles: lfDoubles(),
    run: async (api, [context, rootError], ctx) => {
      const kernel = new api.KernelLifecycle([tracedCore(ctx, 'kdp', 0)], defLogger(ctx));
      await kernel.start(context);
      return await kernel.execute(() => { throw rootError; });
    },
  },
  {
    case: 'lifecycle/execute-undefined-null-and-outcome-passthrough',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([tracedCore(ctx, 'kdp', 0)], defLogger(ctx));
      await kernel.start({ appId: 'vals' });
      const r1 = await kernel.execute(() => undefined);
      const r2 = await kernel.execute(() => null);
      const r3 = await kernel.execute(() => ({ status: 'UNKNOWN', reason: { code: 'NOT_KNOWN', message: 'No fact' } }));
      await kernel[Symbol.asyncDispose]();
      return [r1, r2, r3];
    },
  },
  {
    case: 'lifecycle/concurrent-execute-errors-and-logs',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const err1 = new Error('first secret A');
      const err2 = new Error('second secret B');
      const g1 = gate();
      const g2 = gate();
      const kernel = new api.KernelLifecycle([tracedCore(ctx, 'kdp', 0)], defLogger(ctx));
      await kernel.start({ appId: 'multi' });
      const b1 = () => {
        trace(ctx, 'b1:start');
        return (async () => { await g1.promise; throw err1; })();
      };
      const b2 = () => {
        trace(ctx, 'b2:start');
        return (async () => { await g2.promise; throw err2; })();
      };
      const b3 = () => { trace(ctx, 'b3:run'); return 'ok-3'; };
      const p1 = kernel.execute(b1).then(() => null, (e) => ({ same: e === err1, message: e.message }));
      const p2 = kernel.execute(b2).then(() => null, (e) => ({ same: e === err2, message: e.message }));
      const p3 = kernel.execute(b3);
      g1.release();
      const r1 = await p1;
      g2.release();
      const r2 = await p2;
      const v3 = await p3;
      await kernel[Symbol.asyncDispose]();
      return { r1, r2, v3 };
    },
  },
  {
    case: 'lifecycle/run-happy-path',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'third', 3),
        tracedCore(ctx, 'none', 2, { noInit: true }),
        tracedCore(ctx, 'first', 1),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      return await kernel.run({ appId: 'happy' }, async () => {
        trace(ctx, 'business:run');
        await Promise.resolve();
        return { total: 42 };
      });
    },
  },
  {
    case: 'lifecycle/run-init-failure-skips-business',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'ok', 0),
        tracedCore(ctx, 'bad', 1, { failInit: true, initMessage: 'run init secret' }),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      return await kernel.run({ appId: 'run-fail' }, () => {
        trace(ctx, 'business:ran');
        fx(ctx, 'business:ran');
        return 'unreachable';
      });
    },
  },
  {
    case: 'lifecycle/logger-throws-sync-preserved',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const primary = new Error('primary');
      const kernel = new api.KernelLifecycle([
        tracedCore(ctx, 'kdp', 0),
        tracedCore(ctx, 'sdk', 1, { failExit: true, exitMessage: 'exit secret' }),
      ], {
        error: () => { fx(ctx, 'logger-attempt'); throw new Error('logger secret failure'); },
      });
      await kernel.start({ appId: 'logger-sync' });
      try {
        await kernel.execute(() => { trace(ctx, 'business'); throw primary; });
      } catch (error) {
        await kernel[Symbol.asyncDispose]();
        throw error;
      }
      return 'unreachable';
    },
  },
  {
    case: 'lifecycle/logger-rejects-async-preserved',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const primary = new Error('primary');
      const logger = {
        error(record) {
          trace(ctx, 'log:' + record.stage);
          return Promise.reject(new Error('synthetic-logger-failure'));
        },
      };
      const kernel = new api.KernelLifecycle([
        tracedCore(ctx, 'kdp', 0),
        tracedCore(ctx, 'sdk', 1, { failExit: true, exitMessage: 'exit secret' }),
      ], logger);
      let caught;
      try {
        await kernel.run({ appId: 'logger-async' }, () => { throw primary; });
      } catch (error) {
        caught = error;
      }
      await new Promise((resolve) => setImmediate(resolve));
      throw caught;
    },
  },
  {
    case: 'lifecycle/logger-hanging-promise-does-not-block',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([
        tracedCore(ctx, 'kdp', 0),
        tracedCore(ctx, 'bad', 1, { failInit: true, initMessage: 'Init failure: bad' }),
      ], {
        error: () => {
          fx(ctx, 'logger-called');
          return new Promise(() => {});
        },
      });
      await kernel.start({ appId: 'logger-hang' });
      return 'unreachable';
    },
  },
  {
    case: 'lifecycle/enter-undefined-and-null-component-id',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      class FirstNamed {
        start() { trace(ctx, 'first:start'); }
        [Symbol.asyncDispose]() { trace(ctx, 'first:exit'); throw new Error('f secret'); }
      }
      class SecondNamed {
        start() { trace(ctx, 'second:start'); }
        [Symbol.asyncDispose]() { trace(ctx, 'second:exit'); throw new Error('s secret'); }
      }
      const parent = makeCore('parent', 0, {
        start: async (c) => {
          await c.enter(new FirstNamed(), undefined);
          await c.enter(new SecondNamed(), null);
        },
        exit: () => { trace(ctx, 'parent:exit'); },
      });
      const kernel = new api.KernelLifecycle([parent], defLogger(ctx));
      await kernel.start({ appId: 'undef-null' });
      await kernel[Symbol.asyncDispose]();
      return 'done';
    },
  },
  {
    case: 'lifecycle/package-id-invalid-sanitized-in-log',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'p0', 0, { metaId: 'bad id/密钥\n', failExit: true, exitMessage: 'e0 secret' }),
        tracedCore(ctx, 'p1', 1, { metaId: 'x'.repeat(101), failExit: true, exitMessage: 'e1 secret' }),
        tracedCore(ctx, 'p2', 2, { metaId: 'ok-id_2', failExit: true, exitMessage: 'e2 secret' }),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      return await kernel.run({ appId: 'pkg-id' }, () => 'done');
    },
  },
  {
    case: 'lifecycle/order-negative-fractional-numeric',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [
        tracedCore(ctx, 'b', 0.5),
        tracedCore(ctx, 'a', 2.5),
        tracedCore(ctx, 'z', -10),
        tracedCore(ctx, 'm', -2.5),
        tracedCore(ctx, 'y', 0),
      ];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      await kernel.start({ appId: 'num-order' });
      const originalOrder = cores.map((c) => c.packageMeta.id);
      await kernel[Symbol.asyncDispose]();
      return { originalOrder };
    },
  },
  {
    case: 'lifecycle/enter-after-start-phase-rejected',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const box = {};
      let lateStartCalls = 0;
      const lateElem = makeElem('late', { start: () => { lateStartCalls += 1; } });
      const core = makeCore('kdp', 0, {
        start: (c) => { box.enter = c.enter; trace(ctx, 'kdp:start'); },
        exit: () => { trace(ctx, 'kdp:exit'); },
      });
      const kernel = new api.KernelLifecycle([core], defLogger(ctx));
      await kernel.start({ appId: 'late-enter' });
      const runningErr = await box.enter(lateElem, 'late-child').then(() => null, (e) => e);
      await kernel[Symbol.asyncDispose]();
      const stoppedErr = await box.enter(lateElem, 'late-child').then(() => null, (e) => e);
      return {
        runningErr: { name: runningErr.name, message: runningErr.message },
        stoppedErr: { name: stoppedErr.name, message: stoppedErr.message },
        lateStartCalls,
      };
    },
  },
  {
    case: 'lifecycle/execute-before-start-escapes-closing-error',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const kernel = new api.KernelLifecycle([], defLogger(ctx));
      return await kernel.execute(() => 1);
    },
  },
  {
    // HYG2（CTRL-OBS-10）：`core.Init === undefined`（kernel-lifecycle.ts:142）只豁免缺失；
    // 显式 null 走 `new core.Init()`（:143）→ TypeError('core.Init is not a constructor') →
    // start 的 catch 记 DH_KDP_UNHANDLED（kernel-lifecycle.ts:121-131）→ aclose → 重抛。
    case: 'lifecycle/init-null-start-rejects-typeerror',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [{ packageMeta: { id: 'kdp', role: 'core', order: 0 }, Init: null }];
      const kernel = new api.KernelLifecycle(cores, defLogger(ctx));
      await kernel.start({ appId: 'hyg2-init-null' });
      return 'unreachable';
    },
  },
  {
    // HYG2：`logger: LifecycleLogger = console`（kernel-lifecycle.ts:110）参数默认值只替换
    // undefined；显式 null 保留 → log() 里 this.logger.error 抛错被 :285-290 try/catch 吞掉 →
    // init 失败与 exit 失败都静默，只有 trace/fx 落双，原始 err 照常重抛。
    case: 'lifecycle/logger-null-silent',
    input: [],
    doubles: lfDoubles(),
    run: async (api, _args, ctx) => {
      const cores = [tracedCore(ctx, 'bad', 0, { failInit: true, initMessage: 'init boom', failExit: true, exitMessage: 'exit boom' })];
      const kernel = new api.KernelLifecycle(cores, null);
      await kernel.start({ appId: 'hyg2-logger-null' });
      return 'unreachable';
    },
  },
];

export const scenarios = [
  { name: 'lifecycle', cases },
];
