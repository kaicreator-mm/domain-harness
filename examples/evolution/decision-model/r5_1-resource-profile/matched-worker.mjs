import {readFileSync,statSync} from 'node:fs';
import {pathToFileURL} from 'node:url';import {resolve} from 'node:path';import {performance} from 'node:perf_hooks';import assert from 'node:assert/strict';
const [index,shape,rep]=process.argv.slice(2).map(Number),m=JSON.parse(readFileSync(new URL('./matched-manifest.json',import.meta.url))),p=m.models[index],s=m.protocol;
assert(p&&s.scopeShapes[p.scope].includes(shape)&&rep>=0&&rep<s.repetitions&&typeof global.gc==='function');
const mem=()=>{global.gc();return {rss:process.memoryUsage().rss,heap:process.memoryUsage().heapUsed,peakKiB:process.resourceUsage().maxRSS}};
function input(i){const v=(j)=>((i*37+j*19)%101)/100;if(p.scope==='tabular-risk')return Array.from({length:4},(_,j)=>v(j));
if(p.scope==='temporal-risk')return {history:Array.from({length:shape},(_,j)=>({signal:v(2*j),load:v(2*j+1)})),length:shape};
if(p.scope==='set-ranking')return {candidates:Array.from({length:shape},(_,j)=>({id:'c'+j,quality:v(3*j),load:v(3*j+1),capacity:v(3*j+2),eligible:j%4!==3}))};
return {nodes:Array.from({length:shape},(_,j)=>({id:'n'+j,signal:v(j),candidate:j%3===0,eligible:j%4!==3})),edges:Array.from({length:shape-1},(_,j)=>['n'+j,'n'+(j+1)])};}
const root=resolve(process.cwd(),'assets'),rp=resolve(root,p.runtime.path),mp=p.candidate?resolve(root,p.candidate.path):null;
const before=mem(),t0=performance.now(),rt=await import(pathToFileURL(rp)),ctrl=p.kind==='control'?await import('./control-adapter.mjs'):null,importMs=performance.now()-t0,imported=mem(),t1=performance.now();
let a,control,bytes;
if(p.kind==='control'){control=ctrl.createControl(p,Object.fromEntries(['control','source','protocol'].filter(k=>p[k]).map(k=>[k,resolve(root,p[k].path)])),rt);bytes=control.bytes}
else{a=rt.loadModel(mp,p.candidate.sha256);bytes=statSync(mp).size}
const loadMs=performance.now()-t1,loaded=mem();
const inputs=Array.from({length:64},(_,i)=>input(i));function run(v){if(control)return control.run(v);if(p.scope==='tabular-risk'&&p.objective==='cost-regression')return [0,1,2].map(j=>rt.predict(a,v.concat([0,1,2].map(k=>Number(k===j)))));return rt.predict(a,v)}
let checksum=0;function consume(x){const z=typeof x==='number'?[x]:Object.values(x);assert(z.length&&z.every(Number.isFinite));checksum+=z.reduce((s,x)=>s+x,0)}
for(let i=0;i<s.warmup;i++)consume(run(inputs[i%64]));const warmed=mem(),times=[];
for(let i=0;i<s.timed;i++){const t=performance.now(),x=run(inputs[i%64]);times.push(performance.now()-t);consume(x)}
const after=mem();times.sort((a,b)=>a-b);const quantile=q=>times[Math.ceil(q*times.length)-1];
console.log(JSON.stringify({index,shape,rep,bytes,importMs,loadMs,p50ms:quantile(.5),p95ms:quantile(.95),memory:{before,imported,loaded,warmed,after,loadRSSDelta:loaded.rss-imported.rss,loadHeapDelta:loaded.heap-imported.heap,workingRSSDelta:after.rss-imported.rss,workingHeapDelta:after.heap-imported.heap},checksum,timed:s.timed,warmup:s.warmup}));
