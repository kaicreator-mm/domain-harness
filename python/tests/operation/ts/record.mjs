/** D02 thin TS reference recorder CLI (Issue #1974, PROTOCOL.md §7).
 *
 * Usage (Node 22, from the repository root):
 *   node python/tests/operation/ts/record.mjs --sdk <ts-reference-root> --out <dir> --label a|b
 *
 * `--sdk` is required (or set DH_TS_SDK); no machine-local default is baked in. Reuses A01's
 * `observe`, `buildRecord`, `toLine` from python/validation/oracle/ts/record.mjs. The api is
 * dist/index.js merged with the module-internal exports of dist/durable-operation.js. The
 * inventory.json is composed from the frozen A01 inventory (same ts_sha baseline, same TS public
 * surface), so loadInventory is not re-run against the SDK catalog. After recording both labels:
 *   PYTHONPATH=python/validation/oracle python -m dh_oracle.manifest \
 *     --reference <out> --whitelist python/tests/operation/ts/doubles.json
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const sha256 = data => createHash('sha256').update(data).digest('hex');
const env = { node: process.version, platform: process.platform, arch: process.arch };

/** Convert Git-Bash style /d/... paths to Windows drive paths for Node on win32. */
function toNativePath(p) {
  if (process.platform === 'win32' && /^\/[a-zA-Z]\//u.test(p)) {
    return `${p[1].toUpperCase()}:${p.slice(2)}`;
  }
  return p;
}

/** Frozen A01 inventory (same ts_sha baseline, same TS public surface). */
function loadInventory(tsSha) {
  const frozenPath = join(here, '..', '..', '..', 'validation', 'oracle', 'reference', 'inventory.json');
  const frozen = JSON.parse(readFileSync(frozenPath, 'utf8'));
  if (frozen.ts_sha !== tsSha) throw new Error(`INVENTORY_TS_SHA ${frozen.ts_sha}`);
  return { ...frozen, ts_sha: tsSha };
}

async function loadApi(sdkRoot) {
  const dist = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  Object.assign(api, await import(pathToFileURL(join(dist, 'durable-operation.js')).href));
  return api;
}

export async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const index = argv.indexOf(`--${name}`);
    return index === -1 ? fallback : argv[index + 1];
  };
  const sdkArg = get('sdk', null) ?? process.env.DH_TS_SDK ?? null;
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outArg = get('out', join(here, '..', 'reference'));
  const label = get('label', 'a');
  if (!sdkArg || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[a-z]$/u.test(label)) {
    throw new Error('usage: record.mjs --sdk <dir> --out <dir> --label a|b [--ts-sha <40hex>] (or set DH_TS_SDK)');
  }
  const sdkRoot = resolve(toNativePath(sdkArg));
  const outDir = resolve(toNativePath(outArg));
  mkdirSync(outDir, { recursive: true });

  const inventoryText = `${JSON.stringify(loadInventory(tsSha))}\n`;
  const api = await loadApi(sdkRoot);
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
  const orphan = Object.keys(manual).filter(name => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);

  const text = lines.join('');
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, 'inventory.json'), inventoryText);
  writeFileSync(join(outDir, fileName), text);

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, inventory_sha256: sha256(inventoryText), records: {}, families };
  manifest.records[label] = { file: fileName, sha256: sha256(text), cases: lines.length };
  manifest.env = { ...(manifest.env ?? {}), [label]: env };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
