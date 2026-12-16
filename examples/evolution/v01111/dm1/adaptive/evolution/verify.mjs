import assert from 'node:assert/strict';
import {createHash} from 'node:crypto';
import {readFileSync,writeFileSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs';
import {join} from 'node:path';
import {tmpdir} from 'node:os';
import {gunzipSync} from 'node:zlib';
import {StandardWorkflowSession} from '@kaicreator/domain-harness';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import * as M from '../../../../../../packages/ext-model/dist/index.js';
import {EvolutionLifecycle} from '../../../shared/lifecycle.mjs';
import {scenario} from '../composition/generator.mjs';
import {fitCandidate} from '../derivation/derive.mjs';
import {FeedbackJournal,proposeEvolution} from './diagnose.mjs';

const H=M.adaptiveInputDigest,sha=x=>createHash('sha256').update(x).digest('hex'),ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const unwrap=r=>{assert.equal(r.status,'COMPLETE',JSON.stringify(r));return r.value;};
const read=url=>JSON.parse(readFileSync(url));
const evidenceURL=new URL('../../../../../../docs/product/v0.11.11/r3/ac02/acceptance.json',import.meta.url);
const registryURL=new URL('../derivation/registry.json',import.meta.url),freezeURL=new URL('../derivation/freeze.json',import.meta.url);
const sourcePins=[
 [evidenceURL,'a42dceb0c10878e4af06d05bdb7ef19edce05baed50c799dfacdaac6a860b06b'],
 [registryURL,'08cd2f45d9177d772a72ab97c867eded499ee92f014f47fd819676708427936b'],
 [freezeURL,'24330dca54ed835856310049bab0023b36eb39d5f4a63e4f0fe8f53435bd7a70'],
 [new URL('../../../shared/lifecycle.mjs',import.meta.url),'485fbc32408108e53d7e840352f8207476e12de70f1ed76f76f6492c9be0bb00'],
 [new URL('../derivation/derive.mjs',import.meta.url),'f56247de901f5b3dafbbeef7e6fa25e10176a8f88504a3b7762f4330dcb56d63'],
 [new URL('../composition/generator.mjs',import.meta.url),'ec0932f9e8cae0b495d4ade90b9c3636339e66f8ae82b5b89cefd89fa3a07741']
];
for(const [url,digest] of sourcePins)assert.equal(sha(readFileSync(url)),digest);
const source=read(evidenceURL),registry=read(registryURL),freeze=read(freezeURL),pool=new URL('../../pool/',import.meta.url);
const inventoryBytes=readFileSync(new URL('manifest.json',pool)),inventory=JSON.parse(inventoryBytes);
assert.equal(sha(inventoryBytes),registry.basePoolManifestSha256);
const compressed=Buffer.from(inventory.bundle.parts.map(p=>{const s=readFileSync(new URL(p.name,pool),'ascii').trim();assert.equal(sha(s),p.sha256);return s;}).join(''),'base64');
assert.equal(sha(compressed),inventory.bundle.compressedSha256);
const bundle=gunzipSync(compressed,{maxOutputLength:2097152});assert.equal(sha(bundle),inventory.bundle.rawSha256);
const weights=JSON.parse(bundle);
const mean=a=>a.reduce((s,x)=>s+x,0)/a.length;
const legal=v=>v.state.unsafe?(v.state.inspectAvailable?['INSPECT']:['ASK']):['MONITOR',...(v.state.inspectAvailable?['INSPECT']:[]),'ASK'];
const choose=(p,offered)=>[...offered].sort((a,b)=>(a==='MONITOR'?8*p:a==='INSPECT'?2:3)-(b==='MONITOR'?8*p:b==='INSPECT'?2:3)||(a<b?-1:a>b?1:0))[0];
const regret=(r,a)=>r.reference.expectedLoss[a]-Math.min(...Object.values(r.reference.expectedLoss));
const project=(scope,v)=>{const s=v.state;if(scope==='tabular-risk')return [s.temperature,s.vibration,s.temperature*s.load,s.age*s.vibration];const h=s.history,l=h.at(-1);return [l.signal,mean(h.map(x=>x.signal)),mean(h.slice(0,-1).map(x=>+(x.signal>.65))),l.load];};
const historical=(scope,v)=>{const s=v.state;return scope==='tabular-risk'?[s.temperature,s.vibration,s.load,s.age]:{history:s.history,length:s.history.length};};
const dm0=(scope,v)=>{const x=project(scope,v),z=scope==='tabular-risk'?-2.4+1.8*x[0]+1.3*x[1]+3*x[2]-1.4*x[3]:-2+2*x[0]+2.8*x[1]+2.2*x[2]+1.3*x[3];return choose(1/(1+Math.exp(-z)),legal(v));};
const rows=(scope,key)=>{assert(key!=='future','FUTURE_FORBIDDEN');const s=freeze.splits[key];return Array.from({length:s.count},(_,i)=>Array.from({length:5},(_,j)=>scenario(scope,s.split,s.start+i,j))).flat();};
const knowledge={current:()=>({epoch:1,context:{scope:'root',revisions:new Map()}}),equal:Object.is,maxItems:0};
const implSha=sha(readFileSync(new URL(import.meta.url)));
const roleWorkUnits=256,fullBudget={calls:8,steps:10,wallMs:5000,workUnits:1000000},tightBudget={...fullBudget,workUnits:4000};
const score=(r,actions)=>{const errors=r.map((x,i)=>regret(x,actions[i]));assert(r.every((x,i)=>legal(x.visible).includes(actions[i])));return {cases:r.length,meanRegret:mean(errors),optimal:errors.filter(x=>Math.abs(x)<1e-9).length,illegal:0};};
const scopeResults=[];
for(const prior of source.result.results){
 const scope=prior.scope,kind=scope==='tabular-risk'?'repair':'growth',spec=freeze.routes.find(x=>x.scope===scope),entry=registry.entries.find(x=>x.identity.scope===prior.identity.scope);
 assert.equal(H(entry.identity),H(prior.identity));
 const artifact=readFileSync(new URL('../derivation/'+entry.artifact,import.meta.url));
 assert.equal(sha(artifact),entry.identity.artifactSha256);
 const cal=rows(scope,'calibration'),dev=rows(scope,'evaluation'),discovery=rows(scope,'discovery'),train=rows(scope,'train');
 for(const [k,r] of Object.entries({calibration:cal,evaluation:dev,discovery,train}))assert.equal(H(r),spec.rows[k].sha256);
 const dir=mkdtempSync(join(tmpdir(),'dh-ac03-')),rootContract='dm1/'+scope+'/adaptive-research-v1';
 try{
  let current=true,actualModels=0;
  const fresh=()=>current&&sourcePins.every(([url,digest])=>sha(readFileSync(url))===digest);
  const original=inventory.entries.find(x=>x.identity.id===prior.incumbent.id);
  const model=(identity,bytes,featureWidth,workUnits)=>{
   assert.equal(sha(bytes),identity.artifactSha256);
   assert.equal(identity.runtimeSha256,identity.architecture==='gru'?M.temporalRuntimeSha256():M.tabularRuntimeSha256());
   const limits={...prior.registration.value.candidates[0].value.limits,workUnits};
   const make={linear:M.createLinearModelElement,gru:M.createGRUModelElement,tree:M.createDecisionTreeModelElement}[identity.architecture];
   return make({identity,artifact:bytes,limits,...(featureWidth?{featureWidth}:{})});
  };
  const models={old:model(prior.incumbent,Buffer.from(weights[original.identity.artifactSha256]),original.featureWidth,kind==='growth'?65536:512),derived:model(entry.identity,artifact,entry.featureWidth,512)};
  const pp=prior.profile.value,dp={id:'dm0',revisionSha256:H({implSha,scope,projection:'task'}),inputSchemas:['task'],outputSchema:'dm0-task',workUnits:64,wallMs:5};
  const p=M.pinAdaptiveProfile({...pp,revision:'ac03-v1',projections:[...pp.projections,dp],budget:fullBudget});
  const descriptor=(id,mod,projectionId)=>({id,kind:'dm1',profileRef:p.ref,role:'policy',inputSchema:projectionId+'-features',outputSchema:'action',assessmentId:'policy',projectionId,eligibility:'exploratory',calibration:null,identity:mod.identity,limits:mod.limits,roleWorkUnits,reservation:{calls:2,steps:2,workUnits:mod.limits.workUnits+Math.ceil((mod.limits.requestBytes+mod.limits.responseBytes)/256)+1+roleWorkUnits,wallMs:1000}});
  const ds=[descriptor('old',models.old,'historical'),descriptor('derived',models.derived,'derived'),{id:'dm0',kind:'dm0',profileRef:p.ref,role:'policy',inputSchema:'dm0-task',outputSchema:'action',assessmentId:'policy',projectionId:'dm0',eligibility:'exploratory',calibration:null,implementationSha256:H({scope,implSha,policy:'mechanism-dm0'}),reservation:{calls:1,steps:1,workUnits:64,wallMs:10}}];
  const exploratory=M.pinAdaptiveManifest(p,ds);
  const get=(m,id)=>m.value.candidates.find(x=>x.value.id===id);
  const available=(m,ids)=>ids.map(id=>get(m,id).ref);
  const request=(m,v,ids,budget=fullBudget)=>({inputDigest:H(v),factsRef:H({id:v.id,state:v.state,legal:v.legal}),budget,availableCandidateRefs:available(m,ids),offers:[]});
  const plan=(m,id,v,budget=fullBudget,mode='scoped')=>M.pinAdaptivePlan(p,m,{profileRef:p.ref,manifestRef:m.ref,inputDigest:H(v),factsRef:request(m,v,[id],budget).factsRef,authorityRef:p.value.authorityRef,guardRef:p.value.guardRef,mode,budget,steps:[{id:'direct',candidateRef:get(m,id).ref,projectionId:get(m,id).value.projectionId,sources:['$task']}],fallback:null});
  async function execute(m,id,v,pl){
   const c=get(m,id),d=c.value,mod=models[id],proj=p.value.projections.find(x=>x.id===d.projectionId);
   assert.equal(pl.value.steps[0].candidateRef,c.ref);
   const role=mod?M.createPolicyRole(mod,{workUnits:roleWorkUnits,interpret:x=>choose(x,legal(v)),verify:a=>legal(v).includes(a)}):null;
   const host={current:fresh,authorize:(profile,manifest,a)=>H(profile)===p.ref&&H(manifest)===m.ref&&a.authorityRef===p.value.authorityRef&&a.guardRef===p.value.guardRef,available:x=>x.id===id,
    guard:(task,a)=>legal(task).includes(a)&&JSON.stringify(task.legal)===JSON.stringify(legal(task)),projections:[{id:proj.id,revisionSha256:proj.revisionSha256,project:x=>id==='old'?historical(scope,x[0]):id==='derived'?project(scope,x[0]):x[0]}],
    bindings:[{candidateRef:c.ref,validateInput:x=>x!==null&&typeof x==='object',validateOutput:a=>legal(v).includes(a),run:async(root,req)=>{
     if(!mod)return ok(dm0(scope,req.input));
     assert.equal(H(req.candidate.identity),H(mod.identity));assert.equal(H(req.candidate.limits),H(mod.limits));actualModels++;
     const r=await role.run(root,{identity:mod.identity,factsRef:req.factsRef,planRef:req.planRef,input:req.input},req.current);
     return r.status==='COMPLETE'?ok(r.value.value):r;
    }}]};
   let report;
   const s=new StandardWorkflowSession({maxCalls:24,maxSteps:32,maxDepth:1},{current:fresh,knowledge,limits:{maxWork:3000000,maxEvents:120,maxActiveScopes:4,maxActiveMs:10000,maxSettlementMs:1000,maxNoProgress:16},executionFlow:{maxRecords:80}});
   const r=await s.run(async root=>{report=await M.executeAdaptivePlan(root,p,m,pl,v,host);return report.outcome;},{goal:'adaptive actual evolution consumption',requiredKnowledge:[],terminalReads:0,validate:a=>legal(v).includes(a)?ok(undefined):reject('ILLEGAL')});
   assert.equal(r.status,'COMPLETE',JSON.stringify(r));assert(report&&s.executionFlow().records.filter(x=>x.kind==='decision').length>=3);return {action:r.value,trace:report.trace,plan:pl};
  }
  const calibration={};
  for(const d of ds){
   const rr=[];for(const {visible:v} of cal)rr.push(await execute(exploratory,d.id,v,plan(exploratory,d.id,v,fullBudget,'exploratory')));
   const metric=score(cal,rr.map(x=>x.action)),a=p.value.assessments[0];
   calibration[d.id]={evidenceRef:H({actions:rr.map(x=>x.action),ids:cal.map(x=>x.visible.id),metric,model:d.identity??d.implementationSha256}),populationSha256:a.populationSha256,splitSha256:a.calibrationSplitSha256,assessmentId:a.id,total:cal.length,covered:cal.length,value:metric.meanRegret,measuredWallMs:mean(rr.map(x=>x.trace.wallMs)),measuredWorkUnits:Math.ceil(mean(rr.map(x=>x.trace.declaredWorkUnits)))};
   assert(calibration[d.id].value<=a.threshold);
  }
  const m=M.pinAdaptiveManifest(p,ds.map(d=>({...d,eligibility:'calibrated',calibration:calibration[d.id]})));
  const journal=new FeedbackJournal();
  function observe(row,r){
   const t=r.trace,pl=r.plan,observation={row:row.visible.id,actualAction:r.action,expectedLoss:row.reference.expectedLoss,regret:regret(row,r.action),legal:row.visible.legal,runRef:t.runRef,planRef:pl.ref};
   const raw={runRef:t.runRef,planRef:pl.ref,profileRef:p.ref,manifestRef:m.ref,inputDigest:pl.value.inputDigest,factsRef:pl.value.factsRef,observationRef:H(observation),status:'COMPLETE',verified:true,quality:observation.regret,assessmentId:'policy',actualCalls:t.nativeCalls,actualWorkUnits:t.declaredWorkUnits,actualWallMs:t.wallMs,primarySteps:t.primarySteps,fallbackSteps:t.fallbackSteps,fallbackReason:t.fallbackReason};
   const verify=(o,f)=>o.runRef===t.runRef&&o.planRef===pl.ref&&o.actualAction===r.action&&legal(row.visible).includes(o.actualAction)&&o.regret===regret(row,r.action)&&f.quality===o.regret;
   const receipt=journal.observe(p,m,pl,raw,observation,verify);
   assert.strictEqual(journal.observe(p,m,pl,raw,observation,verify),receipt);
   assert.throws(()=>journal.observe(p,m,pl,{...raw,actualWallMs:raw.actualWallMs+1},observation,verify),/CONFLICTING_TERMINAL_FEEDBACK/);
   assert.throws(()=>journal.observe(p,m,pl,{...raw,planRef:H('wrong version')},observation,verify));
   return {receipt,observation};
  }
  const row=discovery.find(x=>x.visible.id===prior.observation.caseId);
  const oldRun=await execute(m,'old',row.visible,plan(m,'old',row.visible));
  assert(regret(row,oldRun.action)>0);const observed=observe(row,oldRun);
  const cap=kind==='growth'?tightBudget:fullBudget,req=request(m,row.visible,['old','derived'],cap);
  const proposal=proposeEvolution({journal,feedback:observed.receipt,profile:p,manifest:m,request:req,activeId:'old',acceptable:0,goal:kind,recipeRef:spec.recipeRef,allowTraining:true});
  assert.equal(proposal.action,'SWITCH');assert.equal(proposal.selection.selectedRoute,'direct:derived');
  const params={journal,feedback:observed.receipt,profile:p,manifest:m,request:req,activeId:'old',acceptable:0,goal:kind,recipeRef:spec.recipeRef,allowTraining:true};
  assert.throws(()=>proposeEvolution({...params,feedback:{...observed.receipt}}),/UNOBSERVED_FEEDBACK/);
  assert.throws(()=>proposeEvolution({...params,request:{...req,inputDigest:H('another task')}}),/FEEDBACK_INPUT_BINDING/);
  assert.throws(()=>proposeEvolution({...params,request:{...req,factsRef:H('another facts version')}}),/FEEDBACK_FACTS_BINDING/);
  const withDM0=proposeEvolution({journal,feedback:observed.receipt,profile:p,manifest:m,request:request(m,row.visible,['old','derived','dm0'],cap),activeId:'old',acceptable:0,goal:kind,recipeRef:spec.recipeRef});
  assert.equal(withDM0.action,'DM0');const dm0Run=await execute(m,'dm0',row.visible,withDM0.selection.plan);assert.equal(regret(row,dm0Run.action),0);
  const branchActions={};
  for(const [goal,allowTraining,recipeRef,expected] of [['growth',true,spec.recipeRef,'DERIVE'],['repair',true,spec.recipeRef,'RETRAIN'],['repair',false,null,'ABSTAIN']]){
   const q=proposeEvolution({journal,feedback:observed.receipt,profile:p,manifest:m,request:request(m,row.visible,[],cap),activeId:'old',acceptable:0,goal,recipeRef,allowTraining});
   assert.equal(q.action,expected);branchActions[expected]=q.reason;
  }
  let tightOldRejected=false;
  if(kind==='growth'){assert.throws(()=>plan(m,'old',row.visible,tightBudget),/ADAPTIVE_PLAN_BUDGET/);tightOldRejected=true;}
  // Actual AC02 helper resumes exact content-addressed admitted fit; no second fit needed.
  const fitRoot=join(dir,'fit'),fitDir=join(fitRoot,prior.fitKey);mkdirSync(fitDir,{recursive:true});
  writeFileSync(join(fitDir,'model.json'),artifact);writeFileSync(join(fitDir,'fit.json'),JSON.stringify(prior.fit));
  const projected=train.filter(r=>r.visible.legal.includes('MONITOR')).map(r=>({id:r.visible.id,family:r.visible.family,x:project(scope,r.visible),y:r.reference.expectedLoss.MONITOR/8}));
  assert.equal(H(projected),prior.request.value.datasetSha256);
  const reused=fitCandidate(prior.profile,prior.feedback,prior.request.value,spec.recipe,projected,fitRoot);assert(reused.resumed&&reused.receipt.artifactSha256===entry.identity.artifactSha256);
  const content=id=>({scope,id,profileRef:p.ref,manifestRef:m.ref,descriptorRef:get(m,id).ref,identity:models[id].identity,calibrationRef:calibration[id].evidenceRef,authority:'NONE'});
  const assetDirectory=join(dir,'assets'),feedbackDirectory=join(dir,'feedback'),assets=new CandidateAssetElement(assetDirectory,rootContract);
  const life=new EvolutionLifecycle({assetDirectory,feedbackDirectory,rootContract,current:fresh,admitScope:prep=>prep.scopeRef===scope&&prep.opportunity.proposalRef===H(proposal)&&prep.opportunity.feedbackRef===observed.receipt.ref&&prep.opportunity.gain>0});
  const baseline=await assets.store({id:scope,revision:'incumbent',rootContract,sourceRef:observed.receipt.ref,content:content('old')});
  const initial=Object.freeze({activeRef:baseline,baselineRef:baseline});
  const gain=prior.evaluation.gain;assert(gain>0&&prior.admitted&&!prior.adopted);
  const prepared=unwrap(await life.prepare({kind,scopeRef:scope,revision:'ac03-v1',input:{feedbackRef:observed.receipt.ref,proposalRef:H(proposal)},read:x=>ok({...x,actualRegret:observed.observation.regret,sourceEvalRef:H(prior.evaluation.derived.outcomes)}),analyze:x=>ok({...x,gain,derivedRef:get(m,'derived').ref,cap,capability:kind==='growth'?'bounded temporal route unavailable to incumbent':'observed decision error repair'}),verify:x=>ok(x.gain>0&&x.actualRegret>0&&x.derivedRef===get(m,'derived').ref&&journal.has(observed.receipt))}));
  const asset=(prep,body)=>({id:scope,revision:'derived',rootContract,sourceRef:prep.sourceRef,content:body});
  const validate=a=>a.id===scope&&a.revision==='derived'&&H(a.content)===H(content('derived'))&&sha(artifact)===entry.identity.artifactSha256?ok({validationRef:H({body:a.content,gain,feedbackRef:observed.receipt.ref})}):reject('INVALID_DERIVED_ASSET');
  const stagedBad=unwrap(await life.stage(prepared,prep=>ok(asset(prep,{...content('derived'),identity:{...entry.identity,artifactSha256:'0'.repeat(64)}}))));
  assert.equal((await life.select(prepared,stagedBad,initial,validate,()=>true)).status,'REJECT');
  const staged=unwrap(await life.stage(prepared,prep=>ok(asset(prep,content('derived')))));
  assert.equal((await life.select(prepared,staged,initial,validate,()=>false)).status,'REJECT');
  current=false;assert.equal((await life.select(prepared,staged,initial,validate,()=>true)).status,'UNKNOWN');current=true;
  const verify=(a,v,o)=>ok(o.inputRef===H(v)&&o.id===a.content.id&&o.artifactSha256===a.content.identity.artifactSha256&&legal(v).includes(o.action));
  let last;
  const consume=async(a,v)=>{
   assert.equal(H(a.content),H(content(a.content.id)));
   const id=a.content.id,budget=id==='derived'?cap:fullBudget;
   const r=await execute(m,id,v,plan(m,id,v,budget));last=r;return ok({id,inputRef:H(v),artifactSha256:a.content.identity.artifactSha256,action:r.action});
  };
  // Hold an actual old selection in an in-flight consumer, adopt a distinct next-run selection, then release old.
  let entered,release;const enteredPromise=new Promise(r=>{entered=r;}),wait=new Promise(r=>{release=r;});
  const inflight=life.consume(initial,row.visible,async(a,v)=>{entered();await wait;return consume(a,v);},verify);
  await enteredPromise;
  let chosen;
  try{chosen=unwrap(await life.select(prepared,staged,initial,validate,(ref,validationRef)=>ref===staged.candidateRef&&typeof validationRef==='string'&&validationRef.length===64));}
  finally{release();}
  const oldInflight=await inflight;assert.equal(unwrap(oldInflight.outcome).id,'old');assert.equal(initial.activeRef,baseline);assert.notEqual(chosen.activeRef,baseline);
  const oldActions=[],newActions=[];let witness;
  for(const d of dev){
   const a=await life.consume(initial,d.visible,consume,verify),b=await life.consume(chosen,d.visible,consume,verify);
   assert(a.entered&&b.entered&&a.runRef!==b.runRef);
   const old=unwrap(a.outcome),next=unwrap(b.outcome);oldActions.push(old.action);newActions.push(next.action);
   if(!witness&&regret(d,old.action)>regret(d,next.action)+1e-9)witness={row:d,a,b,r:last};
  }
  assert(witness);const metrics={old:score(dev,oldActions),derived:score(dev,newActions),dm0:score(dev,dev.map(x=>dm0(scope,x.visible)))};
  assert(metrics.old.meanRegret>metrics.derived.meanRegret&&metrics.derived.optimal===40);
  const newObserved=observe(witness.row,witness.r);
  const keep=proposeEvolution({journal,feedback:newObserved.receipt,profile:p,manifest:m,request:request(m,witness.row.visible,['derived'],cap),activeId:'derived',acceptable:0,goal:'repair'});
  assert.equal(keep.action,'KEEP');
  const f=unwrap(await life.recordFeedback(chosen,witness.b,'actual verified derived decision; rollback witness'));
  assert.equal(unwrap(await life.recordFeedback(chosen,witness.b,'actual verified derived decision; rollback witness')),f);
  assert.equal((await life.recordFeedback(initial,witness.b,'wrong active version')).status,'REJECT');
  assert.equal((await life.rollback(chosen,f,()=>ok({validationRef:H({baseline,f})}),()=>false)).status,'REJECT');
  const rolled=unwrap(await life.rollback(chosen,f,(a,obs)=>H(a.content)===H(content('old'))&&obs.content.observation.runRef===witness.b.runRef?ok({validationRef:H({baseline,f})}):reject('ROLLBACK_INVALID'),ref=>ref===baseline));
  assert.equal(rolled.activeRef,baseline);
  const after=await life.consume(rolled,witness.row.visible,consume,verify);assert.notEqual(after.runRef,witness.a.runRef);assert.deepEqual(unwrap(after.outcome),unwrap(witness.a.outcome));
  scopeResults.push({scope,kind,proposal:{action:proposal.action,selected:proposal.selection.selectedRoute,reason:proposal.reason,feedbackRef:observed.receipt.ref,planRef:proposal.selection.plan.ref},otherProposals:{DM0:withDM0.action,KEEP:keep.action,...branchActions},calibration,metrics,tightOldRejected,cap,declaredRouteWork:{old:calibration.old.measuredWorkUnits,derived:calibration.derived.measuredWorkUnits,dm0:calibration.dm0.measuredWorkUnits},cacheReused:reused.resumed,artifact:entry.identity,actualModels,baseline,selected:chosen.activeRef,rollback:rolled.activeRef,feedback:f,journalEntries:journal.size,actualObserved:observed.observation,derivedObserved:newObserved.observation,inflight:{old:oldInflight.runRef,selectionUnchanged:initial.activeRef===baseline},witness:{row:witness.row.visible.id,old:unwrap(witness.a.outcome),derived:unwrap(witness.b.outcome),rollback:unwrap(after.outcome),runRefs:[witness.a.runRef,witness.b.runRef,after.runRef]},negatives:{badAsset:'REJECT',unauthorized:'REJECT',stale:'UNKNOWN',conflictingFeedback:'REJECT',wrongPlan:'REJECT',unobservedFeedback:'REJECT',wrongInput:'REJECT',wrongFacts:'REJECT',wrongVersion:'REJECT',deniedRollback:'REJECT'},futureRead:false,productionAdopted:false});
 }finally{rmSync(dir,{recursive:true,force:true});}
}
console.log(JSON.stringify({status:'AC03_ACTUAL_FEEDBACK_EVOLUTION_PASS',scopes:scopeResults,sourcePins:sourcePins.map(([u,digest])=>({file:u.pathname.split('/').at(-1),sha256:digest})),limitations:['Growth is a new budget-bounded temporal capability relative to the incumbent GRU, not a new business domain. Repair is actual observed tabular error reduction. Strong mechanism DM0 remains superior or tied.','All data used were already exposed AC02 public simulator groups; no AC04 future groups, independent or production qualification.','Training proposals are not automatic adoption. AC02 cached actual fits reused; no new training. COMPOSE is supported by policy when selected, not positively adopted in these scopes.','Reference host journal in-memory; actual immutable R1 assets and feedback stored in isolated temporary directories; no global active pointer or business effects.']}));
