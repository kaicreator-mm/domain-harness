import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { ClientWorkflowStoreElement, DurableWorkflowElement, DurableRebindManifest,
  defaultDurableStoreLimits, StandardWorkflowSession } from '@kaicreator/domain-harness';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity, StoreOptions,
  TrustedHostPolicy } from '@kaicreator/domain-harness';
// 作者端生成期测试夹具准备；实际消费者只调用上述包根。不是独立 SDK-only 生成资格。
import { definitionManifestDigest, inspectRebindManifest } from '../../dist/durable-codec.js';

function take<T>(reply:DurableReply<T>):T {
  if (reply.kind!=='accepted') throw Error(reply.code);
  return reply.value;
}
const positiveBigInt:DurableValueCodec<bigint>={id:'catalog-quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
const date:DurableValueCodec<Date>={id:'inspection-date',version:1,encode:v=>v.toISOString(),
  decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};

function fixture<I,S>(id:string,manifest:DurableRebindManifest,input:DurableValueCodec<I>,state:DurableValueCodec<S>,prepare:(v:I)=>S,
  onContinuation:()=>void):DurableWorkflowDefinition<I,Record<never,never>,S,S,'finish'> {
  const d:DurableWorkflowDefinition<I,Record<never,never>,S,S,'finish'>={
    pin:{definitionId:id,version:'1',packageId:'public-domain-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,
      codecId:state.id,codecVersion:state.version,codecManifestDigest:'0'.repeat(64)},
    input,state,output:state,memory:{},manifest,limits:{maxCalls:10,maxSteps:15,maxDepth:4},
    control:()=>({limits:{maxWork:100,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true}),
    completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'finish',state:prepare(v)}),
    continuations:{finish:async(_ctx,v)=>{onContinuation();return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}},
  };
  return {...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
}
test('T01d: package-root catalog demand and maintenance scheduling create typed tasks and query after reopen',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-foundation-'));
  const path=join(realpathSync(dir),'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  let continuations=0;
  const catalog=fixture('catalog-restock',manifest,positiveBigInt,positiveBigInt,
    v=>{if(v>100n)throw Error('inventory bound');return v*7n;},()=>continuations++);
  const maintenance=fixture('maintenance-next-inspection',manifest,date,date,
    v=>new Date(v.getTime()+7*86400000),()=>continuations++);
  let identity:KnownStoreIdentity|undefined;
  let permit=true;
  const policy:TrustedHostPolicy={
    authorize:()=>permit?{kind:'accepted',value:undefined}:{kind:'rejected',code:'SCOPE_DENIED'},
    currentOwner:()=>({id:'public-fixture',hostId:'local',processId:process.pid,incarnationNonce:'fixture'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'test-clock'}}),
    confirmContinuity:i=>identity!==undefined&&Object.keys(identity).every(k=>i[k as keyof KnownStoreIdentity]===identity?.[k as keyof KnownStoreIdentity])?
      {kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'domain-fixtures',storeId:'public-store',declarations:manifest,policy};
  let store:ClientWorkflowStoreElement|undefined;
  try {
    store=take(ClientWorkflowStoreElement.open(options,'create-new'));
    const p=take(store.inspectLimits());
    identity={path,namespace:options.namespace,storeId:options.storeId,generation:0,
      manifestDigest:take(inspectRebindManifest(manifest,p.limits)),policyRevision:p.revision,policyDigest:p.digest};
    const a=take(store.bind(catalog)),b=take(store.bind(maintenance));
    assert.ok(a instanceof DurableWorkflowElement);
    const first=take(await a.start('restock-1',9n)),second=take(await b.start('schedule-1',new Date('2027-01-01T00:00:00Z')));
    assert.equal(first.phase,'CREATED');assert.equal(second.phase,'CREATED');assert.notEqual(first.id,second.id);
    assert.equal((await a.start('invalid-demand',101n)).kind,'rejected');
    assert.equal(take(await a.start('restock-1',9n)).id,first.id);
    assert.equal(continuations,0);
    const raw=new DatabaseSync(path,{readOnly:true});
    try {
      const rows=raw.prepare('SELECT definition_id,physical_name FROM dh_definitions ORDER BY definition_id').all();
      assert.equal(rows.length,2);
      const expected=['"63"','"2027-01-08T00:00:00.000Z"'];
      for(const [i,row] of rows.entries()){
        const name=String(row.physical_name);assert.match(name,/^dh_wf_[0-9a-f]{64}$/);
        const checkpoint=raw.prepare('SELECT checkpoint FROM '+name).get();
        assert.equal(Buffer.from(checkpoint?.checkpoint as Uint8Array).toString(),expected[i]);
      }
    } finally {raw.close();}
    take(store.close());
    assert.equal((await a.start('after-close',1n)).kind,'rejected');
    store=take(ClientWorkflowStoreElement.open(options,'open-known'));
    assert.deepEqual(take(store.inspect(first.id)),first);assert.deepEqual(take(store.inspect(second.id)),second);
    const list=take(store.list(10));assert.equal(list.complete,true);assert.equal(list.records.length,2);
    permit=false;assert.equal(store.inspect(first.id).kind,'rejected');assert.equal(store.list(10).kind,'rejected');
    permit=true;
    // 普通 Workflow 保持原有六态结果与单轮 Session 行为，不进入持久化入口。
    const ephemeral=new StandardWorkflowSession({maxCalls:1,maxSteps:2,maxDepth:0});
    assert.deepEqual(await ephemeral.run(()=>({status:'COMPLETE',value:42})),{status:'COMPLETE',value:42});
    assert.equal((await ephemeral.run(()=>({status:'COMPLETE',value:0}))).status,'FAILED');
    assert.equal(continuations,0);
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
