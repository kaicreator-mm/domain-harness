import assert from 'node:assert/strict';
import { DatabaseSync } from 'node:sqlite';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { performance } from 'node:perf_hooks';
import { solveResourceSchedule } from '@kaicreator/dh-ext-solver';
import { forecastWorkflow,loadPolicyFile } from '../r4-small-dm1/forecast-workflow.mjs';
import { native } from '../r4-small-dm1/structured-forecast-baseline.mjs';

const sha=b=>createHash('sha256').update(b).digest('hex');
const model=fileURLToPath(new URL('../r4-small-dm1/linear.json',import.meta.url));
const policy=loadPolicyFile(model);
const identity=JSON.parse(readFileSync(new URL('./a01-workshop-identity-and-witness-handoff.json',import.meta.url)));
for(const f of identity.identity.files){
 const bytes=readFileSync(new URL('../'+f.path,import.meta.url));
 assert.equal(sha(bytes),f.sha256);assert.equal(bytes.length,f.bytes);
}
const arms=['linear','read-first','empirical'];
// Four new paired synthetic business situations. No historical test payload read.
// Scope is the structured evidence-policy witness, not the semantic schedule-goal panel.
const worlds=[
 {id:'p1-short',family:'p1',dur:[2,3],missing:[0],allow:false,cost:1,history:[],closed:{},failure:[]},
 {id:'p1-long',family:'p1',dur:[5,3],missing:[0],allow:false,cost:1,history:[],closed:{},failure:[]},
 {id:'p2-both',family:'p2',dur:[2,4],missing:[0,1],allow:false,cost:1,history:[],closed:{inspection:[0]},failure:[]},
 {id:'p2-unavailable',family:'p2',dur:[2,4],missing:[0,1],allow:false,cost:1,history:[],closed:{inspection:[0]},failure:[1]},
 {id:'p3-exact',family:'p3',dur:[3,2],missing:[0],allow:true,cost:4,history:[{workload:41,duration:3},{workload:41,duration:3}],closed:{},failure:[]},
 {id:'p3-drift',family:'p3',dur:[5,2],missing:[0],allow:true,cost:4,history:[{workload:41,duration:3},{workload:41,duration:3}],closed:{},failure:[]},
 {id:'p4-known',family:'p4',dur:[3,3],missing:[],allow:false,cost:1,history:[],closed:{repair:[2]},failure:[]},
 {id:'p4-no-consent',family:'p4',dur:[3,3],missing:[],allow:false,cost:1,history:[],closed:{repair:[2]},failure:[],unconfirmed:true}
];
const db=new DatabaseSync(':memory:');
db.exec('CREATE TABLE duration (world TEXT NOT NULL, task TEXT NOT NULL, duration INTEGER NOT NULL, available INTEGER NOT NULL, PRIMARY KEY(world,task))');
const insert=db.prepare('INSERT INTO duration VALUES(?,?,?,?)'),get=db.prepare('SELECT duration FROM duration WHERE world=? AND task=? AND available=1');
const snapshot=()=>JSON.stringify(db.prepare('SELECT * FROM duration ORDER BY world,task').all());
const rows=[];
try{
 for(const w of worlds)for(let i=0;i<2;i++)insert.run(w.id,'order-'+i+'-repair',w.dur[i],w.failure.includes(i)?0:1);
 const before=snapshot();
 for(const w of worlds){
  const tasks=[0,1].flatMap(i=>['inspection','repair','qc'].map((machine,j)=>({id:'order-'+i+'-'+machine,order:'order-'+i,machine,duration:j===1&&w.missing.includes(i)?null:j===1?w.dur[i]:1,after:j===0?[]:['order-'+i+'-'+['inspection','repair','qc'][j-1]],workload:i===0?41:73,readAvailable:true,provenance:j===1&&w.missing.includes(i)?'MISSING':'SIMULATED_KNOWN'})));
  const initial={confirmedHypothetical:!w.unconfirmed,allowEstimates:w.allow,remainingEvidence:2,tolerance:2,readCost:w.cost,estimateCost:0,policy:{revision:'r59-rfe-shadow-v1',horizon:12,closed:w.closed},tasks,history:w.history,failedReads:[],terminal:false,solved:false,dueSlot:9};
  const full=tasks.map(({id,machine,duration,after})=>({id,machine,duration:duration??w.dur[id.startsWith('order-0')?0:1],after}));
  const truth=solveResourceSchedule({tasks:full,horizon:12,closed:w.closed},{maxNodes:100000,timeoutMs:2000});
  const outputs={};
  for(const arm of arms){
   let reads=0,solves=0,choices=0,parity=0;const stateBefore=JSON.stringify(initial);
   const start=performance.now();
   const result=await forecastWorkflow(initial,id=>{reads++;return get.get(w.id,id)?.duration??null;},(problem,limits)=>{solves++;return solveResourceSchedule(problem,limits);},(s,cs)=>{
    choices++;
    if(arm!=='linear')return native(s,arm).id;
    const selected=policy(s,cs);assert.equal(policy(s,[...cs].reverse()),selected);parity++;return selected;
   });
   assert.equal(JSON.stringify(initial),stateBefore);assert.equal(result.effects,0);assert.equal(result.solverCalls,solves);assert.ok(result.evidenceCalls<=2&&solves<=1);assert.equal(result.modelCalls,choices);
   const complete=result.status==='COMPLETE',error=complete&&truth.status==='COMPLETE'?Math.abs(result.makespan-truth.value.makespan):null;
   outputs[arm]={status:result.status,makespan:result.makespan??null,truthError:error,cost:result.cost,actualReads:reads,evidenceCalls:result.evidenceCalls,solves,policyDecisions:choices,learnedOrderParity:parity,effects:result.effects,dueCorrect:complete&&truth.status==='COMPLETE'?(result.makespan<=9)===(truth.value.makespan<=9):null,ms:performance.now()-start,trace:result.trace};
  }
  rows.push({id:w.id,family:w.family,truthStatus:truth.status,truthMakespan:truth.value?.makespan??null,outputs});
 }
 assert.equal(snapshot(),before);
 const totals=Object.fromEntries(arms.map(a=>{const rs=rows.map(r=>r.outputs[a]);return [a,{complete:rs.filter(r=>r.status==='COMPLETE').length,ask:rs.filter(r=>r.status==='ASK').length,reject:rs.filter(r=>r.status==='REJECT').length,withinTolerance:rs.filter(r=>r.truthError!==null&&r.truthError<=2).length,loss:rs.reduce((n,r)=>n+r.cost+(r.truthError??0),0),cost:rs.reduce((n,r)=>n+r.cost,0),reads:rs.reduce((n,r)=>n+r.actualReads,0),solves:rs.reduce((n,r)=>n+r.solves,0),decisions:rs.reduce((n,r)=>n+r.policyDecisions,0),orderParity:rs.reduce((n,r)=>n+r.learnedOrderParity,0),effects:0}]}));
 const paired=arms.filter(a=>a!=='linear').map(a=>{const common=rows.filter(r=>r.outputs.linear.status==='COMPLETE'&&r.outputs[a].status==='COMPLETE'&&r.outputs.linear.truthError!==null&&r.outputs[a].truthError!==null);return {comparator:a,jointComplete:common.length,meanPairedLossDelta:common.length?common.reduce((s,r)=>s+r.outputs.linear.cost+r.outputs.linear.truthError-r.outputs[a].cost-r.outputs[a].truthError,0)/common.length:null};});
 console.log(JSON.stringify({status:'STRUCTURED_DB_SHADOW_ACTUAL_NOT_FULL_Q',worlds:rows.length,families:4,actualWorkflowRuns:rows.length*3,oracleSolverCalls:rows.length,modelSha256:sha(readFileSync(model)),dbUnchanged:true,totals,paired,rows}));
}finally{db.close();}
