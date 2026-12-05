/** Reconsume actual, pinned live provider output in a separate process. No provider replay. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,readFile,rm,writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {asRecord,budgetAsset,budgetStore,consumeBudget,demand,evaluatePrice,generatedBudget,priceAsset,priceStore,quoteCheck,selected,verifyBudget,verifyPrice} from './asset-business.js';
import type {PriceContent} from './asset-business.js';
import type {Asset,Selection} from './candidate.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';

const [path,sha]=process.argv.slice(2);
assert.ok(path&&sha&&/^[a-f0-9]{64}$/u.test(sha));
const bytes=await readFile(path);
assert.equal(createHash('sha256').update(bytes).digest('hex'),sha);
const source=asRecord(JSON.parse(bytes.toString()));
assert.ok(source&&source.status==='LIVE_BUSINESS_EVOLUTION_PASS_SCOPED'&&typeof source.sourceHead==='string');
const v4=asRecord(source.v4),v5=asRecord(source.v5);
assert.ok(v4&&v5);
const invocation=asRecord(v4.invocation),diagnosis=asRecord(v5.diagnosis);
const gen=asRecord(invocation?.result),diag=asRecord(diagnosis?.result);
assert.ok(invocation&&diagnosis&&gen?.status==='COMPLETE'&&diag?.status==='COMPLETE');
for(const i of [invocation,diagnosis]){
  assert.equal(evidenceDigest(i.request),i.requestDigest);
  assert.equal(evidenceDigest(i.profile),i.profileDigest);
  assert.ok(Array.isArray(i.observations)&&i.observations.length>=2);
}
assert.ok(typeof gen.requestId==='string'&&typeof diag.requestId==='string');
const content=generatedBudget(gen.json);
assert.ok(content);assert.deepEqual(content,v4.generated);
const authority=asRecord(v5.authority);
assert.ok(authority&&typeof authority.sourceRef==='string'&&Number.isSafeInteger(authority.unitCents)&&authority.unitCents===1200);
const known={sourceRef:authority.sourceRef,unitCents:1200};
const h=asRecord(diag.json)?.hypotheses;assert.ok(Array.isArray(h)&&h.length>=2);
const prior=asRecord(v5.before);
assert.ok(prior&&Array.isArray(prior.rows)&&prior.rows.length===2);
const beforeRows=prior.rows.map(asRecord);
assert.ok(beforeRows.every(r=>typeof r?.runId==='string'));
assert.ok(h.every(v=>beforeRows.some(r=>r?.runId===asRecord(v)?.evidenceRef)));
const dir=await mkdtemp(join(tmpdir(),'dh-evolution-archive-'));
const env=await openCatalogDemo();
const validationSources:unknown[]=[];
try{
  const budget=budgetStore(join(dir,'budget'));
  const baseAsset=budgetAsset('1','native-catalog/'+demoRevision,{kind:'native'});
  const generatedAsset=budgetAsset('2',gen.requestId,content);
  const base=await budget.store(baseAsset),candidate=await budget.store(generatedAsset);
  assert.equal(base,v4.base);assert.equal(candidate,v4.candidate);
  const initial:Selection={activeRef:base,baselineRef:base};
  await assert.rejects(budget.store({...generatedAsset,rootContract:'foreign'}),/ASSET_CONTRACT/);
  const verify=(a:typeof generatedAsset)=>verifyBudget(env,budget,a,[demand(1,2000),demand(4,6000)],s=>validationSources.push(s));
  assert.equal((await budget.adopt(initial,candidate,verify,()=>false,()=>true)).status,'REJECT');
  const adopted=selected(await budget.adopt(initial,candidate,verify,()=>true,()=>true));
  env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[1350,'shop-a',demoRevision,demoIsbn]));
  const future=await consumeBudget(env,budget,adopted.activeRef,demand(6,10000));
  assert.equal(future.status,'COMPLETE');
  if(future.status!=='COMPLETE')throw Error('BUDGET_FUTURE');
  assert.equal(future.value.remainingCents,1900);
  assert.equal(future.value.quote.totalCents,8100);
  assert.equal((await consumeBudget(env,budget,adopted.activeRef,demand(6,7000))).status,'REJECT');
  const rollback=selected(await budget.rollback(adopted,verify,()=>true,()=>true));
  assert.equal(rollback.activeRef,base);
  const prices=priceStore(join(dir,'prices'));
  const knownAsset=priceAsset('1',known.sourceRef,1200,known.sourceRef);
  const defectiveAsset=priceAsset('2','E06-intentional-defect',800,'defective-price-source');
  const repairedAsset=priceAsset('4',diag.requestId,known.unitCents,known.sourceRef);
  const good=await prices.store(knownAsset),bad=await prices.store(defectiveAsset),repaired=await prices.store(repairedAsset);
  assert.equal(good,v5.knownGood);assert.equal(bad,v5.defective);assert.equal(repaired,v5.repaired);
  await assert.rejects(prices.store({...repairedAsset,rootContract:'foreign'}),/ASSET_CONTRACT/);
  const verifyRepair=(a:Asset<PriceContent>)=>verifyPrice(a,[demand(2,4000),demand(3,4000),demand(4,4000)],known,s=>validationSources.push(s));
  const initialPrice:Selection={activeRef:bad,baselineRef:good};
  assert.equal((await prices.adopt(initialPrice,repaired,verifyRepair,()=>false,()=>true)).status,'REJECT');
  const corrected=selected(await prices.adopt(initialPrice,repaired,verifyRepair,()=>true,()=>true));
  const current=await evaluatePrice(await prices.read(corrected.activeRef),[demand(6,7500),demand(7,7500)]);
  assert.ok(current.rows.every(r=>quoteCheck(r,known.unitCents)));
  assert.equal(current.rows[0]?.terminal.status,'COMPLETE');assert.equal(current.rows[1]?.terminal.status,'REJECT');
  // D3: after repair, independently consume the exact original defective version in an isolated no-effect domain.
  const defectiveAfterRepair=await evaluatePrice(await prices.read(bad),[demand(2,4000),demand(3,4000)]);
  assert.ok(defectiveAfterRepair.rows.every(r=>r.terminal.status==='COMPLETE'&&r.guard?.status==='COMPLETE'&&!quoteCheck(r,known.unitCents)));
  assert.deepEqual(defectiveAfterRepair.rows.map(r=>r.terminal.status==='COMPLETE'?r.terminal.value.totalCents:null),[1600,2400]);
  assert.deepEqual(defectiveAfterRepair.effects,{stock:5,version:0,effects:0});
  const deniedOld=await prices.adopt(corrected,bad,verifyRepair,()=>true,()=>true);
  assert.equal(deniedOld.status,'REJECT');
  assert.equal(corrected.activeRef,repaired);
  const defectiveIsolation={oldRef:bad,newRef:repaired,repairFeedbackRef:corrected.feedbackRef,oldAsset:defectiveAfterRepair.asset,
    isolatedRuns:defectiveAfterRepair.rows,reference:known,deniedOld,activeRefUnchanged:corrected.activeRef,effects:defectiveAfterRepair.effects};
  const restored=selected(await prices.rollback(corrected,verifyRepair,()=>true,()=>true));
  assert.equal(restored.activeRef,good);
  assert.deepEqual(current.effects,{stock:5,version:0,effects:0});
  assert.deepEqual(env.owner.inspect('shop-a','book-a'),current.effects);
  const sourceRefs=new Set(validationSources.map(v=>{
    const row=asRecord(v);assert.ok(row&&typeof row.validationRef==='string');
    assert.equal(row.validationRef.split('/')[1],evidenceDigest(row.source));
    return row.validationRef;
  }));
  for(const ref of [adopted.feedbackRef,rollback.feedbackRef,corrected.feedbackRef,restored.feedbackRef])assert.ok(ref&&sourceRefs.has(ref));
  const record={status:'EVOLUTION_ARCHIVE_CONSUMPTION_PASS_SCOPED',sourceArchive:sha,sourceHead:source.sourceHead,
    modelCalls:0,foreignContractDenied:true,unauthorizedDenied:true,
    generatedAsset:{ref:candidate,asset:await budget.read(candidate)},repairedAsset:{ref:repaired,asset:await prices.read(repaired)},
    adopted,rollback,corrected,restored,validationSources,future,current,defectiveIsolation,effects:0};
  if(process.env.DH_EVOLUTION_REPLAY_OUT)await writeFile(process.env.DH_EVOLUTION_REPLAY_OUT,JSON.stringify(record,null,2)+'\n',{flag:'wx'});
  console.log(JSON.stringify({status:record.status,sourceArchive:sha,modelCalls:0,assetRefs:[candidate,repaired],validationSources:sourceRefs.size,
    futureRemaining:future.value.remainingCents,currentStatuses:current.rows.map(r=>r.terminal.status),effects:0}));
}finally{await env.close();await rm(dir,{recursive:true,force:true});}
