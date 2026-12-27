/** Thin CLI recorder for N01 (Issue #1972) external-workflow scenarios against the fixed TS
 * reference build. PREP phase of python v0.1.0: only scenarios, doubles, manual expectations and
 * the reference records live here; no Python implementation yet.
 *
 * Usage (Node 22, two separate processes must produce byte-identical files):
 *   node python/tests/external/ts/record.mjs --out python/tests/external/reference --label a \
 *     --sdk <ts-reference-root>
 *   ... --label b
 *
 * Options:
 *   --out <dir>       output directory (required)
 *   --label <a|b>     run label, one letter (required)
 *   --sdk <dir>       TS reference root containing packages/domain-harness/dist (required; falls
 *                     back to env DH_TS_SDK). No machine-specific default is built in.
 *   --ts-sha <40hex>  recorded TS commit sha (default 7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5)
 *
 * Delegates observation/digest/line encoding to validation/oracle/ts/record.mjs and writes
 * inventory.json composed from the frozen A01 reference inventory (same baseline, same TS public
 * surface), matching the I01 pattern. inventory.json must not be re-recorded per label: it is
 * identical for both labels and written once, before the records.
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

function winPath(p) {
  const m = /^\/([a-zA-Z])\/(.*)$/u.exec(p);
  return m ? `${m[1].toUpperCase()}:/${m[2]}` : p;
}

/** Frozen A01 inventory (same ts_sha baseline, same TS public surface). */
function loadInventory(tsSha) {
  const frozenPath = join(here, '..', '..', '..', 'validation', 'oracle', 'reference', 'inventory.json');
  const frozen = JSON.parse(readFileSync(frozenPath, 'utf8'));
  if (frozen.ts_sha !== tsSha) throw new Error(`INVENTORY_TS_SHA ${frozen.ts_sha}`);
  return { ...frozen, ts_sha: tsSha };
}

/** The API surface N01 scenarios need: the root exports plus the modules that carry them and
 * their collaborators (HttpElement for the HTTP transport, StandardWorkflowSession for sessions). */
async function loadApi(sdkRoot) {
  const dist = join(sdkRoot, 'packages', 'domain-harness', 'dist');
  const modules = ['index.js', 'standard-http.js', 'standard-external-workflow.js', 'standard-workflow-http.js', 'native-workflow-composition.js'];
  const api = {};
  for (const name of modules) Object.assign(api, await import(pathToFileURL(join(dist, name)).href));
  return api;
}

async function main(argv = process.argv) {
  const get = (name, fallback) => {
    const i = argv.indexOf(`--${name}`);
    return i === -1 ? fallback : argv[i + 1];
  };
  const outArg = get('out', null);
  const label = get('label', null);
  const sdkArg = get('sdk', process.env.DH_TS_SDK ?? null);
  const tsSha = get('ts-sha', DEFAULT_TS_SHA);
  if (!outArg || !label || !/^[a-z]$/u.test(label) || !sdkArg || !/^[0-9a-f]{40}$/u.test(tsSha)) {
    throw new Error('usage: record.mjs --out <dir> --label <a|b> --sdk <dir> [--ts-sha <40hex>] (--sdk may come from env DH_TS_SDK)');
  }
  const outDir = resolve(winPath(outArg));
  const sdkRoot = resolve(winPath(sdkArg));
  mkdirSync(outDir, { recursive: true });

  const inventoryText = `${JSON.stringify(loadInventory(tsSha))}\n`;
  writeFileSync(join(outDir, 'inventory.json'), inventoryText, 'utf8');
  const api = await loadApi(sdkRoot);

  const manualPath = fileURLToPath(new URL('../manual/expectations.json', import.meta.url));
  const manual = existsSync(manualPath) ? JSON.parse(readFileSync(manualPath, 'utf8')) : {};

  const lines = [];
  const seen = new Set();
  const families = {};
  for (const family of scenarios) {
    for (const scenarioCase of family.cases) {
      if (seen.has(scenarioCase.case)) throw new Error(`DUPLICATE_CASE ${scenarioCase.case}`);
      seen.add(scenarioCase.case);
      const expected = await observe(scenarioCase, api, {});
      const record = buildRecord(scenarioCase, family.name, expected, manual[scenarioCase.case] ?? null, tsSha);
      families[family.name] = (families[family.name] ?? 0) + 1;
      lines.push(toLine(record));
    }
  }
  const orphan = Object.keys(manual).filter(name => !seen.has(name));
  if (orphan.length) throw new Error(`MANUAL_CASE_UNKNOWN ${orphan.join(',')}`);

  const text = lines.join('');
  const fileName = `ts-record-${label}.jsonl`;
  writeFileSync(join(outDir, fileName), text, 'utf8');

  const manifestPath = join(outDir, 'manifest.json');
  const manifest = existsSync(manifestPath)
    ? JSON.parse(readFileSync(manifestPath, 'utf8'))
    : { protocol: 'dh-oracle/manifest/v1', ts_sha: tsSha, inventory_sha256: sha256(inventoryText), records: {} };
  manifest.records[label] = { file: fileName, sha256: sha256(Buffer.from(text, 'utf8')), cases: lines.length };
  manifest.families = families;
  manifest.env = { ...(manifest.env ?? {}), [label]: { node: process.version, platform: process.platform, arch: process.arch } };
  writeFileSync(manifestPath, `${JSON.stringify(manifest, null, 2)}\n`, 'utf8');
  console.log(JSON.stringify({ status: 'RECORDED', label, cases: lines.length, families }));
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch(error => { console.error(error?.stack ?? String(error)); process.exit(1); });
}
