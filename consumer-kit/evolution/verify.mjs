import assert from 'node:assert/strict';
import {writeFileSync,mkdirSync,mkdtempSync,rmSync} from 'node:fs';
import {join,resolve,dirname,sep} from 'node:path';
import {tmpdir} from 'node:os';
import {fileURLToPath} from 'node:url';
import {createHash} from 'node:crypto';
import {CandidateAssetElement} from '@kaicreator/dh-ext-asset';
import {adaptiveInputDigest as H} from '@kaicreator/dh-ext-model';
import {EvolutionLifecycle} from './lifecycle.mjs';
import {FeedbackJournal,proposeEvolution} from './diagnose.mjs';
import {verifyAdaptive} from './adaptive.mjs';
import {historicalHandoffs,resumeCachedFit,prepareExternalHandoff,readPinned} from './handoff.mjs';
const input=resolve(process.argv[2]??'.'),root=mkdtempSync(join(tmpdir(),'dh-evolution-kit-'));
const here=dirname(fileURLToPath(import.meta.url));assert(here.startsWith(process.cwd()+sep));
const ok=value=>({status:'COMPLETE',value}),reject=code=>({status:'REJECT',reason:{code,message:code}});
const unwrap=x=>{assert.equal(x.status,'COMPLETE',JSON.stringify(x));return x.value;};
const sha=b=>createHash('sha256').update(b).digest('hex');
try{
 const history=historicalHandoffs(input),cache=join(root,'cache'),cached=[];
 for(const [i,h] of history.entries()){
  const bytes=readPinned(input,i===0?'model.json':'temporal.json');assert.equal(sha(bytes),h.item.identity.artifactSha256);
  const path=join(cache,h.descriptor.fitKey);mkdirSync(path,{recursive:true});writeFileSync(join(path,'model.json'),bytes);writeFileSync(join(path,'fit.json'),JSON.stringify(h.item.fit));
  const resumed=resumeCachedFit(h.descriptor,cache,h.item.identity,h.item.fit);assert.equal(resumed.status,'RESUMED');
  assert.equal(resumeCachedFit(h.descriptor,join(root,'absent'),h.item.identity,h.item.fit).reason,'CACHE_MISSING');
  writeFileSync(join(path,'model.json'),'{}');assert.equal(resumeCachedFit(h.descriptor,cache,h.item.identity,h.item.fit).reason,'CACHE_IDENTITY_OR_LIMIT_MISMATCH');writeFileSync(join(path,'model.json'),bytes);
  cached.push(resumed);
 }
 // Exact already-observed historical request: handoff binds the known trainer, does not dispatch it.
 const h=history[0],denied=prepareExternalHandoff(h.item.profile,h.item.feedback,h.item.request.value,h.item.fit.trainerSha,()=>false);assert.equal(denied.status,'STOP');
 const ready=prepareExternalHandoff(h.item.profile,h.item.feedback,h.item.request.value,h.item.fit.trainerSha,d=>d.fitKey===h.descriptor.fitKey&&d.admissionRef===h.item.request.value.admissionRef);assert.equal(ready.status,'READY_FOR_EXTERNAL_HOST');
 // The example callback is actual execution observation, not fabricated feedback.
 let observed;
 const model=await verifyAdaptive(input,o=>{observed=o;});assert(observed);assert.equal(model.actualModelCalls,2);
 const journal=new FeedbackJournal(),o=observed;
 const feedback=journal.observe(o.profile,o.manifest,o.plan,o.raw,o.observation,o.verify);
 assert.equal(feedback.ref,model.feedbackRef);assert.equal(journal.observe(o.profile,o.manifest,o.plan,o.raw,o.observation,o.verify),feedback);
 assert.throws(()=>journal.observe(o.profile,o.manifest,o.plan,{...o.raw,actualWallMs:o.raw.actualWallMs+1},o.observation,o.verify),/CONFLICTING_TERMINAL_FEEDBACK/);
 const args={journal,feedback,profile:o.profile,manifest:o.manifest,request:o.request,activeId:o.activeId,acceptable:0,goal:'repair'};
 const keep=proposeEvolution(args);assert.equal(keep.action,'KEEP');
 assert.equal(proposeEvolution({...args,request:{...o.request,availableCandidateRefs:[]}}).action,'ABSTAIN');
 assert.throws(()=>proposeEvolution({...args,feedback:{...feedback}}),/UNOBSERVED_FEEDBACK/);
 assert.throws(()=>proposeEvolution({...args,request:{...o.request,inputDigest:H('wrong')}}),/FEEDBACK_INPUT_BINDING/);
 // Strong native domain comparator ties the model on this visible fixture: keep DM0 by default.
 assert.equal(o.actualAction,o.dm0Action);assert.equal(model.regret,0);
 const comparison={dm0:o.dm0Action,model:o.actualAction,regret:model.regret,recommendation:'DM0',reason:'Equal verified utility; no model needed for this fixture.'};
 // Exercise actual existing lifecycle in isolated technical scope only. Explicit selection demo,
 // not the recommendation and not production adoption.
 const scope='technical-evolution-replay/v1',assetDirectory=join(root,'assets'),feedbackDirectory=join(root,'feedback');
 let fresh=true;
 const life=new EvolutionLifecycle({assetDirectory,feedbackDirectory,rootContract:scope,current:()=>fresh,admitScope:p=>p.scopeRef===scope&&p.opportunity.feedbackRef===feedback.ref});
 const assets=new CandidateAssetElement(assetDirectory,scope);
 const baseline=await assets.store({id:'route',revision:'dm0',rootContract:scope,sourceRef:feedback.ref,content:{route:'DM0',action:o.dm0Action}});
 const initial=Object.freeze({activeRef:baseline,baselineRef:baseline});
 const prepared=unwrap(await life.prepare({kind:'repair',scopeRef:scope,revision:'1',input:{feedbackRef:feedback.ref},read:x=>ok(x),analyze:x=>ok({...x,technicalDemo:true}),verify:x=>ok(x.feedbackRef===feedback.ref&&x.technicalDemo)}));
 const candidate={id:'route',revision:'model',rootContract:scope,sourceRef:prepared.sourceRef,content:{route:'MODEL',identity:h.item.identity,feedbackRef:feedback.ref}};
 const staged=unwrap(await life.stage(prepared,()=>ok(candidate)));
 const check=a=>H(a.content)===H(candidate.content)?ok({validationRef:H(candidate.content)}):reject('INVALID_CANDIDATE');
 assert.equal((await life.select(prepared,staged,initial,check,()=>false)).status,'REJECT');
 fresh=false;assert.equal((await life.select(prepared,staged,initial,check,()=>true)).status,'UNKNOWN');fresh=true;
 const verify=(a,input,value)=>ok(value.route===a.content.route&&value.action===o.dm0Action&&input.id==='visible-fixture');
 const execute=async a=>a.content.route==='DM0'?ok({route:'DM0',action:o.dm0Action}):ok({route:'MODEL',action:(await verifyAdaptive(input)).action});
 let entered,release;const waiting=new Promise(r=>{entered=r;}),blocked=new Promise(r=>{release=r;});
 const task={id:'visible-fixture'};
 const old=life.consume(initial,task,async a=>{entered();await blocked;return execute(a);},verify);
 await waiting;
 let selected;try{selected=unwrap(await life.select(prepared,staged,initial,check,(ref,v)=>ref===staged.candidateRef&&v===H(candidate.content)));}finally{release();}
 assert.equal(unwrap((await old).outcome).route,'DM0');assert.equal(initial.activeRef,baseline);
 const next=await life.consume(selected,task,execute,verify);assert.equal(unwrap(next.outcome).route,'MODEL');
 const f=unwrap(await life.recordFeedback(selected,next,'verified technical replay'));
 assert.equal((await life.recordFeedback(initial,next,'wrong version')).status,'REJECT');
 assert.equal((await life.rollback(selected,f,()=>ok({validationRef:H(baseline)}),()=>false)).status,'REJECT');
 const rolled=unwrap(await life.rollback(selected,f,(a,obs)=>a.content.route==='DM0'&&obs.content.observation.runRef===next.runRef?ok({validationRef:H(baseline)}):reject('INVALID_ROLLBACK'),ref=>ref===baseline));
 assert.equal(rolled.activeRef,baseline);assert.equal(unwrap((await life.consume(rolled,task,execute,verify)).outcome).route,'DM0');
 console.log(JSON.stringify({status:'CONSUMER_EVOLUTION_PASS',cached,externalHandoff:{denied:denied.status,bound:ready.status,trainerExecuted:false},comparison,feedback:{ref:feedback.ref,journalEntries:journal.size,keep:keep.action,noCandidate:'ABSTAIN'},lifecycle:{baseline,selected:selected.activeRef,rollback:rolled.activeRef,oldInFlightPreserved:true,nextActualModel:true,productionAdopted:false},actualModelCalls:4,newFits:0,negativeChecks:12,scope:'visible technical reference only'},null,2));
}finally{rmSync(root,{recursive:true,force:true});}
