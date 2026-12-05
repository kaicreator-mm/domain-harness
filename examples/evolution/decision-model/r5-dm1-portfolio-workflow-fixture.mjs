// Non-reference technical fixture; never read or generate cal/dev/test.
import assert from 'node:assert/strict';
import {fixture} from './r5-dm1-models.mjs';
import {projection,requestFor,portfolioWorkflow} from './r5-dm1-portfolio-workflow.mjs';
const {rows,outcome}=fixture(),checks={},results=[];
for(const kind of ['device-risk','inventory-quantity','relation-candidate','evidence-choice']){
 const routes=kind==='relation-candidate'?[undefined,'cost-mlp-pooled','train-relation-frequency-native-cost']:kind==='evidence-choice'?[undefined,'original-native']:kind==='inventory-quantity'?[undefined,'demand-boost-native-optimizer']:[undefined];
 for(const route of routes){let count=0,read=0,ask=0;for(let i=0;i<8;i++){let v=rows[kind][i].visible,h=outcome[kind][i].observedOutcome;if(kind==='relation-candidate')h={outcomes:Object.fromEntries(v.candidates.map(c=>[c.id,{success:c.relation[0]>=2}]))};if(kind==='evidence-choice'){v={...v,observations:{},remaining:2};h={mode:v.signal,measurements:{READ_A:v.signal,READ_B:1-v.signal}}}const request=requestFor(kind,route),r=await portfolioWorkflow(request,{kind,visible:{...v,hiddenSentinel:999},hidden:h});assert(r.runId&&r.workflowScopeId&&['ASK','COMPLETE'].includes(r.status)&&r.effects===0&&r.nativeCalls<=3&&r.readCost<=2&&r.qualification==='NOT_QUALIFIED');assert(!Object.hasOwn(projection(kind,{...v,hiddenSentinel:999}),'hiddenSentinel'));count++;read+=r.steps.filter(s=>s.status==='OBSERVED').length;ask+=+(r.status==='ASK');}checks[kind+'/'+(route??'preferred')]=count===8;results.push({kind,route:route??'preferred',count,read,ask});}
}
const v=rows['relation-candidate'][0].visible,world={kind:'relation-candidate',visible:v,hidden:{outcomes:Object.fromEntries(v.candidates.map(c=>[c.id,{success:true}]))}},req=requestFor('relation-candidate');
await assert.rejects(()=>portfolioWorkflow({...req,mode:'PRODUCTION'},world),/NOT_AUTHORIZED/);
await assert.rejects(()=>portfolioWorkflow({...req,candidateDigest:'bad'},world),/candidate identity/);
await assert.rejects(()=>portfolioWorkflow({...req,contractDigest:'bad'},world),/scope identity/);
checks.productionDenied=checks.digestMismatchDenied=checks.scopeMismatchDenied=true;
const a=await portfolioWorkflow(req,world),b=await portfolioWorkflow(req,{...world,visible:{...v,candidates:v.candidates.slice().reverse()}});assert.equal(a.steps[0].action,b.steps[0].action);checks.reverse=true;
console.log(JSON.stringify({status:'ACTUAL_SDK_DEVELOPMENT_FIXTURE_PASS',node:process.version,checks,results,total:results.reduce((s,x)=>s+x.count,0)+2,scope:'non-reference synthetic fixtures; no independent test or qualification'}));
