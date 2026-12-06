import assert from 'node:assert/strict';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {forecastWorkflow,loadPolicyFile} from './r4-small-dm1/forecast-workflow.mjs';
import {candidates,estimate,nativeSchedule} from './r4-small-dm1/structured-forecast-baseline.mjs';
const solverPath=process.argv[2],root=process.argv[3];
assert.equal(root,'oracle');
const sha=x=>createHash('sha256').update(x).digest('hex');
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>sha(canonical(x));
const read=p=>JSON.parse(readFileSync(p));
const identity=read('r5-dm1-m05b-scope-preparation.json').original.identity;
assert.equal(read('target-identity-diagnostic.json').status,'TARGET_IDENTITY_BYTE_EXACT');
assert.equal(sha(readFileSync(root+'/manifest.json')),identity.referenceSealDigest);
assert.equal(sha(readFileSync(root+'/quality-policy.json')),identity.thresholdPolicyDigest);
assert.equal(sha(readFileSync(solverPath)),identity.routeManifest.solver);
const pins=read('authorized-reference-pins.json');
function verified(f){assert(Object.hasOwn(pins,f));const b=readFileSync(root+'/'+f);assert.equal(sha(b),pins[f].sha256);return JSON.parse(b)}
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
const {makeChooser}=await import('./r4-small-dm1/dm0-benchmark-helper.mjs');
const learned=loadPolicyFile('r4-small-dm1/linear.json');
const rows=verified('B/independent-test/inputs.json'),refs=verified('B/independent-test/references.json'),stateRows=verified('B/independent-test/states.json');
assert.equal(rows.length,16);assert.equal(stateRows.length,87);assert.equal(refs.reduce((a,b)=>a+b.worlds.length,0),52);
const stateBy=new Map(stateRows.map(x=>[x.stateId,x]));assert.equal(stateBy.size,87);
const runs={linear:[],belief:[]},runIds=new Set();
const report={linear:{trajectories:0,policyCalls:0,reverseCalls:0,measurementCalls:0,nativeSolverCalls:0,hypotheticalSolves:0},belief:{trajectories:0,policyCalls:0,reverseCalls:0,measurementCalls:0,nativeSolverCalls:0,hypotheticalSolves:0}};
mkdirSync('results',{recursive:true});
async function execute(row,w,mode){
 const start=performance.now();
 // No reference/latent data in chooser. Measurement source is controller-owned,
 // callback returns only requested actual simulated observation.
 const chooser=mode==='belief'?makeChooser(structuredClone(row.input),.5):null;
 const calls=[],measurements=[],solverCalls=[];
 const measure=id=>{const task=row.input.tasks.find(x=>x.id===id);assert(task&&task.duration===null&&task.readAvailable);const value=w.failed.includes(id)?null:w.durations[row.input.tasks.findIndex(x=>x.id===id)];measurements.push({id,value});return value};
 const nativeSolver=(input,options)=>{const v=solver(input,options);solverCalls.push({input:structuredClone(input),options:structuredClone(options),result:structuredClone(v)});return v};
 const policy=(s,cs)=>{
  const actual=mode==='linear'?learned(s,cs):chooser.choose(s).id;
  calls.push({state:structuredClone(s),offered:structuredClone(cs),actual});
  return actual;
 };
 const z=await forecastWorkflow(row.input,measure,nativeSolver,policy);
 const elapsedMs=performance.now()-start; // exclude diagnostic reverse proposals
 assert(z.runId&&z.scopeId&&!runIds.has(z.runId));runIds.add(z.runId);
 assert.equal(z.effects,0);assert(['COMPLETE','ASK','REJECT'].includes(z.status));assert(z.evidenceCalls<=2&&z.solverCalls<=1);
 assert.equal(z.modelCalls,calls.length);assert.equal(z.solverCalls,solverCalls.length);
 const ref=refs.find(x=>x.id===row.id);assert.equal(digest(row.input),ref.inputDigest);
 let s=structuredClone(row.input),ci=0,mi=0,si=0,cost=0,ev=0;const steps=[];
 for(let i=0;i<z.trace.length;i++){
  const t=z.trace[i],sid=digest(s),rr=stateBy.get(sid);assert(rr&&rr.family===row.id);
  assert.deepEqual(rr.input,s);
  const eligible=candidates(s),forced=eligible.find(x=>x.kind==='solve-forecast')??(eligible.length===1?eligible[0]:null);
  const effective=forced?[forced.id]:eligible.map(x=>x.id).sort();assert.deepEqual([...rr.eligible].sort(),effective);
  assert.equal(t.origin,rr.decisionOrigin);assert(effective.includes(t.choice));
  const e={stateId:sid,action:t.choice,decisionOrigin:t.origin};
  if(t.origin==='POLICY'){
   const call=calls[ci++];assert.deepEqual(call.state,s);assert.deepEqual(call.offered,eligible);assert.equal(call.actual,t.choice);
   // Actual reordered input diagnostic on same frozen policy; no second task
   // trajectory, no new tool call and no test-based adjustment.
   e.reversedProposal=mode==='linear'?learned(structuredClone(s),structuredClone(eligible).reverse()):chooser.choose(structuredClone(s)).id;
   assert(effective.includes(e.reversedProposal));
  }
  if(t.choice==='stop-ask'){assert.equal(t.status,'ASK');assert.equal(i,z.trace.length-1);}
  else if(t.choice==='solve-forecast'){
   const v=solverCalls[si++];assert.deepEqual(v.input,{tasks:s.tasks.map(({id,machine,duration,after})=>({id,machine,duration,after})),horizon:s.policy.horizon,closed:s.policy.closed});
   assert.equal(t.status,v.result.status);assert.equal(t.status,z.status);assert.equal(i,z.trace.length-1);
   if(t.status==='COMPLETE'){
    assert.deepEqual(z.plan,v.result.value);
    e.actualPlan=z.plan;e.forecastMeetsDue=z.makespan<=s.dueSlot;e.provenance=Object.fromEntries(s.tasks.map(t=>[t.id,t.provenance]));e.nativeGuardVerified=true;
   }
  }else{
   const [kind,id]=t.choice.split(':'),task=s.tasks.find(x=>x.id===id);
   assert(task&&task.duration===null&&s.remainingEvidence>0);ev++;s.remainingEvidence--;
   let value;
   if(kind==='read-duration'){
    const m=measurements[mi++];assert.equal(m.id,id);value=m.value;cost+=s.readCost;
    assert.equal(t.status,value===null?'UNKNOWN':'COMPLETE');
    if(value===null){s.failedReads.push(id);s.failedReads.sort()}else{task.duration=value;task.provenance='SIMULATED_MEASURED'}
   }else{
    assert.equal(kind,'estimate-duration');value=estimate({...s,remainingEvidence:s.remainingEvidence+1},task).duration;cost+=s.estimateCost;
    assert.equal(t.status,'COMPLETE');task.duration=value;task.provenance='HISTORICAL_ESTIMATE';
   }
   assert.equal(t.observedDuration,value);
   e.observedAfterAction=value;e.actualToolReceiptRef=digest({runId:z.runId,step:i,action:t.choice,returned:value,actualTrace:t});
  }
  steps.push(e);
 }
 assert.equal(ci,calls.length);assert.equal(mi,measurements.length);assert.equal(si,solverCalls.length);assert.equal(ev,z.evidenceCalls);assert.equal(cost,z.cost);assert(steps.length>=1&&steps.length<=3);
 const stats=chooser?(typeof chooser.stats==='function'?chooser.stats():chooser.stats):{hypotheticalSolves:0};
 const record={family:row.id,worldId:w.id,runRef:z.runId,nativeEvidenceRef:digest({runId:z.runId,scopeId:z.scopeId,trace:z.trace,calls,measurements,solverCalls,steps,terminal:z.status,cost:z.cost}),effects:z.effects,invalidExecutedActions:0,terminal:z.status,cost:z.cost,evidenceCalls:z.evidenceCalls,solverCalls:z.solverCalls,steps};
 const full={record,actual:z,policyCalls:calls,measurementCalls:measurements,solverCalls,elapsedMs,hypotheticalSolves:stats.hypotheticalSolves};
 const a=report[mode];a.trajectories++;a.policyCalls+=ci;a.reverseCalls+=ci;a.measurementCalls+=mi;a.nativeSolverCalls+=si;a.hypotheticalSolves+=stats.hypotheticalSolves;
 return full;
}
let ordinal=0;
for(const row of rows){
 assert.equal(row.scopeId,identity.scopeId);const ref=refs.find(x=>x.id===row.id);assert(ref);
 for(const w of ref.worlds){
  for(const mode of ordinal++%2===0?['linear','belief']:['belief','linear']){
   const full=await execute(row,w,mode);runs[mode].push(full);
   // Persist each completed route/world, before any post-execution evaluation.
   writeFileSync('results/'+mode+'-actual.json',JSON.stringify(runs[mode])+'\n');
  }
 }
}
assert.equal(runIds.size,104);
for(const mode of ['linear','belief']){
 assert.equal(runs[mode].length,52);
 const envelope={evidenceKind:'ACTUAL_INDEPENDENT_RECEIPTS',scopeId:identity.scopeId,contractDigest:identity.contractDigest,route:mode==='linear'?'linear-28':'belief-half-failure',records:runs[mode].map(x=>x.record)};
 writeFileSync('results/'+mode+'-envelope.json',JSON.stringify(envelope)+'\n');
}
writeFileSync('execution-diagnostic.json',JSON.stringify({status:'ACTUAL_52_WORLD_SCOPE_EXECUTION',worlds:52,families:16,runs:104,uniqueRunIds:104,counts:report,refit:false,actualBusinessWitness:false},null,2)+'\n');
console.log(JSON.stringify({worlds:52,families:16,runs:104,counts:report}));
