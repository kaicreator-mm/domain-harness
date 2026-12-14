import assert from 'node:assert/strict';
import {InteractionElement,TypedDecisionElement} from '@kaicreator/domain-harness';
import type {TypedDecisionRequest} from '@kaicreator/domain-harness';
import {openCatalogDemo,demoIsbn,demoRevision} from '../../native-domain-app/combined/catalog-demo-environment.js';
import {runCatalogReasoning} from '../../native-domain-app/combined/catalog-reasoning.js';
import {decisionFactsDigest,resolveStructuredDecision} from '../../native-domain-app/combined/decision-context.js';
import type {StructuredDecisionContext} from '../../native-domain-app/combined/decision-context.js';
import {runWorkshopDecision} from './workshop-decision.js';
import {baseline,downtime,validateSchedule} from '../../qualification/workshop/plan.js';
import type {Task,Policy} from '../../qualification/workshop/plan.js';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';

const context=(request:Pick<TypedDecisionRequest,'decisionId'|'factsRef'|'context'|'candidates'>,candidate:string,id:string):StructuredDecisionContext=>({
 offer:{id,revision:'1',decisionId:request.decisionId,factsRef:request.factsRef,factsDigest:decisionFactsDigest(request),candidates:[candidate],state:'active'},
 reply:{offerId:id,revision:'1',action:'accept'},current:()=>true
});
let modelCalls=0;
const model=new TypedDecisionElement({id:'author-fixture-only',revision:'1',limits:{requestBytes:8192,responseBytes:1024,timeoutMs:1000},async infer(){modelCalls++;return {kind:'abstain'};}});
const tasks:readonly Task[]=[
{id:'a-inspect',order:'a',stage:'inspection',machine:'inspection',duration:2,after:[]},
{id:'a-repair',order:'a',stage:'repair',machine:'repair',duration:3,after:['a-inspect']},
{id:'a-qc',order:'a',stage:'qc',machine:'qc',duration:1,after:['a-repair']},
{id:'b-inspect',order:'b',stage:'inspection',machine:'inspection',duration:1,after:[]},
{id:'b-repair',order:'b',stage:'repair',machine:'repair',duration:2,after:['b-inspect']},
{id:'b-qc',order:'b',stage:'qc',machine:'qc',duration:2,after:['b-repair']}
];
const facts={tasks,current:downtime,scenarios:[baseline]},before=JSON.stringify(facts);
const workReq={decisionId:'workshop.schedule-goal',factsRef:downtime.revision,context:{currentPolicy:{revision:downtime.revision,horizon:downtime.horizon,closed:downtime.closed},scenarioOptions:[{revision:baseline.revision,horizon:baseline.horizon,closed:baseline.closed}]},candidates:[{id:'current',definition:'Plan using the currently authorized workshop calendar.'},{id:'what-if',definition:'Compare or plan using a hypothetical calendar, selected by the user.'}]};
let solverCalls=0,confirmations=0,workStructured=0,catStructured=0;
const solver={solve:async(t:readonly Task[],p:Policy)=>{solverCalls++;return solveResourceSchedule({tasks:t,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000});}};
const options={assetRef:'fixture-only',current:()=>true,decision:model,observe:(o:{source?:'structured-user'})=>{if(o.source==='structured-user')workStructured++;},confirm:async(s:'current'|'what-if')=>{confirmations++;return s==='current'?{goal:s}:{goal:s,scenario:baseline.revision};}};
const current=context(workReq,'current','work-a'),hypo=context(workReq,'what-if','work-b');
const req:TypedDecisionRequest={...workReq,revision:'1',goal:'planning',planRef:'workshop-goal',assetRefs:['fixture-only']};
const multiple={...current,offer:{...current.offer,candidates:['current','what-if']}};
assert.equal(resolveStructuredDecision(req,multiple).status,'ASK');
assert.deepEqual(resolveStructuredDecision(req,{...multiple,reply:{...multiple.reply,action:'select',candidateId:'what-if'}}),{status:'COMPLETE',value:{kind:'choice',candidateId:'what-if'}});
assert.deepEqual(resolveStructuredDecision(req,{...multiple,reply:{...multiple.reply,action:'no-fit'}}),{status:'COMPLETE',value:{kind:'abstain'}});
assert.equal(resolveStructuredDecision(req,{...current,current:()=>false}).status,'ASK');
assert.equal(resolveStructuredDecision({...req,factsRef:'another-calendar'},current).status,'ASK');
assert.equal((await runWorkshopDecision({goal:'current'},facts,solver,{...options,structuredGoal:current})).status,'REJECT');
const a=await runWorkshopDecision('Yes.',facts,solver,{...options,structuredGoal:current});
const b=await runWorkshopDecision('Yes.',facts,solver,{...options,structuredGoal:hypo});
assert.equal(a.status,'COMPLETE');assert.equal(b.status,'COMPLETE');
if(a.status!=='COMPLETE'||b.status!=='COMPLETE')throw Error('WORKSHOP');
assert.equal(a.value.makespan,10);assert.equal(b.value.makespan,7);
assert.ok(validateSchedule(tasks,downtime,a.value.starts,a.value.makespan));assert.ok(validateSchedule(tasks,baseline,b.value.starts,b.value.makespan));
assert.equal((await runWorkshopDecision('Yes.',facts,solver,{...options,structuredGoal:{...current,offer:{...current.offer,state:'withdrawn'}}})).status,'ASK');
assert.equal((await runWorkshopDecision('Yes.',facts,solver,{...options,structuredGoal:{...current,reply:{...current.reply,revision:'2'}}})).status,'ASK');
assert.equal((await runWorkshopDecision('Yes.',facts,solver,{...options,structuredGoal:current,confirm:async()=>undefined})).status,'ASK');
assert.equal(solverCalls,2);assert.equal(confirmations,2);assert.equal(modelCalls,0);assert.equal(JSON.stringify(facts),before);
assert.equal((await runWorkshopDecision('What should I do?',facts,solver,options)).status,'ASK');assert.equal(modelCalls,1);

const env=await openCatalogDemo();
try{
 const input={isbn:demoIsbn,revision:demoRevision,quantity:2,budgetCents:5000};
 const catReq={decisionId:'catalog.preview-intent',factsRef:'request@2',context:{request:{...input,quantity:4}},candidates:[{id:'preview',definition:'User wants to see the current price or total cost without placing an order.'},{id:'not-preview',definition:'User requests another action, or does not ask for the price preview.'}]};
 const catContext=context(catReq,'preview','catalog-a');
 const interaction=()=>new InteractionElement({onPrompt:(p,actual)=>{setImmediate(()=>actual.submit({intentId:p.intentId,revision:p.revision,decisionKey:p.decisionKey,action:'submit',values:{quantity:4}}));}});
 const run=(structuredPreview?:StructuredDecisionContext)=>runCatalogReasoning(env.catalog,input,{interaction:interaction(),current:()=>true,previewIntent:'Yes.',typedDecision:model,observeDecision:o=>{if(o.source==='structured-user')catStructured++;},...(structuredPreview?{structuredPreview}:{})});
 const x=await run(catContext);assert.equal(x.status,'COMPLETE');if(x.status!=='COMPLETE')throw Error('CATALOG');assert.equal(x.value.final.totalCents,4800);
 assert.equal((await run({...catContext,offer:{...catContext.offer,factsDigest:'0'.repeat(64)}})).status,'ASK');
 assert.equal((await run({...catContext,reply:{...catContext.reply,action:'no-fit'}})).status,'ASK');
 assert.equal((await run()).status,'ASK');
 assert.equal(modelCalls,2);assert.equal(workStructured,5);assert.equal(catStructured,3);
 assert.equal(env.owner.inspect('shop-a','book-a').effects,0);
 console.log(JSON.stringify({status:'STRUCTURED_CONTEXT_BUSINESS_MECHANISM_PASS',catalogTotalCents:x.value.final.totalCents,workshopMakespans:[a.value.makespan,b.value.makespan],actualSolverCalls:solverCalls,confirmations,modelFixtureCalls:modelCalls,structuredModelCalls:0,structuredObservations:workStructured+catStructured,wrongEffects:0,modelQuality:'NOT_QUALIFIED'}));
}finally{await env.close();}
