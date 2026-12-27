/** B07 (Issue #1965) TS reference scenarios for standard-http.ts.
 *
 * Loopback-only (127.0.0.1, OS-assigned port). `input` carries `[limits, request, options]` with
 * port placeholder `127.0.0.1:0` in URLs; `run` substitutes the live port at execution time. Server
 * observations are emitted through the whitelisted `recording-log` double (`log` role) so both ends
 * compare status/body (or error code), request counts, methods, paths, caller headers and echo body
 * bytes identically. Only `model = false` (the default of `requestHttp`) is exercised here; the
 * `model = true` branch is owned by M01. No real credentials are used or logged.
 */
import http from 'node:http';
import net from 'node:net';
import { encode as E } from '../../../validation/oracle/ts/tagged.mjs';

const BASE_LIMITS = { requestBytes: 12, responseBytes: 64, timeoutMs: 2000, allowTrustedHttp: true };
const BASE_ROUTES = { '/echo': { echo: true }, '/status': { status: 200, body: 'ok' } };
const LOG_DOUBLES = { log: { name: 'recording-log' } };

const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const TE = new TextEncoder();
const u8 = s => TE.encode(s);
const hexU8 = hex => Uint8Array.from((hex.match(/[0-9a-f]{2}/giu) ?? []), b => parseInt(b, 16));

const wsTrim = s => String(s).replace(/^[ \t]+|[ \t]+$/gu, '');

function watchedHeaderObject(headersMap, watchedKeys) {
  const out = {};
  for (const key of watchedKeys) {
    const v = headersMap[key];
    out[key] = v === undefined || v === null ? null : (Array.isArray(v) ? v.join(', ') : String(v));
  }
  return out;
}

function parseRawRequestHead(buf, watchedKeys) {
  const headEnd = buf.indexOf('\r\n\r\n');
  if (headEnd === -1) return null;
  const headText = buf.subarray(0, headEnd).toString('latin1');
  const lines = headText.split('\r\n');
  const first = lines[0] ?? '';
  const m = /^([A-Z]+) ([^\s]+) HTTP\/1\.[01]$/u.exec(first);
  const map = {};
  let cl = 0;
  for (const line of lines.slice(1)) {
    const idx = line.indexOf(':');
    if (idx <= 0) continue;
    const k = line.slice(0, idx).toLowerCase();
    const v = wsTrim(line.slice(idx + 1));
    map[k] = k in map ? `${map[k]}, ${v}` : v;
    if (k === 'content-length' && /^\d+$/u.test(v)) cl = Number(v);
  }
  const receivedBody = buf.length - (headEnd + 4);
  return {
    ok: m !== null,
    method: m ? m[1] : '',
    path: m ? m[2] : '',
    pathname: m ? m[2].split('?')[0] : '',
    cl,
    bodyBytes: Math.max(0, Math.min(cl, receivedBody)),
    headers: watchedHeaderObject(map, watchedKeys),
  };
}

async function startHarness(serverSpec, requestSpec) {
  const kind = serverSpec?.kind ?? 'http';
  const routes = serverSpec?.routes ?? BASE_ROUTES;
  const watchedKeys = Object.keys(requestSpec?.headers ?? {})
    .map(k => k.toLowerCase())
    .filter(k => !['host', 'connection', 'content-length'].includes(k))
    .sort();

  const state = { requests: 0, targetHits: 0, details: [] };
  const sockets = new Set();
  let requestSeenResolve;
  let activeResolve;
  const requestSeen = new Promise(r => { requestSeenResolve = r; });
  const active = new Promise(r => { activeResolve = r; });
  let sawActive = false;
  const markActive = () => { if (!sawActive) { sawActive = true; activeResolve(); } };
  const markRequestSeen = () => requestSeenResolve();

  const track = server => {
    server.on('connection', sock => {
      sockets.add(sock);
      sock.on('close', () => sockets.delete(sock));
      sock.on('error', () => {});
    });
  };

  let server;
  if (kind === 'raw') {
    const segments = (serverSpec.rawSegments ?? []).map(s => Buffer.from(s));
    const rawClose = serverSpec.rawClose ?? 'end';
    const respondOn = serverSpec.rawRespondOn ?? 'head';
    const segDelay = serverSpec.segmentDelayMs ?? 0;
    server = net.createServer(sock => {
      const chunks = [];
      let handled = false;
      sock.on('data', data => {
        chunks.push(Buffer.from(data));
        if (handled) return;
        const all = Buffer.concat(chunks);
        const parsed = parseRawRequestHead(all, watchedKeys);
        if (respondOn === 'data') {
          handled = true;
          if (parsed && parsed.ok) {
            state.requests += 1;
            if (parsed.pathname === '/target') state.targetHits += 1;
            state.details.push({ method: parsed.method, path: parsed.path, bodyBytes: parsed.bodyBytes, headers: parsed.headers });
          }
          markRequestSeen();
          respondRaw().catch(() => sock.destroy());
          return;
        }
        if (parsed !== null) {
          if (!parsed.ok && all.length < 65536) return;
          handled = true;
          if (parsed.ok) {
            state.requests += 1;
            if (parsed.pathname === '/target') state.targetHits += 1;
            state.details.push({ method: parsed.method, path: parsed.path, bodyBytes: parsed.bodyBytes, headers: parsed.headers });
          }
          markRequestSeen();
          const needed = parsed.cl;
          const headEnd = all.indexOf('\r\n\r\n') + 4;
          if (all.length - headEnd < needed) {
            handled = false;
            return;
          }
          respondRaw().catch(() => sock.destroy());
        }
      });
      async function respondRaw() {
        for (let i = 0; i < segments.length; i += 1) {
          if (sock.destroyed) break;
          sock.write(segments[i]);
          if (i === 0) markActive();
          if (segDelay > 0 && i + 1 < segments.length) await sleep(segDelay);
        }
        markActive();
        if (rawClose === 'destroy') {
          const delay = serverSpec.closeDelayMs ?? 0;
          if (delay > 0) await sleep(delay);
          sock.destroy();
          return;
        }
        if (rawClose === 'none') {
          await Promise.race([new Promise(r => sock.once('close', r)), sleep(serverSpec.holdMs ?? 5000)]);
          sock.destroy();
          return;
        }
        sock.end();
      }
    });
  } else {
    server = http.createServer((req, res) => {
      req.on('error', () => {});
      res.on('error', () => {});
      const rawPath = req.url || '/';
      const pathOnly = rawPath.split('?')[0];
      const route = routes[pathOnly] ?? { status: 200, body: '' };
      state.requests += 1;
      if (pathOnly === '/target') state.targetHits += 1;
      const entry = route.echo
        ? { method: req.method || '', path: rawPath, bodyBytes: 0, headers: watchedHeaderObject(req.headers, watchedKeys) }
        : { method: req.method || '', path: rawPath, headers: watchedHeaderObject(req.headers, watchedKeys) };
      state.details.push(entry);
      markRequestSeen();
      handleHttpRoute(route).catch(() => { try { res.destroy(); } catch { /* socket already closed */ } });

      async function handleHttpRoute(r) {
        if (r.neverRespond) {
          await Promise.race([new Promise(resolve => res.once('close', resolve)), sleep(r.holdMs ?? 5000)]);
          try { res.destroy(); } catch { /* ignore */ }
          return;
        }
        if (r.echo) {
          const bufs = [];
          for await (const chunk of req) bufs.push(Buffer.from(chunk));
          const all = Buffer.concat(bufs);
          entry.bodyBytes = all.length;
          const hdrs = { ...(r.headers ?? {}) };
          res.writeHead(r.status ?? 200, hdrs);
          res.end(all);
          markActive();
          return;
        }
        const segs = [];
        if (Array.isArray(r.rawChunks)) for (const c of r.rawChunks) segs.push(Buffer.from(c));
        else if (Array.isArray(r.chunks)) for (const c of r.chunks) segs.push(Buffer.from(String(c), 'utf8'));
        else if (r.body !== undefined) segs.push(Buffer.from(String(r.body), 'utf8'));
        const total = segs.reduce((n, s) => n + s.length, 0);
        const hdrs = { ...(r.headers ?? {}) };
        if (r.contentLength !== undefined) hdrs['content-length'] = String(r.contentLength);
        else if (!r.omitContentLength) hdrs['content-length'] = String(total);
        res.writeHead(r.status ?? 200, hdrs);
        res.flushHeaders();
        const delay = r.chunkDelayMs ?? 0;
        const delays = Array.isArray(r.segmentDelaysMs) ? r.segmentDelaysMs : [];
        for (let i = 0; i < segs.length; i += 1) {
          if (segs[i].length > 0 || !r.omitContentLength) res.write(segs[i]);
          if (i === 0) markActive();
          const afterMs = delays[i] ?? delay;
          if (afterMs > 0 && i + 1 < segs.length) await sleep(afterMs);
        }
        markActive();
        if (r.holdOpen) {
          await Promise.race([new Promise(resolve => res.once('close', resolve)), sleep(r.holdMs ?? 5000)]);
          try { res.destroy(); } catch { /* ignore */ }
          return;
        }
        res.end();
      }
    });
    server.on('clientError', (_err, sock) => { sock.destroy(); });
  }
  track(server);
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const port = server.address().port;
  return {
    port,
    state,
    requestSeen,
    active,
    async close() {
      for (const sock of sockets) sock.destroy();
      await new Promise(resolve => server.close(() => resolve()));
    },
  };
}

function substitutePort(url, port) {
  if (typeof url !== 'string') return url;
  return url.split('127.0.0.1:0').join(`127.0.0.1:${port}`);
}

function scenarioRun(api, args, ctx) {
  return runHttpCase(api, args, ctx);
}

async function runHttpCase(api, args, ctx) {
  const [limits, requestSpec, optionsSpec] = args;
  const options = optionsSpec ?? {};
  const sigSpec = options.signal;
  const logServer = harness => {
    const snap = harness
      ? { requests: harness.state.requests, targetHits: harness.state.targetHits, details: harness.state.details }
      : { requests: 0, targetHits: 0, details: [] };
    ctx.doubles.log.log('server', snap);
  };

  let harness = null;
  try {
    if (options.server) {
      harness = await startHarness(options.server, requestSpec && typeof requestSpec === 'object' ? requestSpec : {});
    }
    const req = requestSpec && typeof requestSpec === 'object'
      ? { ...requestSpec, url: substitutePort(requestSpec.url, harness ? harness.port : 0) }
      : requestSpec;
    let outcome;
    let failed = false;
    try {
      if (options.mode === 'raw') {
        let sig;
        if (sigSpec?.preAbort) {
          const c = new AbortController();
          c.abort();
          sig = c.signal;
        } else if (typeof sigSpec?.timeoutMs === 'number') {
          sig = AbortSignal.timeout(sigSpec.timeoutMs);
        } else {
          sig = new AbortController().signal;
        }
        const res = await api.requestHttp(limits, req, sig);
        outcome = { status: res.status, body: res.body };
      } else {
        const el = new api.HttpElement(limits);
        const controller = new AbortController();
        if (sigSpec?.preAbort) controller.abort();
        const passSignal = Boolean(sigSpec) || options.signalArg === 'explicit' || typeof sigSpec?.abortOn === 'string';
        const invoke = () => (passSignal ? el.request(req, controller.signal) : el.request(req));
        if (typeof sigSpec?.abortOn === 'string') {
          const pending = invoke();
          const barrier = sigSpec.abortOn === 'request-seen' ? harness?.requestSeen : harness?.active;
          await Promise.race([barrier ?? sleep(2000), sleep(2000)]);
          controller.abort();
          const res = await pending;
          outcome = { status: res.status, body: res.body };
        } else {
          const res = await invoke();
          outcome = { status: res.status, body: res.body };
        }
      }
    } catch (error) {
      failed = true;
      outcome = error;
    }
    if (harness && harness.state.requests === 0) await sleep(25);
    logServer(harness);
    if (harness) {
      try { await harness.close(); } catch { /* teardown must not replace outcome */ }
      harness = null;
    }
    if (failed) throw outcome;
    return outcome;
  } finally {
    if (harness) {
      try { await harness.close(); } catch { /* ignore */ }
    }
  }
}

// ---------------------------------------------------------------- case builders

const cases = [];
const add = (name, limits, request, options = {}, doubles = LOG_DOUBLES) => {
  cases.push({
    case: `http/${name}`,
    doubles,
    input: [E(limits), E(request), E(options)],
    run: scenarioRun,
  });
};
const loop = (path = '/echo') => ({ url: `http://127.0.0.1:0${path}`, method: 'GET' });
const srv = (routes, extra = {}) => ({ kind: 'http', routes: { ...BASE_ROUTES, ...routes }, ...extra });
const rawSrv = (rawSegments, extra = {}) => ({ kind: 'raw', rawSegments, ...extra });
const withLimits = patch => ({ ...BASE_LIMITS, ...patch });
const errLimits = (name, limits) => add(`limits/${name}`, limits, loop(), { server: srv({}) });

// 1. Constructor limits validation
errLimits('request-zero', withLimits({ requestBytes: 0 }));
errLimits('request-neg', withLimits({ requestBytes: -1 }));
errLimits('request-float', withLimits({ requestBytes: 1.5 }));
errLimits('request-bool', withLimits({ requestBytes: true }));
errLimits('request-string', withLimits({ requestBytes: '100' }));
errLimits('request-null', withLimits({ requestBytes: null }));
errLimits('request-nan', withLimits({ requestBytes: NaN }));
errLimits('request-infinity', withLimits({ requestBytes: Infinity }));
errLimits('request-two53', withLimits({ requestBytes: 2 ** 53 }));
errLimits('request-max-safe-ok', withLimits({ requestBytes: Number.MAX_SAFE_INTEGER }));
errLimits('request-missing', { responseBytes: 64, timeoutMs: 2000, allowTrustedHttp: true });
errLimits('response-zero', withLimits({ responseBytes: 0 }));
errLimits('response-neg', withLimits({ responseBytes: -2 }));
errLimits('response-float', withLimits({ responseBytes: 8.25 }));
errLimits('response-bool', withLimits({ responseBytes: false }));
errLimits('timeout-zero', withLimits({ timeoutMs: 0 }));
errLimits('timeout-neg', withLimits({ timeoutMs: -10 }));
errLimits('timeout-2p31', withLimits({ timeoutMs: 2147483648 }));
errLimits('timeout-max-ok', withLimits({ timeoutMs: 2147483647 }));
errLimits('timeout-float', withLimits({ timeoutMs: 10.5 }));
errLimits('timeout-bool', withLimits({ timeoutMs: false }));
errLimits('allow-http-null', withLimits({ allowTrustedHttp: null }));
errLimits('allow-http-int', withLimits({ allowTrustedHttp: 1 }));
errLimits('allow-http-str', withLimits({ allowTrustedHttp: 'true' }));
add('limits/allow-http-false-valid-ctor', withLimits({ allowTrustedHttp: false }), loop(), { server: srv({}) });
add('limits/allow-http-omitted', { requestBytes: 12, responseBytes: 64, timeoutMs: 2000 }, loop(), { server: srv({}) });

// 2. URL and protocol policy
add('url/http-explicit-denied', withLimits({ allowTrustedHttp: false }), loop(), { server: srv({}) });
add('url/userinfo-user', BASE_LIMITS, { url: 'http://user@127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/userinfo-pass-only', BASE_LIMITS, { url: 'http://:testpw@127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/userinfo-empty-colon', BASE_LIMITS, { url: 'http://:@127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/userinfo-at-only', BASE_LIMITS, { url: 'http://@127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/userinfo-user-empty-pass', BASE_LIMITS, { url: 'http://user:@127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/fragment-nonempty', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo#frag', method: 'GET' }, { server: srv({}) });
add('url/fragment-empty-hash', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo#', method: 'GET' }, { server: srv({}) });
add('url/query-preserved', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo?a=1&b=%E4%B8%AD', method: 'GET' }, { server: srv({}) });
add('url/uppercase-scheme', BASE_LIMITS, { url: 'HTTP://127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/ws-trimmed', BASE_LIMITS, { url: '  http://127.0.0.1:0/echo \t\n', method: 'GET' }, { server: srv({}) });
add('url/no-slashes-http', BASE_LIMITS, { url: 'http:127.0.0.1:0/abc', method: 'GET' }, { server: srv({ '/abc': { status: 200, body: 'ok' } }) });
add('url/ftp-scheme', BASE_LIMITS, { url: 'ftp://127.0.0.1:0/echo', method: 'GET' }, { server: srv({}) });
add('url/data-scheme', BASE_LIMITS, { url: 'data:text/plain,hello', method: 'GET' }, { server: srv({}) });
add('url/not-a-url', BASE_LIMITS, { url: 'not a url', method: 'GET' }, { server: srv({}) });
add('url/empty-string', BASE_LIMITS, { url: '', method: 'GET' }, { server: srv({}) });
add('url/https-no-host', BASE_LIMITS, { url: 'https://', method: 'GET' }, { server: srv({}) });
add('url/https-userinfo-external', BASE_LIMITS, { url: 'https://user@example.com/secret', method: 'GET' }, { server: srv({}) });
add('url/https-fragment-external', BASE_LIMITS, { url: 'https://example.com/#frag', method: 'GET' }, { server: srv({}) });
add('url/bad-port', BASE_LIMITS, { url: 'https://127.0.0.1:99999/x', method: 'GET' }, { server: srv({}) });
add('url/bad-host-space', BASE_LIMITS, { url: 'https://exa mple.com/', method: 'GET' }, { server: srv({}) });
add('url/bad-ipv6', BASE_LIMITS, { url: 'http://[::1/x', method: 'GET' }, { server: srv({}) });
add('url/url-null', BASE_LIMITS, { url: null, method: 'GET' }, { server: srv({}) });
add('url/url-number', BASE_LIMITS, { url: 123, method: 'GET' }, { server: srv({}) });
add('url/url-missing', BASE_LIMITS, { method: 'GET' }, { server: srv({}) });
add('url/https-to-plain-http', BASE_LIMITS, { url: 'https://127.0.0.1:0/echo', method: 'GET' }, {
  server: rawSrv([u8('HTTP/1.1 400 Bad Request\r\nConnection: close\r\n\r\n')], { rawRespondOn: 'data', rawClose: 'end' }),
});

// 3. Method and request body validation
add('request/get-default', BASE_LIMITS, loop('/echo'), { server: srv({}), signalArg: 'omit' });
add('request/get-explicit-signal', BASE_LIMITS, loop('/echo'), { server: srv({}), signalArg: 'explicit' });
add('request/post-cjk', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: '缅甸语' }, { server: srv({}) });
add('request/post-over-byte-limit', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: '中文中文中' }, { server: srv({}) });
add('request/post-exact-byte-limit', withLimits({ requestBytes: 15 }), { url: 'http://127.0.0.1:0/echo', method: 'POST', body: '中文中文中' }, { server: srv({}) });
add('request/get-empty-string-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'GET', body: '' }, { server: srv({}) });
add('request/get-string-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'GET', body: 'a' }, { server: srv({}) });
add('request/get-undef-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'GET', body: undefined }, { server: srv({}) });
add('request/post-null-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: null }, { server: srv({}) });
add('request/post-num-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: 123 }, { server: srv({}) });
add('request/post-bool-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: true }, { server: srv({}) });
add('request/method-lowercase', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'get' }, { server: srv({}) });
add('request/method-put', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'PUT' }, { server: srv({}) });
add('request/method-delete', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'DELETE' }, { server: srv({}) });
add('request/method-head', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'HEAD' }, { server: srv({}) });
add('request/method-empty', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: '' }, { server: srv({}) });
add('request/method-null', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: null }, { server: srv({}) });
add('request/method-missing', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo' }, { server: srv({}) });
add('request/post-body-omitted', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST' }, { server: srv({}) });
add('request/post-lone-surrogate-under', withLimits({ requestBytes: 2 }), { url: 'http://127.0.0.1:0/echo', method: 'POST', body: '\ud800' }, { server: srv({}) });
add('request/post-lone-surrogate-exact', withLimits({ requestBytes: 3 }), { url: 'http://127.0.0.1:0/echo', method: 'POST', body: '\ud800' }, { server: srv({}) });
add('request/post-emoji-nonbmp', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: '𝒜🚀' }, { server: srv({}) });

// 4. Caller headers
add('headers/caller-headers', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'POST', headers: { 'X-Custom': 'alpha', 'content-type': 'application/json' }, body: '{"k":1}',
}, { server: srv({}) });
add('headers/outer-space-trimmed', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { 'x-custom': '  a  b  ' },
}, { server: srv({}) });
add('headers/latin1-value', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { 'x-custom': 'é' },
}, { server: srv({}) });
add('headers/invalid-name', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { 'bad header': 'x' },
}, { server: srv({}) });
add('headers/invalid-value-newline', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { 'x-custom': 'a\nb' },
}, { server: srv({}) });
add('headers/invalid-value-non-latin1', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { 'x-custom': '中文' },
}, { server: srv({}) });
// HYG2（CTRL-OBS-10）：standard-http.ts:48 `...(input.headers === undefined ? {} : {headers: input.headers})`
// 只豁免缺失；显式 null 传给 fetch → undici HeadersInit 转换抛错 → HTTP_TRANSPORT_FAILED
// （Node v22.23.3 回环实测 H1/H7），请求根本不发出去；显式 undefined 与键缺失同为无头 200。
add('headers/null-headers-transport-failed', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: null,
}, { server: srv({}) });
add('headers/undefined-headers-no-headers', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: undefined,
}, { server: srv({}) });
// HYG2-A4（CTRL-OBS-10 追加裁定）：undici HeadersInit 的 record 值经 ToString（1→"1"、
// null→"null"，Node H4/H1 实测照常发送）；sequence<sequence<ByteString>> 形式同样合法
// （H12）。echo 可确定性观察（watched 头回显进 server details）。
add('headers/num-value-tostring', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { a: 1 },
}, { server: srv({}) });
add('headers/null-value-tostring', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: { a: null },
}, { server: srv({}) });
add('headers/sequence-form-pairs', BASE_LIMITS, {
  url: 'http://127.0.0.1:0/echo', method: 'GET', headers: [['x-custom', 'alpha']],
}, { server: srv({}) });

// 5. Status, redirect, framing, stream limits and UTF-8 decoding
add('response/status-404', BASE_LIMITS, loop('/status'), { server: srv({ '/status': { status: 404, body: '拒绝' } }) });
add('response/status-422', BASE_LIMITS, loop('/status'), { server: srv({ '/status': { status: 422, body: 'unprocessable' } }) });
add('response/status-500', BASE_LIMITS, loop('/status'), { server: srv({ '/status': { status: 500, body: 'boom' } }) });
add('response/status-201', BASE_LIMITS, loop('/status'), { server: srv({ '/status': { status: 201, body: 'created' } }) });
add('response/status-299', BASE_LIMITS, loop('/status'), { server: srv({ '/status': { status: 299, body: 'ok' } }) });
add('response/redirect-302', BASE_LIMITS, loop('/redirect'), {
  server: srv({ '/redirect': { status: 302, headers: { location: '/target' }, body: 'redirect' }, '/target': { status: 200, body: 'target' } }),
});
add('response/redirect-307', BASE_LIMITS, loop('/redirect'), {
  server: srv({ '/redirect': { status: 307, headers: { location: '/target' }, body: 're-dir' }, '/target': { status: 200, body: 'target' } }),
});
add('response/redirect-301', BASE_LIMITS, loop('/redirect'), {
  server: srv({ '/redirect': { status: 301, headers: { location: '/target' }, body: 'moved' }, '/target': { status: 200, body: 'target' } }),
});
add('response/status-304-empty', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 304 Not Modified\r\nConnection: close\r\n\r\n')]),
});
add('response/status-304-small-cl', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 304 Not Modified\r\nContent-Length: 5\r\nConnection: close\r\n\r\n')]),
});
add('response/status-204', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n')]),
});
add('response/status-204-small-cl', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 204 No Content\r\nContent-Length: 5\r\nConnection: close\r\n\r\n')]),
});
add('response/status-204-big-cl', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 204 No Content\r\nContent-Length: 1000\r\nConnection: close\r\n\r\n')]),
});
add('response/status-304-big-cl', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 304 Not Modified\r\nContent-Length: 1000\r\nConnection: close\r\n\r\n')]),
});
add('response/status-205-empty', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 205 Reset Content\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')]),
});
add('response/cl-zero-200', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 0\r\nConnection: close\r\n\r\n')]),
});
add('response/cl-precheck-over-limit-hang-body', withLimits({ responseBytes: 64, timeoutMs: 2000 }), loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\n')], { rawClose: 'none', holdMs: 4000 }),
});
add('response/cl-precheck-exact-limit', withLimits({ responseBytes: 64 }), loop(), {
  server: rawSrv([u8(`HTTP/1.1 200 OK\r\nContent-Length: 64\r\nConnection: close\r\n\r\n${'a'.repeat(64)}`)]),
});
add('response/cl-leading-zeros', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 005\r\nConnection: close\r\n\r\nhello')]),
});
add('response/cl-trailing-space', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 5  \r\nConnection: close\r\n\r\nhello')]),
});
add('response/cl-alpha-raw', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: abc\r\nConnection: close\r\n\r\nhello')]),
});
add('response/cl-plus-raw', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: +5\r\nConnection: close\r\n\r\nhello')]),
});
add('response/cl-comma-raw', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 5, 5\r\nConnection: close\r\n\r\nhello')]),
});
add('response/cl-dup-same-raw', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 5\r\nContent-Length: 5\r\nConnection: close\r\n\r\nhello')]),
});
add('response/cl-big-uint64-digits', withLimits({ responseBytes: 64 }), loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 999999999999999999\r\nConnection: close\r\n\r\n')], { rawClose: 'none', holdMs: 4000 }),
});
add('response/cl-uint64-overflow', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 99999999999999999999\r\nConnection: close\r\n\r\n')]),
});
add('response/te-and-cl-raw', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nContent-Length: 5\r\nConnection: close\r\n\r\n5\r\nhello\r\n0\r\n\r\n')]),
});
add('response/chunked-ok', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n5\r\nhello\r\n6\r\n world\r\n0\r\n\r\n')]),
});
add('response/chunk-ext-and-trailer', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n5;ext=1\r\nhello\r\n0\r\nX-Trailer: 1\r\n\r\n')]),
});
add('response/chunked-utf8-split', BASE_LIMITS, loop('/stream'), {
  server: srv({ '/stream': { omitContentLength: true, rawChunks: [hexU8('e4'), hexU8('b8'), hexU8('ad')], chunkDelayMs: 5 } }),
});
add('response/chunked-emoji-split-1byte', BASE_LIMITS, loop('/stream'), {
  server: srv({ '/stream': { omitContentLength: true, rawChunks: [hexU8('f0'), hexU8('9f'), hexU8('9a'), hexU8('80')], chunkDelayMs: 5 } }),
});
add('response/chunked-cumulative-under-8', withLimits({ responseBytes: 8 }), loop('/large'), {
  server: srv({ '/large': { omitContentLength: true, chunks: ['12345', '67890'] } }),
});
add('response/chunked-cumulative-exact-10', withLimits({ responseBytes: 10 }), loop('/large'), {
  server: srv({ '/large': { omitContentLength: true, chunks: ['12345', '67890'] } }),
});
add('response/close-delimited', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nConnection: close\r\n\r\nhello world')]),
});
add('response/close-delimited-over-limit', withLimits({ responseBytes: 10 }), loop(), {
  server: rawSrv([u8(`HTTP/1.1 200 OK\r\nConnection: close\r\n\r\n${'x'.repeat(20)}`)]),
});
add('response/http10-no-cl', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.0 200 OK\r\n\r\nhi there')]),
});
add('response/bad-utf8-c3-28', BASE_LIMITS, loop('/bad'), {
  server: srv({ '/bad': { rawChunks: [hexU8('c328')] } }),
});
add('response/bad-utf8-surrogate', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 3\r\nConnection: close\r\n\r\n'), hexU8('eda080')]),
});
add('response/bad-utf8-overlong', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\n'), hexU8('c0af')]),
});
add('response/bad-utf8-truncated-eof', BASE_LIMITS, loop('/trunc'), {
  server: srv({ '/trunc': { omitContentLength: true, rawChunks: [hexU8('e4b8')] } }),
});
add('response/byte-limit-before-utf8', withLimits({ responseBytes: 4 }), loop('/both'), {
  server: srv({ '/both': { omitContentLength: true, rawChunks: [hexU8('61626364ff')] } }),
});
add('response/utf8-bom-stripped', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 6\r\nConnection: close\r\n\r\n'), hexU8('efbbbf'), u8('中')]),
});
add('response/utf8-bom-middle-kept', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 4\r\nConnection: close\r\n\r\n'), hexU8('61efbbbf')]),
});
add('response/utf8-bom-split', BASE_LIMITS, loop('/bom'), {
  server: srv({ '/bom': { omitContentLength: true, rawChunks: [hexU8('ef'), hexU8('bb'), hexU8('bf'), hexU8('61')] } }),
});
add('response/cl-short-body-eof', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\nhello')], { rawClose: 'end' }),
});
add('response/cl-short-body-eof-under-limit', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 50\r\nConnection: close\r\n\r\nhello')], { rawClose: 'end' }),
});
add('response/reset-mid-body-under-limit', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 50\r\nConnection: close\r\n\r\nhello')], { rawClose: 'destroy', closeDelayMs: 30 }),
});
add('response/reset-mid-body', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\nhello')], { rawClose: 'destroy', closeDelayMs: 30 }),
});
add('response/connect-destroy-before-response', BASE_LIMITS, loop(), {
  server: rawSrv([], { rawClose: 'destroy', closeDelayMs: 0 }),
});
add('response/http103-then-200', BASE_LIMITS, loop(), {
  server: rawSrv([u8('HTTP/1.1 103 Early Hints\r\nLink: </a>\r\n\r\nHTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok')]),
});

// 6. Cancellation
add('cancel/pre-aborted-valid', BASE_LIMITS, loop(), { server: srv({}), signal: { preAbort: true } });
add('cancel/pre-aborted-invalid-url', BASE_LIMITS, { url: 'not a url', method: 'GET' }, { server: srv({}), signal: { preAbort: true } });
add('cancel/pre-aborted-get-with-body', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'GET', body: 'x' }, { server: srv({}), signal: { preAbort: true } });
add('cancel/abort-after-active-body', BASE_LIMITS, loop('/active'), {
  server: srv({ '/active': { omitContentLength: true, rawChunks: [u8('x')], holdOpen: true, holdMs: 5000 } }),
  signal: { abortOn: 'first-byte' },
});
add('cancel/abort-after-request-seen-headers', withLimits({ timeoutMs: 3000 }), loop('/hang'), {
  server: srv({ '/hang': { neverRespond: true, holdMs: 5000 } }),
  signal: { abortOn: 'request-seen' },
});
add('cancel/timeout-vs-abort-precedence', withLimits({ timeoutMs: 20 }), loop(), {
  server: srv({}), signal: { preAbort: true },
});

// 7. Timeout
add('timeout/headers-hang', withLimits({ timeoutMs: 80 }), loop('/hang'), {
  server: srv({ '/hang': { neverRespond: true, holdMs: 4000 } }),
});
add('timeout/body-hang-after-first-byte', withLimits({ timeoutMs: 100 }), loop('/slow'), {
  server: srv({ '/slow': { omitContentLength: true, rawChunks: [u8('x')], holdOpen: true, holdMs: 4000 } }),
});
// First two 3-byte segments arrive at ~0ms and ~80ms (well inside the 200ms budget), the third would
// arrive at ~480ms; timeout fires at the 200ms total deadline even though per-chunk gap is small.
add('timeout/total-budget-body-trickle', withLimits({ timeoutMs: 200 }), loop('/trickle'), {
  server: srv({ '/trickle': { omitContentLength: true, rawChunks: [u8('aaa'), u8('bbb'), u8('ccc')], segmentDelaysMs: [80, 400], holdOpen: true, holdMs: 4000 } }),
});

// 8. Direct requestHttp (model=false) module seam
add('raw-http/get-ok', BASE_LIMITS, loop('/status'), { mode: 'raw', server: srv({}) });
add('raw-http/non2xx-returned', BASE_LIMITS, loop('/status'), { mode: 'raw', server: srv({ '/status': { status: 500, body: 'boom' } }) });
add('raw-http/invalid-request', BASE_LIMITS, { url: 'http://127.0.0.1:0/echo', method: 'POST', body: null }, { mode: 'raw', server: srv({}) });
add('raw-http/pre-aborted-signal', BASE_LIMITS, loop(), { mode: 'raw', server: srv({}), signal: { preAbort: true } });
add('raw-http/timeout-signal-on-fetch-gives-cancelled', BASE_LIMITS, loop('/hang'), {
  mode: 'raw', server: srv({ '/hang': { neverRespond: true, holdMs: 4000 } }), signal: { timeoutMs: 80 },
});
add('raw-http/byte-limit-response', BASE_LIMITS, loop(), {
  mode: 'raw', server: rawSrv([u8('HTTP/1.1 200 OK\r\nContent-Length: 100\r\nConnection: close\r\n\r\n')], { rawClose: 'none', holdMs: 4000 }),
});

export const scenarios = [
  { name: 'http', cases },
];
