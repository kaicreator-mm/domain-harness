// Thin CLI recorder for B02 structured-files TS reference (PROTOCOL.md §4, §7).
//
// Usage (Node 22):
//   node python/tests/files/ts/record.mjs --sdk /d/xDev/_tmp/dh-py010-tsref/src --out python/tests/files/reference --label a
//   node python/tests/files/ts/record.mjs --sdk /d/xDev/_tmp/dh-py010-tsref/src --out python/tests/files/reference --label b
//
// Delegates observe/buildRecord/toLine to python/validation/oracle/ts/record.mjs (read-only import).
// Does not touch python/validation/oracle/reference/. Only writes --out.

import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

export const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
export const DEFAULT_SDK = '/d/xDev/_tmp/dh-py010-tsref/src';

const sha256Hex = (buf) => createHash('sha256').update(buf).digest('hex');

function normalizeLocalPath(p) {
  if (process.platform === 'win32') {
    const m = /^\/([a-zA-Z])\/(.*)$/.exec(p);
    if (m) return `${m[1].toUpperCase()}:/${m[2]}`;
  }
  return p;
}

export async function loadApi(sdkRoot) {
  const dist = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  // standard-files.ts lives in its own dist module as well as root index exports
  Object.assign(api, await import(pathToFileURL(join(dist, 'standard-files.js')).href));
  return api;
}

export async function recordAll(sdkRoot, tsSha) {
  const api = await loadApi(sdkRoot);
  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const expected = await observe(scenarioCase, api, family.doubles ?? {});
      const manual = scenarioCase.manual ?? null;
      const record = buildRecord(scenarioCase, family.name, expected, manual, tsSha);
      families[family.name] = (families[family.name] ?? 0) + 1;
      lines.push(toLine(record));
    }
  }
  return { text: lines.join(''), families };
}

export async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const sdkRoot = normalizeLocalPath(get('sdk', process.env.DH_TS_SDK ?? DEFAULT_SDK));
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = resolve(normalizeLocalPath(get('out', fileURLToPath(new URL('../reference/', import.meta.url)))));
  const label = get('label', 'a');
  if (!sdkRoot || !/^[0-9a-f]{40}$/.test(tsSha) || !/^[a-z]$/.test(label)) {
    throw new Error('usage: record.mjs [--sdk <dir>] [--ts-sha <40hex>] --out <dir> [--label a|b]');
  }
  mkdirSync(outDir, { recursive: true });
  const { text, families } = await recordAll(sdkRoot, tsSha);
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, fileName), text, { encoding: 'utf8' });

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath)
    ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, families, records: {} };
  manifest.ts_sha = tsSha;
  manifest.families = families;
  manifest.records[label] = { file: fileName, sha256: sha256Hex(Buffer.from(text, 'utf8')), cases: text === '' ? 0 : text.split('\n').length - 1 };
  const aPath = join(outDir, 'ts-record-a.jsonl');
  const bPath = join(outDir, 'ts-record-b.jsonl');
  if (existsSync(aPath) && existsSync(bPath)) {
    manifest.equal = readFileSync(aPath).equals(readFileSync(bPath));
  }
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, { encoding: 'utf8' });
  const summary = { status: 'RECORDED', label, cases: manifest.records[label].cases, sha256: manifest.records[label].sha256 };
  console.log(JSON.stringify(summary));
  return summary;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => {
    console.error(error?.stack ?? String(error));
    process.exit(1);
  });
}
