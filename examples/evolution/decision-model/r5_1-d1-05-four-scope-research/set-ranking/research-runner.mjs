import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {runSet} from './set_workflow.mjs';
import {project} from './set_runtime.mjs';
const read=p=>JSON.parse(readFileSync(p)),grid=[-.4,-.2,0,.2,.4];
const [kind,index]=process.argv.slice(2);
const reg=read('scope-registration.json').scopes.find(s=>s.scopeId==='r5.1.dm1.set-ranking/v1');
const asset=(kind==='candidate'?read('models/receipt.json').assets:read('control-assets.json'))[+index];
const row=kind==='candidate'?reg.experimentDetails.find(r=>r.experimentRowId===asset.experimentRowId):null;
const objective=row?.recipe.objective??'pointwise-expected-cost';
const req=kind==='candidate'?{mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:asset.candidateDigest}:null;
const dense=(x,w,b,relu)=>b.map((z,j)=>{const v=x.reduce((s,x,i)=>s+x*w[i][j],z);return relu?Math.max(0,v):v});
const features=(s,c)=>{const a=[c.quality,c.load,c.capacity],p=s.candidates.filter(z=>z.eligible&&z.id!==c.id).map(z=>z.load);return asset.full?a.concat(p.length?p.reduce((a,b)=>a+b,0)/p.length:0,p.length?Math.max(...p):0):a};
const score=(s,c)=>{const x=features(s,c),p=asset.params;return asset.kind==='mlp'?dense(dense(x,p[0],p[1],true),p[2],p[3],false)[0]:p.bins[x.map(v=>Math.min(3,Math.max(0,Math.floor(v*4)))).join(',')]??p.prior};
const choose=(scores,mask)=>{const m=Math.min(...mask.map(k=>scores[k]));return mask.filter(k=>scores[k]-m<=1e-9).sort()[0]};
async function controlRun(visible,executeNative,offset){
 const state=project(visible),eligible=state.candidates.filter(c=>c.eligible),mask=eligible.map(c=>c.id).concat('ASK');
 const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin;
  if(mask.length===1){scores={ASK:0};action='ASK';origin='NATIVE_FORCED'}
  else{const proposed=await root.invokeOutcome(()=>({status:'COMPLETE',value:Object.fromEntries(eligible.map(c=>[c.id,score(state,c)]))}));assert.equal(proposed.status,'COMPLETE');scores={...proposed.value,ASK:2.6+offset};assert(Object.values(scores).every(Number.isFinite));action=choose(scores,mask);origin='CONTROL'}
  assert(mask.includes(action));const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await executeNative(structuredClone(state),action)}));assert.equal(result.status,'COMPLETE');assert.equal(result.value.action,action);assert.equal(result.value.effects,0);
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:result.value,resultDigest:createHash('sha256').update(JSON.stringify(result.value)).digest('hex'),effects:0}}
 });assert.equal(run.status,'COMPLETE');return run.value;
}
const load=sp=>{assert(['research-original','research-shape','research-mechanism'].includes(sp));const j=read('data/'+sp+'.json');return j.visible.map((v,i)=>[v,j.reference[i]])};
let count=0,nativeCalls=0,forced=0,permChecks=0,maskChecks=0,permMax=0,maskMax=0,tieEquivalent=0;const ids=new Set();
async function one(v,r,offset,visible=v.state){
 let n=0;const native=async(s,act)=>{assert.deepEqual(s,project(visible));assert(v.legal.includes(act)&&Object.hasOwn(r.observedOutcomeLoss,act));n++;nativeCalls++;return {action:act,loss:r.observedOutcomeLoss[act],effects:0,receipt:'sealed-simulated-return'}};
 const start=performance.now();const z=kind==='candidate'?await runSet({request:req,registration:reg,recipeRow:row,modelPath:'models/'+asset.file,visible,executeNative:native,askOffset:offset}):await controlRun(visible,native,offset);const ms=performance.now()-start;
 assert(n===1&&z.runId&&z.workflowScopeId&&z.resultDigest&&z.effects===0&&z.nativeResult.receipt==='sealed-simulated-return'&&z.nativeResult.loss===r.observedOutcomeLoss[z.action]&&v.legal.includes(z.action)&&!ids.has(z.runId));ids.add(z.runId);
 assert.deepEqual([...z.legal].sort(),[...v.legal].sort());assert.deepEqual(Object.keys(z.scores).sort(),[...v.legal].sort());assert(Object.values(z.scores).every(Number.isFinite));
 assert.equal(z.origin==='NATIVE_FORCED',v.legal.length===1);if(z.origin==='NATIVE_FORCED')forced++;
 count++;
 return {id:v.id,family:v.family,action:z.action,origin:z.origin,scores:z.scores,expected:r.expectedLoss[z.action],realized:z.nativeResult.loss,oracle:Math.min(...Object.values(r.expectedLoss)),optimal:r.acceptable.includes(z.action),necessary:v.legal.length>1&&!r.acceptable.includes('ASK'),oracleAsk:v.legal.length>1&&r.acceptable.includes('ASK'),legal:v.legal,expectedLoss:r.expectedLoss,observedLoss:r.observedOutcomeLoss,state:project(visible),ms};
}
function equivalent(a,b){
 const delta=Math.max(...Object.keys(a.scores).map(k=>Math.abs(a.scores[k]-b.scores[k])));
 assert(delta<1e-9);if(a.action!==b.action){assert(Math.abs(a.scores[a.action]-a.scores[b.action])<=1e-9);tieEquivalent++}return delta;
}
async function evaluate(rows,offset){const out=[];for(const [v,r] of rows)out.push(await one(v,r,offset));return out}
const summary=rs=>{const n=rs.filter(r=>r.necessary);return {loss:rs.reduce((s,r)=>s+r.expected,0)/rs.length,coverage:n.filter(r=>r.action!=='ASK').length/n.length}};
const stratum=process.argv[4];assert(['research-original','research-shape','research-mechanism'].includes(stratum));
const frozen=read('frozen-panels.json').find(p=>p.kind===kind&&p.name===(asset.experimentRowId??asset.name)&&p.families===asset.families);
assert(frozen&&[-.4,-.2,0,.2,.4].includes(frozen.selectedOffset));
if(kind==='candidate')assert.equal(asset.candidateDigest,frozen.candidateDigest);
const selected={offset:frozen.selectedOffset,result:[]},cal=[],dev=load(stratum);
const dr=await evaluate(dev,selected.offset);
for(const [rows,base] of [[cal,selected.result],[dev,dr]]){
 for(let i=0;i<rows.length;i++){const [v,r]=rows[i],a=base[i];const reverse=await one(v,r,selected.offset,{candidates:[...v.state.candidates].reverse()});permMax=Math.max(permMax,equivalent(a,reverse));permChecks++;
 const eligible=v.state.candidates.filter(c=>c.eligible);
 if(eligible.length&&eligible.length<v.state.candidates.length){const masked=await one(v,r,selected.offset,{candidates:eligible});maskMax=Math.max(maskMax,equivalent(a,masked));maskChecks++}
 }
}
const ms=dr.map(r=>r.ms).sort((a,b)=>a-b),pct=p=>ms[Math.ceil(ms.length*p)-1];
const checks={count,nativeCalls,forced,uniqueRunIds:ids.size,illegal:0,effects:0,permChecks,permMax,maskChecks,maskMax,tieEquivalent};
assert.equal(dr.length,80);assert.equal(checks.count,checks.nativeCalls);assert.equal(checks.count,checks.uniqueRunIds);
const output={kind,asset,scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,selectedOffset:selected.offset,base:dr,checks,resources:{processMaxRSSKiB:process.resourceUsage().maxRSS,p50ms:pct(.5),p95ms:pct(.95)},node:process.version};
writeFileSync('traces/'+kind+'-'+index+'-'+stratum+'.json',JSON.stringify(output));
console.log(JSON.stringify({scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,base:dr.length,checks}));
