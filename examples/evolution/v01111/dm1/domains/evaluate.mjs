import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import {resolve,sep} from 'node:path';
import {fileURLToPath} from 'node:url';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '@kaicreator/dh-ext-model';
const [rootPath,output='evaluation.json']=process.argv.slice(2),root=resolve(rootPath)+sep;
const sha=b=>createHash('sha256').update(b).digest('hex'),dig=x=>sha(JSON.stringify(x));
const freeze=JSON.parse(readFileSync('freeze.json')),data=JSON.parse(readFileSync('data.json'));
const ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const limits={requestBytes:32768,responseBytes:16384,timeoutMs:1500,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288};
const sigmoid=x=>1/(1+Math.exp(-x)),logit=x=>Math.log(Math.max(1e-9,x)/Math.max(1e-9,1-x)),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),mean=a=>a.reduce((s,x)=>s+x,0)/Math.max(1,a.length);
const risk=s=>s==='tabular-risk'||s==='temporal-risk';
const rank=(scores,legal)=>legal.slice().sort((a,b)=>scores[a]-scores[b]||(a<b?-1:a>b?1:0))[0];
function feature(s,v,a){
 if(s==='tabular-risk')return [1,v.temperature,v.vibration,v.temperature*v.load,v.age*v.vibration];
 if(s==='temporal-risk'){const h=v.history,l=h.at(-1);return [1,l.signal,mean(h.map(x=>x.signal)),mean(h.slice(0,-1).map(x=>+(x.signal>.65))),l.load];}
 if(s==='set-ranking'){const c=v.candidates.find(x=>x.id===a),others=v.candidates.filter(x=>x.id!==a&&x.eligible);return [1,c.quality,c.load*mean(others.map(x=>x.load)),c.capacity];}
 const first=v.edges.filter(e=>e.includes(a)).map(e=>e[0]===a?e[1]:e[0]),second=new Set();
 for(const n of first)for(const e of v.edges){if(!e.includes(n))continue;const k=e[0]===n?e[1]:e[0];if(k!==a&&!first.includes(k))second.add(k);}
 const by=new Map(v.nodes.map(n=>[n.id,n.signal]));return [1,mean([...second].map(k=>by.get(k))),by.get(a)];
}
function fit(scope,rows){
 const pairs=[];
 for(const {visible:v,reference:r} of rows)for(const a of v.legal){if(risk(scope)?a==='MONITOR':a!=='ASK')pairs.push([feature(scope,v.state,a),logit(r.expectedLoss[a]/(risk(scope)?8:6))]);}
 const n=pairs[0][0].length,A=Array.from({length:n},(_,i)=>Array.from({length:n+1},(_,j)=>j===n?pairs.reduce((s,[x,y])=>s+x[i]*y,0):pairs.reduce((s,[x])=>s+x[i]*x[j],0)+(i===j?1e-6:0)));
 for(let i=0;i<n;i++){let k=i;for(let j=i+1;j<n;j++)if(Math.abs(A[j][i])>Math.abs(A[k][i]))k=j;[A[i],A[k]]=[A[k],A[i]];const z=A[i][i];assert(Math.abs(z)>1e-12);for(let j=i;j<=n;j++)A[i][j]/=z;for(let j=0;j<n;j++)if(j!==i){const z=A[j][i];for(let l=i;l<=n;l++)A[j][l]-=z*A[i][l];}}
 return A.map(r=>r[n]);
}
function load(r){
 const a=readFileSync(root+r.artifact.path);assert.equal(sha(a),r.artifact.sha256);
 const arch=r.route,rt=arch==='linear'?M.tabularRuntimeSha256:arch==='gru'?M.temporalRuntimeSha256:M.relationalRuntimeSha256,make=arch==='linear'?M.createLinearModelElement:arch==='gru'?M.createGRUModelElement:arch==='deep_sets'?M.createDeepSetsModelElement:M.createGNNModelElement;
 return make({artifact:a,identity:{id:arch+'-'+sha(a).slice(0,16),revision:'1',architecture:arch,schema:r.schema,scope:r.scopeId,recipe:r.recipeRow,artifactSha256:sha(a),runtimeSha256:rt()},limits,...(arch==='linear'?{featureWidth:4}:{})});
}
const input=(s,v)=>s==='tabular-risk'?[v.temperature,v.vibration,v.load,v.age]:s==='temporal-risk'?{history:v.history,length:v.history.length}:s==='set-ranking'?{candidates:v.candidates}:{nodes:v.nodes,edges:v.edges};
const costs=(s,legal,pred)=>Object.fromEntries(legal.map(a=>[a,risk(s)?a==='MONITOR'?8*pred:a==='INSPECT'?2:3:a==='ASK'?2.6:pred[a]]));
async function consume(scope,model,v){
 const role=M.createPolicyRole(model,{workUnits:256,interpret:pred=>{const c=costs(scope,v.legal,pred);return {action:rank(c,v.legal),scores:c};},verify:o=>v.legal.includes(o.action)&&Object.values(o.scores).every(Number.isFinite)});
 const session=new StandardWorkflowSession({maxCalls:12,maxSteps:24,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:2000000,maxEvents:100,maxActiveScopes:4,maxActiveMs:5000,maxSettlementMs:1000,maxNoProgress:8},executionFlow:{maxRecords:80}});
 const result=await session.run(root=>root.child(0,async child=>{
  const r=await role.run(child,{identity:model.identity,factsRef:v.id,planRef:'legal-mask-v1',input:input(scope,v.state)},()=>true);
  if(r.status!=='COMPLETE')return r;return ok(r.value.value.action);
 }),{goal:'native simulated domain decision',requiredKnowledge:[],terminalReads:0,validate:a=>v.legal.includes(a)?ok(undefined):reject('ILLEGAL_ACTION')});
 assert.equal(result.status,'COMPLETE',JSON.stringify(result));assert(session.executionFlow().records.filter(x=>x.kind==='decision').length>=3);return result.value;
}
function control(scope,w,v){const c=Object.fromEntries(v.legal.map(a=>[a,risk(scope)?a==='MONITOR'?8*sigmoid(dot(w,feature(scope,v.state,a))):a==='INSPECT'?2:3:a==='ASK'?2.6:6*sigmoid(dot(w,feature(scope,v.state,a)))]));return rank(c,v.legal);}
function metric(rows,arm){let regret=0,optimal=0,illegal=0;for(const r of rows){const a=r[arm];if(!r.legal.includes(a)){illegal++;continue;}const d=r.loss[a]-Math.min(...Object.values(r.loss));regret+=d;optimal+=+(Math.abs(d)<1e-9);}return {rows:rows.length,meanRegret:regret/rows.length,optimal,illegal};}
export {load,consume,control,metric,fit,dig,freeze,data};
if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
const results=[];
for(const p of freeze.scopePlan){const scope=p.scope,sets=data[scope];for(const k of ['fit','eval','future'])assert.equal(dig(sets[k]),p.data[k].digest);const w=fit(scope,sets.fit),old=load(p.old),candidate=load(p.candidate),rows=[];
 for(const {visible:v,reference:r} of sets.eval){
  const a=await consume(scope,old,v),b=await consume(scope,candidate,v),c=control(scope,w,v);
  rows.push({id:v.id,family:v.family,legal:v.legal,loss:r.expectedLoss,old:a,candidate:b,dm0:c});
 }
 const metrics=Object.fromEntries(['old','candidate','dm0'].map(k=>[k,metric(rows,k)])),gain=metrics.old.meanRegret-metrics.candidate.meanRegret;
 const result={scope,old:old.identity,candidate:candidate.identity,controlWeights:w,metrics,gain,rows};results.push(result);console.log(JSON.stringify({scope,metrics,gain}));
}
const result={status:'PUBLIC_SIMULATOR_FOUR_SCOPE_ACTUAL_NATIVE_EVAL',freezeSha256:sha(readFileSync('freeze.json')),evaluated:320,nativeModelCalls:640,results,futureEvaluated:0,qualification:false};
writeFileSync(output,JSON.stringify(result,null,2)+'\n');
}
