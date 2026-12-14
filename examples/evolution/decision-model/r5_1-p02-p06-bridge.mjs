// Ordinary Domain App workflow, synthetic DM1 development reference only; no new SDK execution subsystem.
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as model from './r5-dm1-models.mjs';
import {deterministicAction as dm0A} from './r5-dm1-br04a-train.mjs';
import {deterministicAction as dm0B} from './r5-dm1-br04b-train.mjs';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
const read=n=>readFileSync(new URL(n,import.meta.url));
const hash=x=>createHash('sha256').update(x).digest('hex');
const canonical=x=>Array.isArray(x)?'['+x.map(canonical).join(',')+']':x!==null&&typeof x==='object'?'{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+':'+canonical(x[k])).join(',')+'}':JSON.stringify(x);
const digest=x=>hash(canonical(x));
const profiles=JSON.parse(read('r5-dm1-br05-portfolio.json')).profiles;
const researchLock=JSON.parse(read('r5_1-p02-p06-bridge-lock.json'));
const A=JSON.parse(read('r5-dm1-br04a-candidates.json')),B=JSON.parse(read('r5-dm1-br04b-candidates.json'));
const modelSha=hash(read('r5-dm1-models.mjs'));
if(A.modelSourceSha256!==modelSha||B.modelSourceSha256!==modelSha)throw Error('source pin mismatch');
const simSource=read('r5-br03-simulator.mjs').toString();
const sim=await import('data:text/javascript;base64,'+Buffer.from(simSource.slice(simSource.indexOf('function canonical('),simSource.indexOf('export {generate'))+'\nexport {legal,step,nativeAction};').toString('base64'));
function projection(kind,s){
 const num=(x,min,max)=>{if(!Number.isInteger(x)||x<min||x>max)throw Error('invalid numeric projection');return x};
 const bool=x=>{if(typeof x!=='boolean')throw Error('invalid boolean projection');return x};
 if(kind==='device-risk')return {temperature:num(s.temperature,0,4),vibration:num(s.vibration,0,4),age:num(s.age,0,3),load:num(s.load,0,3),unsafe:bool(s.unsafe),available:bool(s.available)};
 if(kind==='inventory-quantity'){const v={stock:num(s.stock,0,30),unit:num(s.unit,1,20),budget:num(s.budget,0,100),recent:num(s.recent,0,40),trend:num(s.trend,-10,10),category:num(s.category,0,3),quantities:s.quantities.map(x=>num(x,0,8))};if(!v.quantities.length||new Set(v.quantities).size!==v.quantities.length||v.quantities.some(q=>q%2||q*v.unit>v.budget))throw Error('invalid quantities');return v}
 if(kind==='relation-candidate'){const v={requestType:num(s.requestType,0,3),candidates:s.candidates.map(c=>{if(typeof c.id!=='string'||!c.id||c.id==='ASK'||!Array.isArray(c.relation)||c.relation.length!==3)throw Error('invalid candidate');return {id:c.id,eligible:bool(c.eligible),relation:c.relation.map(x=>num(x,0,4))}})};if(v.candidates.length<2||v.candidates.length>6||new Set(v.candidates.map(x=>x.id)).size!==v.candidates.length)throw Error('invalid set');return v}
 if(kind==='evidence-choice'){const tools=['READ_A','READ_B'],v={signal:num(s.signal,0,1),remaining:num(s.remaining,0,2),available:Object.fromEntries(tools.map(x=>[x,bool(s.available[x])])),costs:Object.fromEntries(tools.map(x=>[x,num(s.costs[x],1,2)])),observations:{}};for(const [k,z] of Object.entries(s.observations)){if(!tools.includes(k)||!v.available[k])throw Error('invalid observation');v.observations[k]=num(z,0,1)}if(Object.keys(v.observations).reduce((sum,k)=>sum+v.costs[k],0)!==2-v.remaining)throw Error('inconsistent read budget');return v}
 throw Error('unsupported scope');
}
function resolve(request){
 if(request?.mode!=='RESEARCH_ONLY'||request.researchSealDigest!==researchLock.sealSHA256)throw Error('NOT_AUTHORIZED');
 const profile=profiles.find(p=>p.scopeId===request.scopeId);
 if(!profile||request.contractDigest!==profile.contractDigest||request.referenceSealDigest!==profile.referenceSealDigest||request.thresholdPolicyDigest!==profile.thresholdPolicyDigest)throw Error('scope identity mismatch');
 const route=profile.options.find(o=>o.route===request.route&&o.candidateDigest===request.candidateDigest);
 if(!route)throw Error('candidate identity mismatch');
 // Only preferred and explicitly listed research options may be exercised; never authorize production.
 const locked=researchLock.scopes.find(s=>s.scopeId===request.scopeId);
 if(!locked||locked.contractDigest!==request.contractDigest||locked.referenceSealDigest!==request.referenceSealDigest||locked.thresholdPolicyDigest!==request.thresholdPolicyDigest||!locked.routes.some(r=>r.route===route.route&&r.candidateDigest===route.candidateDigest&&r.mode===route.mode))throw Error('route not sealed');
 const scope=[...A.scopes,...B.scopes].find(s=>s.kind===profile.kind);
 const found=scope.assets.find(a=>a.route===route.route)??(scope.deterministicComparator.asset.route===route.route?scope.deterministicComparator:null);
 const asset=found?.asset??null;
 if(asset&&digest(asset)!==route.candidateDigest)throw Error('asset digest mismatch');
 if(!asset&&(route.route!=='original-native'||digest({kind:profile.kind,route:'original-native',simSourceHash:hash(simSource)})!==route.candidateDigest))throw Error('native identity mismatch');
 return {profile,route,asset};
}
function requestFor(kind,routeName){const p=profiles.find(p=>p.kind===kind),route=p.options.find(o=>o.route===(routeName??p.preferred));return {mode:'RESEARCH_ONLY',researchSealDigest:researchLock.sealSHA256,scopeId:p.scopeId,contractDigest:p.contractDigest,referenceSealDigest:p.referenceSealDigest,thresholdPolicyDigest:p.thresholdPolicyDigest,route:route.route,candidateDigest:route.candidateDigest}}
async function portfolioWorkflow(request,world){
 const {profile,route,asset}=resolve(request),kind=profile.kind;
 if(world.kind!==kind)throw Error('world mismatch');
 let state=projection(kind,world.visible),steps=[],modelCalls=0,nativeCalls=0;
 const run=await new StandardWorkflowSession({maxCalls:8,maxSteps:20,maxDepth:2}).run(async root=>{
  const finish=(status,more={})=>({status:'COMPLETE',value:{status,...more,scopeId:profile.scopeId,route:route.route,candidateDigest:route.candidateDigest,runId:root.runId,workflowScopeId:root.scopeId,steps,modelCalls,nativeCalls,effects:0,qualification:'NOT_QUALIFIED'}});
  for(let i=0;i<3;i++){
   const mask=sim.legal(kind,state);
   if(mask.slice().sort().join('|')!==model.legal(kind,state).slice().sort().join('|')||!mask.length)return finish('REJECT',{reason:'NATIVE_MASK'});
   let action,origin;
   if(mask.length===1){action=mask[0];origin='NATIVE_FORCED'}
   else if(route.mode==='MODEL'){modelCalls++;const proposed=await root.invokeOutcome(()=>({status:'COMPLETE',value:model.choose(asset,structuredClone(state)).action}));if(proposed.status!=='COMPLETE')return finish('REJECT',{reason:'MODEL_FAILURE'});action=proposed.value;origin='MODEL'}
   else{action=asset?(kind==='device-risk'||kind==='inventory-quantity'?dm0A(model,asset,state):dm0B(model,asset,state)):sim.nativeAction(kind,state);origin='DM0'}
   if(!mask.includes(action))return finish('REJECT',{reason:'NATIVE_MASK'});
   nativeCalls++;const obs=await root.invokeOutcome(()=>({status:'COMPLETE',value:sim.step({kind,hidden:world.hidden},state,action)}));
   if(obs.status!=='COMPLETE'||obs.value.effects!==0||obs.value.status==='REJECT')return finish('REJECT',{reason:'NATIVE_EXECUTION'});
   const z=obs.value;steps.push({stateDigest:digest(state),action,origin,status:z.status,observed:action.startsWith('READ_')?z.state.observations[action]:null});
   if(z.status==='OBSERVED'){state=projection(kind,z.state);continue}
   if(!['COMPLETE','ASK'].includes(z.status)||sim.legal(kind,z.state).length!==0)return finish('REJECT',{reason:'TERMINAL_GUARD'});
   return finish(z.status,{loss:z.loss,readCost:kind==='evidence-choice'?2-z.state.remaining:0});
  }
  return finish('REJECT',{reason:'NATIVE_BUDGET'});
 });
 if(run.status!=='COMPLETE')throw Error('workflow failure');return run.value;
}
export {projection,resolve,requestFor,portfolioWorkflow};
