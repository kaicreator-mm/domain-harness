import assert from 'node:assert/strict';
import test from 'node:test';
import {solveResourceSchedule} from '../dist/index.js';
const limits={maxNodes:100000,timeoutMs:2000};
const input={horizon:12,closed:{},tasks:[
  {id:'a',machine:'m1',duration:2,after:[]},
  {id:'b',machine:'m2',duration:3,after:['a']},
  {id:'c',machine:'m1',duration:2,after:[]},
  {id:'d',machine:'m2',duration:2,after:['c']}
]};
test('资源互斥、前序、最优完成时间、停机与预算',()=>{
  const first=solveResourceSchedule(input,limits);
  assert.equal(first.status,'COMPLETE');
  assert.equal(first.value.makespan,7);
  assert.equal(first.value.solver,'native-bounded-schedule-v1');
  const changed=solveResourceSchedule({...input,closed:{m2:[2,3]}},limits);
  assert.equal(changed.status,'COMPLETE');assert.equal(changed.value.makespan,9);
  assert.equal(solveResourceSchedule({...input,horizon:6},limits).status,'REJECT');
  assert.equal(solveResourceSchedule(input,{...limits,maxNodes:1}).status,'UNKNOWN');
  assert.equal(solveResourceSchedule({...input,tasks:input.tasks.map(t=>t.id==='a'?{...t,after:['b']}:t)},limits).status,'UNKNOWN');
});
