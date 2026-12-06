// Separate Node process per route; matched frozen scenario sequence and full ordinary workflow latency.
import {runGenerated} from '../r5_1-generation-core/workflow.mjs';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
import assert from 'node:assert/strict';
const [root,route]=process.argv.slice(2),raw=p=>readFileSync(join(root,p)),read=p=>JSON.parse(raw(p)),sha=b=>createHash('sha256').update(b).digest('hex');
assert.equal(process.version,'v22.12.0');
assert(['queue24','queue48','native-pressure','fitted-pressure-cost','old','native-risk-proxy'].includes(route));
const old=route==='old'||route==='native-risk-proxy',fit=route==='queue24'?'queue-fit24':old?'old-fit':'queue-fit48',config=old?'old/config-48.json':route==='queue24'?'queue/config-24.json':'queue/config-48.json';
const c=read(config),rec=read(fit+'/receipt.json'),model=fit+'/model.json',fitted=read('fitted-pressure-control.json');
const s=read('summary.json');assert.equal(sha(raw('workflow-receipts.json')),s.rawReceiptSha256);
const split=old?'proxy':'original',rows=read(old?'old/proxy.json':'queue/original.json'),expected=new Map(read('workflow-receipts.json').filter(r=>r.route===route&&r.split===split).map(r=>[r.id,r.actual]));
assert.equal(expected.size,80);const ids=new Set(),samples=[];
const req={mode:'TECHNICAL_ONLY',configSha256:sha(raw(config)),receiptSha256:sha(raw(fit+'/receipt.json')),scopeId:c.scopeId,candidateDigest:rec.candidateDigest};
const learned=['queue24','queue48','old'].includes(route);
async function one(row){
 const ac=c.actions,v=row.visible,mask=v[c.flags.force]?[v[c.flags.available]?ac.intervene:ac.ask]:[ac.continue,...(v[c.flags.available]?[ac.intervene]:[]),ac.ask];
 const native=async(v,a)=>{assert.deepEqual(v,row.visible);assert(mask.includes(a));return {action:a,effects:0,loss:row.realized[a]}};
 let z;
 if(learned)z=await runGenerated({request:req,configPath:join(root,config),receiptPath:join(root,fit+'/receipt.json'),modelPath:join(root,model),visible:v,executeNative:native});
 else{
  const w=await new StandardWorkflowSession({maxCalls:6,maxSteps:12,maxDepth:2}).run(async root=>{
   const p=old?0:Math.max(0,v.backlog+v.arrivalRate+.5*v.retryPressure-v.serviceCapacity);
   const scores=Object.fromEntries(mask.map(a=>[a,old?(a==='MONITOR'?8/(1+Math.exp(-(-3.5+4*v.temperature+1.1*v.vibration+.65*v.load-.15*v.age))):a==='INSPECT'?2:3):route==='native-pressure'?(a==='HOLD'?5*p:a==='ADD_WORKER'?1.5+5*Math.max(0,p-.55):3.2):Math.max(0,fitted.params[a].bias+fitted.params[a].coef*(a==='HOLD'?p:a==='ADD_WORKER'?Math.max(0,p-.55):0))]));
   const min=Math.min(...Object.values(scores)),a=mask.length===1?mask[0]:mask.filter(a=>scores[a]-min<=1e-9).sort()[0];
   const result=await root.invokeOutcome(async()=>({status:'COMPLETE',value:await native(v,a)}));assert.equal(result.status,'COMPLETE');
   return {status:'COMPLETE',value:{runId:root.runId,action:a,nativeResult:result.value}};
  });assert.equal(w.status,'COMPLETE');z=w.value;
 }
 assert(!ids.has(z.runId));ids.add(z.runId);assert.equal(z.action,expected.get(row.id).action);assert.deepEqual(z.nativeResult,expected.get(row.id).nativeResult);
}
for(const row of rows.slice(0,20))await one(row);
for(let pass=0;pass<3;pass++)for(const row of rows){const t=performance.now();await one(row);samples.push(performance.now()-t)}
const ordered=samples.slice().sort((a,b)=>a-b),pct=p=>ordered[Math.ceil(p*ordered.length)-1];
console.log(JSON.stringify({schema:'r52-resource-process/v1',route,scope:c.scopeId,split,node:process.version,warmup:20,measured:240,actualCalls:ids.size,actionParity:ids.size,peakRssKiB:process.resourceUsage().maxRSS,p50Ms:pct(.5),p95Ms:pct(.95),maxMs:ordered.at(-1),samplesMs:samples,modelBytes:learned?raw(model).length:0,modelCandidate:learned?rec.candidateDigest:null,configSha256:sha(raw(config)),controlSha256:route==='fitted-pressure-cost'?sha(raw('fitted-pressure-control.json')):null,nodeBinarySha256:sha(readFileSync(process.execPath)),limitations:'Separate process per route, shared host, one sequential pass; includes ordinary SDK and model file reload per call; diagnostic not isolated hardware/production utility.'}));
