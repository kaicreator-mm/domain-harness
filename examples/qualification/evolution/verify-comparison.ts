/** Actual generation once; a separate invocation consumes the immutable selected asset. */
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {join} from 'node:path';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {proposeAsset} from './live-model.js';
import {comparisonAsset,comparisonFacts,comparisonStore,consumeComparison,generatedComparison,verifyComparison} from './comparison-content.js';
import type {ComparisonContent} from './comparison-content.js';
import {selected} from './asset-business.js';
import type {Asset,Selection} from './candidate.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';

const mode=process.argv[2],dir=process.env.DH_COMPARISON_DIR,sourceHead=process.env.DH_SOURCE_HEAD;
assert.ok(dir&&sourceHead&&/^[a-f0-9]{40}$/u.test(sourceHead));
const store=comparisonStore(join(dir,'assets')),env=await openCatalogDemo();
const origin={initialQuantity:2,revisedQuantity:3,budgetCents:4000};
const baseline=comparisonAsset('1','catalog-existing-native-quote',{kind:'baseline'});
const sources:unknown[]=[];
try{
  if(mode==='generate'){
    const observed=await comparisonFacts(env,origin);
    assert.equal(observed.status,'COMPLETE');
    if(observed.status!=='COMPLETE')throw Error('ORIGIN_FACTS');
    const invocation=await proposeAsset('quote-comparison-content','Design a reusable declarative comparison report for a book buyer comparing their original quote with the revised quote after a quantity change. Explain the price change, remaining available budget, and whether the revised quote fits the budget via the structured output. Return JSON with one fields object containing keys initialCents, revisedCents, increaseCents, remainingCents, withinBudget, each an expression AST, not a string or a computed answer. Authorized input fields: initial.totalCents, initial.quantity, revised.totalCents, revised.quantity, budgetCents. AST nodes: {op:"get",path:[field segments]}, {op:"literal",value:number or boolean}, {op:"add"|"sub"|"mul"|"div"|"lt"|"le"|"gt"|"ge"|"eq",args:[node,node]}. No executable code or other fields. Generalize to later quotes; no fixed amounts.',{objective:'A newly reusable report that the existing quote consumer does not provide',availableFactFields:['initial.totalCents','initial.quantity','revised.totalCents','revised.quantity','budgetCents'],sourceKind:'independently rechecked current Catalog initial and revised plans'});
    await writeFile(join(dir,'invocation.json'),JSON.stringify(invocation,null,2)+'\n',{flag:'wx'});
    if(invocation.result.status!=='COMPLETE')throw Error('COMPARISON_PROVIDER_'+invocation.result.status);
    const generated=generatedComparison(invocation.result.json);assert.ok(generated);
    const asset=comparisonAsset('2',invocation.result.requestId,generated);
    const base=await store.store(baseline),ref=await store.store(asset);
    const initial={activeRef:base,baselineRef:base};
    const verify=(a:Asset<ComparisonContent>)=>verifyComparison(env,store,a,origin,v=>sources.push(v));
    const before=await consumeComparison(env,store,base,origin);
    assert.equal(before.status,'COMPLETE');if(before.status!=='COMPLETE')throw Error('BASE');
    assert.equal(before.value.report,null);
    await assert.rejects(store.store({...asset,rootContract:'foreign'}),/ASSET_CONTRACT/);
    assert.equal((await store.adopt(initial,ref,verify,()=>false,()=>true)).status,'REJECT');
    const adopted=selected(await store.adopt(initial,ref,verify,(r,v)=>r===ref&&sources.some(s=>(s as {validationRef:string}).validationRef===v),()=>true));
    const actual=await consumeComparison(env,store,adopted.activeRef,origin);
    assert.equal(actual.status,'COMPLETE');if(actual.status!=='COMPLETE')throw Error('REPORT');
    assert.deepEqual(actual.value.report,{initialCents:2400,revisedCents:3600,increaseCents:1200,remainingCents:400,withinBudget:true});
    const record={status:'COMPARISON_GENERATED_ADOPTED_PASS_SCOPED',sourceHead,invocation,observed,asset,ref,base,adopted,validationSources:sources,baselineReport:before.value.report,actual,modelCalls:1,effects:env.owner.inspect('shop-a','book-a')};
    await writeFile(join(dir,'generation.json'),JSON.stringify(record,null,2)+'\n',{flag:'wx'});
    console.log(JSON.stringify({status:record.status,ref,report:actual.value.report,modelCalls:1}));
  }else if(mode==='future'){
    const gen=JSON.parse(await readFile(join(dir,'generation.json'),'utf8')) as {sourceHead:string;asset:Asset<ComparisonContent>;ref:string;base:string;adopted:Selection;validationSources:unknown[]};
    assert.equal(gen.sourceHead,sourceHead);
    assert.equal(gen.adopted.activeRef,gen.ref);assert.equal(gen.adopted.baselineRef,gen.base);
    assert.deepEqual(await store.read(gen.ref),gen.asset);
    assert.ok(gen.validationSources.some(s=>{const v=s as {source:unknown;validationRef:string};return v.validationRef===gen.adopted.feedbackRef&&v.validationRef==='comparison-validation/'+evidenceDigest(v.source);}));
    env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[1500,'shop-a',demoRevision,demoIsbn]));
    const futureInput={initialQuantity:1,revisedQuantity:2,budgetCents:5000};
    const future=await consumeComparison(env,store,gen.adopted.activeRef,futureInput);
    assert.equal(future.status,'COMPLETE');if(future.status!=='COMPLETE')throw Error('FUTURE');
    assert.deepEqual(future.value.report,{initialCents:1500,revisedCents:3000,increaseCents:1500,remainingCents:2000,withinBudget:true});
    const refusal=await consumeComparison(env,store,gen.ref,{...futureInput,budgetCents:2000});
    assert.equal(refusal.status,'REJECT');
    const verify=(a:Asset<ComparisonContent>)=>verifyComparison(env,store,a,futureInput,v=>sources.push(v));
    const restored=selected(await store.rollback(gen.adopted,verify,(r,v)=>r===gen.base&&sources.some(s=>(s as {validationRef:string}).validationRef===v),()=>true));
    const after=await consumeComparison(env,store,restored.activeRef,futureInput);
    assert.equal(after.status,'COMPLETE');if(after.status!=='COMPLETE')throw Error('ROLLBACK');
    assert.equal(after.value.report,null);
    const effects=env.owner.inspect('shop-a','book-a');assert.deepEqual(effects,{stock:5,version:0,effects:0});
    const record={status:'COMPARISON_FUTURE_PASS_SCOPED',sourceHead,ref:gen.ref,adopted:gen.adopted,future,refusal,restored,after,validationSources:sources,modelCalls:0,effects};
    await writeFile(join(dir,'future.json'),JSON.stringify(record,null,2)+'\n',{flag:'wx'});
    console.log(JSON.stringify({status:record.status,ref:gen.ref,report:future.value.report,modelCalls:0}));
  }else throw Error('COMPARISON_MODE');
}finally{await env.close();}
