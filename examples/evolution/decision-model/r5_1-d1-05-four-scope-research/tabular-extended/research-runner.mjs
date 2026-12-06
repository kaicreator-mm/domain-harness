import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {runTabular,project,legal,choose} from './extended_workflow.mjs';
const read=p=>JSON.parse(readFileSync(p)),hash=x=>createHash('sha256').update(x).digest('hex'),grid=[-.4,-.2,0,.2,.4];
const fields=['temperature','vibration','load','age'];
const reg=read('scope-registration.json').scopes.find(s=>s.scopeId==='r5.1.dm1.tabular-risk/v1');
const [kind,index]=process.argv.slice(2);const a=read(kind==='candidate'?'models/receipt.json':'control-assets.json');const asset=(kind==='candidate'?a.assets:a)[+index];
const row=kind==='candidate'?reg.experimentDetails.find(r=>r.experimentRowId===asset.experimentRowId):null;
const req=kind==='candidate'?{mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:asset.candidateDigest}:null;
const ctrlScores=s=>{
 const x=fields.map(k=>s[k]),p=asset.params;let prob;
 if(asset.name==='beta-global')prob=p.global;
 else if(asset.name==='beta-marginal')prob=x.reduce((sum,z,i)=>sum+p.bins[i][Math.min(3,Math.max(0,Math.floor(4*z)))],0)/4;
 else if(asset.name.endsWith('logistic')){
  const f=asset.name==='interaction-logistic'?x.concat(x[0]*x[2],x[3]*x[1]):x;
  prob=1/(1+Math.exp(-f.reduce((s,w,i)=>s+w*p.coef[i],p.bias)));
 } else if(asset.name==='native-ask')return {MONITOR:8,INSPECT:4,ASK:0};
 else if(asset.name==='native-inspect')return {MONITOR:8,INSPECT:0,ASK:3};
 else throw Error('unknown control');
 return {MONITOR:8*prob,INSPECT:2,ASK:3};
};
async function controlRun(v,executeNative,offset){
 const s=project(v),mask=legal(s);const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin;
  if(mask.length===1){action=mask[0];scores={[action]:0};origin='NATIVE_FORCED'}
  else{const proposed=await root.invokeOutcome(()=>({status:'COMPLETE',value:ctrlScores(s)}));assert.equal(proposed.status,'COMPLETE');scores=Object.fromEntries(mask.map(k=>[k,proposed.value[k]]));scores.ASK+=offset;action=choose(scores,mask);origin='CONTROL'}
  assert(mask.includes(action));const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(s),action)}));
  assert.equal(result.status,'COMPLETE');assert.equal(result.value.action,action);assert.equal(result.value.effects,0);
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:result.value,resultDigest:hash(JSON.stringify(result.value)),effects:0}}
 });
 assert.equal(run.status,'COMPLETE');return run.value;
}
const load=sp=>{assert(['research-original','research-shape','research-mechanism'].includes(sp));const j=read('data/'+sp+'.json');return j.visible.map((v,i)=>[v,j.reference[i]])};
let ids=new Set(),count=0,nativeCalls=0,forced=0;const times=[];
async function run(rows,offset){
 const out=[];
 for(const [v,r] of rows){
  let n=0;
  const executeNative=async(s,act)=>{assert.deepEqual(s,project(v.state));assert(v.legal.includes(act));assert(Object.hasOwn(r.observedOutcomeLoss,act));n++;nativeCalls++;return {action:act,loss:r.observedOutcomeLoss[act],effects:0,receipt:'sealed-simulated-return'}};
  const t=performance.now();let z=kind==='candidate'?await runTabular({request:req,registration:reg,recipeRow:row,modelPath:'models/'+asset.file,visible:v.state,executeNative,askOffset:offset}):await controlRun(v.state,executeNative,offset);const dt=performance.now()-t;
  assert(n===1&&z.runId&&z.workflowScopeId&&z.resultDigest&&z.effects===0&&z.nativeResult.receipt==='sealed-simulated-return'&&z.nativeResult.loss===r.observedOutcomeLoss[z.action]&&v.legal.includes(z.action));
  assert(!ids.has(z.runId));ids.add(z.runId);assert.deepEqual([...z.legal].sort(),[...v.legal].sort());assert.deepEqual(Object.keys(z.scores).sort(),[...v.legal].sort());assert(Object.values(z.scores).every(Number.isFinite));
  assert.equal(z.origin==='NATIVE_FORCED',v.legal.length===1);if(z.origin==='NATIVE_FORCED')forced++;
  count++;times.push(dt);out.push({id:v.id,family:v.family,action:z.action,origin:z.origin,scores:z.scores,expected:r.expectedLoss[z.action],realized:z.nativeResult.loss,oracle:Math.min(...Object.values(r.expectedLoss)),optimal:r.acceptable.includes(z.action),necessary:v.legal.length>1&&!r.acceptable.includes('ASK'),oracleAsk:v.legal.length>1&&r.acceptable.includes('ASK'),legal:v.legal,expectedLoss:r.expectedLoss,observedLoss:r.observedOutcomeLoss,ms:dt});
 }
 return out;
}
const summarize=rs=>{const n=rs.filter(r=>r.necessary);return {loss:rs.reduce((s,r)=>s+r.expected,0)/rs.length,coverage:n.filter(r=>r.action!=='ASK').length/n.length}};
const stratum=process.argv[4];assert(['research-original','research-shape','research-mechanism'].includes(stratum));
const frozen=read('frozen-panels.json').find(p=>p.kind===kind&&p.name===(asset.experimentRowId??asset.name)&&p.families===asset.families);
assert(frozen&&[-.4,-.2,0,.2,.4].includes(frozen.selectedOffset));
if(kind==='candidate')assert.equal(asset.candidateDigest,frozen.candidateDigest);
const selected={offset:frozen.selectedOffset,result:[]},cal=[],dev=load(stratum);
const dr=await run(dev,selected.offset);
const ms=dr.map(r=>r.ms).sort((a,b)=>a-b),pct=p=>ms[Math.ceil(ms.length*p)-1];
const checks={count,nativeCalls,forced,uniqueRunIds:ids.size,illegal:0,effects:0};
assert.equal(dr.length,80);assert.equal(checks.count,checks.nativeCalls);assert.equal(checks.count,checks.uniqueRunIds);
const output={kind,asset,scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,selectedOffset:selected.offset,base:dr,checks,resources:{processMaxRSSKiB:process.resourceUsage().maxRSS,p50ms:pct(.5),p95ms:pct(.95)},node:process.version};
writeFileSync('traces/'+kind+'-'+index+'-'+stratum+'.json',JSON.stringify(output));
console.log(JSON.stringify({scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,base:dr.length,checks}));
