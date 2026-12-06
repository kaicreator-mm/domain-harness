import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';import {createHash} from 'node:crypto';import {runGenerated} from './workflow.mjs';
const sha=p=>createHash('sha256').update(readFileSync(p)).digest('hex');let runs=0,native=0,forced=0,rejected=0,identity;
for(const d of ['existing-24','existing-48','novel-24','novel-48']){
 const configPath=d+'.json',receiptPath='output/'+d+'/receipt.json',modelPath='output/'+d+'/model.json',c=JSON.parse(readFileSync(configPath)),r=JSON.parse(readFileSync(receiptPath));
 if(identity)assert.deepEqual(r.commonIdentity,identity);else identity=r.commonIdentity;
 const request={mode:'TECHNICAL_ONLY',scopeId:c.scopeId,configSha256:sha(configPath),receiptSha256:sha(receiptPath),candidateDigest:r.candidateDigest};
 const v={...Object.fromEntries(c.fields.map((k,i)=>[k,.2+.15*i])),hidden:99};
 const exec=async(s,a)=>{native++;assert(!Object.hasOwn(s,'hidden'));return {action:a,loss:a===c.actions.ask?c.costs.ask:a===c.actions.intervene?c.costs.intervene:0,effects:0,fixture:true}};
 const invoke=(visible,req=request)=>runGenerated({request:req,configPath,receiptPath,modelPath,visible,executeNative:exec});
 for(const [f,a] of [[false,true],[false,false],[true,true],[true,false]]){
  const x=await invoke({...v,[c.flags.force]:f,[c.flags.available]:a});runs++;assert(x.runId&&x.resultDigest&&x.nativeResult.fixture&&x.legal.includes(x.action));if(f){forced++;assert.equal(x.origin,'NATIVE_FORCED');assert.equal(x.action,a?c.actions.intervene:c.actions.ask)}
 }
 const visible={...v,[c.flags.force]:false,[c.flags.available]:true};
 for(const p of [{mode:'PRODUCTION'},{candidateDigest:'0'.repeat(64)},{scopeId:'wrong'}]){const before=native;await assert.rejects(()=>invoke(visible,{...request,...p}));assert.equal(native,before);rejected++}
}
assert.equal(runs,16);assert.equal(native,16);assert.equal(forced,8);assert.equal(rejected,12);console.log(JSON.stringify({runs,native,forced,rejected,sameCore:true,pass:true}));
