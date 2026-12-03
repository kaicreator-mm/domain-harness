/** 0.11.8 T02 A4 focused actual Consumer witness. No model or effect qualification. */
import assert from 'node:assert/strict';
import { InteractionElement } from '@kaicreator/domain-harness';
import { openCatalogDemo, demoIsbn, demoRevision } from './catalog-demo-environment.js';
import { runCatalogReasoning } from './catalog-reasoning.js';
import type { CatalogDiagnosticManifest } from './catalog-diagnostic-manifest.js';

const env=await openCatalogDemo();
try {
  const manifests:CatalogDiagnosticManifest[]=[];
  let entered=0;
  const result=await runCatalogReasoning(env.catalog,{isbn:demoIsbn,revision:demoRevision,budgetCents:4000},{
    interaction:new InteractionElement({onPrompt:()=>{throw Error('UNEXPECTED_INTERACTION');}}),
    current:()=>true,
    topology:'fixed',
    reserve:async()=>{entered++;throw Error('UNEXPECTED_EFFECT_BOUNDARY');},
    diagnostic:m=>manifests.push(m),
  });
  assert.equal(result.status,'ASK');
  if(result.status==='COMPLETE')throw Error('UNEXPECTED_COMPLETE');
  assert.equal(result.reason.code,'BOOK_INPUT_REQUIRED');
  assert.equal(entered,0);
  assert.equal(manifests.length,1);
  const manifest=manifests[0]!;
  assert.equal(manifest.businessOutcome.workflowStatus,'ASK');
  assert.equal(manifest.businessOutcome.reasonCode,'BOOK_INPUT_REQUIRED');
  assert.equal(manifest.businessOutcome.planValidation,'UNKNOWN');
  assert.equal(manifest.businessOutcome.reservationBoundary,'NOT_ENTERED');
  assert.equal(manifest.businessOutcome.reservationOutcome,'NOT_REACHED');
  assert.equal(manifest.businessOutcome.effectOutcome,'NONE');
  assert.equal(manifest.invocations.length,0);
  assert.ok(manifest.execution.runRefs.length>0);
  assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  console.log(JSON.stringify({status:'CATALOG_EARLY_ASK_EVIDENCE_PASS_SCOPED',actualOutcome:result.status,effectBoundaryEntries:entered,effects:0,manifest:manifest.businessOutcome}));
} finally {
  await env.close();
}
