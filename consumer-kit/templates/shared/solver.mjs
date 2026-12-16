import assert from 'node:assert/strict';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {discover} from './lookup.mjs';
const ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const input={tasks:[{id:'cut',machine:'a',duration:2,after:[]},{id:'finish',machine:'a',duration:1,after:['cut']},{id:'pack',machine:'b',duration:1,after:['finish']}],horizon:8,closed:{a:[0]}};
function verifySchedule(value){
 const occupied=new Set();let makespan=0;
 for(const t of input.tasks){
  const start=value.starts[t.id];
  if(!Number.isSafeInteger(start)||start<0||start+t.duration>input.horizon)return false;
  if(t.after.some(id=>value.starts[id]+input.tasks.find(x=>x.id===id).duration>start))return false;
  for(let slot=start;slot<start+t.duration;slot++){const key=t.machine+':'+slot;if(occupied.has(key)||input.closed[t.machine]?.includes(slot))return false;occupied.add(key);}
  makespan=Math.max(makespan,start+t.duration);
 }
 return makespan===value.makespan&&makespan===5; // known fixture lower bound: closed slot + chain duration
}
export async function verifySolver(){
 assert.equal(discover('确定性求解资源调度').status,'FOUND');
 const run=maxNodes=>new StandardWorkflowSession({maxCalls:4,maxSteps:8,maxDepth:0},{current:()=>true,knowledge:{current:()=>({epoch:1,context:{scope:"root",revisions:new Map()}}),equal:Object.is,maxItems:0},limits:{maxWork:1000000,maxEvents:40,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:40}}).run(root=>root.invokeOutcome(()=>solveResourceSchedule(input,{maxNodes,timeoutMs:1000})),{goal:'verified resource schedule',requiredKnowledge:[],terminalReads:0,validate:x=>verifySchedule(x)?ok(undefined):reject('INVALID_SCHEDULE')});
 const good=await run(10000);assert.equal(good.status,'COMPLETE',JSON.stringify(good));assert.equal(good.value.makespan,5);
 const short=await run(1);assert.equal(short.status,'UNKNOWN',JSON.stringify(short));
 return {status:'NATIVE_SOLVER_PASS',makespan:good.value.makespan,starts:good.value.starts,exhausted:short.status};
}
