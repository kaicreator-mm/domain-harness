/** D04 thin TS reference recorder CLI (Issue #1976).
 *
 *   node python/tests/memory/ts/record.mjs --sdk <build-root> --out <dir> --label a|b
 *
 * `--sdk` is required (or set DH_TS_SDK); there is no machine-specific default. Uses A01's
 * `observe`, `buildRecord`, `toLine` from python/validation/oracle/ts/record.mjs. The inventory
 * text is composed locally from the frozen A01 reference inventory (same ts_sha baseline, same
 * TS public surface), so `loadInventory` is not re-run against the SDK catalog. After recording
 * both labels a and b run:
 *   PYTHONPATH=python/validation/oracle <python> -m dh_oracle.manifest \
 *     --reference python/tests/memory/reference --whitelist python/tests/memory/ts/doubles.json
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { extraModules, scenarios } from './scenarios.mjs';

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
  return `${JSON.stringify({ ...frozen, ts_sha: tsSha })}\n`;
}

async function loadApi(sdkRoot) {
  const root = toNativePath(sdkRoot);
  const dist = join(root, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  for (const name of extraModules) {
    Object.assign(api, await import(pathToFileURL(join(dist, `${name}.js`)).href));
  }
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
    throw new Error('usage: record.mjs --sdk <dir> --out <dir> [--label a|b] [--ts-sha <40hex>] (or DH_TS_SDK)');
  }
  mkdirSync(outDir, { recursive: true });
  const inventoryText = loadInventory(tsSha);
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
  const prev = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8')) : {};
  const manifest = {
    protocol: 'dh-oracle/manifest/v1',
    ts_sha: tsSha,
    inventory_sha256: sha256(inventoryText),
    records: { ...(prev.records ?? {}), [label]: { file: `ts-record-${label}.jsonl`, sha256: sha256(text), cases: lines.length } },
    env: { ...(prev.env ?? {}), [label]: env },
    families,
  };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
