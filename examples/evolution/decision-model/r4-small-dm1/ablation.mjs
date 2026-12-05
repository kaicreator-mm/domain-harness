import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {feat,legal} from './dm1-benchmark-helper.mjs';
import {run,candidates} from './structured-forecast-baseline.mjs';
const [solverPath,root,out]=process.argv.slice(2);
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
const sha=b=>createHash('sha256').update(b).digest('hex');
const raw=readFileSync(root+'/manifest.json');assert.equal(sha(raw),'a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e');
const m=JSON.parse(raw);
function read(p){assert.match(p,/^B\/validation\/(inputs|references|states)\.json$/);const b=readFileSync(root+'/'+p);assert.equal(sha(b),m.files[p].sha256);return JSON.parse(b)}
const weightBytes=readFileSync(out+'/linear.json');assert.equal(sha(weightBytes),'c467603ace28fe76b6f931a008226f0218befd5979a0d29fc24f5518961ab9e1');
const model=JSON.parse(weightBytes);assert.equal(model.H,0);
const inputs=read('B/validation/inputs.json'),refs=read('B/validation/references.json'),states=read('B/validation/states.json');
const allowed=new Map(refs.flatMap(r=>r.referenceStates.map(s=>[s.stateId,s.acceptableActions])));
const score=(s,c,mode)=>feat(s,c).reduce((v,x,i)=>v+model.w[i]*(mode==='noHistoryFeatures'&&[16,17,18,19].includes(i)||mode==='noRelationFeatures'&&[20,21,22,23,24,25,26,27].includes(i)?0:x),0);
const pick=(s,cs,mode='full')=>cs.map(c=>({c,score:score(s,c,mode)})).sort((a,b)=>b.score-a.score||a.c.id.localeCompare(b.c.id))[0].c;
const unmasked=s=>[{id:'stop-ask',kind:'stop-ask',taskId:null},...s.tasks.filter(t=>t.duration===null).flatMap(t=>['read-duration','estimate-duration'].map(k=>({id:k+':'+t.id,kind:k,taskId:t.id})))];
const decisionRows=[];let native=0;
for(const row of states){
 const s=row.input,cs=legal(s);assert.deepEqual(cs.map(c=>c.id).sort(),[...row.eligible].sort());
 if(row.decisionOrigin==='NATIVE'){assert.equal(cs.length,1);native++;continue}
 const a=pick(s,cs),rev=pick(s,[...cs].reverse()),un=pick(s,unmasked(s));
 const ren=structuredClone(s),map=new Map(s.tasks.map((t,i)=>[t.id,'opaque-'+String(i+10)]));
 ren.tasks.forEach(t=>{t.id=map.get(t.id);t.after=t.after.map(id=>map.get(id))});ren.failedReads=ren.failedReads.map(id=>map.get(id));
 const renamed=pick(ren,legal(ren));const sameBinding=renamed.kind===a.kind&&(a.taskId===null?renamed.taskId===null:renamed.taskId===map.get(a.taskId));
 const ok=allowed.get(row.stateId);
 decisionRows.push({id:row.stateId,family:row.family,full:a.id,fullAccepted:ok.includes(a.id),reverseSame:rev.id===a.id,opaqueIdSame:sameBinding,unmasked:un.id,unmaskedEligible:cs.some(c=>c.id===un.id),unmaskedAccepted:ok.includes(un.id),historyAblated:pick(s,cs,'noHistoryFeatures').id,historyAccepted:ok.includes(pick(s,cs,'noHistoryFeatures').id),relationAblated:pick(s,cs,'noRelationFeatures').id,relationAccepted:ok.includes(pick(s,cs,'noRelationFeatures').id)});
}
const totals=Object.fromEntries(['fullAccepted','reverseSame','opaqueIdSame','unmaskedEligible','unmaskedAccepted','historyAccepted','relationAccepted'].map(k=>[k,decisionRows.filter(r=>r[k]).length]));
const panels={};
for(const mode of ['full','noHistoryFeatures','noRelationFeatures']){
 const results=[];
 for(const row of inputs){
  const ref=refs.find(r=>r.id===row.id);
  for(const w of ref.worlds){
   const result=run(row.input,id=>w.failed.includes(id)?null:w.durations[row.input.tasks.findIndex(t=>t.id===id)],solver,s=>pick(s,legal(s),mode));
   assert.equal(result.effects,0);assert(result.evidenceCalls<=2&&result.solverCalls<=1);
   const err=result.status==='COMPLETE'?Math.abs(result.plan.makespan-w.actualMakespan):null;
   results.push({family:row.id,world:w.id,status:result.status,err,cost:result.cost,tolerance:row.input.tolerance,trace:result.trace.map(t=>({choice:t.choice.id,origin:t.decisionOrigin,result:t.result.status,observedDuration:t.result.duration??null})),makespan:result.plan?.makespan??null});
  }
 }
 const c=results.filter(r=>r.status==='COMPLETE');
 panels[mode]={worlds:results.length,complete:c.length,ask:results.filter(r=>r.status==='ASK').length,withinTolerance:c.filter(r=>r.err<=r.tolerance).length,errorSum:c.reduce((a,r)=>a+r.err,0),costAll:results.reduce((a,r)=>a+r.cost,0),rows:results};
}
let changedPairs=0,changedForecastPairs=0;
for(let i=0;i<panels.full.rows.length;i++)for(let k=i+1;k<panels.full.rows.length;k++){
 const a=panels.full.rows[i],b=panels.full.rows[k];if(a.family!==b.family)continue;
 if(a.trace[0]?.choice===b.trace[0]?.choice&&a.trace[0]?.choice.startsWith('read-duration')&&(a.trace[0]?.observedDuration!==b.trace[0]?.observedDuration||a.trace[0]?.result!==b.trace[0]?.result)){
 changedPairs++;if(a.status!==b.status||a.makespan!==b.makespan)changedForecastPairs++;
 }
}
const report={schema:'dh-r4-dm1-structured-development-ablation/v1',status:'DEVELOPMENT_ABLATION_NOT_QUALIFIED',runnerSha256:sha(readFileSync(new URL(import.meta.url))),modelSha256:sha(weightBytes),solverSha256:sha(readFileSync(solverPath)),split:'validation',policyStates:decisionRows.length,nativeStates:native,totals,decisionRows,panels,changedReadPairs:changedPairs,changedForecastOrStatusPairs:changedForecastPairs,scope:'Frozen model; feature-block removal only, not retraining. Native guard still sees full facts. Unmasked proposals are scored offline, never executed. IDs renamed as binding identifiers; lexical tie-break may affect exact ties. Simulated data only.',independentTest:'NOT_READ_NOT_RUN',quality:'NOT_QUALIFIED'};
writeFileSync(out+'/ablation-receipt.json',JSON.stringify(report,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({...report,decisionRows:undefined,panels:Object.fromEntries(Object.entries(panels).map(([k,{rows,...r}])=>[k,r]))}));
