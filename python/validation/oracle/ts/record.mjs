/** TS reference recorder — runs the registered scenarios against the fixed TS build and writes
 * reference records (PROTOCOL.md §4, §7).
 *
 *   node ts/record.mjs --sdk <build-root> --ts-sha <40hex> --out <dir> --label a
 *
 * The recorder only emits protocol tags. A value it cannot represent fails the run with its path;
 * nothing is projected, rounded or skipped. Re-running with --label b in a new process must produce
 * a byte-identical file. Manual-expectation comparison is done by the Python comparator
 * (`python -m dh_oracle.manifest`), the single implementation of the diff rules.
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { decode, encode, recordDigest } from './tagged.mjs';
import { extraModules, scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const RECORD_KEYS = ['protocol', 'case', 'scenario', 'doubles', 'input', 'env', 'ts_sha', 'expected', 'manual', 'digest'];
const EXPECTED = { total: 206, values: 49, types: 157 };
const sha256 = data => createHash('sha256').update(data).digest('hex');
const env = { node: process.version, platform: process.platform, arch: process.arch };

/** Registered test doubles. Each constructs the double from its declarative spec; the same spec is
 * recorded and rebuilt identically by dh_oracle/doubles.py. The wire never carries executable input.
 * Later tasks add their own doubles on their scenario family (`family.doubles`), never by editing
 * this registry; their whitelist file lives in their own test directory. */
export const DOUBLES = {
  'fake-clock': (spec, ctx) => ({
    now: () => {
      const tick = spec.ticks.length > ctx.clock.length ? spec.ticks[ctx.clock.length] : spec.ticks.at(-1);
      ctx.clock.push(tick);
      return tick;
    },
  }),
  'fake-ids': (spec, ctx) => ({
    next: () => {
      const id = spec.sequence.length > ctx.ids.length ? spec.sequence[ctx.ids.length] : spec.sequence.at(-1);
      ctx.ids.push(id);
      return id;
    },
  }),
  'recording-log': (_spec, ctx) => ({
    log: (name, payload) => {
      const at = ctx.events.length;
      ctx.events.push([at, name, encode(payload, `/expected/events/${at}/2`)]);
    },
  }),
  'effect-counter': (_spec, ctx) => ({
    effect: name => { ctx.effects.set(name, (ctx.effects.get(name) ?? 0) + 1); },
  }),
  'cost-meter': (_spec, ctx) => ({
    charge: (key, n = 1) => { ctx.cost[key] = (ctx.cost[key] ?? 0) + n; },
  }),
  'authz-table': (spec, ctx) => ({
    check: scope => {
      const entry = spec.grants.find(([s]) => s === scope);
      const allowed = entry === undefined ? spec.default === true : entry[1] === true;
      ctx.authz.set(scope, allowed);
      return allowed;
    },
  }),
  'fault-at': (spec, ctx) => ({
    fault: step => {
      if (step !== spec.step) return;
      const at = ctx.events.length;
      ctx.events.push([at, 'fault', encode(step, `/expected/events/${at}/2`)]);
      throw new Error(spec.message);
    },
  }),
};

/** The TS public surface, produced by the repository's own catalog at the fixed commit. */
async function loadInventory(sdkRoot, tsSha) {
  const catalog = await import(pathToFileURL(join(sdkRoot, 'scripts', 'sdk-capability-catalog.mjs')).href);
  const rows = catalog.inventory(join(sdkRoot, 'packages', 'domain-harness', 'src', 'index.ts'));
  const values = rows.filter(r => r.form !== 'type').length;
  const types = rows.length - values;
  if (rows.length !== EXPECTED.total || values !== EXPECTED.values || types !== EXPECTED.types) {
    throw new Error(`INVENTORY_COUNTS ${rows.length}/${values}/${types}`);
  }
  return { protocol: 'dh-oracle/inventory/v1', ts_sha: tsSha, source: 'src', exports: rows };
}

async function loadApi(dist) {
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  for (const name of extraModules) Object.assign(api, await import(pathToFileURL(join(dist, `${name}.js`)).href));
  return api;
}

export function makeContext(doubleSpecs, extraDoubles = {}) {
  const ctx = { clock: [], ids: [], events: [], effects: new Map(), cost: {}, authz: new Map(), doubles: {} };
  for (const [role, spec] of Object.entries(doubleSpecs)) {
    const build = DOUBLES[spec.name] ?? extraDoubles[spec.name];
    if (!build) throw new Error(`UNREGISTERED_DOUBLE ${role}:${spec.name}`);
    ctx.doubles[role] = build(spec, ctx);
  }
  ctx.snapshot = () => ({
    events: ctx.events,
    effects: [...ctx.effects.keys()].sort().map(name => [name, ctx.effects.get(name)]),
    cost: ctx.cost,
    clock: ctx.clock,
    ids: ctx.ids,
    authz: [...ctx.authz.keys()].sort().map(scope => [scope, ctx.authz.get(scope)]),
  });
  return ctx;
}

/** Decode the wire input, run the case and capture everything observable. A returned Promise is
 * awaited, so synchronous throws and rejections both surface as `kind: "throw"`. */
export async function observe(scenarioCase, api, extraDoubles = {}) {
  const ctx = makeContext(scenarioCase.doubles ?? {}, extraDoubles);
  const args = (scenarioCase.input ?? []).map((tv, i) => decode(tv, `/input/${i}`));
  let kind = 'return';
  let result;
  try {
    result = await scenarioCase.run(api, args, ctx);
  } catch (error) {
    kind = 'throw';
    result = error;
  }
  // Encoding sits outside the try: a value or error the protocol cannot represent fails the whole
  // run with its path. It is never recorded as a candidate throw (PROTOCOL §7.4), mirroring
  // dh_oracle/observe.py.
  const value = encode(result, '/expected/value');
  return { kind, value, ...ctx.snapshot() };
}

export function buildRecord(scenarioCase, scenarioName, expected, manual, tsSha) {
  const core = {
    protocol: 'dh-oracle/record/v1',
    case: scenarioCase.case,
    scenario: scenarioName,
    doubles: scenarioCase.doubles ?? {},
    input: scenarioCase.input ?? [],
    env,
    ts_sha: tsSha,
    expected,
    manual: manual ?? null,
  };
  const record = { ...core, digest: recordDigest(core) };
  return Object.fromEntries(RECORD_KEYS.map(key => [key, record[key]]));
}

/** One JSON object per line: ASCII only (every code unit >= 0x7F escaped), LF terminated. */
export const toLine = record => `${JSON.stringify(record).replace(/[\u007f-\uffff]/g, ch => `\\u${ch.charCodeAt(0).toString(16).padStart(4, '0')}`)}\n`;

export async function main(argv = process.argv) {
  const get = (name, fallback) => { const i = argv.indexOf(`--${name}`); return i === -1 ? fallback : argv[i + 1]; };
  const sdkRoot = get('sdk');
  const tsSha = get('ts-sha');
  const outDir = get('out');
  const label = get('label', 'a');
  if (!sdkRoot || !tsSha || !outDir || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[a-z]$/u.test(label)) {
    throw new Error('usage: record.mjs --sdk <dir> --ts-sha <40hex> --out <dir> [--label a]');
  }
  mkdirSync(outDir, { recursive: true });
  const inventoryText = `${JSON.stringify(await loadInventory(sdkRoot, tsSha))}\n`;
  const api = await loadApi(join(sdkRoot, 'packages', 'domain-harness', 'dist'));
  const manual = JSON.parse(readFileSync(join(here, '..', 'manual', 'expectations.json'), 'utf8'));

  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const record = buildRecord(scenarioCase, family.name, await observe(scenarioCase, api, family.doubles), manual[scenarioCase.case] ?? null, tsSha);
      families[family.name] = (families[family.name] ?? 0) + 1;
      lines.push(toLine(record));
    }
  }
  const orphan = Object.keys(manual).filter(name => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);
  const text = lines.join('');
  writeFileSync(join(outDir, 'inventory.json'), inventoryText);
  writeFileSync(join(outDir, `ts-record-${label}.jsonl`), text);

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, inventory_sha256: sha256(inventoryText), records: {}, families };
  manifest.records[label] = { file: `ts-record-${label}.jsonl`, sha256: sha256(text), cases: lines.length };
  manifest.env = { ...(manifest.env ?? {}), [label]: env };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
