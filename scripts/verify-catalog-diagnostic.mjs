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
  const captureEvidence = protocol === 'openai-chat' && topology === 'replace';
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
    const report = preflightCatalogEvidence(record.manifest, record.source);
    if (!report.analysisAllowed) throw new Error('CATALOG_EVIDENCE_PREFLIGHT_FAILED:' + JSON.stringify(report));
    if (!report.unresolved.includes('effective_model_profile_configuration_revision_or_digest_not_exposed')) {
      throw new Error('CATALOG_MODEL_PROFILE_GAP_NOT_PRESERVED:' + scenario);
    }
    const missingPin = preflightCatalogEvidence({ ...record.manifest, packagePin: undefined }, record.source);
    if (missingPin.analysisAllowed || !missingPin.blockers.includes('exact_package_pin_missing_or_invalid')) {
      throw new Error('CATALOG_MISSING_PACKAGE_PIN_NOT_REJECTED:' + scenario);
    }
    const missingPrompt = preflightCatalogEvidence({
      ...record.manifest,
      assets: record.manifest.assets.filter(item => item.assetKind !== 'Prompt'),
    }, record.source);
    if (missingPrompt.analysisAllowed || !missingPrompt.blockers.includes('prompt_asset_not_bound_to_invocation')) {
      throw new Error('CATALOG_MISSING_PROMPT_ASSET_NOT_REJECTED:' + scenario);
    }
    const noSource = preflightCatalogEvidence(record.manifest);
    if (noSource.analysisAllowed || noSource.verifiedFacts.length) throw Error('UNTRUSTED_SOURCE_ACCEPTED');
    const forgedPin = preflightCatalogEvidence({...record.manifest, packagePin:'git:'+'0'.repeat(40)}, record.source);
    if(forgedPin.analysisAllowed) throw Error('FORGED_PIN_ACCEPTED');
    const changedDigest = JSON.parse(JSON.stringify(record.manifest));
    changedDigest.invocations[0].requestDigest='0'.repeat(64);
    if(preflightCatalogEvidence(changedDigest,record.source).analysisAllowed) throw Error('FORGED_DIGEST_ACCEPTED');
    const changedRefs = JSON.parse(JSON.stringify(record.manifest));
    changedRefs.invocations[0].observationRefs=['missing/source/0'];
    if(preflightCatalogEvidence(changedRefs,record.source).analysisAllowed) throw Error('UNRESOLVED_SOURCE_ACCEPTED');
    const changedTool = JSON.parse(JSON.stringify(record.manifest));
    changedTool.toolExecutions[0].occurrenceRef='unrelated';
    if(preflightCatalogEvidence(changedTool,record.source).analysisAllowed) throw Error('UNRELATED_TOOL_ACCEPTED');
    if(scenario==='revoked'){
      const forged = JSON.parse(JSON.stringify(record.manifest));
      forged.businessOutcome.effectOutcome='NONE';
      if(preflightCatalogEvidence(forged,record.source).analysisAllowed) throw Error('UNKNOWN_EFFECT_PROMOTED');
    }
    console.log(JSON.stringify({ status: 'PASS_EVIDENCE_PREFLIGHT', scenario, report }));
  }
}
console.log(JSON.stringify({ status: 'PASS_CATALOG_DIAGNOSTIC_MATRIX', cases: cases.length, liveProvider: false }));
