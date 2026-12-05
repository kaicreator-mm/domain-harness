import assert from 'node:assert/strict';
import {writeFile} from 'node:fs/promises';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {CliKnnRegressor} from '@kaicreator/dh-ext-model';
import type {KnnRegressionInput} from '@kaicreator/dh-ext-model';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {WorkshopElement,baseline,validateSchedule,type Task} from './plan.js';
import {evidenceDigest} from '../source-evidence/decision-feedback.js';
const python=process.env.DH_ML_PYTHON,sourceHead=process.env.DH_SOURCE_HEAD;
assert.ok(python&&sourceHead&&/^[a-f0-9]{40}$/u.test(sourceHead));
// Separate synthetic historical measurements and actual held-back business reference.
// Features: normalized repair workload units; targets: previously observed slot durations.
// These are development-domain fixtures, not production telemetry or a learned-model quality benchmark.
const history={source:'workshop-history-fixture/v1',features:[[1],[2],[3],[7],[8],[9]],targets:[2,2,2,3,3,3]};
const input:KnnRegressionInput={features:history.features,targets:history.targets,query:[[8.5],[2.5]],neighbors:3};
const reference={source:'workshop-current-measured-fixture/v1',durations:[3,2]};
const regressor=new CliKnnRegressor(python,'1.7.2');
let calls=0;
const session=new StandardWorkflowSession({maxCalls:2,maxSteps:4,maxDepth:0});
const prediction=await session.run(async root=>{
  const p=await root.invoke(()=>{calls++;return regressor.predict(input,root.signal);});
  if(p.status!=='COMPLETE')return p;
  return root.invokeOutcome(()=>{
    if(p.value.predictions.some((v,i)=>!Number.isSafeInteger(v)||v!==reference.durations[i]))return {status:'UNKNOWN',reason:{code:'WORKSHOP_ML_UNVERIFIED',message:'WORKSHOP_ML_UNVERIFIED'}};
    return {status:'COMPLETE',value:{runId:root.runId,scopeId:root.scopeId,result:p.value,reference,validation:'PASSED' as const}};
  });
});
assert.equal(prediction.status,'COMPLETE');if(prediction.status!=='COMPLETE')throw Error('ML_UNVERIFIED');
assert.deepEqual(prediction.value.result.predictions,[3,2]);
const durations=prediction.value.result.predictions;
const tasks:readonly Task[]=[
  {id:'a-inspect',order:'a',stage:'inspection',machine:'inspection',duration:2,after:[]},
  {id:'a-repair',order:'a',stage:'repair',machine:'repair',duration:durations[0]!,after:['a-inspect']},
  {id:'a-qc',order:'a',stage:'qc',machine:'qc',duration:1,after:['a-repair']},
  {id:'b-inspect',order:'b',stage:'inspection',machine:'inspection',duration:1,after:[]},
  {id:'b-repair',order:'b',stage:'repair',machine:'repair',duration:durations[1]!,after:['b-inspect']},
  {id:'b-qc',order:'b',stage:'qc',machine:'qc',duration:2,after:['b-repair']}
];
const solver={solve:(t:readonly Task[],p:typeof baseline)=>Promise.resolve(solveResourceSchedule({tasks:t,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000}))};
const result=await new WorkshopElement(solver,baseline).run(tasks,{maxCalls:4,maxSteps:8,maxDepth:2});
assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('ML_SCHEDULE');
assert.equal(result.value.makespan,7);assert.ok(validateSchedule(tasks,baseline,result.value.starts,result.value.makespan));
await assert.rejects(regressor.predict({...input,neighbors:0}),/KNN_INPUT/);
assert.equal(calls,1);
const report={status:'WORKSHOP_PROFESSIONAL_ML_PASS_SCOPED',sourceHead,history,input,prediction:prediction.value,actualMLCalls:calls,
  lineage:{prediction:evidenceDigest(prediction.value.result),consumedTasks:tasks,validation:'PASSED'},schedule:result.value,independentScheduleValidation:true,effects:0};
if(process.env.DH_ML_EVIDENCE_OUT)await writeFile(process.env.DH_ML_EVIDENCE_OUT,JSON.stringify(report,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({status:report.status,predictions:durations,makespan:result.value.makespan,actualMLCalls:calls,version:prediction.value.result.version}));
