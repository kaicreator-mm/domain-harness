import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {StandardWorkflowSession,CliElement} from '@kaicreator/domain-harness';
const [assets,modulePath]=process.argv.slice(2);
assert(assets&&modulePath,'usage: node smoke.mjs <model-only asset directory> <compiled inference.js>');
const {SpecializedModelElement}=await import(pathToFileURL(resolve(modulePath)).href);
const dir=resolve(assets)+sep;
const hash=b=>createHash('sha256').update(b).digest('hex');
const ok=value=>({status:'COMPLETE',value});
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const limits={requestBytes:8192,responseBytes:2048,timeoutMs:1500,artifactBytes:65536,runtimeBytes:65536,workUnits:4096};
const make=(id,architecture,schema,asset,runner,load,custom={})=>{
 const artifact=readFileSync(dir+asset),runtime=readFileSync(dir+runner);
 const identity={id,revision:'1',architecture,schema,scope:'research-technical',recipe:'original-reload',artifactSha256:hash(artifact),runtimeSha256:hash(runtime)};
 return new SpecializedModelElement({identity,limits:{...limits,...custom},artifact,runtime,load});
};
const lin=make('r4-linear','linear','r4-hdw/v1','linear.json','r4-source.mjs',(a,b)=>{
 const m=JSON.parse(Buffer.from(a).toString());assert.equal(m.H,0);assert.equal(m.D,28);
 const code=Buffer.from(b).toString(),dot=code.slice(code.indexOf('const dot='),code.indexOf('function build(')),forward=code.slice(code.indexOf('function forward('),code.indexOf('function choices('));
 const f=new Function('m','x','D',dot+forward+'return forward(m,x).score;');
 return {validateInput:x=>Array.isArray(x)&&x.length===28&&x.every(Number.isFinite),validateOutput:Number.isFinite,infer:x=>({kind:'prediction',value:f(m,x,m.D)})};
});
const tree=make('r1-cart','tree','dm1-b-exposed-duration-cap-tree/v1','direct-policy.json','direct-runner.mjs',(a,b)=>{
 assert.equal(hash(a),hash(readFileSync(dir+'direct-policy.json')));assert.equal(hash(b),hash(readFileSync(dir+'direct-runner.mjs')));
 const cli=new CliElement(1500,2048);
 return {validateInput:x=>x&&Array.isArray(x.features)&&x.features.length===3&&x.features.every(Number.isFinite)&&Array.isArray(x.offered)&&x.offered.every(y=>typeof y==='string'),validateOutput:(v,x)=>typeof v==='string'&&x.offered.includes(v),infer:async(x,signal)=>{
 const raw=await cli.run(process.execPath,[dir+'direct-runner.mjs',hash(a)],{stdin:JSON.stringify({context:{features:x.features},candidates:x.offered.map(id=>({id}))}),signal,maxInputBytes:8192});
 const v=JSON.parse(raw);if(v.kind==='abstain')return {kind:'abstain'};return {kind:'prediction',value:v.candidateId};
 }};
});
const req=(model,input)=>({identity:model.identity,factsRef:'synthetic-input-v1',planRef:'technical-guard-v1',input});
async function run(model,input,{fresh=()=>true,request,callBudget=16,workBudget=2000000}={}){
 const session=new StandardWorkflowSession({maxCalls:callBudget,maxSteps:40,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:workBudget,maxEvents:200,maxActiveScopes:4,maxActiveMs:8000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:150}});
 const result=await session.run(root=>root.child(0,child=>model.infer(child,request??req(model,input),fresh)),{goal:'specialized technical result',requiredKnowledge:[],terminalReads:0,validate:()=>ok(undefined)});
 return {result,decisions:session.executionFlow().records.filter(x=>x.kind==='decision').map(x=>x.metadata)};
}
const inputs=Array.from({length:28},(_,i)=>(i%5)/5);
const a=await run(lin,inputs);assert.equal(a.result.status,'COMPLETE',JSON.stringify(a));assert.equal(a.result.value.kind,'prediction');assert.equal(a.result.value.value,8.986681351807688);
const offered=['read-a','read-b','direct-within','direct-exceeds'];
const b=await run(tree,{features:[0,0,0],offered});assert.equal(b.result.status,'COMPLETE',JSON.stringify(b));assert.equal(b.result.value.value,'read-a');
const c=await run(tree,{features:[1,1,1],offered});assert.equal(c.result.status,'COMPLETE',JSON.stringify(c));assert.equal(c.result.value.value,'direct-exceeds');
const d=await run(tree,{features:[0,0,0],offered:['direct-within']});assert.equal(d.result.status,'COMPLETE',JSON.stringify(d));assert.equal(d.result.value.kind,'abstain');
const e=await run(lin,[1]);assert.notEqual(e.result.status,'COMPLETE');
const f=await run(lin,inputs,{request:{...req(lin,inputs),identity:{...lin.identity,revision:'2'}}});assert.notEqual(f.result.status,'COMPLETE');
const g=await run(lin,inputs,{fresh:()=>false});assert.notEqual(g.result.status,'COMPLETE');
const h=await run(lin,inputs,{callBudget:0});assert.notEqual(h.result.status,'COMPLETE');
const bad=await run(lin,Array(28).fill(NaN));assert.notEqual(bad.result.status,'COMPLETE');
let settled=false;
const slow=make('settlement-test','linear','r4-hdw/v1','linear.json','r4-source.mjs',()=>({
 validateInput:Array.isArray,validateOutput:Number.isFinite,infer:(_x,signal)=>new Promise(resolve=>{
  const end=()=>{settled=true;resolve({kind:'prediction',value:1});};if(signal.aborted)end();else signal.addEventListener('abort',end,{once:true});
 })
}),{timeoutMs:10});
const timeout=await run(slow,inputs);assert.notEqual(timeout.result.status,'COMPLETE');assert(settled);
const insufficient=await run(lin,inputs,{workBudget:100});assert.notEqual(insufficient.result.status,'COMPLETE');
let freshnessCalls=0;
const late=await run(lin,inputs,{fresh:()=>++freshnessCalls<3});assert.notEqual(late.result.status,'COMPLETE');
assert.throws(()=>make('small','linear','r4-hdw/v1','linear.json','r4-source.mjs',()=>{throw Error('must not load');},{artifactBytes:1}),/SPECIALIZED_LOAD_LIMIT/);
assert(a.decisions.length>=2);assert(b.decisions.length>=2);
console.log(JSON.stringify({status:'ACTUAL_R1_INSTALLED_CORE_SPECIALIZED_CANDIDATE_PASS',tests:{linear:a,tree:b,treeDirect:c,treeAbstain:d,dimension:e,identity:f,stale:g,budget:h,nonFinite:bad,timeout,insufficient,late},limits:'technical inputs; trusted local backend; no new training or business qualification'}));
