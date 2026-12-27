/** Thin W02 reference recorder CLI (Issue #1968, prep stage).
 *
 *   node python/tests/session/ts/record.mjs --sdk <ts-root> --out <dir> --label a|b [--ts-sha <40hex>]
 *   (--sdk 必填，或环境变量 DH_TS_SDK；没有本机默认路径)
 *
 * Reuses A01's `observe`, `buildRecord`, `toLine` from validation/oracle/ts/record.mjs against
 * the fixed TS build. The api object is dist/index.js merged with dist/native-workflow-composition.js
 * (borrowWorkflowScope and friends are needed by the session-resource/session-runtime families).
 * `loadInventory` is defined locally because A01's record.mjs does not export it; the resulting
 * inventory.json and its manifest entry follow the B03 query module layout. After recording both
 * labels a and b run:
 *   PYTHONPATH=python/validation/oracle python -m dh_oracle.manifest \
 *     --reference python/tests/session/reference --whitelist python/tests/session/ts/doubles.json
 */

import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios, extraModules } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const EXPECTED = { total: 206, values: 49, types: 157 };
const sha256 = (data) => createHash('sha256').update(data).digest('hex');
const env = { node: process.version, platform: process.platform, arch: process.arch };

/** Convert Git-Bash style /d/... paths to Windows drive paths for Node on win32. */
function toNativePath(p) {
  if (process.platform === 'win32' && /^\/[a-zA-Z]\//u.test(p)) {
    return `${p[1].toUpperCase()}:${p.slice(2)}`;
  }
  return p;
}

async function loadInventory(sdkRoot, tsSha) {
  const catalog = await import(pathToFileURL(join(toNativePath(sdkRoot), 'scripts', 'sdk-capability-catalog.mjs')).href);
  const rows = catalog.inventory(join(toNativePath(sdkRoot), 'packages', 'domain-harness', 'src', 'index.ts'));
  const values = rows.filter((row) => row.form !== 'type').length;
  const types = rows.length - values;
  if (rows.length !== EXPECTED.total || values !== EXPECTED.values || types !== EXPECTED.types) {
    throw new Error(`INVENTORY_COUNTS ${rows.length}/${values}/${types}`);
  }
  return { protocol: 'dh-oracle/inventory/v1', ts_sha: tsSha, source: 'src', exports: rows };
}

async function loadApi(sdkRoot) {
  const dist = join(toNativePath(sdkRoot), 'packages', 'domain-harness', 'dist');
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
  // `--sdk` 必填（或环境变量 DH_TS_SDK）；不再携带任何本机默认路径。
  const sdkRoot = get('sdk', process.env.DH_TS_SDK || '');
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = toNativePath(get('out', join(here, '..', 'reference')));
  const label = get('label', 'a');
  if (!sdkRoot || !outDir || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[a-z]$/u.test(label)) {
    console.error('usage: record.mjs --sdk <ts-root> [--out <dir>] [--label a|b] [--ts-sha <40hex>]');
    process.exit(1);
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
  const orphan = Object.keys(manual).filter((name) => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);
  const text = lines.join('');
  writeFileSync(join(outDir, 'inventory.json'), inventoryText);
  writeFileSync(join(outDir, `ts-record-${label}.jsonl`), text);

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, inventory_sha256: sha256(inventoryText), records: {}, families: {} };
  // families 必须在每次录制时按本次场景运行重算并写入，不能沿用 manifest 里的旧值：
  // 旧实现「manifest 存在即跳过」让重录（B″/D′）残留了首轮 160 条的 6 族映射，与 176 条
  // 记录的实际族直方图矛盾（RV2-W02-2）。dh_oracle.manifest 只重算 equal/manual_total/
  // manual_mismatch 三个汇总键，不会修正 families，所以只能在这里保证它新鲜。
  manifest.families = families;
  manifest.records[label] = { file: `ts-record-${label}.jsonl`, sha256: sha256(text), cases: lines.length };
  manifest.env = { ...(manifest.env ?? {}), [label]: env };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
