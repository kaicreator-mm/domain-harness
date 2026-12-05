import assert from 'node:assert/strict';
import { fileURLToPath } from 'node:url';
import { CliElement } from '@kaicreator/domain-harness';
import { solveResourceSchedule } from '@kaicreator/dh-ext-solver';
import { baseline, downtime, WorkshopElement, SolverElement, validateSchedule, type Task } from './plan.js';
const tasks:readonly Task[]=[
  {id:'a-inspect',order:'a',stage:'inspection',machine:'inspection',duration:2,after:[]},
  {id:'a-repair',order:'a',stage:'repair',machine:'repair',duration:3,after:['a-inspect']},
  {id:'a-qc',order:'a',stage:'qc',machine:'qc',duration:1,after:['a-repair']},
  {id:'b-inspect',order:'b',stage:'inspection',machine:'inspection',duration:1,after:[]},
  {id:'b-repair',order:'b',stage:'repair',machine:'repair',duration:2,after:['b-inspect']},
  {id:'b-qc',order:'b',stage:'qc',machine:'qc',duration:2,after:['b-repair']}
];
const bounds={maxCalls:4,maxSteps:8,maxDepth:2};
let calls=0;
const solver={solve:(input:readonly Task[],p:typeof baseline)=>{
  calls++;
  return Promise.resolve(solveResourceSchedule({tasks:input,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000}));
}};
const expected=[7,10]; // 复用历史 R69/R71 独立公开参考结果，不作为求解器输入。
for(const [i,p] of [baseline,downtime].entries()){
  const result=await new WorkshopElement(solver,p).run(tasks,bounds);
  assert.equal(result.status,'COMPLETE');
  if(result.status!=='COMPLETE')throw Error('WORKSHOP_EXT_FAILED');
  assert.equal(result.value.makespan,expected[i]);
  assert.equal(result.value.solver,'native-bounded-schedule-v1');
  assert.ok(validateSchedule(tasks,p,result.value.starts,result.value.makespan));
}
assert.equal((await new WorkshopElement(solver,{...baseline,closed:{repair:Array.from({length:12},(_,i)=>i)}}).run(tasks,bounds)).status,'REJECT');
const previous=calls;
assert.equal((await new WorkshopElement(solver,baseline).run(tasks,{...bounds,maxCalls:2})).status,'FAILED');
assert.equal(calls,previous);
console.log(JSON.stringify({status:'WORKSHOP_EXT_PASS',referenceMakespans:expected,calls,actualWorkflow:true}));

// Opt-in professional tool witness: the same unmodified business Workflow and
// constraints consume a real, separately provisioned SciPy MILP implementation.
if(process.env.DH_PYTHON){
  const external=new SolverElement(new CliElement(12000),process.env.DH_PYTHON,[fileURLToPath(new URL('./solver.py',import.meta.url))]);
  const results:number[]=[];
  for(const [i,p] of [baseline,downtime].entries()){
    const result=await new WorkshopElement(external,p).run(tasks,bounds);
    assert.equal(result.status,'COMPLETE');
    if(result.status!=='COMPLETE')throw Error('WORKSHOP_EXTERNAL_FAILED');
    assert.equal(result.value.makespan,expected[i]);
    assert.ok(validateSchedule(tasks,p,result.value.starts,result.value.makespan));
    assert.notEqual(result.value.solver,'native-bounded-schedule-v1');
    results.push(result.value.makespan);
  }
  assert.equal((await new WorkshopElement(external,{...baseline,closed:{repair:Array.from({length:12},(_,i)=>i)}}).run(tasks,bounds)).status,'REJECT');
  const before=external.calls;
  assert.equal((await new WorkshopElement(external,baseline).run(tasks,{...bounds,maxCalls:2})).status,'FAILED');
  assert.equal(external.calls,before);
  console.log(JSON.stringify({status:'WORKSHOP_DUAL_SOLVER_PASS',nativeMakespans:expected,externalMakespans:results,externalCalls:external.calls,actualWorkflow:true}));
}
