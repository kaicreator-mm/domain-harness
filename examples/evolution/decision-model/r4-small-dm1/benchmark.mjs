import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {pathToFileURL} from 'node:url';
import {performance} from 'node:perf_hooks';
import {run} from './structured-forecast-baseline.mjs';
import {makeChooser} from './dm0-benchmark-helper.mjs';
import {feat,legal} from './dm1-benchmark-helper.mjs';
const [solverPath,root,out]=process.argv.slice(2);
const {solveResourceSchedule:solver}=await import(pathToFileURL(solverPath).href);
const sha=b=>createHash('sha256').update(b).digest('hex');
const raw=readFileSync(root+'/manifest.json');assert.equal(sha(raw),'a24cbe031d4910ed3e5e014f5190348a4a880bfa408121b66c6b1ab49dd3a97e');
const m=JSON.parse(raw);
const read=p=>{const b=readFileSync(root+'/'+p);assert.equal(sha(b),m.files[p].sha256);return JSON.parse(b)};
const inputs=read('B/calibration/inputs.json'),refs=read('B/calibration/references.json');
const weightBytes=readFileSync(out+'/linear.json');assert.equal(sha(weightBytes),'c467603ace28fe76b6f931a008226f0218befd5979a0d29fc24f5518961ab9e1');
const model=JSON.parse(weightBytes);assert.equal(model.H,0);
const choose=s=>legal(s).map(c=>({c,score:feat(s,c).reduce((v,x,i)=>v+x*model.w[i],0)})).sort((a,b)=>b.score-a.score||a.c.id.localeCompare(b.c.id))[0].c;
const scenarios=inputs.flatMap(row=>refs.find(r=>r.id===row.id).worlds.map(w=>({row,w})));
function one(mode){
 const results=[];let hypotheticalSolves=0;const start=performance.now();
 for(const {row,w} of scenarios){
  // Fresh chooser per independent episode: include all internal preparation. No cross-world cache.
  const c=mode==='dm0'?makeChooser(row.input,.5):{choose,stats:()=>({hypotheticalSolves:0})};
  const r=run(row.input,id=>w.failed.includes(id)?null:w.durations[row.input.tasks.findIndex(t=>t.id===id)],solver,c.choose);
  assert.equal(r.effects,0);assert(r.evidenceCalls<=2&&r.solverCalls<=1);
  const stats=typeof c.stats==='function'?c.stats():c.stats;hypotheticalSolves+=stats.hypotheticalSolves;
  results.push({world:w.id,status:r.status,makespan:r.plan?.makespan??null,cost:r.cost,evidenceCalls:r.evidenceCalls,solverCalls:r.solverCalls});
 }
 return {ms:performance.now()-start,hypotheticalSolves,results};
}
for(let i=0;i<10;i++){one('dm0');one('dm1')}
const times={dm0:[],dm1:[]};let results;
for(let i=0;i<40;i++){
 const pair={};for(const k of i%2?['dm1','dm0']:['dm0','dm1']){pair[k]=one(k);times[k].push(pair[k].ms)}
 assert.deepEqual(pair.dm0.results,pair.dm1.results);results=pair;
}
function stats(xs){const s=[...xs].sort((a,b)=>a-b);return {median:(s[19]+s[20])/2,p95:s[37],min:s[0],max:s.at(-1)}}
const report={schema:'dh-r4-dm1-paired-resource-development/v1',status:'PAIRED_CALIBRATION_BENCHMARK_NOT_QUALIFIED',split:'calibration',episodes:scenarios.length,repeats:40,warmup:10,method:'Alternating execution order; fresh chooser per episode; actual native solver and replay; no cross-world cache, no training or test; same episode result equality.',modelSha256:sha(weightBytes),runnerSha256:sha(readFileSync(new URL(import.meta.url))),solverSha256:sha(readFileSync(solverPath)),dm0:{...stats(times.dm0),hypotheticalSolves:results.dm0.hypotheticalSolves},dm1:{...stats(times.dm1),hypotheticalSolves:results.dm1.hypotheticalSolves},resultParity:'26/26 all 40 repetitions',rawTimesMs:times,independentTest:'NOT_READ_NOT_RUN'};
writeFileSync(out+'/benchmark-receipt.json',JSON.stringify(report,null,2)+'\n',{flag:'wx'});console.log(JSON.stringify(report));
