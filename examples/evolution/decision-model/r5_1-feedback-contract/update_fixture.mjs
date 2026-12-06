// Actual ordinary SDK feedback collection and paired technical evaluation.
import assert from 'node:assert/strict';import {readFileSync,writeFileSync} from 'node:fs';import {createHash} from 'node:crypto';
import {createTechnicalCollector} from './collector.mjs';import {runTabular,legal,project} from '../r5_1-training/tabular_workflow.mjs';
const c=JSON.parse(readFileSync(new URL('./precontract.json',import.meta.url))),p=c.prior;
const reg=JSON.parse(readFileSync('old/scope-registration.json')).scopes.find(s=>s.scopeId===c.originalScopeId),recipeRow=reg.experimentDetails.find(r=>r.experimentRowId===p.name);
const sha=b=>createHash('sha256').update(b).digest('hex'),fileHash=f=>sha(readFileSync(f)),modelPath='prior.json';
function v(i,phase){const z=((i*37+phase*13)%101)/100;return {temperature:z,vibration:((i*19+phase*7)%101)/100,load:((i*11+phase*3)%101)/100,age:((i*23+phase*17)%101)/100,unsafe:i%11===10,inspectAvailable:i%4!==0}}
const prob=(s,shift)=>1/(1+Math.exp(-(-2.4+3*s.temperature+1.2*s.vibration+.7*s.load-.2*s.age+(shift?1.8*(1-s.temperature)*s.load:0))));
const loss=(s,a,u,shift)=>a==='MONITOR'?(u<prob(s,shift)?8:0):a==='INSPECT'?2:3;
const u=(i,phase)=>((i*67+phase*29)%103)/103;
const mode=process.argv[2];
if(mode==='collect'){
 let calls=0;const collect=createTechnicalCollector({mode:'UNSEALED_TECHNICAL_FIXTURE',registration:reg,recipeRow,modelPath,dataVersion:'technical-feedback-v2',executeNative:async(s,a,id)=>{calls++;return {action:a,loss:loss(s,a,u(Number(id.split('-').at(-1)),7),true),effects:0}}});
 const events=[];for(let i=0;i<120;i++)events.push(await collect({episodeId:'tech-feedback-'+i,family:'tech-feedback-'+Math.floor(i/5),visible:v(i,7)}));
 assert.equal(calls,120);writeFileSync('events.json',JSON.stringify(events)+'\n');console.log(JSON.stringify({collection:120,observed:events.filter(x=>x.observed).length,sha256:fileHash('events.json')}));
}else if(mode==='evaluate'){
 const rec=JSON.parse(readFileSync('output/update-receipt.json'));assert.equal(rec.status,'ACTUAL_TECHNICAL_ONLY');assert.equal(rec.eventFileSha256,fileHash('events.json'));
 const out=[];let calls=0;
 for(const stratum of ['retention','shift'])for(const route of rec.routes){
  const path='output/'+route.route+'.json';assert.equal(fileHash(path),route.candidateDigest);
  const req={mode:'RESEARCH_ONLY',scopeId:c.originalScopeId,contractDigest:p.contractDigest,registrationDigest:p.registrationDigest,experimentRowId:p.name,recipeDigest:p.recipeDigest,candidateDigest:route.candidateDigest};
  let expected=0,realized=0,necessary=0,covered=0,forced=0;const actions={};
  for(let i=0;i<80;i++){
   const s=v(i+1000,stratum==='retention'?11:17),mask=legal(project(s)),shift=stratum==='shift',e={MONITOR:8*prob(s,shift),INSPECT:2,ASK:3};
   let n=0;const z=await runTabular({request:req,registration:reg,recipeRow,modelPath:path,visible:s,askOffset:p.selectedOffset,executeNative:async(state,a)=>{assert.deepEqual(state,project(s));assert(mask.includes(a));n++;calls++;return {action:a,loss:loss(state,a,u(i+1000,shift?17:11),shift),effects:0}}});
   assert.equal(n,1);assert(mask.includes(z.action)&&z.effects===0);expected+=e[z.action];realized+=z.nativeResult.loss;actions[z.action]=(actions[z.action]??0)+1;
   if(mask.length===1)forced++;else if(Math.min(...mask.map(k=>e[k]))<e.ASK-1e-9){necessary++;if(z.action!=='ASK')covered++}
  }
  out.push({stratum,route:route.route,expected:expected/80,realized:realized/80,necessary,covered,forced,actions,n:80});
 }
 assert.equal(calls,480);console.log(JSON.stringify({status:'ACTUAL_TECHNICAL_EVALUATION',workflowRuns:calls,panels:out,independentResearch:'NOT_RUN',qualification:'NOT_QUALIFIED'}));
}else throw Error('mode');
