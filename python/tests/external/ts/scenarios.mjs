/** N01 (Issue #1972) TS reference scenarios for standard-external-workflow.ts and
 * standard-workflow-http.ts (PREP phase of python v0.1.0).
 *
 * Four families:
 *   external-endpoint   WorkflowEndpointElement construction, request denial, child-session
 *                       outcomes and reply building, snapshot (MODEL_*) leaks.
 *   external-transport  httpWorkflowTransport request construction and response reading against a
 *                       loopback (127.0.0.1, OS-assigned port) fake workflow service.
 *   external-run        ExternalWorkflowElement.invoke end to end: success, five non-success
 *                       echoes, reply validation, staleness, transport failures, budget, and the
 *                       same replay over real HTTP.
 *   external-boundary   value-space and limit boundaries for ids, inputs, outcomes and replies.
 *
 * All inputs are declarative specs (JSON-safe, TV-encoded). Random values (`randomUUID` for
 * correlation, native root run/scope ids) never enter the projection: facts are pinned by form
 * markers (`<uuid4>`), equality/inequality booleans and literal echo fields. Servers observe only
 * 127.0.0.1 with an OS-assigned port (`127.0.0.1:0` placeholder in `input`, substituted at run
 * time, port never recorded). Faked credentials are explicit local test markers, never real ones.
 * Effect counting uses the whitelisted `effect-counter` double; ordered observations use
 * `recording-log`. No new double kinds are introduced.
 */
import http from 'node:http';
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const PIN = 'a1c3e5f7b2d4c6e8a1c3e5f7b2d4c6e8a1c3e5f7b2d4c6e8a1c3e5f7b2d4c6e8';
const ID = { contract: 'contracts.n01.external', revision: 'v1.0.0', packagePin: PIN };
const LIMITS = { maxCalls: 4, maxSteps: 8, maxDepth: 4 };
const HTTP_LIMITS = { requestBytes: 65536, responseBytes: 131072, timeoutMs: 2000, allowTrustedHttp: true };
const DOUBLES = { log: { name: 'recording-log' }, counter: { name: 'effect-counter' } };
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/u;
const S1044 = 'k'.repeat(1024);
const S1045 = `${S1044}x`;
const ASCII_OVER = 'a'.repeat(65537);
const CJK_OVER = '中'.repeat(30000);

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const uidForm = value => (typeof value === 'string' && UUID_RE.test(value) ? '<uuid4>' : value);

/** Object with one extra own enumerable key, for snapshot `unsafe key` probes (a literal
 * `__proto__:` would set the prototype instead of defining the key). */
const withUnsafeKey = (base, key, value) => {
  const out = { ...base };
  Object.defineProperty(out, key, { value, enumerable: true, writable: true, configurable: true });
  return out;
};

/** Nesting chain of `depth` wrapper objects with `{end: 1}` at the center: the innermost value
 * sits at snapshot depth `depth + 1` relative to the object the snapshot starts at. */
const nested = depth => {
  let out = { end: 1 };
  for (let index = 0; index < depth; index += 1) out = { n: out };
  return out;
};

const errJson = error => ({
  name: error !== null && typeof error === 'object' ? error.name ?? 'Error' : 'Error',
  message: error !== null && typeof error === 'object' ? error.message ?? String(error) : String(error),
});

/** Normalized six-state outcome: literal status/value, reason scalars, raw fallback for
 * non-object shapes. `undefined` values become null markers only where the protocol cannot carry
 * them; `value: undefined` itself stays (TV `undef`) because COMPLETE+undefined is a pinned quirk. */
function normOutcome(outcome) {
  if (!outcome || typeof outcome !== 'object' || Array.isArray(outcome)) {
    return { kind: 'raw', value: outcome === undefined ? null : outcome };
  }
  const out = { kind: 'outcome', status: typeof outcome.status === 'string' ? outcome.status : null };
  if (Object.hasOwn(outcome, 'value')) out.value = outcome.value;
  const reason = outcome.reason;
  const reasonObject = reason !== null && typeof reason === 'object' && !Array.isArray(reason);
  out.reasonCode = reasonObject && typeof reason.code === 'string' ? reason.code : null;
  out.reasonMessage = reasonObject && typeof reason.message === 'string' ? reason.message : null;
  return out;
}

/** Normalized WorkflowReply: echoed correlation fields are literal (caller-supplied), child ids
 * are random UUIDs and appear as form markers plus one distinctness fact. */
function normReply(reply) {
  return {
    contract: reply.contract,
    revision: reply.revision,
    packagePin: reply.packagePin,
    correlation: reply.correlation,
    parentRun: reply.parentRun,
    parentScope: reply.parentScope,
    childRun: uidForm(reply.childRun),
    childScope: uidForm(reply.childScope),
    childDistinct: reply.childRun !== reply.childScope,
    outcome: normOutcome(reply.outcome),
  };
}

/** Request facts as observed by a transport: identity literal, correlation and parent ids are
 * random UUIDs pinned by form + distinctness, input echoed, abort state at call time. */
function requestFacts(q, signal) {
  return {
    contract: q.contract,
    revision: q.revision,
    packagePin: q.packagePin,
    correlation: uidForm(q.correlation),
    parentRun: uidForm(q.parentRun),
    parentScope: uidForm(q.parentScope),
    parentFormsDistinct: q.parentRun !== q.parentScope,
    correlationIsUuid: typeof q.correlation === 'string' && UUID_RE.test(q.correlation),
    signalAborted: signal ? signal.aborted === true : false,
    input: q.input === undefined ? null : q.input,
  };
}

/** Declarative reply/annotation builder: strings starting with `$` read the captured request
 * (`$correlation`, `$parentRun`, `$parentScope`, `$contract`, `$revision`, `$packagePin`,
 * `$input`); `$undefined` yields `undefined`; `$cycle` yields a self-referential object. */
function subValue(value, q) {
  if (typeof value === 'string' && value.charCodeAt(0) === 0x24) {
    const key = value.slice(1);
    if (key === 'cycle') { const o = {}; o.self = o; return o; }
    if (key === 'undefined') return undefined;
    return q[key];
  }
  if (Array.isArray(value)) return value.map(item => subValue(item, q));
  if (value && typeof value === 'object') {
    const out = {};
    for (const key of Object.keys(value)) out[key] = subValue(value[key], q);
    return out;
  }
  return value;
}

// ---------------------------------------------------------------- loopback harness

function watchedKeys(specHeaders) {
  const keys = new Set(['content-type']);
  for (const key of Object.keys(specHeaders ?? {})) keys.add(key.toLowerCase());
  return [...keys].filter(key => !['host', 'connection', 'content-length'].includes(key)).sort();
}

function watchedHeaderObject(headersMap, keys) {
  const out = {};
  for (const key of keys) {
    const value = headersMap[key];
    out[key] = value === undefined || value === null ? null : String(value);
  }
  return out;
}

function normServerBody(body) {
  return {
    contract: body.contract ?? null,
    revision: body.revision ?? null,
    packagePin: body.packagePin ?? null,
    correlation: uidForm(body.correlation ?? null),
    parentRun: uidForm(body.parentRun ?? null),
    parentScope: uidForm(body.parentScope ?? null),
    input: body.input === undefined ? null : body.input,
  };
}

function buildWorkflowReply(route, body) {
  const pick = (override, fallback) => (override === undefined ? fallback : subValue(override, body));
  return {
    contract: pick(route.contract, body.contract),
    revision: pick(route.revision, body.revision),
    packagePin: pick(route.packagePin, body.packagePin),
    correlation: pick(route.correlation, body.correlation),
    parentRun: pick(route.parentRun, body.parentRun),
    parentScope: pick(route.parentScope, body.parentScope),
    childRun: subValue(route.childRun, body),
    childScope: subValue(route.childScope, body),
    outcome: subValue(route.outcome, body),
  };
}

/** Loopback-only fake service. One route per case; the route spec is recorded in `input`.
 * Kinds: `workflow` (parses the request, echoes identity/correlation fields, stamps child ids and
 * outcome from config, `$` substitution supported), `raw` (fixed status/body, optional chunks,
 * `neverRespond` hold), `echo` (echoes the request body verbatim), `destroy` (resets the socket
 * without reading). Bodies are logged with exact byte counts and (where parsed) normalized JSON. */
async function startHarness(route, headers) {
  const keys = watchedKeys(headers);
  const state = { requests: 0, details: [] };
  const sockets = new Set();
  let requestSeenResolve;
  const requestSeen = new Promise(resolve => { requestSeenResolve = resolve; });
  const server = http.createServer((req, res) => {
    req.on('error', () => {});
    res.on('error', () => {});
    const chunks = [];
    req.on('data', chunk => chunks.push(Buffer.from(chunk)));
    req.on('end', () => { handleRequest(Buffer.concat(chunks)).catch(() => { try { res.destroy(); } catch { /* already gone */ } }); });
    async function handleRequest(body) {
      state.requests += 1;
      const entry = { method: req.method ?? '', path: req.url ?? '/', bodyBytes: body.length };
      if (route.kind === 'workflow' || route.kind === 'echo') {
        try { entry.bodyJson = normServerBody(JSON.parse(body.toString('utf8'))); } catch { entry.bodyJson = null; }
      }
      entry.headers = watchedHeaderObject(req.headers, keys);
      state.details.push(entry);
      requestSeenResolve();
      if (route.kind === 'destroy') { res.destroy(); return; }
      if (route.neverRespond) {
        await Promise.race([new Promise(resolve => res.once('close', resolve)), sleep(route.holdMs ?? 5000)]);
        try { res.destroy(); } catch { /* already gone */ }
        return;
      }
      let payload;
      if (route.kind === 'echo') payload = body.toString('utf8');
      else if (route.kind === 'workflow') payload = JSON.stringify(buildWorkflowReply(route, JSON.parse(body.toString('utf8'))));
      else payload = route.body ?? '';
      const responseHeaders = { ...(route.headers ?? {}) };
      if (route.declaredContentLength !== undefined) responseHeaders['content-length'] = String(route.declaredContentLength);
      res.writeHead(route.status ?? 200, responseHeaders);
      if (route.chunks !== undefined) {
        const parts = route.chunks.map(chunk => (typeof chunk === 'string' ? Buffer.from(chunk, 'utf8') : Buffer.from(chunk.hex, 'hex')));
        const delay = route.chunkDelayMs ?? 0;
        for (let index = 0; index < parts.length; index += 1) {
          res.write(parts[index]);
          if (delay > 0 && index + 1 < parts.length) await sleep(delay);
        }
      }
      res.end(payload);
    }
  });
  server.on('clientError', (_error, socket) => { try { socket.destroy(); } catch { /* already gone */ } });
  server.on('connection', socket => {
    sockets.add(socket);
    socket.on('close', () => sockets.delete(socket));
    socket.on('error', () => {});
    if (route.kind === 'destroy') socket.destroy();
  });
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  return {
    port,
    state,
    requestSeen,
    async close() {
      for (const socket of sockets) socket.destroy();
      await new Promise(resolve => server.close(() => resolve()));
    },
  };
}

const substitutePort = (url, port) => String(url).split('127.0.0.1:0').join(`127.0.0.1:${port}`);

// ---------------------------------------------------------------- runners

function buildEndpointOptions(spec, ctx) {
  if (spec.optionsNull === true) return null;
  const options = {};
  if (spec.identity !== 'absent') options.identity = spec.identity === null ? null : { ...spec.identity };
  if (spec.limits !== 'absent') options.limits = { ...spec.limits };
  if (spec.authorize !== 'absent') {
    if (spec.authorize === 'nonfn') options.authorize = 42;
    else {
      options.authorize = request => {
        ctx.doubles.counter.effect('authorize');
        ctx.doubles.log.log('authorize', {
          contract: request.contract ?? null,
          revision: request.revision ?? null,
          packagePin: request.packagePin ?? null,
          correlation: request.correlation ?? null,
          parentRun: request.parentRun ?? null,
          parentScope: request.parentScope ?? null,
          input: request.input === undefined ? null : request.input,
          keyCount: Object.keys(request).length,
        });
        if (spec.authorize === 'throw') throw Error('AUTHORIZE_EXPLODED');
        return spec.authorize;
      };
    }
  }
  if (spec.handle !== 'absent') {
    if (spec.handle === 'nonfn') options.handle = 'not-a-function';
    else {
      options.handle = async (input, root) => {
        ctx.doubles.counter.effect('handle');
        ctx.doubles.log.log('handle-input', { input: input === undefined ? null : input });
        ctx.doubles.log.log('handle-root', {
          runIdForm: uidForm(root.runId),
          scopeIdForm: uidForm(root.scopeId),
          runNeScope: root.runId !== root.scopeId,
          signalAborted: root.signal.aborted,
        });
        if (spec.handle === 'throw') throw Error('HANDLE_EXPLODED');
        if (spec.handle === 'child-invoke') return root.invokeOutcome(async () => subValue(spec.handleOutcome, {}));
        if (spec.handle === 'raw') return spec.handleRaw;
        return subValue(spec.handleOutcome, {});
      };
    }
  }
  return options;
}

async function runEndpointCase(api, args, ctx) {
  const s = args[0];
  const projection = {};
  let endpoint;
  try {
    const options = buildEndpointOptions(s, ctx);
    endpoint = new api.WorkflowEndpointElement(options);
    projection.constructed = true;
  } catch (error) {
    projection.constructed = false;
    projection.ctorError = errJson(error);
    return projection;
  }
  try {
    projection.reply = normReply(await endpoint.handle(s.raw));
  } catch (error) {
    projection.error = errJson(error);
  }
  return projection;
}

function makeCurrent(spec, ctx) {
  let index = 0;
  const values = spec.currentValues ?? [true];
  return () => {
    ctx.doubles.counter.effect('current');
    const value = index < values.length ? values[index] : values[values.length - 1];
    index += 1;
    return value;
  };
}

function makeVerify(spec, ctx) {
  return (value, reply) => {
    ctx.doubles.counter.effect('verify');
    ctx.doubles.log.log('verify', {
      value: value === undefined ? null : value,
      replyCorrelation: uidForm(reply.correlation),
      replyChildRun: uidForm(reply.childRun),
      outcomeStatus: reply.outcome && typeof reply.outcome === 'object' && typeof reply.outcome.status === 'string' ? reply.outcome.status : null,
    });
    if (spec.verify === 'throw') throw Error('VERIFY_EXPLODED');
    return spec.verify;
  };
}

function buildExternal(api, spec, ctx, transportOverride) {
  // identity=null must reach the constructor as null (spreading null would yield {}).
  const identity = spec.identity === null ? null : { ...spec.identity };
  if (spec.transport === 'absent') return new api.ExternalWorkflowElement(identity);
  if (spec.transport === 'nonfn') return new api.ExternalWorkflowElement(identity, 42);
  const rawTransport = transportOverride ?? (async (q, signal) => {
    ctx.doubles.counter.effect('transport');
    ctx.doubles.log.log('request', requestFacts(q, signal));
    if (spec.transport === 'reject') throw Error(spec.transportSpec.errorCode);
    if (spec.transport === 'reject-non-error') throw spec.transportSpec.errorCode;
    if ((spec.transportSpec?.delayMs ?? 0) > 0) await sleep(spec.transportSpec.delayMs);
    if (spec.transport === 'delay-reject') throw Error(spec.transportSpec.errorCode);
    return subValue(spec.transportSpec.reply, q);
  });
  return new api.ExternalWorkflowElement(identity, rawTransport);
}

async function invokeViaSession(api, spec, ctx, external) {
  const session = new api.StandardWorkflowSession({ ...spec.limits });
  const invokeInput = subValue(spec.input, {});
  const single = root => external.invoke(root, invokeInput, makeCurrent(spec, ctx), makeVerify(spec, ctx));
  const parallel = count => root => Promise.all(Array.from({ length: count }, () => external.invoke(root, invokeInput, makeCurrent(spec, ctx), makeVerify(spec, ctx))));
  const sequential = count => async root => {
    const outcomes = [];
    for (let index = 0; index < count; index += 1) outcomes.push(await external.invoke(root, invokeInput, makeCurrent(spec, ctx), makeVerify(spec, ctx)));
    return outcomes;
  };
  const action = spec.parallel ? parallel(spec.parallel) : spec.sequential ? sequential(spec.sequential) : single;
  const result = await session.run(action);
  const list = spec.parallel || spec.sequential ? result : [result];
  return list.map(normOutcome);
}

async function runInvokeCase(api, args, ctx) {
  const s = args[0];
  const projection = {};
  let external;
  try {
    external = buildExternal(api, s, ctx, undefined);
    projection.constructed = true;
  } catch (error) {
    projection.constructed = false;
    projection.ctorError = errJson(error);
    return projection;
  }
  projection.outcomes = await invokeViaSession(api, s, ctx, external);
  return projection;
}

async function runInvokeHttpCase(api, args, ctx) {
  const s = args[0];
  const harness = await startHarness(s.route, s.headers);
  try {
    const projection = {};
    let external;
    try {
      const element = new api.HttpElement({ ...s.httpLimits });
      const raw = api.httpWorkflowTransport(element, substitutePort(s.url, harness.port), s.headers === null ? null : s.headers);
      external = buildExternal(api, { ...s, transport: 'reply', transportSpec: { reply: {} } }, ctx, async (q, signal) => {
        ctx.doubles.counter.effect('transport');
        ctx.doubles.log.log('request', requestFacts(q, signal));
        return raw(q, signal);
      });
      projection.constructed = true;
    } catch (error) {
      projection.constructed = false;
      projection.ctorError = errJson(error);
      return projection;
    }
    projection.outcomes = await invokeViaSession(api, { ...s, limits: s.limits ?? LIMITS }, ctx, external);
    await Promise.race([harness.requestSeen, sleep(25)]);
    ctx.doubles.log.log('server', { requests: harness.state.requests, details: harness.state.details });
    return projection;
  } finally {
    try { await harness.close(); } catch { /* teardown must not replace the outcome */ }
  }
}

async function runTransportCase(api, args, ctx) {
  const s = args[0];
  const harness = await startHarness(s.route, typeof s.headers === 'object' ? s.headers : undefined);
  try {
    const projection = {};
    let transport;
    try {
      const element = new api.HttpElement({ ...s.httpLimits });
      const liveUrl = substitutePort(s.url, harness.port);
      transport = s.headers === 'absent'
        ? api.httpWorkflowTransport(element, liveUrl)
        : api.httpWorkflowTransport(element, liveUrl, s.headers);
      projection.constructed = true;
    } catch (error) {
      projection.constructed = false;
      projection.ctorError = errJson(error);
      return projection;
    }
    const q = { ...ID, correlation: 'corr-direct-1', parentRun: 'run-direct-1', parentScope: 'scope-direct-1', input: s.input === undefined ? null : s.input };
    let result;
    try {
      let signal;
      if (s.signal === 'preabort') {
        const controller = new globalThis.AbortController();
        controller.abort();
        signal = controller.signal;
      }
      const value = await transport(q, signal);
      result = { kind: 'return', value: value === undefined ? null : value };
    } catch (error) {
      result = { kind: 'throw', value: errJson(error) };
    }
    await Promise.race([harness.requestSeen, sleep(25)]);
    ctx.doubles.log.log('server', { requests: harness.state.requests, details: harness.state.details });
    projection.result = result;
    return projection;
  } finally {
    await harness.close();
  }
}

const RUNNERS = {
  endpoint: runEndpointCase,
  invoke: runInvokeCase,
  'invoke-http': runInvokeHttpCase,
  transport: runTransportCase,
};

const scenarioRun = (api, args, ctx) => RUNNERS[args[0].kind](api, args, ctx);

// ---------------------------------------------------------------- case builders

/** Endpoint request template; `$absent` patch values delete the key (a real missing field, as
 * opposed to a field set to `undefined` which snapshotJson rejects outright). */
const rawRequest = patch => {
  const out = { contract: ID.contract, revision: ID.revision, packagePin: PIN, correlation: 'corr-1', parentRun: 'parent-run-1', parentScope: 'parent-scope-1', input: { task: 'n01-endpoint' }, ...patch };
  for (const key of Object.keys(out)) if (out[key] === '$absent') delete out[key];
  return out;
};
const okOutcome = value => ({ status: 'COMPLETE', value });
const rejectOutcome = (code, message) => ({ status: 'REJECT', reason: { code, message } });
const sixOutcome = (status, code) => ({ status, reason: { code, message: code } });

const endpointCases = [];
const endpoint = (name, spec) => endpointCases.push({ case: `external-endpoint/${name}`, doubles: DOUBLES, input: [E({ kind: 'endpoint', identity: ID, limits: LIMITS, authorize: true, handle: 'outcome', handleOutcome: okOutcome({ sum: 42 }), ...spec })], run: scenarioRun });

// -- constructor configuration errors (standard-external-workflow.ts:50-51)
endpoint('ctor/options-null', { optionsNull: true });
endpoint('ctor/identity-null', { identity: null });
endpoint('ctor/identity-absent', { identity: 'absent' });
endpoint('ctor/authorize-absent', { authorize: 'absent' });
endpoint('ctor/authorize-non-function', { authorize: 'nonfn' });
endpoint('ctor/handle-absent', { handle: 'absent' });
endpoint('ctor/handle-non-function', { handle: 'nonfn' });
endpoint('ctor/contract-empty', { identity: { ...ID, contract: '' } });
endpoint('ctor/revision-too-long', { identity: { ...ID, revision: S1045 } });
endpoint('ctor/packagepin-uppercase', { identity: { ...ID, packagePin: PIN.toUpperCase() } });
endpoint('ctor/packagepin-short', { identity: { ...ID, packagePin: PIN.slice(1) } });

// -- request denial (standard-external-workflow.ts:54-57; authorize called only after all
//    structural checks pass, so denial cases must not record an `authorize` effect)
endpoint('deny/contract-mismatch', { raw: rawRequest({ contract: 'contracts.other' }) });
endpoint('deny/revision-mismatch', { raw: rawRequest({ revision: 'v9.9.9' }) });
endpoint('deny/packagepin-mismatch', { raw: rawRequest({ packagePin: '0'.repeat(64) }) });
endpoint('deny/correlation-missing', { raw: rawRequest({ correlation: '$absent' }) });
endpoint('deny/correlation-empty', { raw: rawRequest({ correlation: '' }) });
endpoint('deny/correlation-too-long', { raw: rawRequest({ correlation: S1045 }) });
endpoint('deny/parentrun-missing', { raw: rawRequest({ parentRun: '$absent' }) });
endpoint('deny/parentscope-empty', { raw: rawRequest({ parentScope: '' }) });
endpoint('deny/input-missing', { raw: rawRequest({ input: '$absent' }) });
endpoint('deny/authorize-false', { raw: rawRequest(), authorize: false });
endpoint('deny/authorize-zero', { raw: rawRequest(), authorize: 0 });

// -- accepted requests and reply building (standard-external-workflow.ts:57-64)
endpoint('allow/correlation-exact-1024', { raw: rawRequest({ correlation: S1044 }) });
endpoint('allow/authorize-truthy-one', { raw: rawRequest(), authorize: 1 });
endpoint('allow/extra-keys-tolerated', { raw: rawRequest({ extra: 'ignored', trace: 7 }) });
endpoint('allow/complete-value-object', { raw: rawRequest(), handleOutcome: okOutcome({ sum: 42, nested: { ok: true } }) });
endpoint('allow/complete-value-null', { raw: rawRequest(), handleOutcome: okOutcome(null) });
endpoint('allow/reject-echo', { raw: rawRequest(), handleOutcome: rejectOutcome('BIZ_REJECT', 'business said no') });
endpoint('allow/ask-echo', { raw: rawRequest(), handleOutcome: sixOutcome('ASK', 'BIZ_ASK') });
endpoint('allow/wait-echo', { raw: rawRequest(), handleOutcome: sixOutcome('WAIT', 'BIZ_WAIT') });
endpoint('allow/unknown-echo', { raw: rawRequest(), handleOutcome: sixOutcome('UNKNOWN', 'BIZ_UNKNOWN') });
endpoint('allow/failed-echo', { raw: rawRequest(), handleOutcome: sixOutcome('FAILED', 'BIZ_FAILED') });
endpoint('allow/handle-throw-failed', { raw: rawRequest(), handle: 'throw' });

// -- child session failures and invalid outcomes (standard-external-workflow.ts:59-63,
//    native-workflow-composition.ts run(): limit/budget refusals before the root is created leave
//    childRun empty -> WORKFLOW_CHILD_OUTCOME; handle throws surface as FAILED/EXECUTION_FAILED)
endpoint('child/outcome-raw-number', { raw: rawRequest(), handle: 'raw', handleRaw: 42 });
endpoint('child/outcome-raw-string', { raw: rawRequest(), handle: 'raw', handleRaw: 'nope' });
endpoint('child/outcome-null', { raw: rawRequest(), handle: 'raw', handleRaw: null });
endpoint('child/outcome-array', { raw: rawRequest(), handle: 'raw', handleRaw: [1, 2] });
endpoint('child/outcome-complete-no-value', { raw: rawRequest(), handleOutcome: { status: 'COMPLETE' } });
endpoint('child/outcome-complete-undefined-value', { raw: rawRequest(), handleOutcome: { status: 'COMPLETE', value: '$undefined' } });
endpoint('child/outcome-bogus-status', { raw: rawRequest(), handleOutcome: { status: 'DONE', reason: { code: 'X', message: 'x' } } });
endpoint('child/outcome-reject-no-reason', { raw: rawRequest(), handleOutcome: { status: 'REJECT' } });
endpoint('child/outcome-reject-empty-code', { raw: rawRequest(), handleOutcome: rejectOutcome('', 'empty') });
endpoint('child/outcome-reject-code-too-long', { raw: rawRequest(), handleOutcome: rejectOutcome(S1045, 'long') });
endpoint('child/outcome-reject-message-number', { raw: rawRequest(), handleOutcome: { status: 'REJECT', reason: { code: 'BIZ', message: 7 } } });
endpoint('child/limits-maxcalls-negative', { raw: rawRequest(), limits: { maxCalls: -1, maxSteps: 8, maxDepth: 4 } });
endpoint('child/limits-maxsteps-zero', { raw: rawRequest(), limits: { maxCalls: 4, maxSteps: 0, maxDepth: 4 } });
endpoint('child/limits-maxdepth-string', { raw: rawRequest(), limits: { maxCalls: 4, maxSteps: 8, maxDepth: 'four' } });
endpoint('child/maxcalls-zero-child-invoke', { raw: rawRequest(), limits: { maxCalls: 0, maxSteps: 8, maxDepth: 4 }, handle: 'child-invoke', handleOutcome: okOutcome({ via: 'child' }) });
endpoint('child/maxcalls-one-child-invoke', { raw: rawRequest(), limits: { maxCalls: 1, maxSteps: 8, maxDepth: 4 }, handle: 'child-invoke', handleOutcome: okOutcome({ via: 'child' }) });

// -- snapshot (MODEL_*) leaks from handle(raw) (model-json.ts snapshotJson, uncaught at :55)
endpoint('model/raw-undefined', { raw: undefined });
endpoint('model/raw-null', { raw: null });
endpoint('model/raw-number', { raw: 42 });
endpoint('model/raw-string', { raw: 'hello' });
endpoint('model/raw-array', { raw: [1, 2, 3] });
endpoint('model/raw-proto-key', { raw: withUnsafeKey(rawRequest(), '__proto__', { polluted: 1 }) });
endpoint('model/raw-constructor-key', { raw: withUnsafeKey(rawRequest(), 'constructor', 1) });
endpoint('model/raw-depth-33', { raw: rawRequest({ input: nested(32) }) });
endpoint('model/raw-ascii-over-65536', { raw: rawRequest({ input: ASCII_OVER }) });
endpoint('model/raw-cjk-byte-oversize', { raw: rawRequest({ input: CJK_OVER }) });

const transportCases = [];
const transport = (name, spec) => transportCases.push({ case: `external-transport/${name}`, doubles: DOUBLES, input: [E({ kind: 'transport', url: 'http://127.0.0.1:0/workflow', httpLimits: HTTP_LIMITS, route: { kind: 'workflow', childRun: 'child-run-1', childScope: 'child-scope-1', outcome: okOutcome({ echo: true }) }, input: { task: 'n01-transport' }, ...spec })], run: scenarioRun });

// -- HttpElement limit validation via httpWorkflowTransport construction (standard-http.ts:88-93)
transport('ctor/request-bytes-zero', { httpLimits: { ...HTTP_LIMITS, requestBytes: 0 } });
transport('ctor/response-bytes-bool', { httpLimits: { ...HTTP_LIMITS, responseBytes: false } });
transport('ctor/timeout-over-2p31', { httpLimits: { ...HTTP_LIMITS, timeoutMs: 2147483648 } });

// -- request construction as seen by the server (standard-workflow-http.ts:10)
transport('request/post-workflow-ok', {});
transport('request/body-bytes-utf8', { input: { 中文: '值', n: 1 } });
transport('request/content-type-override', { headers: { 'content-type': 'text/plain' } });
transport('request/custom-headers-forwarded', { headers: { authorization: 'Bearer local-test-not-a-secret', 'x-test-trace': 'n01-probe' } });
transport('request/headers-null', { headers: null });
transport('request/headers-absent', { headers: 'absent' });
transport('request/path-query', { url: 'http://127.0.0.1:0/workflow?x=1&y=%E4%B8%AD' });
transport('request/invalid-header-value', { headers: { 'x-test-trace': 'bad\nvalue' } });

// -- response reading (standard-workflow-http.ts:11-12, model-json.ts parseJson)
transport('response/status-200-object', {});
transport('response/status-200-null-body', { route: { kind: 'raw', body: 'null' } });
transport('response/status-200-array-body', { route: { kind: 'raw', body: '[1,2,3]' } });
transport('response/status-200-string-body', { route: { kind: 'raw', body: '"hello"' } });
transport('response/status-404', { route: { kind: 'raw', status: 404, body: 'nope' } });
transport('response/status-500', { route: { kind: 'raw', status: 500, body: 'boom' } });
transport('response/status-201', { route: { kind: 'raw', status: 201, body: 'created' } });
transport('response/status-202', { route: { kind: 'raw', status: 202, body: 'accepted' } });
transport('response/status-204', { route: { kind: 'raw', status: 204, body: '' } });
transport('response/status-302-no-follow', { route: { kind: 'raw', status: 302, headers: { location: '/elsewhere' }, body: '' } });
transport('response/invalid-json', { route: { kind: 'raw', body: 'not-json{' } });
transport('response/empty-body', { route: { kind: 'raw', body: '' } });
transport('response/trailing-garbage', { route: { kind: 'raw', body: '{"a":1} trailing' } });
transport('response/duplicate-key', { route: { kind: 'raw', body: '{"a":1,"a":2}' } });
transport('response/proto-key', { route: { kind: 'raw', body: '{"__proto__":{}}' } });
transport('response/parse-byte-limit', { route: { kind: 'raw', body: `{"pad":"${'p'.repeat(66000)}"}` } });
transport('response/http-byte-limit', { route: { kind: 'raw', body: 'x'.repeat(200) }, httpLimits: { ...HTTP_LIMITS, responseBytes: 64 } });
transport('response/declared-length-over-limit', { route: { kind: 'raw', body: 'short', declaredContentLength: 100000 }, httpLimits: { ...HTTP_LIMITS, responseBytes: 64 } });
transport('response/chunked-fragments', { route: { kind: 'raw', chunks: ['{"a":', '1}', ''], chunkDelayMs: 10 } });
transport('response/utf8-split', { route: { kind: 'raw', chunks: [{ hex: '7b2276223a22e4' }, { hex: 'b8ad227d' }] } });
transport('response/bad-utf8', { route: { kind: 'raw', chunks: [{ hex: '22c32822' }] } });
transport('response/echo-body', { route: { kind: 'echo' } });

// -- transport failures (standard-http.ts requestHttp/publicHttpError)
transport('failure/timeout-never-respond', { route: { kind: 'raw', neverRespond: true, holdMs: 5000 }, httpLimits: { ...HTTP_LIMITS, timeoutMs: 100 } });
transport('failure/timeout-mid-body', { route: { kind: 'raw', chunks: ['{"a":', '1}'], chunkDelayMs: 400 }, httpLimits: { ...HTTP_LIMITS, timeoutMs: 80 } });
transport('failure/connection-destroyed', { route: { kind: 'destroy' } });
transport('failure/pre-aborted-signal', { signal: 'preabort' });
transport('failure/invalid-url', { url: 'not a url' });
transport('failure/http-scheme-denied', { url: 'http://127.0.0.1:0/workflow', httpLimits: { ...HTTP_LIMITS, allowTrustedHttp: false } });
transport('failure/url-userinfo', { url: 'http://user@127.0.0.1:0/workflow' });
transport('failure/request-body-over-limit', { httpLimits: { ...HTTP_LIMITS, requestBytes: 64 } });

const runCases = [];
const run = (name, spec) => runCases.push({ case: `external-run/${name}`, doubles: DOUBLES, input: [E({ kind: 'invoke', identity: ID, limits: LIMITS, transport: 'reply', transportSpec: {}, input: { task: 'n01-run' }, currentValues: [true], verify: true, ...spec })], run: scenarioRun });
const httpRun = (name, spec) => runCases.push({ case: `external-run/${name}`, doubles: DOUBLES, input: [E({ kind: 'invoke-http', identity: ID, limits: LIMITS, url: 'http://127.0.0.1:0/workflow', httpLimits: HTTP_LIMITS, route: { kind: 'workflow', childRun: 'child-run-1', childScope: 'child-scope-1', outcome: okOutcome({ sum: 42 }) }, input: { task: 'n01-run-http' }, currentValues: [true], verify: true, ...spec })], run: scenarioRun });
const echoReply = patch => ({ contract: '$contract', revision: '$revision', packagePin: '$packagePin', correlation: '$correlation', parentRun: '$parentRun', parentScope: '$parentScope', childRun: 'child-run-1', childScope: 'child-scope-1', outcome: okOutcome({ sum: 42 }), ...patch });

// -- constructor configuration errors (standard-external-workflow.ts:74-75)
run('ctor/identity-null', { identity: null });
run('ctor/identity-contract-empty', { identity: { ...ID, contract: '' } });
run('ctor/identity-revision-missing', { identity: { contract: ID.contract, packagePin: PIN } });
run('ctor/identity-packagepin-uppercase', { identity: { ...ID, packagePin: PIN.toUpperCase() } });
run('ctor/transport-absent', { transport: 'absent' });
run('ctor/transport-non-function', { transport: 'nonfn' });

// -- end-to-end six states (standard-external-workflow.ts:81-88)
run('invoke/complete-value', { transportSpec: { reply: echoReply() } });
run('invoke/complete-value-verify-false', { transportSpec: { reply: echoReply() }, verify: false });
run('invoke/reject-echo', { transportSpec: { reply: echoReply({ outcome: rejectOutcome('BIZ_REJECT', 'business said no') }) } });
run('invoke/ask-echo', { transportSpec: { reply: echoReply({ outcome: sixOutcome('ASK', 'BIZ_ASK') }) } });
run('invoke/wait-echo', { transportSpec: { reply: echoReply({ outcome: sixOutcome('WAIT', 'BIZ_WAIT') }) } });
run('invoke/unknown-echo', { transportSpec: { reply: echoReply({ outcome: sixOutcome('UNKNOWN', 'BIZ_UNKNOWN') }) } });
run('invoke/failed-echo', { transportSpec: { reply: echoReply({ outcome: sixOutcome('FAILED', 'BIZ_FAILED') }) } });
run('invoke/value-roundtrip', { input: { zero: -0, text: '𝒜🚀中文', nested: { list: [1, true, null] } }, transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });

// -- reply validation -> UNKNOWN/WORKFLOW_REPLY_UNPROVEN (standard-external-workflow.ts:84)
run('reply/contract-mismatch', { transportSpec: { reply: echoReply({ contract: 'contracts.other' }) } });
run('reply/revision-mismatch', { transportSpec: { reply: echoReply({ revision: 'v9.9.9' }) } });
run('reply/packagepin-mismatch', { transportSpec: { reply: echoReply({ packagePin: '0'.repeat(64) }) } });
run('reply/correlation-mismatch', { transportSpec: { reply: echoReply({ correlation: 'corr-fixed-wrong' }) } });
run('reply/parentrun-mismatch', { transportSpec: { reply: echoReply({ parentRun: 'run-fixed-wrong' }) } });
run('reply/parentscope-mismatch', { transportSpec: { reply: echoReply({ parentScope: 'scope-fixed-wrong' }) } });
run('reply/childrun-empty', { transportSpec: { reply: echoReply({ childRun: '' }) } });
run('reply/childrun-too-long', { transportSpec: { reply: echoReply({ childRun: S1045 }) } });
run('reply/childrun-number', { transportSpec: { reply: echoReply({ childRun: 42 }) } });
run('reply/childscope-empty', { transportSpec: { reply: echoReply({ childScope: '' }) } });
run('reply/childrun-equals-parentrun', { transportSpec: { reply: echoReply({ childRun: '$parentRun' }) } });
run('reply/childscope-equals-parentscope', { transportSpec: { reply: echoReply({ childScope: '$parentScope' }) } });
run('reply/childrun-equals-parentscope-passes', { transportSpec: { reply: echoReply({ childRun: '$parentScope' }) } });
run('reply/outcome-missing', { transportSpec: { reply: { correlation: '$correlation', parentRun: '$parentRun', parentScope: '$parentScope', childRun: 'child-run-1', childScope: 'child-scope-1' } } });
run('reply/outcome-bogus-status', { transportSpec: { reply: echoReply({ outcome: { status: 'DONE', reason: { code: 'X', message: 'x' } } }) } });
run('reply/outcome-reject-no-reason', { transportSpec: { reply: echoReply({ outcome: { status: 'REJECT' } }) } });
run('reply/outcome-reject-empty-code', { transportSpec: { reply: echoReply({ outcome: rejectOutcome('', 'empty') }) } });
run('reply/outcome-complete-no-value', { transportSpec: { reply: echoReply({ outcome: { status: 'COMPLETE' } }) } });
run('reply/outcome-complete-undefined-value', { transportSpec: { reply: echoReply({ outcome: { status: 'COMPLETE', value: '$undefined' } }) } });
run('reply/not-object-string', { transportSpec: { reply: 'hello' } });
run('reply/not-object-array', { transportSpec: { reply: [1, 2] } });
run('reply/not-object-null', { transportSpec: { reply: null } });
run('reply/not-object-number', { transportSpec: { reply: 42 } });
run('reply/extra-undefined-field', { transportSpec: { reply: echoReply({ extra: '$undefined' }) } });
run('reply/cyclic-object', { transportSpec: { reply: '$cycle' } });

// -- staleness/freshness: UNKNOWN, never retried (standard-external-workflow.ts:81,85)
run('stale/current-false-initial', { currentValues: [false] });
run('stale/current-flips-after-reply', { currentValues: [true, false], transportSpec: { reply: echoReply() } });
run('stale/current-one-initial', { currentValues: [1] });
run('stale/delay-reply-then-stale', { currentValues: [true, false], transportSpec: { delayMs: 25, reply: echoReply() } });

// -- transport failures -> UNKNOWN/WORKFLOW_TRANSPORT_UNPROVEN, exactly one call (standard-external-workflow.ts:89)
run('transport/throw-http-unproven', { transport: 'reject', transportSpec: { errorCode: 'WORKFLOW_HTTP_UNPROVEN' } });
run('transport/throw-plain-code', { transport: 'reject', transportSpec: { errorCode: 'BOOM' } });
run('transport/throw-non-error', { transport: 'reject-non-error', transportSpec: { errorCode: 'just-a-string' } });
run('transport/delay-reject', { transport: 'delay-reject', transportSpec: { delayMs: 25, errorCode: 'WORKFLOW_HTTP_UNPROVEN' } });

// -- verify semantics (standard-external-workflow.ts:87)
run('verify/returns-one', { transportSpec: { reply: echoReply() }, verify: 1 });
run('verify/throws', { transportSpec: { reply: echoReply() }, verify: 'throw' });
run('verify/not-called-on-reject', { transportSpec: { reply: echoReply({ outcome: rejectOutcome('BIZ_REJECT', 'business said no') }) } });

// -- session budget interactions (native-workflow-composition.ts run/invokeOutcome reserve order)
run('budget/maxcalls-zero', { limits: { maxCalls: 0, maxSteps: 8, maxDepth: 4 }, transportSpec: { reply: echoReply() } });
run('budget/maxsteps-zero', { limits: { maxCalls: 4, maxSteps: 0, maxDepth: 4 } });
run('budget/parallel-two-maxcalls-one', { limits: { maxCalls: 1, maxSteps: 8, maxDepth: 4 }, parallel: 2, transportSpec: { reply: echoReply() } });
run('budget/parallel-two-ok', { parallel: 2, transportSpec: { reply: echoReply() } });
run('budget/sequential-two', { sequential: 2, transportSpec: { reply: echoReply() } });

// -- end to end over real loopback HTTP (transport-level codes surface as TRANSPORT_UNPROVEN;
//    exactly one HTTP request per invoke: no resend after failure)
httpRun('http/complete', {});
httpRun('http/reject', { route: { kind: 'workflow', childRun: 'child-run-1', childScope: 'child-scope-1', outcome: rejectOutcome('BIZ_REJECT', 'business said no') } });
httpRun('http/non-200', { route: { kind: 'raw', status: 500, body: 'boom' } });
httpRun('http/invalid-json', { route: { kind: 'raw', body: 'not-json{' } });
httpRun('http/response-lost', { route: { kind: 'raw', neverRespond: true, holdMs: 5000 }, httpLimits: { ...HTTP_LIMITS, timeoutMs: 100 } });
httpRun('http/connection-destroyed', { route: { kind: 'destroy' } });
httpRun('http/malformed-reply', { route: { kind: 'workflow', childRun: '', childScope: 'child-scope-1', outcome: okOutcome({ sum: 42 }) } });

const boundaryCases = [];
const boundaryRun = (name, spec) => boundaryCases.push({ case: `external-boundary/${name}`, doubles: DOUBLES, input: [E({ kind: 'invoke', identity: ID, limits: LIMITS, transport: 'reply', transportSpec: {}, input: { task: 'n01-boundary' }, currentValues: [true], verify: true, ...spec })], run: scenarioRun });
const boundaryEndpoint = (name, spec) => boundaryCases.push({ case: `external-boundary/${name}`, doubles: DOUBLES, input: [E({ kind: 'endpoint', identity: ID, limits: LIMITS, authorize: true, handle: 'outcome', handleOutcome: okOutcome({ sum: 42 }), raw: rawRequest(), ...spec })], run: scenarioRun });

// -- input value space (snapshot rules; transport must not be called when the snapshot rejects)
boundaryRun('input/null', { input: null, transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });
boundaryRun('input/empty-string', { input: '', transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });
boundaryRun('input/negative-zero', { input: -0, transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });
boundaryRun('input/undefined-property', { input: { hole: '$undefined' } });
boundaryRun('input/nan', { input: { value: NaN } });
boundaryRun('input/ascii-over-65536', { input: ASCII_OVER });
boundaryRun('input/cjk-byte-oversize', { input: CJK_OVER });
boundaryRun('input/lone-surrogate', { input: '𝒜\ud800', transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });
// 31 wrapper objects sit at input-snapshot depth <=32 but the $input echo re-nests them two levels
// deeper inside the reply snapshot, which exceeds the limit: legal input, unproven reply.
boundaryRun('input/nested-legal-input-fails-echo-reply', { input: nested(31), transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });
boundaryRun('input/nested-depth-32-ok', { input: nested(29), transportSpec: { reply: echoReply({ outcome: okOutcome('$input') }) } });

// -- identity and id-length boundaries (standard-external-workflow.ts:32-33)
boundaryRun('identity/contract-1024-ok', { identity: { ...ID, contract: S1044 }, transportSpec: { reply: echoReply() } });
boundaryRun('identity/contract-1025', { identity: { ...ID, contract: S1045 } });
boundaryRun('reply/childrun-1024-ok', { transportSpec: { reply: echoReply({ childRun: S1044 }) } });
boundaryRun('reply/childrun-1025', { transportSpec: { reply: echoReply({ childRun: S1045 }) } });
boundaryRun('outcome/reason-code-1024', { transportSpec: { reply: echoReply({ outcome: rejectOutcome(S1044, 'long but valid') }) } });
boundaryRun('outcome/reason-code-1025', { transportSpec: { reply: echoReply({ outcome: rejectOutcome(S1045, 'too long') }) } });
boundaryEndpoint('endpoint-outcome/reason-code-1025', { handleOutcome: rejectOutcome(S1045, 'too long') });

export const scenarios = [
  { name: 'external-endpoint', cases: endpointCases },
  { name: 'external-transport', cases: transportCases },
  { name: 'external-run', cases: runCases },
  { name: 'external-boundary', cases: boundaryCases },
];
