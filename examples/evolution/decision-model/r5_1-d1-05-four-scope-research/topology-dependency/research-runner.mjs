import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {performance} from 'node:perf_hooks';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {runGraph} from './graph_workflow.mjs';
import {project} from './graph_runtime.mjs';
const read=p=>JSON.parse(readFileSync(p)),grid=[-.4,-.2,0,.2,.4],avg=x=>x.length?x.reduce((a,b)=>a+b,0)/x.length:0;
const [kind,index]=process.argv.slice(2);
const reg=read('scope-registration.json').scopes.find(s=>s.scopeId==='r5.1.dm1.topology-dependency/v1');
const asset=(kind==='candidate'?read('models/receipt.json').assets:read('control-assets.json'))[+index];
const row=reg.experimentDetails[0];
const req=kind==='candidate'?{mode:'RESEARCH_ONLY',scopeId:reg.scopeId,contractDigest:reg.contractDigest,registrationDigest:reg.registrationDigest,recipeDigest:row.recipeDigest,experimentRowId:row.experimentRowId,candidateDigest:asset.candidateDigest}:null;
const protocol=read('control-protocol.json');
const maskOf=s=>s.nodes.filter(n=>n.candidate&&n.eligible).map(n=>n.id).concat('ASK');
function features(s,k){
 const by=new Map(s.nodes.map(n=>[n.id,n])),adj=new Map(s.nodes.map(n=>[n.id,new Set()]));
 for(const [a,b] of s.edges){adj.get(a).add(b);adj.get(b).add(a)}
 const first=adj.get(k),second=new Set();
 for(const n of first)for(const m of adj.get(n))if(m!==k&&!first.has(m))second.add(m);
 const a=[...first].sort().map(i=>by.get(i).signal),b=[...second].sort().map(i=>by.get(i).signal);
 return [by.get(k).signal,avg(a),avg(b),b.length?Math.max(...b):0,b.length,+(b.length===0)];
}
function score(s,k){const f=features(s,k),p=asset.params;return p.bins[protocol.projections[asset.mode].map(i=>Math.min(3,Math.max(0,Math.floor(f[i]*4)))).join(',')]??p.prior}
const choose=(scores,mask)=>{const m=Math.min(...mask.map(k=>scores[k]));return mask.filter(k=>scores[k]-m<=1e-9).sort()[0]};
async function controlRun(v,native,offset){
 const s=project(v),mask=maskOf(s);const run=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
 let scores,action,origin;
 if(mask.length===1){scores={ASK:0};action='ASK';origin='NATIVE_FORCED'}
 else{
 const proposal=await root.invokeOutcome(()=>({status:'COMPLETE',value:Object.fromEntries(mask.filter(k=>k!=='ASK').map(k=>[k,asset.kind==='native-ask'?6:asset.kind==='native-first'?0:score(s,k)]))}));
 assert.equal(proposal.status,'COMPLETE');scores={...proposal.value,ASK:(asset.kind==='native-ask'?0:2.6)+offset};assert(Object.values(scores).every(Number.isFinite));action=choose(scores,mask);origin='CONTROL';
 }
 assert(mask.includes(action));const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await native(structuredClone(s),action)}));assert.equal(result.status,'COMPLETE');assert.equal(result.value.action,action);assert.equal(result.value.effects,0);
 return {status:'COMPLETE',value:{runId:root.runId,workflowScopeId:root.scopeId,action,origin,scores,legal:mask,nativeResult:result.value,resultDigest:createHash('sha256').update(JSON.stringify(result.value)).digest('hex'),effects:0}}
 });assert.equal(run.status,'COMPLETE');return run.value;
}
const load=sp=>{assert(['research-original','research-shape','research-mechanism'].includes(sp));const j=read('data/'+sp+'.json');return j.visible.map((v,i)=>[v,j.reference[i]])};
let count=0,nativeCalls=0,forced=0,permChecks=0,relabelChecks=0,permMax=0,relabelMax=0,tieEquivalent=0;const ids=new Set();
async function one(v,r,offset,visible=v.state,back=null){
 const old=k=>k==='ASK'||!back?k:back[k];
 let n=0;const native=async(s,act)=>{assert.deepEqual(s,project(visible));assert(v.legal.includes(old(act))&&Object.hasOwn(r.observedOutcomeLoss,old(act)));n++;nativeCalls++;return {action:act,loss:r.observedOutcomeLoss[old(act)],effects:0,receipt:'sealed-simulated-return'}};
 const start=performance.now();const z=kind==='candidate'?await runGraph({request:req,registration:reg,recipeRow:row,modelPath:'models/'+asset.file,visible,executeNative:native,askOffset:offset}):await controlRun(visible,native,offset);const ms=performance.now()-start;
 assert(n===1&&z.runId&&z.workflowScopeId&&z.resultDigest&&z.effects===0&&z.nativeResult.receipt==='sealed-simulated-return'&&z.nativeResult.loss===r.observedOutcomeLoss[old(z.action)]&&v.legal.includes(old(z.action))&&!ids.has(z.runId));ids.add(z.runId);
 assert.deepEqual([...z.legal].map(old).sort(),[...v.legal].sort());assert.deepEqual(Object.keys(z.scores).map(old).sort(),[...v.legal].sort());assert(Object.values(z.scores).every(Number.isFinite));assert.equal(z.origin==='NATIVE_FORCED',v.legal.length===1);if(z.origin==='NATIVE_FORCED')forced++;
 count++;
 return {id:v.id,family:v.family,action:old(z.action),origin:z.origin,scores:Object.fromEntries(Object.entries(z.scores).map(([k,s])=>[old(k),s])),expected:r.expectedLoss[old(z.action)],realized:z.nativeResult.loss,oracle:Math.min(...Object.values(r.expectedLoss)),optimal:r.acceptable.includes(old(z.action)),necessary:v.legal.length>1&&!r.acceptable.includes('ASK'),oracleAsk:v.legal.length>1&&r.acceptable.includes('ASK'),legal:v.legal,expectedLoss:r.expectedLoss,observedLoss:r.observedOutcomeLoss,state:project(v.state),ms};
}
function equivalent(a,b){
 const delta=Math.max(...Object.keys(a.scores).map(k=>Math.abs(a.scores[k]-b.scores[k])));
 assert(delta<1e-9);if(a.action!==b.action){assert(Math.abs(a.scores[a.action]-a.scores[b.action])<=1e-9);tieEquivalent++}return delta;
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
 const [v,r]=rows[i],a=base[i],s=v.state;
 const reversed={nodes:[...s.nodes].reverse(),edges:[...s.edges].reverse().map(e=>[...e].reverse())};
 const b=await one(v,r,selected.offset,reversed);permMax=Math.max(permMax,equivalent(a,b));permChecks++;
 const map=Object.fromEntries([...s.nodes].reverse().map((n,j)=>[n.id,'opaque-'+j])),back=Object.fromEntries(Object.entries(map).map(([k,w])=>[w,k]));
 const relabeled={nodes:[...s.nodes].reverse().map(n=>({...n,id:map[n.id]})),edges:s.edges.map(([x,y])=>[map[x],map[y]])};
 const c=await one(v,r,selected.offset,relabeled,back);relabelMax=Math.max(relabelMax,equivalent(a,c));relabelChecks++;
}
const ms=dr.map(r=>r.ms).sort((a,b)=>a-b),pct=p=>ms[Math.ceil(ms.length*p)-1];
const checks={count,nativeCalls,forced,uniqueRunIds:ids.size,illegal:0,effects:0,permChecks,permMax,relabelChecks,relabelMax,tieEquivalent};
assert.equal(dr.length,80);assert.equal(checks.count,checks.nativeCalls);assert.equal(checks.count,checks.uniqueRunIds);
const output={kind,asset,scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,selectedOffset:selected.offset,base:dr,checks,resources:{processMaxRSSKiB:process.resourceUsage().maxRSS,p50ms:pct(.5),p95ms:pct(.95)},node:process.version};
writeFileSync('traces/'+kind+'-'+index+'-'+stratum+'.json',JSON.stringify(output));
console.log(JSON.stringify({scope:frozen.scope,name:frozen.name,families:frozen.families,stratum,base:dr.length,checks}));
