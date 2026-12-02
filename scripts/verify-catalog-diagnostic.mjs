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
  const result = spawnSync(process.execPath, [
    '--import', 'tsx',
    'examples/native-domain-app/combined/catalog-reasoning-verify.ts',
    protocol, scenario, topology,
  ], {
    env: { ...process.env, DH_CATALOG_FIXTURE_MODEL: '1', DH_CATALOG_DIAGNOSTIC_JSON: scenario === 'stale' || scenario === 'revoked' ? '1' : '0' },
    stdio: 'inherit',
  });
  if (result.error) throw result.error;
  if (result.status !== 0) {
    process.exitCode = result.status ?? 1;
    throw new Error('CATALOG_DIAGNOSTIC_CASE_FAILED:' + [protocol, scenario, topology].join('/'));
  }
}
console.log(JSON.stringify({ status: 'PASS_CATALOG_DIAGNOSTIC_MATRIX', cases: cases.length, liveProvider: false }));
