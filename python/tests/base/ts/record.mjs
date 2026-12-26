/** A02 base thin TS reference recorder (PROTOCOL.md §7).
 *
 * Usage (from worktree root, Node 22 — two independent processes for a and b):
 *   node python/tests/base/ts/record.mjs --out <dir> --label a|b [--sdk <dir>] [--ts-sha <40hex>]
 *
 * Reuses A01's `observe`, `buildRecord`, `toLine` from validation/oracle/ts/record.mjs
 * (python/tests/base/ts/ sits exactly as deep as python/tests/<module>/ts/, so the relative import
 * is three levels up, same as the module-task recorders). The probes only call the ECMAScript
 * language builtin String(number), so no SDK dist module is loaded and no inventory.json is written;
 * `--sdk` is accepted for the same command shape as the other module-task recorders but never read
 * (the argument is ignored).
 * Manual expectations come from ../manual/expectations.json (committed before the first run,
 * PROTOCOL §7.3); comparison against the recorded observations is done by `python -m dh_oracle.manifest`.
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
/** Fixed TS checkout the Python port references (same commit as the A01 oracle records). */
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const sha256 = data => createHash('sha256').update(data).digest('hex');
const env = { node: process.version, platform: process.platform, arch: process.arch };

export async function main(argv = process.argv) {
  const get = (name, fallback) => { const i = argv.indexOf(`--${name}`); return i === -1 ? fallback : argv[i + 1]; };
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = get('out', join(here, '..', 'reference'));
  const label = get('label', 'a');
  if (!/^[0-9a-f]{40}$/u.test(tsSha) || !outDir || !/^[a-z]$/u.test(label)) {
    throw new Error('usage: record.mjs [--out <dir>] [--label a|b] [--sdk <dir>] [--ts-sha <40hex>]');
  }
  mkdirSync(outDir, { recursive: true });
  const manualPath = join(here, '..', 'manual', 'expectations.json');
  const manual = existsSync(manualPath) ? JSON.parse(readFileSync(manualPath, 'utf8')) : {};

  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const expected = await observe(scenarioCase, {});
      const record = buildRecord(scenarioCase, family.name, expected, manual[scenarioCase.case] ?? null, tsSha);
      families[family.name] = (families[family.name] ?? 0) + 1;
      lines.push(toLine(record));
    }
  }
  const orphan = Object.keys(manual).filter(name => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);
  const text = lines.join('');
  writeFileSync(join(outDir, `ts-record-${label}.jsonl`), text);

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath) ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, records: {}, families };
  manifest.records[label] = { file: `ts-record-${label}.jsonl`, sha256: sha256(text), cases: lines.length };
  manifest.env = { ...(manifest.env ?? {}), [label]: env };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`);
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
