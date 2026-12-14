import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runTemporal} from './temporal_workflow.mjs';
const root=process.argv[2],reg=JSON.parse(readFileSync(root+'/scope-registration.json')).scopes.find(s=>s.scopeId==='r5.1.dm1.temporal-risk/v1'),assets=JSON.parse(readFileSync(root+'/models/receipt.json')).assets;
let runs=0,forced=0,rejections=0,nativeReturns=0,causal=0;
for(const a of assets){
 const row=reg.experimentDetails.find(r=>r.experimentRowId===a.experimentRowId),modelPath=root+'/models/'+a.file;
 const request={mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:a.candidateDigest};
 const history=Array.from({length:8},(_,i)=>({signal:i/10,load:.4,hidden:99}));
 const v={history,length:8,unsafe:false,inspectAvailable:true,future:99};
 const executeNative=async(s,action)=>{nativeReturns++;assert(!Object.hasOwn(s,'future'));assert(s.history.every(x=>!Object.hasOwn(x,'hidden')));assert.equal(s.history.length,s.length);return {action,loss:action==='ASK'?3:action==='INSPECT'?2:0,effects:0}};
 const invoke=(visible,req=request)=>runTemporal({request:req,registration:reg,recipeRow:row,modelPath,visible,executeNative});
 const r=await invoke(v),p=await invoke({...v,history:[...history,{signal:1,load:1}]}),m=await invoke({...v,unsafe:true}),z=await invoke({...v,unsafe:true,inspectAvailable:false}),q=await invoke({...v,inspectAvailable:false});
 assert.equal(r.action,p.action);assert.equal(r.probability,p.probability);assert.equal(m.action,'INSPECT');assert.equal(z.action,'ASK');assert.equal(m.origin,'NATIVE_FORCED');assert.equal(z.origin,'NATIVE_FORCED');assert(!q.legal.includes('INSPECT'));
 runs+=5;forced+=2;causal++;
 for(const patch of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{recipeDigest:'bad'}]){let before=nativeReturns;await assert.rejects(()=>invoke(v,{...request,...patch}));assert.equal(nativeReturns,before);rejections++}
}
assert.equal(runs,20);assert.equal(nativeReturns,runs);assert.equal(forced,8);assert.equal(rejections,12);
console.log(JSON.stringify({runs,forced,rejections,nativeReturns,causal,pass:true,node:process.version}));
