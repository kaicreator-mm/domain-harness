/** B04 TS reference recorder CLI (thin wrapper around A01's oracle recorder primitives).
 *
 * Usage (Node 22):
 *   node python/tests/expression/ts/record.mjs --sdk <dir> --out <dir> --label a [--ts-sha <40hex>]
 * (`--sdk` is required, or set env DH_TS_SDK; there is no machine-local default.)
 *
 * Records only the scenario families exported from ./scenarios.mjs. Does not emit inventory.json
 * (A01 owns inventory). Run `python -m dh_oracle.manifest --reference <dir> --whitelist <doubles.json>`
 * afterwards to recompute equal/manual_total/manual_mismatch in manifest.json.
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const TS_SHA_RE = /^[0-9a-f]{40}$/u;
const LABEL_RE = /^[a-z]$/u;

const sha256 = data => createHash('sha256').update(data).digest('hex');

// Accept both Git Bash (/d/...) and native Windows (D:/...) paths on win32.
function platformPath(p) {
  if (process.platform === 'win32') {
    const m = /^\/([a-zA-Z])\/(.*)$/u.exec(p);
    if (m) return `${m[1].toUpperCase()}:/${m[2]}`;
  }
  return p;
}

export async function recordMain(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const sdkRoot = platformPath(get('sdk', process.env.DH_TS_SDK));
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = platformPath(get('out', ''));
  const label = get('label', 'a');
  if (!sdkRoot || !outDir || !TS_SHA_RE.test(tsSha) || !LABEL_RE.test(label)) {
    throw new Error('usage: record.mjs --sdk <dir> --out <dir> --label <a|b> [--ts-sha <40hex>] (--sdk or env DH_TS_SDK required)');
  }

  mkdirSync(outDir, { recursive: true });
  const distIndex = join(sdkRoot, 'packages', 'domain-harness', 'dist', 'index.js');
  const api = { ...await import(pathToFileURL(distIndex).href) };
  if (typeof api.BoundedExpressionElement !== 'function') {
    throw new Error('MISSING_BOUNDED_EXPRESSION_EXPORT');
  }

  const manualPath = fileURLToPath(new URL('../manual/expectations.json', import.meta.url));
  const manual = JSON.parse(readFileSync(manualPath, 'utf8'));
  const env = { node: process.version, platform: process.platform, arch: process.arch };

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
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, fileName), Buffer.from(text, 'utf8'));

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath)
    ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, records: {}, families };
  manifest.protocol = 'dh-oracle/manifest/v1';
  manifest.ts_sha = tsSha;
  delete manifest.inventory_sha256;
  manifest.records[label] = { file: fileName, sha256: sha256(Buffer.from(text, 'utf8')), cases: lines.length };
  manifest.families = families;
  manifest.env = { ...(manifest.env ?? {}), [label]: env };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');

  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(platformPath(process.argv[1])) === fileURLToPath(import.meta.url)) {
  recordMain().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
