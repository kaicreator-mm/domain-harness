import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {isDeepStrictEqual} from 'node:util';
import {cosineSimilarity} from '@kaicreator/dh-ext-model';
import type {EmbeddingDecisionObservation,KnnRegressionInput,KnnRegressionResult} from '@kaicreator/dh-ext-model';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {WorkshopElement,baseline,validateSchedule,type Task} from './plan.js';
import {decisionFeedback,evidenceDigest} from '../source-evidence/decision-feedback.js';
import type {DecisionEvidence,DecisionFeedback} from '../source-evidence/decision-feedback.js';
const read=(url:URL,sha:string):unknown=>{
  const bytes=readFileSync(url);assert.equal(createHash('sha256').update(bytes).digest('hex'),sha);
  return JSON.parse(bytes.toString());
};
const embedding=read(new URL('../typed-decision/evidence/embedding-actual.json',import.meta.url),'71301a77bcbbed8e53976b7b089d9dd12078c9b6b40b4e079d2221245fa236d6') as {
  status:string;modelRevision:string;manifest:{model:string;dimensions:number;minimumSimilarity:number;minimumMargin:number};
  results:{mode:string;actualCalls:number;status:string;evidence?:DecisionEvidence;feedback?:DecisionFeedback;provider?:EmbeddingDecisionObservation}[];
};
assert.equal(embedding.status,'EMBEDDING_ACTUAL_BUSINESS_PASS_SCOPED');
assert.equal(evidenceDigest(embedding.manifest),embedding.modelRevision);
assert.deepEqual(embedding.results.map(r=>[r.mode,r.status,r.actualCalls]),[['native','COMPLETE',0],['missing','ASK',0],['semantic','COMPLETE',1],['other','ASK',1]]);
for(const row of embedding.results.filter(r=>r.actualCalls)){
  assert.ok(row.evidence&&row.provider&&row.feedback);
  const {provider,evidence}=row;
  assert.deepEqual(decisionFeedback(evidence),row.feedback);
  assert.equal(provider.model,embedding.manifest.model);
  assert.equal(provider.vectors.length,evidence.projection.candidates.length+1);
  assert.ok(provider.vectors.every(v=>v.length===embedding.manifest.dimensions));
  const c=evidence.projection.context as {utterance:string};
  assert.deepEqual(provider.input,[c.utterance,...evidence.projection.candidates.map(c=>c.definition)]);
  const scores=provider.vectors.slice(1).map(v=>cosineSimilarity(provider.vectors[0]!,v));
  assert.ok(scores.every((s,i)=>Math.abs(s-provider.scores[i]!)<1e-12));
  const order=scores.map((score,index)=>({score,index})).sort((a,b)=>b.score-a.score),best=order[0]!;
  const expected=best.score>=embedding.manifest.minimumSimilarity&&(!order[1]||best.score-order[1].score>=embedding.manifest.minimumMargin)?
    {kind:'choice',candidateId:evidence.projection.candidates[best.index]!.id,score:best.score}:{kind:'abstain'};
  assert.deepEqual(expected,provider.result);assert.deepEqual(expected,evidence.returned);
}
const ml=read(new URL('./evidence/knn-duration.json',import.meta.url),'923740324c398a25b0469439a95403d6eea6ac8938637b71d083aaa1aa9a8e8e') as {
  status:string;input:KnnRegressionInput;prediction:{result:KnnRegressionResult;reference:{durations:number[]}};
  lineage:{prediction:string;consumedTasks:Task[]};actualMLCalls:number;schedule:{starts:Record<string,number>;makespan:number};
};
assert.equal(ml.status,'WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED');
assert.equal(ml.actualMLCalls,1);assert.equal(ml.prediction.result.version,'1.7.2');
const {features,targets,query,neighbors}=ml.input;
// Independent numeric check against recorded actual model result, not a new model call.
const predicted=query.map(q=>{
  const nearest=features.map((x,i)=>({i,d:x.reduce((s,v,j)=>s+(v-q[j]!)**2,0)})).sort((a,b)=>a.d-b.d).slice(0,neighbors);
  return nearest.reduce((s,v)=>s+targets[v.i]!,0)/neighbors;
});
assert.deepEqual(predicted,ml.prediction.result.predictions);
assert.deepEqual(predicted,ml.prediction.reference.durations);
assert.equal(evidenceDigest(ml.prediction.result),ml.lineage.prediction);
const tasks=ml.lineage.consumedTasks;
assert.deepEqual(tasks.filter(t=>t.stage==='repair').map(t=>t.duration),predicted);
assert.ok(validateSchedule(tasks,baseline,ml.schedule.starts,ml.schedule.makespan));
const solver={solve:(input:readonly Task[],p:typeof baseline)=>Promise.resolve(solveResourceSchedule({tasks:input,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000}))};
const result=await new WorkshopElement(solver,baseline).run(tasks,{maxCalls:4,maxSteps:8,maxDepth:2});
assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('ARCHIVE_SCHEDULE');
assert.equal(result.value.makespan,ml.schedule.makespan);
assert.ok(validateSchedule(tasks,baseline,result.value.starts,result.value.makespan));
assert.ok(isDeepStrictEqual(predicted,[3,2]));
console.log(JSON.stringify({status:'PROFESSIONAL_ARCHIVE_CONSUMPTION_PASS_SCOPED',actualArchivedEmbeddingCalls:2,actualArchivedMLCalls:1,recomputedScores:true,predictions:predicted,makespan:result.value.makespan,newModelCalls:0}));

const sealed=read(new URL('./evidence/sealed-knn-duration.json',import.meta.url),'8d910a107ba879b07c42c226318a597de6e1c99c492f77703474ce78a7533f07') as {
  status:string;fixtureId:string;sourceHead:string;sourceTree:string;seal:{head:string;manifest:string;input:string;expected:string};
  input:KnnRegressionInput;policy:typeof baseline;prediction:{runId:string;scopeId:string;result:KnnRegressionResult;reference:{durations:number[]};validation:string};
  lineage:{prediction:string;consumedTasks:Task[];validation:string;producer:{occurrenceRef:string;runId:string;scopeId:string;input:KnnRegressionInput;result:KnnRegressionResult};consumerObservations:{stage:string;runId:string;scopeId:string;input:unknown;outcome:unknown}[]};
  schedule:{starts:Record<string,number>;makespan:number;solver:string;revision:string};actualMLCalls:number;actualSolverCalls:number;terminal:string;effects:number;
};
const sealedCheck=read(new URL('./evidence/sealed-knn-reference-check.json',import.meta.url),'8e8b52c9da4158bea43e2a0438946c5524bcbbd4b7b8681841446e62b57737f9') as {status:string;fixtureId:string;prediction:number[];makespan:number};
assert.equal(sealed.status,'WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED');
assert.equal(sealedCheck.status,'REFERENCE_REPORT_CHECK_PASS');
assert.equal(sealed.fixtureId,sealedCheck.fixtureId);
assert.equal(sealed.seal.head,'c5f1d738b02a651b32fb7483cdc2809db13061bd');
assert.equal(sealed.seal.manifest,'47534a4af8cae2ea5d9a787bb4e5e24086359fdc00abfd7b4ab713e8f8e60084');
assert.equal(sealed.actualMLCalls,1);assert.equal(sealed.actualSolverCalls,1);
assert.equal(sealed.terminal,'COMPLETE');assert.equal(sealed.effects,0);
assert.equal(sealed.prediction.validation,'PASSED');assert.equal(sealed.lineage.validation,'PASSED');
assert.equal(sealed.prediction.result.version,'1.7.2');
const producer=sealed.lineage.producer;
assert.ok(producer.occurrenceRef);assert.equal(producer.runId,sealed.prediction.runId);assert.equal(producer.scopeId,sealed.prediction.scopeId);
assert.deepEqual(producer.input,sealed.input);assert.deepEqual(producer.result,sealed.prediction.result);
assert.equal(evidenceDigest(producer.result),sealed.lineage.prediction);
const sealedValues=producer.result.predictions;
assert.deepEqual(sealedValues,sealedCheck.prediction);assert.deepEqual(sealedValues,sealed.prediction.reference.durations);
const consumed=sealed.lineage.consumedTasks;
assert.deepEqual(consumed.filter(t=>t.stage==='repair').map(t=>t.duration),sealedValues);
const obs=sealed.lineage.consumerObservations;
assert.deepEqual(obs.map(v=>v.stage),['source','plan','verify']);assert.ok(obs.every(v=>v.runId===obs[0]?.runId&&v.scopeId));
assert.deepEqual(obs[0]?.input,consumed);assert.deepEqual(obs[1]?.input,consumed);
assert.deepEqual(obs[2]?.outcome,{status:'COMPLETE',value:sealed.schedule});
assert.ok(validateSchedule(consumed,sealed.policy,sealed.schedule.starts,sealed.schedule.makespan));
assert.equal(sealed.schedule.makespan,sealedCheck.makespan);
const replay=await new WorkshopElement(solver,sealed.policy).run(consumed,{maxCalls:4,maxSteps:8,maxDepth:2});
assert.equal(replay.status,'COMPLETE');if(replay.status!=='COMPLETE')throw Error('SEALED_SCHEDULE_REPLAY');
assert.equal(replay.value.makespan,sealed.schedule.makespan);
assert.ok(validateSchedule(consumed,sealed.policy,replay.value.starts,replay.value.makespan));
console.log(JSON.stringify({status:'SEALED_PROFESSIONAL_ARCHIVE_CONSUMPTION_PASS_SCOPED',fixtureId:sealed.fixtureId,actualArchivedMLCalls:1,modelCalls:0,predictions:sealedValues,makespan:replay.value.makespan}));
