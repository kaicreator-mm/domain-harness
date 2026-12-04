import assert from 'node:assert/strict';
import {mkdtemp,writeFile,readFile,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {createHash} from 'node:crypto';
import {InteractionElement} from '@kaicreator/domain-harness';
import type {ExecutionFlowSnapshot} from '@kaicreator/domain-harness';
import {contentFingerprint,fileFingerprint} from '@kaicreator/dh-ext-data';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {verifyNativeFeedback} from './native-feedback.js';
import {SourceEvidence} from './projection.js';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {runCatalogReasoning} from '../../native-domain-app/combined/catalog-reasoning.js';
import {digest as historicalDigest} from '../../native-domain-app/combined/catalog-experience.js';
import {WorkshopElement,baseline,downtime,type Task} from '../workshop/plan.js';

const demand={isbn:demoIsbn,revision:demoRevision,quantity:2,budgetCents:4000};
const env=await openCatalogDemo();
const evidence=[];
try{
  for(const input of [demand,{...demand,quantity:undefined}]){
    const recorder=new SourceEvidence('catalog',demoRevision);
    let flow:ExecutionFlowSnapshot|undefined;
    const result=await runCatalogReasoning(env.catalog,input.quantity===undefined?{isbn:input.isbn,revision:input.revision,budgetCents:input.budgetCents}:demand,{
      interaction:new InteractionElement({onPrompt:(prompt,element)=>{
        const submitted=element.submit({intentId:prompt.intentId,revision:prompt.revision,decisionKey:prompt.decisionKey,action:'submit',values:{quantity:3}});
        assert.equal(submitted.accepted,true);
      }}),
      topology:'replace',current:()=>true,observeValue:v=>recorder.observe(v),executionFlow:v=>{flow=v;}
    });
    assert.ok(flow);
    const runId=flow.records[0]?.runId;assert.ok(runId);
    const report=recorder.finish(result,runId);
    assert.ok(report.rows.every(r=>flow?.records.some(f=>f.runId===r.runId&&f.scopeId===r.scopeId)));
    if(input.quantity===undefined){assert.equal(result.status,'ASK');assert.equal(report.rows.length,0);assert.equal(report.validation,'NOT_REACHED');}
    else{
      assert.equal(result.status,'COMPLETE');assert.equal(report.validation,'PASSED');assert.equal(report.rows.length,3);
      assert.equal(report.lineage.length,2);
      assert.equal(report.rows[0]?.inputDigest,historicalDigest({...demand,quantity:3}));
      assert.equal(report.rows[0]?.inputDigest,contentFingerprint({...demand,quantity:3}));
      if(result.status==='COMPLETE')assert.equal(result.value.final.quantity,3);
    }
    evidence.push(report);
  }
}finally{await env.close();}
const tasks:readonly Task[]=[
 {id:'a-inspect',order:'a',stage:'inspection',machine:'inspection',duration:2,after:[]},
 {id:'a-repair',order:'a',stage:'repair',machine:'repair',duration:3,after:['a-inspect']},
 {id:'a-qc',order:'a',stage:'qc',machine:'qc',duration:1,after:['a-repair']},
 {id:'b-inspect',order:'b',stage:'inspection',machine:'inspection',duration:1,after:[]},
 {id:'b-repair',order:'b',stage:'repair',machine:'repair',duration:2,after:['b-inspect']},
 {id:'b-qc',order:'b',stage:'qc',machine:'qc',duration:2,after:['b-repair']}
];
const limits={maxCalls:4,maxSteps:8,maxDepth:2};
const solver={solve:(input:readonly Task[],p:typeof baseline)=>Promise.resolve(solveResourceSchedule({tasks:input,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000}))};
for(const [i,p] of [baseline,downtime].entries()){
  const recorder=new SourceEvidence('workshop',p.revision);
  const result=await new WorkshopElement(solver,p,{solverId:'native-bounded-schedule',solverRevision:'1',observe:v=>recorder.observe(v)}).run(tasks,limits);
  const report=recorder.finish(result);
  assert.equal(result.status,'COMPLETE');assert.equal(report.validation,'PASSED');assert.equal(report.rows.length,3);assert.equal(report.lineage.length,2);
  if(result.status==='COMPLETE')assert.equal(result.value.makespan,[7,10][i]);
  assert.equal(report.rows[1]?.implementation,'native-bounded-schedule');
  evidence.push(report);
}
const early=new SourceEvidence('workshop',baseline.revision);
const rejected=await new WorkshopElement(solver,baseline,{solverId:'native-bounded-schedule',solverRevision:'1',observe:v=>early.observe(v)}).run([],limits);
const report=early.finish(rejected);
assert.equal(rejected.status,'ASK');assert.equal(report.rows.length,1);assert.equal(report.validation,'NOT_REACHED');assert.equal(report.lineage.length,0);
evidence.push(report);
const dir=await mkdtemp(join(tmpdir(),'dh-source-evidence-'));
try{
  await verifyNativeFeedback(dir,evidence);
  const path=join(dir,'evidence.json');await writeFile(path,JSON.stringify(evidence));
  const actual=await fileFingerprint(path,65536);
  if(process.env.DH_SOURCE_EVIDENCE_OUT){
    await writeFile(process.env.DH_SOURCE_EVIDENCE_OUT,await readFile(path),{flag:'wx'});
    assert.equal(await fileFingerprint(process.env.DH_SOURCE_EVIDENCE_OUT,65536),actual);
  }
  assert.equal(actual,createHash('sha256').update(await readFile(path)).digest('hex'));
  console.log(JSON.stringify({status:'SOURCE_EVIDENCE_PASS_SCOPED',domains:['catalog','workshop'],runs:evidence.map(e=>({domain:e.domain,status:e.terminal.status,validation:e.validation,actualObservations:e.rows.length,actualLineage:e.lineage.length})),fileSha256:actual}));
}finally{await rm(dir,{recursive:true,force:true});}
