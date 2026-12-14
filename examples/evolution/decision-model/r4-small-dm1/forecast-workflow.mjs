import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {candidates,estimate,nativeSchedule} from './structured-forecast-baseline.mjs';
import {feat,validateState} from './structured-feature-runtime.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const PIN='c467603ace28fe76b6f931a008226f0218befd5979a0d29fc24f5518961ab9e1';
export function loadStructuredPolicy(bytes){
 assert.equal(sha(bytes),PIN);const m=JSON.parse(bytes);assert.equal(m.H,0);assert.equal(m.D,28);assert(m.w.length===28&&m.w.every(Number.isFinite));
 const w=Object.freeze([...m.w]);
 return (s,eligible)=>eligible.map(c=>({id:c.id,score:feat(s,c).reduce((v,x,i)=>v+x*w[i],0)})).sort((a,b)=>b.score-a.score||a.id.localeCompare(b.id))[0].id;
}
export function loadPolicyFile(path){return loadStructuredPolicy(readFileSync(path))}
export async function forecastWorkflow(initial,measurement,solver,choose){
 const state=validateState(structuredClone(initial)),trace=[];let cost=0,evidenceCalls=0,solverCalls=0,modelCalls=0;
 const execution=await new StandardWorkflowSession({maxCalls:8,maxSteps:20,maxDepth:2}).run(async root=>{
  const result=(status,more={})=>({status:'COMPLETE',value:{status,...more,trace,cost,evidenceCalls,solverCalls,modelCalls,effects:0,runId:root.runId,scopeId:root.scopeId}});
  for(let step=0;step<4;step++){
   const cs=candidates(state),forced=cs.find(c=>c.kind==='solve-forecast')??(cs.length===1?cs[0]:null);
   let id;
   if(forced)id=forced.id;
   else{
    modelCalls++;
    const p=await root.invokeOutcome(()=>({status:'COMPLETE',value:choose(structuredClone(state),structuredClone(cs))}));
    if(p.status!=='COMPLETE')return result('REJECT',{reason:'MODEL_FAILURE'});
    id=p.value;
   }
   const c=cs.find(c=>c.id===id);if(!c)return result('REJECT',{reason:'NATIVE_MASK'});
   const origin=forced?'NATIVE':'POLICY';
   if(c.kind==='stop-ask'){trace.push({choice:c.id,origin,status:'ASK'});return result('ASK')}
   if(c.kind==='solve-forecast'){
    assert.equal(solverCalls,0);solverCalls++;
    const native=await root.invokeOutcome(()=>nativeSchedule(state,solver));
    trace.push({choice:c.id,origin,status:native.status});
    return result(native.status,{makespan:native.status==='COMPLETE'?native.value.makespan:null,plan:native.value??null});
   }
   assert(state.remainingEvidence>0&&evidenceCalls<2);state.remainingEvidence--;evidenceCalls++;
   const t=state.tasks.find(t=>t.id===c.taskId);
   if(c.kind==='read-duration'){
    cost+=state.readCost;
    const observed=await root.invokeOutcome(()=>{const d=measurement(t.id);return {status:'COMPLETE',value:Number.isSafeInteger(d)&&d>=1&&d<=12?d:null}});
    if(observed.status==='COMPLETE'&&observed.value!==null){t.duration=observed.value;t.provenance='SIMULATED_MEASURED';trace.push({choice:c.id,origin,status:'COMPLETE',observedDuration:t.duration})}
    else{state.failedReads.push(t.id);trace.push({choice:c.id,origin,status:'UNKNOWN',observedDuration:null})}
   }else{
    cost+=state.estimateCost;
    const observed=await root.invokeOutcome(()=>{const e=estimate(state,t);assert(e);return {status:'COMPLETE',value:e}});
    if(observed.status!=='COMPLETE')return result('REJECT',{reason:'ESTIMATE_FAILED'});
    t.duration=observed.value.duration;t.provenance='HISTORICAL_ESTIMATE';trace.push({choice:c.id,origin,status:'COMPLETE',observedDuration:t.duration});
   }
  }
  return result('REJECT',{reason:'NATIVE_BUDGET'});
 });
 assert.equal(execution.status,'COMPLETE');return execution.value;
}
