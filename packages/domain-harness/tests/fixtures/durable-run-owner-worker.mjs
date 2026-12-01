// Actual child process owns the persisted Run until the parent observes its exit.
import { setInterval, clearInterval } from 'node:timers';
import { DurableClientStore } from '../../dist/durable-store.js';
import { executeDeclaredActorStage } from '../../dist/native-workflow-composition.js';
import { DurableRebindManifest, definitionManifestDigest } from '../../dist/durable-codec.js';
import { defaultDurableStoreLimits } from '../../dist/durable-contract.js';
import { createWorkflowSlot } from '../../dist/workflow-slots.js';
import { bindWorkflowFunction } from '../../dist/workflow-capabilities.js';
const [path,runId,encodedIdentity,nonce,checkpoint,variant]=process.argv.slice(2);
const known=JSON.parse(encodedIdentity);
const ok=value=>({kind:'accepted',value});
const deny=code=>({kind:'rejected',code});
const take=r=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const outcome=value=>({status:'COMPLETE',value});
let manifest=DurableRebindManifest.declare(()=>{});
const codec={id:'quantity',version:1,encode:v=>v.toString(),decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?ok(BigInt(v)):deny('CODEC_INVALID')};
const owner={id:'child-owner',hostId:'local',processId:process.pid,incarnationNonce:nonce};
const policy={
  authorize:()=>ok(undefined),currentOwner:()=>owner,
  confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?ok(undefined):deny('RESTORE_UNPROVEN'),
  trustedNow:()=>ok({wallMs:Date.now(),sourceId:'clock'}),
  // native-wait-resume：该进程只在父测试确认前任 owner 已退出后才被启动，因此可证明前任停止。
  confirmFormerStopped:()=>checkpoint==='native-wait-resume'?ok(undefined):deny('OWNER_UNPROVEN'),confirmExclusiveMaintenance:()=>deny('OWNER_UNPROVEN'),
  verifyCurrentness:async()=>deny('RESTORE_UNPROVEN'),
};
const id=checkpoint==='native-job-wait'?'offline-inventory':'owner-catalog';
const control=()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:checkpoint==='native-job-wait'?15000:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
  knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true});
// 恢复场景需要崩溃后仍有剩余活动时间：一次 1000ms 切片被保守扣尽后还能继续。
const widen=ms=>{const c=control();return {...c,limits:{...c.limits,maxActiveMs:ms}};};
const forever=async()=>{await new Promise(()=>{setInterval(()=>{},1000);});throw Error('unreachable');};
const announce=extra=>process.send({owner,claimed:take(store.inspect(runId)),...extra});
const definition={
  pin:{definitionId:id,version:'1',packageId:'run-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:codec.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
  input:codec,state:codec,output:codec,memory:{},manifest,
  limits:{maxCalls:10,maxSteps:15,maxDepth:4},
  control,
  completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>outcome(undefined)},
  initialize:v=>({next:'finish',state:v}),
  continuations:{finish:async(_ctx,v)=>({kind:'complete',outcome:outcome(v)})},
};
if(checkpoint==='native-safe'||checkpoint==='native-unsealed'){
  definition.continuations.finish=async(_ctx,v)=>{
    if(v===12n){
      if(checkpoint==='native-unsealed'){
        process.send({owner,claimed:take(store.inspect(runId))});
        await new Promise(()=>{setInterval(()=>{},1000);});
        throw Error('unreachable');
      }
      return {kind:'checkpoint',next:'finish',state:84n};
    }
    return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};
  };
}
let actor;
if(checkpoint==='native-actor'){
  const leaf={...definition,pin:{...definition.pin,definitionId:'owner-actor-stage'},completion:{...definition.completion,goal:'owner-actor-stage'}};
  leaf.pin.codecManifestDigest=take(definitionManifestDigest(leaf,defaultDurableStoreLimits()));
  actor={key:'actor',pin:leaf.pin,input:codec,output:codec,stages:['prepare'],
    validateStage:(stage,input)=>stage==='prepare'&&input===12n?ok(undefined):deny('INVALID_DEFINITION'),
    runStage:async()=>{
      process.send({owner,claimed:take(store.inspect(runId))});
      await new Promise(()=>{setInterval(()=>{},1000);});
      throw Error('unreachable');
    }};
  manifest=DurableRebindManifest.declare(r=>r.actor(actor));
  definition.manifest=manifest;
}
let reentryActor,reentryRegion;
if(checkpoint==='native-actor-reentry'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  const leaf={...definition,pin:{...definition.pin,definitionId:'owner-actor-stage'},completion:{...definition.completion,goal:'owner-actor-stage'}};
  leaf.pin.codecManifestDigest=take(definitionManifestDigest(leaf,defaultDurableStoreLimits()));
  reentryActor={key:'actor',pin:leaf.pin,input:codec,output:codec,stages:['prepare'],
    validateStage:(stage,input)=>stage==='prepare'&&input===12n?ok(undefined):deny('INVALID_DEFINITION'),
    runStage:async()=>{announce({actor:true});return forever();}};
  manifest=DurableRebindManifest.declare(r=>r.actor(reentryActor));
  definition.manifest=manifest;
  definition.continuations={finish:async ctx=>{const r=await ctx.actor(reentryActor,'kill-stage','prepare',12n);if(r.status!=='COMPLETE')throw Error('actor '+r.status+' '+r.reason.code);return {kind:'complete',outcome:r};}};
}
if(checkpoint==='native-region-reentry'){
  definition.limits={...definition.limits,maxCalls:100,maxSteps:150};definition.control=()=>{const c=widen(5000);return {...c,limits:{...c.limits,maxWork:15000000,maxEvents:200}};};
  const token=createWorkflowSlot('owner-region-slot',v=>typeof v==='bigint');
  const cap=bindWorkflowFunction({id:'calculate',description:'typed transform',inputs:{value:token},outputs:{value:token},
    input:r=>r.read('value',token),output:(v,w)=>w.put('value',token,v),
    node:{id:'calculate',goal:'typed transform',requiredKnowledge:[],before:()=>outcome(undefined),run:async()=>{announce({region:true});return forever();},after:()=>outcome(undefined),project:()=>({effect:'none',detail:null}),replay:'pure-read-only'}});
  const anchor={alias:'required',capability:cap.id,input:{value:{kind:'context',slot:'value'}}};
  const d={id:'owner-region',goal:'typed flow',constraints:[],limits:{maxWork:10000000,maxDescendantDepth:1,maxCandidateBytes:4096,maxJsonDepth:16,maxJsonItems:1024,maxNodes:8,maxBindings:16,maxEdits:4,maxProjectionBytes:32768},
    capabilities:[cap],knowledge:{maxItems:4,equal:Object.is,current:()=>({epoch:0,context:{scope:'owner-region',revisions:new Map([['authority','v1']])}})},current:()=>true,
    requiredKnowledge:[{key:'value',accepts:['authority']}],optionalKnowledge:[],contextSlots:{value:token},layout:[{kind:'anchor',id:'anchor',node:anchor}],replay:'pure-read-only',
    refresh:(_v,_root,_view,writer)=>{takeOutcome(writer.put('value',token,12n));return outcome({changed:[],dependencies:[{key:'value',dependsOn:[]}],observations:[{key:'value',origin:'authority',state:'known',value:12n,source:{id:'authority',scope:'owner-region',revision:'v1'}}],slotEvidence:{value:['value']}});},
    plan:v=>outcome({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:v.progress.some(n=>n.state==='pending')?'continue':'finish',edits:[]}}),
    admit:()=>outcome(undefined),canSkip:()=>outcome(undefined),canRebind:()=>outcome(undefined),
    complete:v=>{const n=v.progress.at(-1);return v.reader.read(n.instanceId+'/value',token);}};
  const leaf={...definition,pin:{...definition.pin,definitionId:'owner-region-leaf'},completion:{...definition.completion,goal:'owner-region-leaf'}};
  leaf.pin.codecManifestDigest=take(definitionManifestDigest(leaf,defaultDurableStoreLimits()));
  reentryRegion={key:'region',pin:leaf.pin,input:codec,output:codec,definition:d};
  manifest=DurableRebindManifest.declare(r=>{r.slot({key:'typed',slot:token,codec});r.region(reentryRegion);});
  definition.manifest=manifest;
  definition.continuations={finish:async ctx=>{const r=await ctx.region(reentryRegion,'kill-stage',12n);if(r.status!=='COMPLETE')throw Error('region '+r.status+' '+r.reason.code);return {kind:'complete',outcome:r};}};
}
if(checkpoint==='native-children'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  const childDef={...definition,pin:{...definition.pin,definitionId:'owner-child'},completion:{...definition.completion,goal:'owner-child'}};
  childDef.pin.codecManifestDigest=take(definitionManifestDigest(childDef,defaultDurableStoreLimits()));
  // 浅拷贝共享 continuations 对象：子定义必须赋新对象，否则会改写根的 handler。
  childDef.continuations={finish:async(_ctx,v)=>{if(v===24n){announce({child:true});return forever();}return {kind:'complete',outcome:outcome(v*2n)};}};
  const slot={key:'child',pin:childDef.pin,input:codec,output:codec};
  manifest=DurableRebindManifest.declare(r=>r.child(slot,childDef));
  definition.manifest=manifest;
  definition.continuations={finish:async(ctx)=>{
    const a=await ctx.child(slot,'line-a',12n);if(a.status!=='COMPLETE')throw Error('line-a '+a.status);
    const b=await ctx.child(slot,'line-b',24n);if(b.status!=='COMPLETE')throw Error('line-b '+b.status);
    return {kind:'complete',outcome:outcome(a.value+b.value)};
  }};
}
function takeOutcome(r){if(r.status!=='COMPLETE')throw Error('outcome');return r.value;}
// ---- R139 负向重入场景：与 native-children 同拓扑，只在 kill 屏障处的状态不同。----
const memoryField=domain=>({codec,scopes:['workflow'],maxEntries:2,retentionMs:1000,confirm:c=>{
  const source=c.provenance[0];
  return source?.sourceId===domain+'-authority'&&c.origin==='authority'?
    {kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};}});
const memoryCandidate=(domain,run,value)=>({value,origin:'authority',sources:[],provenance:[{sourceId:domain+'-authority',revision:'v1',scope:{kind:'workflow',id:run}}]});
const childrenFlow=slot=>({finish:async ctx=>{
  const a=await ctx.child(slot,'line-a',12n);if(a.status!=='COMPLETE')throw Error('line-a '+a.status);
  const b=await ctx.child(slot,'line-b',24n);if(b.status!=='COMPLETE')throw Error('line-b '+b.status);
  return {kind:'complete',outcome:outcome(a.value+b.value)};}});
const wideChild=(slotKey,definitionId,extra)=>{
  const childDef={...definition,pin:{...definition.pin,definitionId},completion:{...definition.completion,goal:definitionId},...extra};
  childDef.continuations={...childDef.continuations};
  return childDef;
};
if(checkpoint==='native-child-mem'||checkpoint==='native-root-mem'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  definition.memory={plan:memoryField(id)};
  const childDef=wideChild('child','owner-child',{memory:{plan:memoryField('owner-child')},
    continuations:{finish:async(ctx,v)=>{
      if(v===24n){
        if(checkpoint==='native-child-mem'){
          // 待接续子实例在崩溃前采集了从未被封印的本地 Memory。
          const r=ctx.memory.capture('plan',{kind:'workflow',id:ctx.run.id},memoryCandidate('owner-child',ctx.run.id,7n));
          if(r.kind!=='accepted')throw Error('capture '+r.code);
        }
        announce({child:true});return forever();
      }
      return {kind:'complete',outcome:outcome(v*2n)};}}});
  childDef.pin={...childDef.pin,codecManifestDigest:take(definitionManifestDigest(childDef,defaultDurableStoreLimits()))};
  const slot={key:'child',pin:childDef.pin,input:codec,output:codec};
  manifest=DurableRebindManifest.declare(r=>r.child(slot,childDef));
  definition.manifest=manifest;
  if(checkpoint==='native-child-mem')definition.continuations=childrenFlow(slot);
  else{
    // 根先采集 Memory 并以真实检查点封印 epoch 1，再在 epoch 2 的 line-b 处停住；variant 'nocapture' 是对照。
    definition.initialize=v=>({next:'memo',state:v});
    definition.continuations={
      memo:async(ctx,v)=>{
        if(variant!=='nocapture'){
          const r=ctx.memory.capture('plan',{kind:'workflow',id:ctx.run.id},memoryCandidate(id,ctx.run.id,v));
          if(r.kind!=='accepted')throw Error('capture '+r.code);
        }
        return {kind:'checkpoint',next:'finish',state:v};},
      ...childrenFlow(slot)};
  }
}
if(checkpoint==='native-nested'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  const gcDef={...definition,pin:{...definition.pin,definitionId:'owner-grandchild'},completion:{...definition.completion,goal:'owner-grandchild'},
    continuations:{finish:async()=>{announce({grandchild:true});return forever();}}};
  gcDef.pin={...gcDef.pin,codecManifestDigest:take(definitionManifestDigest(gcDef,defaultDurableStoreLimits()))};
  const inner={key:'inner',pin:gcDef.pin,input:codec,output:codec};
  const parentManifest=DurableRebindManifest.declare(r=>r.child(inner,gcDef));
  const childDef={...definition,pin:{...definition.pin,definitionId:'owner-child'},completion:{...definition.completion,goal:'owner-child'},manifest:parentManifest,
    continuations:{finish:async(ctx,v)=>{
      if(v===24n){const g=await ctx.child(inner,'gc',36n);throw Error('gc '+g.status);}
      return {kind:'complete',outcome:outcome(v*2n)};}}};
  childDef.pin={...childDef.pin,codecManifestDigest:take(definitionManifestDigest(childDef,defaultDurableStoreLimits()))};
  const slot={key:'child',pin:childDef.pin,input:codec,output:codec};
  manifest=DurableRebindManifest.declare(r=>{r.child(slot,childDef);r.child(inner,gcDef);});
  definition.manifest=manifest;
  definition.continuations=childrenFlow(slot);
}
if(checkpoint==='native-node-first'){
  // 根先跑完一个纯固定 node，再 line-a，最后停在 line-b 内：已完成的 node 预约位于同一中断 epoch。
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  const childDef=wideChild('child','owner-child',{continuations:{finish:async(_ctx,v)=>{if(v===24n){announce({child:true});return forever();}return {kind:'complete',outcome:outcome(v*2n)};}}});
  childDef.pin={...childDef.pin,codecManifestDigest:take(definitionManifestDigest(childDef,defaultDurableStoreLimits()))};
  const slot={key:'child',pin:childDef.pin,input:codec,output:codec};
  manifest=DurableRebindManifest.declare(r=>r.child(slot,childDef));
  definition.manifest=manifest;
  const flow=childrenFlow(slot).finish;
  definition.continuations={finish:async ctx=>{
    const node=await ctx.root.node({id:'pure-node-first',goal:'pure step before children',requiredKnowledge:[],replay:'pure-read-only',
      before:()=>outcome(undefined),run:async()=>outcome(undefined),after:()=>outcome(undefined),project:()=>({effect:'none',detail:null})},
      12n,{knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true});
    if(node.status!=='COMPLETE')throw Error('node '+node.status);
    return flow(ctx);}};
}
// ---- T04a 等待场景：request 返回 wait（先持久化再发布），decide 消费已接受输入。----
const decisionCodec={id:'decision',version:1,encode:v=>({...v}),decode:v=>v&&typeof v==='object'&&'approved' in v&&'approver' in v&&typeof v.approved==='boolean'&&typeof v.approver==='string'?ok({approved:v.approved,approver:v.approver}):deny('CODEC_INVALID')};
let waitSource;
if(checkpoint==='native-wait'||checkpoint==='native-wait-resume'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  waitSource={id:'manager',pin:'manager-v1',codec:decisionCodec,verify:async()=>deny('WAIT_MISMATCH')};
  manifest=DurableRebindManifest.declare(r=>r.wait(waitSource));
  definition.manifest=manifest;
  definition.initialize=v=>({next:'request',state:v});
  definition.continuations={
    request:async(_ctx,v)=>({kind:'wait',next:'decide',state:v,businessStatus:'ASK',wait:{kind:'approval',sourceId:'manager',correlation:'raise-approval',decisionKey:'approve',inputCodecId:'decision',prompt:{ask:'approve raise',amount:v.toString()}}}),
    decide:async ctx=>{
      // 在 handler 检查点前停驻：父进程随后 SIGKILL，模拟"消费后、并入前"进程死亡。
      const input=ctx.acceptedWait(waitSource);
      if(input.kind!=='accepted'||!input.value||input.value.value.approver!=='manager-a')throw Error('acceptedWait '+JSON.stringify(input));
      announce({inHandler:true,input:input.value.value});
      return forever();
    }};
}
// T04d: 真实竞争进程的正常协作结算；IPC 仅用于有限测试屏障。
if(checkpoint==='native-control'||checkpoint==='native-control-reservation'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  definition.continuations.finish=async(_ctx,v)=>{
    const release=new Promise(resolve=>{process.once('message',resolve);process.once('disconnect',resolve);});
    announce({control:true});await release;
    return {kind:'complete',outcome:outcome(v)};
  };
}
// Existing external-job wait witness, independent owner; Host owns actual publication and verification.
if(checkpoint==='native-job-wait'){
  definition.limits={...definition.limits,maxCalls:40,maxSteps:60};definition.control=()=>widen(5000);
  waitSource={id:'inventory-job',pin:'inventory-job-v1',codec,verify:async()=>deny('WAIT_MISMATCH')};
  manifest=DurableRebindManifest.declare(r=>r.wait(waitSource));definition.manifest=manifest;
  definition.initialize=v=>({next:'request',state:v});
  definition.continuations={
    request:async(_ctx,v)=>({kind:'wait',next:'finish',state:v,businessStatus:'WAIT',wait:{kind:'external-job',sourceId:waitSource.id,correlation:'maintenance-job-1',decisionKey:'done',inputCodecId:codec.id,dueAt:Date.now(),prompt:{job:'maintenance-job-1'}}}),
    finish:async()=>{throw Error('parent owns verified continuation');}
  };
}
definition.pin.codecManifestDigest=take(definitionManifestDigest(definition,defaultDurableStoreLimits()));
const store=take(DurableClientStore.open({path,namespace:'app',storeId:'owner',declarations:manifest,policy},'open-known'));
const bound=take(store.bind(definition));
// native-wait-resume 接管的是已封印等待的既有 Run，由其分支按给定修订接管；其余模式从新建 Run（修订 0）开始。
const claimed=checkpoint==='native-wait-resume'?undefined:take(store.claimRun(bound,runId,0));
if(checkpoint==='native-control'){
  const result=take(await store.executeInitialContinuation(bound,runId,claimed));
  if(process.connected){process.send({owner,claimed:result,done:true});process.disconnect();}
  store.close();
}
if(checkpoint==='native-control-reservation'){
  const receipt=take(store.reserveRootEntry(bound,runId,claimed));
  process.send({owner,claimed:receipt.run,control:true});
  await new Promise(resolve=>process.once('disconnect',resolve));store.close();
}
if(checkpoint==='native-control'||checkpoint==='native-control-reservation')process.exitCode=0;
else if(checkpoint==='native-safe'||checkpoint==='native-unsealed'){
  const result=take(await store.executeInitialContinuation(bound,runId,claimed));
  if(checkpoint!=='native-safe') throw Error('native-unsealed unexpectedly returned');
  process.send({owner,claimed:result});
  const hold=setInterval(()=>{},1000);
  process.on('disconnect',()=>{clearInterval(hold);store.close();});
  await new Promise(()=>{});
}
const boundary=checkpoint==='checkpoint'?take(store.rootCheckpoint(bound,runId,claimed,{next:'finish',state:84n})):checkpoint==='reservation'?take(store.reserveRootEntry(bound,runId,claimed)):undefined;
if(checkpoint==='native-actor'){
  const pending=take(store.rootCheckpoint(bound,runId,claimed,{next:'finish',state:12n,
    pending:{parentId:runId,kind:'actor',declaration:actor,instanceKey:'kill-stage',input:12n,stage:'prepare'}}));
  const session=take(store.bindInitialNativeSession(bound,runId,pending.run));
  await session.run(async root=>{
    await executeDeclaredActorStage(root,pending.pending[0].id);
    throw Error('unreachable');
  },definition.completion);
  throw Error('native-actor did not reach kill barrier');
}
if(checkpoint==='native-job-wait'){
  const view=take(await store.executeInitialContinuation(bound,runId,claimed));
  if(view.phase!=='WAITING')throw Error('native-job-wait unexpectedly returned '+JSON.stringify(view));
  const release=new Promise(resolve=>{process.once('message',resolve);process.once('disconnect',resolve);});
  announce({wait:true});await release;store.close();
  if(process.connected)process.disconnect();
}
if(checkpoint==='native-wait'){
  // 等待行、检查点封印与 WAITING 已在同一事务落盘；此时尚未向任何外部发布 prompt。
  const view=take(await store.executeInitialContinuation(bound,runId,claimed));
  if(view.phase!=='WAITING')throw Error('native-wait unexpectedly returned '+JSON.stringify(view));
  announce({wait:true});
  await forever();
  throw Error('unreachable');
}
if(checkpoint==='native-wait-resume'){
  const again=take(store.claimRun(bound,runId,Number(variant)));
  const result=await store.executeInitialContinuation(bound,runId,again);
  throw Error(checkpoint+' unexpectedly returned '+JSON.stringify(result));
}
if(checkpoint==='native-child-mem'||checkpoint==='native-nested'||checkpoint==='native-node-first'){
  const result=await store.executeInitialContinuation(bound,runId,claimed);
  throw Error(checkpoint+' unexpectedly returned '+JSON.stringify(result));
}
if(checkpoint==='native-root-mem'){
  // epoch 1：memo 采集（可选）并封存检查点；同 owner 再接管进入 epoch 2；line-b 停住。
  const first=take(await store.executeInitialContinuation(bound,runId,claimed));
  const again=take(store.claimRun(bound,runId,first.revision));
  const result=await store.executeInitialContinuation(bound,runId,again);
  throw Error(checkpoint+' unexpectedly returned '+JSON.stringify(result));
}
if(checkpoint==='native-children'||checkpoint==='native-actor-reentry'||checkpoint==='native-region-reentry'){
  const result=await store.executeInitialContinuation(bound,runId,claimed);
  throw Error(checkpoint+' unexpectedly returned '+JSON.stringify(result));
}
if(checkpoint==='native-node'){
  const session=take(store.bindInitialNativeSession(bound,runId,claimed));
  await session.run(async root=>{
    await root.node({id:'pure-node-kill',goal:'kill boundary',requiredKnowledge:[],replay:'pure-read-only',
      before:()=>({status:'COMPLETE',value:undefined}),run:async()=>{
        process.send({owner,claimed:take(store.inspect(runId))});
        await new Promise(()=>{setInterval(()=>{},1000);});
        throw Error('unreachable');
      },after:()=>({status:'COMPLETE',value:undefined}),project:()=>({effect:'none',detail:null})},
      12n,{knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true});
    throw Error('unreachable');
  },definition.completion);
  throw Error('native-node did not reach kill barrier');
}
if(checkpoint==='native-call'){
  const session=take(store.bindInitialNativeSession(bound,runId,claimed));
  await session.run(async root=>{
    await root.work(7,async ()=>{
      process.send({owner,claimed:take(store.inspect(runId))});
      await new Promise(()=>{setInterval(()=>{},1000);});
      throw Error('unreachable');
    });
    throw Error('unreachable');
  },definition.completion);
  throw Error('native-call did not reach kill barrier');
}
if(checkpoint!=='native-control'&&checkpoint!=='native-control-reservation'&&checkpoint!=='native-job-wait'){
  process.send({owner,claimed:boundary?.run??claimed});
  const timer=setInterval(()=>{},1000);
  process.on('disconnect',()=>{clearInterval(timer);store.close();});
}
