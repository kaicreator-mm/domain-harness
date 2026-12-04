import assert from 'node:assert/strict';
import {mkdtemp,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {proposeAsset} from './live-model.js';
import {asRecord,budgetAsset,budgetStore,consumeBudget,demand,evaluatePrice,generatedBudget,observedQuotes,priceAsset,priceStore,quoteCheck,selected,verifyBudget,verifyPrice} from './asset-business.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';

const head=process.env.DH_SOURCE_HEAD;
assert.ok(head&&/^[a-f0-9]{40}$/u.test(head));
const dir=await mkdtemp(join(tmpdir(),'dh-live-evolution-'));
const env=await openCatalogDemo();
const report:Record<string,unknown>={schema:'business-evolution/v1',sourceHead:head,scope:'isolated synthetic business, not production adoption'};
try{
  // V4: the actual provider generates new reusable content, not a pre-authored equivalent formula.
  const observations=await observedQuotes(env,[demand(2,4000),demand(3,5000)]);
  const v4=await proposeAsset('budget-content','Generate a new reusable read-only arithmetic expression for the remaining budget after a verified Catalog quote. Return only JSON {"expression": <AST>}. Inputs are unitPriceCents, quantity, budgetCents. Allowed AST nodes: {"op":"get","path":["inputName"]}, {"op":"literal","value":number}, {"op":"add"|"sub"|"mul"|"div","args":[node,node]}. No calls, side effects, or executable text. Use the actual observed quote context; do not hardcode specific amounts.',{goal:'Reusable remaining-budget content',observations:observations.map(r=>({input:r.input,facts:r.facts,terminal:r.terminal,guard:r.guard?.status}))});
  report.v4={invocation:v4,observations};
  if(v4.result.status!=='COMPLETE')throw Error('V4_PROVIDER_'+v4.result.status);
  const generated=generatedBudget(v4.result.json);assert.ok(generated,'V4_GENERATED_SCHEMA');
  const budget=budgetStore(join(dir,'budget'));
  const base=await budget.store(budgetAsset('1','native-catalog/'+demoRevision,{kind:'native'}));
  const candidate=await budget.store(budgetAsset('2',v4.result.requestId,generated));
  assert.notEqual(base,candidate);
  const initial={activeRef:base,baselineRef:base};
  const verify=(a:Parameters<typeof verifyBudget>[2])=>verifyBudget(env,budget,a,[demand(1,2000),demand(4,6000)]);
  assert.equal((await budget.adopt(initial,candidate,verify,()=>false,()=>true)).status,'REJECT');
  const adopted=selected(await budget.adopt(initial,candidate,verify,()=>true,()=>true));
  const changed=demand(5,8000);
  env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[1300,'shop-a',demoRevision,demoIsbn]));
  const future=await consumeBudget(env,budget,adopted.activeRef,changed);
  assert.equal(future.status,'COMPLETE');if(future.status!=='COMPLETE')throw Error('V4_FUTURE');
  assert.equal(future.value.remainingCents,1500);
  assert.equal(future.value.quote.totalCents,6500);
  const refused=await consumeBudget(env,budget,adopted.activeRef,demand(5,5000));
  assert.equal(refused.status,'REJECT');
  const rollback=selected(await budget.rollback(adopted,verify,()=>true,()=>true));
  const afterRollback=await consumeBudget(env,budget,rollback.activeRef,changed);
  assert.equal(afterRollback.status,'COMPLETE');if(afterRollback.status!=='COMPLETE')throw Error('V4_ROLLBACK');
  assert.equal(afterRollback.value.remainingCents,1500);
  report.v4={invocation:v4,observations,generated,base,candidate,adopted,changed,future,refused,rollback,afterRollback,unauthorizedDenied:true};

  // V5: reproduce E06's actual same-source price defect in two separate tasks.
  // Independent reference is the existing author-defined synthetic price authority, not the defective SQLite row.
  const authority={unitCents:1200,sourceRef:'E06-independent-fixture-authority/book-a/price-v1'};
  const prices=priceStore(join(dir,'price'));
  const knownGood=await prices.store(priceAsset('1',authority.sourceRef,1200,authority.sourceRef));
  const defective=await prices.store(priceAsset('2','E06-intentional-defect',800,'defective-price-source'));
  const initialPrice={activeRef:defective,baselineRef:knownGood};
  const diagnosticInputs=[demand(2,4000),demand(3,4000)];
  const before=await evaluatePrice(await prices.read(defective),diagnosticInputs);
  assert.ok(before.rows.every(r=>r.guard?.status==='COMPLETE'&&!quoteCheck(r,authority.unitCents)));
  assert.equal(new Set(before.rows.map(r=>r.runId)).size,2);
  const diagnosis=await proposeAsset('price-hypotheses','Propose competing causal hypotheses for two quote failures. Return only JSON {"hypotheses":[{"asset":"Knowledge.price|Rule.calculation|Context|Model|Other","evidenceRef":"runId","check":"a discriminating check"}]}. Give at least two distinct hypotheses, with actual run references. Do not authorize any repair or assert a final cause.',{
    goal:'Identify shared cause of inconsistent Catalog quote totals',observations:before.rows,independentReference:authority,assetRef:defective});
  report.v5={before,diagnosis};
  if(diagnosis.result.status!=='COMPLETE')throw Error('V5_PROVIDER_'+diagnosis.result.status);
  const h=asRecord(diagnosis.result.json)?.hypotheses;
  assert.ok(Array.isArray(h)&&h.length>=2&&h.length<=12,'V5_COMPETING_HYPOTHESES');
  const rows=h.map(asRecord);
  assert.ok(rows.every(r=>r&&typeof r.asset==='string'&&typeof r.check==='string'&&before.rows.some(b=>b.runId===r.evidenceRef)),'V5_HYPOTHESES_SOURCE');
  assert.ok(new Set(rows.map(r=>r?.asset)).size>=2,'V5_DISTINCT_CAUSES');
  // Discriminating deterministic check: the observed arithmetic is correct for its actual wrong source;
  // same-source Guard is not independent evidence, and budget changes do not repair the unit price.
  const checks=before.rows.map(r=>{
    assert.equal(r.terminal.status,'COMPLETE');if(r.terminal.status!=='COMPLETE')throw Error('V5_BEFORE');
    const actualPrice=r.facts[0]!.price;
    return {runId:r.runId,sourceRef:defective,observedPrice:actualPrice,referencePrice:authority.unitCents,
      arithmeticMatchesObserved:r.terminal.value.totalCents===actualPrice*r.input.quantity,
      independentTotal:authority.unitCents*r.input.quantity,observedTotal:r.terminal.value.totalCents,guard:r.guard?.status};
  });
  assert.ok(checks.every(c=>c.arithmeticMatchesObserved&&c.observedPrice!==c.referencePrice&&c.observedTotal!==c.independentTotal));
  const wrongAlternative=await prices.store(priceAsset('3','unchanged-defective-price',800,authority.sourceRef));
  const validationInputs=[...diagnosticInputs,demand(4,4000)];
  const verifyRepair=(a:Parameters<typeof verifyPrice>[0])=>verifyPrice(a,validationInputs,authority);
  assert.equal((await prices.adopt(initialPrice,wrongAlternative,verifyRepair,()=>true,()=>true)).status,'REJECT');
  const repaired=await prices.store(priceAsset('4',diagnosis.result.requestId,authority.unitCents,authority.sourceRef));
  assert.equal((await prices.adopt(initialPrice,repaired,verifyRepair,()=>false,()=>true)).status,'REJECT');
  const corrected=selected(await prices.adopt(initialPrice,repaired,verifyRepair,()=>true,()=>true));
  const after=await evaluatePrice(await prices.read(corrected.activeRef),[...validationInputs,demand(1,1800)]);
  assert.ok(after.rows.every(r=>quoteCheck(r,authority.unitCents)));
  assert.equal(after.rows[2]!.terminal.status,'REJECT');
  const restored=selected(await prices.rollback(corrected,verifyRepair,()=>true,()=>true));
  const restoredResult=await evaluatePrice(await prices.read(restored.activeRef),[demand(5,7000)]);
  assert.ok(restoredResult.rows.every(r=>quoteCheck(r,authority.unitCents)));
  assert.deepEqual(before.effects,{stock:5,version:0,effects:0});assert.deepEqual(after.effects,before.effects);
  report.v5={before,diagnosis,checks,rootCause:'Knowledge.price',authority,knownGood,defective,repaired,wrongAlternative,corrected,after,restored,restoredResult,
    rejectedAlternative:true,unauthorizedDenied:true,validRefusalPreserved:true,feedbackRef:corrected.feedbackRef};
  assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  report.status='LIVE_BUSINESS_EVOLUTION_PASS_SCOPED';
  report.evidenceDigest=evidenceDigest({v4:{candidate,validation:adopted.feedbackRef},v5:{repaired,validation:corrected.feedbackRef}});
  console.log(JSON.stringify({status:report.status,sourceHead:head,v4:{candidate,remainingCents:future.value.remainingCents,rollback:rollback.activeRef},v5:{beforeWrong:checks.length,afterCorrect:after.rows.length,rootCause:'Knowledge.price',repaired,rollback:restored.activeRef},effects:0,modelCalls:2}));
}finally{
  const path=process.env.DH_EVOLUTION_EVIDENCE_OUT;
  if(path)await writeFile(path,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
  await env.close();await rm(dir,{recursive:true,force:true});
}
