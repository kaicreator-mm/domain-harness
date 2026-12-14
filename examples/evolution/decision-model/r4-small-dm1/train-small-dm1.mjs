import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
import {candidates,estimate,run} from './structured-forecast-baseline.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const [solverPath,root,out]=process.argv.slice(2);
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
const manifestRaw=readFileSync(root+'/manifest.json');
assert.equal(sha(manifestRaw),'a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e');
const manifest=JSON.parse(manifestRaw);
function read(path){assert.match(path,/^B\/(train\/model-train|(?:calibration|validation)\/(?:inputs|references|states))\.json$/);const b=readFileSync(root+'/'+path);assert.equal(sha(b),manifest.files[path].sha256);return JSON.parse(b)}
const train=read('B/train/model-train.json');
assert.equal(train.length,65);
const legal=s=>{const cs=candidates(s);return cs.some(c=>c.kind==='solve-forecast')?cs.filter(c=>c.kind==='solve-forecast'):cs};
function feat(s,c){
 const t=s.tasks.find(t=>t.id===c.taskId), h=t?estimate(s,t):null;
 const missing=s.tasks.filter(t=>t.duration===null), peers=missing.filter(q=>q.id!==t?.id);
 const spent=s.tasks.filter(q=>q.provenance==='HISTORICAL_ESTIMATE').reduce((n,q)=>n+(estimate(s,q)?.spread??12),0);
 const sum=(a)=>a.reduce((x,y)=>x+y,0);
 const history=t?s.history.filter(x=>x.workload===t.workload).map(x=>x.duration):[];
 const same=t?s.tasks.filter(q=>q.order===t.order&&q.id!==t.id):[];
 // Identifiers bind relationships only; never numeric or linguistic model features.
 return [1,...['read-duration','estimate-duration','stop-ask'].map(k=>+(c.kind===k)),s.remainingEvidence/2,missing.length/6,s.tolerance/12,s.readCost/12,s.estimateCost/12,spent/12,+(s.allowEstimates),s.failedReads.length/6,s.dueSlot/12,s.policy.horizon/12,+(!!t),+(!!t?.readAvailable),h?h.duration/12:0,h?h.spread/12:0,h?h.count/10:0,history.length?new Set(history).size/12:0,sum(same.map(q=>q.duration??0))/12,same.filter(q=>q.duration===null).length/6,t?(s.policy.closed[t.machine]??[]).length/12:0,peers.length/6,peers.filter(q=>q.readAvailable&&!s.failedReads.includes(q.id)).length/6,peers.filter(q=>!!estimate(s,q)&&spent+estimate(s,q).spread<=s.tolerance&&s.allowEstimates).length/6,peers.length?Math.min(...peers.map(q=>estimate(s,q)?.spread??12))/12:0,peers.length?Math.max(...peers.map(q=>estimate(s,q)?.spread??12))/12:0];
}
const D=feat(train[0].input,legal(train[0].input)[0]).length;
let seed=111;function rand(){seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296}
const dot=(a,b)=>a.reduce((n,v,i)=>n+v*b[i],0);
function build(H){return {H,D,w:Array.from({length:H?H*D+H*2+1:D},()=>H?(rand()-.5)*.1:0)}}
function forward(m,x){
 if(!m.H)return {score:dot(m.w,x),grad:x};
 const {H,w}=m;const z=Array.from({length:H},(_,i)=>Math.tanh(dot(w.slice(i*D,(i+1)*D),x)+w[H*D+i]));
 const out=w.slice(H*D+H,H*D+2*H);
 const dz=z.map((v,i)=>out[i]*(1-v*v));
 return {score:dot(out,z)+w.at(-1),grad:[...dz.flatMap(v=>x.map(q=>q*v)),...dz,...z,1]};
}
function choices(s,m,offered=legal(s)){
 const ids=new Set(legal(s).map(c=>c.id));
 return offered.filter(c=>ids.has(c.id)).map(c=>({c,score:forward(m,feat(s,c)).score})).sort((a,b)=>b.score-a.score||a.c.id.localeCompare(b.c.id));
}
function encode(row){
 const cs=legal(row.input);
 assert.equal(cs.length,row.eligible.length);assert.deepEqual(cs.map(c=>c.id).sort(),[...row.eligible].sort());
 assert(cs.length>1&&row.acceptableActions.length&&row.acceptableActions.every(a=>cs.some(c=>c.id===a)));
 return {xs:cs.map(c=>feat(row.input,c)),ok:cs.map(c=>row.acceptableActions.includes(c.id))};
}
const data=train.map(encode);
function lossGrad(m,r){
 const fs=r.xs.map(x=>forward(m,x)),mx=Math.max(...fs.map(x=>x.score));
 const e=fs.map(f=>Math.exp(f.score-mx)),z=e.reduce((s,x)=>s+x,0),a=e.reduce((s,x,i)=>s+(r.ok[i]?x:0),0);
 const g=m.w.map((_,k)=>fs.reduce((s,f,i)=>s+(e[i]/z-(r.ok[i]?e[i]/a:0))*f.grad[k],0));
 return {loss:Math.log(z/a),g};
}
function trainModel(H){
 const m=build(H),orig=JSON.stringify(m.w),loss=()=>data.reduce((a,r)=>a+lossGrad(m,r).loss,0)/data.length;
 const before=loss(),start=performance.now();let updates=0;
 const v=m.w.map(()=>0),q=m.w.map(()=>0);
 for(let epoch=0;epoch<100;epoch++){
  const order=[...data];for(let i=order.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[order[i],order[j]]=[order[j],order[i]]}
  for(const r of order){const {g}=lossGrad(m,r);updates++;
   for(let k=0;k<m.w.length;k++){v[k]=.9*v[k]+.1*g[k];q[k]=.999*q[k]+.001*g[k]*g[k];m.w[k]-=.01*(v[k]/(1-.9**updates))/(Math.sqrt(q[k]/(1-.999**updates))+1e-8)}
  }
 }
 const after=loss();assert(after<before&&JSON.stringify(m.w)!==orig&&m.w.every(Number.isFinite));
 const name=H?'mlp32':'linear';const bytes=JSON.stringify(m)+'\n';writeFileSync(out+'/'+name+'.json',bytes,{flag:'wx'});
 const reload=JSON.parse(readFileSync(out+'/'+name+'.json'));assert.deepEqual(reload,m);
 for(const r of data)for(const x of r.xs)assert.equal(forward(reload,x).score,forward(m,x).score);
 return {m:reload,train:{parameters:m.w.length,updates,lossBefore:before,lossAfter:after,trainMs:performance.now()-start,artifactSha256:sha(bytes),bytes:Buffer.byteLength(bytes),reload:'EXACT'}};
}
function panel(split,m){
 const inputs=read('B/'+split+'/inputs.json'),refs=read('B/'+split+'/references.json'),states=read('B/'+split+'/states.json');
 const allowed=new Map(refs.flatMap(r=>r.referenceStates.map(s=>[s.stateId,s.acceptableActions])));
 const decisions=states.filter(s=>s.decisionOrigin==='POLICY');let correct=0,order=0;
 for(const s of decisions){const cs=legal(s.input);assert.deepEqual(cs.map(c=>c.id).sort(),[...s.eligible].sort());const pick=choices(s.input,m)[0].c.id;correct+=+allowed.get(s.stateId).includes(pick);order+=+(pick===choices(s.input,m,[...cs].reverse())[0].c.id)}
 const results=[];let modelCalls=0,decisionMs=0;const start=performance.now();
 for(const row of inputs){const ref=refs.find(r=>r.id===row.id);assert(ref);
  for(const w of ref.worlds){const result=run(row.input,id=>w.failed.includes(id)?null:w.durations[row.input.tasks.findIndex(t=>t.id===id)],solver,s=>{const t=performance.now();const c=choices(s,m)[0].c;decisionMs+=performance.now()-t;modelCalls++;return c});
   assert.equal(result.effects,0);assert(result.evidenceCalls<=2&&result.solverCalls<=1);
   const error=result.status==='COMPLETE'?Math.abs(result.plan.makespan-w.actualMakespan):null;
   results.push({world:w.id,status:result.status,error,cost:result.cost,tolerance:row.input.tolerance,evidenceCalls:result.evidenceCalls,solverCalls:result.solverCalls});
  }
 }
 const complete=results.filter(r=>r.status==='COMPLETE');
 return {worlds:results.length,complete:complete.length,ask:results.filter(r=>r.status==='ASK').length,reject:results.filter(r=>r.status==='REJECT').length,withinTolerance:complete.filter(r=>r.error<=r.tolerance).length,meanLossCompleted:complete.length?complete.reduce((s,r)=>s+r.error+r.cost,0)/complete.length:null,costAll:results.reduce((s,r)=>s+r.cost,0),errorSum:complete.reduce((s,r)=>s+r.error,0),acceptedActions:correct,policyStates:decisions.length,orderParity:order,modelCalls,decisionMs,replayMs:performance.now()-start,hypotheticalSolves:0,effects:0,results};
}
const models={linear:trainModel(0),mlp32:trainModel(32)};
const cal=Object.fromEntries(Object.entries(models).map(([k,v])=>[k,panel('calibration',v.m)]));
const chosen=Object.keys(models).sort((a,b)=>cal[b].complete-cal[a].complete||cal[b].withinTolerance-cal[a].withinTolerance||(cal[a].meanLossCompleted??Infinity)-(cal[b].meanLossCompleted??Infinity)||cal[b].acceptedActions-cal[a].acceptedActions||models[a].train.parameters-models[b].train.parameters)[0];
const val=panel('validation',models[chosen].m);
const report={schema:'dh-r4-dm1-small-structured-development/v1',status:'ACTUAL_TRAIN_AND_DEV_NOT_QUALIFIED',sourcePin:manifest.files['B/train/model-train.json'].sha256,oracleManifestSha256:sha(manifestRaw),solverSha256:sha(readFileSync(solverPath)),runnerSha256:sha(readFileSync(new URL(import.meta.url))),features:D,trainRows:train.length,trainFamilies:new Set(train.map(r=>r.family)).size,architecture:'typed shared candidate score; no linguistic features/tokenizer; allowed-set loss; native mask',models:Object.fromEntries(Object.entries(models).map(([k,v])=>[k,v.train])),calibration:cal,selectedOnCalibration:chosen,validation:val,independentTest:'NOT_READ_NOT_RUN',quality:'NOT_QUALIFIED'};
writeFileSync(out+'/receipt.json',JSON.stringify(report,null,2)+'\n',{flag:'wx'});
console.log(JSON.stringify({...report,calibration:Object.fromEntries(Object.entries(cal).map(([k,{results,...v}])=>[k,v])),validation:Object.fromEntries(Object.entries(val).filter(([k])=>k!=='results'))}));
