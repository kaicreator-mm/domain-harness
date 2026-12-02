import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { DurableClientStore } from '../../src/durable-store.js';
import { DurableRebindManifest, definitionManifestDigest, canonicalDurableJson, durableDigest } from '../../src/durable-codec.js';
import type { BoundDefinition } from '../../src/durable-codec.js';
import { decodeRootCheckpoint, decodeRootCheckpointProjection, encodeRootCheckpoint, encodeOccurrenceOutputProjection, validateCheckpointProjection, validatePendingClosure, encodeTerminalResultProjection, decodeTerminalResultProjection } from '../../src/durable-checkpoint.js';
import type { SQLiteTransaction, SQLiteScalar } from '../../src/standard-sqlite.js';
import { defaultDurableStoreLimits } from '../../src/durable-contract.js';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, StoreOptions, KnownStoreIdentity, TrustedHostPolicy } from '../../src/durable-contract.js';

function take<T>(r:DurableReply<T>):T {
  if (r.kind!=='accepted') throw Error(r.code);
  return r.value;
}
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
const deadline:DurableValueCodec<Date>={id:'deadline',version:1,encode:v=>v.toISOString(),
  decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};

function definition<T>(id:string,codec:DurableValueCodec<T>,manifest:DurableRebindManifest,initialize:(input:T)=>T):DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'> {
  const d:DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'>={
    pin:{definitionId:id,version:'1',packageId:'run-fixtures',packageDigest:'a'.repeat(64),
      schemaVersion:1,codecId:codec.id,codecVersion:1,codecManifestDigest:'0'.repeat(64)},
    input:codec,state:codec,output:codec,memory:{},manifest,limits:{maxCalls:10,maxSteps:15,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true}),
    completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'finish',state:initialize(v)}),
    continuations:{finish:async(_ctx,v)=>({kind:'complete',outcome:{status:'COMPLETE',value:v}})},
  };
  return {...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
}
function policy(known:()=>KnownStoreIdentity|undefined, now:()=>number, canRead:()=>boolean=()=>true):TrustedHostPolicy {
  return {authorize:r=>r.action==='read'&&!canRead()?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'test-owner',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known())?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    trustedNow:()=>({kind:'accepted',value:{wallMs:now(),sourceId:'clock'}}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),
    confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'})};
}
test('T01c: atomic root and typed local state, exact duplicate, policy and input conflict',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,now=1000,initializations=0,canRead=true;
  const catalog=definition('catalog',quantity,manifest,v=>{initializations++;return v*2n;});
  const maintenance=definition('maintenance',deadline,manifest,v=>new Date(v.getTime()+1000));
  const options:StoreOptions={path,namespace:'app',storeId:'test',declarations:manifest,policy:policy(()=>known,()=>now,()=>canRead)};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const a=take(store.bind(catalog)),b=take(store.bind(maintenance));
    const one=take(store.createRun(a,'order-1',12n));
    const two=take(store.createRun(b,'repair-1',new Date('2027-01-01T00:00:00Z')));
    assert.equal(one.phase,'CREATED');assert.equal(one.id,one.rootId);assert.notEqual(one.id,two.id);
    assert.equal(initializations,1);
    now=2000;
    assert.deepEqual(take(store.createRun(a,'order-1',12n)),one);
    assert.equal(initializations,1);
    assert.equal(store.createRun(a,'order-1',13n).kind,'rejected');
    assert.equal(store.createRun(a,'order-1',12n,{maxRecordBytes:32768}).kind,'rejected');
    assert.equal(store.createRun(b,'order-1',new Date()).kind,'rejected');
    assert.equal(store.createRun({...a},'forged',12n).kind,'rejected');
    assert.equal(store.inspectBoundRun(b,one.id).kind,'rejected');
    canRead=false;
    assert.equal(store.inspectBoundRun(a,one.id).kind,'rejected');
    assert.equal(store.createRun(a,'order-1',12n).kind,'rejected');
    canRead=true;
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      const row=raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(one.id);
      assert.equal(row?.deadline_ms,6000);assert.equal(row?.last_trusted_ms,1000);
      assert.equal(row?.owner_incarnation,null);
      assert.equal(row?.initial_policy_revision,0);
      const budget=JSON.parse(String(row?.budget_json)) as {rootId:string;remaining:{calls:number;steps:number}};
      assert.equal(budget.rootId,one.rootId);
      assert.equal(budget.remaining.calls,10);assert.equal(budget.remaining.steps,15);
      const local=raw.prepare('SELECT checkpoint FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      assert.equal((JSON.parse(Buffer.from(local?.checkpoint as Uint8Array).toString()) as {stateJson:string}).stateJson,'"24"');
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,2);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,2);
    } finally {raw.close();}
    store.close();
    store=take(DurableClientStore.open(options,'open-known'));
    assert.deepEqual(take(store.inspect(one.id)),one);
    assert.deepEqual(take(store.inspect(two.id)),two);
    assert.equal(store.inspect('unknown-id').kind,'rejected');
    const reopened=take(store.bind(catalog));
    assert.deepEqual(take(store.createRun(reopened,'order-1',12n)),one);
    assert.equal(initializations,1);
    assert.equal(store.createRun(a,'different',12n).kind,'rejected');
    take(store.configureLimits(0,{maxRuns:2000}));
    known=store.identity;
    assert.equal(store.createRun(reopened,'order-1',12n).kind,'rejected');
    const fresh=take(store.bind(catalog));
    assert.equal(store.createRun(fresh,'order-1',12n).kind,'rejected');
    assert.equal(take(store.inspectBoundRun(fresh,one.id)).id,one.id);
    assert.equal(take(store.inspect(one.id)).id,one.id);
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
test('T01c: actual failed initializer and scoped capacity leave no partial run rows',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-fail-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const bad=definition('bad',quantity,manifest,()=>{throw Error('fault');});
  const good=definition('good',quantity,manifest,v=>v);
  const options:StoreOptions={path,namespace:'app',storeId:'test',declarations:manifest,policy:policy(()=>undefined,()=>1000),limits:{maxRuns:1}};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));
    const a=take(store.bind(bad)),b=take(store.bind(good));
    assert.equal(store.createRun(a,'bad',1n).kind,'rejected');
    const one=take(store.createRun(b,'one',1n));
    assert.equal(store.createRun(b,'two',2n).kind,'rejected');
    assert.equal(take(store.createRun(b,'one',1n)).id,one.id);
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_wf_'+a.key).get()?.n,0);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_wf_'+b.key).get()?.n,1);
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { fileURLToPath } from 'node:url';
import { readFileSync } from 'node:fs';
const execute=promisify(execFile);
test('T01c: two actual OS processes race the same creation request; one atomic root and checkpoint',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-race-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  try {
    const seed=take(DurableClientStore.open({path,namespace:'app',storeId:'race',declarations:manifest,
      policy:policy(()=>undefined,()=>1000),limits:{busyTimeoutMs:2000}},'create-new'));
    const identity=seed.identity;take(seed.close());
    const worker=fileURLToPath(new URL('../fixtures/durable-run-creation-worker.mjs',import.meta.url));
    const jobs=await Promise.allSettled(['a','b'].map(side=>execute(process.execPath,[worker,path,dir,side,JSON.stringify(identity)],{timeout:25000})));
    const result=jobs.map(j=>{if(j.status==='rejected')throw j.reason;return JSON.parse(j.value.stdout.trim()) as {id:string;pid:number;key:string;phase:string};});
    const [a,b]=result;
    assert.ok(a&&b);
    assert.notEqual(a.pid,b.pid);assert.equal(a.id,b.id);assert.equal(a.key,b.key);assert.equal(a.phase,'CREATED');
    assert.equal(readFileSync(join(dir,'ready-a'),'utf8'),String(a.pid));
    assert.equal(readFileSync(join(dir,'ready-b'),'utf8'),String(b.pid));
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_runs').get()?.n,1);
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,1);
      const local=raw.prepare('SELECT checkpoint FROM dh_wf_'+a.key+' WHERE run_id=?').get(a.id);
      assert.equal((JSON.parse(Buffer.from(local?.checkpoint as Uint8Array).toString()) as {stateJson:string}).stateJson,'"46"');
    } finally {raw.close();}
  } finally {rmSync(dir,{recursive:true,force:true});}
});

import { fork } from 'node:child_process';
import { once } from 'node:events';
import { randomUUID } from 'node:crypto';
import type { OwnerIncarnation, RunView } from '../../src/durable-contract.js';
test('T01c: live former owner denied; actual child exit permits only RECOVERING with new epoch',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-owner-race-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('owner-catalog',quantity,manifest,v=>v);
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,observedExit=false;
  let nowOffset=0;
  const host:TrustedHostPolicy={...policy(()=>known,()=>Date.now()+nowOffset),
    confirmFormerStopped:o=>observedExit&&!!former&&JSON.stringify(o)===JSON.stringify(former)?
      {kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  let store:DurableClientStore|undefined,child:ReturnType<typeof fork>|undefined;
  try {
    store=take(DurableClientStore.open({path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}},'create-new'));
    known=store.identity;
    const b=take(store.bind(catalog));
    const created=take(store.createRun(b,'owner-request',12n));
    const nonce=randomUUID();
    const worker=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
    child=fork(worker,[path,created.id,JSON.stringify(known),nonce],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
    const actual=child;
    const exited=once(actual,'exit').then(([code,signal])=>{observedExit=signal==='SIGKILL'||code===0;return {code,signal};});
    const ready=await Promise.race([
      once(actual,'message').then(([message])=>message as {owner:OwnerIncarnation;claimed:RunView}),
      exited.then(()=>{throw Error('child exited before claiming');}),
    ]);
    former=ready.owner;
    assert.equal(former.processId,actual.pid);assert.equal(former.incarnationNonce,nonce);
    assert.equal(ready.claimed.phase,'RUNNING');assert.equal(ready.claimed.epoch,1);
    assert.equal(observedExit,false);assert.equal(actual.exitCode,null);
    assert.equal(store.claimRun(b,created.id,0).kind,'rejected');
    const live=store.claimRun(b,created.id,1);
    assert.deepEqual(live,{kind:'unknown',code:'OWNER_UNPROVEN'});
    assert.equal(take(store.inspectBoundRun(b,created.id)).epoch,1);
    const raw=new DatabaseSync(path,{readOnly:true});
    let originalBudget:unknown;
    try {originalBudget=raw.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(created.id)?.budget_json;}
    finally {raw.close();}
    assert.equal(actual.kill('SIGKILL'),true);
    await exited;
    assert.equal(observedExit,true);
    nowOffset=-10000;
    assert.deepEqual(store.claimRun(b,created.id,1),{kind:'unknown',code:'CLOCK_UNPROVEN'});
    nowOffset=0;
    const recovered=take(store.claimRun(b,created.id,1));
    assert.equal(recovered.id,created.id);assert.equal(recovered.epoch,2);
    assert.equal(recovered.revision,2);assert.equal(recovered.phase,'RECOVERING');
    assert.equal(store.claimRun(b,created.id,1).kind,'rejected');
    assert.deepEqual(store.claimRun(b,created.id,2),{kind:'rejected',code:'OWNER_BUSY'});
    const check=new DatabaseSync(path,{readOnly:true});
    try {
      assert.equal(check.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(created.id)?.budget_json,originalBudget);
      assert.equal(check.prepare('SELECT revision FROM dh_wf_'+b.key+' WHERE run_id=?').get(created.id)?.revision,2);
      assert.equal(check.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
    } finally {check.close();}
  } finally {
    if(child&&child.exitCode===null&&child.signalCode===null){const ended=once(child,'exit');child.kill('SIGKILL');await ended;}
    store?.close();rmSync(dir,{recursive:true,force:true});
  }
});
test('T03a: actual process termination preserves a typed noninitial root boundary, not initial state or business success',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-root-checkpoint-kill-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('owner-catalog',quantity,manifest,v=>v);
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,stopped=false;
  const host:TrustedHostPolicy={...policy(()=>known,()=>Date.now()),confirmFormerStopped:o=>stopped&&!!former&&JSON.stringify(o)===JSON.stringify(former)?
    {kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  let store:DurableClientStore|undefined,child:ReturnType<typeof fork>|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let b=take(store.bind(catalog));
    const created=take(store.createRun(b,'order',12n));
    const worker=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
    child=fork(worker,[path,created.id,JSON.stringify(known),randomUUID(),'checkpoint'],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
    const actual=child;
    const exited=once(actual,'exit').then(([code,signal])=>{stopped=signal==='SIGKILL'||code===0;});
    const ready=await Promise.race([once(actual,'message').then(([message])=>message as {owner:OwnerIncarnation;claimed:RunView}),
      exited.then(()=>{throw Error('child exited before checkpoint');})]);
    former=ready.owner;assert.equal(ready.claimed.revision,2);assert.equal(ready.claimed.epoch,1);
    assert.deepEqual(store.rootCheckpoint(b,created.id,ready.claimed),{kind:'rejected',code:'STALE_EPOCH'});
    assert.deepEqual(store.claimRun(b,created.id,2),{kind:'unknown',code:'OWNER_UNPROVEN'});
    assert.equal(actual.kill('SIGKILL'),true);await exited;assert.equal(stopped,true);
    take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(catalog));
    const recovered=take(store.claimRun(b,created.id,2));
    assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,2);assert.equal(recovered.revision,3);
    const read=take(store.rootCheckpoint(b,created.id,recovered));
    assert.equal(read.checkpoint.state,84n);assert.equal(read.checkpoint.next,'finish');assert.equal(read.checkpoint.occurrenceRevision,1);
    assert.deepEqual(store.rootCheckpoint(b,created.id,ready.claimed,{next:'finish',state:100n}),{kind:'rejected',code:'STALE_EPOCH'});
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      const row=raw.prepare('SELECT outcome_json,result_revision,delivery,budget_json FROM dh_runs WHERE run_id=?').get(created.id);
      assert.equal(row?.outcome_json,null);assert.equal(row?.result_revision,null);assert.equal(row?.delivery,'pending');
      assert.equal((JSON.parse(String(row?.budget_json)) as {remaining:{calls:number}}).remaining.calls,10);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
    } finally {raw.close();}
  } finally {
    if(child&&child.exitCode===null&&child.signalCode===null){const ended=once(child,'exit');child.kill('SIGKILL');await ended;}
    store?.close();rmSync(dir,{recursive:true,force:true});
  }
});

test('T01c: real SQLite local insert fault rolls back already inserted root and accounting',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-atomic-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('atomic-catalog',quantity,manifest,v=>v);
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open({path,namespace:'app',storeId:'fault',declarations:manifest,policy:policy(()=>undefined,()=>1000)},'create-new'));
    const bound=take(store.bind(catalog));
    const raw=new DatabaseSync(path);
    try {
      const meta=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      // Controlled test-only fault: trigger executes after root insert and aborts the local row statement.
      raw.exec("CREATE TRIGGER local_insert_fault BEFORE INSERT ON dh_wf_"+bound.key+" BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
      assert.equal(store.createRun(bound,'atomic-request',7n).kind,'rejected');
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,0);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_wf_'+bound.key).get()?.n,0);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),meta);
      raw.exec('DROP TRIGGER local_insert_fault');
      raw.exec("CREATE TRIGGER occurrence_insert_fault BEFORE INSERT ON dh_occurrences BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
      assert.equal(store.createRun(bound,'atomic-request',7n).kind,'rejected');
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,0);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_wf_'+bound.key).get()?.n,0);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_occurrences').get()?.n,0);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),meta);
      raw.exec('DROP TRIGGER occurrence_insert_fault');
      assert.equal(take(store.createRun(bound,'atomic-request',7n)).phase,'CREATED');
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
test('T01d foundation: authorized status and bounded opaque pages after reopen, no foreign row disclosure',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-page-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('page-catalog',quantity,manifest,v=>v);
  const maintenance=definition('page-maintenance',deadline,manifest,v=>v);
  let known:KnownStoreIdentity|undefined,denied:string|undefined;
  const host:TrustedHostPolicy={...policy(()=>known,()=>1000),
    authorize:r=>r.action==='read'&&r.runId===denied&&denied!==undefined?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined}};
  const options:StoreOptions={path,namespace:'app',storeId:'page',declarations:manifest,policy:host};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const a=take(store.bind(catalog)),b=take(store.bind(maintenance));
    const one=take(store.createRun(a,'order',1n)),two=take(store.createRun(b,'maintenance',new Date('2027-01-01T00:00:00Z')));
    const ids=[one.id,two.id].sort();
    store.close();store=take(DurableClientStore.open(options,'open-known'));
    assert.equal(take(store.inspect(one.id)).pin.codecId,quantity.id);
    assert.equal(take(store.inspect(two.id)).pin.codecId,deadline.id);
    assert.equal(store.list(101).kind,'rejected');
    const first=take(store.list(1));assert.equal(first.records[0]?.id,ids[0]);
    assert.ok(first.nextCursor);assert.notEqual(first.nextCursor,ids[0]);
    assert.equal(store.list(1,'forged').kind,'rejected');
    denied=ids[1];
    assert.deepEqual(store.list(1,first.nextCursor),{kind:'rejected',code:'SCOPE_DENIED'});
    assert.deepEqual(store.list(2),{kind:'rejected',code:'SCOPE_DENIED'});
    assert.deepEqual(store.inspect(ids[1]!),{kind:'rejected',code:'SCOPE_DENIED'});
    denied=undefined;
    const second=take(store.list(1,first.nextCursor));assert.equal(second.records[0]?.id,ids[1]);
    assert.ok(second.nextCursor);
    assert.equal(store.list(1,first.nextCursor).kind,'rejected');
    const end=take(store.list(1,second.nextCursor));assert.equal(end.complete,true);assert.deepEqual(end.records,[]);
    const old=take(store.list(1));assert.ok(old.nextCursor);
    take(store.configureLimits(0,{maxRuns:2000}));known=store.identity;
    assert.equal(store.list(1,old.nextCursor).kind,'rejected');
    assert.equal(take(store.inspect(one.id)).id,one.id);
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
test('T01d foundation: native managed control rejection occurs before durable root creation',()=>{
  const manifest=DurableRebindManifest.declare(()=>{});
  const base=definition('native-control',quantity,manifest,v=>v);
  const invalid={...base,control:()=>{const c=base.control();return {...c,knowledge:{...c.knowledge,maxItems:4097}};}};
  const store=take(DurableClientStore.open({path:':memory:',namespace:'app',storeId:'native',declarations:manifest,policy:policy(()=>undefined,()=>1000)},'create-new'));
  try {
    const bound=take(store.bind(invalid));
    assert.deepEqual(store.createRun(bound,'invalid-native-control',1n),{kind:'rejected',code:'INVALID_DEFINITION'});
    assert.deepEqual(take(store.list(10)).records,[]);
  } finally {store.close();}
});

test('T01c: pinned run limits intersect a changed store policy without resetting budget or deadline',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-policy-intersect-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('pinned-catalog',quantity,manifest,v=>v);
  let known:KnownStoreIdentity|undefined;
  let now=1000;
  const options:StoreOptions={path,namespace:'app',storeId:'pinned',declarations:manifest,policy:policy(()=>known,()=>now)};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const original=take(store.bind(catalog));
    const one=take(store.createRun(original,'narrowed',5n,{maxReturnItems:10,maxRecordBytes:32768}));
    const two=take(store.createRun(original,'expired',6n));
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      const sql='SELECT initial_policy_revision,initial_policy_json,initial_policy_digest,budget_json,deadline_ms FROM dh_runs WHERE run_id=?';
      const before=raw.prepare(sql).get(one.id);
      take(store.configureLimits(0,{maxRuns:2000,maxRecordBytes:131072}));known=store.identity;
      assert.equal(store.claimRun(original,one.id,0).kind,'rejected');
      const fresh=take(store.bind(catalog));
      assert.equal(store.createRun(fresh,'narrowed',5n,{maxReturnItems:10,maxRecordBytes:32768}).kind,'rejected');
      assert.equal(take(store.claimRun(fresh,one.id,0)).epoch,1);
      assert.deepEqual(raw.prepare(sql).get(one.id),before);
      now=7000;
      assert.deepEqual(store.claimRun(fresh,two.id,0),{kind:'rejected',code:'DEADLINE_EXPIRED'});
      assert.equal(take(store.inspect(two.id)).epoch,0);
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T01b: real physical limit lowering preserves old root and denies growth until authorized increase',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-physical-quota-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('physical-catalog',quantity,manifest,v=>v);
  const maintenance=definition('physical-maintenance',deadline,manifest,v=>v);
  let known:KnownStoreIdentity|undefined;
  const options:StoreOptions={path,namespace:'app',storeId:'physical',declarations:manifest,policy:policy(()=>known,()=>1000)};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const original=take(store.bind(catalog));
    const one=take(store.createRun(original,'first',8n));
    const reduced=take(store.configureLimits(0,{maxRecordBytes:32768,maxCheckpointBytes:65536,maxLocalMemoryBytes:65536,
      maxPayloadBytes:131072,maxPhysicalBytes:131072}));
    assert.equal(reduced.revision,1);known=store.identity;
    const fresh=take(store.bind(catalog));
    assert.deepEqual(take(store.inspect(one.id)),one);
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      const before=raw.prepare('SELECT subject_count,logical_payload_bytes FROM dh_meta').get();
      assert.deepEqual(store.createRun(fresh,'blocked',9n),{kind:'rejected',code:'BOUND_EXCEEDED'});
      assert.deepEqual(store.bind(maintenance),{kind:'rejected',code:'BOUND_EXCEEDED'});
      assert.deepEqual(raw.prepare('SELECT subject_count,logical_payload_bytes FROM dh_meta').get(),before);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_definitions').get()?.n,1);
    } finally {raw.close();}
    store.close();store=take(DurableClientStore.open(options,'open-known'));
    assert.equal(take(store.inspect(one.id)).id,one.id);
    take(store.configureLimits(1,{maxPayloadBytes:268435456,maxPhysicalBytes:536870912}));known=store.identity;
    const restored=take(store.bind(catalog));
    assert.equal(take(store.createRun(restored,'blocked',9n)).phase,'CREATED');
    assert.equal(take(store.list(10)).records.length,2);
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T01b: actual competing SQLite write lock refuses creation without partial data and allows retry',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-busy-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('busy-catalog',quantity,manifest,v=>v);
  const options:StoreOptions={path,namespace:'app',storeId:'busy',declarations:manifest,policy:policy(()=>undefined,()=>1000),
    limits:{busyTimeoutMs:10}};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));
    const bound=take(store.bind(catalog));
    const raw=new DatabaseSync(path);
    try {
      raw.exec('BEGIN IMMEDIATE');
      assert.deepEqual(store.createRun(bound,'blocked',9n),{kind:'rejected',code:'STORE_BUSY'});
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,0);
      raw.exec('ROLLBACK');
      assert.equal(take(store.createRun(bound,'blocked',9n)).phase,'CREATED');
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T01d: same native completion validation rejects invalid durable definitions before any initializer',()=>{
  const manifest=DurableRebindManifest.declare(()=>{});
  let initializations=0;
  const base=definition('native-completion',quantity,manifest,v=>{initializations++;return v;});
  const bad={...base,completion:{...base.completion,requiredKnowledge:[{key:'inventory',accepts:['authority' as const]}]}};
  const badPin={...bad,pin:{...bad.pin,codecManifestDigest:take(definitionManifestDigest(bad,defaultDurableStoreLimits()))}};
  const store=take(DurableClientStore.open({path:':memory:',namespace:'app',storeId:'completion',declarations:manifest,policy:policy(()=>undefined,()=>1000)},'create-new'));
  try {
    const bound=take(store.bind(badPin));
    assert.deepEqual(store.createRun(bound,'invalid-completion',1n),{kind:'rejected',code:'INVALID_DEFINITION'});
    assert.equal(initializations,0);
    assert.deepEqual(take(store.list(10)).records,[]);
  } finally {store.close();}
});

test('T01b: exact logical payload accounting agrees with independent SQLite column measurement',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-run-logical-accounting-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const catalog=definition('account-catalog',quantity,manifest,v=>v);
  let known:KnownStoreIdentity|undefined;
  let now=1000;
  const options:StoreOptions={path,namespace:'app',storeId:'accounting',declarations:manifest,policy:policy(()=>known,()=>now)};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const bound=take(store.bind(catalog));
    const first=take(store.createRun(bound,'request-中文',11n));
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      const check=()=>{
        const measure=(table:string,cols:string[])=>{
          // Independent SQL byte-length witness; control counters in dh_meta are not payload.
          const expression=cols.map(c=>'coalesce(length(CAST('+c+' AS BLOB)),0)').join('+');
          return Number(raw.prepare('SELECT coalesce(sum('+expression+'),0) AS n FROM '+table).get()?.n);
        };
        const expected=measure('dh_meta',['store_id','namespace','manifest_digest','policy_digest','policy_json'])+
          measure('dh_definitions',['def_key','pin_digest','package_id','package_digest','definition_id','definition_version','schema_version','codec_manifest','physical_name','pin_json'])+
          measure('dh_runs',['run_id','scope_id','root_id','parent_id','def_key','request_key','input_digest','revision','control_revision','epoch','owner_incarnation','phase','stop_intent','deadline_ms','last_trusted_ms','budget_json','initial_policy_revision','initial_policy_digest','initial_policy_json','outcome_json','result_revision','delivery'])+
          measure('dh_wf_'+bound.key,['run_id','scope_id','def_key','revision','memory_revision','continuation','checkpoint','local_memory'])+
          measure('dh_occurrences',['root_id','occurrence_id','parent_occurrence','declaration_key','instance_key','pin_digest','input_digest','status','payload','revision']);
        assert.equal(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes,expected);
      };
      check();
      now=2000;
      assert.equal(take(store.claimRun(bound,first.id,0)).epoch,1);check();
      take(store.configureLimits(0,{maxRuns:2000}));known=store.identity;check();
      const fresh=take(store.bind(catalog));
      take(store.createRun(fresh,'second',12n));check();
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T01d: native root preflight rejects insufficient budget before initializer and persists the actual charge plan',()=>{
  const manifest=DurableRebindManifest.declare(()=>{});
  let initialized=0;
  const base=definition('root-budget',quantity,manifest,v=>{initialized++;return v;});
  const short={...base,control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxWork:100}};}};
  const store=take(DurableClientStore.open({path:':memory:',namespace:'app',storeId:'root-budget',declarations:manifest,policy:policy(()=>undefined,()=>1000)},'create-new'));
  try {
    const bad=take(store.bind(short));
    assert.deepEqual(store.createRun(bad,'short',1n),{kind:'rejected',code:'BUDGET_EXHAUSTED'});
    assert.equal(initialized,0);
    assert.deepEqual(take(store.list(10)).records,[]);
    const good=take(store.bind(base));
    assert.equal(take(store.createRun(good,'enough',1n)).phase,'CREATED');
    assert.equal(initialized,1);
  } finally {store.close();}
});

test('T01c/d: current native root profile cannot silently replace the persisted root plan at claim',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-native-plan-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const base=definition('root-plan',quantity,manifest,v=>v);
  let maxWork=1000000;
  const d={...base,control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxWork}};}};
  const store=take(DurableClientStore.open({path,namespace:'app',storeId:'root-plan',declarations:manifest,policy:policy(()=>undefined,()=>1000)},'create-new'));
  try {
    const bound=take(store.bind(d)),run=take(store.createRun(bound,'root',1n));
    maxWork=2000000;
    assert.deepEqual(store.claimRun(bound,run.id,0),{kind:'rejected',code:'PIN_MISMATCH'});
    assert.deepEqual(take(store.inspect(run.id)),run);
    maxWork=1000000;
    const raw=new DatabaseSync(path);
    try {
      const before=String(raw.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(run.id)?.budget_json);
      const budget=JSON.parse(before) as {native:{rootCharge:{work:number}};remaining:{work:number}};
      assert.ok(budget.native.rootCharge.work>100);
      budget.remaining.work++;
      raw.prepare('UPDATE dh_runs SET budget_json=? WHERE run_id=?').run(JSON.stringify(budget),run.id);
      assert.deepEqual(store.claimRun(bound,run.id,0),{kind:'rejected',code:'PIN_MISMATCH'});
      assert.equal(take(store.inspect(run.id)).epoch,0);
      raw.prepare('UPDATE dh_runs SET budget_json=? WHERE run_id=?').run(before,run.id);
      assert.equal(take(store.claimRun(bound,run.id,0)).epoch,1);
      assert.equal(raw.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(run.id)?.budget_json,before);
    } finally {raw.close();}
  } finally {store.close();rmSync(dir,{recursive:true,force:true});}
});

test('T01b: elapsed local and page operation gates reject before durable mutation or partial disclosure',()=>{
  const manifest=DurableRebindManifest.declare(()=>{});
  const dir=mkdtempSync(join(tmpdir(),'dh-time-gates-'));
  const path=join(dir,'client.sqlite');
  let slow=false,known:KnownStoreIdentity|undefined;
  const pause=()=>{Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,70);};
  const base=definition('time-catalog',quantity,manifest,v=>{if(slow)pause();return v;});
  const host:TrustedHostPolicy={...policy(()=>known,()=>1000),authorize:r=>{
    if(slow&&r.action==='read'&&r.runId)pause();
    return {kind:'accepted',value:undefined};
  }};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open({path,namespace:'app',storeId:'time',declarations:manifest,policy:host,
      limits:{pageOperationMs:30}},'create-new'));known=store.identity;
    const b=take(store.bind(base));
    const one=take(store.createRun(b,'ok',1n));
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      slow=true;
      assert.deepEqual(store.createRun(b,'slow',2n,{localOperationMs:30}),{kind:'rejected',code:'BOUND_EXCEEDED'});
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,1);
      assert.deepEqual(store.list(10),{kind:'rejected',code:'BOUND_EXCEEDED'});
      slow=false;
      assert.equal(take(store.list(10)).records[0]?.id,one.id);
      assert.equal(take(store.createRun(b,'slow',2n)).phase,'CREATED');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03a initial boundary: typed current definition, exact root and continuation, corruption denies claim without mutation',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-checkpoint-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  let now=1000,expireDuringDecode=false;
  const catalog=definition('checkpoint-catalog',{...quantity,decode:v=>{if(expireDuringDecode)now=6000;return quantity.decode(v);}},manifest,v=>v*2n);
  const maintenance=definition('checkpoint-repair',deadline,manifest,v=>new Date(v.getTime()+1000));
  let known:KnownStoreIdentity|undefined;
  const options:StoreOptions={path,namespace:'app',storeId:'checkpoint',declarations:manifest,policy:policy(()=>known,()=>now)};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let a=take(store.bind(catalog)),b=take(store.bind(maintenance));
    const first=take(store.createRun(a,'order',12n)),other=take(store.createRun(a,'other',13n));
    const repair=take(store.createRun(b,'repair',new Date('2027-01-01T00:00:00Z')));
    take(store.close());store=take(DurableClientStore.open(options,'open-known'));
    a=take(store.bind(catalog));b=take(store.bind(maintenance));
    const raw=new DatabaseSync(path);
    try {
      const table='dh_wf_'+a.key,read=(id:string)=>raw.prepare('SELECT checkpoint,continuation FROM '+table+' WHERE run_id=?').get(id)!;
      const original=read(first.id),foreign=read(other.id);
      const checkpoint=JSON.parse(Buffer.from(original.checkpoint as Uint8Array).toString()) as Record<string,unknown>;
      assert.equal(checkpoint.rootId,first.id);assert.equal(checkpoint.definitionKey,a.key);
      assert.equal(checkpoint.stateJson,'"24"');assert.deepEqual(checkpoint.occurrences,[{id:first.id,revision:0}]);assert.deepEqual(checkpoint.obligations,[]);
      const write=(value:Uint8Array,next='finish')=>raw.prepare('UPDATE '+table+' SET checkpoint=?,continuation=? WHERE run_id=?').run(value,next,first.id);
      const state=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(first.id),meta:raw.prepare('SELECT * FROM dh_meta').get()});
      const mutate=(delta:Record<string,unknown>)=>Buffer.from(JSON.stringify({...checkpoint,...delta},Object.keys({...checkpoint,...delta}).sort()));
      const corruptions=[foreign.checkpoint as Uint8Array,mutate({definitionKey:b.key}),mutate({continuation:'missing'}),
        mutate({stateJson:'"not-bigint"'}),mutate({requestDigest:'0'.repeat(64)}),mutate({graphRevision:1}),mutate({obligations:['unproved']}),Buffer.from([0xff])];
      for(const blob of corruptions){
        write(blob);const before=state();assert.equal(store.claimRun(a,first.id,0).kind,'rejected');assert.deepEqual(state(),before);
      }
      write(original.checkpoint as Uint8Array,'missing');const before=state();
      assert.equal(store.claimRun(a,first.id,0).kind,'rejected');assert.deepEqual(state(),before);
      write(original.checkpoint as Uint8Array);
      const anchor=raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=?').get(first.id)!;
      assert.equal(anchor.occurrence_id,first.id);assert.equal(anchor.parent_occurrence,null);
      assert.equal(anchor.status,'pending');assert.equal(anchor.pin_digest,a.key);
      assert.equal(anchor.revision,0);assert.equal(anchor.input_digest,state().run?.input_digest);
      assert.equal(Object.hasOwn(JSON.parse(Buffer.from(anchor.payload as Uint8Array).toString()) as object,'stateJson'),false);
      for(const [column,wrong] of [['pin_digest',b.key],['input_digest','0'.repeat(64)],['status','accepted'],['revision',1],['payload',Buffer.from('{}')]] as const){
        raw.prepare('UPDATE dh_occurrences SET '+column+'=? WHERE root_id=?').run(wrong,first.id);
        const before=state();assert.equal(store.claimRun(a,first.id,0).kind,'rejected');assert.deepEqual(state(),before);
        raw.prepare('UPDATE dh_occurrences SET '+column+'=? WHERE root_id=?').run(anchor[column],first.id);
      }
      raw.prepare('INSERT INTO dh_occurrences VALUES(?,?,?,?,?,?,?,?,?,?)').run(first.id,'extra',first.id,'undeclared','x',a.key,anchor.input_digest,'pending',Buffer.from('{}'),0);
      const beforeExtra=state();assert.equal(store.claimRun(a,first.id,0).kind,'rejected');assert.deepEqual(state(),beforeExtra);
      raw.prepare('DELETE FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').run(first.id,'extra');
      raw.prepare('DELETE FROM dh_occurrences WHERE root_id=?').run(first.id);
      const beforeMissing=state();assert.equal(store.claimRun(a,first.id,0).kind,'rejected');assert.deepEqual(state(),beforeMissing);
      raw.prepare('INSERT INTO dh_occurrences VALUES(?,?,?,?,?,?,?,?,?,?)').run(anchor.root_id,anchor.occurrence_id,anchor.parent_occurrence,anchor.declaration_key,anchor.instance_key,anchor.pin_digest,anchor.input_digest,anchor.status,anchor.payload,anchor.revision);
      const beforeExpiry=state();expireDuringDecode=true;
      assert.deepEqual(store.claimRun(a,first.id,0),{kind:'rejected',code:'DEADLINE_EXPIRED'});assert.deepEqual(state(),beforeExpiry);
      expireDuringDecode=false;now=1000;
      assert.equal(take(store.claimRun(a,first.id,0)).phase,'RUNNING');
      assert.equal(take(store.claimRun(b,repair.id,0)).phase,'RUNNING');
      assert.equal(take(store.inspect(other.id)).phase,'CREATED');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});


test('T03a root data-only publication: actual two typed domains, exact CAS, current authority, rollback and codec rebind',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-root-publication-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,now=1000,permit=true;
  const catalog=definition('root-data-catalog',quantity,manifest,v=>v*2n);
  const repair=definition('root-data-repair',deadline,manifest,v=>new Date(v.getTime()+1000));
  const host:TrustedHostPolicy={...policy(()=>known,()=>now),authorize:r=>r.action==='advance'&&!permit?
    {kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined}};
  const options:StoreOptions={path,namespace:'app',storeId:'data-checkpoint',declarations:manifest,policy:host};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let a=take(store.bind(catalog)),b=take(store.bind(repair));
    const one=take(store.createRun(a,'order',12n)),two=take(store.createRun(b,'repair',new Date('2027-01-01T00:00:00Z')));
    assert.equal(store.rootCheckpoint(a,one.id,one,{next:'finish',state:84n}).kind,'rejected');
    const owned=take(store.claimRun(a,one.id,0)),ownedRepair=take(store.claimRun(b,two.id,0));
    assert.equal(take(store.rootCheckpoint(a,one.id,owned)).checkpoint.state,24n);
    const raw=new DatabaseSync(path);
    try {
      const table='dh_wf_'+a.key, snapshot=()=>({runs:raw.prepare('SELECT * FROM dh_runs ORDER BY run_id').all(),
        local:raw.prepare('SELECT * FROM '+table).all(),repair:raw.prepare('SELECT * FROM dh_wf_'+b.key).all(),
        occurrences:raw.prepare('SELECT * FROM dh_occurrences ORDER BY root_id,occurrence_id').all(),meta:raw.prepare('SELECT * FROM dh_meta').get()});
      const before=snapshot();
      assert.deepEqual(store.rootCheckpoint(a,one.id,{...owned,epoch:0},{next:'finish',state:84n}),{kind:'rejected',code:'STALE_EPOCH'});
      assert.deepEqual(store.rootCheckpoint(a,one.id,{...owned,controlRevision:1},{next:'finish',state:84n}),{kind:'rejected',code:'REVISION_CONFLICT'});
      assert.equal(store.rootCheckpoint(b,one.id,owned).kind,'rejected');
      assert.equal(store.rootCheckpoint(a,one.id,owned,{next:'absent' as 'finish',state:84n}).kind,'rejected');
      assert.equal(store.rootCheckpoint(a,one.id,owned,{next:'finish',state:-1n}).kind,'rejected');
      permit=false;assert.equal(store.rootCheckpoint(a,one.id,owned,{next:'finish',state:84n}).kind,'rejected');permit=true;
      assert.deepEqual(snapshot(),before);
      raw.exec("CREATE TRIGGER checkpoint_occurrence_fault BEFORE UPDATE ON dh_occurrences BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
      assert.equal(store.rootCheckpoint(a,one.id,owned,{next:'finish',state:84n}).kind,'rejected');assert.deepEqual(snapshot(),before);
      raw.exec('DROP TRIGGER checkpoint_occurrence_fault');
      now=2000;
      const saved=take(store.rootCheckpoint(a,one.id,owned,{next:'finish',state:84n}));
      assert.equal(saved.run.revision,2);assert.equal(saved.run.epoch,1);assert.equal(saved.checkpoint.occurrenceRevision,1);
      assert.equal(saved.checkpoint.state,84n);assert.equal(saved.run.phase,'RUNNING');
      const date=new Date('2027-01-08T00:00:00Z');
      const scheduled=take(store.rootCheckpoint(b,two.id,ownedRepair,{next:'finish',state:date}));
      assert.deepEqual(scheduled.checkpoint.state,date);
      date.setUTCDate(9);
      assert.equal(take(store.rootCheckpoint(b,two.id,scheduled.run)).checkpoint.state.toISOString(),'2027-01-08T00:00:00.000Z');
      const updated=snapshot();
      assert.equal(store.rootCheckpoint(a,one.id,owned,{next:'finish',state:99n}).kind,'rejected');assert.deepEqual(snapshot(),updated);
      assert.equal(updated.runs.every(r=>r.outcome_json===null&&r.result_revision===null&&r.delivery==='pending'),true);
      assert.equal(updated.runs.every((r,i)=>r.budget_json===before.runs[i]?.budget_json),true);
      const row=raw.prepare('SELECT checkpoint FROM '+table+' WHERE run_id=?').get(one.id)!;
      raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(before.local[0]?.checkpoint,one.id);
      assert.equal(store.rootCheckpoint(a,one.id,saved.run).kind,'rejected');
      raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(row.checkpoint,one.id);
      assert.deepEqual(snapshot(),updated);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));a=take(store.bind(catalog));b=take(store.bind(repair));
      assert.equal(take(store.rootCheckpoint(a,one.id,saved.run)).checkpoint.state,84n);
      assert.equal(take(store.rootCheckpoint(b,two.id,scheduled.run)).checkpoint.state.toISOString(),'2027-01-08T00:00:00.000Z');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

import type { PersistentActor, PersistentRegion } from '../../src/durable-contract.js';
import type { WorkflowRegionDefinition } from '../../src/workflow-region-contract.js';
// This is an actual SQLite data-format witness only. Fixture writes are rolled back;
// they never substitute for a managed runtime completion, charged admission or terminal result.
function exerciseAcceptedProjection<T>(path:string,store:DurableClientStore,bound:BoundDefinition<T,Record<never,never>,T,T,'finish'>,
  run:RunView,result:T,project:(input:unknown)=>T):void {
  const p=defaultDurableStoreLimits();
  const before=take(store.rootCheckpoint(bound,run.id,run));
  const table='dh_wf_'+bound.key,root=run.id;
  const db=new DatabaseSync(path),rollback=Error('projection fixture rollback');
  // Same raw SQLite fixture boundary as the corruption/fault cases above.
  // Never open the protected store through the ordinary SDK database facade.
  const fixtureTransaction=<R>(action:(tx:SQLiteTransaction)=>R):R=>{
    db.exec('BEGIN IMMEDIATE');
    const tx:SQLiteTransaction={active:true,
      run:(sql,params)=>({changes:Number(db.prepare(sql).run(...params).changes)}),
      get:<T>(sql:string,params:readonly SQLiteScalar[])=>db.prepare(sql).get(...params) as T|undefined};
    try {return action(tx);} finally {db.exec('ROLLBACK');}
  };
  try {
    assert.throws(()=>fixtureTransaction(tx=>{
      const raw=tx.get<{input_digest:string;outcome_json:string|null;result_revision:number|null}>('SELECT input_digest,outcome_json,result_revision FROM dh_runs WHERE run_id=?',[root])!;
      assert.equal(raw.outcome_json,null);assert.equal(raw.result_revision,null);
      const prior=tx.get<{checkpoint:Uint8Array;continuation:string}>('SELECT checkpoint,continuation FROM '+table+' WHERE run_id=?',[root])!;
      const digest=raw.input_digest;
      let refs=before.checkpoint.children;
      const read=()=>take(validateCheckpointProjection(tx,root,bound.key,digest,bound.definition.manifest,before.checkpoint.occurrenceRevision,refs,p,bound.definition.limits.maxDepth));
      let nodes=read();
      assert.deepEqual(nodes.map(n=>n.status),before.pending.map(()=> 'pending'));
      const parent=nodes.find(n=>nodes.some(x=>x.parentId===n.id));
      if(parent) assert.equal(encodeOccurrenceOutputProjection(root,bound.definition.manifest,nodes,parent.id,project(parent.input),p).kind,'rejected');
      assert.equal(encodeOccurrenceOutputProjection(root,bound.definition.manifest,nodes,nodes[0]!.id,undefined,p).kind,'rejected');
      const identityFor=(blob:Uint8Array,phase:RunView['phase']='SUCCEEDED')=>({rootId:root,definitionKey:bound.key,requestDigest:digest,
        resultRevision:1,checkpointDigest:durableDigest(Buffer.from(blob).toString()),phase});
      assert.equal(encodeTerminalResultProjection(bound,identityFor(prior.checkpoint),{status:'COMPLETE',value:result},prior.checkpoint,prior.continuation,run.revision,p).kind,'rejected');
      // Prove parent acceptance cannot cover pending descendants, even if raw data status is forged.
      if(parent) {
        const fakeNodes=nodes.map(n=>n.parentId===parent.id?{...n,status:'accepted' as const,output:project(n.input)}:n);
        const forged=take(encodeOccurrenceOutputProjection(root,bound.definition.manifest,fakeNodes,parent.id,project(parent.input),p));
        const original=tx.get<{payload:Uint8Array}>('SELECT payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=?',[root,parent.id])!;
        tx.run("UPDATE dh_occurrences SET status='accepted',revision=1,payload=? WHERE root_id=? AND occurrence_id=?",[forged,root,parent.id]);
        const badRefs=refs.map(r=>r.id===parent.id?{id:r.id,revision:1}:r);
        assert.equal(validateCheckpointProjection(tx,root,bound.key,digest,bound.definition.manifest,before.checkpoint.occurrenceRevision,badRefs,p,bound.definition.limits.maxDepth).kind,'rejected');
        tx.run("UPDATE dh_occurrences SET status='pending',revision=0,payload=? WHERE root_id=? AND occurrence_id=?",[original.payload,root,parent.id]);
      }
      // Bottom-up candidate projections, only in this deliberately isolated rollback transaction.
      for (const node of [...nodes].reverse()) {
        const payload=take(encodeOccurrenceOutputProjection(root,bound.definition.manifest,nodes,node.id,project(node.input),p));
        assert.equal(tx.run("UPDATE dh_occurrences SET status='accepted',revision=1,payload=? WHERE root_id=? AND occurrence_id=? AND status='pending' AND revision=0",[payload,root,node.id]).changes,1);
        refs=refs.map(r=>r.id===node.id?{id:r.id,revision:1}:r);
        nodes=read();
        const updated=nodes.find(v=>v.id===node.id);
        assert.equal(updated?.status,'accepted');
        assert.deepEqual(updated?.status==='accepted'?updated.output:undefined,project(node.input));
      }
      assert.equal(nodes.every(n=>n.status==='accepted'),true);
      const candidate=take(encodeRootCheckpoint(bound,root,digest,'finish',before.checkpoint.state,p,before.checkpoint.occurrenceRevision,refs));
      assert.equal(decodeRootCheckpoint(bound,root,digest,'finish',candidate,p,run.revision).kind,'rejected');
      assert.equal(validatePendingClosure(tx,root,bound.key,digest,bound.definition.manifest,before.checkpoint.occurrenceRevision,refs,p,bound.definition.limits.maxDepth).kind,'rejected');
      const decoded=take(decodeRootCheckpointProjection(bound,root,digest,'finish',candidate,p,run.revision));
      assert.deepEqual(decoded.children,refs);
      const identity=identityFor(candidate);
      const terminal=take(encodeTerminalResultProjection(bound,identity,{status:'COMPLETE',value:result},candidate,'finish',run.revision,p));
      assert.deepEqual(take(decodeTerminalResultProjection(bound,identity,terminal,candidate,'finish',run.revision,p)),{status:'COMPLETE',value:result});
      assert.equal(decodeTerminalResultProjection(bound,{...identity,resultRevision:2},terminal,candidate,'finish',run.revision,p).kind,'rejected');
      assert.equal(decodeTerminalResultProjection(bound,{...identity,rootId:'foreign'},terminal,candidate,'finish',run.revision,p).kind,'rejected');
      assert.equal(decodeTerminalResultProjection(bound,identity,terminal,prior.checkpoint,'finish',run.revision,p).kind,'rejected');
      assert.equal(decodeTerminalResultProjection(bound,{...identity,phase:'RUNNING'},terminal,candidate,'finish',run.revision,p).kind,'rejected');
      const rejection={status:'REJECT' as const,reason:{code:'BUSINESS_DENIED',message:'request refused'}};
      const rejectionIdentity=identityFor(prior.checkpoint,'REJECTED');
      const rejected=take(encodeTerminalResultProjection(bound,rejectionIdentity,rejection,prior.checkpoint,'finish',run.revision,p));
      assert.deepEqual(take(decodeTerminalResultProjection(bound,rejectionIdentity,rejected,prior.checkpoint,'finish',run.revision,p)),rejection);
      const failure={status:'FAILED' as const,reason:{code:'BUSINESS_FAILED',message:'request failed'}};
      const failureIdentity=identityFor(prior.checkpoint,'FAILED');
      const failed=take(encodeTerminalResultProjection(bound,failureIdentity,failure,prior.checkpoint,'finish',run.revision,p));
      assert.deepEqual(take(decodeTerminalResultProjection(bound,failureIdentity,failed,prior.checkpoint,'finish',run.revision,p)),failure);
      const one=nodes[0]!,two=nodes[1]!;
      const onePayload=tx.get<{payload:Uint8Array}>('SELECT payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=?',[root,one.id])!.payload;
      const twoPayload=tx.get<{payload:Uint8Array}>('SELECT payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=?',[root,two.id])!.payload;
      const alter=(value:unknown)=>Buffer.from(take(canonicalDurableJson(value,p,p.maxRecordBytes)));
      const stored=JSON.parse(Buffer.from(onePayload).toString()) as {result:Record<string,unknown>};
      for(const replacement of [twoPayload,alter({...stored,result:{...stored.result,occurrenceId:two.id}}),alter({...stored,result:{...stored.result,outputJson:'null'}})]) {
        tx.run('UPDATE dh_occurrences SET payload=? WHERE root_id=? AND occurrence_id=?',[replacement,root,one.id]);
        assert.equal(validateCheckpointProjection(tx,root,bound.key,digest,bound.definition.manifest,before.checkpoint.occurrenceRevision,refs,p,bound.definition.limits.maxDepth).kind,'rejected');
      }
      tx.run('UPDATE dh_occurrences SET payload=? WHERE root_id=? AND occurrence_id=?',[onePayload,root,one.id]);
      assert.equal(read().length,nodes.length);
      // Persist the terminal representation in the real existing schema only within the rollback fixture.
      assert.equal(tx.run('UPDATE '+table+' SET checkpoint=? WHERE run_id=?',[candidate,root]).changes,1);
      assert.equal(tx.run("UPDATE dh_runs SET outcome_json=?,result_revision=?,phase='SUCCEEDED' WHERE run_id=?",[terminal,identity.resultRevision,root]).changes,1);
      const storedResult=tx.get<{outcome_json:string;result_revision:number;phase:RunView['phase']}>('SELECT outcome_json,result_revision,phase FROM dh_runs WHERE run_id=?',[root])!;
      const storedCheckpoint=tx.get<{checkpoint:Uint8Array;continuation:string}>('SELECT checkpoint,continuation FROM '+table+' WHERE run_id=?',[root])!;
      assert.deepEqual(take(decodeTerminalResultProjection(bound,{...identity,resultRevision:storedResult.result_revision,phase:storedResult.phase},
        storedResult.outcome_json,storedCheckpoint.checkpoint,storedCheckpoint.continuation,run.revision,p)),{status:'COMPLETE',value:result});

      const omitted=JSON.parse(Buffer.from(candidate).toString()) as {obligations:string[]};
      omitted.obligations=[one.id];
      assert.equal(decodeRootCheckpointProjection(bound,root,digest,'finish',alter(omitted),p,run.revision).kind,'rejected');
      throw rollback;
    }),error=>error===rollback);
    // The actual persisted store has never published an accepted result or discharged obligations.
    const after=take(store.rootCheckpoint(bound,root,run));
    assert.deepEqual(after.checkpoint,before.checkpoint);
    assert.deepEqual(after.pending,before.pending);
    assert.equal(after.run.phase,'RUNNING');
    assert.equal(db.prepare('SELECT outcome_json FROM dh_runs WHERE run_id=?').get(root)?.outcome_json,null);
  } finally {db.close();}
}

test('T03a: actual registered pending child/actor/region closure, typed inputs and atomic publication across two roots',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-pending-closure-'));
  const path=join(dir,'client.sqlite'),empty=DurableRebindManifest.declare(()=>{});
  const leaf=definition('catalog-leaf',quantity,empty,v=>v);
  const leafSlot={key:'leaf',pin:leaf.pin,input:leaf.input,output:leaf.output};
  const child=definition('catalog-child',quantity,DurableRebindManifest.declare(r=>r.child(leafSlot,leaf)),v=>v);
  const childSlot={key:'child',pin:child.pin,input:child.input,output:child.output};
  const repairChild=definition('repair-child',deadline,empty,v=>v);
  const repairSlot={key:'child',pin:repairChild.pin,input:repairChild.input,output:repairChild.output};
  let stageCurrent=true,executed=0;
  const actor:PersistentActor<bigint,bigint>={key:'actor',pin:leaf.pin,input:quantity,output:quantity,stages:['prepare','finish'],
    validateStage:(stage,input)=>stage==='prepare'&&input===7n&&stageCurrent?{kind:'accepted',value:undefined}:{kind:'rejected',code:'INVALID_DEFINITION'},
    runStage:async(_s,v)=>{executed++;return {status:'COMPLETE',value:v};}};
  const regionDefinition:WorkflowRegionDefinition<Date,Date>={id:'repair-region',goal:'schedule',constraints:[],
    limits:{maxWork:100,maxDescendantDepth:1,maxCandidateBytes:1024,maxJsonDepth:8,maxJsonItems:100,maxNodes:2,maxBindings:2,maxEdits:1,maxProjectionBytes:1024},
    capabilities:[],knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:'region',revisions:new Map()}})},
    current:()=>true,requiredKnowledge:[],optionalKnowledge:[],contextSlots:{},layout:[],replay:'pure-read-only',
    refresh:()=>({status:'COMPLETE',value:{changed:[],dependencies:[],observations:[],slotEvidence:{}}}),
    plan:v=>({status:'COMPLETE',value:{source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:'finish',edits:[]}}}),
    admit:()=>({status:'COMPLETE',value:undefined}),canSkip:()=>({status:'COMPLETE',value:undefined}),canRebind:()=>({status:'COMPLETE',value:undefined}),
    complete:()=>{executed++;return {status:'COMPLETE',value:new Date('2027-01-08T00:00:00Z')};}};
  const region:PersistentRegion<Date,Date>={key:'region',pin:repairChild.pin,input:deadline,output:deadline,definition:regionDefinition};
  const catalog=definition('pending-catalog',quantity,DurableRebindManifest.declare(r=>{r.child(childSlot,child);r.actor(actor);}),v=>v);
  const repair=definition('pending-repair',deadline,DurableRebindManifest.declare(r=>{r.child(repairSlot,repairChild);r.region(region);}),v=>v);
  // Registry keys are globally unique within kind; child and repair use separate actual stores below.
  const catalogRegistry=DurableRebindManifest.declare(r=>{r.child(childSlot,child);r.child(leafSlot,leaf);r.actor(actor);});
  const repairRegistry=DurableRebindManifest.declare(r=>{r.child(repairSlot,repairChild);r.region(region);});
  let store:DurableClientStore|undefined;
  try {
    let known:KnownStoreIdentity|undefined;
    const options:StoreOptions={path,namespace:'app',storeId:'pending',declarations:catalogRegistry,policy:policy(()=>known,()=>1000)};
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let a=take(store.bind(catalog));
    const first=take(store.createRun(a,'order',12n,{maxOccurrencesPerRun:4,maxDepth:4}));
    const second=take(store.createRun(a,'unrelated',13n));
    const root=take(store.claimRun(a,first.id,0));
    const raw=new DatabaseSync(path);
    try {
      const table='dh_wf_'+a.key;
      const snapshot=()=>({runs:raw.prepare('SELECT * FROM dh_runs ORDER BY run_id').all(),local:raw.prepare('SELECT * FROM '+table+' ORDER BY run_id').all(),
        occurrences:raw.prepare('SELECT * FROM dh_occurrences ORDER BY root_id,occurrence_id').all(),meta:raw.prepare('SELECT * FROM dh_meta').get()});
      const before=snapshot();
      const request={parentId:first.id,kind:'child' as const,declaration:childSlot,instanceKey:'line-1',input:12n};
      assert.equal(store.rootCheckpoint(a,first.id,root,{next:'finish',state:24n,pending:{...request,declaration:{...childSlot}}}).kind,'rejected');
      assert.equal(store.rootCheckpoint(a,first.id,root,{next:'finish',state:24n,pending:{...request,parentId:second.id}}).kind,'rejected');
      assert.equal(store.rootCheckpoint(a,first.id,root,{next:'finish',state:24n,pending:{...request,input:-1n}}).kind,'rejected');
      assert.equal(store.rootCheckpoint(a,first.id,root,{next:'finish',state:24n,pending:{...request,declaration:leafSlot}}).kind,'rejected');
      assert.deepEqual(snapshot(),before);
      raw.exec("CREATE TRIGGER pending_insert_fault BEFORE INSERT ON dh_occurrences BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
      assert.equal(store.rootCheckpoint(a,first.id,root,{next:'finish',state:24n,pending:request}).kind,'rejected');
      assert.deepEqual(snapshot(),before);
      raw.exec('DROP TRIGGER pending_insert_fault');
      const saved=take(store.rootCheckpoint(a,first.id,root,{next:'finish',state:24n,pending:request}));
      const childId=saved.pending[0]!.id;
      assert.equal(saved.pending[0]?.input,12n);assert.equal(saved.pending[0]?.parentId,first.id);
      assert.equal(store.rootCheckpoint(a,first.id,saved.run,{next:'finish',state:24n,pending:{...request,input:13n}}).kind,'rejected');
      const nested=take(store.rootCheckpoint(a,first.id,saved.run,{next:'finish',state:24n,pending:{parentId:childId,kind:'child',declaration:leafSlot,instanceKey:'leaf-1',input:6n}}));
      assert.equal(nested.pending[1]?.depth,2);assert.equal(nested.pending[1]?.input,6n);
      const actorRequest={parentId:first.id,kind:'actor' as const,declaration:actor,instanceKey:'actor-1',input:7n,stage:'prepare'};
      assert.equal(store.rootCheckpoint(a,first.id,nested.run,{next:'finish',state:24n,pending:{...actorRequest,stage:'missing'}}).kind,'rejected');
      assert.equal(store.rootCheckpoint(a,first.id,nested.run,{next:'finish',state:24n,pending:{...actorRequest,input:8n}}).kind,'rejected');
      const firstAll=take(store.rootCheckpoint(a,first.id,nested.run,{next:'finish',state:24n,pending:actorRequest}));
      const all=take(store.rootCheckpoint(a,first.id,firstAll.run,{next:'finish',state:24n,pending:request}));
      assert.equal(all.pending.length,3);assert.equal(all.pending[0]?.id,childId);
      assert.equal(all.pending[2]?.stage,'prepare');assert.equal(all.pending[2]?.input,7n);
      assert.equal(all.checkpoint.children.length,3);assert.equal(executed,0);
      assert.equal(store.rootCheckpoint(a,first.id,all.run,{next:'finish',state:25n,pending:{...request,instanceKey:'line-2'}}).kind,'rejected');
      const stable=snapshot();
      assert.equal(stable.meta?.subject_count,5);
      assert.equal(stable.runs.every(r=>r.outcome_json===null&&r.result_revision===null),true);
      assert.equal(stable.occurrences.every(r=>r.status==='pending'),true);
      assert.equal(take(store.inspect(second.id)).phase,'CREATED');
      stageCurrent=false;assert.equal(store.rootCheckpoint(a,first.id,all.run).kind,'rejected');stageCurrent=true;
      for(const [col,bad] of [['pin_digest','0'.repeat(64)],['input_digest','0'.repeat(64)],['status','accepted'],['revision',1]] as const){
        const old=raw.prepare('SELECT '+col+' AS value FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(first.id,childId)!.value;
        raw.prepare('UPDATE dh_occurrences SET '+col+'=? WHERE root_id=? AND occurrence_id=?').run(bad,first.id,childId);
        assert.equal(store.rootCheckpoint(a,first.id,all.run).kind,'rejected');
        raw.prepare('UPDATE dh_occurrences SET '+col+'=? WHERE root_id=? AND occurrence_id=?').run(old,first.id,childId);
      }
      const nestedId=nested.pending[1]!.id;
      raw.prepare('UPDATE dh_occurrences SET parent_occurrence=? WHERE root_id=? AND occurrence_id=?').run(first.id,first.id,nestedId);
      assert.equal(store.rootCheckpoint(a,first.id,all.run).kind,'rejected');
      raw.prepare('UPDATE dh_occurrences SET parent_occurrence=? WHERE root_id=? AND occurrence_id=?').run(childId,first.id,nestedId);
      const blob=raw.prepare('SELECT checkpoint FROM '+table+' WHERE run_id=?').get(first.id)!.checkpoint as Uint8Array;
      const parsed=JSON.parse(Buffer.from(blob).toString()) as {obligations:string[]};
      parsed.obligations=[];
      raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(Buffer.from(JSON.stringify(parsed)),first.id);
      assert.equal(store.rootCheckpoint(a,first.id,all.run).kind,'rejected');
      raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(blob,first.id);
      assert.deepEqual(snapshot(),stable);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));a=take(store.bind(catalog));
      const rebound=take(store.rootCheckpoint(a,first.id,all.run));
      assert.deepEqual(rebound.pending.map(v=>[v.id,v.parentId,v.input]),all.pending.map(v=>[v.id,v.parentId,v.input]));
      exerciseAcceptedProjection(path,store,a,all.run,84n,input=>(input as bigint)*7n);
      assert.equal(executed,0);
    } finally {raw.close();}
    take(store.close());
    known=undefined;
    const repairOptions:StoreOptions={...options,path:join(dir,'repair.sqlite'),storeId:'repair',declarations:repairRegistry};
    store=take(DurableClientStore.open(repairOptions,'create-new'));known=store.identity;
    let b=take(store.bind(repair));
    const date=new Date('2027-01-01T00:00:00Z');
    const created=take(store.createRun(b,'repair',date)),claimed=take(store.claimRun(b,created.id,0));
    const saved=take(store.rootCheckpoint(b,created.id,claimed,{next:'finish',state:date,pending:{parentId:created.id,kind:'child',declaration:repairSlot,instanceKey:'repair-1',input:date}}));
    const next=take(store.rootCheckpoint(b,created.id,saved.run,{next:'finish',state:date,pending:{parentId:created.id,kind:'region',declaration:region,instanceKey:'region-1',input:date}}));
    date.setUTCDate(2);
    take(store.close());store=take(DurableClientStore.open(repairOptions,'open-known'));b=take(store.bind(repair));
    const rebound=take(store.rootCheckpoint(b,created.id,next.run));
    assert.equal((rebound.pending[0]?.input as Date).toISOString(),'2027-01-01T00:00:00.000Z');
    assert.equal((rebound.pending[1]?.input as Date).toISOString(),'2027-01-01T00:00:00.000Z');
    assert.equal(rebound.pending[1]?.kind,'region');
    exerciseAcceptedProjection(repairOptions.path,store,b,next.run,new Date('2027-01-08T00:00:00Z'),input=>new Date((input as Date).getTime()+7*86400000));
    assert.equal(executed,0);
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

import { createWorkflowSlot, bindWorkflowFunction } from '../../src/index.js';
import { encodeSlotProjection, decodeSlotProjection, validateRegionProjection } from '../../src/durable-checkpoint.js';
import type { PersistentSlot } from '../../src/durable-contract.js';
import type { WorkflowKnowledgeFrame } from '../../src/workflow-managed-contract.js';
import type { SlotSource } from '../../src/workflow-slots.js';
import type { WorkflowNodeProposal } from '../../src/workflow-region-contract.js';

test('T03a: declared slot and region progress data projections preserve typed values, anchors and obligations without issuing native proof',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-region-projection-'));
  let invoked=0;
  function exercise<T>(id:string,codec:DurableValueCodec<T>,guard:(v:unknown)=>v is T,input:T,output:T,localWork=250000):void {
    const token=createWorkflowSlot(id+'-slot',guard);
    const sameName=createWorkflowSlot(id+'-slot',guard);
    const slot:PersistentSlot<T>={key:'typed',slot:token,codec};
    const foreign:PersistentSlot<T>={key:'foreign',slot:sameName,codec};
    const leaf=definition(id+'-leaf',codec,DurableRebindManifest.declare(()=>{}),v=>v);
    const ok=<V>(value:V)=>({status:'COMPLETE' as const,value});
    const cap=bindWorkflowFunction<T,T>({id:'calculate',description:'typed transform',
      inputs:{value:token},outputs:{value:token},input:r=>r.read('value',token),output:(v,w)=>w.put('value',token,v),
      node:{id:'calculate',goal:'typed transform',requiredKnowledge:[],before:()=>ok(undefined),
        run:()=>{invoked++;return ok(output);},after:()=>ok(undefined),project:()=>({effect:'none',detail:null}),replay:'pure-read-only'}});
    const anchor:WorkflowNodeProposal={alias:'required',capability:cap.id,input:{value:{kind:'context',slot:'value'}}};
    const template:WorkflowNodeProposal={alias:'optional',capability:cap.id,input:{value:{kind:'result',node:'required',slot:'value'}}};
    const frame:WorkflowKnowledgeFrame={epoch:2,context:{scope:id,revisions:new Map([['authority','v2']]),asOf:1100}};
    let currentFrame=frame;
    const d:WorkflowRegionDefinition<T,T>={id:id+'-region',goal:'typed data',constraints:[],
      limits:{maxWork:localWork,maxDescendantDepth:1,maxCandidateBytes:16384,maxJsonDepth:16,maxJsonItems:2048,maxNodes:8,maxBindings:16,maxEdits:4,maxProjectionBytes:32768},
      capabilities:[cap],knowledge:{maxItems:4,equal:Object.is,current:()=>currentFrame},current:()=>true,requiredKnowledge:[],optionalKnowledge:[],
      contextSlots:{value:token},layout:[{kind:'anchor',id:'anchor',node:anchor},{kind:'gap',id:'gap',templates:[template],seed:[]}],
      replay:'pure-read-only',refresh:()=>ok({changed:[],dependencies:[],observations:[],slotEvidence:{}}),
      plan:v=>ok({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:'finish',edits:[]}}),
      admit:()=>ok(undefined),canSkip:()=>ok(undefined),canRebind:()=>ok(undefined),complete:()=>{invoked++;return ok(output);}};
    const region:PersistentRegion<T,T>={key:'region',pin:leaf.pin,input:codec,output:codec,definition:d};
    const manifest=DurableRebindManifest.declare(r=>{r.slot(slot);r.slot(foreign);r.region(region);});
    const def=definition(id,codec,manifest,v=>v),path=join(dir,id+'.sqlite');
    let known:KnownStoreIdentity|undefined,store:DurableClientStore|undefined;
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    try {
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let bound=take(store.bind(def));
      const run=take(store.createRun(bound,'request',input)),claimed=take(store.claimRun(bound,run.id,0));
      const saved=take(store.rootCheckpoint(bound,run.id,claimed,{next:'finish',state:input,
        pending:{parentId:run.id,kind:'region',declaration:region,instanceKey:'region-1',input}}));
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
      const restored=take(store.rootCheckpoint(bound,run.id,saved.run)),occ=restored.pending[0]!;
      const p=defaultDurableStoreLimits(),sources:SlotSource[]=[{id:'authority',scope:id,revision:'v2',validity:{from:1000,until:1200}}];
      const identity=(nodeId:string|null)=>({rootId:run.id,occurrenceId:occ.id,name:JSON.stringify([nodeId,'value']),declarationKey:'typed'});
      const context=take(encodeSlotProjection(manifest,identity(null),slot,input,sources,frame,p));
      const result=take(encodeSlotProjection(manifest,identity('node-a'),slot,output,sources,frame,p));
      assert.deepEqual(take(decodeSlotProjection(manifest,identity(null),token,context,frame,p)).value,input);
      assert.deepEqual(take(decodeSlotProjection(manifest,identity('node-a'),token,result,frame,p)).value,output);
      assert.equal(encodeSlotProjection(manifest,identity(null),{...slot},input,sources,frame,p).kind,'rejected');
      assert.equal(encodeSlotProjection(manifest,identity(null),slot,undefined,sources,frame,p).kind,'rejected');
      assert.equal(decodeSlotProjection(manifest,identity(null),sameName,context,frame,p).kind,'rejected');
      assert.equal(decodeSlotProjection(manifest,identity('node-a'),token,context,frame,p).kind,'rejected');
      assert.equal(decodeSlotProjection(manifest,{...identity(null),rootId:'another'},token,context,frame,p).kind,'rejected');
      assert.equal(decodeSlotProjection(manifest,identity(null),token,context,{...frame,epoch:3},p).kind,'unknown');
      assert.equal(decodeSlotProjection(manifest,identity(null),token,context,{...frame,context:{...frame.context,revisions:new Map([['authority','v3']])}},p).kind,'unknown');
      assert.equal(decodeSlotProjection(manifest,identity(null),token,context,{...frame,context:{...frame.context,asOf:1200}},p).kind,'unknown');
      const obligation={epoch:2,scope:id,evidenceKeys:['inventory'],sources};
      const first={id:'node-a',section:0,required:true,state:'accepted',attempt:1,node:anchor,obligation};
      const second={id:'node-b',section:1,required:false,state:'pending',attempt:0,node:{...template,input:{value:{kind:'result',node:'node-a',slot:'value'}}}};
      const graph={version:1,rootId:run.id,occurrenceId:occ.id,pinDigest:occ.pinDigest,scopeId:'old-region-scope',
        planRevision:3,factRevision:2,feedbackRevision:1,observationSequence:7,nodes:[first,second],
        slots:[{nodeId:null,name:'value',declarationKey:'typed',data:context},{nodeId:'node-a',name:'value',declarationKey:'typed',data:result}],
        edits:[{afterRevision:3,proposal:{runId:run.id,regionId:'old-region-scope',planRevision:2,factRevision:2,action:'continue',
          edits:[{kind:'reuse',gap:'gap',template:'optional',alias:'optional'}]}}],obligations:[]};
      const encoded=take(validateRegionProjection(run.id,manifest,occ,graph,frame,p));
      const changed=(patch:object)=>({...graph,...patch});
      const wrongs=[
        changed({rootId:'another'}),changed({pinDigest:'0'.repeat(64)}),changed({factRevision:1}),
        changed({nodes:[second]}),changed({nodes:[{...first,state:'skipped'},second]}),
        changed({nodes:[{...first,obligation:undefined},second]}),
        changed({nodes:[first,{...second,node:{...second.node,input:{value:{kind:'result',node:'node-b',slot:'value'}}}}]}),
        changed({nodes:[{...first,state:'pending',attempt:0,obligation:undefined},{...second,state:'accepted',attempt:1,obligation}]}),
        changed({slots:[graph.slots[0]]}),changed({slots:[graph.slots[0],{...graph.slots[1],declarationKey:'foreign'}]}),
        changed({edits:[{...graph.edits[0],afterRevision:4}]}),
        changed({edits:[{afterRevision:3,proposal:{...graph.edits[0]!.proposal,edits:[{kind:'reuse',gap:'missing',template:'optional',alias:'optional'}]}}]}),
        changed({obligations:['node-a']}),
      ];
      for(const invalid of wrongs) assert.notEqual(validateRegionProjection(run.id,manifest,occ,invalid,frame,p).kind,'accepted');
      assert.equal(validateRegionProjection(run.id,manifest,occ,graph,{...frame,context:{...frame.context,asOf:1200}},p).kind,'unknown');
      const raw=new DatabaseSync(path);
      try {
        const before=raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(run.id,occ.id)!;
        // Projection storage witness only: use the existing occurrence payload in a rollback-only fixture.
        raw.exec('BEGIN IMMEDIATE');
        try {
          const pending=JSON.parse(Buffer.from(before.payload as Uint8Array).toString()) as object;
          const payload=take(canonicalDurableJson({...pending,regionProjection:encoded},p,p.maxRecordBytes));
          raw.prepare('UPDATE dh_occurrences SET payload=? WHERE root_id=? AND occurrence_id=?').run(Buffer.from(payload),run.id,occ.id);
          const stored=raw.prepare('SELECT payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(run.id,occ.id)!;
          const projection=(JSON.parse(Buffer.from(stored.payload as Uint8Array).toString()) as {regionProjection:string}).regionProjection;
          assert.equal(take(validateRegionProjection(run.id,manifest,occ,JSON.parse(projection),frame,p)),encoded);
          assert.equal(raw.prepare('SELECT outcome_json FROM dh_runs WHERE run_id=?').get(run.id)?.outcome_json,null);
        } finally {raw.exec('ROLLBACK');}
        assert.deepEqual(raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(run.id,occ.id),before);
      } finally {raw.close();}
      assert.deepEqual(take(store.rootCheckpoint(bound,run.id,saved.run)).checkpoint,restored.checkpoint);
      // Actual internal publication, not the rollback-only accepted-output fixture.
      const draft={...graph,scopeId:occ.id,planRevision:0,feedbackRevision:0,observationSequence:0,edits:[],
        nodes:[{id:'node-a',section:0,required:true,state:'pending',attempt:0,node:anchor}],
        slots:[graph.slots[0]],obligations:['node-a']};
      const raw2=new DatabaseSync(path);
      try {
        const snapshot=()=>({run:raw2.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(run.id),
          checkpoint:raw2.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(run.id),
          occurrences:raw2.prepare('SELECT * FROM dh_occurrences WHERE root_id=? ORDER BY occurrence_id').all(run.id),
          meta:raw2.prepare('SELECT * FROM dh_meta').get()});
        const before=snapshot();
        const publish=(projection:unknown)=>store!.rootCheckpoint(bound,run.id,saved.run,{next:'finish',state:input,region:{id:occ.id,projection}});
        assert.equal(publish(graph).kind,'rejected');
        assert.equal(publish({...draft,nodes:[...draft.nodes,second]}).kind,'rejected');
        assert.equal(publish({...draft,obligations:[]}).kind,'rejected');
        assert.deepEqual(snapshot(),before);
        raw2.exec("CREATE TRIGGER region_projection_fault BEFORE UPDATE ON dh_occurrences WHEN OLD.occurrence_id <> OLD.root_id BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        assert.equal(publish(draft).kind,'rejected');assert.deepEqual(snapshot(),before);
        raw2.exec('DROP TRIGGER region_projection_fault');
        const published=take(publish(draft));
        const data=take(validateRegionProjection(run.id,manifest,occ,draft,frame,p));
        assert.equal(published.pending[0]?.regionProjection,data);
        assert.equal(published.checkpoint.children[0]?.projectionDigest,durableDigest(data));
        assert.equal(published.run.revision,saved.run.revision+1);
        const after=snapshot();
        assert.equal(after.meta?.subject_count,before.meta?.subject_count);
        const bytes=(v:unknown):number=>v===null||v===undefined?0:v instanceof Uint8Array?v.byteLength:Buffer.byteLength(String(v));
        const measure=(r:Record<string,unknown>|undefined)=>Object.values(r??{}).reduce<number>((sum,v)=>sum+bytes(v),0);
        const total=(s:ReturnType<typeof snapshot>)=>measure(s.run)+measure(s.checkpoint)+s.occurrences.reduce((sum,v)=>sum+measure(v),0);
        assert.equal(Number(after.meta?.logical_payload_bytes)-Number(before.meta?.logical_payload_bytes),total(after)-total(before));
        assert.equal(after.run?.outcome_json,null);
        assert.equal(after.run?.budget_json,before.run?.budget_json);
        const occurrence=after.occurrences.find(n=>n.occurrence_id===occ.id)!;
        assert.equal(occurrence.status,'pending');
        assert.equal(publish(draft).kind,'rejected');
        assert.deepEqual(snapshot(),after);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
        assert.equal(take(store.rootCheckpoint(bound,run.id,published.run)).pending[0]?.regionProjection,data);
        currentFrame={...frame,context:{...frame.context,revisions:new Map([['authority','v3']])}};
        assert.equal(store.rootCheckpoint(bound,run.id,published.run).kind,'unknown');assert.deepEqual(snapshot(),after);
        currentFrame=frame;
        raw2.prepare('UPDATE dh_occurrences SET payload=? WHERE root_id=? AND occurrence_id=?').run(before.occurrences.find(n=>n.occurrence_id===occ.id)!.payload,run.id,occ.id);
        assert.equal(store.rootCheckpoint(bound,run.id,published.run).kind,'rejected');
        raw2.prepare('UPDATE dh_occurrences SET payload=? WHERE root_id=? AND occurrence_id=?').run(occurrence.payload,run.id,occ.id);
        assert.equal(take(store.rootCheckpoint(bound,run.id,published.run)).pending[0]?.regionProjection,data);
        assert.deepEqual(snapshot(),after);
        const allBudget=()=>({run:raw2.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(run.id),
          local:raw2.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(run.id),
          reservations:raw2.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(run.id),
          quotas:raw2.prepare('SELECT * FROM dh_local_budget WHERE root_id=?').all(run.id),meta:raw2.prepare('SELECT * FROM dh_meta').get()});
        const notAdmitted=allBudget();
        assert.equal(store.reserveRegionEntry(bound,run.id,published.run,occ.id).kind,'rejected');
        assert.deepEqual(allBudget(),notAdmitted);
        const rootReceipt=take(store.reserveRootEntry(bound,run.id,published.run));
        const ready=take(store.settleRootEntry(bound,run.id,rootReceipt));
        const pre=allBudget();
        assert.equal(store.reserveRegionEntry(bound,run.id,ready,'foreign').kind,'rejected');
        assert.equal(store.reserveRegionEntry(bound,run.id,{...ready,epoch:0},occ.id).kind,'rejected');
        assert.deepEqual(allBudget(),pre);
        if(localWork===1000){
          assert.deepEqual(store.reserveRegionEntry(bound,run.id,ready,occ.id),{kind:'rejected',code:'BUDGET_EXHAUSTED'});
          assert.deepEqual(allBudget(),pre);
        } else {
          raw2.exec("CREATE TRIGGER local_budget_fault BEFORE INSERT ON dh_local_budget BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          assert.equal(store.reserveRegionEntry(bound,run.id,ready,occ.id).kind,'rejected');assert.deepEqual(allBudget(),pre);
          raw2.exec('DROP TRIGGER local_budget_fault');
          const receipt=take(store.reserveRegionEntry(bound,run.id,ready,occ.id));
          const reserved=allBudget(),quota=reserved.quotas[0]!,entry=reserved.reservations.find(r=>r.admission_id===receipt.admissionId)!;
          const charge=JSON.parse(String(entry.charge_json)) as {work:number;activeScopes:number;steps:number;calls:number;events:number};
          const beforeBalance=(JSON.parse(String(pre.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
          const balance=(JSON.parse(String(reserved.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
          assert.equal(quota.occurrence_id,occ.id);assert.equal(quota.parent_occurrence,null);
          assert.equal(quota.remaining_work,localWork-charge.work);
          assert.equal(balance.work,beforeBalance.work!-charge.work);
          assert.equal(balance.steps,beforeBalance.steps!-charge.steps);
          assert.equal(balance.events,beforeBalance.events!-charge.events);
          assert.equal(balance.activeScopes,beforeBalance.activeScopes!-charge.activeScopes);
          assert.equal(reserved.meta?.subject_count,Number(pre.meta?.subject_count)+2);
          const sumBudget=(v:ReturnType<typeof allBudget>)=>measure(v.run)+measure(v.local)+v.reservations.reduce((sum,x)=>sum+measure(x),0)+v.quotas.reduce((sum,x)=>sum+measure(x),0);
          assert.equal(Number(reserved.meta?.logical_payload_bytes)-Number(pre.meta?.logical_payload_bytes),sumBudget(reserved)-sumBudget(pre));
          assert.equal(store.reserveRegionEntry(bound,run.id,receipt.run,occ.id).kind,'rejected');
          const done=take(store.settleRootEntry(bound,run.id,receipt)),final=allBudget();
          assert.equal(final.quotas[0]?.remaining_work,quota.remaining_work);
          assert.equal(final.run?.outcome_json,null);
          take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
          assert.equal(store.reserveRegionEntry(bound,run.id,done,occ.id).kind,'rejected');
          assert.deepEqual(allBudget(),final);
          raw2.prepare('UPDATE dh_local_budget SET remaining_work=remaining_work+1 WHERE root_id=? AND occurrence_id=?').run(run.id,occ.id);
          assert.equal(store.reserveRegionEntry(bound,run.id,done,occ.id).kind,'rejected');
          raw2.prepare('UPDATE dh_local_budget SET remaining_work=? WHERE root_id=? AND occurrence_id=?').run(quota.remaining_work,run.id,occ.id);
          assert.deepEqual(allBudget(),final);
        }
      } finally {raw2.close();}
      assert.equal(invoked,0);
    } finally {store?.close();}
  }
  try {
    exercise('catalog-slot',quantity,(v):v is bigint=>typeof v==='bigint'&&v>0n,12n,84n);
    exercise('maintenance-slot',deadline,(v):v is Date=>v instanceof Date&&!Number.isNaN(v.getTime()),new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));
    exercise('limited-slot',quantity,(v):v is bigint=>typeof v==='bigint'&&v>0n,12n,84n,1000);
  } finally {rmSync(dir,{recursive:true,force:true});}
});


test('T03c: actual root entry reservation atomically deducts native resource dimensions across two domains',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-root-reserve-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,now=1000,allow=true;
  const host:TrustedHostPolicy={...policy(()=>known,()=>now),authorize:r=>r.action==='advance'&&!allow?
    {kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined}};
  const options:StoreOptions={path,namespace:'app',storeId:'reserve',declarations:manifest,policy:host};
  const a=definition('catalog-reserve',quantity,manifest,v=>v),b=definition('repair-reserve',deadline,manifest,v=>v);
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const raw=new DatabaseSync(path);
    try {
      function exercise<T>(d:DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'>,input:T):void {
        let bound=take(store!.bind(d));
        const created=take(store!.createRun(bound,d.pin.definitionId+'-entry',input)),id=created.id,table='dh_wf_'+bound.key;
        const claimed=take(store!.claimRun(bound,id,0));
        const snapshot=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id),
          local:raw.prepare('SELECT * FROM '+table+' WHERE run_id=?').get(id),
          reservation:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=?').all(id),
          meta:raw.prepare('SELECT * FROM dh_meta').get()});
        const before=snapshot();
        allow=false;assert.equal(store!.reserveRootEntry(bound,id,claimed).kind,'rejected');allow=true;
        assert.equal(store!.reserveRootEntry(bound,id,{...claimed,epoch:0}).kind,'rejected');
        assert.equal(store!.reserveRootEntry(bound,id,{...claimed,controlRevision:1}).kind,'rejected');
        now=999;assert.deepEqual(store!.reserveRootEntry(bound,id,claimed),{kind:'unknown',code:'CLOCK_UNPROVEN'});now=1000;
        now=6000;assert.deepEqual(store!.reserveRootEntry(bound,id,claimed),{kind:'rejected',code:'DEADLINE_EXPIRED'});now=1000;
        assert.deepEqual(snapshot(),before);
        raw.exec("CREATE TRIGGER reserve_fault BEFORE INSERT ON dh_reservation BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        assert.equal(store!.reserveRootEntry(bound,id,claimed).kind,'rejected');assert.deepEqual(snapshot(),before);
        raw.exec('DROP TRIGGER reserve_fault');
        const reserved=take(store!.reserveRootEntry(bound,id,claimed));
        assert.equal(reserved.run.revision,claimed.revision+1);
        const after=snapshot(),r=after.reservation[0]!;
        const budget=(s:ReturnType<typeof snapshot>)=>JSON.parse(String(s.run?.budget_json)) as {remaining:Record<string,number>;native:{rootCharge:Record<string,number>}};
        const old=budget(before),current=budget(after);
        for(const k of ['calls','steps','work','events','activeScopes','modelCalls','modelRetries']){
          assert.equal(current.remaining[k],old.remaining[k]!-(old.native.rootCharge[k]??0),k);
        }
        assert.equal(current.remaining.activeMs,0);
        assert.equal(r.state,'open');assert.equal(r.active_reserved_ms,1000);
        assert.equal(r.admission_id,reserved.admissionId);assert.equal(r.occurrence_id,id);assert.equal(r.epoch,claimed.epoch);
        assert.equal(after.meta?.subject_count,Number(before.meta?.subject_count)+1);
        assert.deepEqual(after.local?.checkpoint,before.local?.checkpoint);
        assert.equal(after.run?.outcome_json,null);
        const bytes=(v:unknown):number=>v===null||v===undefined?0:v instanceof Uint8Array?v.byteLength:Buffer.byteLength(String(v));
        const measure=(r:Record<string,unknown>|undefined)=>Object.values(r??{}).reduce<number>((sum,v)=>sum+bytes(v),0);
        assert.equal(Number(after.meta?.logical_payload_bytes)-Number(before.meta?.logical_payload_bytes),
          measure(after.run)-measure(before.run)+measure(after.local)-measure(before.local)+measure(r));
        assert.equal(store!.reserveRootEntry(bound,id,claimed).kind,'rejected');
        assert.equal(store!.reserveRootEntry(bound,id,reserved.run).kind,'rejected');
        assert.equal(store!.rootCheckpoint(bound,id,reserved.run,{next:'finish',state:input}).kind,'rejected');
        assert.deepEqual(snapshot(),after);
        take(store!.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(d));
        assert.equal(store.reserveRootEntry(bound,id,reserved.run).kind,'rejected');assert.deepEqual(snapshot(),after);
      }
      exercise(a,12n);exercise(b,new Date('2027-01-01T00:00:00Z'));
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

for(const mode of ['reservation','native-call','native-node','native-actor'] as const) test('T03c: actual dead owner retains cumulative spending: '+mode,async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-root-reserve-kill-'));
  const path=join(dir,'client.sqlite'),empty=DurableRebindManifest.declare(()=>{});
  const leaf=definition('owner-actor-stage',quantity,empty,v=>v);
  const actor:PersistentActor<bigint,bigint>={key:'actor',pin:leaf.pin,input:quantity,output:quantity,stages:['prepare'],
    validateStage:(stage,input)=>stage==='prepare'&&input===12n?{kind:'accepted',value:undefined}:{kind:'rejected',code:'INVALID_DEFINITION'},
    runStage:async()=>{throw Error('parent must not execute actor');}};
  const manifest=mode==='native-actor'?DurableRebindManifest.declare(r=>r.actor(actor)):empty;
  const catalog=definition('owner-catalog',quantity,manifest,v=>v);
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,stopped=false;
  const host:TrustedHostPolicy={...policy(()=>known,()=>Date.now()),confirmFormerStopped:o=>stopped&&!!former&&JSON.stringify(o)===JSON.stringify(former)?
    {kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  let store:DurableClientStore|undefined,child:ReturnType<typeof fork>|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let b=take(store.bind(catalog));
    const created=take(store.createRun(b,'order',12n)),id=created.id;
    const worker=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
    child=fork(worker,[path,id,JSON.stringify(known),randomUUID(),mode],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
    const actual=child;
    const exited=once(actual,'exit').then(([code,signal])=>{stopped=signal==='SIGKILL'||code===0;});
    const ready=await Promise.race([once(actual,'message').then(([message])=>message as {owner:OwnerIncarnation;claimed:RunView}),
      exited.then(()=>{throw Error('child exited before reservation');})]);
    former=ready.owner;const revision=mode==='reservation'?2:mode==='native-actor'?4:3;assert.equal(ready.claimed.revision,revision);
    const raw=new DatabaseSync(path);
    try {
      const row=()=>raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id)!;
      const reservation=()=>raw.prepare('SELECT * FROM dh_reservation WHERE root_id=? AND admission_id=?').get(id,'root:1')!;
      const calls=()=>raw.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'call:%'").all(id);
      const nodes=()=>raw.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND (admission_id LIKE 'node:%' OR admission_id LIKE 'actor:%')").all(id);
      const before=row(),open=reservation(),spentCalls=calls(),openNodes=nodes();
      assert.equal(openNodes.length,mode==='native-node'||mode==='native-actor'?1:0);
      if(mode==='native-node'||mode==='native-actor'){assert.equal(openNodes[0]?.state,'open');assert.equal(openNodes[0]?.active_reserved_ms,0);}
      assert.equal(spentCalls.length,mode==='native-call'?1:0);
      if(mode==='native-call'){assert.equal(spentCalls[0]?.state,'spent');assert.equal(spentCalls[0]?.active_reserved_ms,0);}
      assert.equal(open.state,'open');
      assert.deepEqual(store.claimRun(b,id,revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(row(),before);assert.deepEqual(reservation(),open);assert.deepEqual(nodes(),openNodes);
      assert.equal(actual.kill('SIGKILL'),true);await exited;
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(catalog));
      raw.exec("CREATE TRIGGER recovery_fault BEFORE UPDATE ON dh_reservation BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
      assert.equal(store.claimRun(b,id,revision).kind,'rejected');assert.deepEqual(row(),before);assert.deepEqual(reservation(),open);assert.deepEqual(nodes(),openNodes);
      raw.exec('DROP TRIGGER recovery_fault');
      const recovered=take(store.claimRun(b,id,revision));
      assert.equal(recovered.epoch,2);assert.equal(recovered.phase,'RECOVERING');
      const after=row(),spent=reservation();
      assert.equal(spent.state,'spent');assert.equal(spent.active_reserved_ms,1000);
      const prev=(JSON.parse(String(before.budget_json)) as {remaining:Record<string,number>}).remaining;
      const next=(JSON.parse(String(after.budget_json)) as {remaining:Record<string,number>}).remaining;
      assert.equal(next.activeMs,0);assert.equal(after.outcome_json,null);
      assert.deepEqual(next,{...prev,activeScopes:prev.activeScopes!+1+Number(mode==='native-node'||mode==='native-actor')});
      assert.deepEqual(nodes().map(n=>({...n})),openNodes.map(n=>({...n,state:'spent'})));
      if(mode==='native-actor'){
        const n=nodes()[0]!;
        assert.notEqual(n.occurrence_id,id);
        assert.equal(raw.prepare('SELECT status FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(id,n.occurrence_id)?.status,'pending');
        assert.equal(store.bindInitialNativeSession(b,id,recovered).kind,'rejected');
      }
      assert.deepEqual(store.reserveRootEntry(b,id,recovered),{kind:'rejected',code:'BUDGET_EXHAUSTED'});
      assert.equal(store.reserveRootEntry(b,id,ready.claimed).kind,'rejected');
      assert.deepEqual(row(),after);assert.deepEqual(reservation(),spent);assert.deepEqual(calls(),spentCalls);assert.deepEqual(nodes().map(n=>({...n})),openNodes.map(n=>({...n,state:'spent'})));
      // Raw restored balance cannot be accepted against the exact reservation history.
      raw.prepare('UPDATE dh_runs SET budget_json=? WHERE run_id=?').run(JSON.stringify({...JSON.parse(String(after.budget_json)) as object,remaining:{...next,activeMs:1000}}),id);
      assert.equal(store.reserveRootEntry(b,id,recovered).kind,'rejected');
      raw.prepare('UPDATE dh_runs SET budget_json=? WHERE run_id=?').run(after.budget_json,id);
    } finally {raw.close();}
  } finally {
    if(child&&child.exitCode===null&&child.signalCode===null){const ended=once(child,'exit');child.kill('SIGKILL');await ended;}
    store?.close();rmSync(dir,{recursive:true,force:true});
  }
});

test('T03c: same live receipt settles monotonic elapsed exactly once, no cumulative refund or reopen proof',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-root-settle-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined;
  const options:StoreOptions={path,namespace:'app',storeId:'settle',declarations:manifest,policy:policy(()=>known,()=>1000)};
  const a=definition('catalog-settle',quantity,manifest,v=>v),b=definition('repair-settle',deadline,manifest,v=>v);
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const raw=new DatabaseSync(path);
    try {
      const exercise=<T>(d:DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'>,input:T,overrun:boolean):void=>{
        const bound=take(store!.bind(d)),created=take(store!.createRun(bound,d.pin.definitionId,input)),id=created.id;
        const claimed=take(store!.claimRun(bound,id,0));
        const receipt=take(store!.reserveRootEntry(bound,id,claimed));
        const snapshot=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id),reservation:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=?').get(id),meta:raw.prepare('SELECT * FROM dh_meta').get(),local:raw.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(id)});
        const before=snapshot();
        assert.equal(store!.settleRootEntry(bound,id,{...receipt}).kind,'rejected');
        assert.equal(store!.settleRootEntry(bound,'foreign',receipt).kind,'rejected');
        raw.exec("CREATE TRIGGER settle_fault BEFORE UPDATE ON dh_reservation BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        assert.equal(store!.settleRootEntry(bound,id,receipt).kind,'rejected');assert.deepEqual(snapshot(),before);
        raw.exec('DROP TRIGGER settle_fault');
        const start=performance.now();
        if(overrun) Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,1050);
        else Atomics.wait(new Int32Array(new SharedArrayBuffer(4)),0,0,20);
        const elapsed=Math.floor(performance.now()-start);
        const settled=take(store!.settleRootEntry(bound,id,receipt)),after=snapshot();
        const old=(JSON.parse(String(before.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
        const next=(JSON.parse(String(after.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
        const charge=JSON.parse(String(after.reservation?.charge_json)) as {consumedMs:number;charge:Record<string,number>};
        assert.equal(after.reservation?.state,'settled');assert.equal(settled.revision,receipt.run.revision+1);
        assert.ok(charge.consumedMs>=Math.min(1000,elapsed));assert.ok(charge.consumedMs<=1000);
        assert.deepEqual(next,{...old,activeScopes:old.activeScopes!+1,activeMs:1000-charge.consumedMs});
        if(overrun) assert.equal(charge.consumedMs,1000);
        else assert.ok(charge.consumedMs<1000);
        assert.equal(after.meta?.subject_count,before.meta?.subject_count);
        assert.equal(after.run?.outcome_json,null);
        assert.equal(store!.settleRootEntry(bound,id,receipt).kind,'rejected');
        assert.equal(store!.reserveRootEntry(bound,id,settled).kind,'rejected');
        assert.deepEqual(snapshot(),after);
        take(store!.close());store=take(DurableClientStore.open(options,'open-known'));
        const rebound=take(store.bind(d));
        assert.equal(store.settleRootEntry(rebound,id,receipt).kind,'rejected');
        assert.equal(store.reserveRootEntry(rebound,id,settled).kind,'rejected');
        assert.deepEqual(snapshot(),after);
        // A second unsettled reservation cannot regain its process-local receipt after reopening.
        const another=take(store.createRun(rebound,d.pin.definitionId+'-reopen',input));
        const live=take(store.reserveRootEntry(rebound,another.id,take(store.claimRun(rebound,another.id,0))));
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));
        assert.equal(store.settleRootEntry(take(store.bind(d)),another.id,live).kind,'rejected');
        assert.equal(raw.prepare('SELECT state FROM dh_reservation WHERE root_id=?').get(another.id)?.state,'open');
      };
      exercise(a,12n,false);exercise(b,new Date('2027-01-01T00:00:00Z'),true);
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03c: original native Session root ticket is issued after durable commit and settled by actual scope close',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-native-admission-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,entered=0,leafCalls=0;const now=1000;
  const options:StoreOptions={path,namespace:'app',storeId:'native-admission',declarations:manifest,policy:policy(()=>known,()=>now)};
  const catalog=definition('catalog-native-admission',quantity,manifest,v=>v),repair=definition('repair-native-admission',deadline,manifest,v=>v);
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const raw=new DatabaseSync(path);
    try {
      async function exercise<T>(d:DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'>,input:T,failSettlement:boolean):Promise<void> {
        const bound=take(store!.bind(d)),created=take(store!.createRun(bound,d.pin.definitionId,input)),id=created.id;
        const claimed=take(store!.claimRun(bound,id,0));
        const snapshot=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id),
          local:raw.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(id),
          reservation:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=? AND admission_id=?').get(id,'root:1'),calls:raw.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'call:%' ORDER BY admission_id").all(id),meta:raw.prepare('SELECT * FROM dh_meta').get()});
        const before=snapshot(),first=take(store!.bindInitialNativeSession(bound,id,claimed));
        const initialEntries=entered;
        raw.exec("CREATE TRIGGER native_reserve_fault BEFORE INSERT ON dh_reservation BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        const denied=await first.run(()=>{entered++;return {status:'COMPLETE',value:input};},d.completion);
        assert.equal(denied.status,'FAILED');assert.equal(entered,initialEntries);assert.deepEqual(snapshot(),before);
        raw.exec('DROP TRIGGER native_reserve_fault');
        const stale=take(store!.bindInitialNativeSession(bound,id,claimed));
        const session=take(store!.bindInitialNativeSession(bound,id,claimed));
        const result=await session.run(async root=>{
          entered++;
          assert.equal(root.runId,id);assert.equal(root.scopeId,id);
          const observed=snapshot();
          assert.equal(observed.reservation?.state,'open');
          assert.equal(observed.run?.revision,claimed.revision+1);
          const stored=(JSON.parse(String(observed.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
          const local=root.remaining();
          assert.equal(local.calls,stored.calls);assert.equal(local.steps,stored.steps);
          const initialLeaves=leafCalls;
          raw.exec("CREATE TRIGGER native_call_fault BEFORE INSERT ON dh_reservation WHEN NEW.admission_id LIKE 'call:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          const deniedLeaf=await root.work(1,()=>{leafCalls++;return {status:'COMPLETE',value:input};});
          assert.equal(deniedLeaf.status,'FAILED');assert.equal(leafCalls,initialLeaves);assert.deepEqual(snapshot(),observed);
          raw.exec('DROP TRIGGER native_call_fault');
          const work=await root.work(1,()=>{
            leafCalls++;
            const committed=snapshot();
            assert.equal(committed.calls.length,1);
            assert.equal(committed.calls[0]?.state,'spent');
            assert.equal(committed.calls[0]?.active_reserved_ms,0);
            assert.equal(committed.reservation?.state,'open');
            assert.equal(committed.run?.revision,claimed.revision+2);
            return {status:'COMPLETE',value:input};
          });
          assert.equal(work.status,'COMPLETE');
          const second=await root.work(2,()=>{leafCalls++;return {status:'COMPLETE',value:input};});
          assert.equal(second.status,'COMPLETE');
          const afterWork=snapshot();
          assert.equal(afterWork.calls.length,2);
          const remaining=(JSON.parse(String(afterWork.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
          assert.equal(remaining.calls,stored.calls!-2);assert.equal(remaining.steps,stored.steps!-2);
          assert.equal(remaining.work,stored.work!-3-8*41);
          assert.equal(remaining.activeMs,stored.activeMs);
          const deniedChild=await root.child(0,()=>{leafCalls++;return {status:'COMPLETE',value:input};});
          assert.equal(deniedChild.status,'FAILED');assert.equal(leafCalls,initialLeaves+2);
          assert.deepEqual(snapshot(),afterWork);
          const staleResult=await stale.run(()=>{entered++;return {status:'COMPLETE',value:input};},d.completion);
          assert.equal(staleResult.status,'FAILED');assert.equal(entered,initialEntries+1);
          if(failSettlement) raw.exec("CREATE TRIGGER native_settlement_fault BEFORE UPDATE ON dh_reservation BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          return {status:'FAILED',reason:{code:'FIXTURE_STOP',message:'No business execution admitted'}};
        },d.completion);
        assert.equal(entered,initialEntries+1);assert.equal(result.status,'FAILED');
        const final=snapshot();
        assert.equal(final.run?.outcome_json,null);
        assert.equal(final.run?.phase,'RUNNING');
        assert.equal(final.reservation?.state,failSettlement?'open':'settled');
        if(failSettlement){
          if(result.status==='FAILED') assert.equal(result.reason.code,'WORKFLOW_DURABLE_ADMISSION');
          assert.equal(session.dispositions().some(x=>x.kind==='scope'&&x.phase==='closed'),false);
          raw.exec('DROP TRIGGER native_settlement_fault');
        } else {
          if(result.status==='FAILED') assert.equal(result.reason.code,'FIXTURE_STOP');
          assert.equal(session.dispositions().some(x=>x.kind==='scope'&&x.phase==='closed'&&x.runId===id&&x.scopeId===id),true);
          assert.equal(final.run?.revision,claimed.revision+4);
        }
        assert.equal((await session.run(()=>{entered++;return {status:'COMPLETE',value:input};},d.completion)).status,'FAILED');
        assert.equal(entered,initialEntries+1);assert.equal(final.calls.length,2);
        assert.deepEqual(snapshot(),final);
      }
      await exercise(catalog,12n,false);
      await exercise(repair,new Date('2027-01-01T00:00:00Z'),true);
      const b=take(store.bind(catalog)),run=take(store.createRun(b,'unpublished-candidate',12n));
      const candidate=take(store.bindInitialNativeSession(b,run.id,take(store.claimRun(b,run.id,0))));
      let completionCalls=0;
      const result=await candidate.run(()=>({status:'COMPLETE',value:84n}),{...catalog.completion,
        validate:()=>{completionCalls++;return {status:'COMPLETE',value:undefined};}});
      assert.equal(result.status,'FAILED');assert.equal(completionCalls,0);
      const row=raw.prepare('SELECT phase,outcome_json,result_revision FROM dh_runs WHERE run_id=?').get(run.id);
      assert.equal(row?.phase,'RUNNING');assert.equal(row?.outcome_json,null);assert.equal(row?.result_revision,null);
      assert.equal(raw.prepare('SELECT state FROM dh_reservation WHERE root_id=?').get(run.id)?.state,'settled');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03c: fixed read-only native node enters only after durable prepay and releases occupancy after actual post/cleanup',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-fixed-node-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined;
  const options:StoreOptions={path,namespace:'app',storeId:'fixed-node',declarations:manifest,policy:policy(()=>known,()=>1000)};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const raw=new DatabaseSync(path);
    try {
      async function exercise<T>(d:DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'>,input:T,output:T,failClose:boolean):Promise<void>{
        const b=take(store!.bind(d)),run=take(store!.createRun(b,d.pin.definitionId,input)),id=run.id;
        const claimed=take(store!.claimRun(b,id,0)),session=take(store!.bindInitialNativeSession(b,id,claimed));
        const row=()=>raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id)!;
        const nodes=()=>raw.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'node:%'").all(id);
        const balance=()=> (JSON.parse(String(row().budget_json)) as {remaining:Record<string,number>}).remaining;
        const good=<V>(value:V)=>({status:'COMPLETE' as const,value});
        const log:string[]=[];
        const node={id:'pure-transform',goal:'typed transform',requiredKnowledge:[],replay:'pure-read-only' as const,
          before:()=>{assert.equal(nodes()[0]?.state,'open');log.push('before');return good(undefined);},
          run:async(_input:T,ctx:import('../../src/native-workflow-composition.js').NativeWorkflowContext)=>{assert.equal(nodes()[0]?.state,'open');log.push('run');
            assert.equal((await ctx.work(1,()=>{throw Error('nested work not admitted');})).status,'FAILED');return good(output);},
          after:()=>{assert.equal(nodes()[0]?.state,'open');log.push('after');return good(undefined);},
          project:()=>{log.push('project');return {effect:'none' as const,detail:null};}};
        const opts={knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:d.pin.definitionId,revisions:new Map()}})},current:()=>true};
        const result=await session.run(async root=>{
          const prior=balance();
          const before=row();
          raw.exec("CREATE TRIGGER fixed_node_fault BEFORE INSERT ON dh_reservation WHEN NEW.admission_id LIKE 'node:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          assert.equal((await root.node(node,input,opts)).status,'FAILED');assert.deepEqual(log,[]);assert.deepEqual(row(),before);
          raw.exec('DROP TRIGGER fixed_node_fault');
          assert.equal((await root.node({...node,replay:'never'},input,opts)).status,'FAILED');assert.deepEqual(log,[]);
          if(failClose)raw.exec("CREATE TRIGGER fixed_node_close_fault BEFORE UPDATE ON dh_reservation WHEN OLD.admission_id LIKE 'node:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          const value=await root.node(node,input,opts);
          assert.deepEqual(log,['before','run','after','project']);
          const n=nodes()[0]!,after=balance();
          const charge=(JSON.parse(String(n.charge_json)) as {charge:Record<string,number>}).charge;
          assert.equal(n.active_reserved_ms,0);
          assert.equal(n.state,failClose?'open':'settled');
          assert.equal(after.calls,prior.calls!-charge.calls!);assert.equal(after.steps,prior.steps!-charge.steps!);
          assert.equal(after.work,prior.work!-charge.work!);assert.equal(after.events,prior.events!-charge.events!);
          assert.equal(after.activeMs,prior.activeMs);
          assert.equal(after.activeScopes,prior.activeScopes!-(failClose?1:0));
          if(failClose){assert.equal(value.status,'FAILED');assert.equal((await root.work(1,()=>{throw Error('not admitted');})).status,'FAILED');}
          else assert.deepEqual(value,good(output));
          return {status:'FAILED',reason:{code:'FIXTURE_STOP',message:'No durable result publication'}};
        },d.completion);
        assert.equal(result.status,'FAILED');assert.equal(row().outcome_json,null);
        assert.equal(raw.prepare('SELECT state FROM dh_reservation WHERE root_id=? AND admission_id=?').get(id,'root:1')?.state,failClose?'open':'settled');
        assert.equal(session.dispositions().some(x=>x.kind==='node'&&x.phase==='disposition'&&x.acceptance==='accepted'),!failClose);
        if(failClose)raw.exec('DROP TRIGGER fixed_node_close_fault');
      }
      await exercise(definition('catalog-node',quantity,manifest,v=>v),12n,84n,false);
      await exercise(definition('repair-node',deadline,manifest,v=>v),new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),true);
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

import { executeDeclaredActorStage } from '../../src/native-workflow-composition.js';

test('T03c: declared actor stage uses exact durable occurrence identity, typed input and original actor lifecycle',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-declared-actor-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,output:T,failClose:boolean):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{});
    const leaf=definition(id+'-stage',codec,empty,v=>v);
    let known:KnownStoreIdentity|undefined,stageCurrent=true,entered=0,scopeId='';
    let checkAdmission:()=>void=()=>{};
    const actor:PersistentActor<T,T>={key:'actor',pin:leaf.pin,input:codec,output:codec,stages:['prepare','finish'],
      validateStage:(stage,v)=>stageCurrent&&stage==='prepare'&&Buffer.from(JSON.stringify(codec.encode(v))).equals(Buffer.from(JSON.stringify(codec.encode(input))))?
        {kind:'accepted',value:undefined}:{kind:'rejected',code:'INVALID_DEFINITION'},
      runStage:async(stage,v,scope)=>{
        entered++;assert.equal(stage,'prepare');assert.deepEqual(v,input);assert.equal(scope.scopeId,scopeId);
        checkAdmission();
        assert.equal((await scope.work(1,()=>{throw Error('nested work not admitted');})).status,'FAILED');
        return {status:'COMPLETE',value:output};
      }};
    const manifest=DurableRebindManifest.declare(r=>r.actor(actor));
    const def=definition(id,codec,manifest,v=>v);
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      const bound=take(store.bind(def)),run=take(store.createRun(bound,'request',input));
      const claimed=take(store.claimRun(bound,run.id,0));
      const pending=take(store.rootCheckpoint(bound,run.id,claimed,{next:'finish',state:input,
        pending:{parentId:run.id,kind:'actor',declaration:actor,instanceKey:'stage-1',input,stage:'prepare'}}));
      const occurrence=pending.pending[0]!;scopeId=occurrence.id;
      const session=take(store.bindInitialNativeSession(bound,run.id,pending.run));
      const sql=new DatabaseSync(path);
      try{
        const snapshot=()=>({run:sql.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(run.id),
          local:sql.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(run.id),
          occurrence:sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(run.id,scopeId),
          reservations:sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(run.id),meta:sql.prepare('SELECT * FROM dh_meta').get()});
        const actorRow=()=>snapshot().reservations.find(r=>String(r.admission_id).startsWith('actor:'));
        const budget=(s:ReturnType<typeof snapshot>)=>(JSON.parse(String(s.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
        const result=await session.run(async root=>{
          const before=snapshot();
          assert.equal((await executeDeclaredActorStage(root,'foreign')).status,'FAILED');
          stageCurrent=false;
          assert.equal((await executeDeclaredActorStage(root,scopeId)).status,'FAILED');
          stageCurrent=true;assert.equal(entered,0);assert.deepEqual(snapshot(),before);
          sql.exec("CREATE TRIGGER actor_entry_fault BEFORE INSERT ON dh_reservation WHEN NEW.admission_id LIKE 'actor:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          assert.equal((await executeDeclaredActorStage(root,scopeId)).status,'FAILED');assert.equal(entered,0);assert.deepEqual(snapshot(),before);
          sql.exec('DROP TRIGGER actor_entry_fault');
          checkAdmission=()=>{
            const r=actorRow()!,data=JSON.parse(String(r.charge_json)) as {id:string;stage:string;pinDigest:string;inputDigest:string;charge:Record<string,number>};
            assert.equal(r.state,'open');assert.equal(r.occurrence_id,scopeId);assert.equal(r.active_reserved_ms,0);
            assert.deepEqual([data.id,data.stage,data.pinDigest,data.inputDigest],[scopeId,'prepare',occurrence.pinDigest,occurrence.inputDigest]);
            const a=budget(before),b=budget(snapshot());
            for(const key of ['calls','steps','work','events','activeScopes']) assert.equal(b[key],a[key]!-data.charge[key]!);
            assert.equal(b.activeMs,a.activeMs);
            assert.equal(snapshot().occurrence?.status,'pending');
          };
          if(failClose)sql.exec("CREATE TRIGGER actor_close_fault BEFORE UPDATE ON dh_reservation WHEN OLD.admission_id LIKE 'actor:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          const value=await executeDeclaredActorStage(root,scopeId);
          assert.equal(entered,1);
          assert.equal(actorRow()?.state,failClose?'open':'settled');
          if(failClose)assert.equal(value.status,'FAILED');
          else assert.deepEqual(value,{status:'COMPLETE',value:output});
          const after=snapshot();
          assert.equal((await executeDeclaredActorStage(root,scopeId)).status,'FAILED');
          assert.equal(entered,1);assert.deepEqual(snapshot(),after);
          assert.equal(after.occurrence?.status,'pending');assert.equal(after.run?.outcome_json,null);
          return {status:'FAILED',reason:{code:'FIXTURE_STOP',message:'No durable result publication'}};
        },def.completion);
        assert.equal(result.status,'FAILED');assert.equal(entered,1);
        assert.equal(actorRow()?.state,failClose?'open':'settled');
        assert.equal(snapshot().reservations.find(r=>r.admission_id==='root:1')?.state,failClose?'open':'settled');
        assert.equal(session.dispositions().some(o=>o.kind==='scope'&&o.scopeId===scopeId&&o.phase==='closed'),!failClose);
        if(failClose)sql.exec('DROP TRIGGER actor_close_fault');
        assert.equal(snapshot().run?.outcome_json,null);
        assert.equal(snapshot().occurrence?.status,'pending');
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('catalog-actor',quantity,12n,84n,false);
    await exercise('repair-actor',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),true);
  }finally{rmSync(dir,{recursive:true,force:true});}
});

import { executeDeclaredRegion } from '../../src/native-workflow-composition.js';

test('T03c: declared initial Region executes native stages with exact root and local debits',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-live-region-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,output:T,localWork:number,fault:boolean):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{});
    const leaf=definition(id+'-leaf',codec,empty,v=>v);
    const log:string[]=[];
    const ok=<V>(value:V)=>({status:'COMPLETE' as const,value});
    let check:(stage:string,scopeId:string)=>void=()=>{};
    const frame={epoch:0,context:{scope:id,revisions:new Map<string,string>()}};
    const d:WorkflowRegionDefinition<T,T>={id:id+'-region',goal:'typed original plan',constraints:[],
      limits:{maxWork:localWork,maxDescendantDepth:1,maxCandidateBytes:1024,maxJsonDepth:8,maxJsonItems:100,maxNodes:2,maxBindings:2,maxEdits:1,maxProjectionBytes:1024},
      capabilities:[],knowledge:{maxItems:1,equal:Object.is,current:()=>frame},current:()=>true,
      requiredKnowledge:[],optionalKnowledge:[],contextSlots:{},layout:[],replay:'pure-read-only',
      refresh:(value,scope)=>{assert.deepEqual(value,input);check('refresh',scope.scopeId);log.push('refresh');return ok({changed:[],dependencies:[],observations:[],slotEvidence:{}});},
      plan:v=>{check('plan',v.regionId);log.push('plan');return ok({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:'finish',edits:[]}});},
      admit:v=>{check('admit',v.regionId);log.push('admit');return ok(undefined);},canSkip:()=>ok(undefined),canRebind:()=>ok(undefined),
      complete:v=>{check('complete',v.regionId);log.push('complete');return ok(output);}};
    const region:PersistentRegion<T,T>={key:'region',pin:leaf.pin,input:codec,output:codec,definition:d};
    const manifest=DurableRebindManifest.declare(r=>r.region(region)),base=definition(id,codec,manifest,v=>v);
    const def={...base,control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxWork:3000000}};}};
    let known:KnownStoreIdentity|undefined,store:DurableClientStore|undefined;
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      const b=take(store.bind(def)),run=take(store.createRun(b,'request',input)),claimed=take(store.claimRun(b,run.id,0));
      const pending=take(store.rootCheckpoint(b,run.id,claimed,{next:'finish',state:input,pending:{parentId:run.id,kind:'region',declaration:region,instanceKey:'region-1',input}}));
      const occ=pending.pending[0]!;
      const draft={version:1,rootId:run.id,occurrenceId:occ.id,pinDigest:occ.pinDigest,scopeId:occ.id,planRevision:0,factRevision:0,feedbackRevision:0,observationSequence:0,nodes:[],slots:[],edits:[],obligations:[]};
      const published=take(store.rootCheckpoint(b,run.id,pending.run,{next:'finish',state:input,region:{id:occ.id,projection:draft}}));
      const session=take(store.bindInitialNativeSession(b,run.id,published.run));
      const sql=new DatabaseSync(path);
      try{
        const snapshot=()=>({run:sql.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(run.id),local:sql.prepare('SELECT * FROM dh_wf_'+b.key+' WHERE run_id=?').get(run.id),
          rows:sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(run.id),quotas:sql.prepare('SELECT * FROM dh_local_budget WHERE root_id=?').all(run.id),
          occurrence:sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(run.id,occ.id),meta:sql.prepare('SELECT * FROM dh_meta').get()});
        const balance=(v:ReturnType<typeof snapshot>)=>(JSON.parse(String(v.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
        const live=(v:ReturnType<typeof snapshot>)=>v.rows.find(r=>String(r.admission_id).startsWith('region-live:'));
        const ops=(v:ReturnType<typeof snapshot>)=>v.rows.filter(r=>String(r.admission_id).startsWith('region-op:'));
        let callbackError:unknown;
        const result=await session.run(async root=>{
          try {
          const before=snapshot();
          assert.equal((await executeDeclaredRegion(root,'foreign')).status,'FAILED');
          sql.exec("CREATE TRIGGER region_live_fault BEFORE INSERT ON dh_local_budget BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          assert.equal((await executeDeclaredRegion(root,occ.id)).status,'FAILED');
          assert.deepEqual(snapshot(),before);assert.deepEqual(log,[]);
          sql.exec('DROP TRIGGER region_live_fault');
          check=(_stage,scopeId)=>{
            assert.equal(scopeId,occ.id);
            const observed=snapshot(),entry=live(observed)!;
            assert.equal(entry.state,'open');assert.equal(entry.occurrence_id,occ.id);assert.equal(entry.active_reserved_ms,0);
            const data=JSON.parse(String(entry.charge_json)) as {pinDigest:string;inputDigest:string;charge:Record<string,number>};
            assert.equal(data.pinDigest,occ.pinDigest);assert.equal(data.inputDigest,occ.inputDigest);
            const charges=[data.charge,...ops(observed).map(x=>(JSON.parse(String(x.charge_json)) as {charge:Record<string,number>}).charge)];
            const total=(k:string)=>charges.reduce((n,c)=>n+(c[k]??0),0);
            assert.equal(balance(observed).work,balance(before).work!-total('work'));
            assert.equal(observed.quotas[0]?.remaining_work,localWork-total('work'));
            assert.equal(observed.quotas[0]?.occurrence_id,occ.id);
            assert.equal(balance(observed).calls,balance(before).calls!-total('calls'));
            assert.equal(balance(observed).activeMs,balance(before).activeMs);
            assert.ok(ops(observed).length>0);assert.ok(ops(observed).every(x=>x.state==='spent'&&x.active_reserved_ms===0));
          };
          if(fault)sql.exec("CREATE TRIGGER region_op_fault BEFORE INSERT ON dh_reservation WHEN NEW.admission_id LIKE 'region-op:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          const value=await executeDeclaredRegion(root,occ.id);
          const after=snapshot();
          assert.equal(live(after)?.state,'settled');
          if(fault||localWork<200000){assert.equal(value.status,'FAILED');assert.deepEqual(log,[]);assert.equal(ops(after).length,0);}
          else {assert.deepEqual(value,ok(output));assert.deepEqual(log,['refresh','plan','admit','complete']);assert.equal(ops(after).length,5);}
          if(fault)sql.exec('DROP TRIGGER region_op_fault');
          assert.equal((await executeDeclaredRegion(root,occ.id)).status,'FAILED');assert.deepEqual(snapshot(),after);
          assert.equal(after.occurrence?.status,'pending');assert.equal(after.run?.outcome_json,null);
          return {status:'FAILED',reason:{code:'FIXTURE_STOP',message:'No durable result publication'}};
          } catch(e){callbackError=e;throw e;}
        },def.completion);
        if(callbackError) throw callbackError;
        assert.equal(result.status,'FAILED');
        if(result.status==='FAILED') assert.equal(result.reason.code,'FIXTURE_STOP');
        const after=snapshot();assert.equal(live(after)?.state,'settled');assert.equal(after.rows.find(r=>r.admission_id==='root:1')?.state,'settled');
        assert.equal(after.run?.outcome_json,null);assert.equal(after.occurrence?.status,'pending');
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('catalog-region-live',quantity,12n,84n,2000000,false);
    await exercise('maintenance-region-live',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),2000000,false);
    await exercise('limited-region-live',quantity,12n,84n,150000,false);
    await exercise('fault-region-live',quantity,12n,84n,2000000,true);
  }finally{rmSync(dir,{recursive:true,force:true});}
});

for(const mode of ['native-safe','native-unsealed'] as const) test('T03b: actual process death at registered continuation '+mode,async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-native-continuation-kill-'));
  const path=join(dir,'client.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
  const base=definition('owner-catalog',quantity,manifest,v=>v);
  let entered=0,validated=0;
  const catalog={...base,completion:{...base.completion,validate:(v:bigint)=>{
    validated++;assert.equal(v,168n);return {status:'COMPLETE' as const,value:undefined};}},
    continuations:{finish:async(_ctx:unknown,v:bigint)=>{
      entered++;assert.equal(v,84n);return {kind:'complete' as const,outcome:{status:'COMPLETE' as const,value:v*2n}};
    }}};
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,stopped=false;
  const host:TrustedHostPolicy={...policy(()=>known,()=>Date.now()),confirmFormerStopped:o=>stopped&&!!former&&JSON.stringify(o)===JSON.stringify(former)?
    {kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  let store:DurableClientStore|undefined,child:ReturnType<typeof fork>|undefined;
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let bound=take(store.bind(catalog));const created=take(store.createRun(bound,'order',12n)),id=created.id;
    child=fork(fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url)),
      [path,id,JSON.stringify(known),randomUUID(),mode],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
    const actual=child;
    const exited=once(actual,'exit').then(([code,signal])=>{stopped=signal==='SIGKILL';assert.equal(code,null);assert.equal(signal,'SIGKILL');});
    const ready=await Promise.race([once(actual,'message').then(([message])=>message as {owner:OwnerIncarnation;claimed:RunView}),
      exited.then(()=>{throw Error('worker exited before continuation barrier');})]);
    former=ready.owner;
    const raw=new DatabaseSync(path);
    try{
      const snapshot=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id),
        local:raw.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(id),
        occ:raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=?').get(id),
        res:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(id),meta:raw.prepare('SELECT * FROM dh_meta').get()});
      const before=snapshot();
      const root=before.res.find(r=>r.admission_id==='root:1')!;
      assert.equal(root.state,mode==='native-safe'?'settled':'open');
      assert.equal(before.run?.outcome_json,null);
      assert.equal(before.occ?.revision,mode==='native-safe'?1:0);
      assert.equal((JSON.parse(Buffer.from(before.local?.checkpoint as Uint8Array).toString('utf8')) as {stateJson:string}).stateJson,mode==='native-safe'?'"84"':'"12"');
      assert.deepEqual(await store.resumeBound(bound,id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(snapshot(),before);assert.equal(entered,0);
      assert.equal(actual.kill('SIGKILL'),true);await exited;
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(catalog));
      const result=await store.resumeBound(bound,id,ready.claimed.revision);
      const final=snapshot();
      if(mode==='native-unsealed'){
        assert.notEqual(result.kind,'accepted');assert.equal(entered,0);assert.equal(validated,0);
        assert.equal(final.run?.phase,'RECOVERING');assert.equal(final.run?.outcome_json,null);
        assert.equal(final.res.find(r=>r.admission_id==='root:1')?.state,'spent');
        assert.deepEqual(final.local?.checkpoint,before.local?.checkpoint);
        assert.equal(final.res.length,before.res.length);
        assert.equal((JSON.parse(String(final.run?.budget_json)) as {remaining:{activeMs:number}}).remaining.activeMs,0);
      }else{
        assert.equal(take(result).phase,'SUCCEEDED');assert.equal(entered,1);assert.equal(validated,1);
        assert.equal(final.run?.epoch,2);assert.equal(final.run?.deadline_ms,before.run?.deadline_ms);
        assert.equal(final.res.find(r=>r.admission_id==='root:2')?.state,'settled');
        assert.deepEqual(final.res.filter(r=>r.epoch===1),before.res);
        const old=(JSON.parse(String(before.run?.budget_json)) as {remaining:{calls:number;activeMs:number}}).remaining;
        const newBalance=(JSON.parse(String(final.run?.budget_json)) as {remaining:{calls:number;activeMs:number}}).remaining;
        assert.equal(newBalance.calls,old.calls-2);assert.ok(newBalance.activeMs<old.activeMs);
        assert.deepEqual(take(store.readInitialResult(bound,id)).outcome,{status:'COMPLETE',value:168n});
      }
    }finally{raw.close();}
  }finally{
    if(child&&child.exitCode===null&&child.signalCode===null){const ended=once(child,'exit');child.kill('SIGKILL');await ended;}
    store?.close();rmSync(dir,{recursive:true,force:true});
  }
});

test('T03c: configured active slice bounds actual native epochs without resetting the total',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-active-slice-'));
  const manifest=DurableRebindManifest.declare(()=>{});
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,slice:number):Promise<void>{
    const path=join(dir,id+'.sqlite');
    let known:KnownStoreIdentity|undefined,entered=0;
    const base=definition(id,codec,manifest,v=>v);
    const d:typeof base={...base,control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxActiveMs:3000}};},
      continuations:{finish:async(_ctx,v)=>{entered++;if(entered===1)return {kind:'checkpoint',next:'finish',state:next};
        assert.deepEqual(v,next);return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}}};
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>Date.now()),limits:{activeSliceMs:slice}};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let b=take(store.bind(d));const created=take(store.createRun(b,id,input));
      const sql=new DatabaseSync(path);
      try{
        const rows=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'root:%' ORDER BY epoch").all(created.id);
        const balance=()=> (JSON.parse(String(sql.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(created.id)?.budget_json)) as {remaining:{activeMs:number}}).remaining.activeMs;
        const first=take(await store.resumeBound(b,created.id,created.revision));
        assert.equal(first.phase,'RUNNING');assert.equal(entered,1);
        const prior=rows()[0]!;assert.equal(prior.active_reserved_ms,slice);assert.equal(prior.state,'settled');
        const left=balance();assert.ok(left>0&&left<3000);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(d));
        const finished=take(await store.resumeBound(b,created.id,first.revision));
        assert.equal(finished.phase,'SUCCEEDED');assert.equal(entered,2);
        const all=rows();assert.equal(all.length,2);assert.deepEqual(all[0],prior);
        assert.equal(all[1]?.active_reserved_ms,Math.min(slice,left));assert.equal(all[1]?.state,'settled');
        assert.ok(balance()<left);assert.deepEqual(take(store.readInitialResult(b,created.id)).outcome,{status:'COMPLETE',value:next});
        sql.prepare("UPDATE dh_reservation SET active_reserved_ms=? WHERE root_id=? AND admission_id='root:1'").run(slice+1,created.id);
        assert.equal(store.readInitialResult(b,created.id).kind,'rejected');
        sql.prepare("UPDATE dh_reservation SET active_reserved_ms=? WHERE root_id=? AND admission_id='root:1'").run(slice-1,created.id);
        assert.equal(store.readInitialResult(b,created.id).kind,'rejected');
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('catalog-slice',quantity,12n,84n,500);
    await exercise('maintenance-slice',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),1600);
  }finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03c: actual native activity beyond the configured slice cannot publish or replay completion',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-slice-expiry-'));
  const manifest=DurableRebindManifest.declare(()=>{}),path=join(dir,'client.sqlite');
  let known:KnownStoreIdentity|undefined,entered=0,validated=0;
  const base=definition('slow-catalog',quantity,manifest,v=>v);
  const d:typeof base={...base,control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxActiveMs:3000}};},
    completion:{...base.completion,validate:()=>{validated++;return {status:'COMPLETE',value:undefined};}},
    continuations:{finish:async(ctx,v)=>{entered++;await new Promise<void>(resolve=>setTimeout(resolve,400));
      assert.equal(ctx.root.signal.aborted,true);return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}}};
  const options:StoreOptions={path,namespace:'app',storeId:'slice-expiry',declarations:manifest,policy:policy(()=>known,()=>Date.now()),limits:{activeSliceMs:200}};
  let store:DurableClientStore|undefined;
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const b=take(store.bind(d)),created=take(store.createRun(b,'slow',12n));
    const reply=await store.resumeBound(b,created.id,created.revision);
    assert.notEqual(reply.kind,'accepted');assert.equal(entered,1);assert.equal(validated,0);
    const sql=new DatabaseSync(path);
    try{
      const row=sql.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(created.id)!;
      const root=sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id='root:1'").get(created.id)!;
      assert.equal(root.active_reserved_ms,200);assert.equal(row.outcome_json,null);assert.notEqual(row.phase,'SUCCEEDED');
      assert.notEqual((await store.resumeBound(b,created.id,Number(row.revision))).kind,'accepted');assert.equal(entered,1);
    }finally{sql.close();}
  }finally{store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03b: declared child physical state is typed, atomic and never an independently executable root',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-child-state-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,state:T):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{});
    let known:KnownStoreIdentity|undefined,initialized=0,denyChild=false,withdraw=false,now=1000;
    const child=definition(id+'-child',codec,empty,v=>{assert.deepEqual(v,input);initialized++;if(withdraw)denyChild=true;return state;});
    const other=definition(id+'-other',codec,empty,v=>v);
    const slot={key:'child',pin:child.pin,input:child.input,output:child.output};
    const registry=DurableRebindManifest.declare(r=>r.child(slot,child));
    const root=definition(id+'-root',codec,registry,v=>v);
    const host=policy(()=>known,()=>now);
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:registry,policy:{...host,
      authorize:r=>denyChild&&r.action==='create'&&r.runId!==undefined?{kind:'rejected',code:'SCOPE_DENIED'}:host.authorize(r)}};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let a=take(store.bind(root)),b=take(store.bind(child));const foreign=take(store.bind(other));
      const created=take(store.createRun(a,'root',input)),claimed=take(store.claimRun(a,created.id,0));
      const staged=take(store.rootCheckpoint(a,created.id,claimed,{next:'finish',state:input,pending:{parentId:created.id,kind:'child',declaration:slot,instanceKey:'one',input}}));
      const idChild=staged.pending[0]!.id;
      const raw=new DatabaseSync(path);
      try{
        const table='dh_wf_'+b.key;
        const snapshot=()=>({runs:raw.prepare('SELECT * FROM dh_runs ORDER BY run_id').all(),local:raw.prepare('SELECT * FROM '+table).all(),
          occ:raw.prepare('SELECT * FROM dh_occurrences ORDER BY occurrence_id').all(),res:raw.prepare('SELECT * FROM dh_reservation').all(),meta:raw.prepare('SELECT * FROM dh_meta').get()});
        const before=snapshot();
        assert.equal(store.materializePendingChild(a,created.id,claimed,b,idChild).kind,'rejected');
        assert.equal(store.materializePendingChild(a,created.id,staged.run,foreign,idChild).kind,'rejected');
        assert.equal(store.materializePendingChild(a,created.id,staged.run,b,'foreign').kind,'rejected');
        assert.equal(initialized,0);assert.deepEqual(snapshot(),before);
        withdraw=true;
        assert.equal(store.materializePendingChild(a,created.id,staged.run,b,idChild).kind,'rejected');
        denyChild=false;withdraw=false;assert.equal(initialized,1);assert.deepEqual(snapshot(),before);
        raw.exec('CREATE TRIGGER child_state_fault BEFORE INSERT ON '+table+" BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        assert.equal(store.materializePendingChild(a,created.id,staged.run,b,idChild).kind,'rejected');
        raw.exec('DROP TRIGGER child_state_fault');assert.equal(initialized,2);assert.deepEqual(snapshot(),before);
        const actual=take(store.materializePendingChild(a,created.id,staged.run,b,idChild));
        assert.equal(initialized,3);assert.equal(actual.id,idChild);assert.equal(actual.parentId,created.id);assert.equal(actual.rootId,created.id);assert.equal(actual.phase,'CREATED');
        const after=snapshot(),childRow=after.runs.find(r=>r.run_id===idChild)!;
        assert.equal(childRow.def_key,b.key);assert.equal(childRow.owner_incarnation,null);assert.equal(childRow.epoch,0);assert.equal(childRow.outcome_json,null);
        const pending=JSON.parse(String(childRow.budget_json)) as {kind:string;rootId:string;remaining?:unknown};
        assert.equal(pending.kind,'pending-child');assert.equal(pending.rootId,created.id);assert.equal(pending.remaining,undefined);
        assert.equal(childRow.deadline_ms,after.runs.find(r=>r.run_id===created.id)?.deadline_ms);
        assert.equal(after.local.length,1);assert.equal(after.local[0]?.memory_revision,0);
        const checkpoint=take(decodeRootCheckpoint(b,idChild,String(childRow.input_digest),String(after.local[0]?.continuation),after.local[0]?.checkpoint as Uint8Array,b.limits,0));
        assert.deepEqual(checkpoint.state,state);assert.equal(checkpoint.occurrenceRevision,0);
        assert.deepEqual(after.occ,before.occ);assert.deepEqual(after.res,before.res);assert.equal(after.meta?.subject_count,before.meta?.subject_count);
        const measure=(r:Record<string,unknown>)=>Object.values(r).reduce<number>((n,v)=>n+(v===null||v===undefined?0:v instanceof Uint8Array?v.byteLength:Buffer.byteLength(String(v))),0);
        assert.equal(Number(after.meta?.logical_payload_bytes)-Number(before.meta?.logical_payload_bytes),measure(childRow)+measure(after.local[0]!));
        assert.equal(store.claimRun(b,idChild,0).kind,'rejected');
        assert.equal((await store.resumeBound(b,idChild,0)).kind,'rejected');
        assert.equal(store.createRun(b,'child:'+idChild,input).kind,'rejected');
        assert.equal((await store.executeInitialContinuation(a,created.id,staged.run)).kind,'rejected');
        assert.deepEqual(take(store.materializePendingChild(a,created.id,staged.run,b,idChild)),actual);assert.equal(initialized,3);
        assert.deepEqual(snapshot(),after);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));a=take(store.bind(root));b=take(store.bind(child));
        assert.deepEqual(take(store.materializePendingChild(a,created.id,staged.run,b,idChild)),actual);assert.equal(initialized,3);
        const originalBlob=after.local[0]?.checkpoint as Uint8Array;
        const altered=JSON.parse(Buffer.from(originalBlob).toString('utf8')) as {stateJson:string};altered.stateJson=JSON.stringify(codec.encode(input));
        raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(Buffer.from(JSON.stringify(altered)),idChild);
        assert.equal(store.materializePendingChild(a,created.id,staged.run,b,idChild).kind,'rejected');
        raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(originalBlob,idChild);
        now=6000;assert.equal(store.materializePendingChild(a,created.id,staged.run,b,idChild).kind,'rejected');assert.deepEqual(snapshot(),after);
      }finally{raw.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('child-catalog',quantity,12n,24n);
    await exercise('child-maintenance',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));
  }finally{rmSync(dir,{recursive:true,force:true});}
});

import { executeDeclaredChild } from '../../src/native-workflow-composition.js';
test('T03c: actual typed direct child continuation uses native scope and persistent root plus local debits',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-live-child-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,state:T,output:T,mode:'success'|'call-fault'|'reject'|'stale'):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{});
    let known:KnownStoreIdentity|undefined,entered=0,invoked=0,validated=0,current=true,childId='',rootId='',error:unknown;
    let observe:()=>void=()=>{};
    const base=definition(id+'-child',codec,empty,v=>{assert.deepEqual(v,input);return state;});
    const child:typeof base={...base,control:()=>({...base.control(),current:()=>current}),
      completion:{...base.completion,validate:(value,view)=>{
        validated++;assert.deepEqual(value,output);assert.equal(view.scopeId,childId);assert.equal(view.runId,rootId);
        if(mode==='reject')return {status:'REJECT',reason:{code:'CHILD_REJECT',message:'Fixture reject'}};
        return {status:'COMPLETE',value:undefined};
      }},continuations:{finish:async(ctx,value)=>{
        try{
          entered++;assert.equal(ctx.run.phase,'RUNNING');assert.equal(ctx.run.id,childId);assert.equal(ctx.run.parentId,rootId);
          assert.equal(ctx.root.scopeId,childId);assert.equal(ctx.root.runId,rootId);assert.equal(ctx.root.depth,1);assert.deepEqual(value,state);
          observe();
          const result=await ctx.root.invoke(()=>{invoked++;observe();return output;});
          if(mode==='stale')current=false;
          return result.status==='COMPLETE'?{kind:'complete',outcome:result}:
            {kind:'unknown',next:'finish',state:value,reason:result.reason.code};
        }catch(e){error=e;throw e;}
      }}};
    const slot={key:'child',pin:child.pin,input:child.input,output:child.output};
    const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
    const root=definition(id+'-root',codec,manifest,v=>v);
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      const a=take(store.bind(root)),b=take(store.bind(child)),created=take(store.createRun(a,'request',input)),claimed=take(store.claimRun(a,created.id,0));rootId=created.id;
      const staged=take(store.rootCheckpoint(a,rootId,claimed,{next:'finish',state:input,pending:{parentId:rootId,kind:'child',declaration:slot,instanceKey:'one',input}}));childId=staged.pending[0]!.id;
      take(store.materializePendingChild(a,rootId,staged.run,b,childId));
      const session=take(store.bindInitialNativeSession(a,rootId,staged.run)),raw=new DatabaseSync(path);
      try{
        const snapshot=()=>({root:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(rootId),child:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(childId),
          local:raw.prepare('SELECT * FROM dh_wf_'+b.key+' WHERE run_id=?').get(childId),rows:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(rootId),
          quotas:raw.prepare('SELECT * FROM dh_local_budget WHERE root_id=?').all(rootId),occ:raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=? ORDER BY occurrence_id').all(rootId),meta:raw.prepare('SELECT * FROM dh_meta').get()});
        const balance=(s:ReturnType<typeof snapshot>)=>(JSON.parse(String(s.root?.budget_json)) as {remaining:Record<string,number>}).remaining;
        const childRows=(s:ReturnType<typeof snapshot>)=>s.rows.filter(r=>r.occurrence_id===childId);
        let callbackError:unknown;
        const result=await session.run(async native=>{
          try{
            const before=snapshot();
            assert.equal((await executeDeclaredChild(native,'foreign')).status,'FAILED');
            raw.exec("CREATE TRIGGER child_entry_fault BEFORE INSERT ON dh_local_budget BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
            assert.equal((await executeDeclaredChild(native,childId)).status,'FAILED');
            raw.exec('DROP TRIGGER child_entry_fault');assert.equal(entered,0);assert.deepEqual(snapshot(),before);
            observe=()=>{
              const now=snapshot(),entry=childRows(now).find(r=>String(r.admission_id).startsWith('child-entry:'))!;
              assert.equal(entry.state,'open');assert.equal(now.child?.phase,'RUNNING');assert.equal(now.child?.owner_incarnation,now.root?.owner_incarnation);assert.equal(now.local?.revision,1);
              const charges=childRows(now).map(r=>{const data=JSON.parse(String(r.charge_json)) as Record<string,unknown>;return (data.charge??data) as Record<string,number>;});
              const total=(key:string)=>charges.reduce((sum,c)=>sum+(c[key]??0),0);
              assert.equal(balance(now).work,balance(before).work!-total('work'));assert.equal(now.quotas[0]?.remaining_work,1000000-total('work'));
              assert.equal(balance(now).calls,balance(before).calls!-total('calls'));assert.equal(balance(now).activeMs,balance(before).activeMs);
              assert.equal(now.quotas[0]?.occurrence_id,childId);assert.equal(now.quotas[0]?.parent_occurrence,null);
            };
            if(mode==='call-fault')raw.exec("CREATE TRIGGER child_call_fault BEFORE INSERT ON dh_reservation WHEN NEW.admission_id LIKE 'child-call:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
            const childResult=await executeDeclaredChild(native,childId);
            if(mode==='call-fault')raw.exec('DROP TRIGGER child_call_fault');
            if(error)throw error;
            const after=snapshot();
            if(mode==='success'){assert.deepEqual(childResult,{status:'COMPLETE',value:output});assert.equal(entered,1);assert.equal(invoked,1);assert.equal(validated,1);}
            else{assert.notEqual(childResult.status,'COMPLETE');assert.equal(entered,mode==='call-fault'?0:1);assert.equal(invoked,mode==='call-fault'?0:1);assert.equal(validated,mode==='reject'?1:0);}
            assert.equal(childRows(after).find(r=>String(r.admission_id).startsWith('child-entry:'))?.state,'settled');
            assert.equal(childRows(after).filter(r=>String(r.admission_id).startsWith('child-call:')).length,mode==='call-fault'?0:2);
            if(mode==='success'){
              assert.equal(after.child?.phase,'SUCCEEDED');assert.equal(after.child?.result_revision,2);
              const result=JSON.parse(String(after.child?.outcome_json)) as {rootId:string;childId:string;outputJson:string};
              assert.equal(result.rootId,rootId);assert.equal(result.childId,childId);assert.deepEqual(take(codec.decode(JSON.parse(result.outputJson))),output);
              const occurrence=after.occ.find(r=>r.occurrence_id===childId);assert.equal(occurrence?.status,'accepted');assert.equal(occurrence?.revision,1);
              const ref=JSON.parse(Buffer.from(raw.prepare('SELECT checkpoint FROM dh_wf_'+a.key+' WHERE run_id=?').get(rootId)?.checkpoint as Uint8Array).toString('utf8')) as {occurrences:{id:string;revision:number}[];obligations:string[]};
              assert.deepEqual(ref.occurrences.find(c=>c.id===childId),{id:childId,revision:1});assert.deepEqual(ref.obligations,[]);
              const entry=childRows(after).find(r=>String(r.admission_id).startsWith('child-entry:'));assert.equal((JSON.parse(String(entry?.charge_json)) as {resultDigest:string}).resultDigest,durableDigest(String(after.child?.outcome_json)));
            }else{assert.equal(after.child?.outcome_json,null);assert.equal(after.child?.result_revision,null);assert.deepEqual(after.occ,before.occ);}
            assert.notEqual((await executeDeclaredChild(native,childId)).status,'COMPLETE');assert.deepEqual(snapshot(),after);
            if(mode==='success')assert.deepEqual(await native.invoke(()=>output),{status:'COMPLETE',value:output});
            return {status:'FAILED',reason:{code:'FIXTURE_STOP',message:'No durable root result publication'}};
          }catch(e){callbackError=e;throw e;}
        },root.completion);
        if(callbackError)throw callbackError;
        assert.equal(result.status,'FAILED');if(result.status==='FAILED')assert.equal(result.reason.code,'FIXTURE_STOP');
        const after=snapshot();assert.equal(after.rows.find(r=>r.admission_id==='root:1')?.state,'settled');assert.equal(after.root?.outcome_json,null);
        assert.equal(store.claimRun(b,childId,1).kind,'rejected');
        current=true;assert.equal((await store.resumeBound(a,rootId,Number(after.root?.revision))).kind,'rejected');
        assert.deepEqual(snapshot(),after);
      }finally{raw.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('native-child-catalog',quantity,12n,24n,36n,'success');
    await exercise('native-child-repair',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),'success');
    for(const mode of ['call-fault','reject','stale'] as const)await exercise('native-child-'+mode,quantity,12n,24n,36n,mode);
  }finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03b/c: root continuation schedules a typed child and reuses accepted output after sealed reopen',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-child-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,output:T):Promise<void>{
    const empty=DurableRebindManifest.declare(()=>{}),path=join(dir,id+'.sqlite');
    let known:KnownStoreIdentity|undefined,initializations=0,executions=0,validations=0,rootSteps=0,error:unknown;
    const base=definition(id+'-child',codec,empty,v=>{initializations++;assert.deepEqual(v,input);return output;});
    const child:typeof base={...base,completion:{...base.completion,validate:v=>{validations++;assert.deepEqual(v,output);return {status:'COMPLETE',value:undefined};}},
      continuations:{finish:async(_ctx,v)=>{executions++;return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}}};
    const slot={key:'child',pin:child.pin,input:codec,output:codec},manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
    const rb=definition(id+'-root',codec,manifest,v=>v);
    const root:typeof rb={...rb,continuations:{finish:async(ctx,v)=>{
      try{
        rootSteps++;
        const result=await ctx.child(slot,'one',input);
        assert.deepEqual(result,{status:'COMPLETE',value:output});
        if(rootSteps===1){assert.deepEqual(v,input);return {kind:'checkpoint',next:'finish',state:next};}
        assert.deepEqual(v,next);
        return {kind:'complete',outcome:{status:'COMPLETE',value:output}};
      }catch(e){error=e;throw e;}
    }}};
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let b=take(store.bind(root));const created=take(store.createRun(b,'request',input));
      const first=await store.resumeBound(b,created.id,created.revision);if(error)throw error;
      const suspended=take(first);assert.equal(suspended.phase,'RUNNING');assert.equal(executions,1);assert.equal(initializations,1);assert.equal(validations,1);
      const sql=new DatabaseSync(path);
      try{
        const childRows=()=>sql.prepare('SELECT * FROM dh_runs WHERE parent_id=?').all(created.id);
        const entries=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'child-%' ORDER BY admission_id").all(created.id);
        const before=childRows(),charges=entries();assert.equal(before.length,1);assert.equal(before[0]?.phase,'SUCCEEDED');assert.ok(charges.length>0);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
        const result=await store.resumeBound(b,created.id,suspended.revision);if(error)throw error;
        assert.equal(take(result).phase,'SUCCEEDED');assert.equal(rootSteps,2);assert.equal(executions,1);assert.equal(initializations,1);assert.equal(validations,1);
        assert.deepEqual(childRows(),before);assert.deepEqual(entries(),charges);
        assert.deepEqual(take(store.readBoundResult(b,created.id)).outcome,{status:'COMPLETE',value:output});
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('public-child-catalog',quantity,12n,24n,36n);
    await exercise('public-child-repair',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));
  }finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03b/c: actual root continuation composes Actor and Region and reuses their results after reopen',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-actor-region-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,output:T):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{}),leaf=definition(id+'-leaf',codec,empty,v=>v);
    let known:KnownStoreIdentity|undefined,actorCalls=0,regionCalls=0,rootSteps=0,error:unknown;
    const ok=<V>(value:V)=>({status:'COMPLETE' as const,value});
    const actor:PersistentActor<T,T>={key:'actor',pin:leaf.pin,input:codec,output:codec,stages:['prepare'],validateStage:(stage)=>stage==='prepare'?{kind:'accepted',value:undefined}:{kind:'rejected',code:'INVALID_DEFINITION'},runStage:async(stage,value)=>{actorCalls++;assert.equal(stage,'prepare');assert.deepEqual(value,input);return ok(output);}};
    const d:WorkflowRegionDefinition<T,T>={id:id+'-region',goal:'actual typed plan',constraints:[],limits:{maxWork:2000000,maxDescendantDepth:1,maxCandidateBytes:1024,maxJsonDepth:8,maxJsonItems:100,maxNodes:2,maxBindings:2,maxEdits:1,maxProjectionBytes:1024},capabilities:[],knowledge:{maxItems:1,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true,requiredKnowledge:[],optionalKnowledge:[],contextSlots:{},layout:[],replay:'pure-read-only',
      refresh:value=>{assert.deepEqual(value,input);return ok({changed:[],dependencies:[],observations:[],slotEvidence:{}});},plan:v=>ok({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:'finish',edits:[]}}),admit:()=>ok(undefined),canSkip:()=>ok(undefined),canRebind:()=>ok(undefined),complete:()=>{regionCalls++;return ok(output);}};
    const region:PersistentRegion<T,T>={key:'region',pin:leaf.pin,input:codec,output:codec,definition:d};
    const manifest=DurableRebindManifest.declare(r=>{r.actor(actor);r.region(region);}),base=definition(id+'-root',codec,manifest,v=>v);
    const root0:typeof base={...base,limits:{...base.limits,maxCalls:40,maxSteps:60},control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxWork:4000000,maxActiveMs:3000}};},continuations:{finish:async(ctx,v)=>{
      try{rootSteps++;assert.deepEqual(await ctx.actor(actor,'prepare-one','prepare',input),ok(output));assert.deepEqual(await ctx.region(region,'plan-one',input),ok(output));
        if(rootSteps===1){assert.deepEqual(v,input);return {kind:'checkpoint',next:'finish',state:next};}
        assert.deepEqual(v,next);return {kind:'complete',outcome:ok(output)};
      }catch(e){error=e;throw e;}
    }}};
    const root={...root0,pin:{...root0.pin,codecManifestDigest:take(definitionManifestDigest(root0,defaultDurableStoreLimits()))}};
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let b=take(store.bind(root));const created=take(store.createRun(b,'request',input));
      const first=await store.resumeBound(b,created.id,created.revision);if(error)throw error;
      const suspended=take(first);assert.equal(suspended.phase,'RUNNING');assert.equal(actorCalls,1);assert.equal(regionCalls,1);
      const sql=new DatabaseSync(path);
      try{
        const accepted=()=>sql.prepare("SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id<>? ORDER BY occurrence_id").all(created.id,created.id);
        const reservations=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND (admission_id LIKE 'actor:%' OR admission_id LIKE 'region-%') ORDER BY admission_id").all(created.id);
        const before=accepted(),charges=reservations();assert.equal(before.length,2);assert.ok(before.every(r=>r.status==='accepted'));assert.ok(charges.length>=3);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
        const second=await store.resumeBound(b,created.id,suspended.revision);if(error)throw error;
        assert.equal(take(second).phase,'SUCCEEDED');assert.equal(rootSteps,2);assert.equal(actorCalls,1);assert.equal(regionCalls,1);
        assert.deepEqual(accepted(),before);assert.deepEqual(reservations(),charges);assert.deepEqual(take(store.readBoundResult(b,created.id)).outcome,ok(output));
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{await exercise('public-actor-region-catalog',quantity,12n,24n,36n);await exercise('public-actor-region-maintenance',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));}finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03b/c: nested child composition charges every ancestor and reuses accepted closure after reopen',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-nested-child-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,output:T):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{});
    let known:KnownStoreIdentity|undefined,leafCalls=0,parentCalls=0,rootCalls=0,error:unknown;
    const configure=(d:ReturnType<typeof definition<T>>):ReturnType<typeof definition<T>>=>{
      const x={...d,limits:{...d.limits,maxCalls:40,maxSteps:60},control:()=>{const c=d.control();return {...c,limits:{...c.limits,maxWork:4000000,maxActiveMs:3000}};}};
      return {...x,pin:{...x.pin,codecManifestDigest:take(definitionManifestDigest(x,defaultDurableStoreLimits()))}};
    };
    const leaf=configure(definition(id+'-leaf',codec,empty,v=>{assert.deepEqual(v,input);return output;}));
    const grandchild={...leaf,continuations:{finish:async(ctx:Parameters<typeof leaf.continuations.finish>[0],v:T)=>{leafCalls++;assert.equal(ctx.root.depth,2);assert.deepEqual(v,output);return {kind:'complete' as const,outcome:{status:'COMPLETE' as const,value:v}};}}};
    const inner={key:'inner',pin:grandchild.pin,input:codec,output:codec};
    const parentManifest=DurableRebindManifest.declare(r=>r.child(inner,grandchild));
    const pbase=configure(definition(id+'-parent',codec,parentManifest,v=>v));
    const parent:typeof pbase={...pbase,continuations:{finish:async(ctx,v)=>{parentCalls++;try{assert.equal(ctx.root.depth,1);assert.deepEqual(await ctx.child(inner,'nested',v),{status:'COMPLETE',value:output});return {kind:'complete',outcome:{status:'COMPLETE',value:output}};}catch(e){error=e;throw e;}}}};
    const outer={key:'outer',pin:parent.pin,input:codec,output:codec};
    const manifest=DurableRebindManifest.declare(r=>{r.child(outer,parent);r.child(inner,grandchild);});
    const rbase=configure(definition(id+'-root',codec,manifest,v=>v));
    const root:typeof rbase={...rbase,continuations:{finish:async(ctx,v)=>{try{rootCalls++;assert.deepEqual(await ctx.child(outer,'parent',input),{status:'COMPLETE',value:output});if(rootCalls===1){assert.deepEqual(v,input);return {kind:'checkpoint',next:'finish',state:next};}assert.deepEqual(v,next);return {kind:'complete',outcome:{status:'COMPLETE',value:output}};}catch(e){error=e;throw e;}}}};
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;let b=take(store.bind(root));const run=take(store.createRun(b,'request',input));
      const first=await store.resumeBound(b,run.id,run.revision);if(error)throw error;const suspended=take(first);assert.equal(suspended.phase,'RUNNING');
      const sql=new DatabaseSync(path);
      try{
        const rows=()=>sql.prepare('SELECT * FROM dh_runs WHERE root_id=? AND parent_id IS NOT NULL ORDER BY run_id').all(run.id);
        const before=rows(),p=before.find(r=>r.parent_id===run.id)!,g=before.find(r=>r.parent_id===p.run_id)!;
        assert.equal(before.length,2);assert.equal(p.phase,'SUCCEEDED');assert.equal(g.phase,'SUCCEEDED');
        const entries=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'child-%' ORDER BY admission_id").all(run.id);
        const charges=entries(),work=(r:typeof charges[number])=>{const data=JSON.parse(String(r.charge_json)) as {work?:number;charge?:{work?:number}};return data.charge?.work??data.work??0;};
        const local=sql.prepare('SELECT * FROM dh_local_budget WHERE root_id=? ORDER BY occurrence_id').all(run.id);
        const parentLocal=local.find(r=>r.occurrence_id===p.run_id)!,leafLocal=local.find(r=>r.occurrence_id===g.run_id)!;
        assert.equal(leafLocal.parent_occurrence,p.run_id);assert.equal(parentLocal.parent_occurrence,null);
        assert.equal(parentLocal.remaining_work,4000000-charges.reduce((sum,r)=>sum+work(r),0));
        assert.equal(leafLocal.remaining_work,4000000-charges.filter(r=>r.occurrence_id===g.run_id).reduce((sum,r)=>sum+work(r),0));
        assert.equal(parentCalls,1);assert.equal(leafCalls,1);take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
        const result=await store.resumeBound(b,run.id,suspended.revision);if(error)throw error;assert.equal(take(result).phase,'SUCCEEDED');assert.equal(rootCalls,2);assert.equal(parentCalls,1);assert.equal(leafCalls,1);
        assert.deepEqual(rows(),before);assert.deepEqual(entries(),charges);assert.deepEqual(take(store.readBoundResult(b,run.id)).outcome,{status:'COMPLETE',value:output});
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{await exercise('nested-catalog',quantity,12n,24n,36n);await exercise('nested-repair',deadline,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));}finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03b/c: dynamic Region inserts a bound Function, persists typed Slot flow and reuses the sealed result',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-dynamic-region-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,guard:(v:unknown)=>v is T,input:T,intermediate:T,output:T):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{}),leaf=definition(id+'-leaf',codec,empty,v=>v);
    const token=createWorkflowSlot(id+'-slot',guard),slot:PersistentSlot<T>={key:'typed',slot:token,codec};
    const ok=<V>(value:V)=>({status:'COMPLETE' as const,value});
    let known:KnownStoreIdentity|undefined,calls=0,plans=0,completions=0,rootSteps=0,error:unknown;
    const cap=bindWorkflowFunction<T,T>({id:'calculate',description:'typed transform',inputs:{value:token},outputs:{value:token},input:r=>r.read('value',token),output:(v,w)=>w.put('value',token,v),node:{id:'calculate',goal:'typed transform',requiredKnowledge:[],before:()=>ok(undefined),run:v=>{calls++;assert.deepEqual(v,calls===1?input:intermediate);return ok(calls===1?intermediate:output);},after:()=>ok(undefined),project:()=>({effect:'none',detail:null}),replay:'pure-read-only'}});
    const anchor:WorkflowNodeProposal={alias:'required',capability:cap.id,input:{value:{kind:'context',slot:'value'}}};
    const template:WorkflowNodeProposal={alias:'optional',capability:cap.id,input:{value:{kind:'result',node:'required',slot:'value'}}};
    const d:WorkflowRegionDefinition<T,T>={id:id+'-region',goal:'typed flow',constraints:[],limits:{maxWork:10000000,maxDescendantDepth:1,maxCandidateBytes:4096,maxJsonDepth:16,maxJsonItems:1024,maxNodes:8,maxBindings:16,maxEdits:4,maxProjectionBytes:32768},capabilities:[cap],knowledge:{maxItems:4,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map([['authority','v1']])}})},current:()=>true,requiredKnowledge:[{key:'value',accepts:['authority']}],optionalKnowledge:[],contextSlots:{value:token},layout:[{kind:'anchor',id:'anchor',node:anchor},{kind:'gap',id:'gap',templates:[template],seed:[]}],replay:'pure-read-only',
      refresh:(_v,_root,_view,writer)=>{takeOutcome(writer.put('value',token,input));return ok({changed:[],dependencies:[{key:'value',dependsOn:[]}],observations:[{key:'value',origin:'authority',state:'known',value:input,source:{id:'authority',scope:id,revision:'v1'}}],slotEvidence:{value:['value']}});},
      plan:v=>{plans++;const pending=v.progress.some(n=>n.state==='pending');const insert=v.progress.length===1&&!pending;return ok({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:pending||insert?'continue':'finish',edits:insert?[{kind:'insert',gap:'gap',node:{...template,input:{value:{kind:'result',node:v.progress[0]!.instanceId,slot:'value'}}}}]:[]}});},admit:()=>ok(undefined),canSkip:()=>ok(undefined),canRebind:()=>ok(undefined),complete:v=>{completions++;const n=v.progress.at(-1)!;return v.reader.read(n.instanceId+'/value',token);}};
    function takeOutcome<V>(r:import('../../src/standard-workflow.js').StandardWorkflowOutcome<V>):V{assert.equal(r.status,'COMPLETE');if(r.status!=='COMPLETE')throw Error('outcome');return r.value;}
    const region:PersistentRegion<T,T>={key:'region',pin:leaf.pin,input:codec,output:codec,definition:d};
    const manifest=DurableRebindManifest.declare(r=>{r.slot(slot);r.region(region);}),base=definition(id+'-root',codec,manifest,v=>v);
    const root0:typeof base={...base,limits:{...base.limits,maxCalls:100,maxSteps:150},control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxWork:15000000,maxActiveMs:3000,maxEvents:200}};},continuations:{finish:async(ctx,v)=>{try{rootSteps++;assert.deepEqual(await ctx.region(region,'flow',input),ok(output));return rootSteps===1?{kind:'checkpoint',next:'finish',state:output}:{kind:'complete',outcome:ok(v)};}catch(e){error=e;throw e;}}}};
    const root={...root0,pin:{...root0.pin,codecManifestDigest:take(definitionManifestDigest(root0,defaultDurableStoreLimits()))}};
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy:policy(()=>known,()=>1000)};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;let b=take(store.bind(root));const run=take(store.createRun(b,'request',input));
      const first=await store.resumeBound(b,run.id,run.revision);if(error)throw error;const suspended=take(first);assert.equal(suspended.phase,'RUNNING');assert.equal(calls,2);assert.equal(completions,1);
      const sql=new DatabaseSync(path);
      try{
        const occ=()=>sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id<>?').get(run.id,run.id)!;
        const entries=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'region-%' ORDER BY admission_id").all(run.id);
        const before=occ(),charges=entries(),payload=JSON.parse(Buffer.from(before.payload as Uint8Array).toString()) as {regionProjection:string};
        const graph=JSON.parse(payload.regionProjection) as {nodes:{state:string}[];slots:{data:string}[];edits:unknown[]};
        assert.equal(before.status,'accepted');assert.deepEqual(graph.nodes.map(n=>n.state),['accepted','accepted']);assert.equal(graph.edits.length,1);assert.equal(graph.slots.length,3);
        const actual=graph.slots.map(s=>take(codec.decode(JSON.parse((JSON.parse(s.data) as {valueJson:string}).valueJson))));assert.deepEqual(actual,[input,intermediate,output]);
        assert.equal(charges.filter(r=>String(r.admission_id).startsWith('region-node:')&&r.state==='settled').length,2);
        const planCount=plans;take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
        const result=await store.resumeBound(b,run.id,suspended.revision);if(error)throw error;assert.equal(take(result).phase,'SUCCEEDED');assert.equal(calls,2);assert.equal(plans,planCount);assert.equal(completions,1);assert.deepEqual(occ(),before);assert.deepEqual(entries(),charges);assert.deepEqual(take(store.readBoundResult(b,run.id)).outcome,ok(output));
      }finally{sql.close();}
    }finally{store?.close();}
  }
  try{await exercise('dynamic-region-catalog',quantity,(v):v is bigint=>typeof v==='bigint',12n,24n,36n);await exercise('dynamic-region-repair',deadline,(v):v is Date=>v instanceof Date,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));}finally{rmSync(dir,{recursive:true,force:true});}
});

import { executeDurableOperation } from '../../src/index.js';
import type { OperationAdapter, OperationRef } from '../../src/durable-contract.js';
import { InventoryAuthority, commandOf, commandDigest } from '../../../../examples/native-domain-app/action/authority.js';
import type { Receipt, ReserveCommand } from '../../../../examples/native-domain-app/action/authority.js';

for(const cancel of [false,true])test(cancel?'T04b: cancelled inventory workflow preserves late authoritative commit without business revival':'T03d: inventory authority dispatch is preceded by durable intent; original readback settles without repeat effect',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-operation-inventory-')),path=join(dir,'client.sqlite');
  const authority=new InventoryAuthority(join(dir,'authority.sqlite'));let store:DurableClientStore|undefined,known:KnownStoreIdentity|undefined;
  const principal='buyer',token='test-authority-token',tenant='shop',resource='component';
  let dispatches=0,observations=0,steps=0,error:unknown;
  let committed!:()=>void,release!:()=>void;const atCommit=new Promise<void>(r=>{committed=r;}),gate=new Promise<void>(r=>{release=r;});
  const descriptor:DurableValueCodec<ReserveCommand>={id:'inventory-command',version:1,encode:v=>({...v}),decode:v=>{const c=commandOf(v);return c?{kind:'accepted',value:c}:{kind:'rejected',code:'CODEC_INVALID'};}};
  const receipt:DurableValueCodec<Receipt>={id:'inventory-receipt',version:1,encode:v=>({...v}),decode:v=>{
    if(v&&typeof v==='object'&&'id' in v&&'digest' in v&&'version' in v&&'remaining' in v&&typeof v.id==='string'&&typeof v.digest==='string'&&typeof v.version==='number'&&typeof v.remaining==='number')return {kind:'accepted',value:{id:v.id,digest:v.digest,version:v.version,remaining:v.remaining}};
    return {kind:'rejected',code:'CODEC_INVALID'};
  }};
  const command=(ref:OperationRef,v:bigint):ReserveCommand=>({id:ref.operationId,tenant,resource,version:0,quantity:Number(v),grant:null});
  const adapter:OperationAdapter<bigint,ReserveCommand,Receipt>={providerId:'inventory',adapterId:'reserve',adapterPin:'inventory-v1',input:quantity,descriptor,output:receipt,replay:'never',resourceNamespace:()=>tenant,resourceKey:()=>resource,makeReadback:command,
    dispatch:async(ref,input)=>{dispatches++;const db=new DatabaseSync(path);try{const row=db.prepare('SELECT state,fence_active,operation_id FROM dh_operation WHERE operation_id=?').get(ref.operationId);assert.equal(row?.state,'uncertain');assert.equal(row?.fence_active,1);}finally{db.close();}
      const result=authority.submit(token,principal,command(ref,input));assert.equal(result.status,'COMPLETE');
      if(cancel){committed();await gate;}
      // 实际提交成功但传输结果不确定，SDK 必须从原始权威读回。
      return {status:'UNKNOWN',reason:{code:'LOST_REPLY',message:'Transport unavailable'}};
    },readback:async original=>{observations++;const db=new DatabaseSync(path);try{assert.equal(db.prepare('SELECT observation_count FROM dh_operation WHERE operation_id=?').get(original.original.operationId)?.observation_count,observations);}finally{db.close();}return authority.readback(token,principal,original.descriptor);},
    classify:(original,reply)=>reply.status==='COMPLETE'&&reply.value.id===original.original.operationId&&reply.value.digest===commandDigest(principal,original.descriptor)&&reply.value.version===original.descriptor.version+1?{kind:'accepted',value:{kind:'committed',operationId:original.original.operationId,receiptRef:reply.value.digest}}:{kind:'unknown',code:'PROVIDER_UNKNOWN'}};
  const manifest=DurableRebindManifest.declare(r=>r.operation(adapter)),base=definition('inventory-operation',quantity,manifest,v=>v);
  const d:typeof base={...base,limits:{...base.limits,maxCalls:40,maxSteps:60},control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxActiveMs:3000,maxWork:4000000}};},continuations:{finish:async(ctx,v)=>{try{steps++;assert.equal(v,steps===1?3n:17n);const result=await executeDurableOperation(ctx.root,'reservation',3n,adapter);if(cancel){assert.equal(result.status,'UNKNOWN');return {kind:'complete',outcome:{status:'FAILED',reason:{code:'STOPPED',message:'Operation no longer admitted'}}};}assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('operation');assert.equal(result.value.remaining,17);return steps===1?{kind:'checkpoint',next:'finish',state:BigInt(result.value.remaining)}:{kind:'complete',outcome:{status:'COMPLETE',value:BigInt(result.value.remaining)}};}catch(e){error=e;throw e;}}}};
  const root={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
  const options:StoreOptions={path,namespace:'app',storeId:'inventory-operation',declarations:manifest,policy:policy(()=>known,()=>1000)};
  try{
    authority.initialize();authority.seed(tenant,resource,20,'PREAUTHORIZED');authority.allow(token,principal,tenant,resource);
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;let b=take(store.bind(root));const created=take(store.createRun(b,'reservation',3n));
    if(cancel){
      const executing=store.resumeBound(b,created.id,created.revision);await atCommit;
      const sql=new DatabaseSync(path);
      try{
        const op=()=>sql.prepare('SELECT * FROM dh_operation WHERE run_id=?').get(created.id)!;
        const original=op(),view=take(store.inspect(created.id));
        assert.equal(original.state,'uncertain');assert.equal(original.fence_active,1);
        const requested=take(store.control(created.id,view.controlRevision,'cancel'));
        assert.equal(requested.reason,'STOP_CANCEL_REQUESTED');release();
        const done=take(await executing);if(error)throw error;assert.equal(done.phase,'CANCELLED');
        assert.equal(op().state,'uncertain');assert.equal(op().fence_active,1);assert.equal(observations,0);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
        const observed=take(await store.observeOperation(String(original.operation_id)));
        assert.equal(observed.kind,'committed');assert.equal(op().state,'settled');assert.equal(op().fence_active,1);
        assert.equal(op().operation_id,original.operation_id);assert.deepEqual(op().descriptor,original.descriptor);
        assert.deepEqual(take(store.inspect(created.id)),done);
        assert.equal(take(store.readBoundResult(b,created.id)).outcome,undefined);
        assert.equal((await store.resumeBound(b,created.id,done.revision)).kind,'rejected');
        assert.equal(dispatches,1);assert.equal(steps,1);assert.equal(observations,1);
        assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});
      }finally{sql.close();}
      return;
    }
    const first=await store.resumeBound(b,created.id,created.revision);if(error)throw error;const suspended=take(first);assert.equal(suspended.phase,'RUNNING');assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});assert.equal(dispatches,1);assert.equal(observations,1);
    const db=new DatabaseSync(path);try{
      const query=()=>db.prepare('SELECT * FROM dh_operation WHERE run_id=?').get(created.id)!;
      const before=query();assert.equal(before.state,'settled');assert.equal(before.observation_kind,'committed');assert.equal(before.delivery,'pending');assert.equal(before.fence_active,1);assert.equal(before.observation_count,1);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));const next=await store.resumeBound(b,created.id,suspended.revision);if(error)throw error;assert.equal(take(next).phase,'SUCCEEDED');assert.equal(dispatches,1);assert.equal(observations,2);assert.equal(query().operation_id,before.operation_id);assert.equal(query().observation_count,2);assert.equal(query().fence_active,1);assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});assert.deepEqual(take(store.readBoundResult(b,created.id)).outcome,{status:'COMPLETE',value:17n});
      const result=take(store.readBoundResult(b,created.id));assert.ok(result.resultRevision!==undefined);
      assert.equal(store.acknowledgeBoundResult(b,created.id,result.resultRevision+1).kind,'rejected');assert.equal(query().fence_active,1);
      const observed=take(await store.observeOperation(String(before.operation_id)));assert.equal(observed.kind,'committed');assert.equal(observations,3);
      assert.equal(take(store.acknowledgeBoundResult(b,created.id,result.resultRevision)).delivery,'acknowledged');assert.equal(query().fence_active,0);
      assert.equal(take(store.acknowledgeBoundResult(b,created.id,result.resultRevision)).delivery,'acknowledged');
      assert.equal(dispatches,1);assert.equal(steps,2);assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});

    }finally{db.close();}
  }finally{release();store?.close();authority.close();rmSync(dir,{recursive:true,force:true});}
});

for(const priorOperation of [false,true])test(priorOperation?'T03d/e: sequential settled operations preserve recovery of the next original operation':'T03d/e: declared operation recovery reads original authority and resumes only the recovery continuation',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-operation-recovery-')),path=join(dir,'client.sqlite');
  const authority=new InventoryAuthority(join(dir,'authority.sqlite'));
  let store:DurableClientStore|undefined,known:KnownStoreIdentity|undefined;
  const principal='buyer',token='recovery-test-token',tenant='shop',resource='component',previousResource='previous-component';
  let dispatches=0,observations=0,initial=0,recovered=0,descriptors=0,previousCalls=0,available=false,error:unknown;
  const dc:DurableValueCodec<ReserveCommand>={id:'recovery-command',version:1,encode:v=>({...v}),decode:v=>{const c=commandOf(v);return c?{kind:'accepted',value:c}:{kind:'rejected',code:'CODEC_INVALID'};}};
  const oc:DurableValueCodec<Receipt>={id:'recovery-receipt',version:1,encode:v=>({...v}),decode:v=>{
    if(v&&typeof v==='object'&&'id' in v&&'digest' in v&&'version' in v&&'remaining' in v&&typeof v.id==='string'&&typeof v.digest==='string'&&typeof v.version==='number'&&typeof v.remaining==='number')return {kind:'accepted',value:{id:v.id,digest:v.digest,version:v.version,remaining:v.remaining}};
    return {kind:'rejected',code:'CODEC_INVALID'};
  }};
  const resourceOf=(v:bigint)=>v===2n?previousResource:resource;
  const command=(ref:OperationRef,v:bigint):ReserveCommand=>({id:ref.operationId,tenant,resource:resourceOf(v),version:0,quantity:Number(v),grant:null});
  const adapter:OperationAdapter<bigint,ReserveCommand,Receipt>={providerId:'inventory',adapterId:'recovery-reserve',adapterPin:'recovery-v1',input:quantity,descriptor:dc,output:oc,replay:'never',resourceNamespace:()=>tenant,resourceKey:resourceOf,
    makeReadback:(ref,v)=>{descriptors++;return command(ref,v);},
    dispatch:async(ref,v)=>{dispatches++;const result=authority.submit(token,principal,command(ref,v));assert.equal(result.status,'COMPLETE');return result;},
    readback:async original=>{observations++;return available||original.descriptor.resource===previousResource?authority.readback(token,principal,original.descriptor):{status:'UNKNOWN',reason:{code:'UNAVAILABLE',message:'Authority temporarily unavailable'}};},
    classify:(original,result)=>result.status==='COMPLETE'&&result.value.id===original.original.operationId&&result.value.digest===commandDigest(principal,original.descriptor)?{kind:'accepted',value:{kind:'committed',operationId:original.original.operationId,receiptRef:result.value.digest}}:{kind:'unknown',code:'PROVIDER_UNKNOWN'}};
  const manifest=DurableRebindManifest.declare(r=>r.operation(adapter)),base=definition('operation-recovery',quantity,manifest,v=>v);
  const d:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'prepare'|'finish'|'recover'>={...base,limits:{...base.limits,maxCalls:priorOperation?60:40,maxSteps:priorOperation?90:60},control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxActiveMs:priorOperation?5000:4000,maxWork:priorOperation?6000000:4000000}};},
    initialize:v=>({next:priorOperation?'prepare':'finish',state:v}),
    operationRecovery:{finish:{slot:'reserve',resume:'recover'}},
    continuations:{
      prepare:async(ctx,v)=>{previousCalls++;const result=await executeDurableOperation(ctx.root,'previous',2n,adapter);assert.equal(result.status,'COMPLETE');return {kind:'checkpoint',next:'finish',state:v};},
      finish:async(ctx,v)=>{initial++;try{const result=await executeDurableOperation(ctx.root,'reserve',v,adapter);assert.equal(result.status,'UNKNOWN');return {kind:'complete',outcome:{status:'FAILED',reason:{code:'UNAVAILABLE',message:'Authority unavailable'}}};}catch(e){error=e;throw e;}},
      recover:async(ctx,v)=>{recovered++;try{assert.equal(v,3n);const result=await executeDurableOperation(ctx.root,'reserve',v,adapter);assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('READBACK');return {kind:'complete',outcome:{status:'COMPLETE',value:BigInt(result.value.remaining)}};}catch(e){error=e;throw e;}}
    }};
  const root={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
  const options:StoreOptions={path,namespace:'app',storeId:'operation-recovery',declarations:manifest,policy:policy(()=>known,()=>1000)};
  try{
    authority.initialize();authority.seed(tenant,resource,20,'PREAUTHORIZED');authority.allow(token,principal,tenant,resource);
    if(priorOperation){authority.seed(tenant,previousResource,20,'PREAUTHORIZED');authority.allow(token,principal,tenant,previousResource);}
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let b=take(store.bind(root));const created=take(store.createRun(b,'reservation',3n));
    const beforeResume=priorOperation?take(await store.resumeBound(b,created.id,created.revision)):created;
    if(priorOperation)assert.deepEqual(authority.inspect(tenant,previousResource),{version:1,stock:18,effects:1});
    const first=await store.resumeBound(b,created.id,beforeResume.revision);if(error)throw error;assert.notEqual(first.kind,'accepted');
    assert.equal(initial,1);assert.equal(recovered,0);assert.equal(dispatches,priorOperation?2:1);assert.equal(descriptors,priorOperation?2:1);assert.equal(observations,priorOperation?2:1);
    assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});
    const sql=new DatabaseSync(path);
    try{
      const op=()=>sql.prepare("SELECT * FROM dh_operation WHERE run_id=? AND operation_slot='reserve'").get(created.id)!;
      const previous=()=>sql.prepare("SELECT * FROM dh_operation WHERE run_id=? AND operation_slot='previous'").get(created.id);
      const previousRow=previous();
      const reservations=()=>sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY epoch,admission_id').all(created.id);
      const before=op(),run=take(store.inspect(created.id));assert.equal(before.state,'uncertain');assert.equal(before.fence_active,1);
      assert.equal(take(store.readBoundResult(b,created.id)).outcome,undefined);
      const prior=await store.resumeBound(b,created.id,run.revision);assert.notEqual(prior.kind,'accepted');assert.equal(initial,1);assert.equal(recovered,0);
      available=true;
      assert.equal(take(await store.observeOperation(String(before.operation_id))).kind,'committed');
      assert.deepEqual(take(store.inspect(created.id)),run);
      const history=reservations();assert.equal(history.find(r=>r.admission_id==='root:'+(priorOperation?2:1))?.state,'settled');
      const remaining=()=>JSON.parse(String(sql.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(created.id)?.budget_json)) as {remaining:{calls:number;steps:number;work:number;activeMs:number}};
      const priorBudget=remaining().remaining;
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
      const next=await store.resumeBound(b,created.id,run.revision);if(error)throw error;
      const finished=take(next);assert.equal(finished.phase,'SUCCEEDED');assert.equal(finished.epoch,priorOperation?3:2);
      assert.equal(initial,1);assert.equal(recovered,1);assert.equal(dispatches,priorOperation?2:1);assert.equal(descriptors,priorOperation?2:1);assert.equal(observations,priorOperation?4:3);assert.equal(previousCalls,priorOperation?1:0);
      assert.deepEqual(reservations().filter(r=>Number(r.epoch)<finished.epoch),history);
      assert.deepEqual(previous(),previousRow);
      const afterBudget=remaining().remaining;assert.ok(afterBudget.calls<priorBudget.calls&&afterBudget.steps<priorBudget.steps&&afterBudget.work<priorBudget.work&&afterBudget.activeMs<=priorBudget.activeMs);
      assert.equal(op().operation_id,before.operation_id);assert.equal(op().fence_active,1);
      const result=take(store.readBoundResult(b,created.id));assert.deepEqual(result.outcome,{status:'COMPLETE',value:17n});assert.ok(result.resultRevision!==undefined);
      assert.equal(take(store.acknowledgeBoundResult(b,created.id,result.resultRevision)).delivery,'acknowledged');assert.equal(op().fence_active,0);
      if(priorOperation){assert.equal(previous()?.fence_active,0);assert.deepEqual(authority.inspect(tenant,previousResource),{version:1,stock:18,effects:1});}
      assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});
    }finally{sql.close();}
  }finally{store?.close();authority.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03: explicit business rejection and failure persist terminal result and exact ACK without replay',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-business-terminal-'));
  try{
    for(const status of ['REJECT','FAILED'] as const){
      const path=join(dir,status+'.sqlite'),manifest=DurableRebindManifest.declare(()=>{});
      const base=definition('business-'+status,quantity,manifest,v=>v);
      const outcome=Object.freeze({status,reason:Object.freeze({code:'BUSINESS_'+status,message:'Business operation not accepted'})});
      let steps=0,known:KnownStoreIdentity|undefined,store:DurableClientStore|undefined;
      const root:typeof base={...base,continuations:{finish:async()=>{steps++;return {kind:'complete',outcome};}}};
      const options:StoreOptions={path,namespace:'app',storeId:'business-'+status,declarations:manifest,policy:policy(()=>known,()=>1000)};
      try{
        store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
        let b=take(store.bind(root));const created=take(store.createRun(b,'request',3n));
        const result=take(await store.resumeBound(b,created.id,created.revision));assert.equal(result.phase,status==='REJECT'?'REJECTED':'FAILED');
        const view=take(store.readBoundResult(b,created.id));assert.deepEqual(view.outcome,outcome);assert.deepEqual(view.run,result);assert.ok(view.resultRevision!==undefined);
        const revision=view.resultRevision;assert.equal(store.acknowledgeBoundResult(b,created.id,revision+1).kind,'rejected');
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
        assert.deepEqual(take(store.readBoundResult(b,created.id)),view);
        assert.notEqual((await store.resumeBound(b,created.id,result.revision)).kind,'accepted');assert.equal(steps,1);
        const ack=take(store.acknowledgeBoundResult(b,created.id,revision));assert.equal(ack.delivery,'acknowledged');
        assert.deepEqual(take(store.acknowledgeBoundResult(b,created.id,revision)),ack);assert.equal(steps,1);
        assert.deepEqual(take(store.readBoundResult(b,created.id)),{...view,run:ack});
      }finally{store?.close();}
    }
  }finally{rmSync(dir,{recursive:true,force:true});}
});

for(const priorEpoch of [false,true])test(priorEpoch?
  'T03b/d/e: accepted child closure in a sealed prior epoch permits original operation recovery without child replay':
  'T03b/d/e: accepted child closure in the same epoch permits original operation recovery without child replay',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-child-operation-recovery-')),path=join(dir,'client.sqlite');
  const authority=new InventoryAuthority(join(dir,'authority.sqlite'));let store:DurableClientStore|undefined,known:KnownStoreIdentity|undefined;
  const principal='buyer',token='closure-token',tenant='shop',resource='component';
  let dispatches=0,observations=0,childExecutions=0,childInitializations=0,recovered=0,reservations=0,available=false,error:unknown;
  const dc:DurableValueCodec<ReserveCommand>={id:'closure-command',version:1,encode:v=>({...v}),decode:v=>{const c=commandOf(v);return c?{kind:'accepted',value:c}:{kind:'rejected',code:'CODEC_INVALID'};}};
  const oc:DurableValueCodec<Receipt>={id:'closure-receipt',version:1,encode:v=>({...v}),decode:v=>{
    if(v&&typeof v==='object'&&'id' in v&&'digest' in v&&'version' in v&&'remaining' in v&&typeof v.id==='string'&&typeof v.digest==='string'&&typeof v.version==='number'&&typeof v.remaining==='number')return {kind:'accepted',value:{id:v.id,digest:v.digest,version:v.version,remaining:v.remaining}};
    return {kind:'rejected',code:'CODEC_INVALID'};
  }};
  const command=(ref:OperationRef,v:bigint):ReserveCommand=>({id:ref.operationId,tenant,resource,version:0,quantity:Number(v),grant:null});
  const adapter:OperationAdapter<bigint,ReserveCommand,Receipt>={providerId:'inventory',adapterId:'closure-reserve',adapterPin:'closure-v1',input:quantity,descriptor:dc,output:oc,replay:'never',resourceNamespace:()=>tenant,resourceKey:()=>resource,
    makeReadback:(ref,v)=>command(ref,v),
    dispatch:async(ref,v)=>{dispatches++;const result=authority.submit(token,principal,command(ref,v));assert.equal(result.status,'COMPLETE');return result;},
    readback:async original=>{observations++;return available?authority.readback(token,principal,original.descriptor):{status:'UNKNOWN',reason:{code:'UNAVAILABLE',message:'Authority temporarily unavailable'}};},
    classify:(original,result)=>result.status==='COMPLETE'&&result.value.id===original.original.operationId&&result.value.digest===commandDigest(principal,original.descriptor)?{kind:'accepted',value:{kind:'committed',operationId:original.original.operationId,receiptRef:result.value.digest}}:{kind:'unknown',code:'PROVIDER_UNKNOWN'}};
  const empty=DurableRebindManifest.declare(()=>{});
  const childBase=definition('closure-child',quantity,empty,v=>{childInitializations++;return v;});
  // 直接子定义的独立预算维度（limits 与 control.limits）不得窄于根；需在 pin 计算前设定。
  const childControl=()=>{const c=childBase.control();return {...c,limits:{...c.limits,maxActiveMs:6000,maxWork:6000000}};};
  const childPre:typeof childBase={...childBase,limits:{...childBase.limits,maxCalls:60,maxSteps:90},control:childControl,continuations:{finish:async(_ctx,v)=>{childExecutions++;return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const child={...childPre,pin:{...childPre.pin,codecManifestDigest:take(definitionManifestDigest(childPre,defaultDurableStoreLimits()))}};
  const slot={key:'child',pin:child.pin,input:quantity,output:quantity};
  const manifest=DurableRebindManifest.declare(r=>{r.child(slot,child);r.operation(adapter);});
  const base=definition('closure-root',quantity,manifest,v=>v);
  const d:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'child'|'reserve'|'recover'>={...base,limits:{...base.limits,maxCalls:60,maxSteps:90},
    control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxActiveMs:6000,maxWork:6000000}};},
    initialize:v=>({next:priorEpoch?'child':'reserve',state:v}),
    operationRecovery:{reserve:{slot:'reserve',resume:'recover'}},
    continuations:{
      child:async(ctx,v)=>{const result=await ctx.child(slot,'line',12n);assert.deepEqual(result,{status:'COMPLETE',value:24n});return {kind:'checkpoint',next:'reserve',state:v};},
      reserve:async(ctx)=>{try{reservations++;if(!priorEpoch)assert.deepEqual(await ctx.child(slot,'line',12n),{status:'COMPLETE',value:24n});
        const result=await executeDurableOperation(ctx.root,'reserve',3n,adapter);assert.equal(result.status,'UNKNOWN');
        return {kind:'complete',outcome:{status:'FAILED',reason:{code:'UNAVAILABLE',message:'Authority unavailable'}}};}catch(e){error=e;throw e;}},
      recover:async(ctx,v)=>{try{recovered++;assert.equal(v,3n);
        // 恢复 continuation 内不开放任何子/Actor/Region 调度；闭包中已接受的子结果保持原行与围栏，不重放。
        assert.notEqual((await ctx.child(slot,'line',12n)).status,'COMPLETE');
        const result=await executeDurableOperation(ctx.root,'reserve',v,adapter);assert.equal(result.status,'COMPLETE');if(result.status!=='COMPLETE')throw Error('READBACK');
        return {kind:'complete',outcome:{status:'COMPLETE',value:BigInt(result.value.remaining)}};}catch(e){error=e;throw e;}}
    }};
  const root={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
  const options:StoreOptions={path,namespace:'app',storeId:'closure',declarations:manifest,policy:policy(()=>known,()=>1000)};
  try{
    authority.initialize();authority.seed(tenant,resource,20,'PREAUTHORIZED');authority.allow(token,principal,tenant,resource);
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;let b=take(store.bind(root));const created=take(store.createRun(b,'request',3n));
    const beforeResume=priorEpoch?take(await store.resumeBound(b,created.id,created.revision)):created;
    const first=await store.resumeBound(b,created.id,beforeResume.revision);if(error)throw error;assert.notEqual(first.kind,'accepted');
    assert.equal(reservations,1);assert.equal(recovered,0);assert.equal(childExecutions,1);assert.equal(childInitializations,1);assert.equal(dispatches,1);assert.equal(observations,1);
    assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});
    const sql=new DatabaseSync(path);
    try{
      const children=()=>sql.prepare('SELECT * FROM dh_runs WHERE parent_id=?').all(created.id);
      const occurrences=()=>sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id<>?').all(created.id,created.id);
      const childRows=children(),childOccurrences=occurrences(),run=take(store.inspect(created.id));
      assert.equal(childRows.length,1);assert.equal(childRows[0]?.phase,'SUCCEEDED');assert.equal(childOccurrences.length,1);assert.equal(childOccurrences[0]?.status,'accepted');
      assert.equal(take(store.readBoundResult(b,created.id)).outcome,undefined);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
      const prior=await store.resumeBound(b,created.id,run.revision);assert.notEqual(prior.kind,'accepted');assert.equal(recovered,0);
      available=true;
      // 原始操作先经独立观察权威结算，恢复 continuation 才被允许接续。
      const operationId=String(sql.prepare("SELECT operation_id FROM dh_operation WHERE run_id=? AND operation_slot='reserve'").get(created.id)!.operation_id);
      assert.equal(take(await store.observeOperation(operationId)).kind,'committed');
      const next=await store.resumeBound(b,created.id,run.revision);if(error)throw next;
      const finished=take(next);assert.equal(finished.phase,'SUCCEEDED');
      assert.equal(recovered,1);assert.equal(reservations,1);assert.equal(childExecutions,1);assert.equal(childInitializations,1);assert.equal(dispatches,1);assert.equal(observations,3);
      assert.deepEqual(children(),childRows);assert.deepEqual(occurrences(),childOccurrences);
      assert.deepEqual(take(store.readBoundResult(b,created.id)).outcome,{status:'COMPLETE',value:17n});
      assert.deepEqual(authority.inspect(tenant,resource),{version:1,stock:17,effects:1});
      const result=take(store.readBoundResult(b,created.id));
      assert.equal(take(store.acknowledgeBoundResult(b,created.id,result.resultRevision!)).delivery,'acknowledged');
      assert.equal(sql.prepare('SELECT fence_active FROM dh_operation WHERE run_id=?').get(created.id)!.fence_active,0);
    }finally{sql.close();}
  }finally{store?.close();authority.close();rmSync(dir,{recursive:true,force:true});}
});

/** 真实前任 owner：fork 进程在 kill 屏障处被 SIGKILL，Host 仅在观察到退出后证明前任停止。 */
function killAtBarrier(mode:string,path:string,id:string,known:KnownStoreIdentity|undefined){
  const worker=fileURLToPath(new URL('../fixtures/durable-run-owner-worker.mjs',import.meta.url));
  const child=fork(worker,[path,id,JSON.stringify(known),randomUUID(),mode],{execArgv:[],stdio:['ignore','ignore','inherit','ipc']});
  const exited=once(child,'exit').then(([code,signal])=>signal==='SIGKILL'||code===0);
  const ready=Promise.race([once(child,'message').then(([message])=>message as {owner:OwnerIncarnation;claimed:RunView}),exited.then(()=>{throw Error('worker exited before kill barrier');})]);
  return {child,exited,ready};
}

test('T03b/e: actual former-owner process death re-enters the pending second child instance and never replays the accepted first',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-child-reentry-kill-')),path=join(dir,'client.sqlite');
  const empty=DurableRebindManifest.declare(()=>{});
  const childBase=definition('owner-child',quantity,empty,v=>v),rootBase0=definition('owner-catalog',quantity,empty,v=>v);
  let rootSteps=0;const childInputs:bigint[]=[];
  const childPre:typeof childBase={...childBase,limits:{...childBase.limits,maxCalls:40,maxSteps:60},control:()=>{const c=childBase.control();return {...c,limits:{...c.limits,maxActiveMs:5000}};},
    continuations:{finish:async(_ctx,v)=>{childInputs.push(v);return {kind:'complete',outcome:{status:'COMPLETE',value:v*2n}};}}};
  const child={...childPre,pin:{...childPre.pin,codecManifestDigest:take(definitionManifestDigest(childPre,defaultDurableStoreLimits()))}};
  const slot={key:'child',pin:child.pin,input:quantity,output:quantity};
  const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
  const rootPre:typeof rootBase0={...rootBase0,manifest,limits:{...rootBase0.limits,maxCalls:40,maxSteps:60},control:()=>{const c=rootBase0.control();return {...c,limits:{...c.limits,maxActiveMs:5000}};},
    continuations:{finish:async(ctx)=>{rootSteps++;const a=await ctx.child(slot,'line-a',12n),b=await ctx.child(slot,'line-b',24n);
      if(a.status!=='COMPLETE'||b.status!=='COMPLETE')throw Error('child '+(a.status!=='COMPLETE'?a.status:b.status));
      return {kind:'complete',outcome:{status:'COMPLETE',value:a.value+b.value}};}}};
  const root={...rootPre,pin:{...rootPre.pin,codecManifestDigest:take(definitionManifestDigest(rootPre,defaultDurableStoreLimits()))}};
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,stopped=false,admit=false;
  const host:TrustedHostPolicy={...policy(()=>known,()=>Date.now()),confirmFormerStopped:o=>stopped&&admit&&!!former&&JSON.stringify(o)===JSON.stringify(former)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  let store:DurableClientStore|undefined,worker:ReturnType<typeof killAtBarrier>|undefined;
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier('native-children',path,id,known);
    const ready=await worker.ready;former=ready.owner;assert.equal(ready.claimed.epoch,1);
    const sql=new DatabaseSync(path);
    try{
      const rootRow=()=>sql.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(id)!;
      const children=()=>sql.prepare('SELECT * FROM dh_runs WHERE parent_id=? ORDER BY run_id').all(id);
      const entries=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'child-entry:%' ORDER BY admission_id").all(id);
      const occurrences=()=>sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id<>? ORDER BY occurrence_id').all(id,id);
      const before=children(),entriesBefore=entries(),occBefore=occurrences(),rootBefore=rootRow();
      assert.equal(before.length,2);
      const acceptedRow=before.find(r=>r.phase==='SUCCEEDED')!,pendingRow=before.find(r=>r.phase==='RUNNING')!;
      assert.equal(pendingRow.epoch,1);assert.equal(pendingRow.revision,1);assert.equal(pendingRow.owner_incarnation,rootBefore.owner_incarnation);assert.equal(pendingRow.outcome_json,null);
      const acceptedId=String(acceptedRow.run_id),pendingId=String(pendingRow.run_id);
      const pendingEntry=entriesBefore.find(r=>r.occurrence_id===pendingId)!;
      assert.equal(pendingEntry.state,'open');assert.equal(String(pendingEntry.admission_id).startsWith('child-entry:1:'),true);
      assert.equal(entriesBefore.find(r=>r.occurrence_id===acceptedId)?.state,'settled');
      assert.equal(occBefore.find(o=>o.occurrence_id===acceptedId)?.status,'accepted');assert.equal(occBefore.find(o=>o.occurrence_id===pendingId)?.status,'pending');
      // 活动前任 owner 不得接管：拒绝且零变更。
      assert.deepEqual(store.claimRun(b,id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(children(),before);assert.deepEqual(entries(),entriesBefore);
      assert.equal(worker.child.kill('SIGKILL'),true);stopped=await worker.exited;assert.equal(stopped,true);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
      // Host 尚未证明前任停止：仍不得接管，原预约保持 open。
      assert.deepEqual(store.claimRun(b,id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(entries(),entriesBefore);
      admit=true;
      const recovered=take(store.claimRun(b,id,ready.claimed.revision));
      assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,2);
      assert.equal(entries().find(r=>r.admission_id===pendingEntry.admission_id)?.state,'spent');
      // 待接续义务阻止完成：恢复接管不发布任何业务结果，也不改变已接受的子行。
      assert.equal(take(store.readBoundResult(b,id)).outcome,undefined);
      assert.deepEqual(children().find(r=>r.run_id===acceptedId),acceptedRow);
      // 与 worker 相同：一次接管后在同一 Store 实例上执行 continuation（公共 resumeBound 为 claim+continue 的单次入口）。
      const resumed=await store.executeInitialContinuation(b,id,recovered);
      if(resumed.kind!=='accepted')throw Error(String(resumed.code));
      assert.equal(resumed.value.phase,'SUCCEEDED');assert.equal(rootSteps,1);
      // 已接受实例的 handler 从不重放；本进程只执行待接续的第二个实例，身份不变。
      assert.deepEqual(childInputs,[24n]);
      const after=children(),lineB=after.find(r=>r.run_id===pendingId)!,history=entries();
      assert.deepEqual(after.find(r=>r.run_id===acceptedId),acceptedRow);
      assert.equal(lineB.phase,'SUCCEEDED');assert.equal(lineB.epoch,2);assert.equal(lineB.revision,3);assert.equal(lineB.owner_incarnation,rootRow()?.owner_incarnation);
      assert.equal(lineB.root_id,id);assert.equal(lineB.parent_id,id);
      assert.deepEqual(history.filter(r=>Number(r.epoch)===1).map(r=>({...r})),entriesBefore.map(r=>r.admission_id===pendingEntry.admission_id?{...r,state:'spent'}:{...r}));
      const reentry=history.filter(r=>r.occurrence_id===pendingId);
      assert.equal(reentry.length,2);assert.equal(reentry[1]!.epoch,2);assert.equal(reentry[1]!.state,'settled');
      assert.equal((JSON.parse(String(reentry[1]!.charge_json)) as {resultDigest:string}).resultDigest,durableDigest(String(lineB.outcome_json)));
      assert.equal(occurrences().find(o=>o.occurrence_id===pendingId)?.status,'accepted');assert.equal(occurrences().length,2);
      assert.deepEqual(take(store.readBoundResult(b,id)).outcome,{status:'COMPLETE',value:72n});
      // 祖先预算不重授：恢复后的累计余额在任何维度都不高于杀死前。
      const remaining=(row:Record<string,unknown>)=>(JSON.parse(String(row.budget_json)) as {remaining:Record<string,number>}).remaining;
      const beforeBudget=remaining(rootBefore),afterBudget=remaining(rootRow()!);
      for(const key of ['calls','steps','work','events'])assert.ok(afterBudget[key]!<beforeBudget[key]!,key);
      assert.ok(afterBudget.activeMs!<beforeBudget.activeMs!);
      assert.equal((await store.resumeBound(b,id,take(store.inspect(id)).revision)).kind,'rejected');
    }finally{sql.close();}
  }finally{
    if(worker&&worker.child.exitCode===null&&worker.child.signalCode===null){const ended=once(worker.child,'exit');worker.child.kill('SIGKILL');await ended;}
    store?.close();rmSync(dir,{recursive:true,force:true});
  }
});

for(const mode of ['native-actor-reentry','native-region-reentry'] as const)test('T03b/e: actual former-owner process death re-enters the interrupted declared '+(mode==='native-actor-reentry'?'Actor stage':'Region with typed Slot')+' in the same native engine',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-'+mode+'-')),path=join(dir,'client.sqlite');
  const empty=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,former:OwnerIncarnation|undefined,stopped=false,admit=false,executions=0,rootSteps=0,plans=0,completions=0;
  const base0=definition('owner-catalog',quantity,empty,v=>v),actorMode=mode==='native-actor-reentry';
  let manifest:DurableRebindManifest,rootPre:typeof base0;
  const limits={...base0.limits,maxCalls:actorMode?40:100,maxSteps:actorMode?60:150};
  // leaf 的 limits 参与 pin digest：worker 以根的 limits 派生 leaf，这里保持一致。
  const leafOf=(id:string)=>{const pre=definition(id,quantity,empty,v=>v);const widened={...pre,limits};return {...widened,pin:{...widened.pin,codecManifestDigest:take(definitionManifestDigest(widened,defaultDurableStoreLimits()))}};};
  const control=()=>{const c=base0.control();return {...c,limits:{...c.limits,maxActiveMs:5000,...(actorMode?{}:{maxWork:15000000,maxEvents:200})}};};
  if(actorMode){
    const leaf=leafOf('owner-actor-stage');
    const actor:PersistentActor<bigint,bigint>={key:'actor',pin:leaf.pin,input:quantity,output:quantity,stages:['prepare'],
      validateStage:(stage,input)=>stage==='prepare'&&input===12n?{kind:'accepted',value:undefined}:{kind:'rejected',code:'INVALID_DEFINITION'},
      runStage:async(stage,input)=>{executions++;assert.equal(stage,'prepare');assert.equal(input,12n);return {status:'COMPLETE',value:24n};}};
    manifest=DurableRebindManifest.declare(r=>r.actor(actor));
    // 中断阶段按同一 stage/input 重入，不重启初始业务路径。
    rootPre={...base0,manifest,limits,control,continuations:{finish:async(ctx)=>{rootSteps++;const result=await ctx.actor(actor,'kill-stage','prepare',12n);assert.deepEqual(result,{status:'COMPLETE',value:24n});return {kind:'complete',outcome:result};}}};
  }else{
    const token=createWorkflowSlot('owner-region-slot',(v):v is bigint=>typeof v==='bigint');
    const okv=<V>(value:V)=>({status:'COMPLETE' as const,value});
    const takeOutcome=<V>(r:import('../../src/standard-workflow.js').StandardWorkflowOutcome<V>):V=>{assert.equal(r.status,'COMPLETE');if(r.status!=='COMPLETE')throw Error('outcome');return r.value;};
    const cap=bindWorkflowFunction<bigint,bigint>({id:'calculate',description:'typed transform',inputs:{value:token},outputs:{value:token},
      input:r=>r.read('value',token),output:(v,w)=>w.put('value',token,v),
      node:{id:'calculate',goal:'typed transform',requiredKnowledge:[],before:()=>okv(undefined),run:v=>{executions++;assert.equal(v,12n);return okv(24n);},after:()=>okv(undefined),project:()=>({effect:'none',detail:null}),replay:'pure-read-only'}});
    const anchor:WorkflowNodeProposal={alias:'required',capability:cap.id,input:{value:{kind:'context',slot:'value'}}};
    const d:WorkflowRegionDefinition<bigint,bigint>={id:'owner-region',goal:'typed flow',constraints:[],limits:{maxWork:10000000,maxDescendantDepth:1,maxCandidateBytes:4096,maxJsonDepth:16,maxJsonItems:1024,maxNodes:8,maxBindings:16,maxEdits:4,maxProjectionBytes:32768},
      capabilities:[cap],knowledge:{maxItems:4,equal:Object.is,current:()=>({epoch:0,context:{scope:'owner-region',revisions:new Map([['authority','v1']])}})},current:()=>true,
      requiredKnowledge:[{key:'value',accepts:['authority']}],optionalKnowledge:[],contextSlots:{value:token},layout:[{kind:'anchor',id:'anchor',node:anchor}],replay:'pure-read-only',
      refresh:(_v,_root,_view,writer)=>{takeOutcome(writer.put('value',token,12n));return okv({changed:[],dependencies:[{key:'value',dependsOn:[]}],observations:[{key:'value',origin:'authority',state:'known',value:12n,source:{id:'authority',scope:'owner-region',revision:'v1'}}],slotEvidence:{value:['value']}});},
      plan:v=>{plans++;return okv({source:'native',proposal:{runId:v.runId,regionId:v.regionId,planRevision:v.planRevision??0,factRevision:v.factRevision,action:v.progress.some(n=>n.state==='pending')?'continue':'finish',edits:[]}});},
      admit:()=>okv(undefined),canSkip:()=>okv(undefined),canRebind:()=>okv(undefined),
      complete:v=>{completions++;const n=v.progress.at(-1)!;return v.reader.read(n.instanceId+'/value',token);}};
    const leaf=leafOf('owner-region-leaf');
    const region:PersistentRegion<bigint,bigint>={key:'region',pin:leaf.pin,input:quantity,output:quantity,definition:d};
    manifest=DurableRebindManifest.declare(r=>{r.slot({key:'typed',slot:token,codec:quantity});r.region(region);});
    rootPre={...base0,manifest,limits,control,continuations:{finish:async(ctx)=>{rootSteps++;const result=await ctx.region(region,'kill-stage',12n);assert.deepEqual(result,{status:'COMPLETE',value:24n});return {kind:'complete',outcome:result};}}};
  }
  const root={...rootPre,pin:{...rootPre.pin,codecManifestDigest:take(definitionManifestDigest(rootPre,defaultDurableStoreLimits()))}};
  let denial:Readonly<{id:string;action:'read'|'advance'|'dispatch'|'settle'}>|undefined;
  const host:TrustedHostPolicy={...policy(()=>known,()=>Date.now()),
    authorize:r=>denial&&r.runId===denial.id&&r.action===denial.action?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    confirmFormerStopped:o=>stopped&&admit&&!!former&&JSON.stringify(o)===JSON.stringify(former)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'}};
  const options:StoreOptions={path,namespace:'app',storeId:'owner',declarations:manifest,policy:host,limits:{busyTimeoutMs:1000}};
  let store:DurableClientStore|undefined,worker:ReturnType<typeof killAtBarrier>|undefined;
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let b=take(store.bind(root));const created=take(store.createRun(b,'order',12n)),id=created.id;
    worker=killAtBarrier(mode,path,id,known);
    const ready=await worker.ready;former=ready.owner;
    const sql=new DatabaseSync(path);
    try{
      const prefix=actorMode?'actor:':'region-live:';
      const entries=()=>sql.prepare("SELECT * FROM dh_reservation WHERE root_id=? AND admission_id LIKE ? ORDER BY admission_id").all(id,prefix+'%');
      const occurrences=()=>sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? AND occurrence_id<>?').all(id,id);
      const entryBefore=entries()[0]!,occBefore=occurrences();
      assert.equal(entries().length,1);assert.equal(entryBefore.state,'open');assert.equal(entryBefore.epoch,1);assert.equal(entryBefore.active_reserved_ms,0);
      assert.equal(occBefore.length,1);assert.equal(occBefore[0]?.status,'pending');assert.equal(occBefore[0]?.declaration_key,JSON.stringify([actorMode?'actor':'region',actorMode?'actor':'region']));
      assert.equal(occBefore[0]?.occurrence_id,entryBefore.occurrence_id);
      assert.deepEqual(store.claimRun(b,id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(entries(),[entryBefore]);
      assert.equal(worker.child.kill('SIGKILL'),true);stopped=await worker.exited;assert.equal(stopped,true);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(root));
      assert.deepEqual(store.claimRun(b,id,ready.claimed.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
      assert.deepEqual(entries(),[entryBefore]);
      admit=true;
      const snapshot=()=>({runs:sql.prepare('SELECT * FROM dh_runs WHERE root_id=? ORDER BY run_id').all(id),
        reservations:sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(id),
        occurrences:sql.prepare('SELECT * FROM dh_occurrences WHERE root_id=? ORDER BY occurrence_id').all(id),
        local:sql.prepare('SELECT * FROM dh_wf_'+b.key+' WHERE run_id=?').get(id),
        balances:sql.prepare('SELECT * FROM dh_local_budget WHERE root_id=? ORDER BY occurrence_id').all(id),
        meta:sql.prepare('SELECT * FROM dh_meta').get()});
      const beforeResume=snapshot(),pendingId=String(entryBefore.occurrence_id);
      // 每种已知权限拒绝均不能推进原始 epoch；权限恢复后沿用同一原始 revision。
      for(const action of ['read','advance','dispatch','settle'] as const){
        denial={id:pendingId,action};
        assert.deepEqual(await store.resumeBound(b,id,ready.claimed.revision),{kind:'rejected',code:'SCOPE_DENIED'},action);
        assert.deepEqual(snapshot(),beforeResume,action);assert.equal(executions,0);assert.equal(rootSteps,0);
      }
      denial={id,action:'settle'};
      assert.deepEqual(await store.resumeBound(b,id,ready.claimed.revision),{kind:'rejected',code:'SCOPE_DENIED'});
      assert.deepEqual(snapshot(),beforeResume);denial=undefined;
      const resumed=await store.resumeBound(b,id,ready.claimed.revision);
      if(resumed.kind!=='accepted')throw Error(String(resumed.code));
      assert.equal(resumed.value.phase,'SUCCEEDED');assert.equal(resumed.value.epoch,2);assert.equal(rootSteps,1);assert.equal(executions,1);
      const history=entries(),occurrence=occurrences()[0]!;
      assert.equal(history.length,2);assert.deepEqual({...history[0]},{...entryBefore,state:'spent'});
      if(!actorMode){
        // kill 屏障位于 node.run 内：epoch 1 的 region-op 已 spent、被中断的 region-node 在接管后 spent，证明确实是 mid-node 中断后重入。
        const epoch1=sql.prepare("SELECT admission_id,state FROM dh_reservation WHERE root_id=? AND epoch=1 AND (admission_id LIKE 'region-op:%' OR admission_id LIKE 'region-node:%') ORDER BY admission_id").all(id);
        assert.ok(epoch1.some(r=>String(r.admission_id).startsWith('region-node:'))&&epoch1.every(r=>r.state==='spent'));
      }
      assert.equal(history[1]!.epoch,2);assert.equal(history[1]!.state,'settled');assert.equal(history[1]!.occurrence_id,entryBefore.occurrence_id);
      assert.equal(occurrence.status,'accepted');assert.equal(occurrence.revision,1);assert.equal(occurrence.occurrence_id,entryBefore.occurrence_id);
      const payload=JSON.parse(Buffer.from(occurrence.payload as Uint8Array).toString()) as {result:{outputJson:string};regionProjection?:string};
      assert.deepEqual(take(quantity.decode(JSON.parse(payload.result.outputJson))),24n);
      if(!actorMode){
        // 真实节点、图修订、必需前序义务与类型化 Slot 随同一 occurrence 持久化，并在同一原生引擎重入后封存。
        const graph=JSON.parse(payload.regionProjection!) as {planRevision:number;nodes:{state:string;required:boolean}[];slots:{data:string}[];obligations:string[]};
        assert.deepEqual(graph.nodes.map(n=>[n.state,n.required]),[['accepted',true]]);assert.equal(graph.planRevision,0);assert.deepEqual(graph.obligations,[]);
        const values=graph.slots.map(s=>take(quantity.decode(JSON.parse((JSON.parse(s.data) as {valueJson:string}).valueJson))));
        assert.deepEqual(values,[12n,24n]);assert.ok(plans>=1);assert.equal(completions,1);
      }
      assert.deepEqual(take(store.readBoundResult(b,id)).outcome,{status:'COMPLETE',value:24n});
    }finally{sql.close();}
  }finally{
    if(worker&&worker.child.exitCode===null&&worker.child.signalCode===null){const ended=once(worker.child,'exit');worker.child.kill('SIGKILL');await ended;}
    store?.close();rmSync(dir,{recursive:true,force:true});
  }
});

test('R177 deterministic root: ordinary Function calls stay in memory until the business checkpoint',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-simple-calls-')),path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,mode:'normal'|'flush-fault'='normal',entered=0;
  const options:StoreOptions={path,namespace:'app',storeId:'simple-calls',declarations:manifest,
    policy:policy(()=>known,()=>1000),limits:{activeSliceMs:3000,localOperationMs:4000}};
  const base=definition('simple-calls',quantity,manifest,v=>v);
  let store:DurableClientStore|undefined,raw:InstanceType<typeof DatabaseSync>|undefined;
  const counts=(id:string)=>raw!.prepare("SELECT admission_id,charge_json FROM dh_reservation WHERE root_id=? AND admission_id LIKE 'call:%' ORDER BY epoch,admission_id").all(id);
  const remaining=(id:string)=>(JSON.parse(String(raw!.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(id)?.budget_json)) as {remaining:{calls:number;steps:number;work:number}}).remaining;
  const d:typeof base={...base,control:()=>{const c=base.control();return {...c,limits:{...c.limits,maxActiveMs:5000,maxWallMs:10000}};},
    continuations:{finish:async(ctx,v)=>{
      entered++;
      const id=ctx.root.runId,prior=counts(id),before=remaining(id),memoryBefore=ctx.root.remaining();
      for(let i=0;i<3;i++){
        const value=await ctx.root.invoke(()=>v+BigInt(i));
        assert.deepEqual(value,{status:'COMPLETE',value:v+BigInt(i)});
        assert.deepEqual(counts(id),prior);assert.deepEqual(remaining(id),before);
      }
      assert.equal(ctx.root.remaining().calls,memoryBefore.calls-3);
      if(mode==='flush-fault'){
        raw!.exec("CREATE TRIGGER batch_flush_fault BEFORE INSERT ON dh_reservation WHEN NEW.admission_id LIKE 'call:%' BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        return {kind:'complete',outcome:{status:'COMPLETE',value:v}};
      }
      return v===1n?{kind:'checkpoint',next:'finish',state:2n}:{kind:'complete',outcome:{status:'COMPLETE',value:v}};
    }}};
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    raw=new DatabaseSync(path);
    let bound=take(store.bind(d));
    const run=take(store.createRun(bound,'two-stages',1n));
    const first=take(await store.resumeBound(bound,run.id,run.revision));
    assert.equal(first.phase,'RUNNING');assert.equal(counts(run.id).length,1);
    const firstCharge=JSON.parse(String(counts(run.id)[0]?.charge_json)) as {calls:number;steps:number;work:number};
    assert.equal(firstCharge.calls,4);assert.equal(firstCharge.steps,4);
    const afterFirst=remaining(run.id);assert.ok(afterFirst.calls<10);
    take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(d));
    const second=take(await store.resumeBound(bound,run.id,first.revision));
    assert.equal(second.phase,'SUCCEEDED');assert.equal(counts(run.id).length,2);
    assert.deepEqual(take(store.readInitialResult(bound,run.id)).outcome,{status:'COMPLETE',value:2n});
    assert.ok(remaining(run.id).calls<afterFirst.calls);assert.equal(entered,2);
    mode='flush-fault';
    const bad=take(store.createRun(bound,'flush-fault',3n));
    const failed=await store.resumeBound(bound,bad.id,bad.revision);
    raw.exec('DROP TRIGGER batch_flush_fault');
    assert.notEqual(failed.kind,'accepted');
    assert.equal(counts(bad.id).length,0);
    assert.notEqual(store.readInitialResult(bound,bad.id).kind,'accepted');
    const failedView=take(store.inspectBoundRun(bound,bad.id));
    assert.notEqual(failedView.phase,'SUCCEEDED');
    const calls=entered;
    assert.notEqual((await store.resumeBound(bound,bad.id,failedView.revision)).kind,'accepted');
    assert.equal(entered,calls);
  }finally{raw?.close();store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T06: retained acknowledged runs count toward store capacity; authorized increase preserves request deduplication',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-t06-run-capacity-')),path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{}),def=definition('catalog',quantity,manifest,v=>v);
  let known:KnownStoreIdentity|undefined,store:DurableClientStore|undefined;
  const options:StoreOptions={path,namespace:'app',storeId:'capacity',declarations:manifest,policy:policy(()=>known,()=>1000),limits:{maxRuns:2}};
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let bound=take(store.bind(def));
    const ids:string[]=[];
    for(let i=1;i<=2;i++){
      const run:import('../../src/durable-contract.js').RunView=take(store.createRun(bound,'quote-'+i,BigInt(i)));
      assert.equal(take(await store.resumeBound(bound,run.id,run.revision)).phase,'SUCCEEDED');
      const result=take(store.readInitialResult(bound,run.id));
      take(store.acknowledgeBoundResult(bound,run.id,result.resultRevision));ids.push(run.id);
    }
    assert.deepEqual(store.createRun(bound,'quote-3',3n),{kind:'rejected',code:'BOUND_EXCEEDED'});
    assert.equal(take(store.createRun(bound,'quote-1',1n)).id,ids[0]);
    assert.equal(take(store.configureLimits(0,{maxRuns:3})).limits.maxRuns,3);
    known=store.identity;take(store.close());
    store=take(DurableClientStore.open({...options,limits:{maxRuns:3}},'open-known'));bound=take(store.bind(def));
    // Existing request identity includes the original policy; a changed policy cannot recreate it.
    assert.deepEqual(store.createRun(bound,'quote-1',1n),{kind:'rejected',code:'REVISION_CONFLICT'});
    assert.equal(take(store.inspectBoundRun(bound,ids[0]!)).phase,'SUCCEEDED');
    assert.equal(take(store.createRun(bound,'quote-3',3n)).phase,'CREATED');
    assert.deepEqual(store.createRun(bound,'quote-4',4n),{kind:'rejected',code:'BOUND_EXCEEDED'});
  }finally{store?.close();rmSync(dir,{recursive:true,force:true});}
});
