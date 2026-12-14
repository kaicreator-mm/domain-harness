import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import {CliElement} from '@kaicreator/domain-harness';
import {planMaintenance} from '../../../native-domain-app/maintenance/plan.ts';
import {offers} from '../../../qualification/procurement-witness/offers.ts';
import {assessOffers} from '../../../qualification/procurement-witness/procurement.ts';
import {SolverElement,validateSchedule} from '../../../qualification/workshop/plan.ts';
const baseTasks=[['a','inspection',2],['a','repair',3],['a','qc',1],['b','inspection',1],['b','repair',2],['b','qc',2]].map(([order,machine,duration])=>({id:order+'-'+machine,order,stage:machine,machine,duration,after:machine==='inspection'?[]:[order+'-'+(machine==='repair'?'inspection':'repair')]}));
const cases=[
 {id:'compound-cost-duration',audience:'workshop and purchasing leads',task:'The purchasing lead says the new supplier explains the whole delay, while workshop suspects the longer repair. Explain why both changes need separate investigation and how the comparison can support a safe handover.',before:{demand:9},after:{demand:9,patch:{C:{price:650}},duration:4},option:{demand:9,patch:{C:{price:650}},duration:3}},
 {id:'compound-service-delivery',audience:'service manager',task:'The customer wants urgent service but asks whether relaxing the service requirement is a viable alternative. Explain the trade-off without treating permission to relax the requirement as granted.',before:{demand:8},after:{demand:8,patch:{C:{days:3}}},option:{demand:8,service:'normal',patch:{C:{days:3}}}},
 {id:'unknown-competitor',audience:'purchasing lead',task:'A colleague wants to proceed with the apparently affordable known supplier because the missing quote belongs to another supplier. Explain the significance of unknown competing evidence and whether the previous plan can be relied on.',before:{demand:9},after:{demand:9,patch:{B:{price:null}}},option:{demand:9,patch:{B:{price:750}}}},
 {id:'solver-infeasible-after-purchase',audience:'maintenance lead',task:'Purchasing reports a valid supply plan, so management assumes the repair can be promised. Explain the downstream scheduling constraint, and what a shorter-duration counterfactual does and does not establish.',before:{demand:6},after:{demand:6,patch:{C:{days:2}},duration:9},option:{demand:6,patch:{C:{days:2}},duration:4}},
 {id:'cost-vs-readiness',audience:'service and budget leads',task:'One team sees the higher total cost as evidence of worse readiness. Another prefers the smaller repair duration. Explain why the two objectives cannot be inferred from each other and what needs separate confirmation.',before:{demand:9},after:{demand:12,patch:{C:{price:400}},duration:2},option:{demand:12,patch:{C:{price:400}},duration:3}}
];
const rows=[];
for(const c of cases){
 const row={id:c.id,audience:c.audience,task:c.task,variants:{before:c.before,after:c.after,option:c.option}};
 for(const side of ['before','after','option']){
  const v=c[side],request={demand:v.demand,service:v.service??'urgent'};
  const snapshot={revision:'m144-'+c.id+'-'+side,offers:offers.offers.map(o=>({...o,...v.patch?.[o.id]}))};
  const tasks=baseTasks.map(t=>({...t,duration:t.id==='a-repair'?(v.duration??3):t.duration}));
  const stable=JSON.stringify({snapshot,tasks});
  const solver=new SolverElement(new CliElement(12000),process.env.DH_PYTHON,[fileURLToPath(new URL('../../../qualification/workshop/solver.py',import.meta.url))]);
  const trace=[],a=assessOffers(snapshot,request.demand,request.service);
  const result=await planMaintenance(request,{offers:snapshot,tasks,solver,current:()=>true,observe:e=>trace.push(e)});
  assert.equal(JSON.stringify({snapshot,tasks}),stable);
  const runIds=[...new Set(trace.map(e=>e.runId).filter(Boolean))];assert.equal(runIds.length,1);
  if(result.status==='COMPLETE'){const {purchase,schedule}=result.value;assert.equal(solver.calls,1);assert(validateSchedule(tasks,{revision:schedule.revision,horizon:12,closed:{repair:Array.from({length:purchase.days},(_,i)=>i)}},schedule.starts,schedule.makespan))}
  if(a.status==='COMPLETE'&&a.value.assessment.unknown.length)assert.equal(solver.calls,0);
  row[side]={request,snapshot,tasks,assessment:a.status==='COMPLETE'?a.value.assessment:a,result,solverCalls:solver.calls,runId:runIds[0],trace};
 }
 rows.push(row);console.log(JSON.stringify({id:c.id,variants:['before','after','option'].map(k=>({side:k,result:row[k].result,solverCalls:row[k].solverCalls,unknown:row[k].assessment.unknown,recommended:row[k].assessment.recommended}))}));
}
assert.equal(new Set(rows.flatMap(x=>['before','after','option'].map(k=>x[k].runId))).size,15);
const raw=JSON.stringify(rows,null,2)+'\n';writeFileSync(process.argv[2]+'/maintenance-residual-actual.json',raw);
const receipt={schema:'dh-r53-m144-maintenance-residual-evidence/v1',source:JSON.parse(readFileSync(process.argv[2]+'/source-pins.json')),node:process.version,cases:5,actualWorkflowRuns:15,solverCalls:rows.reduce((s,r)=>s+['before','after','option'].reduce((a,k)=>a+r[k].solverCalls,0),0),modelCalls:0,actualSha256:createHash('sha256').update(raw).digest('hex'),limits:['Synthetic compound and counterfactual snapshots, actual read-only nested Workflow and numerical solver, not customer data. Option is a separately executed hypothetical, not authorized action.']};
writeFileSync(process.argv[2]+'/receipt.json',JSON.stringify(receipt,null,2)+'\n');console.log(JSON.stringify(receipt));
