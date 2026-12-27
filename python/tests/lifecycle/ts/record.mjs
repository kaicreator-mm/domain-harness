/** Thin TS reference recorder CLI for B01 lifecycle scenarios.
 *
 *   node python/tests/lifecycle/ts/record.mjs --sdk <dir> --out python/tests/lifecycle/reference --label a
 *
 * (`--sdk` is required, or set env DH_TS_SDK; there is no machine-local default.)
 *
 * Reuses observe / buildRecord / toLine from python/validation/oracle/ts/record.mjs. Only writes
 * ts-record-<label>.jsonl and updates manifest.json's per-label sha256/count fields; manifest summary
 * fields (`equal`, `manual_total`, `manual_mismatch`) are computed by `python -m dh_oracle.manifest`.
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';

function nativePath(p) {
  if (process.platform === 'win32') {
    const m = /^\/([a-zA-Z])\/(.*)$/.exec(p);
    if (m) return `${m[1].toUpperCase()}:/${m[2]}`;
  }
  return p;
}

const sha256 = (data) => createHash('sha256').update(data).digest('hex');

export async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const outDir = nativePath(get('out', ''));
  const label = get('label', 'a');
  const sdkRoot = nativePath(get('sdk', process.env.DH_TS_SDK));
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  if (!sdkRoot || !outDir || !/^[a-z]$/.test(label) || !/^[0-9a-f]{40}$/.test(tsSha)) {
    throw new Error('usage: record.mjs --sdk <dir> --out <dir> --label a|b [--ts-sha <40hex>] (--sdk or env DH_TS_SDK required)');
  }

  const distDir = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const api = {
    ...(await import(pathToFileURL(join(distDir, 'index.js')).href)),
    ...(await import(pathToFileURL(join(distDir, 'kernel-lifecycle.js')).href)),
  };
  if (typeof api.KernelLifecycle !== 'function') throw new Error('MISSING_KERNEL_LIFECYCLE');

  const manual = JSON.parse(readFileSync(join(here, '..', 'manual', 'expectations.json'), 'utf8'));
  mkdirSync(outDir, { recursive: true });

  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const timeoutMs = 15000;
      let timer;
      let expected;
      try {
        expected = await Promise.race([
          observe(scenarioCase, api, {}),
          new Promise((_, reject) => {
            timer = setTimeout(() => reject(new Error(`SCENARIO_TIMEOUT ${scenarioCase.case}`)), timeoutMs);
          }),
        ]);
      } finally {
        clearTimeout(timer);
      }
      const record = buildRecord(
        scenarioCase,
        family.name,
        expected,
        Object.hasOwn(manual, scenarioCase.case) ? manual[scenarioCase.case] : null,
        tsSha,
      );
      families[family.name] = (families[family.name] ?? 0) + 1;
      lines.push(toLine(record));
    }
  }
  const orphan = Object.keys(manual).filter((name) => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);

  const text = lines.join('');
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, fileName), text, 'utf8');

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath)
    ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, records: {}, families };
  manifest.records[label] = { file: fileName, sha256: sha256(text), cases: lines.length };
  manifest.families = families;
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');

  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
  return { cases: lines.length, families };
}

if (process.argv[1] && resolve(nativePath(process.argv[1])) === resolve(fileURLToPath(import.meta.url))) {
  main().catch((error) => {
    console.error(error?.stack ?? String(error));
    process.exit(1);
  });
}
