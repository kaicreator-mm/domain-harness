import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import * as M from '../../../../../../packages/ext-model/dist/index.js';
import {scenario} from './generator.mjs';

const hash=b=>createHash('sha256').update(b).digest('hex'),H=M.adaptiveInputDigest;
const ok=value=>({status:'COMPLETE',value});
const reject=code=>({status:'REJECT',reason:{code,message:code}});
const pool=new URL('../../pool/',import.meta.url);
const raw=readFileSync(new URL('manifest.json',pool)),inventory=JSON.parse(raw);
assert.equal(hash(raw),'e675eb8bd0dbda480bb6828b530402f83757a36f9bfd1824e7a115e08013c72a');
const packed=Buffer.from(inventory.bundle.parts.map(p=>{const s=readFileSync(new URL(p.name,pool),'ascii').trim();assert.equal(hash(s),p.sha256);return s;}).join(''),'base64');
assert.equal(hash(packed),inventory.bundle.compressedSha256);
const bytes=gunzipSync(packed,{maxOutputLength:2*1024*1024});assert.equal(hash(bytes),inventory.bundle.rawSha256);
const weights=JSON.parse(bytes);
assert.equal(hash(readFileSync(new URL('generator.mjs',import.meta.url))),'ec0932f9e8cae0b495d4ade90b9c3636339e66f8ae82b5b89cefd89fa3a07741');
const implementationSha256=hash(readFileSync(new URL('verify.mjs',import.meta.url)));
const scopeRows=[
 ['tabular-risk','linear-85c65632aedfc80b','mlp-fee44836f654c4c7'],
 ['temporal-risk','gru-0b57bd9567a12410','tcn-e823964f06ddc3fb']
];
const frozen=JSON.parse(readFileSync(new URL('freeze.json',import.meta.url)));
assert.deepEqual(frozen.scopeRows,scopeRows);
const budget={calls:16,steps:20,workUnits:2000000,wallMs:5000};
const limits={requestBytes:32768,responseBytes:32768,timeoutMs:1000,artifactBytes:1048576,runtimeBytes:1048576,workUnits:524288};
const res={calls:2,steps:2,workUnits:524801,wallMs:1000},dres={calls:1,steps:1,workUnits:64,wallMs:10};
const roleWorkUnits=256;
assert.equal(res.workUnits,limits.workUnits+Math.ceil((limits.requestBytes+limits.responseBytes)/256)+1+roleWorkUnits);
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const prob=p=>typeof p==='number'&&Number.isFinite(p)&&p>=0&&p<=1;
const action=(p,legal)=>[...legal].sort((a,b)=>(a==='MONITOR'?8*p:a==='INSPECT'?2:3)-(b==='MONITOR'?8*p:b==='INSPECT'?2:3)||(a<b?-1:a>b?1:0))[0];
function legal(v){return v.state.unsafe?(v.state.inspectAvailable?['INSPECT']:['ASK']):['MONITOR',...(v.state.inspectAvailable?['INSPECT']:[]),'ASK'];}
function dm0(v){
 const s=v.state;let z;
 if(v.scope==='tabular-risk')z=-2.4+1.8*s.temperature+1.3*s.vibration+3*s.temperature*s.load-1.4*s.age*s.vibration;
 else{const h=s.history,l=h.at(-1);z=-2+2*l.signal+2.8*h.reduce((a,b)=>a+b.signal,0)/h.length+2.2*h.slice(0,-1).filter(x=>x.signal>.65).length/(h.length-1)+1.3*l.load;}
 return action(1/(1+Math.exp(-z)),legal(v));
}
function rows(scope,split,start,count){return Array.from({length:count},(_,i)=>Array.from({length:5},(_,j)=>scenario(scope,split,start+i,j))).flat();}
function model(id){
 const row=inventory.entries.find(x=>x.identity.id===id),i=row.identity,artifact=Buffer.from(weights[i.artifactSha256]);
 assert.equal(hash(artifact),i.artifactSha256);
 const factory={linear:M.createLinearModelElement,mlp:M.createMLPModelElement,gru:M.createGRUModelElement,tcn:M.createTCNModelElement}[i.architecture];
 const rt=['linear','mlp'].includes(i.architecture)?M.tabularRuntimeSha256:M.temporalRuntimeSha256;
 assert.equal(rt(),i.runtimeSha256);
 return factory({identity:i,limits,artifact,...(row.featureWidth?{featureWidth:row.featureWidth}:{})});
}
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
function metric(rows,runs){const regret=rows.map((row,i)=>{const a=runs[i].outcome.value;assert.equal(runs[i].outcome.status,'COMPLETE',JSON.stringify(runs[i]));assert(row.visible.legal.includes(a));return row.reference.expectedLoss[a]-Math.min(...Object.values(row.reference.expectedLoss));});return {value:mean(regret),optimal:regret.filter(x=>Math.abs(x)<1e-9).length,total:rows.length,covered:rows.length,measuredWallMs:mean(runs.map(x=>x.trace.wallMs)),measuredWorkUnits:Math.ceil(mean(runs.map(x=>x.trace.declaredWorkUnits))),modelCalls:runs.reduce((a,x)=>a+x.trace.modelCalls,0),nativeCalls:runs.reduce((a,x)=>a+x.trace.nativeCalls,0)};}
async function run(p,m,plan,task,host,settings={}){
 let report;
 const session=new StandardWorkflowSession({maxCalls:settings.maxCalls??32,maxSteps:40,maxDepth:1},{current:()=>true,knowledge,limits:{maxWork:settings.maxWork??4000000,maxEvents:150,maxActiveScopes:4,maxActiveMs:10000,maxSettlementMs:1000,maxNoProgress:16},executionFlow:{maxRecords:120}});
 const result=await session.run(async root=>{report=await M.executeAdaptivePlan(root,p,m,plan,task,host);return report.outcome;},{goal:'adaptive actual native risk task',requiredKnowledge:[],terminalReads:0,validate:a=>(settings.verify?settings.verify(a):legal(task).includes(a))?ok(undefined):reject('ILLEGAL')});
 assert(report,'report absent '+JSON.stringify(result));assert.equal(result.status,report.outcome.status);
 return {...report,outcome:result,records:session.executionFlow().records.filter(x=>x.kind==='decision').length};
}
const summary=[];
for(const [scope,aid,bid] of scopeRows){
 const cal=rows(scope,'cal',410,4),dev=rows(scope,'dev',510,4);
 assert.equal(H(cal),frozen.data[scope].cal);assert.equal(H(dev),frozen.data[scope].dev);
 const models=[model(aid),model(bid)],domain=models[0].identity.scope;
 const project=v=>scope==='tabular-risk'?[v.state.temperature,v.state.vibration,v.state.load,v.state.age]:{history:v.state.history,length:v.state.history.length};
 const ps=[
  {id:'direct',inputSchemas:['task'],outputSchema:'task'},
  {id:'features',inputSchemas:['task'],outputSchema:'features'},
  {id:'combine',inputSchemas:['task','risk','risk'],outputSchema:'combined'}
 ].map(x=>({...x,revisionSha256:H({scope,id:x.id,implementationSha256}),workUnits:64,wallMs:5}));
 const aBase={metric:'full-population downstream decision regret',direction:'min',threshold:8,minCoverage:1,populationSha256:H(cal.map(x=>x.visible.id)),calibrationSplitSha256:H(cal),populationCount:cal.length,aggregation:'full-population'};
 const p=M.pinAdaptiveProfile({domain,revision:'ac01-v1',inputSchema:'task',outputSchema:'action',finalRole:'policy',finalAssessment:'policy',authorityRef:H(scope+'authority'),guardRef:H(scope+'guard'),allowedModelScopes:[domain],projections:ps,assessments:[{...aBase,id:'risk',role:'state-estimation',outputSchema:'risk'},{...aBase,id:'policy',role:'policy',outputSchema:'action'}],recipeRefs:[],budget,guardWorkUnits:64,guardWallMs:5});
 const descriptors=[];
 for(const [i,m] of models.entries()){
  for(const role of ['state-estimation','policy']){
   const estimate=role==='state-estimation';
   descriptors.push({id:(estimate?'estimate':'direct')+i,kind:'dm1',profileRef:p.ref,role,inputSchema:estimate?'features':'task',outputSchema:estimate?'risk':'action',assessmentId:estimate?'risk':'policy',projectionId:estimate?'features':'direct',eligibility:'exploratory',calibration:null,reservation:res,identity:m.identity,limits,roleWorkUnits});
  }
 }
 descriptors.push({id:'combine',kind:'dm0',profileRef:p.ref,role:'policy',inputSchema:'combined',outputSchema:'action',assessmentId:'policy',projectionId:'combine',eligibility:'exploratory',calibration:null,reservation:dres,implementationSha256:H({scope,implementationSha256,policy:'mean-risk'})});
 descriptors.push({id:'dm0',kind:'dm0',profileRef:p.ref,role:'policy',inputSchema:'task',outputSchema:'action',assessmentId:'policy',projectionId:'direct',eligibility:'exploratory',calibration:null,reservation:dres,implementationSha256:H({scope,implementationSha256,policy:'mechanism-dm0'})});
 const m0=M.pinAdaptiveManifest(p,descriptors);
 function routes(m){
  const ref=id=>m.value.candidates.find(c=>c.value.id===id).ref;
  const step=(id,candidate,projectionId,sources)=>({id,candidateRef:ref(candidate),projectionId,sources});
  return {direct0:[step('direct','direct0','direct',['$task'])],direct1:[step('direct','direct1','direct',['$task'])],dm0:[step('direct','dm0','direct',['$task'])],compose:[step('estimate0','estimate0','features',['$task']),step('estimate1','estimate1','features',['$task']),step('combine','combine','combine',['$task','estimate0','estimate1'])]};
 }
 function host(m,opt={}){
  return {current:()=>!opt.stale,authorize:(profile,manifest,plan)=>!opt.denied&&H(profile)===p.ref&&H(manifest)===m.ref&&plan.authorityRef===p.value.authorityRef&&plan.guardRef===p.value.guardRef,
   available:c=>!opt.unavailable?.includes(c.id),
   guard:(v,a)=>!opt.reject&&legal(v).includes(a)&&JSON.stringify(v.legal)===JSON.stringify(legal(v)),
   projections:ps.map(x=>({id:x.id,revisionSha256:opt.badProjection&&x.id==='features'?H('wrong'):x.revisionSha256,project:values=>x.id==='direct'?values[0]:x.id==='features'?project(values[0]):{task:values[0],a:values[1],b:values[2]}})),
   bindings:m.value.candidates.map(({ref,value:c})=>({candidateRef:ref,validateInput:x=>x!==null&&typeof x==='object',validateOutput:x=>c.outputSchema==='risk'?prob(x):['MONITOR','INSPECT','ASK'].includes(x),
    run:async(root,request)=>{
     if(c.kind==='dm0')return ok(c.id==='dm0'?dm0(request.input):action((request.input.a+request.input.b)/2,legal(request.input.task)));
     const i=Number(c.id.at(-1)),mod=models[i],estimate=c.role==='state-estimation';
     assert.equal(H(c.identity),H(mod.identity));assert.equal(H(c.limits),H(mod.limits));
     const task=estimate?null:request.input;
     const role=estimate?M.createStateEstimationRole(mod,{workUnits:roleWorkUnits,interpret:x=>x,verify:prob}):M.createPolicyRole(mod,{workUnits:roleWorkUnits,interpret:x=>action(x,legal(task)),verify:x=>legal(task).includes(x)});
     const r=await role.run(root,{identity:mod.identity,factsRef:request.factsRef,planRef:request.planRef,input:estimate?request.input:project(task)},request.current);
     return r.status==='COMPLETE'?ok(r.value.value):r;
    }}))
  };
 }
 function plan(m,task,steps,fallback=null,mode='scoped',cap=budget){
  return M.pinAdaptivePlan(p,m,{profileRef:p.ref,manifestRef:m.ref,inputDigest:H(task),factsRef:H({id:task.id,state:task.state,legal:task.legal}),authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode,budget:cap,steps,fallback});
 }
 const calibration={};
 for(const [name,steps] of Object.entries(routes(m0))){
  const results=[];for(const {visible:v} of cal)results.push(await run(p,m0,plan(m0,v,steps,null,'exploratory'),v,host(m0)));
  calibration[name]=metric(cal,results);
 }
 // Estimator evidence measures downstream regret through the fixed one-estimator policy, not a calibrated probability claim.
 const evidence=(name,id)=>{const x=calibration[name];return {evidenceRef:H({scope,name,id,metric:aBase.metric,calibration:x}),populationSha256:aBase.populationSha256,splitSha256:aBase.calibrationSplitSha256,assessmentId:id,total:x.total,covered:x.covered,value:x.value,measuredWallMs:x.measuredWallMs,measuredWorkUnits:x.measuredWorkUnits};};
 const m=M.pinAdaptiveManifest(p,descriptors.map(d=>({...d,eligibility:'calibrated',calibration:evidence(d.id.startsWith('estimate')?'direct'+d.id.at(-1):d.id==='combine'?'compose':d.id,d.assessmentId)})));
 const rr=routes(m),fb={when:['abstain','unavailable'],steps:rr.dm0.map(x=>({...x,id:'fallback'}))};
 const offer={id:'compose',steps:rr.compose,fallback:null,routeRef:M.adaptiveRouteRef(p.ref,m.ref,rr.compose,null),calibration:evidence('compose','policy')};
 const offers=[offer];
 const refs=m.value.candidates.map(x=>x.ref),subset=m.value.candidates.filter(x=>['estimate0','estimate1','combine'].includes(x.value.id)).map(x=>x.ref);
 const results={selected:[],modelSelected:[],composition:[],direct0:[],direct1:[],dm0:[]},choices={},modelChoices={};
 for(const {visible:v} of dev){
  const request={inputDigest:H(v),factsRef:H({id:v.id,state:v.state,legal:v.legal}),budget,availableCandidateRefs:refs,offers};
  const selected=M.selectAdaptivePlan(p,m,request);assert.equal(selected.status,'selected');choices[selected.selectedRoute]=(choices[selected.selectedRoute]??0)+1;
  results.selected.push(await run(p,m,selected.plan,v,host(m)));
  const learned=M.selectAdaptivePlan(p,m,{...request,availableCandidateRefs:m.value.candidates.filter(x=>x.value.id!=='dm0').map(x=>x.ref)});
  assert.equal(learned.status,'selected');assert(learned.selectedRoute.startsWith('direct:direct'));modelChoices[learned.selectedRoute]=(modelChoices[learned.selectedRoute]??0)+1;
  results.modelSelected.push(await run(p,m,learned.plan,v,host(m,{unavailable:['dm0']})));
  const comp=M.selectAdaptivePlan(p,m,{...request,availableCandidateRefs:subset});assert.equal(comp.selectedRoute,'compose');
  results.composition.push(await run(p,m,comp.plan,v,host(m)));
  for(const name of ['direct0','direct1','dm0'])results[name].push(await run(p,m,plan(m,v,rr[name]),v,host(m)));
 }
 const v=dev[0].visible,pl=plan(m,v,rr.compose,fb);
 const fallback=await run(p,m,pl,v,host(m,{unavailable:['estimate0']}));
 assert.equal(fallback.outcome.status,'COMPLETE');assert.equal(fallback.trace.fallbackReason,'unavailable');assert.equal(fallback.trace.modelCalls,0);assert.equal(fallback.trace.deterministicCalls,1);assert.equal(fallback.outcome.value,dm0(v));
 const secondFallback=await run(p,m,pl,v,host(m,{unavailable:['estimate1']}));
 assert.equal(secondFallback.outcome.status,'COMPLETE');assert.equal(secondFallback.trace.fallbackReason,'unavailable');assert.equal(secondFallback.trace.modelCalls,1);assert.deepEqual(secondFallback.trace.primarySteps,['estimate0']);assert.equal(secondFallback.outcome.value,dm0(v));
 const negative={};
 for(const [name,opt,expected] of [['denied',{denied:true},'REJECT'],['stale',{stale:true},'UNKNOWN'],['guard',{reject:true},'REJECT'],['projection',{badProjection:true},'REJECT']]){
  const r=await run(p,m,pl,v,host(m,opt));assert.equal(r.outcome.status,expected);assert.equal(r.trace.fallbackReason,null);
  if(name!=='guard')assert.equal(r.trace.modelCalls,0);negative[name]={status:r.outcome.status,code:r.outcome.reason.code,modelCalls:r.trace.modelCalls};
 }
 const exhausted=await run(p,m,pl,v,host(m),{maxCalls:2});assert.equal(exhausted.outcome.status,'FAILED');assert.equal(exhausted.trace.modelCalls,0);assert.equal(exhausted.trace.fallbackReason,null);negative.nativeBudget=exhausted.outcome.reason.code;
 const work=await run(p,m,pl,v,host(m),{maxWork:1000000});assert.equal(work.outcome.status,'FAILED');assert.equal(work.trace.fallbackReason,null);negative.nativeWork=work.outcome.reason.code;
 const tamper=await run(p,m,{...pl,ref:H('wrong-plan')},v,host(m));assert.equal(tamper.outcome.status,'REJECT');assert.equal(tamper.trace.modelCalls,0);negative.pin=tamper.outcome.reason.code;
 const noRoute=M.selectAdaptivePlan(p,m,{inputDigest:H(v),factsRef:pl.value.factsRef,budget,availableCandidateRefs:[],offers});assert.equal(noRoute.status,'abstain');
 const wrongOffer=M.selectAdaptivePlan(p,m,{inputDigest:H(v),factsRef:pl.value.factsRef,budget,availableCandidateRefs:subset,offers:[{...offer,calibration:{...offer.calibration,populationSha256:H('bad')}}]});assert.equal(wrongOffer.status,'abstain');
 assert(results.composition.every(r=>r.trace.modelCalls===2&&r.trace.deterministicCalls===1&&r.records>=10));
 assert(results.selected.every(r=>r.records>=3&&r.trace.modelCalls===0));
 assert(results.modelSelected.every(r=>r.trace.modelCalls===1));
 summary.push({scope,modelIdentities:models.map(m=>m.identity),calibration,development:Object.fromEntries(Object.entries(results).map(([k,r])=>[k,metric(dev,r)])),choices,modelChoices,fallback:{action:fallback.outcome.value,trace:fallback.trace},secondFallback:{action:secondFallback.outcome.value,trace:secondFallback.trace},negative,qualification:false});
}

const cartRow=inventory.entries.find(x=>x.identity.id==='tree-3995cb9381caa356'),cart=M.createCartPolicyModelElement({identity:cartRow.identity,artifact:Buffer.from(weights[cartRow.identity.artifactSha256]),limits,featureWidth:3});
const cartTask={features:[0,0,0],offered:['read-b']},cartScope=cart.identity.scope,cartProjection={id:'direct',revisionSha256:H({implementationSha256,scope:cartScope,projection:'cart-direct'}),inputSchemas:['cart-input'],outputSchema:'cart-input',workUnits:64,wallMs:5};
const cp=M.pinAdaptiveProfile({domain:cartScope,revision:'ac01-abstain-v1',inputSchema:'cart-input',outputSchema:'cart-action',finalRole:'policy',finalAssessment:'policy',authorityRef:H(cartScope+'authority'),guardRef:H(cartScope+'guard'),allowedModelScopes:[cartScope],projections:[cartProjection],assessments:[{id:'policy',role:'policy',outputSchema:'cart-action',metric:'technical legal candidate',direction:'max',threshold:1,minCoverage:1,populationSha256:H([cartTask]),calibrationSplitSha256:H([cartTask]),populationCount:1,aggregation:'full-population'}],recipeRefs:[],budget,guardWorkUnits:64,guardWallMs:5});
const cc={profileRef:cp.ref,role:'policy',inputSchema:'cart-input',outputSchema:'cart-action',assessmentId:'policy',projectionId:'direct',eligibility:'exploratory',calibration:null};
const cm=M.pinAdaptiveManifest(cp,[{...cc,id:'cart',kind:'dm1',identity:cart.identity,limits,roleWorkUnits,reservation:res},{...cc,id:'dm0',kind:'dm0',implementationSha256:H({implementationSha256,scope:cartScope,policy:'only-legal-offer'}),reservation:dres}]);
const cr=id=>cm.value.candidates.find(x=>x.value.id===id).ref;
const cplan=M.pinAdaptivePlan(cp,cm,{profileRef:cp.ref,manifestRef:cm.ref,inputDigest:H(cartTask),factsRef:H(cartTask),authorityRef:cp.value.authorityRef,guardRef:cp.value.guardRef,mode:'exploratory',budget,steps:[{id:'cart',candidateRef:cr('cart'),projectionId:'direct',sources:['$task']}],fallback:{when:['abstain'],steps:[{id:'legal-only',candidateRef:cr('dm0'),projectionId:'direct',sources:['$task']}]}});
const chost={current:()=>true,authorize:(p,m,v)=>H(p)===cp.ref&&H(m)===cm.ref&&v.authorityRef===cp.value.authorityRef,available:()=>true,guard:(task,a)=>task.offered.includes(a),projections:[{id:'direct',revisionSha256:cartProjection.revisionSha256,project:x=>x[0]}],bindings:cm.value.candidates.map(({ref,value:c})=>({candidateRef:ref,validateInput:x=>x&&Array.isArray(x.features)&&Array.isArray(x.offered),validateOutput:x=>cartTask.offered.includes(x),run:async(root,request)=>{
 if(c.kind==='dm0')return ok(request.input.offered[0]);
 assert.equal(H(c.identity),H(cart.identity));const r=await M.createPolicyRole(cart,{workUnits:roleWorkUnits,interpret:x=>x,verify:x=>request.input.offered.includes(x)}).run(root,{identity:cart.identity,factsRef:request.factsRef,planRef:request.planRef,input:request.input},request.current);
 return r.status==='COMPLETE'?ok(r.value.value):r;
}}))};
const cartRun=await run(cp,cm,cplan,cartTask,chost,{verify:a=>cartTask.offered.includes(a)});
assert.equal(cartRun.outcome.status,'COMPLETE');assert.equal(cartRun.outcome.value,'read-b');assert.equal(cartRun.trace.fallbackReason,'abstain');assert.equal(cartRun.trace.modelCalls,1);assert.equal(cartRun.trace.deterministicCalls,1);assert.deepEqual(cartRun.trace.primarySteps,['cart']);assert.deepEqual(cartRun.trace.fallbackSteps,['legal-only']);
console.log(JSON.stringify({status:'AC01_ACTUAL_ADAPTIVE_COMPOSITION_PASS',scopes:summary,cartAbstain:{identity:cart.identity,input:cartTask,action:cartRun.outcome.value,trace:cartRun.trace,qualification:false},limitations:['Same-author public synthetic calibration and technical development groups; no independent or future qualification.','DM0 uses published simulator mechanism, not reference labels at inference. No universal composition gain claim.','Timing diagnostic; declared work reservation not measured compute. Trusted host binding and native root guards remain mandatory.']}));
