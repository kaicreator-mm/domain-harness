/** B03 thin TS reference recorder (PROTOCOL.md §7).
 *
 * Usage (from worktree root, Node 22):
 *   node python/tests/query/ts/record.mjs --sdk <dir> --out <dir> --label a|b [--ts-sha <40hex>]
 * (`--sdk` is required, or set env DH_TS_SDK; there is no machine-local default.)
 *
 * Reuses A01's `observe`, `buildRecord`, `toLine` from validation/oracle/ts/record.mjs.
 * `loadInventory` is defined locally because A01's record.mjs does not export its private helper.
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const EXPECTED = { total: 206, values: 49, types: 157 };
const sha256 = data => createHash('sha256').update(data).digest('hex');
const env = { node: process.version, platform: process.platform, arch: process.arch };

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

async function loadApi(sdkRoot) {
  const dist = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  for (const name of ['standard-query', 'standard-vector-graph']) {
    Object.assign(api, await import(pathToFileURL(join(dist, `${name}.js`)).href));
  }
  return api;
}

export async function main(argv = process.argv) {
  const get = (name, fallback) => { const i = argv.indexOf(`--${name}`); return i === -1 ? fallback : argv[i + 1]; };
  const sdkRoot = get('sdk', process.env.DH_TS_SDK);
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = get('out', join(here, '..', 'reference'));
  const label = get('label', 'a');
  if (!sdkRoot || !outDir || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[a-z]$/u.test(label)) {
    throw new Error('usage: record.mjs --sdk <dir> --out <dir> --label a|b [--ts-sha <40hex>] (--sdk or env DH_TS_SDK required)');
  }
  mkdirSync(outDir, { recursive: true });
  const inventoryText = `${JSON.stringify(await loadInventory(sdkRoot, tsSha))}\n`;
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
      const expected = await observe(scenarioCase, api, family.doubles);
      const record = buildRecord(scenarioCase, family.name, expected, manual[scenarioCase.case] ?? null, tsSha);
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
