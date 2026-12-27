#!/usr/bin/env node
/** Thin CLI recorder for B06 `cli` scenarios (PROTOCOL.md §4, §7).
 *
 *   node python/tests/cli/ts/record.mjs --sdk <ts-build-root> --out <dir> --label a|b
 *
 * Uses A01's `observe`, `buildRecord`, `toLine` unchanged; merges `standard-cli.js` into `api` and
 * embeds `../manual/expectations.json`. Writes only `ts-record-<label>.jsonl` and `manifest.json`
 * (inventory.json is owned by A01's recorder and is not generated here).
 */
import { createHash } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { observe, buildRecord, toLine } from '../../../validation/oracle/ts/record.mjs';
import { scenarios } from './scenarios.mjs';

const here = dirname(fileURLToPath(import.meta.url));
const DEFAULT_SDK = 'D:/xDev/_tmp/dh-py010-tsref/src';
const DEFAULT_TS_SHA = '7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5';
const sha256 = data => createHash('sha256').update(data).digest('hex');

function nativePath(value) {
  if (process.platform === 'win32' && /^\/[a-zA-Z]\//u.test(value)) {
    return `${value[1].toUpperCase()}:/${value.slice(3)}`;
  }
  return value;
}

async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const sdkRoot = nativePath(get('sdk', DEFAULT_SDK));
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  const outDir = nativePath(get('out', ''));
  const label = get('label', '');
  if (!outDir || !/^[0-9a-f]{40}$/u.test(tsSha) || !/^[ab]$/u.test(label)) {
    throw new Error('usage: record.mjs [--sdk <dir>] --out <dir> --label a|b [--ts-sha <40hex>]');
  }

  const dist = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const api = { ...await import(pathToFileURL(join(dist, 'index.js')).href) };
  Object.assign(api, await import(pathToFileURL(join(dist, 'standard-cli.js')).href));

  const manual = JSON.parse(readFileSync(join(here, '..', 'manual', 'expectations.json'), 'utf8'));
  mkdirSync(outDir, { recursive: true });

  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      if (!Object.hasOwn(manual, scenarioCase.case)) throw new Error(`MANUAL_CASE_MISSING ${scenarioCase.case}`);
      const expected = await observe(scenarioCase, api, family.doubles);
      lines.push(toLine(buildRecord(scenarioCase, family.name, expected, manual[scenarioCase.case], tsSha)));
      families[family.name] = (families[family.name] ?? 0) + 1;
    }
  }
  const orphan = Object.keys(manual).filter(name => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);

  const text = lines.join('');
  writeFileSync(join(outDir, `ts-record-${label}.jsonl`), text, 'utf8');

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath)
    ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, records: {}, families: {} };
  manifest.ts_sha = tsSha;
  manifest.records[label] = { file: `ts-record-${label}.jsonl`, sha256: sha256(text), cases: lines.length };
  manifest.families = families;
  manifest.env = { ...(manifest.env ?? {}), [label]: { node: process.version, platform: process.platform, arch: process.arch } };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');
  process.stdout.write(`${JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families })}\n`);
}

if (process.argv[1] && resolve(nativePath(process.argv[1])) === fileURLToPath(import.meta.url)) {
  main().catch(error => { process.stderr.write(`${error?.stack ?? String(error)}\n`); process.exit(1); });
}
