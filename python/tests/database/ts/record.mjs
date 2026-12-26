// Thin CLI recorder for B05 database TS reference records.
//
//   node python/tests/database/ts/record.mjs --out <dir> --label a|b \
//     [--sdk /d/xDev/_tmp/dh-py010-tsref/src] [--ts-sha 7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5]
//
// Uses the shared oracle observe/buildRecord/toLine protocol helpers. `--sdk` defaults to
// /d/xDev/_tmp/dh-py010-tsref/src (or DH_B05_SDK_ROOT) and `ts_sha` defaults to the frozen TS SHA.

import { mkdirSync, writeFileSync } from 'node:fs';
import { join, resolve, isAbsolute } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';

const DEFAULT_SDK = '/d/xDev/_tmp/dh-py010-tsref/src';
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';

function winPath(p) {
  return p.replace(/^\/([a-zA-Z])\/(.*)$/u, '$1:/$2');
}

export async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const sdkRoot = winPath(get('sdk', process.env.DH_B05_SDK_ROOT || DEFAULT_SDK));
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = resolve(get('out', ''));
  const label = get('label', 'a');
  if (!outDir || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[a-z]$/u.test(label)) {
    throw new Error('usage: record.mjs --out <dir> --label a|b [--sdk <dir>] [--ts-sha <40hex>]');
  }
  process.env.DH_B05_SDK_ROOT = sdkRoot;

  const distDir = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(distDir, 'index.js')).href) };
  // Internal (non-root) durable connection helpers used by durable-contract consumers:
  api.durableContract = await import(pathToFileURL(join(distDir, 'durable-contract.js')).href);

  const { scenarios } = await import('./scenarios.mjs');
  mkdirSync(outDir, { recursive: true });
  const lines = [];
  const seen = new Set();
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const expected = await observe(scenarioCase, api, family.doubles);
      const record = buildRecord(scenarioCase, family.name, expected, scenarioCase.manual ?? null, tsSha);
      lines.push(toLine(record));
    }
  }
  const text = lines.join('');
  const outFile = join(outDir, `ts-record-${label}.jsonl`);
  writeFileSync(outFile, text, { encoding: 'utf8' });
  const sha256 = createHash('sha256').update(Buffer.from(text, 'utf8')).digest('hex');
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, sha256, out: outFile }));
  return { cases: lines.length, sha256 };
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
