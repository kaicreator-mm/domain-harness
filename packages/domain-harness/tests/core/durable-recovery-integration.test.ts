import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fork } from 'node:child_process';
import { once } from 'node:events';
import { randomUUID } from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { DatabaseSync } from '@photostructure/sqlite';
import { DurableClientStore } from '../../src/durable-store.js';
import { prepareLiveRegion, interruptedOccurrences, matchesSafeHistory } from '../../src/durable-admission.js';
import { DurableRebindManifest, definitionManifestDigest } from '../../src/durable-codec.js';
import { defaultDurableStoreLimits } from '../../src/durable-contract.js';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity, MemoryField, OwnerIncarnation, RunView, StoreOptions, TrustedHostPolicy } from '../../src/durable-contract.js';

// T03e：中断 occurrence 重入的负向边界（R139 P2-02/P3-01）。每个场景都是真实 fork 进程在 kill 屏障处被 SIGKILL，
// Host 证明前任停止后接管；断言的是 fail-closed 与零变更。

function take<T>(r:DurableReply<T>):T {if(r.kind!=='accepted')throw Error(r.code);return r.value;}
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
type Plain<C extends string>=DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,C>;
type WithMemory<C extends string>=DurableWorkflowDefinition<bigint,{plan:bigint},bigint,bigint,C>;
type Slot={key:string;pin:Plain<string>['pin'];input:DurableValueCodec<bigint>;output:DurableValueCodec<bigint>};
const empty=DurableRebindManifest.declare(()=>{});

// 与 worker 夹具完全相同的身份字段：limits 放宽为 40/60，活动时间 5000ms，使崩溃后仍有剩余预算。
// memory 对象参与定义 digest：无 Memory 的定义必须保持 `{}`，不能补占位字段。
function base(manifest:DurableRebindManifest,definitionId:string,fields:Record<never,never>|{plan:MemoryField<bigint>}){
  const d={pin:{definitionId,version:'1',packageId:'run-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:quantity.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
    input:quantity,state:quantity,output:quantity,memory:fields,manifest,limits:{maxCalls:40,maxSteps:60,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:5000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:definitionId,revisions:new Map()}})},current:()=>true}),
    completion:{goal:definitionId,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:(v:bigint)=>({next:'finish',state:v}),
    continuations:{finish:async(_ctx:unknown,v:bigint)=>({kind:'complete' as const,outcome:{status:'COMPLETE' as const,value:v}})}};
  return {...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
}
const memoryField=(definitionId:string):MemoryField<bigint>=>({codec:quantity,scopes:['workflow'],maxEntries:2,retentionMs:1000,confirm:c=>{
  const source=c.provenance[0];
  return source?.sourceId===definitionId+'-authority'&&c.origin==='authority'?
    {kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};}});
const plain=<C extends string>(manifest:DurableRebindManifest,definitionId:string)=>base(manifest,definitionId,{}) as unknown as Plain<C>;
const withMemory=<C extends string>(manifest:DurableRebindManifest,definitionId:string)=>base(manifest,definitionId,{plan:memoryField(definitionId)}) as unknown as WithMemory<C>;
const childSlot=(child:Plain<'finish'>|WithMemory<'finish'>):Slot=>({key:'child',pin:child.pin,input:quantity,output:quantity});

interface Row{[column:string]:unknown}
interface Sql{all:(sql:string,...p:unknown[])=>Row[];get:(sql:string,...p:unknown[])=>Row|undefined;close:()=>void}
function openSql(path:string):Sql{
  const db=new DatabaseSync(path);
  return {all:(q,...p)=>db.prepare(q).all(...p as []) as Row[],get:(q,...p)=>db.prepare(q).get(...p as []) as Row|undefined,close:()=>db.close()};
}
const snapshot=(sql:Sql,id:string)=>({
  runs:sql.all('SELECT * FROM dh_runs WHERE root_id=? ORDER BY run_id',id),
  res:sql.all('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id',id),
  occ:sql.all('SELECT * FROM dh_occurrences WHERE root_id=? ORDER BY occurrence_id',id),
});

interface Ready{owner:OwnerIncarnation;claimed:RunView}
interface Kill{child:ReturnType<typeof fork>;exited:Promise<boolean>;ready:Promise<Ready>}
function killAtBarrier(mode:string,path:string,id:string,known:KnownStoreIdentity|undefined,variant?:string):Kill{
  const worker=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
  const child=fork(worker,[path,id,JSON.stringify(known),randomUUID(),mode,...(variant?[variant]:[])],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
  const exited=once(child,'exit').then(([code,signal])=>signal==='SIGKILL'||code===0);
  const ready=Promise.race([once(child,'message').then(([message])=>message as Ready),exited.then(()=>{throw Error('worker exited before kill barrier');})]);
  return {child,exited,ready};
}
/** Host 只在观察到进程退出且测试显式放行后证明前任停止；denyId 模拟撤回某个 occurrence 的 dispatch 权限。 */
function harness(manifest:DurableRebindManifest){
  const dir=mkdtempSync(join(tmpdir(),'dh-recovery-')),path=join(dir,'client.sqlite');
  let known:KnownStoreIdentity|undefined,denyId:string|undefined,former:OwnerIncarnation|undefined,stopped=false,allowed=false;
  const host:TrustedHostPolicy={authorize:r=>r.action==='dispatch'&&denyId!==undefined&&r.runId===denyId?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'test-owner',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'clock'}}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),
    confirmFormerStopped:o=>stopped&&allowed&&!!former&&JSON.stringify(o)===JSON.stringify(former)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  return {path,dir,options,
    get known(){return known;},set known(v){known=v;},
    get denyId(){return denyId;},set denyId(v){denyId=v;},
    setFormer:(o:OwnerIncarnation)=>{former=o;},admit:()=>{allowed=true;},exit:()=>{stopped=true;}};
}
async function cleanup(worker:Kill|undefined,sql:Sql|undefined,store:DurableClientStore|undefined,dir:string){
  if(worker&&worker.child.exitCode===null&&worker.child.signalCode===null){const ended=once(worker.child,'exit');worker.child.kill('SIGKILL');await ended;}
  sql?.close();store?.close();rmSync(dir,{recursive:true,force:true});
}

test('T03e negative: a pending child that captured unsealed local Memory before the crash is not re-entered (fail closed, zero mutation)',async()=>{
  const runs:bigint[]=[];
  const child:WithMemory<'finish'>={...withMemory(empty,'owner-child'),continuations:{finish:async(_ctx,v)=>{runs.push(v);return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const slot=childSlot(child);
  const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
  const root:WithMemory<'finish'>={...withMemory(manifest,'owner-catalog'),continuations:{finish:async(ctx)=>{
    const a=await ctx.child(slot,'line-a',12n),b=await ctx.child(slot,'line-b',24n);
    return {kind:'complete',outcome:{status:'COMPLETE',value:(a.status==='COMPLETE'?a.value:0n)+(b.status==='COMPLETE'?b.value:0n)}};}}};
  const h=harness(manifest);let store:DurableClientStore|undefined,worker:Kill|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root)),childBound=take(store.bind(child));
    const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-child-mem',h.path,id,h.known);
    const ready=await worker.ready;h.setFormer(ready.owner);
    sql=openSql(h.path);
    const pendingId=String(snapshot(sql,id).runs.find(r=>r.parent_id===id&&r.phase==='RUNNING')!.run_id);
    // 前置条件：待接续子实例持有从未被接受封印的本地 Memory。
    assert.equal(sql.get('SELECT memory_revision FROM dh_wf_'+childBound.key+' WHERE run_id=?',pendingId)!.memory_revision,1);
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_memory_locator WHERE local_run_id=?',pendingId)!.n,1);
    assert.equal(worker.child.kill('SIGKILL'),true);h.exit();assert.equal(await worker.exited,true);
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));const b2=take(store.bind(root));
    h.admit();
    const beforeResume=snapshot(sql,id);assert.deepEqual(await store.resumeBound(b2,id,ready.claimed.revision),{kind:'rejected',code:'CONTROL_STOPPED'});assert.deepEqual(snapshot(sql,id),beforeResume);
    const recovered=take(store.claimRun(b2,id,ready.claimed.revision));
    assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,2);
    const afterClaim=snapshot(sql,id);
    assert.deepEqual(await store.executeInitialContinuation(b2,id,recovered),{kind:'rejected',code:'CONTROL_STOPPED'});
    assert.deepEqual(runs,[]);assert.deepEqual(snapshot(sql,id),afterClaim);
    assert.equal(take(store.readBoundResult(b2,id)).outcome,undefined);
  }finally{await cleanup(worker,sql,store,h.dir);}
});

test('T03e negative: an in-flight nested descendant blocks crossing the interrupted epoch (fail closed, zero mutation)',async()=>{
  const gcRuns:number[]=[];
  const gc:Plain<'finish'>={...plain(empty,'owner-grandchild'),continuations:{finish:async()=>{gcRuns.push(1);return {kind:'complete',outcome:{status:'COMPLETE',value:36n}};}}};
  const inner:Slot={key:'inner',pin:gc.pin,input:quantity,output:quantity};
  const parentManifest=DurableRebindManifest.declare(r=>r.child(inner,gc));
  const child:Plain<'finish'>={...plain(parentManifest,'owner-child'),continuations:{finish:async(ctx,v)=>{if(v===24n){const g=await ctx.child(inner,'gc',36n);throw Error('gc '+g.status);}return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const slot=childSlot(child);
  const manifest=DurableRebindManifest.declare(r=>{r.child(slot,child);r.child(inner,gc);});
  const root:Plain<'finish'>={...plain(manifest,'owner-catalog'),continuations:{finish:async(ctx)=>{
    const a=await ctx.child(slot,'line-a',12n),b=await ctx.child(slot,'line-b',24n);
    return {kind:'complete',outcome:{status:'COMPLETE',value:(a.status==='COMPLETE'?a.value:0n)+(b.status==='COMPLETE'?b.value:0n)}};}}};
  const h=harness(manifest);let store:DurableClientStore|undefined,worker:Kill|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-nested',h.path,id,h.known);
    const ready=await worker.ready;h.setFormer(ready.owner);
    sql=openSql(h.path);
    const before=snapshot(sql,id);
    // 前置条件：root → line-b（RUNNING）→ grandchild（RUNNING，在途）。
    assert.equal(before.runs.filter(r=>r.phase==='SUCCEEDED').length,1);
    assert.equal(before.runs.filter(r=>r.phase==='RUNNING').length,3);
    assert.equal(before.res.filter(r=>r.state==='open'&&String(r.admission_id).startsWith('child-entry:')).length,2);
    assert.equal(worker.child.kill('SIGKILL'),true);h.exit();assert.equal(await worker.exited,true);
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));const b2=take(store.bind(root));
    h.admit();
    const beforeResume=snapshot(sql,id);assert.deepEqual(await store.resumeBound(b2,id,ready.claimed.revision),{kind:'rejected',code:'CONTROL_STOPPED'});assert.deepEqual(snapshot(sql,id),beforeResume);
    const recovered=take(store.claimRun(b2,id,ready.claimed.revision));
    assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,2);
    const afterClaim=snapshot(sql,id);
    assert.equal(afterClaim.res.filter(r=>r.state==='open').length,0);
    assert.deepEqual(await store.executeInitialContinuation(b2,id,recovered),{kind:'rejected',code:'CONTROL_STOPPED'});
    assert.deepEqual(gcRuns,[]);assert.deepEqual(snapshot(sql,id),afterClaim);
    assert.equal(take(store.readBoundResult(b2,id)).outcome,undefined);
  }finally{await cleanup(worker,sql,store,h.dir);}
});

for(const variant of ['nocapture','capture'] as const)test('T03e: root local Memory '+(variant==='capture'?'sealed by a real checkpoint still blocks':'absence allows')+' re-entry of the pending child after a checkpoint-sealed epoch',async()=>{
  const runs:bigint[]=[],memoRuns:number[]=[];
  const child:WithMemory<'finish'>={...withMemory(empty,'owner-child'),continuations:{finish:async(_ctx,v)=>{runs.push(v);return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const slot=childSlot(child);
  const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
  // continuation 名参与定义 digest：新增 memo 后必须重算 pin。
  const rootBase=withMemory<'memo'|'finish'>(manifest,'owner-catalog');
  const rootPre:WithMemory<'memo'|'finish'>={...rootBase,initialize:v=>({next:'memo',state:v}),continuations:{
    memo:async(_ctx,v)=>{memoRuns.push(1);return {kind:'checkpoint',next:'finish',state:v};},
    finish:async(ctx)=>{
      const a=await ctx.child(slot,'line-a',12n),b=await ctx.child(slot,'line-b',24n);
      return {kind:'complete',outcome:{status:'COMPLETE',value:(a.status==='COMPLETE'?a.value:0n)+(b.status==='COMPLETE'?b.value:0n)}};}}};
  const root:WithMemory<'memo'|'finish'>={...rootPre,pin:{...rootPre.pin,codecManifestDigest:take(definitionManifestDigest(rootPre,defaultDurableStoreLimits()))}};
  const h=harness(manifest);let store:DurableClientStore|undefined,worker:Kill|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-root-mem',h.path,id,h.known,variant);
    const ready=await worker.ready;h.setFormer(ready.owner);
    sql=openSql(h.path);
    // 前置条件：kill 发生在 epoch 2；epoch 1 由真实安全检查点封印。
    assert.equal(ready.claimed.epoch,2);
    const seal=JSON.parse(String(sql.get("SELECT charge_json FROM dh_reservation WHERE admission_id='root:1'")!.charge_json)) as {checkpoint:{digest:string}};
    assert.ok(seal.checkpoint&&/^[0-9a-f]{64}$/.test(seal.checkpoint.digest));
    assert.equal(sql.get('SELECT memory_revision FROM dh_wf_'+b.key+' WHERE run_id=?',id)!.memory_revision,variant==='capture'?1:0);
    assert.equal(worker.child.kill('SIGKILL'),true);h.exit();assert.equal(await worker.exited,true);
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));const b2=take(store.bind(root));
    h.admit();
    if(variant==='capture'){const beforeResume=snapshot(sql,id);assert.deepEqual(await store.resumeBound(b2,id,ready.claimed.revision),{kind:'rejected',code:'CONTROL_STOPPED'});assert.deepEqual(snapshot(sql,id),beforeResume);}
    const recovered=take(store.claimRun(b2,id,ready.claimed.revision));
    assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,3);
    const afterClaim=snapshot(sql,id);
    const resumed=await store.executeInitialContinuation(b2,id,recovered);
    if(variant==='nocapture'){
      // 对照：相同 epoch 与 kill 点，仅缺少根 Memory，则正常重入并完成。
      assert.equal(resumed.kind,'accepted');if(resumed.kind==='accepted')assert.equal(resumed.value.phase,'SUCCEEDED');
      assert.deepEqual(runs,[24n]);assert.deepEqual(take(store.readBoundResult(b2,id)).outcome,{status:'COMPLETE',value:72n});
    }else{
      // 声明的边界：根只要持有本地 Memory（即便已被检查点封印）就不可重入。
      assert.deepEqual(resumed,{kind:'rejected',code:'CONTROL_STOPPED'});
      assert.deepEqual(runs,[]);assert.deepEqual(memoRuns,[]);assert.deepEqual(snapshot(sql,id),afterClaim);
      assert.equal(take(store.readBoundResult(b2,id)).outcome,undefined);
    }
  }finally{await cleanup(worker,sql,store,h.dir);}
});

for(const probe of ['input-mismatch','permission-withdrawn','permission-restored'] as const)test(probe==='permission-restored'?'T03e: public resume can recover after a refused permission check without an empty epoch':'T03e negative: re-entry refuses '+(probe==='input-mismatch'?'a different input for the same instance key':'a withdrawn dispatch permission')+' (no new instance, epoch-1 rows untouched)',async()=>{
  const runs:bigint[]=[];let secondStatus:string|undefined,secondCode:string|undefined,rootRuns=0;
  const child:Plain<'finish'>={...plain(empty,'owner-child'),continuations:{finish:async(_ctx,v)=>{runs.push(v);return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const slot=childSlot(child);
  const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
  const root:Plain<'finish'>={...plain(manifest,'owner-catalog'),continuations:{finish:async(ctx)=>{
    rootRuns++;
    const a=await ctx.child(slot,'line-a',12n);if(a.status!=='COMPLETE')throw Error('line-a '+a.status);assert.equal(a.value,24n);
    // line-a 按身份复用；line-b 是中断的 occurrence。恢复中的父要么对同一实例键给出不同输入，要么 Host 撤回其 dispatch 权限。
    const b=await ctx.child(slot,'line-b',probe==='input-mismatch'?36n:24n);
    secondStatus=b.status;secondCode=b.status==='COMPLETE'?undefined:b.reason.code;
    return {kind:'complete',outcome:{status:'COMPLETE',value:a.value+(b.status==='COMPLETE'?b.value:0n)}};}}};
  const h=harness(manifest);let store:DurableClientStore|undefined,worker:Kill|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-children',h.path,id,h.known);
    const ready=await worker.ready;h.setFormer(ready.owner);
    sql=openSql(h.path);
    const before=snapshot(sql,id),pendingId=String(before.runs.find(r=>r.parent_id===id&&r.phase==='RUNNING')!.run_id);
    if(probe!=='input-mismatch')h.denyId=pendingId;
    assert.equal(worker.child.kill('SIGKILL'),true);h.exit();assert.equal(await worker.exited,true);
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));const b2=take(store.bind(root));
    h.admit();
    if(probe!=='input-mismatch'){
      const beforeResume=snapshot(sql,id);
      assert.deepEqual(await store.resumeBound(b2,id,ready.claimed.revision),{kind:'rejected',code:'SCOPE_DENIED'});
      assert.deepEqual(snapshot(sql,id),beforeResume);
      if(probe==='permission-restored'){
        h.denyId=undefined;
        const finished=take(await store.resumeBound(b2,id,ready.claimed.revision));
        assert.equal(finished.phase,'SUCCEEDED');assert.equal(finished.epoch,2);
        assert.deepEqual(runs,[24n]);assert.equal(rootRuns,1);
        assert.deepEqual(take(store.readBoundResult(b2,id)).outcome,{status:'COMPLETE',value:72n});
        assert.deepEqual(snapshot(sql,id).runs.find(r=>r.run_id!==pendingId&&r.parent_id===id),before.runs.find(r=>r.run_id!==pendingId&&r.parent_id===id));
        return;
      }
    }
    const recovered=take(store.claimRun(b2,id,ready.claimed.revision));
    const afterClaim=snapshot(sql,id);
    const resumed=await store.executeInitialContinuation(b2,id,recovered);
    assert.notEqual(resumed.kind,'accepted');assert.equal(rootRuns,1);assert.notEqual(secondStatus,'COMPLETE');
    if(probe==='input-mismatch'){
      // 同实例键不同输入摘要：不得铸造新实例，也不得重入。
      assert.equal(secondCode,'WORKFLOW_DURABLE_ADMISSION');assert.deepEqual(runs,[]);assert.equal(afterClaim.occ.length,3);
    }else assert.deepEqual(runs,[]);
    const after=snapshot(sql,id);
    assert.deepEqual(after.occ,afterClaim.occ);
    assert.deepEqual(after.runs.filter(r=>r.parent_id===id),afterClaim.runs.filter(r=>r.parent_id===id));
    assert.deepEqual(after.res.filter(r=>Number(r.epoch)===1),afterClaim.res.filter(r=>Number(r.epoch)===1));
    assert.equal(take(store.readBoundResult(b2,id)).outcome,undefined);
  }finally{await cleanup(worker,sql,store,h.dir);}
});

test('T03e declared bound: a completed pure fixed root node in the interrupted epoch blocks re-entry of the pending child (fail closed, zero mutation)',async()=>{
  const runs:bigint[]=[];
  const child:Plain<'finish'>={...plain(empty,'owner-child'),continuations:{finish:async(_ctx,v)=>{runs.push(v);return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const slot=childSlot(child);
  const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
  const root:Plain<'finish'>={...plain(manifest,'owner-catalog'),continuations:{finish:async(ctx)=>{
    const a=await ctx.child(slot,'line-a',12n),b=await ctx.child(slot,'line-b',24n);
    return {kind:'complete',outcome:{status:'COMPLETE',value:(a.status==='COMPLETE'?a.value:0n)+(b.status==='COMPLETE'?b.value:0n)}};}}};
  const h=harness(manifest);let store:DurableClientStore|undefined,worker:Kill|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-node-first',h.path,id,h.known);
    const ready=await worker.ready;h.setFormer(ready.owner);
    sql=openSql(h.path);
    const before=snapshot(sql,id);
    // 前置条件：根固定 node 在同一中断 epoch 1 内、先于 line-a/line-b 完成。
    const nodeRows=before.res.filter(r=>String(r.admission_id).startsWith('node:1:'));
    assert.equal(nodeRows.length,1);assert.ok(['settled','spent'].includes(String(nodeRows[0]!.state)));
    const orderOf=(r:Row)=>Number(String(r.admission_id).split(':')[2]);
    assert.ok(orderOf(nodeRows[0]!)<Math.min(...before.res.filter(r=>Number(r.epoch)===1&&String(r.admission_id).startsWith('child-entry:')).map(orderOf)));
    assert.equal(worker.child.kill('SIGKILL'),true);h.exit();assert.equal(await worker.exited,true);
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));const b2=take(store.bind(root));
    h.admit();
    const beforeResume=snapshot(sql,id);assert.deepEqual(await store.resumeBound(b2,id,ready.claimed.revision),{kind:'rejected',code:'CONTROL_STOPPED'});assert.deepEqual(snapshot(sql,id),beforeResume);
    const recovered=take(store.claimRun(b2,id,ready.claimed.revision));
    assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,2);
    const afterClaim=snapshot(sql,id);
    // 声明的边界（R139 P3-01）：已完成的固定 node 预约不在可跨越集合内，与 spent call 的处理不同。
    assert.deepEqual(await store.executeInitialContinuation(b2,id,recovered),{kind:'rejected',code:'CONTROL_STOPPED'});
    assert.deepEqual(runs,[]);assert.deepEqual(snapshot(sql,id),afterClaim);
  }finally{await cleanup(worker,sql,store,h.dir);}
});

// 准入函数使用实际资源账本形状；单独钉住条件分支，再由原有 Region 实机重入测试验证正常路径。
test('T03e Region re-entry refuses another open occurrence and duplicate current entry',()=>{
  type Ledger=Parameters<typeof prepareLiveRegion>[2];
  type Row=Parameters<typeof prepareLiveRegion>[0];
  const charge={calls:1,steps:1,work:1,activeScopes:1},owner='owner',root='root',id='region';
  const row:Row={run_id:root,root_id:root,scope_id:'app',parent_id:null,def_key:'def',request_key:'request',input_digest:'input',
    revision:8,control_revision:0,epoch:2,owner_incarnation:owner,phase:'RECOVERING',stop_intent:'none',deadline_ms:null,last_trusted_ms:1000,
    budget_json:'{}',initial_policy_revision:0,initial_policy_digest:'policy',initial_policy_json:'{}',delivery:'pending'};
  const native={maxCalls:20,maxSteps:20,maxWork:1000,maxEvents:100,maxActiveScopes:4};
  const entry=(admission_id:string,occurrence_id:string,epoch:number,state:'open'|'spent')=>({admission_id,occurrence_id,epoch,state,
    owner_incarnation:owner,charge_json:'{}',active_reserved_ms:0,charge,model_profile_pin:null,model_protocol:null,
    model_body_digest:null,model_dependency_stamp:null,model_policy_digest:null,model_dispatch_state:null});
  const ledger:Ledger={clockSource:'clock',charge,chargeJson:'{}',remaining:{calls:15,steps:15,work:900,events:90,activeScopes:2,activeMs:1000,modelCalls:0,modelRetries:0},
    history:[entry('root:2',root,2,'open'),entry('region-live:1:3',id,1,'spent')],
    regions:new Map([[id,{id,maxWork:1000,charge,frameCost:1,live:true,pinDigest:'pin',inputDigest:'input',projection:'projection'}]]),
    locals:new Map([[id,900]]),actors:new Map(),children:new Map()};
  const limits=defaultDurableStoreLimits();
  assert.equal(prepareLiveRegion(row,native,ledger,limits,id,charge).kind,'accepted');
  const competing={...ledger,history:[...ledger.history,entry('child-entry:2:8','child',2,'open')]};
  assert.deepEqual(prepareLiveRegion(row,native,competing,limits,id,charge),{kind:'rejected',code:'CONTROL_STOPPED'});
  const duplicate={...ledger,history:[...ledger.history,entry('region-live:2:8',id,2,'open')]};
  assert.deepEqual(prepareLiveRegion(row,native,duplicate,limits,id,charge),{kind:'rejected',code:'CONTROL_STOPPED'});
});

test('T05c recovery: unsealed model dispatch never becomes a wait or ordinary occurrence replay',()=>{
  type Ledger=Parameters<typeof interruptedOccurrences>[0];
  const charge={calls:1,steps:1,work:50000,activeScopes:1};
  const ordinary={admission_id:'root:1',occurrence_id:'root',epoch:1,state:'spent' as const,
    owner_incarnation:'owner',charge_json:'{}',active_reserved_ms:0,charge,model_profile_pin:null,model_protocol:null,
    model_body_digest:null,model_dependency_stamp:null,model_policy_digest:null,model_dispatch_state:null};
  const call={...ordinary,admission_id:'call:1:2'};
  const ledger:Ledger={clockSource:'clock',charge,chargeJson:'{}',remaining:{calls:15,steps:15,work:900,events:90,activeScopes:2,activeMs:1000,modelCalls:1,modelRetries:0},
    history:[ordinary,call],regions:new Map(),locals:new Map(),actors:new Map(),children:new Map()};
  assert.deepEqual(interruptedOccurrences(ledger,1,true),['wait']);
  for(const state of ['possibly-dispatched','unknown','observed'] as const){
    const attempt={...call,admission_id:'model:1:3',model_dispatch_state:state,model_protocol:'openai-chat',
      model_profile_pin:'a'.repeat(64),model_body_digest:'b'.repeat(64),model_dependency_stamp:'c'.repeat(64),model_policy_digest:'d'.repeat(64)};
    const interrupted={...ledger,history:[ordinary,call,attempt]};
    assert.equal(interruptedOccurrences(interrupted,1,true),undefined);
    assert.equal(matchesSafeHistory(interrupted,1,true),false);
  }
});
