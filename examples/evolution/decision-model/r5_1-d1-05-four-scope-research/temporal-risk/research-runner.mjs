import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {runTemporal} from './temporal_workflow.mjs';
import {project} from './temporal_runtime.mjs';
const read=p=>JSON.parse(readFileSync(p)),grid=[-.4,-.2,0,.2,.4],avg=x=>x.length?x.reduce((a,b)=>a+b,0)/x.length:0;
const [kind,index]=process.argv.slice(2);
const reg=read('scope-registration.json').scopes.find(s=>s.scopeId==='r5.1.dm1.temporal-risk/v1');
const asset=(kind==='candidate'?read('models/receipt.json').assets:read('control-assets.json'))[+index];
const row=kind==='candidate'?reg.experimentDetails.find(r=>r.experimentRowId===asset.experimentRowId):null;
const req=kind==='candidate'?{mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:asset.candidateDigest}:null;
const projected=v=>({...project(v),unsafe:v.unsafe,inspectAvailable:v.inspectAvailable});
const legal=s=>s.unsafe?[s.inspectAvailable?'INSPECT':'ASK']:['MONITOR',...(s.inspectAvailable?['INSPECT']:[]),'ASK'];
const protocol=read('control-protocol.json');
function probability(s){
 const h=s.history,x=h.map(z=>z.signal),last=h.at(-1),full=[last.signal,last.load,avg(x),avg(x.slice(0,-1).map(z=>+(z>.65))),avg(x.slice(-3)),h.length],f=protocol.projections[asset.mode].map(i=>full[i]),p=asset.params;
 if(asset.kind==='linear')return 1/(1+Math.exp(-f.reduce((sum,z,i)=>sum+z*p.coef[i],p.bias)));
 if(asset.kind==='gbdt'){let y=p.base;for(const t of p.trees){let i=0;while(!t[i].is_leaf){const n=t[i];i=f[n.feature_idx]<=n.num_threshold?n.left:n.right}y+=t[i].value}return 1/(1+Math.exp(-y))}
 if(asset.kind==='beta')return avg(f.map((z,i)=>p.bins[i][Math.min(3,Math.max(0,Math.floor(z*4)))]));
 if(asset.kind==='global')return p.global;
 return null;
}
const choose=(scores,mask)=>{const m=Math.min(...mask.map(k=>scores[k]));return mask.filter(k=>scores[k]-m<=1e-9).sort()[0]};
async function controlRun(v,native,offset){
 const s=projected(v),mask=legal(s);const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
  let scores,action,origin,p=null;
  if(mask.length===1){action=mask[0];scores={[action]:0};origin='NATIVE_FORCED'}
  else{
   const proposal=await root.invokeOutcome(()=>{const p=probability(s);const all=asset.kind==='native-ask'?{MONITOR:8,INSPECT:4,ASK:0}:asset.kind==='native-inspect'?{MONITOR:8,INSPECT:0,ASK:3}:{MONITOR:8*p,INSPECT:2,ASK:3};all.ASK+=offset;return {status:'COMPLETE',value:{p,scores:Object.fromEntries(mask.map(k=>[k,all[k]]))}}});
   assert.equal(proposal.status,'COMPLETE');p=proposal.value.p;scores=proposal.value.scores;assert(Object.values(scores).every(Number.isFinite));action=choose(scores,mask);origin='CONTROL';
  }
  assert(mask.includes(action));const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await native(structuredClone(s),action)}));assert.equal(result.status,'COMPLETE');assert.equal(result.value.action,action);assert.equal(result.value.effects,0);
  return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,probability:p,legal:mask,nativeResult:result.value,resultDigest:createHash('sha256').update(JSON.stringify(result.value)).digest('hex'),effects:0}};
 });assert.equal(run.status,'COMPLETE');return run.value;
}
const load=sp=>{assert(['research-original','research-shape','research-mechanism'].includes(sp));const j=read('data/'+sp+'.json');return j.visible.map((v,i)=>[v,j.reference[i]])};
let count=0,nativeCalls=0,forced=0,causalChecks=0,causalMax=0;const ids=new Set();
async function one(v,r,offset,visible=v.state){
 let n=0;const native=async(s,act)=>{assert.deepEqual(s,projected(v.state));assert(v.legal.includes(act)&&Object.hasOwn(r.observedOutcomeLoss,act));n++;nativeCalls++;return {action:act,loss:r.observedOutcomeLoss[act],effects:0,receipt:'sealed-simulated-return'}};
 const start=performance.now();const z=kind==='candidate'?await runTemporal({request:req,registration:reg,recipeRow:row,modelPath:'models/'+asset.file,visible,executeNative:native,askOffset:offset}):await controlRun(visible,native,offset);const ms=performance.now()-start;
 assert(n===1&&z.runId&&z.workflowScopeId&&z.resultDigest&&z.effects===0&&z.nativeResult.receipt==='sealed-simulated-return'&&z.nativeResult.loss===r.observedOutcomeLoss[z.action]&&v.legal.includes(z.action)&&!ids.has(z.runId));ids.add(z.runId);
 assert.deepEqual([...z.legal].sort(),[...v.legal].sort());assert.deepEqual(Object.keys(z.scores).sort(),[...v.legal].sort());assert(Object.values(z.scores).every(Number.isFinite));assert.equal(z.origin==='NATIVE_FORCED',v.legal.length===1);
 if(z.origin==='NATIVE_FORCED'){forced++;assert.equal(z.probability,null)}else if(kind==='candidate'||!asset.kind.startsWith('native-')){assert(Number.isFinite(z.probability)&&z.probability>=0&&z.probability<=1);assert.equal(z.scores.MONITOR,8*z.probability)}
 count++;
 return {id:v.id,family:v.family,action:z.action,origin:z.origin,scores:z.scores,probability:z.probability,expected:r.expectedLoss[z.action],realized:z.nativeResult.loss,oracle:Math.min(...Object.values(r.expectedLoss)),optimal:r.acceptable.includes(z.action),necessary:v.legal.length>1&&!r.acceptable.includes('ASK'),oracleAsk:v.legal.length>1&&r.acceptable.includes('ASK'),legal:v.legal,expectedLoss:r.expectedLoss,observedLoss:r.observedOutcomeLoss,state:projected(v.state),ms};
}
async function evaluate(rows,offset){const out=[];for(const [v,r] of rows)out.push(await one(v,r,offset));return out}
const summary=rs=>{const n=rs.filter(r=>r.necessary);return {loss:rs.reduce((s,r)=>s+r.expected,0)/rs.length,coverage:n.length?n.filter(r=>r.action!=='ASK').length/n.length:null}};
const stratum=process.argv[4];assert(['research-original','research-shape','research-mechanism'].includes(stratum));
const frozen=read('frozen-panels.json').find(p=>p.kind===kind&&p.name===(asset.experimentRowId??asset.name)&&p.families===asset.families);
assert(frozen&&[-.4,-.2,0,.2,.4].includes(frozen.selectedOffset));
if(kind==='candidate')assert.equal(asset.candidateDigest,frozen.candidateDigest);
const selected={offset:frozen.selectedOffset,result:[]},cal=[],dev=load(stratum);
const dr=await evaluate(dev,selected.offset);
for(const [rows,base] of [[cal,selected.result],[dev,dr]])for(let i=0;i<rows.length;i++){
 const [v,r]=rows[i],a=base[i],h=v.state.history;
 const padded={...v.state,length:h.length,history:[...h,{signal:1,load:0},{signal:0,load:1},{signal:1,load:1}],hiddenSentinel:999};
 const b=await one(v,r,selected.offset,padded);
 assert.equal(a.action,b.action);assert.equal(a.origin,b.origin);assert.deepEqual(a.scores,b.scores);assert.equal(a.probability,b.probability);
 causalMax=Math.max(causalMax,...Object.keys(a.scores).map(k=>Math.abs(a.scores[k]-b.scores[k])));causalChecks++;
}
const ms=dr.map(r=>r.ms).sort((a,b)=>a-b),pct=p=>ms[Math.ceil(ms.length*p)-1];
const checks={count,nativeCalls,forced,uniqueRunIds:ids.size,illegal:0,effects:0,causalChecks,causalMax};
assert.equal(dr.length,80);assert.equal(checks.count,checks.nativeCalls);assert.equal(checks.count,checks.uniqueRunIds);
const output={kind,asset,scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,selectedOffset:selected.offset,base:dr,checks,resources:{processMaxRSSKiB:process.resourceUsage().maxRSS,p50ms:pct(.5),p95ms:pct(.95)},node:process.version};
writeFileSync('traces/'+kind+'-'+index+'-'+stratum+'.json',JSON.stringify(output));
console.log(JSON.stringify({scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,base:dr.length,checks}));
