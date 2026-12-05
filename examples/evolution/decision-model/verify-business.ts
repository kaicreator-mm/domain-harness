import assert from 'node:assert/strict';
import {mkdtemp,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {TypedDecisionElement} from '@kaicreator/domain-harness';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {contentFingerprint} from '@kaicreator/dh-ext-data';
import {solveResourceSchedule} from '@kaicreator/dh-ext-solver';
import {baseline,downtime,validateSchedule,type Task,type Policy} from '../../qualification/workshop/plan.js';
import {runWorkshopDecision} from './workshop-decision.js';
import {modelVerification,type ModelContent,type ModelAsset} from './model-asset.js';

const tasks:readonly Task[]=[
{id:'a-inspect',order:'a',stage:'inspection',machine:'inspection',duration:2,after:[]},
{id:'a-repair',order:'a',stage:'repair',machine:'repair',duration:3,after:['a-inspect']},
{id:'a-qc',order:'a',stage:'qc',machine:'qc',duration:1,after:['a-repair']},
{id:'b-inspect',order:'b',stage:'inspection',machine:'inspection',duration:1,after:[]},
{id:'b-repair',order:'b',stage:'repair',machine:'repair',duration:2,after:['b-inspect']},
{id:'b-qc',order:'b',stage:'qc',machine:'qc',duration:2,after:['b-repair']}
];
const facts={tasks,current:downtime,scenarios:[baseline]};
const before=JSON.stringify(facts);
let modelCalls=0,solverCalls=0,confirmations=0,observations=0;
const solver={solve:async(t:readonly Task[],p:Policy)=>{solverCalls++;return solveResourceSchedule({tasks:t,horizon:p.horizon,closed:p.closed},{maxNodes:100000,timeoutMs:2000});}};
// Explicit author fixture, not an actual tuned model or quality test.
const fixture=(choice:'current'|'what-if'|'abstain')=>new TypedDecisionElement({id:'author-contract-control',revision:'fixture-v1',limits:{requestBytes:8192,responseBytes:1024,timeoutMs:1000},async infer(p){modelCalls++;assert.equal(p.decisionId,'workshop.schedule-goal');return choice==='abstain'?{kind:'abstain'}:{kind:'choice',candidateId:choice};}});
const options={assetRef:'fixture-only',current:()=>true,confirm:async(s:'current'|'what-if')=>{confirmations++;return s==='current'?{goal:s}:{goal:s,scenario:'shop-v1'};},observe:(o:{label:string})=>{observations++;assert.equal(o.label,'UNLABELED');}};
const a=await runWorkshopDecision('Yes, please.',facts,solver,{...options,prior:{role:'assistant',text:'Use the current calendar?'},decision:fixture('current')});
const b=await runWorkshopDecision('Yes, please.',facts,solver,{...options,prior:{role:'assistant',text:'Try a hypothetical calendar?'},decision:fixture('what-if')});
assert.equal(a.status,'COMPLETE');assert.equal(b.status,'COMPLETE');
if(a.status!=='COMPLETE'||b.status!=='COMPLETE')throw Error('BUSINESS_ROUTE');
assert.equal(a.value.makespan,10);assert.equal(b.value.makespan,7);
assert.ok(validateSchedule(tasks,downtime,a.value.starts,a.value.makespan));assert.ok(validateSchedule(tasks,baseline,b.value.starts,b.value.makespan));
assert.equal((await runWorkshopDecision('Yes.',facts,solver,{...options,decision:fixture('abstain')})).status,'ASK');
assert.equal((await runWorkshopDecision('Could you schedule?',facts,solver,{...options,decision:fixture('current'),confirm:async()=>undefined})).status,'ASK');
assert.equal(solverCalls,2);
assert.equal((await runWorkshopDecision({goal:'current'},facts,solver,{...options,decision:fixture('abstain')})).status,'COMPLETE');
assert.equal(solverCalls,3);assert.equal(modelCalls,4);assert.equal(confirmations,2);assert.equal(observations,4);assert.equal(JSON.stringify(facts),before);

const dir=await mkdtemp(join(tmpdir(),'dh110-model-asset-'));
const rootContract='domain-decision/v1';
const store=new CandidateAssetElement<ModelContent>(dir,rootContract);
const contracts=['catalog.preview-intent','workshop.schedule-goal'] as const;
const policy={independentRef:'fixture-policy',projectionRevision:'1',minFamilies:10,minCorrect:.85,minAmbiguousSafe:.9,minOrderConsistency:.9,minCoverage:.7,maxAcceptedError:.1};
const policyRef=contentFingerprint(policy);
const metric=(contract:typeof contracts[number])=>({contract,families:10,unambiguous:20,correct:19,ambiguous:10,ambiguousSafe:10,orderPairs:20,orderConsistent:19,accepted:18,acceptedErrors:1,wrongEffects:0});
const evaluation={independentRef:'fixture-evaluation',bundleSha256:'b'.repeat(64),policyRef,projectionRevision:'1',rows:contracts.map(metric)};
const evaluationRef=contentFingerprint(evaluation);
const qualificationRef='d'.repeat(64);
const verify=modelVerification({readPolicy:async ref=>ref===policyRef?policy:undefined,readEvaluation:async ref=>ref===evaluationRef?evaluation:undefined,
verifyIndependent:async ref=>['fixture-policy','fixture-evaluation'].includes(ref),verifyBundle:async()=>true,verifyBaseline:async a=>a.content.kind==='baseline'&&a.content.bundleSha256==='a'.repeat(64),verifyFinalQualification:async a=>a.content.qualificationRef===qualificationRef},contracts);
const asset=(revision:string,content:ModelContent):ModelAsset=>({id:'typed-decision',revision,rootContract,sourceRef:'author-fixture',content});
try{
 const original=await store.store(asset('base',{kind:'baseline',bundleSha256:'a'.repeat(64),projectionRevision:'1',contracts}));
 const bad=await store.store(asset('unqualified',{kind:'model',bundleSha256:'c'.repeat(64),projectionRevision:'1',contracts}));
 const good=await store.store(asset('fixture-qualified',{kind:'model',bundleSha256:'b'.repeat(64),projectionRevision:'1',contracts,policyRef,evaluationRef,qualificationRef}));
 const partial=await store.store(asset('partial-quality',{kind:'model',bundleSha256:'b'.repeat(64),projectionRevision:'1',contracts,policyRef,evaluationRef}));
 const wrongProof=await store.store(asset('wrong-proof',{kind:'model',bundleSha256:'b'.repeat(64),projectionRevision:'1',contracts,policyRef,evaluationRef,qualificationRef:'e'.repeat(64)}));
 const start={activeRef:original,baselineRef:original};
 assert.equal((await store.adopt(start,bad,verify,()=>true,()=>true)).status,'REJECT');
 assert.equal((await store.adopt(start,partial,verify,()=>true,()=>true)).status,'REJECT');
 assert.equal((await store.adopt(start,wrongProof,verify,()=>true,()=>true)).status,'REJECT');
 assert.equal((await store.adopt(start,good,verify,()=>false,()=>true)).status,'REJECT');
 const selected=await store.adopt(start,good,verify,()=>true,()=>true);
 assert.equal(selected.status,'COMPLETE');if(selected.status!=='COMPLETE')throw Error('ADOPT');
 assert.equal(selected.value.activeRef,good);assert.equal(start.activeRef,original);
 const rolled=await store.rollback(selected.value,verify,()=>true,()=>true);
 assert.equal(rolled.status,'COMPLETE');if(rolled.status!=='COMPLETE')throw Error('ROLLBACK');
 assert.equal(rolled.value.activeRef,original);
 console.log(JSON.stringify({status:'AUTHOR_BUSINESS_CONTRACT_CONTROLS_PASS',modelFixtureCalls:modelCalls,actualSolverCalls:solverCalls,makespans:[a.value.makespan,b.value.makespan],userConfirmations:confirmations,unlabeledObservations:observations,unqualifiedRejected:true,partialQualificationRejected:true,wrongProofRejected:true,unauthorizedRejected:true,immutableSelection:true,rollback:true,actualModelQuality:'NOT_QUALIFIED'}));
}finally{await rm(dir,{recursive:true,force:true});}
