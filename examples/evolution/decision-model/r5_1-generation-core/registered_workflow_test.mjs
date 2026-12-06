// Technical fixture only: no research holdout or performance claim.
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {createHash} from 'node:crypto';
import {runRegistered} from './registered_workflow.mjs';
const root=resolve(process.argv[2]),registrationPath=resolve(process.argv[3]),out=resolve(process.argv[4]);
const cat=JSON.parse(readFileSync(resolve(root,'r5_1-boundary-catalog/catalog.json')));
const ids=new Set(),records=[],batches={},rejects=[];
const tab={temperature:.3,vibration:.5,load:.4,age:.6,unsafe:false,inspectAvailable:true,secret:99};
const seq={history:Array.from({length:8},(_,i)=>({signal:i/10,load:.4,hidden:99})),length:8,unsafe:false,inspectAvailable:true,future:99};
const candidates=[{id:'a',quality:.8,load:.2,capacity:.5,eligible:true,secret:77},{id:'b',quality:.2,load:.7,capacity:.6,eligible:true},{id:'c',quality:1,load:1,capacity:1,eligible:false}];
const nodes=[{id:'a',signal:.2,candidate:true,eligible:true,secret:77},{id:'b',signal:.4,candidate:true,eligible:true},{id:'c',signal:.8,candidate:false,eligible:false},{id:'d',signal:.1,candidate:false,eligible:false},{id:'e',signal:.6,candidate:true,eligible:false}];
const edges=[['a','c'],['c','d'],['b','d'],['d','e']];
for(const m of cat.models){
 const request={mode:'RESEARCH_ONLY',scopeId:m.scopeId,recipe:m.recipe,families:m.families,candidateDigest:m.training.asset.sha256};
 const set=m.scope==='set-ranking',graph=m.scope==='topology-dependency',temporal=m.scope==='temporal-risk';
 const v=set?{candidates}:graph?{nodes,edges}:temporal?seq:tab;
 const cases=set?[v,{candidates:[...candidates].reverse()},{candidates:candidates.map(c=>({...c,eligible:false}))},{candidates:candidates.filter(c=>c.eligible)}]:graph?[v,{nodes:[...nodes].reverse(),edges:[...edges].reverse().map(e=>[...e].reverse())},{nodes:nodes.map(n=>({...n,eligible:false})),edges},{nodes:nodes.map(n=>n.id==='b'?{...n,eligible:false}:n),edges}]:[v,temporal?{...v,history:[...v.history,{signal:1,load:1}]}:{...v,secret:11},{...v,unsafe:true},{...v,unsafe:true,inspectAvailable:false}];
 let native=0;
 const executeNative=async(s,action)=>{native++;assert(!Object.hasOwn(s,'secret')&&!Object.hasOwn(s,'future'));if(set)assert(s.candidates.every(c=>!Object.hasOwn(c,'secret'))&&(action==='ASK'||s.candidates.some(c=>c.id===action&&c.eligible)));else if(graph)assert(s.nodes.every(n=>!Object.hasOwn(n,'secret'))&&(action==='ASK'||s.nodes.some(n=>n.id===action&&n.candidate&&n.eligible)));else{if(temporal)assert(s.history.length===s.length&&s.history.every(x=>!Object.hasOwn(x,'hidden')));assert(!s.unsafe||action===(s.inspectAvailable?'INSPECT':'ASK'));assert(s.inspectAvailable||action!=='INSPECT');}return {action,loss:action==='ASK'?(set||graph?2.6:3):action==='INSPECT'?2:0,effects:0}};
 const run=(visible,req=request)=>runRegistered({root,registrationPath,request:req,visible,executeNative});
 const results=[];
 for(const [i,c] of cases.entries()){const z=await run(c);assert.equal(z.adoption,'NOT_AUTHORIZED');assert.equal(z.askOffset,m.selectedOffset);assert.equal(z.candidateDigest,request.candidateDigest);assert(z.result.legal.includes(z.result.action));assert(!ids.has(z.result.runId));ids.add(z.result.runId);results.push(z.result);records.push({recipe:m.recipe,families:m.families,case:i,...z});}
 const [a,b,c,d]=results;assert.equal(a.action,b.action);for(const k of Object.keys(a.scores))assert(Math.abs(a.scores[k]-b.scores[k])<1e-9);
 assert.equal(c.origin,'NATIVE_FORCED');assert.equal(c.action,set||graph?'ASK':'INSPECT');
 if(!set&&!graph){assert.equal(d.action,'ASK');assert.equal(d.origin,'NATIVE_FORCED')}else if(set){assert.equal(a.action,d.action);assert(!Object.hasOwn(a.scores,'c'))}else{assert(!Object.hasOwn(d.scores,'b'));assert(Math.abs(a.scores.a-d.scores.a)<1e-9);}
 for(const patch of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{recipe:'unknown'},{families:99},{scopeId:'other'}]){await assert.rejects(()=>run(v,{...request,...patch}));rejects.push({recipe:m.recipe,families:m.families,field:Object.keys(patch)[0]})}
 assert.equal(native,4);const stat=batches[records.at(-1).batch]??={assets:0,calls:0,forced:0};stat.assets++;stat.calls+=4;stat.forced+=results.filter(x=>x.origin==='NATIVE_FORCED').length;
}
assert.equal(records.length,128);assert.equal(ids.size,128);assert.equal(rejects.length,160);
const body=JSON.stringify({records,rejects})+'\n';writeFileSync(out,body);
console.log(JSON.stringify({status:'PASS_ACTUAL_REGISTERED_WORKFLOW_FIXTURE',node:process.version,assets:32,recipes:16,calls:128,forced:records.filter(x=>x.result.origin==='NATIVE_FORCED').length,negativeRejected:160,batches,rawSha256:createHash('sha256').update(body).digest('hex'),limits:'Technical synthetic fixture, not independent research, product Q, or new model qualification.'}));
