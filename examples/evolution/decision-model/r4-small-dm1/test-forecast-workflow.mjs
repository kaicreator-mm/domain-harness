import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {forecastWorkflow,loadPolicyFile} from './forecast-workflow.mjs';
const [solverPath,root,out]=process.argv.slice(2);
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
const sha=b=>createHash('sha256').update(b).digest('hex');
const raw=readFileSync(root+'/manifest.json');assert.equal(sha(raw),'a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e');
const m=JSON.parse(raw);
const read=p=>{assert.match(p,/^B\/validation\/(inputs|references)\.json$/);const b=readFileSync(root+'/'+p);assert.equal(sha(b),m.files[p].sha256);return JSON.parse(b)};
const inputs=read('B/validation/inputs.json'),refs=read('B/validation/references.json');
const policy=loadPolicyFile(out+'/linear.json'),prior=JSON.parse(readFileSync(out+'/receipt.json')).validation.results,results=[];
for(const row of inputs){
 const ref=refs.find(r=>r.id===row.id);
 for(const w of ref.worlds){
  const measurement=id=>w.failed.includes(id)?null:w.durations[row.input.tasks.findIndex(t=>t.id===id)];
  const r=await forecastWorkflow(row.input,measurement,solver,policy);
  assert(r.runId&&r.scopeId&&r.effects===0&&r.evidenceCalls<=2&&r.solverCalls<=1);
  const e=r.status==='COMPLETE'?Math.abs(r.makespan-w.actualMakespan):null;
  const p=prior.find(x=>x.world===w.id);
  assert(p&&p.status===r.status&&p.error===e&&p.cost===r.cost&&p.evidenceCalls===r.evidenceCalls&&p.solverCalls===r.solverCalls);
  results.push({family:row.id,world:w.id,error:e,...r});
 }
}
const missing=inputs.find(row=>row.input.tasks.some(t=>t.duration===null)&&row.input.remainingEvidence>0&&row.input.tasks.some(t=>t.duration===null&&t.readAvailable));
const bad=await forecastWorkflow(missing.input,()=>{throw Error('invalid proposal must not execute read')},solver,()=> 'invented-effect');
assert.equal(bad.status,'REJECT');assert.equal(bad.reason,'NATIVE_MASK');assert.equal(bad.evidenceCalls,0);assert.equal(bad.solverCalls,0);
const complete=results.filter(r=>r.status==='COMPLETE');
const report={schema:'dh-r4-dm1-sdk-workflow-development/v1',status:'ACTUAL_NATIVE_WORKFLOW_DEV_NOT_QUALIFIED',split:'validation',cases:results.length,complete:complete.length,ask:results.filter(r=>r.status==='ASK').length,parity:results.length,modelCalls:results.reduce((a,r)=>a+r.modelCalls,0),nativeEvidenceCalls:results.reduce((a,r)=>a+r.evidenceCalls,0),nativeSolverCalls:results.reduce((a,r)=>a+r.solverCalls,0),effects:0,invalidProposal:bad,modelSha256:sha(readFileSync(out+'/linear.json')),solverSha256:sha(readFileSync(solverPath)),runnerSha256:sha(readFileSync(new URL(import.meta.url))),workflowSha256:sha(readFileSync(new URL('./forecast-workflow.mjs',import.meta.url))),featureSha256:sha(readFileSync(new URL('./structured-feature-runtime.mjs',import.meta.url))),scope:'Ordinary StandardWorkflowSession, structured scoring, simulator measurement outcomes, actual native solver, no train or independent-test inputs at runtime. No production qualification.',rows:results};
writeFileSync(out+'/workflow-dev-receipt.json',JSON.stringify(report,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({...report,rows:undefined}));
