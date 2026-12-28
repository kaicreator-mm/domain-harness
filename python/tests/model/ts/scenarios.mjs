/** M01 (Issue #1969) TS reference scenarios for model-contract.ts / model.ts / model-wire.ts.
 *
 * Families (each a separate entry of `scenarios`):
 *   model-profile       captureProfile validation, endpoint normalization, freeze semantics
 *   model-wire-openai   prepare()/decode() for openai-chat (request bytes, response decode)
 *   model-wire-anthropic prepare()/decode() for anthropic-messages
 *   model-capabilities  feature gating and thinking control in the emitted wire
 *   model-limits        request/response byte, structure and output-token limit boundaries
 *   model-usage         usage settlement (openai vs anthropic field names, cache sum rule)
 *   model-plan          WeakMap identity semantics for proposals/planning leases
 *   model-run           end-to-end ModelElement.generate through StandardWorkflowSession and a
 *                       loopback HTTP double (127.0.0.1, OS-assigned port, port never recorded)
 *   model-endpoint-host WHATWG endpoint host parsing vs new URL (UTS46/ada, IPv4 radix, ACE)
 *   model-endpoint-path endpoint path normalization vs new URL (dot segments, encoding)
 *
 * Determinism: the runtime draws runId/scopeId/requestId from node:crypto randomUUID; the module
 * installs a deterministic source at import time (before the recorder imports the dist build) and
 * the family-level `fake-uuid` double hands out `m-uuid-<n>` per case (recorded on the ids channel;
 * the Python side patches uuid4 the same way). No real credentials are used: the fake value
 * `test-credential` is sent in the authorization/x-api-key header only; the recorder projects header
 * presence with the value replaced by `<redacted>` so no credential material reaches the records.
 */
import http from 'node:http';
import { setTimeout as sleep } from 'node:timers/promises';
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';
import { uuidHolder } from './uuid-source.mjs';

const RUN_ID = 'run-1';
const SCOPE_ID = 'scope-1';
const STAMP = 'stamp-1';
const BASE_LIMITS = { requestBytes: 4096, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 };
const OPENAI_FEATURES = { tools: true, jsonSchema: true, toolsWithJsonSchema: true };
const TOOL_SPEC = {
  name: 'quote', description: 'actual current quote',
  inputSchema: { type: 'object', properties: { offer: { type: 'string' } }, required: ['offer'], additionalProperties: false },
};
const MINIMAL_SCHEMA = { type: 'object', properties: {}, required: [], additionalProperties: false };
const EMOJI = String.fromCodePoint(0x1F680);
const STRICT_SCHEMA = { type: 'object', properties: { lead: { type: 'integer' } }, required: ['lead'], additionalProperties: false };
const RUN_DOUBLES = {
  ids: { name: 'fake-uuid', prefix: 'm' },
  log: { name: 'recording-log' },
  fx: { name: 'effect-counter' },
};
/** Family-level registry of NEW double factories (name-keyed). `fake-uuid` replaces the runtime's
 * randomUUID source with a per-case `m-uuid-<n>` sequence and records every id it hands out. */
const RUN_DOUBLE_FACTORIES = {
  'fake-uuid': (spec, ctx) => {
    let n = 0;
    const next = () => {
      const id = `${spec.prefix}-uuid-${++n}`;
      ctx.ids.push(id);
      return id;
    };
    uuidHolder.current = next;
    return { next };
  },
};

// ---------------------------------------------------------------- profile / request builders

const buildCredential = (spec, controller, fx) => {
  if (spec === null || spec === undefined || typeof spec === 'string') {
    const value = spec ?? 'test-credential';
    return () => { fx('credential'); return value; };
  }
  if (spec.kind === 'throw') return () => { fx('credential'); throw Error('credential unavailable'); };
  if (spec.kind === 'empty') return () => { fx('credential'); return ''; };
  if (spec.kind === 'newline') return () => { fx('credential'); return 'first\nsecond'; };
  if (spec.kind === 'long') return () => { fx('credential'); return 'x'.repeat(8193); };
  if (spec.kind === 'abort-after') return () => { fx('credential'); controller.abort(); return 'test-credential'; };
  const value = spec.value ?? 'test-credential';
  return () => { fx('credential'); return value; };
};

const buildModelProfile = (spec = {}, controller = null, fx = () => {}) => {
  const protocol = spec.protocol ?? 'openai-chat';
  const profile = {
    id: spec.id ?? protocol,
    protocol,
    endpoint: spec.endpoint ?? (protocol === 'openai-chat' ? 'http://127.0.0.1:0/v1/chat/completions' : 'http://127.0.0.1:0/v1/messages'),
    model: spec.model ?? 'fixture-model',
    limits: spec.limits ?? { ...BASE_LIMITS },
  };
  if (spec.omitCredential !== true) {
    profile.credential = spec.rawCredential !== undefined ? spec.rawCredential : buildCredential(spec.credential, controller, fx);
  }
  if (spec.omitFeatures !== true) {
    profile.features = spec.features ?? { ...OPENAI_FEATURES };
  }
  if (spec.thinking !== undefined) profile.thinking = spec.thinking;
  if (spec.tokenField !== undefined) profile.tokenField = spec.tokenField;
  if (spec.anthropicVersion !== undefined) profile.anthropicVersion = spec.anthropicVersion;
  if (spec.boundInputTokens !== undefined) profile.boundInputTokens = spec.boundInputTokens;
  return profile;
};

const buildRequest = (spec = {}) => ({
  system: spec.system ?? 'Use current authority',
  input: spec.input ?? [{ role: 'user', text: 'Compare offers' }],
  tools: spec.tools ?? [],
  output: spec.output ?? { kind: 'text' },
  maxOutputTokens: spec.maxOutputTokens ?? 32,
  requestKey: spec.requestKey ?? 'first',
  action: spec.action ?? 'initial',
  reason: spec.reason ?? 'actual domain request',
});

/** Rebuilds prefix = JSON.stringify({system, messages}) at the moment input[index] is processed,
 * from the SAME built request the runner hands to prepare (positive injection cases only; prepare
 * itself validates the result and rejects a wrong reconstruction as MODEL_FOREIGN_TURN). */
const prefixAt = (profileSpec, request, inject, index) => {
  const protocol = (profileSpec ?? {}).protocol ?? 'openai-chat';
  const system = typeof request.system === 'string' ? request.system : '';
  const messages = [];
  if (protocol === 'openai-chat' && system) messages.push({ role: 'system', content: system });
  const parts = request.input ?? [];
  for (let i = 0; i < index; i += 1) {
    const part = parts[i];
    if (part.role === 'user') messages.push({ role: 'user', content: part.text });
    else if (part.role === 'assistant') messages.push(inject[String(i)].wire);
    else if (part.role === 'tool-results') {
      if (protocol === 'openai-chat') {
        for (const r of part.results) messages.push({ role: 'tool', tool_call_id: r.callId, content: JSON.stringify({ value: r.value, error: r.error }) });
      } else {
        messages.push({ role: 'user', content: part.results.map(r => ({ type: 'tool_result', tool_use_id: r.callId, content: JSON.stringify(r.value), is_error: r.error })) });
      }
    }
  }
  return JSON.stringify({ system, messages });
};

const injectTurns = (api, spec, profile, request) => {
  const inject = spec.inject ?? {};
  for (const index of Object.keys(inject)) {
    const inj = inject[index];
    const part = request.input?.[Number(index)];
    if (!part || part.role !== 'assistant') throw Error(`BAD_INJECT ${index}`);
    // prepare() compares the accepted turn's profile BY IDENTITY with the profile it is called
    // with, so a positive replay must register the very same object; profileSwap cases register a
    // distinct object to pin the rejection.
    const registeredProfile = inj.profileSwap === true
      ? buildModelProfile({ ...(spec.profile ?? {}), id: 'other-profile' })
      : profile;
    api.turns.set(part.turn, {
      profile: registeredProfile,
      runId: inj.runId ?? spec.runId ?? RUN_ID,
      scopeId: inj.scopeId ?? spec.scopeId ?? SCOPE_ID,
      wire: inj.wire,
      turn: part.turn,
      stamp: inj.stamp ?? spec.stamp ?? STAMP,
      prefix: inj.prefix ?? prefixAt(spec.profile, request, inject, Number(index)),
    });
  }
};

// ---------------------------------------------------------------- wire-family runners

const runPrepare = (api, args) => {
  const [spec] = args;
  const profile = buildModelProfile(spec.profile);
  const request = buildRequest(spec.request);
  injectTurns(api, spec, profile, request);
  const prepared = api.prepare(profile, request, spec.runId ?? RUN_ID, spec.scopeId ?? SCOPE_ID, spec.stamp ?? STAMP);
  return {
    body: prepared.body,
    prefix: prepared.prefix,
    outputLimit: prepared.outputLimit,
    usedIds: [...prepared.usedIds].sort(),
    toolNames: [...prepared.tools.keys()],
    output: prepared.output,
  };
};

const runDecode = (api, args) => {
  const [spec] = args;
  const profile = buildModelProfile(spec.profile);
  const preparedSpec = spec.prepared ?? {};
  const preparedRequest = buildRequest(preparedSpec.request);
  injectTurns(api, preparedSpec, profile, preparedRequest);
  const prepared = api.prepare(profile, preparedRequest, preparedSpec.runId ?? RUN_ID, preparedSpec.scopeId ?? SCOPE_ID, preparedSpec.stamp ?? STAMP);
  const observed = spec.observed ?? { input: null, output: null, total: null, kind: 'unavailable' };
  const decoded = api.decode(profile, spec.data, prepared, spec.requestId ?? 'req-fixed-1', spec.attempt ?? 1, observed);
  const turn = decoded.turn;
  return {
    turn: {
      requestId: turn.requestId,
      attempt: turn.attempt,
      text: turn.text,
      json: turn.json === undefined ? null : turn.json,
      calls: turn.calls.map(c => ({ id: c.id, name: c.name, input: c.input })),
      usage: turn.usage,
    },
    wire: decoded.wire,
  };
};

const runUsage = (api, args) => {
  const [protocol, value] = args;
  const u = api.usage({ protocol }, value);
  return { input: u.input, output: u.output, total: u.total, kind: u.kind };
};

const runCount = (api, args) => args[0].map(v => {
  try {
    return { ok: true, value: api.count(v.value, v.max) };
  } catch (error) {
    return { ok: false, code: error.message };
  }
});

const runProfile = (api, args) => {
  const [spec] = args;
  const source = buildModelProfile(spec, null, () => {});
  const captured = api.captureProfile(source);
  return {
    id: captured.id,
    protocol: captured.protocol,
    model: captured.model,
    endpoint: captured.endpoint,
    thinking: captured.thinking === undefined ? null : captured.thinking,
    tokenField: captured.tokenField === undefined ? null : captured.tokenField,
    anthropicVersion: captured.anthropicVersion === undefined ? null : captured.anthropicVersion,
    features: { ...captured.features },
    limits: { ...captured.limits },
    frozenProfile: Object.isFrozen(captured),
    frozenFeatures: Object.isFrozen(captured.features),
    frozenLimits: Object.isFrozen(captured.limits),
    credentialKept: typeof captured.credential === 'function',
  };
};

// ---------------------------------------------------------------- model-plan family runner

const runPlan = (api, args) => {
  const [steps] = args;
  const rootA = {};
  const rootB = {};
  const out = {};
  let plan = undefined;
  let turn = undefined;
  for (const step of steps) {
    if (step.op === 'make-turn') {
      turn = { requestId: step.requestId, attempt: step.attempt, text: step.text, calls: [], usage: { input: null, output: null, total: null, kind: 'unavailable' }, ...(step.jsonValue === undefined ? {} : { json: step.jsonValue }) };
    } else if (step.op === 'begin') {
      try {
        const p = api.beginModelPlan(step.root === 'b' ? rootB : rootA);
        if (step.expect === 'return') plan = p;
        out[step.at] = { returned: step.expect === 'same' ? p === plan : true };
      } catch (error) { out[step.at] = { threw: error.message }; }
    } else if (step.op === 'end') {
      api.endModelPlan(step.root === 'b' ? rootB : rootA, step.which === 'plan' ? plan : {});
      out[step.at] = { cleared: api.modelPlan(step.root === 'b' ? rootB : rootA) === undefined };
    } else if (step.op === 'model-plan') {
      const p = api.modelPlan(step.root === 'b' ? rootB : rootA);
      out[step.at] = { present: p !== undefined, same: p === plan };
    } else if (step.op === 'register') {
      api.registerModelJson(turn, step.runId ?? 'run-1', step.scopeId ?? 'scope-1', step.plan === false ? undefined : plan);
    } else if (step.op === 'is-json') {
      const target = step.target === 'equal-copy' ? { ...step.jsonValue } : step.target === 'non-object' ? 5 : turn.json;
      out[step.at] = { is: api.isModelJson(target) };
    } else if (step.op === 'consume') {
      const planArg = step.planArg === 'other' ? {} : plan;
      out[step.at] = { consumed: api.consumeModelJson(step.target === 'non-object' ? 5 : turn.json, step.runId ?? 'run-1', step.scopeId ?? 'scope-1', planArg) };
    } else if (step.op === 'origin') {
      const origin = api.consumedModelOrigin(step.target === 'non-object' ? 5 : turn.json);
      out[step.at] = origin === undefined ? { origin: null } : { origin: { requestId: origin.requestId, attempt: origin.attempt } };
    }
  }
  return out;
};

// ---------------------------------------------------------------- loopback server double (model-run)

const substitutePort = (url, port) => (typeof url === 'string' ? url.split('127.0.0.1:0').join(`127.0.0.1:${port}`) : url);

const redactAuth = value => (value === undefined ? null : value.startsWith('Bearer ') ? 'Bearer <redacted>' : '<redacted>');

const startModelServer = (spec, state, fx) => new Promise(resolve => {
  const server = http.createServer((req, res) => {
    const chunks = [];
    req.on('data', c => chunks.push(c));
    req.on('error', () => {});
    res.on('error', () => {});
    req.on('end', () => {
      const body = Buffer.concat(chunks).toString('utf8');
      state.requests += 1;
      fx('http-request');
      state.details.push({
        method: req.method ?? '',
        path: req.url ?? '',
        contentType: req.headers['content-type'] ?? null,
        authorization: redactAuth(req.headers.authorization),
        xApiKey: req.headers['x-api-key'] === undefined ? null : '<redacted>',
        anthropicVersion: req.headers['anthropic-version'] ?? null,
        bodyBytes: Buffer.byteLength(body),
        body,
      });
      state.seen();
      respondModelRoute(spec, req, res, state).catch(() => { try { res.destroy(); } catch { /* closed */ } });
    });
  });
  server.on('clientError', (_err, sock) => { sock.destroy(); });
  server.listen(0, '127.0.0.1', () => resolve({
    port: server.address().port,
    close: () => new Promise(done => { server.closeAllConnections(); server.close(() => done()); }),
  }));
});

const respondModelRoute = async (spec, req, res, state) => {
  const route = spec.route ?? {};
  const use = (route.firstStatus !== undefined || route.firstBody !== undefined) && state.details.length === 1
    ? { status: route.firstStatus, headers: route.headers, body: route.firstBody ?? '' }
    : route;
  if (use.destroy) { res.destroy(); return; }
  if (use.holdMs !== undefined) { await Promise.race([sleep(use.holdMs), new Promise(done => res.once('close', done))]); try { res.destroy(); } catch { /* closed */ } return; }
  res.statusCode = use.status ?? 200;
  if (use.headers !== undefined) { for (const [k, v] of Object.entries(use.headers)) res.setHeader(k, v); } else { res.setHeader('content-type', 'application/json'); }
  res.end(use.body ?? '');
};

const projectOutcome = result => (result.status === 'COMPLETE'
  ? {
    status: 'COMPLETE',
    turn: {
      requestId: result.value.requestId,
      attempt: result.value.attempt,
      text: result.value.text,
      json: result.value.json === undefined ? null : result.value.json,
      calls: result.value.calls.map(c => ({ id: c.id, name: c.name, input: c.input })),
      usage: { ...result.value.usage },
    },
  }
  : { status: 'FAILED', code: result.reason.code, message: result.reason.message });

const SESSION_LIMITS = { maxCalls: 50, maxSteps: 50, maxDepth: 3 };

const runGenerate = async (api, args, ctx) => {
  const [spec] = args;
  const controller = new AbortController();
  const fx = ctx.doubles.fx.effect;
  const state = { requests: 0, details: [], seen: () => {} };
  let seenResolve;
  state.seen = () => seenResolve();
  const requestSeen = new Promise(resolve => { seenResolve = resolve; });
  const harness = await startModelServer(spec.server ?? {}, state, fx);
  try {
    const liveProfile = buildModelProfile(spec.profile, controller, fx);
    liveProfile.endpoint = substitutePort(liveProfile.endpoint, harness.port);
    const liveElement = new api.ModelElement(liveProfile);
    let epoch = spec.knowledgeEpoch ?? 1;
    const mutableRequest = spec.observeMutation === true ? buildRequest(spec.request) : null;
    const control = {
      current: () => true,
      knowledge: { current: () => ({ epoch, context: { scope: 'root', revisions: new Map() } }), equal: Object.is, maxItems: 0 },
      limits: { maxWork: 2000000, maxEvents: 200, maxActiveScopes: 8, maxActiveMs: 10000, maxSettlementMs: 1000, maxNoProgress: 5, model: { maxCalls: 6, maxRetries: 1, maxOutputTokens: 32 } },
      signal: controller.signal,
      observe: record => {
        ctx.doubles.log.log('obs', JSON.parse(JSON.stringify(record)));
        if (spec.observeMutation === true && record.kind === 'model' && record.action === 'selected') {
          mutableRequest.system = 'mutated';
          mutableRequest.maxOutputTokens = 64;
        }
      },
    };
    const session = new api.StandardWorkflowSession(SESSION_LIMITS, control);
    if (spec.preAbort === true) controller.abort();
    const results = [];
    const rawTurns = [];
    const outcome = await session.run(async root => {
      for (const step of spec.steps) {
        if (step.cancelMidFlight === true) {
          const pending = liveElement.generate(root, buildRequest(step.request));
          await Promise.race([requestSeen, sleep(2000)]);
          controller.abort();
          const cancelled = await pending;
          rawTurns.push(cancelled.status === 'COMPLETE' ? cancelled.value : null);
          results.push(projectOutcome(cancelled));
          continue;
        }
        const request = mutableRequest ?? buildRequest(step.request);
        if (step.continueFrom !== undefined) {
          // replace the FIRST_TURN placeholder with the accepted turn object from the earlier step
          // so prepare() sees the same object identity the runtime registered.
          request.input = request.input.map(part => (part.role === 'assistant' && part.turn?.requestId === 'FIRST_TURN' ? { role: 'assistant', turn: rawTurns[step.continueFrom] } : part));
        }
        const generated = await liveElement.generate(root, request);
        rawTurns.push(generated.status === 'COMPLETE' ? generated.value : null);
        results.push(projectOutcome(generated));
        if (step.bumpEpoch === true) epoch += 1;
      }
      return { status: 'COMPLETE', value: results };
    }, {
      goal: 'actual validated result',
      requiredKnowledge: [],
      terminalReads: 0,
      validate: spec.validateReject === true ? () => ({ status: 'FAILED', reason: { code: 'VALIDATE_REJECTED', message: 'probe reject' } }) : () => ({ status: 'COMPLETE', value: undefined }),
    });
    if (state.requests === 0) await sleep(25);
    ctx.doubles.log.log('server', { requests: state.requests, details: state.details });
    return {
      results,
      session: { status: outcome.status, reason: outcome.reason === undefined ? null : { code: outcome.reason.code, message: outcome.reason.message } },
      server: { requests: state.requests, details: state.details },
    };
  } finally {
    await harness.close();
  }
};

// ---------------------------------------------------------------- case builders

const addCase = (family, name, run, input, doubles) => {
  family.cases.push({ case: `${family.name}/${name}`, doubles: doubles ?? {}, input, run });
};

const wireInput = spec => [E(spec)];
const prepareCase = (family, name, spec) => addCase(family, name, runPrepare, wireInput(spec));
const decodeCase = (family, name, spec) => addCase(family, name, runDecode, wireInput(spec));

// ---------------------------------------------------------------- family: model-profile

const profileFamily = { name: 'model-profile', cases: [] };
const profileCase = (name, spec) => addCase(profileFamily, name, runProfile, wireInput(spec));

profileCase('ok-openai', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' });
profileCase('ok-anthropic', { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' });
profileCase('ok-thinking-disabled', { protocol: 'openai-chat', endpoint: 'https://127.0.0.1/v1/chat/completions', tokenField: 'max_tokens', thinking: 'disabled' });
profileCase('ok-boundary-limits', { protocol: 'openai-chat', endpoint: 'http://localhost:8080/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 1, responseBytes: 1048576, maxOutputTokens: 2147483647, timeoutMs: 1 } });
profileCase('href-host-lower-default-port', { protocol: 'openai-chat', endpoint: 'https://Example.com:443/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('href-dot-segments', { protocol: 'openai-chat', endpoint: 'https://example.com/v1/../v1/chat/completions', tokenField: 'max_tokens' });
profileCase('href-scheme-host-lowered-default-port', { protocol: 'openai-chat', endpoint: 'HTTP://LOCALHOST:80/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('href-nondefault-port-kept', { protocol: 'openai-chat', endpoint: 'https://example.com:8443/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('href-ipv6-loopback-http-ok', { protocol: 'openai-chat', endpoint: 'http://[::1]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-all-zero-compressed', { protocol: 'openai-chat', endpoint: 'http://[0:0:0:0:0:0:0:1]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-embedded-dotted-nonloopback', { protocol: 'openai-chat', endpoint: 'https://[::ffff:127.0.0.1]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-embedded-hex', { protocol: 'openai-chat', endpoint: 'https://[::ffff:7f00:1]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-embedded-dotted-zero', { protocol: 'openai-chat', endpoint: 'http://[::ffff:0.0.0.1]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-compress-internal', { protocol: 'openai-chat', endpoint: 'https://[1:0::0:0:0:0:1]/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-uppercase-hex', { protocol: 'openai-chat', endpoint: 'https://[FE80::1]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv6-zone-id-rejected', { protocol: 'openai-chat', endpoint: 'http://[::1%25eth0]:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-leading-zero-octal-loopback', { protocol: 'openai-chat', endpoint: 'http://127.000.000.001:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-octal-23-nonloopback', { protocol: 'openai-chat', endpoint: 'http://027.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-mixed-hex-decimal-loopback', { protocol: 'openai-chat', endpoint: 'http://0x7f.1:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-single-number-loopback', { protocol: 'openai-chat', endpoint: 'http://2130706433:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-last-piece-short-loopback', { protocol: 'openai-chat', endpoint: 'http://127.1:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-too-many-parts', { protocol: 'openai-chat', endpoint: 'http://1.2.3.4.5:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-parts-over-255', { protocol: 'openai-chat', endpoint: 'http://999.999.999.999:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-ipv4-single-number-too-large', { protocol: 'openai-chat', endpoint: 'http://0x7fffffffffffffff:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-uts46-oebb', { protocol: 'openai-chat', endpoint: 'https://ÖBB.at/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-uts46-mixed-case', { protocol: 'openai-chat', endpoint: 'https://Ünïcödé.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-uts46-cjk', { protocol: 'openai-chat', endpoint: 'https://白.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-host-percent-decoded', { protocol: 'openai-chat', endpoint: 'https://ex%41mple.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-host-percent-invalid-utf8', { protocol: 'openai-chat', endpoint: 'https://ex%FFmple.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-host-percent-forbidden-slash', { protocol: 'openai-chat', endpoint: 'https://ex%2Fmple.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-host-percent-forbidden-space', { protocol: 'openai-chat', endpoint: 'https://127.0.0.1%20:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-eszett-stra', { protocol: 'openai-chat', endpoint: 'https://straß.de/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-eszett-eszett', { protocol: 'openai-chat', endpoint: 'https://ßß.de/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-eszett-trailling-hyphen', { protocol: 'openai-chat', endpoint: 'https://straß-1.de/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-beta-eszett', { protocol: 'openai-chat', endpoint: 'https://βß.de/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-eszett-strasse', { protocol: 'openai-chat', endpoint: 'https://straße.de/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-idna-eszett-strasse-trailling-hyphen', { protocol: 'openai-chat', endpoint: 'https://straße-1.de/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-host-leading-hyphen-kept', { protocol: 'openai-chat', endpoint: 'https://-example.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-host-empty-labels-kept', { protocol: 'openai-chat', endpoint: 'https://ex..ample.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-no-path', { protocol: 'openai-chat', endpoint: 'https://example.com', tokenField: 'max_tokens' });
profileCase('endpoint-query', { protocol: 'openai-chat', endpoint: 'https://example.com/v1/chat/completions?v=1', tokenField: 'max_tokens' });
profileCase('endpoint-fragment', { protocol: 'openai-chat', endpoint: 'https://example.com/v1/chat/completions#frag', tokenField: 'max_tokens' });
profileCase('endpoint-userinfo', { protocol: 'openai-chat', endpoint: 'https://user@example.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-password-only', { protocol: 'openai-chat', endpoint: 'https://:pw@example.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-not-url', { protocol: 'openai-chat', endpoint: 'not a url', tokenField: 'max_tokens' });
profileCase('endpoint-ftp-scheme', { protocol: 'openai-chat', endpoint: 'ftp://example.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('endpoint-external-http', { protocol: 'openai-chat', endpoint: 'http://example.com/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('cred-missing', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', omitCredential: true });
profileCase('cred-not-function', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', rawCredential: 'test-credential' });
profileCase('bound-input-tokens', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', boundInputTokens: 5 });
profileCase('id-blank', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', id: ' ' });
profileCase('id-too-long', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', id: 'a'.repeat(129) });
profileCase('model-blank', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', model: '' });
profileCase('thinking-enabled', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', thinking: 'enabled' });
profileCase('openai-wrong-path', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/messages', tokenField: 'max_tokens' });
profileCase('openai-bad-token-field', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_output_tokens' });
profileCase('openai-token-field-missing', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions' });
profileCase('openai-with-anthropic-version', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', anthropicVersion: '2023-06-01' });
profileCase('anthropic-wrong-path', { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/chat/completions', anthropicVersion: '2023-06-01' });
profileCase('anthropic-version-bad-shape', { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: 'June-2023' });
profileCase('anthropic-version-missing', { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages' });
profileCase('anthropic-with-token-field', { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01', tokenField: 'max_tokens' });
profileCase('unknown-protocol', { protocol: 'responses', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens' });
profileCase('features-toolswithjson-without-tools', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', features: { tools: false, jsonSchema: true, toolsWithJsonSchema: true } });
profileCase('features-toolswithjson-without-jsonschema', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', features: { tools: true, jsonSchema: false, toolsWithJsonSchema: true } });
profileCase('features-non-boolean', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', features: { tools: 1, jsonSchema: true, toolsWithJsonSchema: true } });
profileCase('features-missing', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', omitFeatures: true });
profileCase('limits-request-bytes-zero', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 0, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } });
profileCase('limits-request-bytes-over-max', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 1048577, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } });
profileCase('limits-request-bytes-float', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 1.5, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } });
profileCase('limits-max-output-tokens-over-2p31', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 4096, responseBytes: 4096, maxOutputTokens: 2147483648, timeoutMs: 1000 } });
profileCase('limits-timeout-zero', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 4096, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 0 } });
profileCase('limits-response-bytes-missing', { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_tokens', limits: { requestBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } });

// ---------------------------------------------------------------- family: model-wire-openai

const openaiFamily = { name: 'model-wire-openai', cases: [] };

prepareCase(openaiFamily, 'text-baseline', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {},
});
prepareCase(openaiFamily, 'empty-system', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { system: '' },
});
prepareCase(openaiFamily, 'tool-declared', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [TOOL_SPEC] },
});
prepareCase(openaiFamily, 'tool-schema-key-order-kept', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: 'rank', description: 'd', inputSchema: { additionalProperties: false, required: ['offer'], properties: { offer: { type: 'string' } }, type: 'object' } }] },
});
prepareCase(openaiFamily, 'json-nonstrict', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json', strict: false } },
});
prepareCase(openaiFamily, 'json-strict', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(openaiFamily, 'assistant-replay-text', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'user', text: 'Compare offers' }, { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: 2, kind: 'observed' } } }] },
  inject: { 1: { wire: { role: 'assistant', content: 'partial' } } },
});
prepareCase(openaiFamily, 'assistant-replay-tool-calls', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: { cost: 30 }, error: false }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] } } },
});
prepareCase(openaiFamily, 'tool-result-error-flag-true', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: 'boom', error: true }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] } } },
});
prepareCase(openaiFamily, 'continue-without-assistant', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next' },
});
prepareCase(openaiFamily, 'empty-input', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { input: [] },
});
prepareCase(openaiFamily, 'user-after-pending-calls', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'user', text: 'again' },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] } } },
});
prepareCase(openaiFamily, 'tool-results-count-mismatch', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }, { id: 'call-B', name: 'quote', input: { offer: 'B' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: 1, error: false }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }, { id: 'call-B', type: 'function', function: { name: 'quote', arguments: '{"offer":"B"}' } }] } } },
});
prepareCase(openaiFamily, 'tool-results-callid-mismatch', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-X', value: 1, error: false }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] } } },
});
prepareCase(openaiFamily, 'tool-results-error-non-boolean', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: 1, error: 1 }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] } } },
});
prepareCase(openaiFamily, 'duplicate-call-id-in-turn', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }, { id: 'call-A', name: 'quote', input: { offer: 'B' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: 1, error: false }, { callId: 'call-A', value: 2, error: false }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }, { id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"B"}' } }] } } },
});
prepareCase(openaiFamily, 'turn-call-schema-violation', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 5 } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: 1, error: false }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":5}' } }] } } },
});
prepareCase(openaiFamily, 'foreign-turn-unregistered', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'x', attempt: 1, text: 'fake', calls: [], usage: { input: null, output: null, total: null, kind: 'unavailable' } } }] },
});
prepareCase(openaiFamily, 'foreign-turn-wrong-stamp', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: 2, kind: 'observed' } } }] },
  inject: { 0: { wire: { role: 'assistant', content: 'partial' }, stamp: 'other-stamp' } },
});
prepareCase(openaiFamily, 'foreign-turn-wrong-prefix', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: 2, kind: 'observed' } } }] },
  inject: { 0: { wire: { role: 'assistant', content: 'partial' }, prefix: '{}' } },
});
prepareCase(openaiFamily, 'foreign-turn-wrong-run-id', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: 2, kind: 'observed' } } }] },
  inject: { 0: { wire: { role: 'assistant', content: 'partial' }, runId: 'run-other' } },
});
prepareCase(openaiFamily, 'foreign-turn-wrong-profile', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: 2, kind: 'observed' } } }] },
  inject: { 0: { wire: { role: 'assistant', content: 'partial' }, profileSwap: true } },
});
prepareCase(openaiFamily, 'unknown-part-role', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { input: [{ role: 'system', text: 'nope' }] },
});
prepareCase(openaiFamily, 'output-kind-missing', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: {} },
});
prepareCase(openaiFamily, 'output-strict-non-boolean', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json' } },
});
prepareCase(openaiFamily, 'user-empty-text', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { input: [{ role: 'user', text: '' }], system: '' },
});
prepareCase(openaiFamily, 'user-text-non-string', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { input: [{ role: 'user', text: 5 }] },
});
prepareCase(openaiFamily, 'tool-name-bom-only', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: '﻿', description: 'd', inputSchema: MINIMAL_SCHEMA }] },
});
prepareCase(openaiFamily, 'tool-name-nel-only', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: '', description: 'd', inputSchema: MINIMAL_SCHEMA }] },
});
prepareCase(openaiFamily, 'tool-name-fileseparator-only', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: '', description: 'd', inputSchema: MINIMAL_SCHEMA }] },
});
prepareCase(openaiFamily, 'tool-name-emoji-utf16-bytes-over-limit', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: EMOJI.repeat(17), description: 'd', inputSchema: MINIMAL_SCHEMA }] },
});
prepareCase(openaiFamily, 'tool-name-blank', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: ' ', description: 'd', inputSchema: { type: 'object', properties: {}, required: [], additionalProperties: false } }] },
});
prepareCase(openaiFamily, 'tool-name-bad-chars', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: 'quote$', description: 'd', inputSchema: { type: 'object', properties: {}, required: [], additionalProperties: false } }] },
});
prepareCase(openaiFamily, 'tool-duplicate-name', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [TOOL_SPEC, { ...TOOL_SPEC, description: 'second' }] },
});
prepareCase(openaiFamily, 'tool-input-schema-missing', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [{ name: 'quote', description: 'd' }] },
});
prepareCase(openaiFamily, 'max-output-tokens-zero', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { maxOutputTokens: 0 },
});
prepareCase(openaiFamily, 'max-output-tokens-over-profile', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { maxOutputTokens: 33 },
});
prepareCase(openaiFamily, 'max-output-tokens-float', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { maxOutputTokens: 1.5 },
});
prepareCase(openaiFamily, 'tools-over-256', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: Array.from({ length: 257 }, (_, i) => ({ name: `t${i}`, description: 'd', inputSchema: { type: 'object', properties: {}, required: [], additionalProperties: false } })) },
});
prepareCase(openaiFamily, 'input-over-256', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { input: Array.from({ length: 257 }, () => ({ role: 'user', text: 'x' })) },
});

decodeCase(openaiFamily, 'text-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  observed: { input: 10, output: 2, total: 12, kind: 'observed' },
  data: { choices: [{ message: { role: 'assistant', content: 'hello' }, finish_reason: 'stop' }], usage: { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 } },
});
decodeCase(openaiFamily, 'content-null-no-calls', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: null }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'content-omitted-no-calls', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'empty-text-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: '' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'tool-call-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'tool-call-with-index-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ index: 0, id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'tool-call-wrong-index', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ index: 1, id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'tool-call-string-index', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ index: '0', id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'tool-call-opaque-field', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', extra: 'x', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'tool-call-bad-type', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'tool', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'tool-call-function-extra-key', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}', note: 'x' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'duplicate-call-ids', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }, { id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"B"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-id-reused-from-request', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: {
    request: {
      action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
      input: [
        { role: 'user', text: 'Compare offers' },
        { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 9, output: 3, total: 12, kind: 'observed' } } },
        { role: 'tool-results', results: [{ callId: 'call-A', value: 1, error: false }] },
      ],
    },
    inject: { 1: { wire: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] } } },
  },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"B"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-id-bom-only', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: '﻿', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-blank-id', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: ' ', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-non-string-id', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 7, type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-arguments-invalid-json', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{offer}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-arguments-schema-violation', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":5}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'call-unknown-tool-name', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'other', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'finish-length-truncated', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: 'partial' }, finish_reason: 'length' }] },
});
decodeCase(openaiFamily, 'finish-stop-with-calls', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'refusal-nonempty', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: null, refusal: 'no' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'role-not-assistant', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'user', content: 'hello' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'unknown-message-key', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: 'hello', temperature: 1 }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'reasoning-content-nonempty', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: 'hello', reasoning_content: 'thought' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'choices-empty', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [] },
});
decodeCase(openaiFamily, 'choices-not-one', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: 'a' }, finish_reason: 'stop' }, { message: { role: 'assistant', content: 'b' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'json-nonstrict-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { output: { kind: 'json', strict: false } } },
  data: { choices: [{ message: { role: 'assistant', content: '{"lead":2}' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'json-strict-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } } },
  data: { choices: [{ message: { role: 'assistant', content: '{"lead":2}' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'json-strict-schema-violation', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } } },
  data: { choices: [{ message: { role: 'assistant', content: '{"lead":"bad"}' }, finish_reason: 'stop' }] },
});
decodeCase(openaiFamily, 'json-with-tool-calls-skips-json-parse', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { tools: [TOOL_SPEC], output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(openaiFamily, 'json-nonstrict-invalid-json-content', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  prepared: { request: { output: { kind: 'json', strict: false } } },
  data: { choices: [{ message: { role: 'assistant', content: 'not-json' }, finish_reason: 'stop' }] },
});

// ---------------------------------------------------------------- family: model-wire-anthropic

const anthropicFamily = { name: 'model-wire-anthropic', cases: [] };

prepareCase(anthropicFamily, 'text-baseline', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: {},
});
prepareCase(anthropicFamily, 'empty-system', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { system: '' },
});
prepareCase(anthropicFamily, 'tool-declared', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { tools: [TOOL_SPEC] },
});
prepareCase(anthropicFamily, 'json-strict', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(anthropicFamily, 'json-nonstrict-no-format', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { output: { kind: 'json', strict: false } },
});
prepareCase(anthropicFamily, 'thinking-disabled', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01', thinking: 'disabled' },
  request: {},
});
prepareCase(anthropicFamily, 'assistant-replay-tool-results', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'Check', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 80, output: 12, total: null, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: { cost: 24 }, error: true }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: [{ type: 'text', text: 'Check' }, { type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }] } } },
});
prepareCase(anthropicFamily, 'continue-without-assistant', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { action: 'continue', requestKey: 'next' },
});
prepareCase(anthropicFamily, 'user-after-pending-calls', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 80, output: 12, total: null, kind: 'observed' } } },
      { role: 'user', text: 'again' },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: [{ type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }] } } },
});
prepareCase(anthropicFamily, 'tool-results-count-mismatch', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: {
    action: 'continue', requestKey: 'next', tools: [TOOL_SPEC],
    input: [
      { role: 'user', text: 'Compare offers' },
      { role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }, { id: 'call-B', name: 'quote', input: { offer: 'B' } }], usage: { input: 80, output: 12, total: null, kind: 'observed' } } },
      { role: 'tool-results', results: [{ callId: 'call-A', value: 1, error: false }] },
    ],
  },
  inject: { 1: { wire: { role: 'assistant', content: [{ type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }, { type: 'tool_use', id: 'call-B', name: 'quote', input: { offer: 'B' } }] } } },
});
prepareCase(anthropicFamily, 'foreign-turn-wrong-prefix', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: null, kind: 'observed' } } }] },
  inject: { 0: { wire: { role: 'assistant', content: [{ type: 'text', text: 'partial' }] }, prefix: '{}' } },
});
prepareCase(anthropicFamily, 'foreign-turn-wrong-stamp', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'req-1', attempt: 1, text: 'partial', calls: [], usage: { input: 1, output: 1, total: null, kind: 'observed' } } }] },
  inject: { 0: { wire: { role: 'assistant', content: [{ type: 'text', text: 'partial' }] }, stamp: 'other-stamp' } },
});
prepareCase(anthropicFamily, 'unknown-part-role', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { input: [{ role: 'tool', text: 'nope' }] },
});
prepareCase(anthropicFamily, 'max-output-tokens-over-profile', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { maxOutputTokens: 33 },
});
prepareCase(anthropicFamily, 'tool-duplicate-name', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { tools: [TOOL_SPEC, { ...TOOL_SPEC, description: 'second' }] },
});

decodeCase(anthropicFamily, 'text-ok', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: {} },
  observed: { input: 95, output: 4, total: 99, kind: 'observed' },
  data: { content: [{ type: 'text', text: '{"lead":2}' }], stop_reason: 'end_turn', usage: { output_tokens: 4 } },
});
decodeCase(anthropicFamily, 'text-block-extra-key', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: {} },
  data: { content: [{ type: 'text', text: 'hello', meta: 'x' }], stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'tool-use-ok', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'text', text: 'Check' }, { type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'tool-use-extra-key', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' }, meta: 'x' }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'tool-use-input-null', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'tool_use', id: 'call-A', name: 'quote', input: null }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'unknown-block-type', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: {} },
  data: { content: [{ type: 'thinking', text: 'hmm' }], stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'empty-blocks-no-calls', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: {} },
  data: { content: [], stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'content-omitted', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: {} },
  data: { stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'stop-end-turn-with-calls', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }], stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'stop-tool-use-without-calls', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: {} },
  data: { content: [{ type: 'text', text: 'hi' }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'call-blank-id', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'tool_use', id: ' ', name: 'quote', input: { offer: 'A' } }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'call-unknown-name', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'tool_use', id: 'call-A', name: 'other', input: { offer: 'A' } }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'duplicate-call-ids', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { content: [{ type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }, { type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'B' } }], stop_reason: 'tool_use' },
});
decodeCase(anthropicFamily, 'json-strict-ok', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } } },
  data: { content: [{ type: 'text', text: '{"lead":2}' }], stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'json-strict-schema-violation', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } } },
  data: { content: [{ type: 'text', text: '{"lead":"bad"}' }], stop_reason: 'end_turn' },
});
decodeCase(anthropicFamily, 'json-nonstrict-ok', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  prepared: { request: { output: { kind: 'json', strict: false } } },
  data: { content: [{ type: 'text', text: '{"lead":2}' }], stop_reason: 'end_turn' },
});

// ---------------------------------------------------------------- family: model-capabilities

const capsFamily = { name: 'model-capabilities', cases: [] };

prepareCase(capsFamily, 'tools-declared-unsupported-openai', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', features: { tools: false, jsonSchema: true, toolsWithJsonSchema: true } },
  request: { tools: [TOOL_SPEC] },
});
prepareCase(capsFamily, 'tools-declared-unsupported-anthropic', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01', features: { tools: false, jsonSchema: true, toolsWithJsonSchema: true } },
  request: { tools: [TOOL_SPEC] },
});
prepareCase(capsFamily, 'strict-json-jsonschema-unsupported', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', features: { tools: true, jsonSchema: false, toolsWithJsonSchema: true } },
  request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(capsFamily, 'strict-json-with-tools-toolswithjson-unsupported', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', features: { tools: true, jsonSchema: true, toolsWithJsonSchema: false } },
  request: { tools: [TOOL_SPEC], output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(capsFamily, 'strict-json-with-tools-supported', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: [TOOL_SPEC], output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(capsFamily, 'strict-json-without-tools-toolswithjson-unused', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(capsFamily, 'strict-anthropic-output-config', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01' },
  request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } },
});
prepareCase(capsFamily, 'thinking-disabled-wire-openai', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', thinking: 'disabled' },
  request: {},
});
prepareCase(capsFamily, 'thinking-absent-wire-openai', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {},
});
prepareCase(capsFamily, 'schema-root-not-object', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json', strict: true, schema: { type: 'integer' } } },
});
prepareCase(capsFamily, 'schema-strict-required-not-covering-properties', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json', strict: true, schema: { type: 'object', properties: { lead: { type: 'integer' }, lag: { type: 'integer' } }, required: ['lead'], additionalProperties: false } } },
});
prepareCase(capsFamily, 'schema-unknown-key', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { output: { kind: 'json', strict: true, schema: { type: 'object', properties: { lead: { type: 'integer' } }, required: ['lead'], additionalProperties: false, $ref: '#' } } },
});

// ---------------------------------------------------------------- family: model-limits

const limitsFamily = { name: 'model-limits', cases: [] };
addCase(limitsFamily, 'count-boundaries', runCount, [E([
  { value: 0 }, { value: 1 }, { value: -1 }, { value: 1.5 }, { value: 2147483647 },
  { value: 2147483648 }, { value: true }, { value: '1' }, { value: 2 ** 53 },
  { value: 1048576, max: 1048576 }, { value: 1048577, max: 1048576 }, { value: 2 ** 53 - 1, max: Number.MAX_SAFE_INTEGER },
])]);

prepareCase(limitsFamily, 'request-bytes-tool-descriptor-over', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 120, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } },
  request: { tools: [TOOL_SPEC], system: '' },
});
prepareCase(limitsFamily, 'request-bytes-message-over', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 100, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } },
  request: { system: '', input: [{ role: 'user', text: 'x'.repeat(120) }] },
});
prepareCase(limitsFamily, 'request-bytes-system-anthropic-over', {
  profile: { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:9/v1/messages', anthropicVersion: '2023-06-01', limits: { requestBytes: 20, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } },
  request: { system: 'a'.repeat(19) },
});
prepareCase(limitsFamily, 'request-bytes-format-over', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 150, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } },
  request: { system: '', output: { kind: 'json', strict: true, schema: { type: 'object', properties: { lead: { type: 'integer' }, lag: { type: 'integer' }, mid: { type: 'string' } }, required: ['lead', 'lag', 'mid'], additionalProperties: false } } },
});
prepareCase(limitsFamily, 'request-bytes-wire-final-over', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 140, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } },
  request: { system: '', input: [{ role: 'user', text: 'x'.repeat(120) }] },
});
prepareCase(limitsFamily, 'structure-256-tools-ok', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 65536, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } },
  request: { system: '', tools: Array.from({ length: 256 }, (_, i) => ({ name: `t${i}`, description: 'd', inputSchema: { type: 'object', properties: {}, required: [], additionalProperties: false } })) },
});
prepareCase(limitsFamily, 'structure-257-tools', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { tools: Array.from({ length: 257 }, (_, i) => ({ name: `t${i}`, description: 'd', inputSchema: { type: 'object', properties: {}, required: [], additionalProperties: false } })) },
});
prepareCase(limitsFamily, 'structure-257-input-parts', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: { input: Array.from({ length: 257 }, () => ({ role: 'user', text: 'x' })) },
});
prepareCase(limitsFamily, 'schema-depth-over', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens' },
  request: {
    system: '',
    output: {
      kind: 'json', strict: true,
      schema: (() => {
        let node = { type: 'object', properties: { leaf: { type: 'integer' } }, required: ['leaf'], additionalProperties: false };
        for (let i = 0; i < 34; i += 1) node = { type: 'object', properties: { a: node }, required: ['a'], additionalProperties: false };
        return node;
      })(),
    },
  },
});
decodeCase(limitsFamily, 'arguments-over-response-bytes', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 4096, responseBytes: 16, maxOutputTokens: 32, timeoutMs: 1000 } },
  prepared: { request: { tools: [TOOL_SPEC] } },
  data: { choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"ABCDEFGH"}' } }] }, finish_reason: 'tool_calls' }] },
});
decodeCase(limitsFamily, 'content-ascii-length-over-response-bytes', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 4096, responseBytes: 16, maxOutputTokens: 32, timeoutMs: 1000 } },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: 'a'.repeat(20) }, finish_reason: 'stop' }] },
});
decodeCase(limitsFamily, 'content-cjk-bytes-over-response-bytes', {
  profile: { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:9/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 4096, responseBytes: 16, maxOutputTokens: 32, timeoutMs: 1000 } },
  prepared: { request: {} },
  data: { choices: [{ message: { role: 'assistant', content: '中文中文中文中' }, finish_reason: 'stop' }] },
});

// ---------------------------------------------------------------- family: model-usage

const usageFamily = { name: 'model-usage', cases: [] };
const usageCase = (name, protocol, value) => addCase(usageFamily, name, runUsage, [E(protocol), E(value)]);

usageCase('openai-full', 'openai-chat', { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 });
usageCase('openai-empty-object', 'openai-chat', {});
usageCase('openai-undefined', 'openai-chat', undefined);
usageCase('openai-null', 'openai-chat', null);
usageCase('openai-input-only', 'openai-chat', { prompt_tokens: 7 });
usageCase('openai-total-only', 'openai-chat', { total_tokens: 12 });
usageCase('openai-total-mismatch', 'openai-chat', { prompt_tokens: 10, completion_tokens: 2, total_tokens: 11 });
usageCase('openai-total-below-input', 'openai-chat', { prompt_tokens: 10, completion_tokens: 2, total_tokens: 5 });
usageCase('openai-total-below-output', 'openai-chat', { prompt_tokens: 10, completion_tokens: 20, total_tokens: 5 });
usageCase('openai-total-missing-summed', 'openai-chat', { prompt_tokens: 10, completion_tokens: 2 });
usageCase('openai-float-token', 'openai-chat', { prompt_tokens: 1.5 });
usageCase('openai-over-safe-integer', 'openai-chat', { prompt_tokens: 2 ** 53 });
usageCase('openai-string-token', 'openai-chat', { prompt_tokens: '10' });
usageCase('anthropic-full-cache', 'anthropic-messages', { input_tokens: 80, output_tokens: 12, cache_creation_input_tokens: 10, cache_read_input_tokens: 5 });
usageCase('anthropic-partial-cache', 'anthropic-messages', { input_tokens: 80, output_tokens: 12, cache_creation_input_tokens: 10 });
usageCase('anthropic-no-cache-fields', 'anthropic-messages', { input_tokens: 80, output_tokens: 12 });
usageCase('anthropic-total-field-ignored', 'anthropic-messages', { input_tokens: 80, output_tokens: 12, cache_creation_input_tokens: 10, cache_read_input_tokens: 5, total_tokens: 1 });

// ---------------------------------------------------------------- family: model-plan

const planFamily = { name: 'model-plan', cases: [] };
const planCase = (name, steps) => addCase(planFamily, name, runPlan, [E(steps)]);

planCase('register-and-is', [
  { op: 'make-turn', requestId: 'req-1', attempt: 2, text: 't', jsonValue: { lead: 2 } },
  { op: 'register', at: 'register' },
  { op: 'is-json', at: 'same-object' },
  { op: 'is-json', target: 'equal-copy', jsonValue: { lead: 2 }, at: 'equal-copy' },
  { op: 'is-json', target: 'non-object', at: 'non-object' },
]);
planCase('consume-and-origin', [
  { op: 'make-turn', requestId: 'req-9', attempt: 4, text: 't', jsonValue: { ok: true } },
  { op: 'register', at: 'register' },
  { op: 'origin', at: 'origin-before-consume' },
  { op: 'consume', at: 'consume-ok' },
  { op: 'consume', at: 'consume-again' },
  { op: 'origin', at: 'origin-after-consume' },
]);
planCase('consume-wrong-run-scope-plan', [
  { op: 'make-turn', requestId: 'req-1', attempt: 1, text: 't', jsonValue: { a: 1 } },
  { op: 'begin', root: 'a', expect: 'return', at: 'begin' },
  { op: 'register', at: 'register' },
  { op: 'consume', runId: 'other', at: 'wrong-run' },
  { op: 'consume', scopeId: 'other', at: 'wrong-scope' },
  { op: 'consume', planArg: 'other', at: 'wrong-plan' },
  { op: 'consume', target: 'non-object', at: 'non-object' },
  { op: 'consume', at: 'consume-after-wrong-attempts' },
  { op: 'origin', at: 'origin' },
]);
planCase('register-json-primitive-noop', [
  { op: 'make-turn', requestId: 'req-1', attempt: 1, text: 't', jsonValue: 5 },
  { op: 'register', at: 'register' },
  { op: 'is-json', at: 'is-json' },
]);
planCase('plan-lease-reentry', [
  { op: 'begin', root: 'a', expect: 'return', at: 'begin-first' },
  { op: 'model-plan', root: 'a', at: 'model-plan' },
  { op: 'begin', root: 'a', expect: 'return', at: 'begin-again' },
  { op: 'begin', root: 'b', expect: 'return', at: 'begin-other-root' },
  { op: 'model-plan', root: 'b', at: 'model-plan-b' },
  { op: 'end', root: 'a', which: 'plan', at: 'end-a' },
  { op: 'model-plan', root: 'a', at: 'model-plan-after-end' },
]);
planCase('plan-end-wrong-plan-kept', [
  { op: 'begin', root: 'a', expect: 'return', at: 'begin' },
  { op: 'end', root: 'a', which: 'other', at: 'end-wrong' },
  { op: 'model-plan', root: 'a', at: 'still-present' },
  { op: 'end', root: 'a', which: 'plan', at: 'end-right' },
  { op: 'model-plan', root: 'a', at: 'cleared' },
]);

// ---------------------------------------------------------------- family: model-run

const runFamily = {
  name: 'model-run',
  doubles: RUN_DOUBLE_FACTORIES,
  cases: [],
};
const runCase = (name, spec) => addCase(runFamily, name, runGenerate, [E(spec)], RUN_DOUBLES);

const openaiRunProfile = { protocol: 'openai-chat', endpoint: 'http://127.0.0.1:0/v1/chat/completions', tokenField: 'max_completion_tokens', limits: { requestBytes: 4096, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } };
const anthropicRunProfile = { protocol: 'anthropic-messages', endpoint: 'http://127.0.0.1:0/v1/messages', anthropicVersion: '2023-06-01', limits: { requestBytes: 4096, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 1000 } };
const okText = usage => JSON.stringify({ choices: [{ message: { role: 'assistant', content: 'ok' }, finish_reason: 'stop' }], usage });
const okJsonText = text => JSON.stringify({ choices: [{ message: { role: 'assistant', content: text }, finish_reason: 'stop' }], usage: { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 } });

runCase('openai-text-ok', { profile: openaiRunProfile, server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } }, steps: [{ request: {} }] });
runCase('anthropic-text-ok', {
  profile: anthropicRunProfile,
  server: { route: { body: JSON.stringify({ content: [{ type: 'text', text: 'ok' }], stop_reason: 'end_turn', usage: { output_tokens: 2 } }) } },
  steps: [{ request: {} }],
});
runCase('openai-json-strict-ok', {
  profile: openaiRunProfile,
  server: { route: { body: okJsonText('{"lead":2}') } },
  steps: [{ request: { output: { kind: 'json', strict: true, schema: STRICT_SCHEMA } } }],
});
runCase('anthropic-json-nonstrict-ok', {
  profile: anthropicRunProfile,
  server: { route: { body: JSON.stringify({ content: [{ type: 'text', text: '{"lead":2}' }], stop_reason: 'end_turn', usage: { output_tokens: 4 } }) } },
  steps: [{ request: { output: { kind: 'json', strict: false } } }],
});
runCase('openai-tool-continue', {
  profile: { ...openaiRunProfile, features: OPENAI_FEATURES },
  server: {
    route: {
      firstBody: JSON.stringify({ choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }], usage: { prompt_tokens: 90, completion_tokens: 12, total_tokens: 102 } }),
      body: okJsonText('{"lead":2}'),
    },
  },
  steps: [
    { request: { tools: [TOOL_SPEC] } },
    {
      continueFrom: 0,
      request: {
        action: 'continue', requestKey: 'next', tools: [TOOL_SPEC], output: { kind: 'json', strict: true, schema: STRICT_SCHEMA },
        input: [
          { role: 'user', text: 'Compare offers' },
          { role: 'assistant', turn: { requestId: 'FIRST_TURN', attempt: 1, text: '', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 90, output: 12, total: 102, kind: 'observed' } } },
          { role: 'tool-results', results: [{ callId: 'call-A', value: { cost: 30 }, error: false }] },
        ],
      },
    },
  ],
});
runCase('anthropic-tool-continue', {
  profile: anthropicRunProfile,
  server: {
    route: {
      firstBody: JSON.stringify({ content: [{ type: 'text', text: 'Check' }, { type: 'tool_use', id: 'call-A', name: 'quote', input: { offer: 'A' } }], stop_reason: 'tool_use', usage: { input_tokens: 80, output_tokens: 12, cache_creation_input_tokens: 10, cache_read_input_tokens: 5 } }),
      body: JSON.stringify({ content: [{ type: 'text', text: '{"lead":2}' }], stop_reason: 'end_turn', usage: { output_tokens: 4 } }),
    },
  },
  steps: [
    { request: { tools: [TOOL_SPEC] } },
    {
      continueFrom: 0,
      request: {
        action: 'continue', requestKey: 'next', tools: [TOOL_SPEC], output: { kind: 'json', strict: true, schema: STRICT_SCHEMA },
        input: [
          { role: 'user', text: 'Compare offers' },
          { role: 'assistant', turn: { requestId: 'FIRST_TURN', attempt: 1, text: 'Check', calls: [{ id: 'call-A', name: 'quote', input: { offer: 'A' } }], usage: { input: 95, output: 12, total: 107, kind: 'observed' } } },
          { role: 'tool-results', results: [{ callId: 'call-A', value: { cost: 30 }, error: false }] },
        ],
      },
    },
  ],
});
runCase('openai-truncated-finish', {
  profile: openaiRunProfile,
  server: { route: { body: JSON.stringify({ choices: [{ message: { role: 'assistant', content: 'partial' }, finish_reason: 'length' }], usage: { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 } }) } },
  steps: [{ request: {} }],
});
runCase('openai-refusal', {
  profile: openaiRunProfile,
  server: { route: { body: JSON.stringify({ choices: [{ message: { role: 'assistant', content: null, refusal: 'cannot' }, finish_reason: 'stop' }], usage: { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 } }) } },
  steps: [{ request: {} }],
});
runCase('openai-reasoning-content', {
  profile: openaiRunProfile,
  server: { route: { body: JSON.stringify({ choices: [{ message: { role: 'assistant', content: 'ok', reasoning_content: 'thought' }, finish_reason: 'stop' }], usage: { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 } }) } },
  steps: [{ request: {} }],
});
runCase('anthropic-unknown-block', {
  profile: anthropicRunProfile,
  server: { route: { body: JSON.stringify({ content: [{ type: 'thinking', text: 'hmm' }], stop_reason: 'end_turn', usage: { output_tokens: 2 } }) } },
  steps: [{ request: {} }],
});
runCase('openai-duplicate-call-ids', {
  profile: openaiRunProfile,
  server: { route: { body: JSON.stringify({ choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }, { id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"B"}' } }] }, finish_reason: 'tool_calls' }], usage: { prompt_tokens: 9, completion_tokens: 3, total_tokens: 12 } }) } },
  steps: [{ request: { tools: [TOOL_SPEC] } }],
});
runCase('openai-invalid-json-body', {
  profile: openaiRunProfile,
  server: { route: { body: 'not-json-at-all' } },
  steps: [{ request: {} }],
});
runCase('openai-response-byte-limit', {
  profile: openaiRunProfile,
  server: { route: { body: 'x'.repeat(5000) } },
  steps: [{ request: {} }],
});
runCase('openai-timeout', {
  profile: { ...openaiRunProfile, limits: { requestBytes: 4096, responseBytes: 4096, maxOutputTokens: 32, timeoutMs: 60 } },
  server: { route: { holdMs: 4000 } },
  steps: [{ request: {} }],
});
runCase('openai-connection-destroy', {
  profile: openaiRunProfile,
  server: { route: { destroy: true } },
  steps: [{ request: {} }],
});
runCase('redirect-302', {
  profile: openaiRunProfile,
  server: { route: { status: 302, headers: { location: '/target' }, body: 'redirect' } },
  steps: [{ request: {} }],
});
runCase('rate-429-then-retry-ok', {
  profile: openaiRunProfile,
  server: { route: { firstStatus: 429, body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }, { request: { action: 'retry', requestKey: 'first' } }],
});
runCase('unauthorized-401', {
  profile: openaiRunProfile,
  server: { route: { status: 401, body: '' } },
  steps: [{ request: {} }],
});
runCase('server-error-500', {
  profile: openaiRunProfile,
  server: { route: { status: 500, body: '' } },
  steps: [{ request: {} }],
});
runCase('http-404', {
  profile: openaiRunProfile,
  server: { route: { status: 404, body: '' } },
  steps: [{ request: {} }],
});
runCase('cred-throws', {
  profile: { ...openaiRunProfile, credential: { kind: 'throw' } },
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }],
});
runCase('cred-newline', {
  profile: { ...openaiRunProfile, credential: { kind: 'newline' } },
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }],
});
runCase('cred-abort-after', {
  profile: { ...openaiRunProfile, credential: { kind: 'abort-after' } },
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }],
});
runCase('anthropic-usage-missing', {
  profile: anthropicRunProfile,
  server: { route: { body: JSON.stringify({ content: [{ type: 'text', text: 'ok' }], stop_reason: 'end_turn' }) } },
  steps: [{ request: {} }],
});
runCase('openai-usage-overrun', {
  profile: openaiRunProfile,
  server: { route: { body: okText({ prompt_tokens: 2, completion_tokens: 33, total_tokens: 35 }) } },
  steps: [{ request: {} }],
});
runCase('openai-observe-mutation', {
  profile: openaiRunProfile,
  observeMutation: true,
  server: { route: { body: okText({ prompt_tokens: 2, completion_tokens: 33, total_tokens: 35 }) } },
  steps: [{ request: {} }],
});
runCase('no-tool-auto-execution', {
  profile: openaiRunProfile,
  server: { route: { body: JSON.stringify({ choices: [{ message: { role: 'assistant', content: null, tool_calls: [{ id: 'call-A', type: 'function', function: { name: 'quote', arguments: '{"offer":"A"}' } }] }, finish_reason: 'tool_calls' }], usage: { prompt_tokens: 9, completion_tokens: 3, total_tokens: 12 } }) } },
  steps: [{ request: { tools: [TOOL_SPEC] } }],
});
runCase('session-validate-reject', {
  profile: openaiRunProfile,
  validateReject: true,
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }],
});
runCase('request-key-invalid', {
  profile: openaiRunProfile,
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: { requestKey: 'bad key!' } }],
});
runCase('same-request-key-twice', {
  profile: openaiRunProfile,
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }, { request: {} }],
});
runCase('foreign-epoch-continue', {
  profile: openaiRunProfile,
  server: { route: { body: JSON.stringify({ choices: [{ message: { role: 'assistant', content: 'ok' }, finish_reason: 'stop' }], usage: { prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 } }) } },
  steps: [
    { request: {}, bumpEpoch: true },
    {
      continueFrom: 0,
      request: { action: 'continue', requestKey: 'next', input: [{ role: 'assistant', turn: { requestId: 'FIRST_TURN', attempt: 1, text: 'ok', calls: [], usage: { input: 10, output: 2, total: 12, kind: 'observed' } } }] },
    },
  ],
});
runCase('cancel-mid-flight', {
  profile: openaiRunProfile,
  server: { route: { holdMs: 4000 } },
  steps: [{ request: {}, cancelMidFlight: true }],
});
runCase('pre-aborted-session', {
  profile: openaiRunProfile,
  preAbort: true,
  server: { route: { body: okText({ prompt_tokens: 10, completion_tokens: 2, total_tokens: 12 }) } },
  steps: [{ request: {} }],
});

// ---------------------------------------------------------------- family: model-endpoint-host
// RV-M01-1 端点主机解析参照（Node v22.23.3 new URL().href 实测；差分工具见
// python/tests/model/host_diff/）。覆盖 NFD/eszett 家族/阿拉伯-印度数字/上标数字/
// 全宽句点/63 与 64 个 ü 的接受形态，与空格类/ZWJ/ZWNJ/组合标记开头/格鲁吉亚大写/
// 软连字符独占/无效 ACE/a%25b/09 的拒绝形态，以及 0x、0177.0.0.1、反斜杠、引号。

const hostFamily = { name: 'model-endpoint-host', cases: [] };
const hostCase = (name, endpoint) => addCase(hostFamily, name, runProfile, wireInput({ protocol: 'openai-chat', endpoint, tokenField: 'max_tokens' }));
const HOST_PATH = '/v1/chat/completions';

hostCase('host-nfd-eacute', 'https://e\u0301' + HOST_PATH);
hostCase('host-eszett-strasse', 'https://stra\u00dfe' + HOST_PATH);
hostCase('host-final-sigma', 'https://\u03c2' + HOST_PATH);
hostCase('host-capital-sharp-s', 'https://\u1e9e' + HOST_PATH);
hostCase('host-sigma-final-sigma', 'https://\u03a3\u03c2' + HOST_PATH);
hostCase('host-arabic-indic-digit', 'https://\u0661' + HOST_PATH);
hostCase('host-superscript-two-ipv4', 'https://\u00b2' + HOST_PATH);
hostCase('host-ideographic-full-stop', 'https://a\u3002b' + HOST_PATH);
hostCase('host-fullwidth-full-stop', 'https://a\uff0eb' + HOST_PATH);
hostCase('host-u-63-label', 'https://' + '\u00fc'.repeat(63) + HOST_PATH);
hostCase('host-u-64-label', 'https://' + '\u00fc'.repeat(64) + HOST_PATH);
hostCase('host-zwnj-arabic-accepted', 'https://\u0628\u200c\u062a' + HOST_PATH);
hostCase('host-nbsp-rejected', 'https://a\u00a0b' + HOST_PATH);
hostCase('host-ideographic-space-rejected', 'https://a\u3000b' + HOST_PATH);
hostCase('host-zwj-rejected', 'https://a\u200db' + HOST_PATH);
hostCase('host-zwnj-latin-rejected', 'https://a\u200cb' + HOST_PATH);
hostCase('host-combining-leading-rejected', 'https://\u0301abc' + HOST_PATH);
hostCase('host-georgian-capital-rejected', 'https://a\u10a0b' + HOST_PATH);
hostCase('host-soft-hyphen-alone-rejected', 'https://\u00ad' + HOST_PATH);
hostCase('host-ace-bare-rejected', 'https://xn--' + HOST_PATH);
hostCase('host-ace-short-payload-rejected', 'https://xn--a' + HOST_PATH);
hostCase('host-percent-encoded-percent-rejected', 'https://a%25b' + HOST_PATH);
hostCase('host-octal-invalid-digit-rejected', 'https://09' + HOST_PATH);
hostCase('host-hex-empty-ipv4', 'https://0x' + HOST_PATH);
hostCase('host-octal-quad-ipv4', 'https://0177.0.0.1' + HOST_PATH);
hostCase('host-backslash-separator', 'https://a\\b' + HOST_PATH);
hostCase('host-double-quote-kept', 'https://a"b' + HOST_PATH);

// ---------------------------------------------------------------- family: model-endpoint-path
// RV-M01-1（r2c）endpoint 的 path 口径参照（Node v22.23.3 new URL().href 实测；差分工具见
// python/tests/model/host_diff/）。覆盖：整串首尾 C0/空格剥离（(T)，含 urlsplit 只 lstrip
// 的尾随侧）、path percent-encode set（(P)，含 ^ | ' [ ] 与既有 % 序列原样保留）、
// 百分号编码的点段与 ada trivial-path 捷径（(D)）、空 query/fragment 标记进入 href
// （u.search === '' 可通过 captureProfile）、以及 ?x/#x/userinfo 的不可达拒绝。

const pathFamily = { name: 'model-endpoint-path', cases: [] };
const pathCase = (name, endpoint) => addCase(pathFamily, name, runProfile, wireInput({ protocol: 'openai-chat', endpoint, tokenField: 'max_tokens' }));

pathCase('path-trailing-space-accepted', 'https://api.example.com/v1/chat/completions ');
pathCase('path-trailing-c0-accepted', 'https://api.example.com/v1/chat/completions\u0000');
pathCase('path-trailing-vertical-tab-accepted', 'https://api.example.com/v1/chat/completions\u000b');
pathCase('path-leading-space-accepted', ' https://api.example.com/v1/chat/completions');
pathCase('path-space-encoded', 'https://api.example.com/v1 beta/chat/completions');
pathCase('path-nonascii-encoded', 'https://api.example.com/v1/\u00e9/chat/completions');
pathCase('path-brace-encoded', 'https://api.example.com/v1/a{b}/chat/completions');
pathCase('path-caret-kept', 'https://api.example.com/v1/a^b/chat/completions');
pathCase('path-pct-encoded-dot-double', 'https://api.example.com/v1/%2e%2e/chat/completions');
pathCase('path-pct-encoded-dot-single', 'https://api.example.com/v1/%2e/chat/completions');
pathCase('path-pct-dot-mixed-case', 'https://api.example.com/v1/a/%2e%2E/b/../chat/completions');
pathCase('path-dot-triple-not-segment', 'https://api.example.com/v1/%2e%2e%2e/chat/completions');
pathCase('path-leading-double-dot-empty-pop', 'https://api.example.com/..//v1/chat/completions');
pathCase('path-ada-trivial-verbatim', 'https://api.example.com/0/.a2[/v1/chat/completions');
pathCase('path-empty-query-kept', 'https://api.example.com/v1/chat/completions?');
pathCase('path-empty-fragment-kept', 'https://api.example.com/v1/chat/completions#');
pathCase('path-query-content-rejected', 'https://api.example.com/v1/chat/completions?x');
pathCase('path-fragment-content-rejected', 'https://api.example.com/v1/chat/completions#x');
pathCase('path-userinfo-rejected', 'https://user:pw@api.example.com/v1/chat/completions');
pathCase('path-nonascii-emoji-rejected-profile', 'https://api.example.com/v1/chat/completions/\u{1F600}');

export const scenarios = [profileFamily, openaiFamily, anthropicFamily, capsFamily, limitsFamily, usageFamily, planFamily, runFamily, hostFamily, pathFamily];
