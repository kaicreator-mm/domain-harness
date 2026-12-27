/** Thin CLI recorder for M01 model scenarios against the fixed TS reference build.
 *
 * Usage (Node 22):
 *   node python/tests/model/ts/record.mjs --out python/tests/model/reference --label a --sdk <ts-root>
 *   node python/tests/model/ts/record.mjs --out python/tests/model/reference --label b --sdk <ts-root>
 *
 * Options:
 *   --out <dir>       output directory (required)
 *   --label <a|b>     run label, one letter (required)
 *   --sdk <dir>       TS reference root containing packages/domain-harness/dist (required; falls
 *                     back to the DH_TS_SDK environment variable). No machine-specific default.
 *   --ts-sha <40hex>  recorded TS commit sha (default 7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5)
 *
 * The deterministic-uuid patch must be installed before anything imports node:crypto through ESM
 * (Node snapshots builtin named exports at first ESM import), so this module dynamically imports
 * the oracle recorder, the scenarios and the dist build after installing it. Delegates
 * observation/digest/line encoding to validation/oracle/ts/record.mjs and never writes
 * inventory.json (owned by A01).
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { installDeterministicUuid } from './uuid-source.mjs';

installDeterministicUuid();

const { observe, buildRecord, toLine } = await import('../../../validation/oracle/ts/record.mjs');
const { scenarios } = await import('./scenarios.mjs');
const { createHash } = await import('node:crypto');

const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const sha256 = data => createHash('sha256').update(data).digest('hex');

function winPath(p) {
  const m = /^\/([a-zA-Z])\/(.*)$/u.exec(p);
  return m ? `${m[1].toUpperCase()}:/${m[2]}` : p;
}

async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const outArg = get('out', null);
  const label = get('label', null);
  const sdkArg = get('sdk', process.env.DH_TS_SDK ?? null);
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  if (!outArg || !label || !/^[a-z]$/u.test(label) || !sdkArg || !/^[0-9a-f]{40}$/u.test(tsSha)) {
    throw new Error('usage: record.mjs --out <dir> --label <a|b> --sdk <dir> [--ts-sha <40hex>]');
  }
  const outDir = resolve(winPath(outArg));
  const sdkRoot = resolve(winPath(sdkArg));
  mkdirSync(outDir, { recursive: true });

  const dist = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const indexMod = await import(pathToFileURL(join(dist, 'index.js')).href);
  const wireMod = await import(pathToFileURL(join(dist, 'model-wire.js')).href);
  const api = { ...indexMod, ...wireMod };

  const manualPath = fileURLToPath(new URL('../manual/expectations.json', import.meta.url));
  const manual = existsSync(manualPath) ? JSON.parse(readFileSync(manualPath, 'utf8')) : {};

  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const expected = await observe(scenarioCase, api, family.doubles ?? {});
      const record = buildRecord(scenarioCase, family.name, expected, manual[scenarioCase.case] ?? null, tsSha);
      families[family.name] = (families[family.name] ?? 0) + 1;
      lines.push(toLine(record));
    }
  }
  const orphan = Object.keys(manual).filter(name => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);

  const text = lines.join('');
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, fileName), text, 'utf8');

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath)
    ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, records: {} };
  manifest.records[label] = { file: fileName, sha256: sha256(Buffer.from(text, 'utf8')), cases: lines.length };
  manifest.families = families;
  manifest.env = { ...(manifest.env ?? {}), [label]: { node: process.version, platform: process.platform, arch: process.arch } };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
