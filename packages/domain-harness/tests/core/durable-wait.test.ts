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
import { DurableRebindManifest, definitionManifestDigest } from '../../src/durable-codec.js';
import { defaultDurableStoreLimits } from '../../src/durable-contract.js';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity, OwnerIncarnation, RunView, StoreOptions, TrustedHostPolicy, WaitEvent, WaitSource, WaitSpec } from '../../src/durable-contract.js';
import type { StandardJsonValue } from '../../src/standard-files.js';
import { ClientWorkflowStoreElement } from '../../src/index.js';
import { SQLiteDatabaseElement } from '@kaicreator/domain-harness';
import { BookCatalogElement } from '../../../../examples/native-domain-app/combined/book-catalog.js';
import { durableDefinitionTable } from '../../src/durable-schema.js';
import { InventoryAuthority, commandDigest } from '../../../../examples/native-domain-app/action/authority.js';
import type { ReserveCommand, Reply } from '../../../../examples/native-domain-app/action/authority.js';
import { startLocalInventoryHost } from '../../../../examples/native-domain-app/action/local-host.js';
import { assessOffers } from '../../../../examples/qualification/procurement-witness/procurement.js';
import { offers } from '../../../../examples/qualification/procurement-witness/offers.js';

// T04a：持久等待主路径（R38 P1-03）。持久化先于发布；来源在事务外验证；消费与事件原子落盘；
// 显式 resume 以同一已接受输入重入；下一次封印把事件标记为已并入。两个真实进程死亡场景覆盖
// “发布前死亡”与“消费后、handler 检查点前死亡”。

function take<T>(r:DurableReply<T>):T {if(r.kind!=='accepted')throw Error(r.code);return r.value;}
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
interface Decision{readonly approved:boolean;readonly approver:string}
const decision:DurableValueCodec<Decision>={id:'decision',version:1,encode:v=>({...v}),
  decode:v=>v&&typeof v==='object'&&'approved' in v&&'approver' in v&&typeof v.approved==='boolean'&&typeof v.approver==='string'?{kind:'accepted',value:{approved:v.approved,approver:v.approver}}:{kind:'rejected',code:'CODEC_INVALID'}};

/** 与 worker 夹具相同的身份字段；limits 放宽，使恢复后仍有剩余活动时间。 */
function definition<C extends string>(manifest:DurableRebindManifest,definitionId:string,continuations:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,C>['continuations'],initialize:(v:bigint)=>Readonly<{next:C;state:bigint}>):DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,C>{
  const d={pin:{definitionId,version:'1',packageId:'run-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:quantity.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
    input:quantity,state:quantity,output:quantity,memory:{},manifest,limits:{maxCalls:40,maxSteps:60,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:5000,maxWallMs:definitionId==='offline-inventory'?15000:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:definitionId,revisions:new Map()}})},current:()=>true}),
    completion:{goal:definitionId,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize,continuations};
  return {...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}} as unknown as DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,C>;
}
const approvalWait=(amount:bigint):WaitSpec=>({kind:'approval',sourceId:'manager',correlation:'raise-approval',decisionKey:'approve',inputCodecId:'decision',prompt:{ask:'approve raise',amount:amount.toString()}});
/** 实际审批人：只有登记的审批人身份能通过来源验证；验证结果带来源修订与非授权证据引用。 */
const approver=(allowed:ReadonlySet<string>,decisionKey='approve'):WaitSource<Decision>=>({id:'manager',pin:'manager-v1',codec:decision,verify:async event=>{
  const d=decision.decode(event.payload);
  if(d.kind!=='accepted'||!allowed.has(d.value.approver)||event.decisionKey!==decisionKey)return {kind:'rejected',code:'WAIT_MISMATCH'};
  return {kind:'accepted',value:{value:d.value,sourceRevision:'mgr:'+d.value.approver,evidenceRef:'ticket-42'}};
}});
const event=(waitId:string,revision:number,approved:boolean,who:string,correlation='raise-approval',decisionKey='approve'):WaitEvent=>({waitId,eventId:'evt-'+who,expectedRevision:revision,correlation,sourceId:'manager',decisionKey,expectedControlRevision:0,
  payload:{approved,approver:who}});
function harness(manifest:DurableRebindManifest,authorize:TrustedHostPolicy['authorize']=()=>({kind:'accepted',value:undefined})){
  const dir=mkdtempSync(join(tmpdir(),'dh-wait-')),path=join(dir,'client.sqlite');
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,stopped=false,admit=false;
  const host:TrustedHostPolicy={authorize,
    currentOwner:()=>({id:'test-owner',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    trustedNow:()=>({kind:'accepted',value:{wallMs:Date.now(),sourceId:'clock'}}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),
    confirmFormerStopped:o=>stopped&&admit&&!!former&&JSON.stringify(o)===JSON.stringify(former)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  return {path,dir,options,get known(){return known;},set known(v){known=v;},setFormer:(o:OwnerIncarnation)=>{former=o;},admit:()=>{admit=true;},exit:()=>{stopped=true;}};
}
interface Ready{owner:OwnerIncarnation;claimed:RunView;wait?:boolean;inHandler?:boolean;input?:Decision}
function killAtBarrier(mode:string,path:string,id:string,known:KnownStoreIdentity|undefined,variant?:string){
  const worker=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
  const child=fork(worker,[path,id,JSON.stringify(known),randomUUID(),mode,...(variant?[variant]:[])],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
  const exited=once(child,'exit').then(([code,signal])=>signal==='SIGKILL'||code===0);
  const ready=Promise.race([once(child,'message').then(([message])=>message as Ready),exited.then(()=>{throw Error('worker exited before kill barrier');})]);
  return {child,exited,ready};
}
interface Sql{get:(q:string,...p:unknown[])=>Record<string,unknown>|undefined;close:()=>void}
function openSql(path:string):Sql{
  const db=new DatabaseSync(path);
  return {get:(q,...p)=>db.prepare(q).get(...p as []) as Record<string,unknown>|undefined,close:()=>db.close()};
}

test('T04a: user approval wait is persisted before publication, consumed by the registered source and re-entered once with the same accepted input',async()=>{
  const approvers=new Set(['manager-a']);let decideRuns=0,verifications=0,canRead=true,revoke=false;let lastInput:Decision|undefined;
  const source:WaitSource<Decision>={id:'manager',pin:'manager-v1',codec:decision,verify:async e=>{verifications++;const result=await approver(approvers).verify(e);if(revoke)canRead=false;return result;}};
  const manifest=DurableRebindManifest.declare(r=>r.wait(source));
  const root=definition<'request'|'decide'>(manifest,'owner-catalog',{
    request:async(_ctx,v)=>({kind:'wait',next:'decide',state:v,businessStatus:'ASK',wait:approvalWait(v)}),
    decide:async(ctx,v)=>{
      decideRuns++;
      const input=ctx.acceptedWait(source);
      if(input.kind!=='accepted')return {kind:'unknown',next:'decide',state:v,reason:input.code};
      if(!input.value)return {kind:'unknown',next:'decide',state:v,reason:'no accepted input'};
      lastInput=input.value.value;
      return {kind:'complete',outcome:{status:'COMPLETE',value:input.value.value.approved?v*10n:v}};
    }},v=>({next:'request',state:v}));
  const h=harness(manifest,r=>r.action==='read'&&!canRead?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined});let store:DurableClientStore|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    const waiting=take(await store.resumeBound(b,id,created.revision));
    // 持久化先于发布：等待行、检查点封印与 WAITING 已落盘，事件尚未存在，结果尚未发布。
    assert.equal(waiting.phase,'WAITING');assert.equal(waiting.epoch,1);
    sql=openSql(h.path);
    const waitRow=()=>sql!.get('SELECT * FROM dh_wait WHERE run_id=?',id)!;
    const waitId=String(waitRow().wait_id);
    assert.equal(waitRow().state,'pending');assert.equal(waitRow().publication,'pending');assert.equal(waitRow().kind,'approval');assert.equal(waitRow().source_id,'manager');
    assert.equal(waitRow().expected_revision,waiting.revision);assert.equal(waitRow().publication_revision,waiting.revision);assert.equal(waitRow().expected_control_revision,0);
    // 持久 prompt 是规范化 WaitSpec（内层 prompt 为 JSON 字符串），必须可无损还原。
    assert.deepEqual(take(store.pendingWaitBound(b,id,waitId)).spec.prompt,{ask:'approve raise',amount:'12'});
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',id)!.n,0);
    assert.equal(sql.get("SELECT state FROM dh_reservation WHERE root_id=? AND admission_id='root:1'",id)!.state,'settled');
    assert.equal(take(store.readBoundResult(b,id)).outcome,undefined);
    // 未消费的等待不可继续：resume/claim 都拒绝，且零变更。
    assert.deepEqual(await store.resumeBound(b,id,waiting.revision),{kind:'rejected',code:'CONTROL_STOPPED'});
    assert.equal(store.claimRun(b,id,waiting.revision).kind,'rejected');
    assert.equal(waitRow().state,'pending');
    // Host 发现 prompt：有界视图、精确发布修订、到期页为空（没有 dueAt）。
    const listed=take(store.listPendingWaitsBound(b,id,10));
    assert.equal(listed.records.length,1);assert.equal(listed.complete,true);assert.equal(listed.records[0]!.waitId,waitId);
    assert.equal((listed.records[0]!.spec.prompt as {amount:string}).amount,'12');
    const view=take(store.pendingWaitBound(b,id,waitId));
    assert.equal(view.publication,'pending');assert.equal(view.phase,'pending');assert.equal(view.expectedRevision,waiting.revision);
    assert.deepEqual(take(store.listDueBound(10)),{records:[],complete:true});
    // 发布确认：精确修订、幂等；错误修订拒绝。
    const bytes=()=>Number(sql!.get('SELECT logical_payload_bytes FROM dh_meta')!.logical_payload_bytes);
    const other=take(store.bind(definition<'finish'>(manifest,'other-catalog',{finish:async(_ctx,v)=>({kind:'complete',outcome:{status:'COMPLETE',value:v}})},v=>({next:'finish',state:v}))));
    const beforeAck=bytes(),oldMarker=String(waitRow().publication);
    assert.equal(store.pendingWaitBound(other,id,waitId).kind,'rejected');
    assert.equal(store.acknowledgeWaitPublicationBound(other,id,waitId,view.publicationRevision).kind,'rejected');
    assert.equal(bytes(),beforeAck);assert.equal(waitRow().publication,oldMarker);
    assert.equal(take(store.acknowledgeWaitPublicationBound(b,id,waitId,view.publicationRevision)),undefined);
    assert.equal(bytes()-beforeAck,Buffer.byteLength(String(waitRow().publication))-Buffer.byteLength(oldMarker));

    assert.equal(take(store.acknowledgeWaitPublicationBound(b,id,waitId,view.publicationRevision)),undefined);
    assert.deepEqual(store.acknowledgeWaitPublicationBound(b,id,waitId,view.publicationRevision+1),{kind:'rejected',code:'REVISION_CONFLICT'});
    assert.equal(take(store.pendingWaitBound(b,id,waitId)).publication,'acknowledged');
    assert.equal(bytes()-beforeAck,5);
    // 拒绝路径全部在写入前止步：错来源、错关联、错修订、非登记审批人、暂停意图。
    const good=event(waitId,waiting.revision,true,'manager-a');
    assert.deepEqual(await store.resolveWaitBound(b,id,{...good,sourceId:'other'}),{kind:'rejected',code:'WAIT_MISMATCH'});
    assert.deepEqual(await store.resolveWaitBound(b,id,{...good,correlation:'other-correlation'}),{kind:'rejected',code:'WAIT_MISMATCH'});
    assert.deepEqual(await store.resolveWaitBound(b,id,{...good,expectedRevision:waiting.revision+1}),{kind:'rejected',code:'REVISION_CONFLICT'});
    assert.deepEqual(await store.resolveWaitBound(b,id,event(waitId,waiting.revision,true,'intruder')),{kind:'rejected',code:'WAIT_MISMATCH'});
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',id)!.n,0);assert.equal(waitRow().state,'pending');
    assert.equal(sql.get('SELECT revision FROM dh_runs WHERE run_id=?',id)!.revision,waiting.revision);
    // 真实审批人消费：事件身份、输入摘要、已验证载荷与来源证明原子落盘；Run 仍 WAITING。
    const beforeRead=bytes();revoke=true;
    assert.equal((await store.resolveWaitBound(b,id,good)).kind,'rejected');
    canRead=true;revoke=false;assert.equal(bytes(),beforeRead);assert.equal(waitRow().state,'pending');
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',id)!.n,0);
    const resolved=take(await store.resolveWaitBound(b,id,good));
    // 消费推进 Run 与局部修订，原检查点封印保留；事件引用新修订。
    assert.equal(resolved.phase,'WAITING');assert.equal(resolved.revision,waiting.revision+1);
    assert.equal(sql.get('SELECT revision FROM dh_runs WHERE run_id=?',id)!.revision,resolved.revision);
    assert.equal(waitRow().state,'consumed');
    const ev=sql.get('SELECT * FROM dh_events WHERE run_id=?',id)!;
    assert.equal(ev.input_revision,resolved.revision);assert.equal(ev.handler_state,'pending');assert.equal(ev.event_id,'evt-manager-a');assert.equal(ev.source_revision,'mgr:manager-a');assert.equal(ev.source_evidence_ref,'ticket-42');
    assert.deepEqual(take(decision.decode(JSON.parse(Buffer.from(ev.accepted_payload as Uint8Array).toString('utf8')) as StandardJsonValue)),{approved:true,approver:'manager-a'});
    // 重复精确摘要只做观察：不再验证、不再写入、修订不变；冲突摘要拒绝。
    const verificationsBefore=verifications;
    assert.deepEqual(await store.resolveWaitBound(b,id,good),{kind:'accepted',value:resolved});
    assert.equal(verifications,verificationsBefore);
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',id)!.n,1);
    assert.deepEqual(await store.resolveWaitBound(b,id,event(waitId,waiting.revision,false,'manager-a')),{kind:'rejected',code:'WAIT_MISMATCH'});
    // 消费后、并入前：resume 之前若进程不继续，等待仍可见为已消费未并入。
    assert.equal(take(store.listPendingWaitsBound(b,id,10)).records[0]!.phase,'consumed');
    // 显式 resume 以同一已接受输入重入一次；封印把事件标记为已并入。
    const done=take(await store.resumeBound(b,id,resolved.revision));
    assert.equal(done.phase,'SUCCEEDED');assert.equal(decideRuns,1);assert.deepEqual(lastInput,{approved:true,approver:'manager-a'});
    assert.deepEqual(take(store.readBoundResult(b,id)).outcome,{status:'COMPLETE',value:120n});
    assert.equal(sql.get('SELECT handler_state FROM dh_events WHERE run_id=?',id)!.handler_state,'incorporated');
    assert.equal(take(store.listPendingWaitsBound(b,id,10)).records.length,0);
    assert.equal(take(store.pendingWaitBound(b,id,waitId)).phase,'consumed');
    // 已并入的重复事件不再重放，终态不可推进。
    assert.deepEqual(await store.resolveWaitBound(b,id,good),{kind:'accepted',value:done});
    assert.equal(decideRuns,1);assert.equal((await store.resumeBound(b,id,done.revision)).kind,'rejected');
  }finally{sql?.close();store?.close();rmSync(h.dir,{recursive:true,force:true});}
});

test('T04a: external job wait exposes a bounded due page, refuses expired waits and keeps UNKNOWN unconsumed',async()=>{
  let verifyMode:'ok'|'unknown'='unknown';let decided:Decision|undefined;
  const source:WaitSource<Decision>={id:'manager',pin:'manager-v1',codec:decision,verify:async e=>{
    if(verifyMode==='unknown')return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    return approver(new Set(['manager-a']),'done').verify(e);
  }};
  const manifest=DurableRebindManifest.declare(r=>r.wait(source));
  const waitOf=(v:bigint,dueAt:number,expiresAt?:number):WaitSpec=>({kind:'external-job',sourceId:'manager',correlation:'job-'+v.toString(),decisionKey:'done',inputCodecId:'decision',dueAt,...(expiresAt===undefined?{}:{expiresAt}),prompt:{job:v.toString()}});
  const root=definition<'request'|'decide'>(manifest,'owner-catalog',{
    request:async(_ctx,v)=>({kind:'wait',next:'decide',state:v,businessStatus:'WAIT',wait:waitOf(v,Date.now(),v===12n?Date.now()+60:undefined)}),
    decide:async(ctx,v)=>{const input=ctx.acceptedWait(source);if(input.kind!=='accepted'||!input.value)return {kind:'unknown',next:'decide',state:v,reason:'no input'};decided=input.value.value;return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}},
    v=>({next:'request',state:v}));
  let denied:string|undefined;
  const h=harness(manifest,r=>denied!==undefined&&r.action==='read'&&r.runId===denied?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined});let store:DurableClientStore|undefined,sql:Sql|undefined;
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));
    const first=take(store.createRun(b,'job-a',12n)),second=take(store.createRun(b,'job-b',24n));
    const waitingA=take(await store.resumeBound(b,first.id,first.revision)),waitingB=take(await store.resumeBound(b,second.id,second.revision));
    assert.equal(waitingA.phase,'WAITING');assert.equal(waitingB.phase,'WAITING');
    sql=openSql(h.path);
    const waitIdA=String(sql.get('SELECT wait_id FROM dh_wait WHERE run_id=?',first.id)!.wait_id);
    // 到期页是观察而非许可：limit 1 分两页，游标不透明，记录带期望修订。
    const page1=take(store.listDueBound(1));
    assert.equal(page1.records.length,1);assert.equal(page1.complete,false);assert.ok(page1.nextCursor);
    const otherStore=take(DurableClientStore.open(h.options,'open-known'));
    try{assert.equal(otherStore.listDueBound(1,page1.nextCursor).kind,'rejected');}finally{otherStore.close();}
    const foreign=harness(manifest);let foreignStore:DurableClientStore|undefined;
    try{
      foreignStore=take(DurableClientStore.open({...foreign.options,namespace:'tenant-b',storeId:'owner-b'},'create-new'));foreign.known=foreignStore.identity;
      const fb=take(foreignStore.bind(root)),fr=take(foreignStore.createRun(fb,'job-foreign',24n));
      assert.equal(take(await foreignStore.resumeBound(fb,fr.id,fr.revision)).phase,'WAITING');
      assert.deepEqual(foreignStore.listDueBound(1,page1.nextCursor),{kind:'rejected',code:'SCOPE_DENIED'});
      assert.equal(take(foreignStore.listDueBound(1)).records[0]?.runId,fr.id);
    }finally{foreignStore?.close();rmSync(foreign.dir,{recursive:true,force:true});}
    const page2=take(store.listDueBound(1,page1.nextCursor));
    assert.equal(page2.records.length,1);assert.equal(page2.complete,true);assert.equal(page2.nextCursor,undefined);
    assert.deepEqual(new Set([page1.records[0]!.runId,page2.records[0]!.runId]),new Set([first.id,second.id]));
    assert.equal(page1.records[0]!.expectedControlRevision,0);
    const both=take(store.listDueBound(10));assert.deepEqual(both.records,[...page1.records,...page2.records]);
    assert.equal(both.complete,true);assert.equal(both.nextCursor,undefined);
    denied=page1.records[0]!.runId;
    const filtered=take(store.listDueBound(1));assert.deepEqual(filtered.records,page2.records);assert.equal(filtered.complete,true);
    denied=undefined;
    assert.deepEqual(store.listDueBound(0),{kind:'rejected',code:'INVALID_DEFINITION'});
    // 过期等待拒绝消费，零变更。
    const good=event(waitIdA,waitingA.revision,true,'manager-a','job-12','done');
    await new Promise(r=>setTimeout(r,80));
    assert.deepEqual(await store.resolveWaitBound(b,first.id,good),{kind:'rejected',code:'WAIT_EXPIRED'});
    assert.equal(sql.get('SELECT state FROM dh_wait WHERE run_id=?',first.id)!.state,'pending');
    // 来源返回 UNKNOWN：不消费、不写入；之后权威可用时同一事件可消费。
    const waitIdB=String(sql.get('SELECT wait_id FROM dh_wait WHERE run_id=?',second.id)!.wait_id);
    const jobEvent=event(waitIdB,waitingB.revision,true,'manager-a','job-24','done');
    assert.deepEqual(await store.resolveWaitBound(b,second.id,jobEvent),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.equal(sql.get('SELECT state FROM dh_wait WHERE run_id=?',second.id)!.state,'pending');
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',second.id)!.n,0);
    verifyMode='ok';
    const resolved=take(await store.resolveWaitBound(b,second.id,jobEvent));
    const done=take(await store.resumeBound(b,second.id,resolved.revision));
    assert.equal(done.phase,'SUCCEEDED');assert.deepEqual(decided,{approved:true,approver:'manager-a'});
    assert.deepEqual(take(store.readBoundResult(b,second.id)).outcome,{status:'COMPLETE',value:48n});
    // 到期页不再呈现已消费等待。
    assert.equal(take(store.listDueBound(10)).records.some(r=>r.runId===second.id),false);
  }finally{sql?.close();store?.close();rmSync(h.dir,{recursive:true,force:true});}
});

for(const barrier of ['before-publish','after-consumption'] as const)test('T04a: real process death '+barrier+' — restart finds the prompt and the same accepted input, no replay',async()=>{
  const source:WaitSource<Decision>={id:'manager',pin:'manager-v1',codec:decision,verify:approver(new Set(['manager-a'])).verify};
  const manifest=DurableRebindManifest.declare(r=>r.wait(source));
  let decideRuns=0,workerDecide:Decision|undefined,lastInput:Decision|undefined;
  const h=harness(manifest);
  const db=new SQLiteDatabaseElement(join(h.dir,'catalog.sqlite'));
  const revision='isbn13-2026-11-24',isbn='9780306406157',request={isbn,revision,quantity:12,budgetCents:20000};
  db.transaction(tx=>{
    tx.run('CREATE TABLE books (tenant TEXT,revision TEXT,isbn TEXT,resource TEXT,price INTEGER,pages INTEGER,width INTEGER)',[]);
    tx.run('CREATE TABLE editions (tenant TEXT,revision TEXT,newer TEXT,older TEXT,relation TEXT)',[]);
    tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop',revision,isbn,'book-a',1200,200,140]);
    tx.run('INSERT INTO books VALUES (?,?,?,?,?,?,?)',['shop',revision,'9780131103627','book-b',1000,210,145]);
    tx.run('INSERT INTO editions VALUES (?,?,?,?,?)',['shop',revision,isbn,'9780131103627','supersedes']);
  });
  const catalog=new BookCatalogElement(db,'shop');
  const plan=await catalog.plan(request,{maxCalls:30,maxSteps:60,maxDepth:5});
  assert.equal(plan.status,'COMPLETE');if(plan.status!=='COMPLETE')throw Error('CATALOG_PLAN');
  assert.equal(plan.value.totalCents,14400);

  const root=definition<'request'|'decide'>(manifest,'owner-catalog',{
    request:async(_ctx,v)=>({kind:'wait',next:'decide',state:v,businessStatus:'ASK',wait:approvalWait(v)}),
    decide:async(ctx,v)=>{
      decideRuns++;
      const input=ctx.acceptedWait(source);
      if(input.kind!=='accepted'||!input.value)return {kind:'unknown',next:'decide',state:v,reason:'no accepted input'};
      lastInput=input.value.value;
      assert.equal(v,BigInt(request.quantity));assert.equal(input.value.value.approved,true);
      const current=catalog.verifyCurrent(request,plan.value);assert.equal(current.status,'COMPLETE');
      if(current.status!=='COMPLETE')throw Error('CATALOG_NOT_CURRENT');
      return {kind:'complete',outcome:{status:'COMPLETE',value:BigInt(current.value.totalCents)}};
    }},v=>({next:'request',state:v}));
  let store:DurableClientStore|undefined,sql:Sql|undefined,worker:ReturnType<typeof killAtBarrier>|undefined,resumer:ReturnType<typeof killAtBarrier>|undefined;
  const settle=async(w:ReturnType<typeof killAtBarrier>|undefined)=>{if(w&&w.child.exitCode===null&&w.child.signalCode===null){const ended=once(w.child,'exit');w.child.kill('SIGKILL');await ended;}};
  try{
    store=take(DurableClientStore.open(h.options,'create-new'));h.known=store.identity;
    const b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-wait',h.path,id,h.known);
    const ready=await worker.ready;assert.equal(ready.wait,true);h.setFormer(ready.owner);
    sql=openSql(h.path);
    const waitRow=()=>sql!.get('SELECT * FROM dh_wait WHERE run_id=?',id)!;
    const waitId=String(waitRow().wait_id);
    // 发布前死亡：等待行已持久、尚未被任何 Host 确认发布；前任未证明停止前不得推进。
    assert.equal(waitRow().publication,'pending');assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',id)!.n,0);
    // 前任 owner 仍存活：接管返回 UNKNOWN 而非拒绝或接受，且零变更。
    assert.deepEqual(await store.resumeBound(b,id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
    assert.equal(worker.child.kill('SIGKILL'),true);assert.equal(await worker.exited,true);h.exit();
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));let b2=take(store.bind(root));
    // 重启后 Host 找到同一 prompt 与发布状态。
    const view=take(store.pendingWaitBound(b2,id,waitId));
    assert.equal(view.publication,'pending');assert.equal((view.spec.prompt as {amount:string}).amount,'12');
    assert.equal(take(store.acknowledgeWaitPublicationBound(b2,id,waitId,view.publicationRevision)),undefined);
    const paused=take(store.control(id,ready.claimed.controlRevision,'pause'));
    const originalEvent=event(waitId,view.expectedRevision,true,'manager-a');
    assert.equal((await store.resolveWaitBound(b2,id,{...originalEvent,expectedControlRevision:paused.controlRevision})).kind,'rejected');
    const resumed=take(store.control(id,paused.controlRevision,'resume'));
    assert.equal(resumed.phase,'WAITING');
    const current=take(store.pendingWaitBound(b2,id,waitId));
    assert.equal(current.publicationRevision,view.publicationRevision);assert.equal(current.publication,'acknowledged');
    assert.equal(take(store.acknowledgeWaitPublicationBound(b2,id,waitId,view.publicationRevision)),undefined);
    const resolved=take(await store.resolveWaitBound(b2,id,{...originalEvent,expectedControlRevision:current.expectedControlRevision}));
    assert.equal(resolved.revision,resumed.revision+1);
    assert.equal(sql.get('SELECT revision FROM '+durableDefinitionTable(b2.key)+' WHERE run_id=?',id)!.revision,resolved.revision);

    assert.equal(resolved.phase,'WAITING');assert.equal(sql.get('SELECT handler_state FROM dh_events WHERE run_id=?',id)!.handler_state,'pending');
    // 丢失成功响应后重开并提交同一原事件：只观察已持久结果，不能重复消费或再次推进修订。
    const snapshot=()=>({run:sql!.get('SELECT * FROM dh_runs WHERE run_id=?',id),
      local:sql!.get('SELECT * FROM '+durableDefinitionTable(b2.key)+' WHERE run_id=?',id),
      event:sql!.get('SELECT * FROM dh_events WHERE run_id=?',id),wait:waitRow(),meta:sql!.get('SELECT * FROM dh_meta')});
    const acceptedSnapshot=snapshot();
    take(store.close());store=take(DurableClientStore.open(h.options,'open-known'));b2=take(store.bind(root));
    assert.deepEqual(take(await store.resolveWaitBound(b2,id,{...originalEvent,expectedControlRevision:current.expectedControlRevision})),resolved);
    assert.deepEqual(snapshot(),acceptedSnapshot);

    if(barrier==='after-consumption'){
      // 消费后、handler 检查点前死亡：另一个 owner 接管并读取了同一输入，但在封印前被终止。
      h.setFormer(ready.owner);h.admit();
      resumer=killAtBarrier('native-wait-resume',h.path,id,h.known,String(resolved.revision));
      const inHandler=await resumer.ready;
      assert.equal(inHandler.inHandler,true);workerDecide=inHandler.input;
      assert.deepEqual(workerDecide,{approved:true,approver:'manager-a'});
      assert.equal(sql.get('SELECT handler_state FROM dh_events WHERE run_id=?',id)!.handler_state,'pending');
      assert.equal(resumer.child.kill('SIGKILL'),true);assert.equal(await resumer.exited,true);h.exit();
      assert.equal(decideRuns,0);
      h.setFormer(inHandler.owner);
      const recovered=take(store.claimRun(b2,id,inHandler.claimed.revision));
      assert.equal(recovered.phase,'RECOVERING');
      const done=take(await store.executeInitialContinuation(b2,id,recovered));
      assert.equal(done.phase,'SUCCEEDED');
    }else{
      h.admit();
      const done=take(await store.resumeBound(b2,id,resolved.revision));
      assert.equal(done.phase,'SUCCEEDED');
    }
    // 同一已接受输入只呈现一次：本进程的 decide 恰好运行一次，输入与（若有）死亡进程读取的完全一致，事件已并入。
    assert.equal(decideRuns,1);assert.deepEqual(lastInput,{approved:true,approver:'manager-a'});
    if(workerDecide)assert.deepEqual(lastInput,workerDecide);
    assert.deepEqual(take(store.readBoundResult(b2,id)).outcome,{status:'COMPLETE',value:14400n});
    assert.equal(sql.get('SELECT handler_state FROM dh_events WHERE run_id=?',id)!.handler_state,'incorporated');
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',id)!.n,1);
  }finally{await settle(resumer);await settle(worker);sql?.close();store?.close();db.close();rmSync(h.dir,{recursive:true,force:true});}
});


// T04c：复用真实库存 HTTP Host 与本地备件评估，验证连接不可用期间的独立业务与原始结果重连。
test('T04c: actual remote host unavailable, local parts quote completes, original job readback resumes once',async()=>{
  const principal='buyer',token='a'.repeat(64);
  const command:ReserveCommand={id:'maintenance-job-1',tenant:'shop',resource:'component',version:0,quantity:3,grant:null};
  let base='',reads=0,submits=0,localRuns=0,jobRuns=0;
  const request=async(route:'submit'|'readback'):Promise<Reply|undefined>=>{
    if(route==='submit')submits++;else reads++;
    try{
      const response=await fetch(base+'/'+route,{method:'POST',headers:{authorization:'Bearer '+token,'x-principal':principal,'content-type':'application/json'},
        body:JSON.stringify(command),redirect:'error',signal:AbortSignal.timeout(2000)});
      return response.ok?await response.json() as Reply:undefined;
    }catch{return undefined;}
  };
  const source:WaitSource<bigint>={id:'inventory-job',pin:'inventory-job-v1',codec:quantity,verify:async e=>{
    if(e.correlation!==command.id||e.decisionKey!=='done')return {kind:'rejected',code:'WAIT_MISMATCH'};
    const reply=await request('readback');
    if(!reply||reply.status!=='COMPLETE'||reply.value.id!==command.id||reply.value.digest!==commandDigest(principal,command)||reply.value.version!==command.version+1||
      !Number.isSafeInteger(reply.value.remaining)||reply.value.remaining<1)return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const v=BigInt(reply.value.remaining);
    return e.payload===v.toString()?{kind:'accepted',value:{value:v,sourceRevision:String(reply.value.version),evidenceRef:reply.value.digest}}:{kind:'rejected',code:'WAIT_MISMATCH'};
  }};
  const manifest=DurableRebindManifest.declare(r=>r.wait(source));
  const local=definition<'quote'>(manifest,'offline-parts',{
    quote:async(_ctx,v)=>{
      localRuns++;const result=assessOffers(offers,Number(v),'urgent');
      if(result.status!=='COMPLETE'||result.value.assessment.unknown.length)throw Error('LOCAL_PARTS_UNKNOWN');
      const chosen=result.value.assessment.recommended[0];
      assert.deepEqual(chosen,{id:'C',packs:2,units:6,cost:950,days:1});
      return {kind:'complete',outcome:{status:'COMPLETE',value:BigInt(chosen.cost)}};
    }
  },v=>({next:'quote',state:v}));
  const job=definition<'request'|'finish'>(manifest,'offline-inventory',{
    request:async(_ctx,v)=>({kind:'wait',next:'finish',state:v,businessStatus:'WAIT',wait:{kind:'external-job',sourceId:source.id,
      correlation:command.id,decisionKey:'done',inputCodecId:quantity.id,dueAt:Date.now(),prompt:{job:command.id}}}),
    finish:async(ctx,v)=>{
      jobRuns++;const input=take(ctx.acceptedWait(source));assert.ok(input);
      assert.equal(input.value,17n);assert.equal(v,3n);
      return {kind:'complete',outcome:{status:'COMPLETE',value:input.value}};
    }
  },v=>({next:'request',state:v}));
  const h=harness(manifest),authorityPath=join(h.dir,'authority.sqlite'),authority=new InventoryAuthority(authorityPath);
  let host:Awaited<ReturnType<typeof startLocalInventoryHost>>|undefined,store:ClientWorkflowStoreElement|undefined,sql:Sql|undefined,worker:ReturnType<typeof fork>|undefined,exited:Promise<unknown[]>|undefined;
  try{
    authority.initialize();authority.seed(command.tenant,command.resource,20,'PREAUTHORIZED');authority.allow(token,principal,command.tenant,command.resource);
    const initial=take(DurableClientStore.open(h.options,'create-new'));h.known=initial.identity;take(initial.close());
    store=take(ClientWorkflowStoreElement.open(h.options,'open-known'));
    let remote=take(store.bind(job));const run=take(await remote.start('inventory-job',3n));
    const entry=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
    worker=fork(entry,[h.path,run.id,JSON.stringify(h.known),randomUUID(),'native-job-wait'],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
    exited=once(worker,'exit');
    const ready=await Promise.race([once(worker,'message').then(([r])=>r as Ready),exited.then(()=>{throw Error('job owner exited before wait');})]);
    const waiting=ready.claimed;assert.equal(waiting.phase,'WAITING');assert.notEqual(ready.owner.processId,process.pid);h.setFormer(ready.owner);
    assert.deepEqual(await remote.resume(run.id,waiting.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
    const wait=take(remote.listPendingWaits(run.id,1)).records[0]!;
    assert.equal(wait.spec.correlation,command.id);
    assert.equal(take(store.listDue(10)).records[0]?.waitId,wait.waitId);assert.equal(reads,0);assert.equal(submits,0);
    host=await startLocalInventoryHost(authorityPath);base=host.base;
    // Host 显式发布一次已落盘的原始任务；到期页本身没有任何调度权限。
    assert.equal((await request('submit'))?.status,'COMPLETE');
    take(remote.acknowledgeWaitPublication(run.id,wait.waitId,wait.publicationRevision));
    assert.deepEqual(authority.inspect(command.tenant,command.resource),{version:1,stock:17,effects:1});
    await host.close();host=undefined;
    const e:WaitEvent={waitId:wait.waitId,eventId:'original-job-receipt',expectedRevision:wait.expectedRevision,expectedControlRevision:wait.expectedControlRevision,
      sourceId:source.id,correlation:command.id,decisionKey:'done',payload:'17'};
    sql=openSql(h.path);
    const before=sql.get('SELECT * FROM dh_wait WHERE wait_id=?',wait.waitId);
    const stored=sql.get('SELECT * FROM dh_runs WHERE run_id=?',run.id);
    assert.deepEqual(await remote.resolveWait(run.id,e),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.deepEqual(sql.get('SELECT * FROM dh_wait WHERE wait_id=?',wait.waitId),before);
    assert.deepEqual(sql.get('SELECT * FROM dh_runs WHERE run_id=?',run.id),stored);
    assert.equal(sql.get('SELECT count(*) AS n FROM dh_events WHERE run_id=?',run.id)?.n,0);
    assert.deepEqual(await remote.resume(run.id,waiting.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});assert.equal(jobRuns,0);
    const parts=take(store.bind(local)),quote=take(await parts.start('maintenance-quote',6n));
    assert.equal(take(await parts.resume(quote.id,quote.revision)).phase,'SUCCEEDED');
    assert.deepEqual(take(parts.readResult(quote.id)).outcome,{status:'COMPLETE',value:950n});
    assert.equal(localRuns,1);assert.equal(reads,1);assert.equal(submits,1);
    take(store.close());store=take(ClientWorkflowStoreElement.open(h.options,'open-known'));remote=take(store.bind(job));
    const original=take(remote.pendingWait(run.id,wait.waitId));assert.equal(original.waitId,wait.waitId);
    assert.deepEqual(await remote.resolveWait(run.id,e),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.deepEqual(sql.get('SELECT * FROM dh_wait WHERE wait_id=?',wait.waitId),before);
    const readCount=reads;assert.equal(take(store.listDue(10)).records[0]?.waitId,wait.waitId);assert.equal(reads,readCount);assert.equal(submits,1);
    const paused=take(store.control(run.id,waiting.controlRevision,'pause'));
    assert.equal((await remote.resolveWait(run.id,{...e,expectedControlRevision:paused.controlRevision})).kind,'rejected');
    const resumed=take(store.control(run.id,paused.controlRevision,'resume'));
    const current=take(remote.pendingWait(run.id,wait.waitId));assert.equal(current.publicationRevision,wait.publicationRevision);
    assert.equal(current.publication,'acknowledged');
    assert.equal((await remote.resolveWait(run.id,e)).kind,'rejected');
    const currentEvent={...e,expectedControlRevision:resumed.controlRevision};
    host=await startLocalInventoryHost(authorityPath);base=host.base;
    const accepted=take(await remote.resolveWait(run.id,currentEvent));assert.equal(accepted.phase,'WAITING');
    assert.deepEqual(await remote.resume(run.id,accepted.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
    worker.send('release');const [code,signal]=await exited;assert.equal(code,0);assert.equal(signal,null);h.exit();
    assert.deepEqual(await remote.resume(run.id,accepted.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
    h.admit();
    const done=take(await remote.resume(run.id,accepted.revision));assert.equal(done.phase,'SUCCEEDED');
    assert.deepEqual(take(remote.readResult(run.id)).outcome,{status:'COMPLETE',value:17n});
    assert.deepEqual(take(await remote.resolveWait(run.id,currentEvent)),done);
    assert.equal(jobRuns,1);assert.equal(reads,3);assert.equal(submits,1);
    assert.equal(take(store.listDue(10)).records.length,0);
    assert.deepEqual(authority.inspect(command.tenant,command.resource),{version:1,stock:17,effects:1});
  }finally{if(worker?.connected)worker.disconnect();if(exited)await exited;await host?.close();sql?.close();store?.close();authority.close();rmSync(h.dir,{recursive:true,force:true});}
});

// 真实独立 owner 与控制方。只在前任正常退出且 Host 给出精确证明后保守结清未关闭预约。
for(const mode of ['live','former-reservation'] as const)test('T04d: competing process '+mode+' control and settlement',async()=>{
  let canSettle=true;
  const manifest=DurableRebindManifest.declare(()=>{}),h=harness(manifest,r=>r.action==='settle'&&!canSettle?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined});
  let replays=0;
  const root=definition<'finish'>(manifest,'owner-catalog',{finish:async(_ctx,v)=>{replays++;return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}},v=>({next:'finish',state:v}));
  let store:ClientWorkflowStoreElement|undefined,sql:Sql|undefined,worker:ReturnType<typeof fork>|undefined,exited:Promise<unknown[]>|undefined;
  try{
    const initial=take(DurableClientStore.open(h.options,'create-new'));h.known=initial.identity;take(initial.close());
    store=take(ClientWorkflowStoreElement.open(h.options,'open-known'));
    const flow=take(store.bind(root)),created=take(await flow.start('control-owner',12n));
    const entry=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
    worker=fork(entry,[h.path,created.id,JSON.stringify(h.known),randomUUID(),mode==='live'?'native-control':'native-control-reservation'],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
    exited=once(worker,'exit');
    const ready=await Promise.race([once(worker,'message').then(([r])=>r as Ready&{control:boolean}),exited.then(()=>{throw Error('owner exited before control barrier');})]);
    assert.equal(ready.control,true);assert.notEqual(ready.owner.processId,process.pid);h.setFormer(ready.owner);
    sql=openSql(h.path);const open=()=>sql!.get("SELECT count(*) AS n FROM dh_reservation WHERE root_id=? AND state='open'",created.id)?.n;
    assert.equal(open(),1);
    assert.deepEqual(await flow.resume(created.id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
    const stopping=take(store.control(created.id,ready.claimed.controlRevision,'cancel'));assert.equal(stopping.reason,'STOP_CANCEL_REQUESTED');
    const prior=sql.get('SELECT * FROM dh_runs WHERE run_id=?',created.id);
    assert.equal(open(),1);assert.equal(stopping.phase,'RUNNING');
    assert.deepEqual(await flow.resume(created.id,stopping.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
    assert.deepEqual(sql.get('SELECT * FROM dh_runs WHERE run_id=?',created.id),prior);assert.equal(open(),1);
    if(mode==='live'){
      const done=once(worker,'message');worker.send('release');
      const [r]=await Promise.race([done,exited.then(()=>{throw Error('owner exited before result');})]);
      const result=r as Ready&{done:boolean};assert.equal(result.done,true);assert.equal(result.claimed.phase,'CANCELLED');
      const [code,signal]=await exited;assert.equal(code,0);assert.equal(signal,null);
      assert.deepEqual(take(store.inspect(created.id)),result.claimed);assert.equal(open(),0);
    }else{
      // 正常结束只留下既有入场预约，不模拟强制进程死亡，也不声称外部效果已经结清。
      worker.disconnect();const [code,signal]=await exited;assert.equal(code,0);assert.equal(signal,null);h.exit();
      assert.deepEqual(await flow.resume(created.id,stopping.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(sql.get('SELECT * FROM dh_runs WHERE run_id=?',created.id),prior);assert.equal(open(),1);
      const before=JSON.parse(String(prior?.budget_json)).remaining;
      h.admit();canSettle=false;
      assert.deepEqual(await flow.resume(created.id,stopping.revision),{kind:'rejected',code:'SCOPE_DENIED'});
      assert.deepEqual(sql.get('SELECT * FROM dh_runs WHERE run_id=?',created.id),prior);assert.equal(open(),1);
      canSettle=true;
      const settled=take(await flow.resume(created.id,stopping.revision));assert.equal(settled.phase,'CANCELLED');assert.equal(settled.epoch,2);assert.equal(open(),0);
      assert.equal(sql.get("SELECT state FROM dh_reservation WHERE root_id=? AND admission_id='root:1'",created.id)?.state,'spent');
      const after=JSON.parse(String(sql.get('SELECT budget_json FROM dh_runs WHERE run_id=?',created.id)?.budget_json)).remaining;
      assert.equal(after.activeMs,before.activeMs);assert.equal(after.calls,before.calls);assert.equal(after.steps,before.steps);assert.equal(after.work,before.work);
    }
    assert.equal(replays,0);const terminal=take(store.inspect(created.id));
    assert.equal(terminal.phase,'CANCELLED');assert.equal(take(flow.readResult(created.id)).outcome,undefined);
    assert.equal((await flow.resume(created.id,terminal.revision)).kind,'rejected');
  }finally{
    if(worker?.connected)worker.disconnect();
    if(exited)await exited;
    sql?.close();store?.close();rmSync(h.dir,{recursive:true,force:true});
  }
});
