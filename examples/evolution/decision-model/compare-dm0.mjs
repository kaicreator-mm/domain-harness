import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
import {candidates,estimate,native,nativeSchedule,run} from './structured-forecast-baseline.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const [solverFile,root,out]=process.argv.slice(2);
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverFile).href);
const manifestBytes=readFileSync(root+'/manifest.json');
assert.equal(sha(manifestBytes),'a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e');
const manifest=JSON.parse(manifestBytes);
function read(path){assert.match(path,/^B\/(calibration|validation)\/(inputs|references)\.json$/);const b=readFileSync(root+'/'+path);assert.equal(sha(b),manifest.files[path].sha256);return JSON.parse(b)}
const legal=s=>{const cs=candidates(s);const forced=cs.find(c=>c.kind==='solve-forecast');return forced?[forced]:cs};
const key=s=>JSON.stringify(s.tasks.map(t=>t.duration));
function makeChooser(initial,pFail){
 // Build hypothetical worlds only from visible task facts and unique historical support.
 // Failure is an explicitly assumed sensitivity parameter, NOT a hidden scenario label.
 let worlds=[{durations:[],failed:[],p:1}];
 for(const t of initial.tasks){
  const ds=t.duration===null?[...new Set(initial.history.filter(h=>h.workload===t.workload).map(h=>h.duration))]:[t.duration];
  if(!ds.length)return {choose:s=>native(s,'empirical'),stats:{hypotheticalSolves:0,states:0,unsupported:true}};
  const fail=t.duration===null&&t.readAvailable?pFail:0;
  worlds=worlds.flatMap(w=>ds.flatMap(d=>[[false,1-fail],[true,fail]].filter(x=>x[1]>0).map(([f,p])=>({durations:[...w.durations,d],failed:f?[...w.failed,t.id]:w.failed,p:w.p*p/ds.length}))));
 }
 const cache=new Map(),memo=new Map();let calls=0;
 const makespan=(s,ds)=>{const k=JSON.stringify(ds);if(!cache.has(k)){const t=structuredClone(s);t.tasks.forEach((x,i)=>x.duration=ds[i]);calls++;const result=nativeSchedule(t,solver);cache.set(k,result.status==='COMPLETE'?result.value.makespan:null)}return cache.get(k)};
 worlds=worlds.map(w=>({...w,actual:makespan(initial,w.durations)}));
 const obs=(w,i,id)=>w.failed.includes(id)?null:w.durations[i];
 const step=(s,c,r)=>{const t=structuredClone(s);t.remainingEvidence--;const x=t.tasks.find(t=>t.id===c.taskId);if(c.kind==='read-duration'&&r===null){t.failedReads.push(x.id);t.failedReads.sort()}else{x.duration=r;x.provenance=c.kind==='read-duration'?'SIMULATED_MEASURED':'HISTORICAL_ESTIMATE'}return t};
 function v(s,ws){
  const id=JSON.stringify([key(s),s.tasks.map(t=>t.provenance),s.remainingEvidence,[...s.failedReads].sort(),ws.map(w=>worlds.indexOf(w))]);
  if(memo.has(id))return memo.get(id);
  const mass=ws.reduce((a,w)=>a+w.p,0);let best=null;
  for(const c of legal(s).sort((a,b)=>a.id.localeCompare(b.id))){
   let complete=0,loss=0;
   if(c.kind==='solve-forecast'){const m=makespan(s,s.tasks.map(t=>t.duration));if(m!==null){for(const w of ws)if(w.actual!==null){complete+=w.p;loss+=w.p*Math.abs(m-w.actual)}}}
   else if(c.kind!=='stop-ask'){
    const i=s.tasks.findIndex(t=>t.id===c.taskId),groups=new Map();
    for(const w of ws){const r=c.kind==='read-duration'?obs(w,i,c.taskId):estimate(s,s.tasks[i]).duration;const g=groups.get(r)||[];g.push(w);groups.set(r,g)}
    loss=mass*(c.kind==='read-duration'?s.readCost:s.estimateCost);
    for(const [r,g] of groups){const z=v(step(s,c,r),g);complete+=z.complete;loss+=z.loss}
   }
   if(!best||complete>best.complete+1e-10||Math.abs(complete-best.complete)<1e-10&&loss<best.loss-1e-10)best={c,complete,loss};
  }
  memo.set(id,best);return best;
 }
 const choose=s=>{const ws=worlds.filter(w=>s.tasks.every((t,i)=>t.provenance!=='SIMULATED_MEASURED'||obs(w,i,t.id)===t.duration)&&s.failedReads.every(id=>w.failed.includes(id)));return ws.length?v(s,ws).c:native(s,'empirical')};
 return {choose,stats:()=>({hypotheticalSolves:calls,states:memo.size})};
}
function panel(split,modes){
 const inputs=read('B/'+split+'/inputs.json'),refs=read('B/'+split+'/references.json'),rows=[];
 for(const row of inputs){
  const reference=refs.find(x=>x.id===row.id);assert(reference);
  for(const mode of modes){
   const familyStart=performance.now(); const chooser=mode.startsWith('belief')?makeChooser(row.input,mode==='belief-half-failure'?.5:0):{choose:s=>native(s,mode),stats:()=>({hypotheticalSolves:0,states:0})};
   for(const w of reference.worlds){const t=performance.now();const result=run(row.input,id=>w.failed.includes(id)?null:w.durations[row.input.tasks.findIndex(t=>t.id===id)],solver,chooser.choose);assert.equal(result.effects,0);assert(result.evidenceCalls<=2&&result.solverCalls<=1);
    const error=result.status==='COMPLETE'?Math.abs(result.plan.makespan-w.actualMakespan):null;
    rows.push({family:row.id,world:w.id,mode,status:result.status,error,cost:result.cost,tolerance:row.input.tolerance,ms:performance.now()-t});
   }
   const s=typeof chooser.stats==='function'?chooser.stats():chooser.stats;
   rows.at(-1).familyCompute={...s,totalMs:performance.now()-familyStart};
  }
 }
 const totals=Object.fromEntries(modes.map(mode=>{const rs=rows.filter(r=>r.mode===mode),c=rs.filter(r=>r.status==='COMPLETE');return [mode,{worlds:rs.length,complete:c.length,ask:rs.filter(r=>r.status==='ASK').length,reject:rs.filter(r=>r.status==='REJECT').length,errorSum:c.reduce((s,r)=>s+r.error,0),costAll:rs.reduce((s,r)=>s+r.cost,0),meanLossCompleted:c.reduce((s,r)=>s+r.error+r.cost,0)/Math.max(c.length,1),withinTolerance:c.filter(r=>r.error<=r.tolerance).length,hypotheticalSolves:rs.reduce((s,r)=>s+(r.familyCompute?.hypotheticalSolves||0),0),replayMs:rs.reduce((s,r)=>s+r.ms,0),familyTotalMs:rs.reduce((s,r)=>s+(r.familyCompute?.totalMs||0),0)}]}));
 return {totals,rows};
}
const modes=['read-first','empirical','belief-no-failure','belief-half-failure'];
const cal=panel('calibration',modes);
const rank=(a,b)=>cal.totals[b].complete-cal.totals[a].complete||(cal.totals[a].errorSum+cal.totals[a].costAll)-(cal.totals[b].errorSum+cal.totals[b].costAll)||cal.totals[a].hypotheticalSolves-cal.totals[b].hypotheticalSolves||a.localeCompare(b);
const chosen=[...modes].sort(rank)[0];
const val=panel('validation',[chosen,'read-first','empirical'].filter((x,i,a)=>a.indexOf(x)===i));
const report={schema:'dh-r4-b-development-dm0/v1',status:'DEVELOPMENT_COMPARISON_ONLY',oracleManifestSha256:sha(manifestBytes),solverSha256:sha(readFileSync(solverFile)),runnerSha256:sha(readFileSync(new URL(import.meta.url))),calibration:cal,selectedOnCalibration:chosen,validation:val,assumption:'Two explicit failure sensitivity models; no cohort ID or future facts supplied to chooser. Actual simulated world used only to replay observed read and score development outcomes.',training:'NOT_RUN',independentTest:'NOT_READ_NOT_RUN',quality:'NOT_QUALIFIED'};
writeFileSync(out,JSON.stringify(report,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify({chosen,cal:cal.totals,val:val.totals}));
