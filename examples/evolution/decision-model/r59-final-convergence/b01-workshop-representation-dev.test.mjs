import assert from 'node:assert/strict';
import test from 'node:test';
import { fileURLToPath } from 'node:url';
import { solveResourceSchedule } from '@kaicreator/dh-ext-solver';
import { forecastWorkflow, loadPolicyFile } from '../r4-small-dm1/forecast-workflow.mjs';

test('Workshop typed and JSON round-trip share actual native and structured routes',async()=>{
  const policy=loadPolicyFile(fileURLToPath(new URL('../r4-small-dm1/linear.json',import.meta.url)));
  const tasks=['m','n'].flatMap((order,i)=>['inspection','repair','qc'].map((machine,j)=>({
    id:order+'-'+machine,order,machine,duration:j===1&&i===0?null:j===1?4:1,
    after:j===0?[]:[order+'-'+['inspection','repair','qc'][j-1]],workload:i===0?19:31,
    readAvailable:true,provenance:j===1&&i===0?'MISSING':'SIMULATED_KNOWN'
  })));
  const state={confirmedHypothetical:true,allowEstimates:false,remainingEvidence:2,tolerance:2,readCost:0,estimateCost:1,
    policy:{revision:'r59-wire-synthetic',horizon:12,closed:{}},tasks,history:[],failedReads:[],terminal:false,solved:false,dueSlot:12};
  const rows=[];
  for(const mode of ['residual','known','unconfirmed']){
    const input=globalThis.structuredClone(state);
    if(mode==='known')input.tasks.find(t=>t.id==='m-repair').duration=3;
    if(mode==='unconfirmed')input.confirmedHypothetical=false;
    const run=async s=>{
      const before=globalThis.structuredClone(s);
      let reads=0,solves=0;
      const result=await forecastWorkflow(s,id=>{assert.equal(id,'m-repair');reads++;return 3;},
        (p,l)=>{solves++;return solveResourceSchedule(p,l);},policy);
      assert.deepEqual(s,before);
      assert.equal(result.effects,0);
      assert.equal(result.evidenceCalls,reads);assert.equal(result.solverCalls,solves);
      const {runId,scopeId,...semantic}=result;
      assert.ok(runId&&scopeId);
      return {runId,semantic};
    };
    const a=await run(input),b=await run(JSON.parse(JSON.stringify(input)));
    assert.notEqual(a.runId,b.runId);
    assert.deepEqual(a.semantic,b.semantic);
    if(mode==='known'){assert.equal(a.semantic.status,'COMPLETE');assert.equal(a.semantic.modelCalls,0);assert.equal(a.semantic.solverCalls,1);}
    if(mode==='unconfirmed'){assert.equal(a.semantic.status,'ASK');assert.equal(a.semantic.evidenceCalls,0);assert.equal(a.semantic.modelCalls,0);assert.equal(a.semantic.solverCalls,0);}
    if(mode==='residual')assert.ok(a.semantic.modelCalls>=1);
    rows.push({mode,status:a.semantic.status,modelCalls:a.semantic.modelCalls,reads:a.semantic.evidenceCalls,solves:a.semantic.solverCalls,makespan:a.semantic.makespan??null,effects:a.semantic.effects});
  }
  console.log(JSON.stringify({scope:'B01 Workshop structured representation DEV',pairedRows:rows,semanticParity:3,independentQualification:false}));
});
