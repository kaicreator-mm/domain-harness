import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {CliElement} from '@kaicreator/domain-harness';
import {planMaintenance} from '../../../native-domain-app/maintenance/plan.ts';
import {offers} from '../../../qualification/procurement-witness/offers.ts';
import {assessOffers} from '../../../qualification/procurement-witness/procurement.ts';
import {SolverElement,validateSchedule} from '../../../qualification/workshop/plan.ts';
const tasks=[['a','inspection',2],['a','repair',3],['a','qc',1],['b','inspection',1],['b','repair',2],['b','qc',2]].map(([order,machine,duration])=>({id:order+'-'+machine,order,stage:machine,machine,duration,after:machine==='inspection'?[]:[order+'-'+(machine==='repair'?'inspection':'repair')]}));
const cases=[
 ['demand',6,9,{},3,'workshop supervisor','Explain readiness impact and what to confirm before a completion date.'],
 ['price',6,6,{price:650},3,'purchasing lead','Explain selection change, operational effect and next action.'],
 ['delivery',6,6,{days:3},3,'service manager','Explain why unchanged price does not guarantee eligibility and how delivery affects repair.'],
 ['missing',6,6,{price:null},3,'purchasing lead','Explain missing evidence and the downstream commitment to withhold.'],
 ['duration',6,6,{},5,'workshop supervisor','Distinguish purchase and repair duration changes and completion risk.']
];
const rows=[];
for(const [id,d0,d1,patch,duration,audience,question] of cases){
 const row={id,audience,question,change:{d0,d1,patch,duration}};
 for(const side of ['before','after']){
  const changed=side==='after',request={demand:changed?d1:d0,service:'urgent'};
  const snapshot={revision:'m143-'+id+'-'+side,offers:offers.offers.map(o=>({...o,...(changed&&o.id==='C'?patch:{})}))};
  const ts=tasks.map(t=>({...t,duration:changed&&t.id==='a-repair'?duration:t.duration}));
  const input=JSON.stringify({snapshot,ts});
  const solver=new SolverElement(new CliElement(12000),process.env.DH_PYTHON,[fileURLToPath(new URL('../../../qualification/workshop/solver.py',import.meta.url))]);
  const trace=[],assessment=assessOffers(snapshot,request.demand,request.service);
  const result=await planMaintenance(request,{offers:snapshot,tasks:ts,solver,current:()=>true,observe:e=>trace.push(e)});
  assert.equal(JSON.stringify({snapshot,ts}),input);
  const runs=[...new Set(trace.map(e=>e.runId).filter(Boolean))];assert.equal(runs.length,1);
  if(result.status==='COMPLETE'){const {purchase,schedule}=result.value;assert.equal(solver.calls,1);assert(validateSchedule(ts,{revision:schedule.revision,horizon:12,closed:{repair:Array.from({length:purchase.days},(_,i)=>i)}},schedule.starts,schedule.makespan))}
  if(assessment.status==='COMPLETE'&&assessment.value.assessment.unknown.length)assert.equal(solver.calls,0);
  row[side]={request,snapshot,tasks:ts,assessment:assessment.status==='COMPLETE'?assessment.value.assessment:assessment,result,solverCalls:solver.calls,runId:runs[0],trace};
 }
 rows.push(row);console.log(JSON.stringify({id,before:row.before.result,after:row.after.result,beforeSolver:row.before.solverCalls,afterSolver:row.after.solverCalls}));
}
assert.equal(new Set(rows.flatMap(r=>[r.before.runId,r.after.runId])).size,10);
const raw=JSON.stringify(rows,null,2)+'\n';writeFileSync(process.argv[2]+'/maintenance-actual.json',raw);
const receipt={schema:'dh-r53-m143-maintenance-evidence/v1',source:JSON.parse(readFileSync(process.argv[2]+'/source-pins.json')),node:process.version,cases:rows.length,actualWorkflowRuns:10,solverCalls:rows.reduce((s,r)=>s+r.before.solverCalls+r.after.solverCalls,0),modelCalls:0,actualSha256:createHash('sha256').update(raw).digest('hex'),limits:['Synthetic changed snapshots; actual nested workflow and external numerical solver, not customer or DM2 qualification.','Read-only native route; no provider or heldout.']};
writeFileSync(process.argv[2]+'/receipt.json',JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt));
