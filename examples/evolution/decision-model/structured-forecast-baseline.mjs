import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { readFileSync,writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { performance } from 'node:perf_hooks';

// Business-level technical simulator. No production observations or sealed test inputs.
const kinds=['read-duration','estimate-duration','solve-forecast','stop-ask'];
const sha=b=>createHash('sha256').update(b).digest('hex');
const clone=x=>structuredClone(x);
const okInt=(n,a,b)=>Number.isSafeInteger(n)&&n>=a&&n<=b;
const candidates=s=>{
  const out=[{id:'stop-ask',kind:'stop-ask',taskId:null}];
  if(!s.confirmedHypothetical||s.terminal)return out;
  const missing=s.tasks.filter(t=>t.duration===null);
  if(!missing.length&&!s.solved)out.push({id:'solve-forecast',kind:'solve-forecast',taskId:null});
  if(s.remainingEvidence>0)for(const t of missing){
    if(t.readAvailable&&!s.failedReads.includes(t.id))out.push({id:'read-duration:'+t.id,kind:'read-duration',taskId:t.id});
    if(s.allowEstimates){
      const e=estimate(s,t);
      // Native uncertainty permission is a conservative empirical proxy, NOT a statistical guarantee.
      const spent=s.tasks.filter(q=>q.provenance==='HISTORICAL_ESTIMATE').reduce((n,q)=>n+(estimate(s,q)?.spread??13),0);
      if(e&&spent+e.spread<=s.tolerance)out.push({id:'estimate-duration:'+t.id,kind:'estimate-duration',taskId:t.id});
    }
  }
  return out;
};
function validateState(s){
 assert.ok(typeof s.confirmedHypothetical==='boolean'&&typeof s.allowEstimates==='boolean');
 assert.ok(okInt(s.remainingEvidence,0,2)&&okInt(s.tolerance,0,12)&&okInt(s.readCost,0,12)&&okInt(s.estimateCost,0,12));
 assert.ok(okInt(s.policy.horizon,8,12)&&s.tasks.length===6&&new Set(s.tasks.map(t=>t.id)).size===6);
 assert.ok(s.tasks.every(t=>t.duration===null||okInt(t.duration,1,12)));
 assert.ok(s.tasks.every(t=>okInt(t.workload,1,100)&&typeof t.readAvailable==='boolean'));
 assert.ok(s.history.every(h=>okInt(h.workload,1,100)&&okInt(h.duration,1,12)));
 assert.ok(s.tasks.every(t=>t.after.every(a=>s.tasks.some(x=>x.id===a))));
 assert.ok(Array.isArray(s.failedReads)&&s.failedReads.every(id=>s.tasks.some(t=>t.id===id)));
 return s;
}
const estimate=(s,t)=>{
 const d=s.history.filter(h=>h.workload===t.workload).map(h=>h.duration).sort((a,b)=>a-b);
 if(!d.length)return null;
 return {duration:Math.round(d.reduce((a,b)=>a+b,0)/d.length),spread:d.at(-1)-d[0],count:d.length};
};
function features(s,c){
 const t=s.tasks.find(t=>t.id===c.taskId),e=t?estimate(s,t):null;
 // IDs only bind outputs, never ordinal features. Native eligibility is external.
 return [...kinds.map(k=>Number(k===c.kind)),s.remainingEvidence/2,s.tasks.filter(t=>t.duration===null).length/6,
  s.tolerance/12,s.readCost/12,s.estimateCost/12,t?t.workload/100:0,e?e.spread/12:0,e?Math.min(e.count,10)/10:0,
  Number(!!t?.readAvailable),Number(!!e),Number(s.allowEstimates)];
}
const dot=(a,b)=>a.reduce((n,v,i)=>n+v*b[i],0);
export function select(s,weights,offered=candidates(s)){
 validateState(s);
 const legal=new Map(candidates(s).map(c=>[c.id,c]));
 const allowed=offered.map(c=>legal.get(c.id)).filter(Boolean);
 assert.equal(new Set(allowed.map(c=>c.id)).size,allowed.length,'DUPLICATE_CANDIDATE');
 if(!allowed.length)return {id:'stop-ask',kind:'stop-ask',taskId:null};
 return allowed.map(c=>({c,score:dot(weights,features(s,c))})).sort((a,b)=>b.score-a.score||a.c.id.localeCompare(b.c.id))[0].c;
}
function native(s,mode){
 const cs=candidates(s);
 if(cs.some(c=>c.kind==='solve-forecast'))return cs.find(c=>c.kind==='solve-forecast');
 const reads=cs.filter(c=>c.kind==='read-duration').sort((a,b)=>a.id.localeCompare(b.id));
 const est=cs.filter(c=>c.kind==='estimate-duration').sort((a,b)=>a.id.localeCompare(b.id));
 if(mode==='read-first')return reads[0]??cs[0];
 // Simple empirical uncertainty proxy, not learned, no future result in input.
 const preferred=est.find(c=>{const t=s.tasks.find(x=>x.id===c.taskId),e=estimate(s,t);return e.spread<=s.tolerance&&s.estimateCost+e.spread<=s.readCost;});
 return preferred??reads[0]??est.find(c=>estimate(s,s.tasks.find(t=>t.id===c.taskId)).spread<=s.tolerance)??cs[0];
}
function nativeSchedule(s,solver){
 const tasks=s.tasks.map(({id,machine,duration,after})=>({id,machine,duration,after}));
 const r=solver({tasks,horizon:s.policy.horizon,closed:s.policy.closed},{maxNodes:100000,timeoutMs:2000});
 if(r.status==='COMPLETE'){
   const {starts,makespan}=r.value;
   assert.ok(Object.keys(starts).length===tasks.length);
   for(const t of tasks){const st=starts[t.id],en=st+t.duration;assert.ok(okInt(st,0,s.policy.horizon)&&en<=s.policy.horizon);
     assert.ok(t.after.every(a=>starts[a]+tasks.find(x=>x.id===a).duration<=st));
     assert.ok(!(s.policy.closed[t.machine]??[]).some(k=>st<=k&&k<en));
     assert.ok(tasks.every(q=>q.id===t.id||q.machine!==t.machine||st>=starts[q.id]+q.duration||starts[q.id]>=en));}
   assert.equal(makespan,Math.max(...tasks.map(t=>starts[t.id]+t.duration)));
 }
 return r;
}
function run(initial,measurement,solver,choose){
 const s=validateState(clone(initial)),trace=[];let cost=0,evidenceCalls=0,solverCalls=0;
 for(let i=0;i<4;i++){
   const eligible=candidates(s);
   // A resolved forecast or a forced stop is native, not a learned choice.
   const forced=eligible.find(x=>x.kind==='solve-forecast')??(eligible.length===1?eligible[0]:null);
   const c=forced??choose(s);const legal=eligible.find(x=>x.id===c.id);
   if(!legal)return {status:'REJECT',reason:'NATIVE_MASK',trace,cost,evidenceCalls,solverCalls,effects:0};
   const before=clone(s);
   if(legal.kind==='stop-ask')return {status:'ASK',trace:[...trace,{before,choice:legal,decisionOrigin:forced?'NATIVE':'POLICY',result:{status:'ASK'}}],cost,evidenceCalls,solverCalls,effects:0};
   if(legal.kind==='solve-forecast'){
     assert.equal(solverCalls,0);solverCalls++;const result=nativeSchedule(s,solver);
     return {status:result.status,plan:result.value??null,trace:[...trace,{before,choice:legal,decisionOrigin:forced?'NATIVE':'POLICY',result}],cost,evidenceCalls,solverCalls,effects:0,provenance:s.tasks.map(t=>({id:t.id,kind:t.provenance}))};
   }
   assert.ok(s.remainingEvidence>0);s.remainingEvidence--;evidenceCalls++;
   const t=s.tasks.find(x=>x.id===legal.taskId);
   let result;
   if(legal.kind==='read-duration'){
     cost+=s.readCost;const v=measurement(t.id);
     if(okInt(v,1,12)){t.duration=v;t.provenance='SIMULATED_MEASURED';result={status:'COMPLETE',duration:v};}
     else{s.failedReads.push(t.id);result={status:'UNKNOWN'};}
   }else{
     cost+=s.estimateCost;const e=estimate(s,t);assert.ok(e);t.duration=e.duration;t.provenance='HISTORICAL_ESTIMATE';result={status:'COMPLETE',...e};
   }
   trace.push({before,choice:legal,decisionOrigin:forced?'NATIVE':'POLICY',result});
 }
 throw Error('UNBOUNDED_TECHNICAL_LOOP');
}
function makeCase(i){
 const missing=i%3===0?[]:i%3===1?['a-repair']:['a-repair','b-repair'];
 const tasks=[['a','inspection',1],['a','repair',2+(i%3)],['a','qc',1],['b','inspection',2],['b','repair',2+(i%2)],['b','qc',1]].map(([o,m,d],k)=>({id:o+'-'+m,order:o,machine:m,duration:d,after:m==='inspection'?[]:[o+'-'+(m==='repair'?'inspection':'repair')],workload:o==='a'?4:8,readAvailable:true,provenance:'SIMULATED_KNOWN'}));
 const truth=Object.fromEntries(tasks.map(t=>[t.id,t.duration]));
 for(const t of tasks)if(missing.includes(t.id)){t.duration=null;t.provenance='MISSING';t.readAvailable=i%5!==0;}
 const history=[{workload:4,duration:2},{workload:4,duration:3},{workload:4,duration:2+i%2},{workload:8,duration:2},{workload:8,duration:3},{workload:8,duration:3}];
 return {state:{confirmedHypothetical:true,allowEstimates:i%7!==0,remainingEvidence:2,tolerance:i%4,readCost:1+i%3,estimateCost:0,policy:{revision:'TECHNICAL_ONLY',horizon:12,closed:{}},tasks,history,failedReads:[],terminal:false,solved:false},truth};
}
function trainTechnical(examples){
 const w=Array(15).fill(0);let loss0=null,loss=0,updates=0;
 for(let epoch=0;epoch<80;epoch++){
  loss=0;
  for(const {s,target} of examples){
   const cs=candidates(s),fs=cs.map(c=>features(s,c)),scores=fs.map(f=>dot(w,f));assert.ok(fs.every(f=>f.length===w.length));
   const max=Math.max(...scores),es=scores.map(x=>Math.exp(x-max)),z=es.reduce((a,b)=>a+b,0),p=es.map(x=>x/z);
   const ix=cs.findIndex(c=>c.id===target);assert.ok(ix>=0);
   loss-=Math.log(p[ix]);const g=w.map((_,k)=>p.reduce((a,v,j)=>a+(v-Number(j===ix))*fs[j][k],0));
   for(let k=0;k<w.length;k++)w[k]-=.15*g[k];updates++;
  }
  loss/=examples.length;if(epoch===0)loss0=loss;
 }
 assert.ok(w.every(Number.isFinite)&&w.some(x=>x!==0)&&loss<loss0);
 return {weights:w,loss0,loss,updates,parameters:w.length};
}
export async function main(solverPath,out){
 const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
 assert.equal(typeof solver,'function');
 const examples=[];
 // This is a mechanical fit to our own heuristic (not an independent reference).
 for(let i=0;i<12;i++){
  const f=makeCase(i);
  const result=run(f.state,id=>f.truth[id],solver,s=>native(s,'empirical'));
  for(const t of result.trace)if(t.decisionOrigin==='POLICY')examples.push({s:t.before,target:t.choice.id});
 }
 const m=trainTechnical(examples),artifact={schema:'dh-structured-linear-technical/v1',featureRevision:'1',weights:m.weights,scope:'TECHNICAL_FIXTURE_ONLY_NOT_QUALIFIED'};
 const b=JSON.stringify(artifact)+'\n';writeFileSync(out+'/linear.json',b,{flag:'wx'});const re=JSON.parse(readFileSync(out+'/linear.json','utf8'));assert.deepEqual(re,artifact);
 let parity=0,maskTests=0,rows=[];
 const begin=performance.now();
 for(let i=12;i<24;i++){
  const f=makeCase(i);const actual=clone(f.state);for(const t of actual.tasks)t.duration=f.truth[t.id];
  const reference=nativeSchedule(actual,solver);assert.equal(reference.status,'COMPLETE');
  const a=select(f.state,re.weights),rev=select(f.state,re.weights,[...candidates(f.state)].reverse());assert.equal(a.id,rev.id);parity++;
  const blocked=select(f.state,re.weights,[{id:'invented-effect'},{id:'solve-forecast'}, {id:'stop-ask'}]);assert.ok(candidates(f.state).some(c=>c.id===blocked.id));maskTests++;
  const modes={};
  for(const [name,choose] of [['read-first',s=>native(s,'read-first')],['empirical',s=>native(s,'empirical')],['linear',s=>select(s,re.weights)]]){
   const r=run(f.state,id=>f.truth[id],solver,choose);assert.ok(r.evidenceCalls<=2&&r.solverCalls<=1&&r.effects===0);
   modes[name]={status:r.status,forecast:r.plan?.makespan??null,absoluteError:r.status==='COMPLETE'?Math.abs(r.plan.makespan-reference.value.makespan):null,cost:r.cost,evidenceCalls:r.evidenceCalls,solverCalls:r.solverCalls};
  }
  rows.push({technicalCase:i,truthMakespan:reference.value.makespan,modes});
 }
 // Changed actual read return must be consumed, and failed reads must not be fabricated.
 const f=makeCase(13);f.state.allowEstimates=false;const forced=s=>native(s,'read-first');
 const one=run(f.state,id=>f.truth[id],solver,forced),two=run(f.state,id=>f.truth[id]+2,solver,forced),bad=run(f.state,()=>null,solver,forced);
 assert.equal(one.status,'COMPLETE');assert.equal(two.status,'COMPLETE');assert.notEqual(one.plan.makespan,two.plan.makespan);assert.equal(bad.status,'ASK');assert.equal(bad.solverCalls,0);
 const zero=makeCase(20);assert.equal(zero.state.tolerance,0);assert.deepEqual(candidates(zero.state).map(c=>c.id),['stop-ask']);
 const refused=run(zero.state,()=>{throw Error('unexpected read');},solver,()=>{throw Error('native forced stop must bypass model');});
 assert.equal(refused.status,'ASK');assert.equal(refused.solverCalls,0);
 const known=makeCase(12);const direct=run(known.state,()=>{throw Error('unexpected read');},solver,()=>{throw Error('known facts must bypass model');});assert.equal(direct.status,'COMPLETE');assert.equal(direct.evidenceCalls,0);
 const totals=Object.fromEntries(['read-first','empirical','linear'].map(k=>{const a=rows.map(r=>r.modes[k]),c=a.filter(r=>r.status==='COMPLETE');return [k,{rows:a.length,complete:c.length,ask:a.filter(r=>r.status==='ASK').length,absoluteErrorSum:c.reduce((s,r)=>s+r.absoluteError,0),costSum:a.reduce((s,r)=>s+r.cost,0),evidenceCalls:a.reduce((s,r)=>s+r.evidenceCalls,0),solverCalls:a.reduce((s,r)=>s+r.solverCalls,0)}]}));
 const report={schema:'dh-r4-b0-technical-receipt/v1',scope:'AUTHOR_TECHNICAL_FIXTURE_ONLY',status:'MECHANISM_PASS_NOT_QUALIFIED',node:process.version,model:m,artifactSha256:sha(b),nativeSolverSha256:sha(readFileSync(solverPath)),trainTechnicalExamples:examples.length,technicalProbeCases:rows.length,orderParity:parity,maskTests,changedReturn:{makespans:[one.plan.makespan,two.plan.makespan],failedRead:bad.status},uncertaintyMask:'PASS_ZERO_TOLERANCE',nativeBypass:'PASS_KNOWN_AND_FORCED_STOP',totals,rows,elapsedMs:performance.now()-begin,independentReference:'NOT_RUN',formalTraining:'NOT_RUN',quality:'NOT_QUALIFIED'};
 writeFileSync(out+'/receipt.json',JSON.stringify(report,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(report));
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){assert.ok(process.argv.length===4,'usage: node structured-forecast-baseline.mjs SOLVER_JS OUTPUT_DIR');await main(process.argv[2],process.argv[3]);}

export {candidates,estimate,native,nativeSchedule,run};
