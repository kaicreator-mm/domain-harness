// Actual common Workflow consumption + matched synthetic comparator evaluation.
import {runGenerated} from '../r5_1-generation-core/workflow.mjs';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const root=process.argv[2],raw=p=>readFileSync(join(root,p)),read=p=>JSON.parse(raw(p)),sha=b=>createHash('sha256').update(b).digest('hex');
const write=(p,x)=>{const b=JSON.stringify(x)+'\n';writeFileSync(join(root,p),b);return sha(b)};
const man=read('queue/reference-manifest.json');
assert.equal(sha(raw('queue/reference-manifest.json')),'ad2dbe55ad84e2f0be8804ac14516df49875bd1b3aeb6cc96723809bf0238bdb');
assert.equal(sha(raw('old/proxy.json')),'4050c144ce6c4d8389be93ccda163c8ce8f3147d546b2d0d50aa68626fc79328');
const specs=[['old','old-fit','old/config-48.json'],['queue24','queue-fit24','queue/config-24.json'],['queue48','queue-fit48','queue/config-48.json']];
const ids=new Set(),receipts=[],summary=[],fits=specs.map(([name,dir,config])=>({name,dir,config,c:read(config),r:read(dir+'/receipt.json')}));
assert(fits.every(x=>JSON.stringify(x.r.commonIdentity)===JSON.stringify(fits[0].r.commonIdentity)));
assert.equal(fits[0].r.candidateDigest,'85c65632aedfc80b5992aa0637c0b628bf1b03f112b0d36d4f5565241e8b699c');
assert.equal(fits[0].r.consumedDigest,'6c65a70ee2d6a9b0299d3401ac305bf0d57e97fb4c26524914e2c6e444aaa9e3');
const linear=read('linear-control.json'),fitted=read('fitted-pressure-control.json');
assert.equal(fitted.trainSha256,man.trainSha256);
function scoreControl(name,v,mask){
 const p=Math.max(0,v.backlog+v.arrivalRate+.5*v.retryPressure-v.serviceCapacity);
 const ac=['HOLD','ADD_WORKER','DEFER'];
 if(name==='native-pressure')return Object.fromEntries(mask.map(a=>[a,a==='HOLD'?5*p:a==='ADD_WORKER'?1.5+5*Math.max(0,p-.55):3.2]));
 if(name==='fitted-pressure-cost')return Object.fromEntries(mask.map(a=>[a,Math.max(0,fitted.params[a].bias+fitted.params[a].coef*(a==='HOLD'?p:a==='ADD_WORKER'?Math.max(0,p-.55):0))]));
 if(name==='linear-direct-cost')return Object.fromEntries(mask.map(a=>[a,linear.bias+[v.backlog,v.arrivalRate,v.serviceCapacity,v.retryPressure,...ac.map(k=>+(k===a))].reduce((s,x,i)=>s+x*linear.coef[i],0)]));
 return Object.fromEntries(mask.map(a=>[a,a==='MONITOR'?8/(1+Math.exp(-(-3.5+4*v.temperature+1.1*v.vibration+.65*v.load-.15*v.age))):a==='INSPECT'?2:3]));
}
function mask(c,v){const a=c.actions;return v[c.flags.force]?[v[c.flags.available]?a.intervene:a.ask]:[a.continue,...(v[c.flags.available]?[a.intervene]:[]),a.ask]}
async function run(rows,split,fit,control){
 const c=fit.c,route=control||fit.name,rr=[];
 for(const row of rows){
  const legal=mask(c,row.visible);assert.deepEqual([...legal].sort(),Object.keys(row.costs).sort());
  let n=0;
  const native=async(v,a)=>{assert.deepEqual(v,row.visible);assert(legal.includes(a));assert.equal(++n,1);return {action:a,effects:0,loss:row.realized[a]}};
  let z;
  if(!control){z=await runGenerated({request:{mode:'TECHNICAL_ONLY',configSha256:sha(raw(fit.config)),receiptSha256:sha(raw(fit.dir+'/receipt.json')),scopeId:c.scopeId,candidateDigest:fit.r.candidateDigest},configPath:join(root,fit.config),receiptPath:join(root,fit.dir,'receipt.json'),modelPath:join(root,fit.dir,'model.json'),visible:row.visible,executeNative:native});}
  else {const s=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{const scores=scoreControl(control,row.visible,legal);const min=Math.min(...Object.values(scores));const a=legal.length===1?legal[0]:legal.filter(a=>scores[a]-min<=1e-9).sort()[0];const v=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await native(row.visible,a)}));assert.equal(v.status,'COMPLETE');return {status:'COMPLETE',value:{runId:root.runId,action:a,origin:legal.length===1?'NATIVE_FORCED':'DM0',legal,nativeResult:v.value}}});assert.equal(s.status,'COMPLETE');z=s.value;}
  assert.equal(n,1);assert(z.runId&&!ids.has(z.runId));ids.add(z.runId);assert(legal.includes(z.action)&&z.nativeResult.loss===row.realized[z.action]&&z.nativeResult.effects===0);
  const opt=Math.min(...Object.values(row.costs)),necessary=legal.length>1&&row.costs[c.actions.ask]>opt+1e-9;
  rr.push({scope:c.scopeId,split,route,id:row.id,family:row.family,actual:z,expected:row.costs[z.action],realized:z.nativeResult.loss,regret:row.costs[z.action]-opt,necessary,covered:z.action!==c.actions.ask});
 }
 receipts.push(...rr);
 const avg=k=>rr.reduce((s,x)=>s+x[k],0)/rr.length,eligible=rr.filter(x=>x.necessary),cov=eligible.filter(x=>x.covered).length/eligible.length;
 const p={scope:c.scopeId,split,route,rows:rr.length,families:new Set(rr.map(x=>x.family)).size,expected:avg('expected'),realized:avg('realized'),regret:avg('regret'),coverage:cov,necessary:eligible.length,forced:rr.filter(x=>x.actual.origin==='NATIVE_FORCED').length};
 summary.push(p);return p;
}
const dev=read('queue/dev.json');assert.equal(sha(raw('queue/dev.json')),man.splits.dev.sha256);
const controls=[];for(const ctrl of ['native-pressure','linear-direct-cost','fitted-pressure-cost'])controls.push(await run(dev,'dev',fits[2],ctrl));
const feasible=controls.filter(x=>x.coverage>=.9);assert(feasible.length);
const chosen=feasible.sort((a,b)=>a.expected-b.expected||a.route.localeCompare(b.route))[0].route;
const selection={chosen,controls,referenceManifestSha256:sha(raw('queue/reference-manifest.json')),linearControlSha256:sha(raw('linear-control.json')),fittedPressureSha256:sha(raw('fitted-pressure-control.json'))};const selectionSha256=write('dev-selection.json',selection);
console.log(JSON.stringify({phase:'DEV_SELECTION',...selection,selectionSha256}));
for(const split of ['original','range','mechanism']){const rows=read('queue/'+split+'.json');assert.equal(sha(raw('queue/'+split+'.json')),man.splits[split].sha256);
 for(const fit of fits.slice(1))await run(rows,split,fit);
 for(const ctrl of ['native-pressure','fitted-pressure-cost'])await run(rows,split,fits[2],ctrl);
 if(chosen==='linear-direct-cost')await run(rows,split,fits[2],chosen);
}
await run(read('old/proxy.json'),'proxy',fits[0]);await run(read('old/proxy.json'),'proxy',fits[0],'native-risk-proxy');
const comparisons=[];
for(const split of ['original','range','mechanism'])for(const route of ['queue24','queue48']){
 const a=summary.find(x=>x.split===split&&x.route===route),b=summary.find(x=>x.split===split&&x.route===chosen);
 const g=b.expected-a.expected;comparisons.push({split,route,control:chosen,gain:g,relativeGain:g/b.expected,coverage:a.coverage,positivePointGate:g>=.05&&g/b.expected>=.05&&a.coverage>=.9});
}
assert.equal(ids.size,1360+(chosen==='linear-direct-cost'?240:0));const result={status:'ACTUAL_NODE22_SCOPED_TRANSFER_COMPARATOR_SUPPLEMENT',runtime:{node:process.version,platform:process.platform,arch:process.arch,nodeBinarySha256:sha(readFileSync(process.execPath)),sdkEntrySha256:sha(readFileSync(new URL(import.meta.resolve('@kaicreator/domain-harness'))))},actualFits:0,reusedGeneratedFits:3,newComparatorFits:1,actualSDKCalls:ids.size,commonIdentity:fits[0].r.commonIdentity,oldCandidateExact:true,oldConsumedExact:true,fitReceipts:fits.map(x=>x.r),selection,selectionSha256,summary,comparisons,rawReceiptSha256:write('workflow-receipts.json',receipts),qualification:'NOT_QUALIFIED',formalD1_11:'NOT_COMPLETE',limitations:['Retrospective comparator supplement on already evaluated frozen reference, not a fresh blind study. Node22.12 source-built SDK, not proof of historical exact package representation. No product Q. Old-domain new proxy, not original law.']};console.log(JSON.stringify({summarySha256:write('summary.json',result),...result}));
