// M152: deterministic source-linked native evidence brief over exact previously executed Workflow results.
// Historical diagnostic only; no model, labels, case-specific lookup, or new Workflow execution.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
const [input,output]=process.argv.slice(2);
const raw=readFileSync(input),sha=x=>createHash('sha256').update(x).digest('hex');
assert.equal(sha(raw),'184426a0a4842417e49a7383fc6f0e37254903b27cf29312658483cff55fbc47');
const rows=JSON.parse(raw);assert.equal(rows.length,5);
const seen=new Set();
function state(s){
 assert(s.runId&&!seen.has(s.runId));seen.add(s.runId);assert(s.trace.some(e=>e.runId===s.runId));
 const complete=s.result.status==='COMPLETE',plan=complete?s.result.value:null;
 assert(s.solverCalls===0||s.solverCalls===1);
 if(complete){assert.equal(s.solverCalls,1);assert.equal(plan.sourceRevision,s.snapshot.revision);}
 return {runId:s.runId,revision:s.snapshot.revision,status:s.result.status,reason:s.result.reason?.code??null,solverExecuted:s.solverCalls===1,unknown:s.assessment.unknown,eligible:s.assessment.eligible,recommended:s.assessment.recommended,purchase:plan?.purchase??null,schedule:plan?.schedule??null};
}
function changes(x,y){
 const out=[];
 const add=(field,owner,before,after)=>{if(JSON.stringify(before)!==JSON.stringify(after))out.push({field,owner,before,after})};
 add('demand','budget/request owner',x.request.demand,y.request.demand);add('service','service authority',x.request.service,y.request.service);
 assert.deepEqual(x.snapshot.offers.map(o=>o.id),y.snapshot.offers.map(o=>o.id));
 x.snapshot.offers.forEach((o,i)=>{for(const k of Object.keys(o).filter(k=>k!=='id'))add('supplier:'+o.id+'.'+k,'purchasing',o[k],y.snapshot.offers[i][k])});
 assert.deepEqual(x.tasks.map(t=>t.id),y.tasks.map(t=>t.id));
 x.tasks.forEach((t,i)=>{for(const k of Object.keys(t).filter(k=>k!=='id'))add('task:'+t.id+'.'+k,'workshop',t[k],y.tasks[i][k])});
 return out;
}
function comparison(left,right,delta){
 let metrics=null;
 if(left.status==='COMPLETE'&&right.status==='COMPLETE'){
 const a=left.purchase,b=right.purchase;
 metrics={supplier:[a.id,b.id],cost:[a.cost,b.cost],deliveryDays:[a.days,b.days],makespanDays:[left.schedule.makespan,right.schedule.makespan],purchaseUnchanged:JSON.stringify(a)===JSON.stringify(b)};
 }
 return {fromRun:left.runId,toRun:right.runId,changed:delta,metrics};
}
const outputs=rows.map(row=>{
 const B=state(row.before),A=state(row.after),O=state(row.option);
 const ba=comparison(B,A,changes(row.before,row.after)),bo=comparison(B,O,changes(row.before,row.option)),oa=comparison(O,A,changes(row.option,row.after));
 const text=[],actions=new Set();
 const describe=(c,label)=>{
 const d=c.changed.map(x=>x.field+' '+JSON.stringify(x.before)+' → '+JSON.stringify(x.after)).join('; ')||'no changed input';
 let s=label+': '+d+'.';
 if(c.metrics){const m=c.metrics;s+=' Verified supplier '+m.supplier.join(' → ')+', cost '+m.cost.join(' → ')+', delivery days '+m.deliveryDays.join(' → ')+', makespan days '+m.makespanDays.join(' → ')+'.';
 if(m.purchaseUnchanged&&c.changed.length===1&&c.changed[0].field.startsWith('task:'))s+=' With identical purchase and only this task input changed, the schedule difference supports a conditional task-duration contribution within these tested snapshots, not a general causal law or procurement gain.';
 if(Math.sign(m.cost[1]-m.cost[0])!==0&&Math.sign(m.makespanDays[1]-m.makespanDays[0])!==0&&Math.sign(m.cost[1]-m.cost[0])!==Math.sign(m.makespanDays[1]-m.makespanDays[0]))s+=' Cost and readiness are distinct objectives: the observed movements do not imply each other.';
 }
 return s;
 };
 text.push(describe(ba,'Prior → current'),describe(bo,'Prior → hypothetical'),describe(oa,'Hypothetical → current'));
 if(ba.changed.some(x=>x.owner==='purchasing')&&ba.changed.some(x=>x.owner==='workshop'))text.push('Supplier-only attribution is not established; the procurement and workshop changes require separate investigation and coordination.');
 if(A.status==='UNKNOWN'){text.push('Current UNKNOWN ('+A.reason+'); solver '+(A.solverExecuted?'executed':'not executed')+'. Missing competing supplier evidence '+JSON.stringify(A.unknown)+' prevents relying on the known eligible or prior plan; the hypothetical does not resolve the actual missing fact.');actions.add('Obtain current authoritative missing supplier quote and rerun procurement and scheduling.');}
 if(A.status==='REJECT'){text.push('Current REJECT ('+A.reason+'); solver '+(A.solverExecuted?'executed':'not executed')+'. '+(A.recommended.length?'Eligible procurement exists but does not establish a feasible schedule.':''));}
 if(A.status==='COMPLETE')text.push('Current '+row.after.request.service+' plan is verified as a read-only feasible preview.');
 if(O.status==='COMPLETE'&&A.status!=='COMPLETE')text.push('The hypothetical has a verified preview, not proof of current feasibility or achievable changed assumptions.');
 const all=[...ba.changed,...bo.changed,...oa.changed];
 if(all.some(x=>x.owner==='purchasing'))actions.add('Purchasing: confirm current supplier facts and lead times.');
 if(all.some(x=>x.owner==='workshop'))actions.add('Workshop: confirm achievable task durations and resource readiness.');
 if(all.some(x=>x.owner==='budget/request owner'))actions.add('Request/budget owner: confirm changed demand and budget separately.');
 if(all.some(x=>x.owner==='service authority'))actions.add('Obtain explicit customer/authorized service revision before considering changed service; otherwise retain current requirement.');
 actions.add('Revalidate and rerun the joint plan before commitment; no purchase, service change or finish date is authorized by this brief.');
 return {id:row.id,sourceRuns:[B.runId,A.runId,O.runId],nativeStates:{B,A,O},comparisons:{ba,bo,oa},analysis:text.join(' '),next:[...actions],effects:0,modelCalls:0};
});
assert.equal(seen.size,15);
const bytes=Buffer.from(JSON.stringify(outputs,null,2)+'\n');writeFileSync(output,bytes);
console.log(JSON.stringify({schema:'dh-m152-d0-execution/v1',inputSha256:sha(raw),actualRowsSha256:sha(bytes),rows:outputs.length,reusedUniqueActualWorkflowRuns:seen.size,reusedSolverCalls:rows.reduce((n,r)=>n+r.before.solverCalls+r.after.solverCalls+r.option.solverCalls,0),newWorkflowRuns:0,newModelCalls:0,effects:0,node:process.version,heldout:'NOT_READ',authority:'historical diagnostic, no qualification'}));
