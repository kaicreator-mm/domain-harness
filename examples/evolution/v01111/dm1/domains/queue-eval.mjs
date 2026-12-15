import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,join} from 'node:path';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {createDecisionTreeModelElement,createOperatorRole,tabularRuntimeSha256} from '@kaicreator/dh-ext-model';
const [dir,pressurePath,out]=process.argv.slice(2),root=resolve(dir),read=p=>JSON.parse(readFileSync(join(root,p))),sha=b=>createHash('sha256').update(b).digest('hex');
const receipt=read('fit-receipt.json'),evalBytes=readFileSync(join(root,'eval.json')),pressureBytes=readFileSync(pressurePath),pressure=JSON.parse(pressureBytes);
assert.equal(sha(evalBytes),receipt.evalSha256);
const actions=['HOLD','ADD_WORKER','DEFER'],fields=['backlog','arrivalRate','serviceCapacity','retryPressure',...actions.map(a=>'action_'+a)];
const limits={requestBytes:8192,responseBytes:2048,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:4096};
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0},ok=value=>({status:'COMPLETE',value});
const groups=new Map();
for(const row of JSON.parse(evalBytes).rows){if(!groups.has(row.id))groups.set(row.id,{id:row.id,family:row.family,state:Object.fromEntries(fields.slice(0,4).map(k=>[k,row.features[k]])),loss:{}});groups.get(row.id).loss[row.action]=row.label;}
const states=[...groups.values()];assert.equal(states.length,80);
const models=receipt.models.map(r=>{const artifact=readFileSync(join(root,r.artifact));assert.equal(sha(artifact),r.sha256);
 const identity={id:'r2-queue-cart-'+r.families,revision:'1',architecture:'tree',schema:'dm1-tabular-model/v1',scope:'r5.2.dm1.queue-allocation/v1',recipe:'r2-compatible-tree-cost-'+r.families,artifactSha256:r.sha256,runtimeSha256:tabularRuntimeSha256()};
 const model=createDecisionTreeModelElement({artifact,identity,limits,featureWidth:7});return {model,role:createOperatorRole(model,{workUnits:32,interpret:x=>x,verify:x=>Number.isFinite(x)&&x>=0})};
});
const rank=(s,legal)=>legal.slice().sort((a,b)=>s[a]-s[b]||(a<b?-1:a>b?1:0))[0];
const legal=v=>v.overload?(v.workerAvailable?['ADD_WORKER']:['DEFER']):['HOLD',...(v.workerAvailable===false?[]:['ADD_WORKER']),'DEFER'];
let calls=0;
async function run(m,v){
 const allowed=legal(v),session=new StandardWorkflowSession({maxCalls:16,maxSteps:32,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:2000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:100}});
 const result=await session.run(root=>root.child(0,async child=>{const scores={};for(const a of allowed){
   const r=await m.role.run(child,{identity:m.model.identity,factsRef:'queue-'+v.id,planRef:'native-mask-v1',input:[...fields.slice(0,4).map(k=>v.state[k]),...actions.map(b=>+(a===b))]},()=>true);
   if(r.status!=='COMPLETE')return r;calls++;scores[a]=r.value.value;
 }return ok(rank(scores,allowed));}),{goal:'queue allocation advisory decision',requiredKnowledge:[],terminalReads:0,validate:a=>allowed.includes(a)?ok(undefined):{status:'REJECT',reason:{code:'ILLEGAL',message:'ILLEGAL'}}});
 assert.equal(result.status,'COMPLETE',JSON.stringify(result));return result.value;
}
function dm0(v){const x=v.state,p=Math.max(0,x.backlog+x.arrivalRate+.5*x.retryPressure-x.serviceCapacity),c=Object.fromEntries(actions.map(a=>[a,pressure.params[a].bias+pressure.params[a].coef*(a==='ADD_WORKER'?Math.max(0,p-.55):a==='HOLD'?p:0)]));return rank(c,legal(v));}
const rows=[];
for(const v of states){const a=await run(models[0],v),b=await run(models[1],v);rows.push({id:v.id,family:v.family,loss:v.loss,old24:a,new48:b,dm0:dm0(v)});}
const metric=arm=>({rows:rows.length,optimal:rows.filter(r=>Math.abs(r.loss[r[arm]]-Math.min(...Object.values(r.loss)))<1e-9).length,meanRegret:rows.reduce((s,r)=>s+r.loss[r[arm]]-Math.min(...Object.values(r.loss)),0)/rows.length,illegal:rows.filter(r=>!actions.includes(r[arm])).length});
const checks=[];
for(const m of models){for(const [overload,workerAvailable,expected] of [[true,true,'ADD_WORKER'],[true,false,'DEFER']]){const v={...states[0],overload,workerAvailable};assert.equal(await run(m,v),expected);checks.push(expected);}const a=await run(m,{...states[0],workerAvailable:false});assert.notEqual(a,'ADD_WORKER');checks.push('UNAVAILABLE_EXCLUDED');}
const result={status:'ACTUAL_COMPATIBLE_QUEUE_REPLACEMENTS_RESEARCH',models:models.map(m=>m.model.identity),metrics:Object.fromEntries(['old24','new48','dm0'].map(k=>[k,metric(k)])),rows,calls,checks,pressureControlSha256:sha(pressureBytes),originalWeightsRecovered:false,qualification:false};
writeFileSync(out,JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({status:result.status,metrics:result.metrics,calls,checks}));
