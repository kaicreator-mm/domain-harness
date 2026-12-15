import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,sep} from 'node:path';
import {pathToFileURL} from 'node:url';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
const [mode,rootDir,entry,output]=process.argv.slice(2),root=resolve(rootDir)+sep,imp=p=>import(pathToFileURL(resolve(p)).href),m=await imp(entry);
const read=p=>JSON.parse(readFileSync(root+p)),bytes=p=>readFileSync(root+p),sha=b=>createHash('sha256').update(b).digest('hex');
const rows=read('registered-reload-result.json').rows.filter(r=>mode==='relational'?['dm1-set-ranking/v1','dm1-topology-dependency/v1'].includes(r.schema):r.schema==='dm1-temporal-risk/v1');
const factories=mode==='relational'?{mlp:m.createSetMLPModelElement,deep_sets:m.createDeepSetsModelElement,gnn:m.createGNNModelElement}:{gru:m.createGRUModelElement,tcn:m.createTCNModelElement};
const limits={requestBytes:1048576,responseBytes:32768,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288};
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const ok=value=>({status:'COMPLETE',value});
async function run(el,input){
 const session=new StandardWorkflowSession({maxCalls:12,maxSteps:24,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:2000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:80}});
 const r=await session.run(root=>root.child(0,child=>el.infer(child,{identity:el.identity,factsRef:'technical-fixture',planRef:'native-guard',input},()=>true)),{goal:'model technical witness',requiredKnowledge:[],terminalReads:0,validate:()=>ok(undefined)});
 if(r.status==='COMPLETE')assert(session.executionFlow().records.filter(x=>x.kind==='decision').length>=2);
 return r;
}
const results=[];let negative=0;
for(const r of rows){
 const a=bytes(r.artifact.path);assert.equal(sha(a),r.artifact.sha256);assert.equal(sha(bytes(r.runtime.path)),r.runtime.sha256);
 const old=await imp(root+r.runtime.path),asset=old.loadModel(root+r.artifact.path,r.artifact.sha256);
 const identity={id:r.route+'-'+r.artifact.sha256.slice(0,16),revision:'1',architecture:r.route,schema:r.schema,scope:r.scopeId,recipe:r.recipeRow,artifactSha256:r.artifact.sha256,runtimeSha256:mode==='relational'?m.relationalRuntimeSha256():m.temporalRuntimeSha256()};
 const config={identity,limits,artifact:a},el=factories[r.route](config),v=r.technicalInput;
 let cases,invalid;
 if(r.schema==='dm1-set-ranking/v1'){
  cases=[v,{candidates:v.candidates.slice().reverse()},{candidates:v.candidates.map(c=>({...c,eligible:false}))},{candidates:Array.from({length:64},(_,i)=>({id:'s'+i,eligible:true,quality:i/64,load:.2,capacity:.8}))}];
  invalid=[{candidates:[v.candidates[0],v.candidates[0]]},{candidates:[{...v.candidates[0],quality:2}]}];
 }else if(r.route==='gnn'){
  const nodes=Array.from({length:128},(_,i)=>({id:'n'+i,signal:i/128,candidate:i%2===0,eligible:true})),edges=nodes.flatMap((n,i)=>nodes.slice(i+1).map(b=>[n.id,b.id]));
  cases=[v,{nodes:v.nodes.slice().reverse(),edges:v.edges.slice().reverse()},{nodes:v.nodes,edges:[]},{nodes:v.nodes.map(n=>({...n,eligible:false})),edges:v.edges},{nodes,edges}];
  invalid=[{nodes:v.nodes,edges:[['a','a']]},{nodes:v.nodes,edges:[['a','c'],['c','a']]},{nodes:v.nodes,edges:[['a','unknown']]}];
 }else{
  cases=[v,{history:v.history,length:1},{history:v.history,length:3},{history:[...v.history.slice(0,2),{signal:1,load:1}],length:2},{history:Array.from({length:64},(_,i)=>({signal:i/64,load:1-i/64}))}];
  invalid=[{history:v.history,length:0},{history:v.history,length:4},{history:Array(65).fill(v.history[0])},{history:[{signal:2,load:0}]}];
 }
 const calls=[];
 for(const x of cases){const expected=old.predict(asset,x),r=await run(el,x);assert.equal(r.status,'COMPLETE',JSON.stringify(r));assert.equal(r.value.kind,'prediction');
  const actual=r.value.value;if(typeof expected==='number')assert.equal(actual,expected);else assert.deepEqual({...actual},expected);
  calls.push({inputDigest:sha(JSON.stringify(x)),expected,actual});}
 if(r.schema==='dm1-set-ranking/v1'||r.route==='gnn'){const x=calls[0].actual,y=calls[1].actual;assert.deepEqual(Object.keys(x).sort(),Object.keys(y).sort());for(const k of Object.keys(x))assert(Math.abs(x[k]-y[k])<=1e-12);}
 else assert.equal(calls[0].actual,calls[3].actual);
 for(const x of invalid){assert.notEqual((await run(el,x)).status,'COMPLETE');negative++;}
 assert.throws(()=>factories[r.route]({...config,limits:{...limits,workUnits:1}}));negative++;
 assert.throws(()=>factories[r.route]({...config,identity:{...identity,artifactSha256:'0'.repeat(64)}}));negative++;
 results.push({identity,source:r.artifact,originalRuntime:r.runtime,calls,invalidCount:invalid.length+2});
}
const result={status:'ACTUAL_NATIVE_WORKFLOW_FAMILY_PARITY_PASS',mode,models:results.length,calls:results.reduce((s,r)=>s+r.calls.length,0),negativeChecks:negative,rows:results};
assert.equal(result.models,mode==='relational'?8:4);writeFileSync(output,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({mode,models:result.models,calls:result.calls,negativeChecks:negative}));
