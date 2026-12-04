/** Reconsume the pinned actual remediation sources; no external model replay. */
import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {mkdtemp,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {cosineSimilarity} from '@kaicreator/dh-ext-model';
import type {EmbeddingDecisionObservation} from '@kaicreator/dh-ext-model';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {comparisonAsset,comparisonStore,consumeComparison,generatedComparison,verifyComparison} from './comparison-content.js';
import type {ComparisonContent} from './comparison-content.js';
import type {Asset,Selection} from './candidate.js';
import {asRecord,selected} from './asset-business.js';
import {decisionFeedback,evidenceDigest} from '../source-evidence/decision-feedback.js';
import type {DecisionEvidence,DecisionFeedback} from '../source-evidence/decision-feedback.js';
async function read(url:URL,sha:string){
  const bytes=await readFile(url);assert.equal(createHash('sha256').update(bytes).digest('hex'),sha);return JSON.parse(bytes.toString()) as unknown;
}
const context=await read(new URL('../typed-decision/evidence/embedding-context.json',import.meta.url),'81cab897c61b9e8b637f36e09ff0407ee3fae9379fad323cce2205281a7527b5') as {
  status:string;manifest:{minimumSimilarity:number;minimumMargin:number;dimensions:number;model:string};modelRevision:string;
  results:{mode:string;actualCalls:number;status:string;evidence:DecisionEvidence;feedback:DecisionFeedback;provider:EmbeddingDecisionObservation}[];
};
assert.equal(context.status,'EMBEDDING_CONTEXT_ACTUAL_PASS_SCOPED');
assert.equal(context.modelRevision,evidenceDigest(context.manifest));
assert.equal(context.results.length,2);
const utterances=[],queries=[],choices=[];
for(const row of context.results){
  assert.equal(row.actualCalls,1);assert.equal(row.status,'ASK');
  const e=row.evidence,p=row.provider,c=e.projection.context as {utterance:string;visiblePriorTurn:{role:string;text:string}};
  utterances.push(c.utterance);queries.push(p.input[0]);choices.push(row.feedback.choice);
  assert.deepEqual(decisionFeedback(e),row.feedback);
  assert.deepEqual(p.input,['Previous '+c.visiblePriorTurn.role+': '+c.visiblePriorTurn.text+'\nCurrent user: '+c.utterance,...e.projection.candidates.map(c=>c.definition)]);
  assert.equal(p.vectors.length,3);assert.ok(p.vectors.every(v=>v.length===context.manifest.dimensions));
  const scores=p.vectors.slice(1).map(v=>cosineSimilarity(p.vectors[0]!,v));
  assert.ok(scores.every((v,i)=>Math.abs(v-p.scores[i]!)<1e-12));
  const ordered=scores.map((score,index)=>({score,index})).sort((a,b)=>b.score-a.score),best=ordered[0]!;
  const result=best.score>=context.manifest.minimumSimilarity&&best.score-ordered[1]!.score>=context.manifest.minimumMargin?
    {kind:'choice',candidateId:e.projection.candidates[best.index]!.id,score:best.score}:{kind:'abstain'};
  assert.deepEqual(result,p.result);assert.deepEqual(result,e.returned);
}
assert.equal(utterances[0],utterances[1]);assert.notEqual(queries[0],queries[1]);assert.deepEqual(choices,['abstain','not-preview']);
const gen=await read(new URL('./evidence/comparison-generation.json',import.meta.url),'b739df221b9183d63147097d05ceceee9b31ed6af0aa5d3096a21a389ac88b91') as {
  sourceHead:string;status:string;asset:Asset<ComparisonContent>;ref:string;base:string;adopted:Selection;modelCalls:number;baselineReport:null;
  invocation:{request:unknown;requestDigest:string;profile:unknown;profileDigest:string;result:{status:string;requestId:string;json:unknown}};
  validationSources:{source:unknown;validationRef:string}[];actual:{value:{report:unknown;sourceRef:string}};
};
const later=await read(new URL('./evidence/comparison-future.json',import.meta.url),'330aed773405b57c73622c0f91edb28b5d7c4d05260d10cb1eb772d9c9df1734') as {
  sourceHead:string;status:string;ref:string;adopted:Selection;restored:Selection;modelCalls:number;future:{value:{report:unknown;sourceRef:string}};effects:unknown;
};
assert.equal(gen.status,'COMPARISON_GENERATED_ADOPTED_PASS_SCOPED');
assert.equal(later.status,'COMPARISON_FUTURE_PASS_SCOPED');
assert.equal(gen.modelCalls,1);assert.equal(later.modelCalls,0);
assert.equal(gen.sourceHead,later.sourceHead);
assert.equal(evidenceDigest(gen.invocation.request),gen.invocation.requestDigest);
assert.equal(evidenceDigest(gen.invocation.profile),gen.invocation.profileDigest);
assert.equal(gen.invocation.result.status,'COMPLETE');
assert.deepEqual(generatedComparison(gen.invocation.result.json),gen.asset.content);
assert.equal(gen.asset.sourceRef,gen.invocation.result.requestId);
assert.equal(gen.baselineReport,null);
assert.deepEqual(gen.adopted,later.adopted);assert.equal(gen.ref,later.ref);
assert.equal(gen.adopted.activeRef,gen.ref);assert.equal(later.restored.activeRef,gen.base);
assert.equal(gen.actual.value.sourceRef,gen.ref);assert.equal(later.future.value.sourceRef,gen.ref);
assert.ok(gen.validationSources.some(v=>v.validationRef===gen.adopted.feedbackRef&&v.validationRef==='comparison-validation/'+evidenceDigest(v.source)));
const dir=await mkdtemp(join(tmpdir(),'dh-comparison-archive-')),env=await openCatalogDemo();
try{
  const store=comparisonStore(dir),base=await store.store(comparisonAsset('1','catalog-existing-native-quote',{kind:'baseline'})),candidate=await store.store(gen.asset);
  assert.equal(base,gen.base);assert.equal(candidate,gen.ref);
  const origin=await consumeComparison(env,store,gen.adopted.activeRef,{initialQuantity:2,revisedQuantity:3,budgetCents:4000});
  assert.equal(origin.status,'COMPLETE');if(origin.status!=='COMPLETE')throw Error('ORIGIN');
  assert.deepEqual(origin.value.report,gen.actual.value.report);
  env.database.transaction(tx=>tx.run('UPDATE books SET price=? WHERE tenant=? AND revision=? AND isbn=?',[1500,'shop-a',demoRevision,demoIsbn]));
  const input={initialQuantity:1,revisedQuantity:2,budgetCents:5000};
  const future=await consumeComparison(env,store,gen.adopted.activeRef,input);
  assert.equal(future.status,'COMPLETE');if(future.status!=='COMPLETE')throw Error('FUTURE');
  assert.deepEqual(future.value.report,later.future.value.report);
  const verified=await verifyComparison(env,store,gen.asset,input,()=>{});
  assert.equal(verified.status,'COMPLETE');
  const rolled=selected(await store.rollback(gen.adopted,a=>verifyComparison(env,store,a,input,()=>{}),r=>r===base,()=>true));
  assert.equal(rolled.activeRef,base);
  const prior=await consumeComparison(env,store,rolled.activeRef,input);
  assert.equal(prior.status,'COMPLETE');if(prior.status!=='COMPLETE')throw Error('BASELINE');
  assert.equal(prior.value.report,null);
  assert.deepEqual(env.owner.inspect('shop-a','book-a'),{stock:5,version:0,effects:0});
  const isolation=asRecord(await read(new URL('./evidence/defective-isolation.json',import.meta.url),'08b6c698992dc31a90bcac78583eb3193ccd251788cc551755510235032d3c9c'));
  assert.ok(isolation);
  const old=asRecord(isolation.defectiveIsolation),repair=asRecord(isolation.corrected);
  assert.ok(old&&repair&&old.newRef===repair.activeRef&&old.activeRefUnchanged===repair.activeRef&&old.repairFeedbackRef===repair.feedbackRef);
  assert.equal(asRecord(old.deniedOld)?.status,'REJECT');
  assert.deepEqual(old.effects,{stock:5,version:0,effects:0});
  console.log(JSON.stringify({status:'T07_REMEDIATION_ARCHIVE_PASS_SCOPED',contextChoices:choices,origin:origin.value.report,future:future.value.report,defectiveIsolation:true,modelCalls:0,effects:0}));
}finally{await env.close();await rm(dir,{recursive:true,force:true});}
