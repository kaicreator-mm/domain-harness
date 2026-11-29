import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { DurableClientStore } from '../../src/durable-store.js';
import { DurableRebindManifest, definitionManifestDigest } from '../../src/durable-codec.js';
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
    control:()=>({limits:{maxWork:100,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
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
      const budget=JSON.parse(String(row?.budget_json)) as {remaining:{calls:number;steps:number}};
      assert.equal(budget.remaining.calls,10);assert.equal(budget.remaining.steps,15);
      const local=raw.prepare('SELECT checkpoint FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      assert.equal(Buffer.from(local?.checkpoint as Uint8Array).toString(),'"24"');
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
      assert.equal(Buffer.from(local?.checkpoint as Uint8Array).toString(),'"46"');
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
