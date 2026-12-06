// Train-side technical replay only; no cal/dev/reference data.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';
import * as model from './r5-dm1-models.mjs';
import {deterministicAction as dm0A} from './r5-dm1-br04a-train.mjs';
import {deterministicAction as dm0B} from './r5-dm1-br04b-train.mjs';
import {portfolioWorkflow,resolve,requestFor,projection} from './r5_1-p02-p06-bridge.mjs';
const raw=readFileSync(new URL('./r5-br03-simulator.mjs',import.meta.url),'utf8');
const sim=await import('data:text/javascript;base64,'+Buffer.from(raw.slice(raw.indexOf('function canonical('),raw.indexOf('export {generate'))+'\nexport {generate,legal,step,nativeAction};').toString('base64'));
const lock=JSON.parse(readFileSync(new URL('./r5_1-p02-p06-bridge-lock.json',import.meta.url)));
let runs=0,native=0,reads=0,rejected=0;const routes=[];
for(const scope of lock.scopes){
 const kind=scope.scopeId.split('.')[2].split('/')[0];
 for(const route of scope.routes){
  const req=requestFor(kind,route.route),a=resolve(req).asset;let n=0;
  for(let i=0;i<150;i+=5){
   const world=sim.generate('train',i,kind),actual=await portfolioWorkflow(req,world);let s=projection(kind,world.visible),steps=[];
   for(let k=0;k<3;k++){const mask=sim.legal(kind,s),act=mask.length===1?mask[0]:route.mode==='MODEL'?model.choose(a,structuredClone(s)).action:a?(kind==='inventory-quantity'?dm0A(model,a,s):dm0B(model,a,s)):sim.nativeAction(kind,s);
    const z=sim.step({kind,hidden:world.hidden},s,act);assert.notEqual(z.status,'REJECT');steps.push({action:act,status:z.status,observed:act.startsWith('READ_')?z.state.observations[act]:null});native++;if(z.status==='OBSERVED'){reads++;s=projection(kind,z.state);continue}
    assert.equal(actual.status,z.status);assert.equal(actual.loss,z.loss);assert.equal(actual.effects,0);break;
   }
   assert.deepEqual(actual.steps.map(({action,status,observed})=>({action,status,observed})),steps);assert(actual.runId&&actual.workflowScopeId);runs++;n++;
  }
  for(const x of [{mode:'PRODUCTION'},{researchSealDigest:'0'.repeat(64)},{candidateDigest:'0'.repeat(64)},{scopeId:'wrong'}]){await assert.rejects(()=>portfolioWorkflow({...req,...x},sim.generate('train',0,kind)));rejected++}
  routes.push({scope:kind,route:route.route,runs:n});
 }
}
assert.equal(runs,360);assert.equal(rejected,48);console.log(JSON.stringify({status:'TRAIN_SIDE_TECHNICAL_BRIDGE_PASS',runs,native,reads,rejected,routes,referenceResearch:'NOT_RUN',matchedCalDev:'NOT_RUN'}));
