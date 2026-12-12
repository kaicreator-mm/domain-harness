import assert from 'node:assert/strict';
import {digest} from '../r55-domain-pipeline/pipeline.mjs';
const reasons={
 MISSING_TASK_FACT:['ASK','CLARIFY_TASKS'],MISSING_ORDER_STAGES:['ASK','CLARIFY_STAGES'],
 MODEL_LIMIT_OR_DUPLICATE:['REJECT','CORRECT_TASK_LIMIT'],REQUIRED_PRECEDENCE_MISSING:['REJECT','CORRECT_PRECEDENCE'],
 POLICY_INVALID:['REJECT','CORRECT_POLICY'],TASK_INVALID:['REJECT','CORRECT_TASKS'],ORDER_STAGES_INVALID:['REJECT','CORRECT_STAGES'],
 PRECEDENCE_CYCLE:['REJECT','CORRECT_CYCLE'],NO_FEASIBLE_PLAN:['REJECT','REVIEW_CONSTRAINTS'],
 UNKNOWN_STAGE:['UNKNOWN','VERIFY_STAGE'],MISSING_PREDECESSOR:['UNKNOWN','VERIFY_PREDECESSOR'],
 WORKSHOP_TOTAL_BUDGET:['FAILED','REVIEW_BUDGET'],DEPENDENCY_GRAPH_INCOMPLETE:['UNKNOWN','VERIFY_DEPENDENCIES'],
 SOLVER_NOT_OPTIMAL:['UNKNOWN','REVIEW_SOLVER'],SOLVER_RESPONSE_INVALID:['UNKNOWN','REVIEW_SOLVER'],
 INVALID_SOLVER_SCHEDULE:['UNKNOWN','REVIEW_SOLVER'],SOLVER_UNAVAILABLE:['UNKNOWN','REVIEW_SOLVER']
};
export function verifyPlan(request,v){
 const {tasks,policy,limits}=request,{starts,makespan,revision,impact}=v;
 assert.equal(revision,policy.revision);assert(typeof v.solver==='string'&&v.solver.length>0);
 assert(limits.maxCalls>=4&&limits.maxSteps>=8&&limits.maxDepth>=2);
 assert(Number.isSafeInteger(policy.horizon)&&policy.horizon>=8&&policy.horizon<=12);
 assert.equal(tasks.length,6);const by=new Map(tasks.map(t=>[t.id,t]));assert.equal(by.size,6);
 assert.deepEqual(Object.keys(starts).sort(),[...by.keys()].sort());
 const occupancy=new Set(),ends=new Map(),stages=['inspection','repair','qc'];
 for(const t of tasks){
  assert(stages.includes(t.stage)&&t.machine===t.stage);
  assert(Number.isSafeInteger(t.duration)&&t.duration>0&&Number.isSafeInteger(starts[t.id])&&starts[t.id]>=0);
  const end=starts[t.id]+t.duration;assert(end<=policy.horizon);ends.set(t.id,end);
  for(let k=starts[t.id];k<end;k++){
   const key=t.machine+':'+k;assert(!occupancy.has(key)&&!(policy.closed[t.machine]??[]).includes(k),'RESOURCE_CONFLICT');occupancy.add(key);
  }
 }
 for(const t of tasks)for(const a of t.after)assert(by.has(a)&&ends.get(a)<=starts[t.id],'PRECEDENCE');
 const orders=[...new Set(tasks.map(t=>t.order))];assert.equal(orders.length,2);
 for(const o of orders){
  const ts=tasks.filter(t=>t.order===o);assert.equal(ts.length,3);const [a,b,c]=stages.map(s=>ts.find(t=>t.stage===s));assert(a&&b&&c&&b.after.includes(a.id)&&c.after.includes(b.id));
 }
 assert.equal(makespan,Math.max(...ends.values()));
 const root=tasks.filter(t=>t.stage==='inspection').map(t=>t.id).sort()[0],seen=new Set([root]),queue=[root];
 while(queue.length){const id=queue.shift();for(const t of tasks)if(t.after.includes(id)&&!seen.has(t.id)){seen.add(t.id);queue.push(t.id)}}
 seen.delete(root);assert.deepEqual([...impact].sort(),[...seen].sort(),'IMPACT');
}
export function renderPlan(row,native,receipt,worldDigest){
 const lang=row.task.language;assert(['en','zh'].includes(lang)&&lang===row.language);
 const base={caseId:row.id,status:native.status,authority:'NONE',publication:'DRAFT_ONLY',evidence:{requestDigest:digest(row.task.request),worldDigest,resultDigest:digest(native)}};
 if(native.status==='COMPLETE'){
  const v=native.value;verifyPlan(row.task.request,v);
  const facts={...v,dispatch:'NOT_GRANTED'};assert.deepEqual(receipt,{...base,facts});
  const timeline=row.task.request.tasks.map(t=>({id:t.id,machine:t.machine,start:v.starts[t.id],end:v.starts[t.id]+t.duration})).sort((a,b)=>a.start-b.start||a.id.localeCompare(b.id));
  return {...base,language:lang,action:'REPORT_FEASIBLE_DRAFT_ONLY',facts,timeline,text:lang==='en'?'Verified feasible synthetic draft; makespan '+v.makespan+'. No dispatch authorization.':'已核验的模拟可行草案；总工期 '+v.makespan+'。未授予调度权限。'};
 }
 assert(!Object.hasOwn(native,'value'));const code=native.reason?.code,m=reasons[code];assert(m&&m[0]===native.status);
 assert.deepEqual(receipt,{...base,reasonCode:code});
 return {...base,language:lang,action:m[1],reasonCode:code,text:lang==='en'?'No schedule released. Review '+code+'.':'未发布排程。复核原因：'+code+'。'};
}
