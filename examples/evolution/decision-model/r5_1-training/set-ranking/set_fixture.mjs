import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runSet} from './set_workflow.mjs';
const root=process.argv[2],reg=JSON.parse(readFileSync(root+'/scope-registration.json')).scopes.find(s=>s.scopeId==='r5.1.dm1.set-ranking/v1'),assets=JSON.parse(readFileSync(root+'/models/receipt.json')).assets;
let runs=0,forced=0,rejections=0,nativeReturns=0,permutation=0;
for(const a of assets){
 const row=reg.experimentDetails.find(r=>r.experimentRowId===a.experimentRowId),modelPath=root+'/models/'+a.file;
 const request={mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:a.candidateDigest};
 const candidates=[{id:'a',quality:.8,load:.2,capacity:.5,eligible:true,secret:77},{id:'b',quality:.2,load:.7,capacity:.6,eligible:true},{id:'c',quality:1,load:1,capacity:1,eligible:false}];
 const executeNative=async(s,action)=>{nativeReturns++;assert(s.candidates.every(c=>!Object.hasOwn(c,'secret')));assert(action==='ASK'||s.candidates.some(c=>c.id===action&&c.eligible));return {action,loss:action==='ASK'?2.6:0,effects:0}};
 const invoke=(c,req=request)=>runSet({request:req,registration:reg,recipeRow:row,modelPath,visible:{candidates:c},executeNative});
 const r=await invoke(candidates),p=await invoke([...candidates].reverse()),m=await invoke(candidates.map(c=>({...c,eligible:false}))),z=await invoke(candidates.filter(c=>c.eligible));
 assert.equal(r.action,p.action);assert.equal(r.action,z.action);assert(!Object.hasOwn(r.scores,'c'));assert.equal(m.action,'ASK');assert.equal(m.origin,'NATIVE_FORCED');
 for(const k of Object.keys(r.scores)){assert(Math.abs(r.scores[k]-p.scores[k])<1e-9);assert(Math.abs(r.scores[k]-z.scores[k])<1e-9)}
 runs+=4;forced++;permutation++;
 for(const patch of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{recipeDigest:'bad'}]){let before=nativeReturns;await assert.rejects(()=>invoke(candidates,{...request,...patch}));assert.equal(nativeReturns,before);rejections++}
}
assert.equal(runs,24);assert.equal(nativeReturns,runs);assert.equal(forced,6);assert.equal(rejections,18);
console.log(JSON.stringify({runs,forced,rejections,nativeReturns,permutation,pass:true,node:process.version}));
