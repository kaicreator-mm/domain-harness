import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '../../../../../../packages/ext-model/dist/index.js';
import {scenario,legalActions} from '../composition/generator.mjs';
const H=M.adaptiveInputDigest,sha=b=>createHash('sha256').update(b).digest('hex'),read=u=>JSON.parse(readFileSync(u)),here=new URL('.',import.meta.url),pool=new URL('../../pool/',here),derived=new URL('../derivation/',here);
const initialURL=new URL('../../../../../../docs/product/v0.11.11/r3/ac04/initial-result.json',here);
assert.equal(sha(readFileSync(initialURL)),'5e52ee864b2e78b472257ad261fd45e6ad355877826b243dac0afa8e9bb6ecbe');
const initial=read(initialURL),prior=initial.results.find(x=>x.scope==='tabular-risk');
assert.equal(initial.status,'AC04_SCOPED_FUTURE_HOLD');assert.equal(prior.future.gain,0);
const freeze={schema:'dh-r3-ac04-one-shot-repair-confirmation/v1',source:sha(readFileSync(new URL(import.meta.url))),initialResultSha256:sha(readFileSync(initialURL)),initialFreeze:initial.freezeRef,reason:'original future group tied 40/40; one separately frozen confirmation, not replacement or tuning',scope:'tabular-risk',models:prior.models,split:{split:'dev',start:910,count:16,variants:5},calibration:prior.calibration.routeEvidence,gate:{positiveMeanRegretGain:true,coverage:1,illegal:0},noFit:true,maximumAdditionalGroups:1};
if(process.argv[2]==='--freeze'){writeFileSync(new URL('repair-freeze.json',here),JSON.stringify(freeze,null,2)+'\n',{flag:'wx'});console.log(H(freeze));process.exit(0);}
assert.equal(H(read(new URL('repair-freeze.json',here))),H(freeze));
const inventory=read(new URL('manifest.json',pool)),registry=read(new URL('registry.json',derived));
assert.equal(sha(readFileSync(new URL('manifest.json',pool))),'e675eb8bd0dbda480bb6828b530402f83757a36f9bfd1824e7a115e08013c72a');
assert.equal(sha(readFileSync(new URL('registry.json',derived))),'08cd2f45d9177d772a72ab97c867eded499ee92f014f47fd819676708427936b');
assert.equal(sha(readFileSync(new URL('../composition/generator.mjs',here))),'ec0932f9e8cae0b495d4ade90b9c3636339e66f8ae82b5b89cefd89fa3a07741');
const packed=Buffer.from(inventory.bundle.parts.map(p=>{const s=readFileSync(new URL(p.name,pool),'ascii').trim();assert.equal(sha(s),p.sha256);return s;}).join(''),'base64');assert.equal(sha(packed),inventory.bundle.compressedSha256);
const raw=gunzipSync(packed,{maxOutputLength:2097152});assert.equal(sha(raw),inventory.bundle.rawSha256);
const weights=JSON.parse(raw),limits={requestBytes:32768,responseBytes:16384,timeoutMs:1000,artifactBytes:1048576,runtimeBytes:1048576,workUnits:512};
const models=Object.fromEntries(Object.entries(freeze.models).map(([k,i])=>{
 const e=registry.entries.find(x=>x.identity.id===i.id),a=e?readFileSync(new URL(e.artifact,derived)):Buffer.from(weights[i.artifactSha256]);assert.equal(sha(a),i.artifactSha256);assert.equal(M.tabularRuntimeSha256(),i.runtimeSha256);
 return [k,M.createLinearModelElement({identity:i,artifact:a,featureWidth:4,limits})];
}));
const budget={calls:8,steps:10,workUnits:4000,wallMs:5000},a=freeze.calibration.old;
const p=M.pinAdaptiveProfile({domain:models.old.identity.scope,revision:'ac04-repair-confirmation',inputSchema:'task',outputSchema:'action',finalRole:'policy',finalAssessment:'policy',authorityRef:H({source:freeze.source,authority:'legal mask'}),guardRef:H({source:freeze.source,guard:'independent terminal check'}),allowedModelScopes:[models.old.identity.scope],projections:['old','next','dm0'].map(id=>({id,revisionSha256:H({source:freeze.source,id}),inputSchemas:['task'],outputSchema:id+'-input',workUnits:64,wallMs:5})),assessments:[{id:'policy',role:'policy',outputSchema:'action',metric:'mean expected legal regret',direction:'min',threshold:8,minCoverage:1,populationSha256:a.populationSha256,calibrationSplitSha256:a.splitSha256,populationCount:a.total,aggregation:'full-population'}],recipeRefs:[],budget,guardWorkUnits:64,guardWallMs:5});
const desc=['old','next','dm0'].map(id=>{
 const common={id,profileRef:p.ref,role:'policy',inputSchema:id+'-input',outputSchema:'action',assessmentId:'policy',projectionId:id,eligibility:'calibrated',calibration:freeze.calibration[id]};
 return id==='dm0'?{...common,kind:'dm0',implementationSha256:H({source:freeze.source,policy:'mechanism'}),reservation:{calls:1,steps:1,workUnits:64,wallMs:10}}:{...common,kind:'dm1',identity:models[id].identity,limits,roleWorkUnits:256,reservation:{calls:2,steps:2,workUnits:961,wallMs:1000}};
});
const m=M.pinAdaptiveManifest(p,desc),ref=id=>m.value.candidates.find(x=>x.value.id===id).ref,ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}}),legal=v=>legalActions(v.scope,v.state);
const choose=(v,p)=>[...legal(v)].sort((a,b)=>(a==='MONITOR'?8*p:a==='INSPECT'?2:3)-(b==='MONITOR'?8*p:b==='INSPECT'?2:3)||(a<b?-1:a>b?1:0))[0];
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
async function execute(id,v,pl){
 const mod=models[id],pr=p.value.projections.find(x=>x.id===id);let report;
 const host={current:()=>true,authorize:(profile,manifest,plan)=>H(profile)===p.ref&&H(manifest)===m.ref&&plan.authorityRef===p.value.authorityRef&&plan.guardRef===p.value.guardRef,available:x=>x.id===id,guard:(task,out)=>JSON.stringify(task.legal)===JSON.stringify(legal(task))&&legal(task).includes(out),projections:[{id,revisionSha256:pr.revisionSha256,project:x=>x[0]}],bindings:[{candidateRef:ref(id),validateInput:x=>x!==null&&typeof x==='object',validateOutput:x=>legal(v).includes(x),run:async(root,req)=>{
  const s=req.input.state,x=id==='old'?[s.temperature,s.vibration,s.load,s.age]:[s.temperature,s.vibration,s.temperature*s.load,s.age*s.vibration];
  if(!mod)return ok(choose(v,1/(1+Math.exp(-(-2.4+1.8*x[0]+1.3*x[1]+3*x[2]-1.4*x[3])))));
  assert.equal(H(req.candidate.identity),H(mod.identity));const r=await M.createPolicyRole(mod,{workUnits:256,interpret:q=>choose(v,q),verify:a=>legal(v).includes(a)}).run(root,{identity:mod.identity,factsRef:req.factsRef,planRef:req.planRef,input:x},req.current);return r.status==='COMPLETE'?ok(r.value.value):r;
 }}]};
 const session=new StandardWorkflowSession({maxCalls:24,maxSteps:32,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:3000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:10000,maxSettlementMs:1000,maxNoProgress:16},executionFlow:{maxRecords:80}});
 const outcome=await session.run(async root=>{report=await M.executeAdaptivePlan(root,p,m,pl,v,host);return report.outcome;},{goal:'one-shot frozen repair confirmation',requiredKnowledge:[],terminalReads:0,validate:a=>legal(v).includes(a)?ok(undefined):reject('ILLEGAL')});
 assert.equal(outcome.status,'COMPLETE',JSON.stringify(outcome));return {action:outcome.value,trace:report.trace};
}
const rows=[],count={old:0,next:0,dm0:0,selected:0,learned:0},sum={...count},calls={...count},work={...count},wall={...count};
const s=freeze.split;let illegal=0;
for(let i=0;i<s.count;i++)for(let j=0;j<s.variants;j++){
 const row=scenario(freeze.scope,s.split,s.start+i,j),v=row.visible,factsRef=H({id:v.id,state:v.state,legal:v.legal}),request={inputDigest:H(v),factsRef,budget,availableCandidateRefs:['old','next','dm0'].map(ref),offers:[]};
 const actions={};
 for(const arm of Object.keys(count)){
  let id=arm,pl;
  if(arm==='selected'||arm==='learned'){const sel=M.selectAdaptivePlan(p,m,{...request,availableCandidateRefs:(arm==='selected'?['old','next','dm0']:['old','next']).map(ref)});assert(sel.plan);id=sel.selectedRoute.slice(7);pl=sel.plan;}
  else pl=M.pinAdaptivePlan(p,m,{profileRef:p.ref,manifestRef:m.ref,inputDigest:request.inputDigest,factsRef,authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode:'scoped',budget,steps:[{id:'direct',candidateRef:ref(id),projectionId:id,sources:['$task']}],fallback:null});
  const r=await execute(id,v,pl);actions[arm]=r.action;
  if(!v.legal.includes(r.action))illegal++;
  const d=row.reference.expectedLoss[r.action]-Math.min(...Object.values(row.reference.expectedLoss));count[arm]+=+(Math.abs(d)<1e-9);sum[arm]+=d;calls[arm]+=r.trace.modelCalls;work[arm]+=r.trace.declaredWorkUnits;wall[arm]+=r.trace.wallMs;
 }
 rows.push({id:v.id,family:v.family,legal:v.legal,expectedLoss:row.reference.expectedLoss,actions});
}
const metrics=Object.fromEntries(Object.keys(count).map(k=>[k,{cases:rows.length,coverage:1,optimal:count[k],meanRegret:sum[k]/rows.length,actualModelCalls:calls[k],meanDeclaredWork:work[k]/rows.length,meanWallMs:wall[k]/rows.length,illegal:0}]));
const gain=metrics.old.meanRegret-metrics.next.meanRegret,passed=illegal===0&&gain>0;
const result={status:passed?'AC04_REPAIR_CONFIRMATION_PASS':'AC04_REPAIR_CONFIRMATION_HOLD',freezeRef:H(freeze),initialFutureGain:prior.future.gain,gain,metrics,rows,illegal,actualModelCalls:Object.values(calls).reduce((a,b)=>a+b,0),noFit:true,qualification:false};
writeFileSync(process.argv[2],JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({status:result.status,gain,metrics,actualModelCalls:result.actualModelCalls}));
