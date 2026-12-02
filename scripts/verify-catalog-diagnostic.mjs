import { preflightCatalogEvidence } from './preflight-catalog-evidence.mjs';

import { spawnSync } from 'node:child_process';

const cases = [
  ['openai-chat', 'approve', 'replace'],
  ['openai-chat', 'approve', 'fixed'],
  ['openai-chat', 'approve', 'skip'],
  ['native', 'approve', 'replace'],
  ['openai-chat', 'decline', 'replace'],
  ['openai-chat', 'stale', 'replace'],
  ['openai-chat', 'revoked', 'replace'],
];

for (const [protocol, scenario, topology] of cases) {
  const captureEvidence = scenario === 'stale' || scenario === 'revoked';
  const result = spawnSync(process.execPath, [
    '--import', 'tsx',
    'examples/native-domain-app/combined/catalog-reasoning-verify.ts',
    protocol, scenario, topology,
  ], {
    env: { ...process.env, DH_CATALOG_FIXTURE_MODEL: '1', DH_CATALOG_DIAGNOSTIC_JSON: captureEvidence ? '1' : '0' },
    encoding: 'utf8',
    stdio: captureEvidence ? ['inherit', 'pipe', 'inherit'] : 'inherit',
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    process.exitCode = result.status ?? 1;
    throw new Error('CATALOG_DIAGNOSTIC_CASE_FAILED:' + [protocol, scenario, topology].join('/'));
  }
  if (captureEvidence) {
    const evidenceLine = result.stdout.split(/\r?\n/u).find(line => {
      try { return JSON.parse(line).status === 'CATALOG_DIAGNOSTIC_EVIDENCE'; } catch { return false; }
    });
    if (!evidenceLine) throw new Error('CATALOG_DIAGNOSTIC_EVIDENCE_MISSING:' + scenario);
    const record = JSON.parse(evidenceLine);
    const report = preflightCatalogEvidence(record.manifest);
    if (!report.analysisAllowed) throw new Error('CATALOG_EVIDENCE_PREFLIGHT_FAILED:' + JSON.stringify(report));
    console.log(JSON.stringify({ status: 'PASS_EVIDENCE_PREFLIGHT', scenario, report }));
  }
}
console.log(JSON.stringify({ status: 'PASS_CATALOG_DIAGNOSTIC_MATRIX', cases: cases.length, liveProvider: false }));
