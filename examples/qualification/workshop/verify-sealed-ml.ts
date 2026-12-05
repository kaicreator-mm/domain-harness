/** Execute the separately sealed professional workload once. Reference is read only after actual inference. */
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {createHash,randomUUID} from 'node:crypto';
import {join} from 'node:path';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {CliKnnRegressor} from '@kaicreator/dh-ext-model';
import type {KnnRegressionInput,KnnRegressionResult} from '@kaicreator/dh-ext-model';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {WorkshopElement,validateSchedule} from './plan.js';
import type {Task,Policy,WorkshopValueObservation} from './plan.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';
const dir=process.env.DH_ML_REFERENCE_DIR,python=process.env.DH_ML_PYTHON,sourceHead=process.env.DH_SOURCE_HEAD,sourceTree=process.env.DH_SOURCE_TREE;
assert.ok(dir&&python&&sourceHead&&sourceTree&&/^[a-f0-9]{40}$/u.test(sourceHead)&&/^[a-f0-9]{40}$/u.test(sourceTree));
async function pinned(name:string,sha:string):Promise<unknown>{
  const bytes=await readFile(join(dir!,name));assert.equal(createHash('sha256').update(bytes).digest('hex'),sha);return JSON.parse(bytes.toString());
}
const seal={head:'c5f1d738b02a651b32fb7483cdc2809db13061bd',tree:'40890c290371144a23df11f558bb7be8eba532af',manifest:'47534a4af8cae2ea5d9a787bb4e5e24086359fdc00abfd7b4ab713e8f8e60084',input:'b4722a28d386d8805fd8c2fddc5bd5751a46bac59fb8a9531b69479f69938b46',expected:'6aa32004f00191af1308c8c4abe85bb68741bf24373f25bc1dab9796267d4b6e'};
await pinned('manifest.json',seal.manifest);
type TaskInput=Omit<Task,'duration'>&({duration:number}|{predictionIndex:number});
const fixture=await pinned('inputs.json',seal.input) as {fixtureId:string;synthetic:boolean;historySource:string;modelInput:KnnRegressionInput;method:{sklearnVersion:string};queryTaskIds:string[];policy:Policy;tasks:TaskInput[];limits:{maxCalls:number;maxSteps:number;maxDepth:number}};
assert.equal(fixture.synthetic,true);
const input=fixture.modelInput;
const regressor=new CliKnnRegressor(python,fixture.method.sklearnVersion);
const predictionSession=new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0});
let actualMLCalls=0;
let observed:Readonly<{occurrenceRef:string;runId:string;scopeId:string;input:KnnRegressionInput;result:KnnRegressionResult}>|undefined;
const prediction=await predictionSession.run(async root=>{
  const p=await root.invoke(async()=>{
    actualMLCalls++;
    const occurrenceRef=randomUUID();
    try{
      const result=await regressor.predict(input,root.signal);
      observed=structuredClone({occurrenceRef,runId:root.runId,scopeId:root.scopeId,input,result});
      console.log(JSON.stringify({status:'ML_ACTUAL_RETURN',occurrenceRef,runId:root.runId,scopeId:root.scopeId,result}));
      return result;
    }catch(e){console.error('ML_ADAPTER_FAILED',e instanceof Error?e.message:'UNKNOWN');throw e;}
  });
  if(p.status!=='COMPLETE')return p;
  return root.invokeOutcome(async()=>{
    const expected=await pinned('expected.json',seal.expected) as {fixtureId:string;reference:{source:string;durations:number[]}};
    assert.equal(expected.fixtureId,fixture.fixtureId);
    const reference={source:expected.reference.source,durations:expected.reference.durations};
    if(p.value.predictions.length!==reference.durations.length||p.value.predictions.some((v,i)=>!Number.isSafeInteger(v)||v!==reference.durations[i]))
      return {status:'UNKNOWN',reason:{code:'WORKSHOP_ML_UNVERIFIED',message:'WORKSHOP_ML_UNVERIFIED'}};
    return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,result:p.value,reference,validation:'PASSED' as const}};
  });
});
assert.equal(actualMLCalls,1);
if(prediction.status!=='COMPLETE'){console.error(JSON.stringify({status:prediction.status,reason:prediction.reason.code,actualMLCalls,observed}));throw Error('ML_UNVERIFIED');}
assert.ok(observed);assert.deepEqual(observed.result,prediction.value.result);
assert.equal(observed.runId,prediction.value.runId);assert.equal(observed.scopeId,prediction.value.scopeId);
const flow=predictionSession.executionFlow();
const values=prediction.value.result.predictions;
const tasks:Task[]=fixture.tasks.map(t=>{
  if('predictionIndex' in t){const {predictionIndex,...task}=t;assert.equal(task.id,fixture.queryTaskIds[predictionIndex]);const duration=values[predictionIndex];assert.ok(Number.isSafeInteger(duration)&&duration!>0);return {...task,duration:duration!};}
  return {...t};
});
const observations:WorkshopValueObservation[]=[];
let solverCalls=0;
const solver={solve:(t:readonly Task[],p:Policy)=>{solverCalls++;return Promise.resolve(solveResourceSchedule({tasks:t,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000}));}};
const result=await new WorkshopElement(solver,fixture.policy,{solverId:'native-resource-schedule',solverRevision:'1',observe:v=>observations.push(structuredClone(v))}).run(tasks,fixture.limits);
assert.equal(solverCalls,1);assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('ML_SCHEDULE');
assert.ok(validateSchedule(tasks,fixture.policy,result.value.starts,result.value.makespan));
assert.deepEqual(observations.map(v=>v.stage),['source','plan','verify']);
assert.deepEqual(observations[0]?.input,tasks);
assert.deepEqual(observations[1]?.input,tasks);
assert.deepEqual(observations[2]?.outcome,result);
const report={status:'WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED',fixtureId:fixture.fixtureId,sourceHead,sourceTree,seal,
  history:{source:fixture.historySource,synthetic:true},input,policy:fixture.policy,prediction:prediction.value,predictionFlow:flow,actualMLCalls,actualSolverCalls:solverCalls,
  lineage:{prediction:evidenceDigest(prediction.value.result),consumedTasks:tasks,validation:'PASSED',producer:observed,consumerObservations:observations},
  schedule:result.value,terminal:result.status,independentScheduleValidation:true,effects:0};
const out=process.env.DH_ML_EVIDENCE_OUT;assert.ok(out);
await writeFile(out,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:report.status,fixtureId:report.fixtureId,predictions:values,makespan:result.value.makespan,actualMLCalls,solverCalls,runId:prediction.value.runId,scopeId:prediction.value.scopeId,occurrenceRef:observed.occurrenceRef,effects:0}));
