import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { ClientWorkflowStoreElement, DurableRebindManifest, defaultDurableStoreLimits } from '../../src/index.js';
import { DurableClientStore } from '../../src/durable-store.js';
import { definitionManifestDigest } from '../../src/durable-codec.js';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity, StoreOptions, WaitSource, WaitEvent } from '../../src/index.js';

function take<T>(r:DurableReply<T>):T {if(r.kind!=='accepted')throw Error(r.code);return r.value;}
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};

test('T04b: quiescent approval pause and resume preserve the seal and reject stale input',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-control-')),path=join(dir,'client.sqlite');
  let known:KnownStoreIdentity|undefined,store:ClientWorkflowStoreElement|undefined,now=1000,authorized=true,steps=0,verifications=0;
  const source:WaitSource<bigint>={id:'approval',pin:'approval-v1',codec:quantity,verify:async event=>{
    verifications++;const value=quantity.decode(event.payload);
    return value.kind==='accepted'?{kind:'accepted',value:{value:value.value,sourceRevision:'approval-1',evidenceRef:'ticket-1'}}:value;
  }};
  const manifest=DurableRebindManifest.declare(r=>r.wait(source));
  const def:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'request'|'finish'>={
    pin:{definitionId:'approval-control',version:'1',packageId:'control-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,codecId:'quantity',codecVersion:1,codecManifestDigest:'0'.repeat(64)},
    input:quantity,state:quantity,output:quantity,memory:{},manifest,limits:{maxCalls:20,maxSteps:30,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:'approval-control',revisions:new Map()}})},current:()=>true}),
    completion:{goal:'approval-control',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'request',state:v}),continuations:{
      request:async(_ctx,v)=>{steps++;return {kind:'wait',next:'finish',state:v,businessStatus:'ASK',wait:{kind:'approval',sourceId:'approval',correlation:'approval',decisionKey:'approve',inputCodecId:'quantity',prompt:{amount:v.toString()},dueAt:now}};},
      finish:async(ctx,v)=>{steps++;const input=take(ctx.acceptedWait(source));assert.ok(input);return {kind:'complete',outcome:{status:'COMPLETE',value:v+input.value}};}
    }};
  const root={...def,pin:{...def.pin,codecManifestDigest:take(definitionManifestDigest(def,defaultDurableStoreLimits()))}};
  const options:StoreOptions={path,namespace:'app',storeId:'control',declarations:manifest,policy:{
    authorize:r=>r.action==='control'&&!authorized?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'owner',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'})
  }};
  try{
    const initial=take(DurableClientStore.open(options,'create-new'));known=initial.identity;take(initial.close());
    store=take(ClientWorkflowStoreElement.open(options,'open-known'));
    let flow=take(store.bind(root));const created=take(await flow.start('approval',12n));
    const waiting=take(await flow.resume(created.id,created.revision));assert.equal(waiting.phase,'WAITING');
    const before=take(flow.listPendingWaits(created.id,1)).records[0]!;
    take(flow.acknowledgeWaitPublication(created.id,before.waitId,before.publicationRevision));
    const sql=new DatabaseSync(path);
    try{
      const reservations=()=>sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(created.id);
      const history=reservations();
      const old:WaitEvent={waitId:before.waitId,eventId:'approve-1',sourceId:'approval',correlation:'approval',decisionKey:'approve',expectedRevision:before.expectedRevision,expectedControlRevision:before.expectedControlRevision,payload:'3'};
      authorized=false;assert.deepEqual(store.control(created.id,0,'pause'),{kind:'rejected',code:'SCOPE_DENIED'});authorized=true;
      const paused=take(store.control(created.id,0,'pause'));assert.equal(paused.phase,'PAUSED');assert.equal(paused.controlRevision,1);assert.equal(paused.revision,waiting.revision);
      assert.equal((await flow.resolveWait(created.id,old)).kind,'rejected');assert.equal((await flow.resolveWait(created.id,{...old,expectedControlRevision:paused.controlRevision})).kind,'rejected');assert.equal((await flow.resume(created.id,paused.revision)).kind,'rejected');assert.equal(verifications,0);
      assert.deepEqual(store.control(created.id,0,'resume'),{kind:'rejected',code:'REVISION_CONFLICT'});
      take(store.close());store=take(ClientWorkflowStoreElement.open(options,'open-known'));flow=take(store.bind(root));
      const resumed=take(store.control(created.id,1,'resume'));assert.equal(resumed.phase,'WAITING');assert.equal(resumed.controlRevision,2);
      const current=take(flow.pendingWait(created.id,before.waitId));assert.equal(current.expectedControlRevision,2);assert.equal(current.publicationRevision,before.publicationRevision);assert.equal(current.publication,'acknowledged');
      assert.equal(flow.acknowledgeWaitPublication(created.id,before.waitId,before.publicationRevision).kind,'accepted');
      assert.deepEqual(await flow.resolveWait(created.id,old),{kind:'rejected',code:'REVISION_CONFLICT'});assert.equal(verifications,0);
      assert.deepEqual(reservations(),history);assert.equal(steps,1);
      const consumed=take(await flow.resolveWait(created.id,{...old,expectedControlRevision:2}));
      assert.equal(consumed.revision,resumed.revision+1);
      const done=take(await flow.resume(created.id,consumed.revision));assert.equal(done.phase,'SUCCEEDED');
      assert.deepEqual(take(flow.readResult(created.id)).outcome,{status:'COMPLETE',value:15n});assert.equal(steps,2);assert.equal(verifications,1);
      assert.equal(store.control(created.id,2,'cancel').kind,'rejected');
      // 同一已登记业务的另外两个实际 Run 验证取消及绝对期限。
      const c=take(await flow.start('cancel',9n)),cw=take(await flow.resume(c.id,c.revision));
      const pending=take(flow.listPendingWaits(c.id,1)).records[0]!;
      assert.equal(take(store.control(c.id,cw.controlRevision,'cancel')).phase,'CANCELLED');
      assert.deepEqual(take(flow.listPendingWaits(c.id,1)).records,[]);
      assert.equal((await flow.resolveWait(c.id,{...old,waitId:pending.waitId,expectedRevision:cw.revision,expectedControlRevision:cw.controlRevision+1,eventId:'cancelled'})).kind,'rejected');
      const t=take(await flow.start('timeout',9n)),tw=take(await flow.resume(t.id,t.revision));
      now+=6000;
      assert.equal(take(store.control(t.id,tw.controlRevision,'pause')).phase,'TIMED_OUT');
      assert.equal((await flow.resume(t.id,tw.revision)).kind,'rejected');
      assert.deepEqual(take(flow.listPendingWaits(t.id,1)).records,[]);
      assert.equal(steps,4);assert.equal(verifications,1);
    }finally{sql.close();}
  }finally{store?.close();rmSync(dir,{recursive:true,force:true});}
});

for(const mode of ['local-cancel','remote-cancel','deadline','pause','pause-unknown','child-cancel'] as const)test('T04b: active '+mode+' waits for actual settlement without late business publication',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-active-control-')),path=join(dir,'client.sqlite');
  let known:KnownStoreIdentity|undefined,store:ClientWorkflowStoreElement|undefined,other:ClientWorkflowStoreElement|undefined;
  let enter!:()=>void,release!:()=>void,aborted=false,steps=0,lateCalls=0,afterPause=0,now=1000;
  const entered=new Promise<void>(r=>{enter=r;}),gate=new Promise<void>(r=>{release=r;});
  const manifest=DurableRebindManifest.declare(()=>{});
  const def:DurableWorkflowDefinition<bigint,Record<never,never>,bigint,bigint,'finish'|'after'>={
    pin:{definitionId:'active-control',version:'1',packageId:'control-fixtures',packageDigest:'b'.repeat(64),schemaVersion:1,codecId:'quantity',codecVersion:1,codecManifestDigest:'0'.repeat(64)},
    input:quantity,state:quantity,output:quantity,memory:{},manifest,limits:{maxCalls:20,maxSteps:30,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:'active-control',revisions:new Map()}})},current:()=>true}),
    completion:{goal:'active-control',requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'finish',state:v}),continuations:{
      finish:async(ctx,v)=>{steps++;ctx.root.signal.addEventListener('abort',()=>{aborted=true;},{once:true});enter();await gate;
        await ctx.root.work(1,async()=>{lateCalls++;return {status:'COMPLETE',value:v};});
        if(mode==='pause')return {kind:'checkpoint',next:'after',state:v+1n};
        if(mode==='pause-unknown')throw Error('No verified checkpoint');
        return {kind:'complete',outcome:{status:'COMPLETE',value:v}};
      },
      after:async(_ctx,v)=>{afterPause++;return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}
    }};
  const childPre:typeof def={...def,pin:{...def.pin,definitionId:'active-child'},continuations:{
    ...def.continuations,finish:async(ctx,v)=>{
      if(v===1n)return {kind:'complete',outcome:{status:'COMPLETE',value:v}};
      ctx.root.signal.addEventListener('abort',()=>{aborted=true;},{once:true});enter();await gate;
      await ctx.root.work(1,async()=>{lateCalls++;return {status:'COMPLETE',value:v};});
      return {kind:'complete',outcome:{status:'COMPLETE',value:v}};
    }
  }};
  const child={...childPre,pin:{...childPre.pin,codecManifestDigest:take(definitionManifestDigest(childPre,defaultDurableStoreLimits()))}};
  const slot={key:'child',pin:child.pin,input:quantity,output:quantity};
  const registered=mode==='child-cancel'?DurableRebindManifest.declare(r=>r.child(slot,child)):manifest;
  const configured:typeof def=mode==='child-cancel'?{...def,manifest:registered,continuations:{
    ...def.continuations,finish:async(ctx,v)=>{
      steps++;assert.deepEqual(await ctx.child(slot,'done',1n),{status:'COMPLETE',value:1n});
      await ctx.child(slot,'active',v);
      return {kind:'complete',outcome:{status:'COMPLETE',value:v}};
    }
  }}:def;
  const root={...configured,pin:{...configured.pin,codecManifestDigest:take(definitionManifestDigest(configured,defaultDurableStoreLimits()))}};
  const options:StoreOptions={path,namespace:'app',storeId:'active-control',declarations:registered,policy:{
    authorize:()=>({kind:'accepted',value:undefined}),
    currentOwner:()=>({id:'owner',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'})
  }};
  try{
    const initial=take(DurableClientStore.open(options,'create-new'));known=initial.identity;take(initial.close());
    store=take(ClientWorkflowStoreElement.open(options,'open-known'));
    other=take(ClientWorkflowStoreElement.open(options,'open-known'));
    const flow=take(store.bind(root)),observer=take(other.bind(root)),created=take(await flow.start('active',12n));
    const running=flow.resume(created.id,created.revision);
    await Promise.race([entered,running.then(r=>{throw Error('Unexpected early result '+JSON.stringify(r));})]);
    const before=take(other.inspect(created.id));
    const sql=new DatabaseSync(path);
    try{
      const open=()=>sql.prepare("SELECT count(*) AS n FROM dh_reservation WHERE root_id=? AND state='open'").get(created.id)?.n;
      if(mode==='child-cancel'){
        const children=()=>sql.prepare('SELECT * FROM dh_runs WHERE parent_id=? ORDER BY run_id').all(created.id);
        const previous=children().find(r=>r.phase==='SUCCEEDED')!,active=children().find(r=>r.phase==='RUNNING')!;
        assert.ok(previous&&active);assert.equal(open(),2);
        const requested=take(store.control(created.id,before.controlRevision,'cancel'));
        assert.equal(requested.phase,'RUNNING');assert.equal(aborted,true);
        assert.equal(take(other.inspect(String(active.run_id))).phase,'RUNNING');assert.equal(open(),2);
        release();const stopped=take(await running);assert.equal(stopped.phase,'CANCELLED');assert.equal(open(),0);
        assert.deepEqual(children().find(r=>r.run_id===previous.run_id),previous);
        assert.equal(take(other.inspect(String(previous.run_id))).phase,'SUCCEEDED');
        const childView=take(other.inspect(String(active.run_id)));assert.equal(childView.phase,'CANCELLED');assert.equal(childView.delivery,'unavailable');
        assert.equal(children().find(r=>r.run_id===active.run_id)?.outcome_json,null);
        assert.equal(lateCalls,0);assert.equal(steps,1);
        assert.equal(take(observer.readResult(created.id)).outcome,undefined);
        assert.equal((await observer.resume(created.id,stopped.revision)).kind,'rejected');
        take(other.close());other=take(ClientWorkflowStoreElement.open(options,'open-known'));
        assert.deepEqual(take(other.inspect(String(active.run_id))),childView);
        assert.equal(take(other.inspect(String(previous.run_id))).phase,'SUCCEEDED');
        return;
      }
      assert.equal(open(),1);
      if(mode==='pause'||mode==='pause-unknown'){
        const requested=take(other.control(created.id,before.controlRevision,'pause'));
        assert.equal(requested.phase,'RUNNING');assert.equal(requested.reason,'STOP_PAUSE_REQUESTED');assert.equal(aborted,false);
        assert.equal(open(),1);assert.equal((await observer.resume(created.id,requested.revision)).kind,'rejected');
        release();const paused=take(await running);assert.equal(paused.phase,mode==='pause'?'PAUSED':'UNKNOWN');assert.equal(open(),0);
        if(mode==='pause-unknown'){
          assert.equal(other.control(created.id,paused.controlRevision,'resume').kind,'rejected');
          assert.equal((await flow.resume(created.id,paused.revision)).kind,'rejected');
          assert.equal(take(observer.readResult(created.id)).outcome,undefined);
          assert.equal(steps,1);assert.equal(lateCalls,0);assert.equal(afterPause,0);
          return;
        }
        assert.equal(lateCalls,0);assert.equal(steps,1);assert.equal(afterPause,0);
        const previous=sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(created.id);
        const budget=()=>JSON.parse(String(sql.prepare('SELECT budget_json FROM dh_runs WHERE run_id=?').get(created.id)?.budget_json)).remaining;
        const balance=budget();
        const ready=take(other.control(created.id,paused.controlRevision,'resume'));assert.equal(ready.phase,'RUNNING');
        assert.deepEqual(budget(),balance);assert.equal(ready.revision,paused.revision);
        const done=take(await flow.resume(created.id,ready.revision));assert.equal(done.phase,'SUCCEEDED');assert.equal(done.epoch,2);
        assert.deepEqual(take(observer.readResult(created.id)).outcome,{status:'COMPLETE',value:13n});
        assert.equal(steps,1);assert.equal(afterPause,1);
        assert.deepEqual(sql.prepare('SELECT * FROM dh_reservation WHERE root_id=? AND epoch=1 ORDER BY admission_id').all(created.id),previous);
        assert.ok(budget().calls<balance.calls);
        return;
      }
      if(mode==='deadline'){
        // 可信时钟跨过实际绝对期限，原生回调结束时结算超时而非发布成功。
        now+=6000;
        assert.equal(take(other.inspect(created.id)).phase,'RUNNING');assert.equal(open(),1);
      }else{
        const requested=take((mode==='local-cancel'?store:other).control(created.id,before.controlRevision,'cancel'));
        assert.equal(requested.phase,'RUNNING');assert.equal(requested.reason,'STOP_CANCEL_REQUESTED');assert.equal(aborted,mode==='local-cancel');
        assert.deepEqual(take(other.inspect(created.id)),requested);assert.equal(open(),1);
        assert.equal(take(observer.readResult(created.id)).outcome,undefined);
        assert.equal((await observer.resume(created.id,requested.revision)).kind,'rejected');
        assert.equal(other.control(created.id,before.controlRevision,'cancel').kind,'rejected');
      }
      assert.equal(store.close().kind,'rejected');
      release();const done=take(await running);assert.equal(done.phase,mode==='deadline'?'TIMED_OUT':'CANCELLED');assert.equal(done.delivery,'unavailable');
      assert.equal(open(),0);assert.equal(steps,1);assert.equal(lateCalls,0);
      assert.deepEqual(take(other.inspect(created.id)),done);assert.equal(take(observer.readResult(created.id)).outcome,undefined);
      assert.equal(other.control(created.id,done.controlRevision,'resume').kind,'rejected');
    }finally{sql.close();}
  }finally{release();other?.close();store?.close();rmSync(dir,{recursive:true,force:true});}
});
