/** Thin W01 reference recorder CLI (Issue #1966).
 *
 *   node python/tests/actor/ts/record.mjs --sdk <dir> --out <dir> --label a
 *
 * Uses the A01 recorder primitives (observe, buildRecord, toLine) from
 * python/validation/oracle/ts/record.mjs against the fixed TS build under --sdk
 * (`--sdk` is required, or set env DH_TS_SDK; there is no machine-local default).
 * Writes ts-record-<label>.jsonl and a minimal manifest.json (without inventory.json:
 * brief section 5 says inventory.json need not be re-committed; loadInventory is not an
 * export of A01's record.mjs). After recording both labels a and b, run:
 *   PYTHONPATH=python/validation/oracle python -m dh_oracle.manifest \
 *     --reference python/tests/actor/reference --whitelist python/tests/actor/ts/doubles.json
 */

import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createRequire } from 'node:module';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';

/** Convert Git-Bash style /d/... paths to Windows drive paths for Node on win32. */
function toNativePath(p) {
  if (process.platform === 'win32' && /^\/[a-zA-Z]\//u.test(p)) {
    return `${p[1].toUpperCase()}:${p.slice(2)}`;
  }
  return p;
}

async function loadApiAndXstate(sdkRoot) {
  const root = toNativePath(sdkRoot);
  const dist = join(root, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  Object.assign(api, await import(pathToFileURL(join(dist, 'standard-workflow.js')).href));
  // Resolve xstate from standard-workflow.js so scenarios use the exact same custom
  // XState build and module instance as XStateWorkflowElement's createActor.
  const req = createRequire(pathToFileURL(join(dist, 'standard-workflow.js')).href);
  const xstatePath = req.resolve('xstate');
  api.xstate = await import(pathToFileURL(xstatePath).href);
  return api;
}

export async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const sdkRoot = get('sdk', process.env.DH_TS_SDK);
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = toNativePath(get('out', join(here, '..', 'reference')));
  const label = get('label', 'a');
  if (!sdkRoot || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[a-z]$/u.test(label)) {
    throw new Error('usage: record.mjs --sdk <dir> --ts-sha <40hex> --out <dir> [--label a] (--sdk or env DH_TS_SDK required)');
  }
  mkdirSync(outDir, { recursive: true });
  const api = await loadApiAndXstate(sdkRoot);
  const manualPath = join(here, '..', 'manual', 'expectations.json');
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
  const orphan = Object.keys(manual).filter((name) => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);

  const text = lines.join('');
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, fileName), text, { encoding: 'utf8' });

  const manifestPath = join(outDir, 'manifest.json');
  const prev = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8')) : {};
  const manifest = {
    protocol: 'dh-oracle/manifest/v1',
    ts_sha: tsSha,
    records: { ...(prev.records ?? {}), [label]: { file: fileName, cases: lines.length } },
    env: { ...(prev.env ?? {}), [label]: { node: process.version, platform: process.platform, arch: process.arch } },
    families,
  };
  // sha256 of the file we just wrote (computed with node:crypto).
  const { createHash } = await import('node:crypto');
  manifest.records[label].sha256 = createHash('sha256').update(text, 'utf8').digest('hex');
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, { encoding: 'utf8' });

  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
