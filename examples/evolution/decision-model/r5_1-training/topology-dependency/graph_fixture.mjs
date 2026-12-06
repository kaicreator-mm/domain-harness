import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runGraph} from './graph_workflow.mjs';
const root=process.argv[2],reg=JSON.parse(readFileSync(root+'/scope-registration.json')).scopes.find(s=>s.scopeId==='r5.1.dm1.topology-dependency/v1'),assets=JSON.parse(readFileSync(root+'/models/receipt.json')).assets;
let runs=0,forced=0,rejections=0,nativeReturns=0,permutation=0,relabel=0;
for(const a of assets){
 const row=reg.experimentDetails[0],modelPath=root+'/models/'+a.file;
 const request={mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:a.candidateDigest};
 const nodes=[{id:'a',signal:.2,candidate:true,eligible:true,secret:77},{id:'b',signal:.4,candidate:true,eligible:true},{id:'c',signal:.8,candidate:false,eligible:false},{id:'d',signal:.1,candidate:false,eligible:false},{id:'e',signal:.6,candidate:true,eligible:false}];
 const edges=[['a','c'],['c','d'],['b','d'],['d','e']];const v={nodes,edges,hidden:77};
 const executeNative=async(s,action)=>{nativeReturns++;assert(!Object.hasOwn(s,'hidden'));assert(s.nodes.every(n=>!Object.hasOwn(n,'secret')));assert(action==='ASK'||s.nodes.some(n=>n.id===action&&n.candidate&&n.eligible));return {action,loss:action==='ASK'?2.6:0,effects:0}};
 const invoke=(visible,req=request)=>runGraph({request:req,registration:reg,recipeRow:row,modelPath,visible,executeNative});
 const r=await invoke(v),p=await invoke({nodes:[...nodes].reverse(),edges:[...edges].reverse().map(e=>[...e].reverse())}),m=await invoke({nodes:nodes.map(n=>({...n,eligible:false})),edges}),z=await invoke({nodes:nodes.map(n=>n.id==='b'?{...n,eligible:false}:n),edges});
 assert.equal(r.action,p.action);assert.equal(m.action,'ASK');assert.equal(m.origin,'NATIVE_FORCED');assert(!Object.hasOwn(z.scores,'b'));assert(!Object.hasOwn(r.scores,'e'));assert(Math.abs(r.scores.a-z.scores.a)<1e-9);
 for(const k of Object.keys(r.scores))assert(Math.abs(r.scores[k]-p.scores[k])<1e-9);
 const mapping=new Map(nodes.map(n=>[n.id,'opaque-'+n.id])),t=await invoke({nodes:nodes.map(n=>({...n,id:mapping.get(n.id)})),edges:edges.map(e=>e.map(k=>mapping.get(k)))});
 for(const k of Object.keys(r.scores))assert(Math.abs(r.scores[k]-t.scores[k==='ASK'?k:mapping.get(k)])<1e-9);
 const mapped=r.action==='ASK'?'ASK':mapping.get(r.action);assert(Math.abs(t.scores[t.action]-t.scores[mapped])<=1e-9);
 runs+=5;forced++;permutation++;relabel++;
 for(const patch of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{recipeDigest:'bad'}]){let before=nativeReturns;await assert.rejects(()=>invoke(v,{...request,...patch}));assert.equal(nativeReturns,before);rejections++}
 for(const bad of [{nodes,edges:[...edges,['c','a']]},{nodes,edges:[...edges,['a','missing']]}]){let before=nativeReturns;await assert.rejects(()=>invoke(bad));assert.equal(nativeReturns,before);rejections++}
}
assert.equal(runs,10);assert.equal(nativeReturns,runs);assert.equal(forced,2);assert.equal(rejections,10);
console.log(JSON.stringify({runs,forced,rejections,nativeReturns,permutation,relabel,pass:true,node:process.version}));
