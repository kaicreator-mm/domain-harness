import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { createHash } from 'node:crypto';
import { ClientWorkflowStoreElement, DurableWorkflowElement, DurableRebindManifest,
  defaultDurableStoreLimits, StandardWorkflowSession, createWorkflowSlot } from '@kaicreator/domain-harness';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity, StoreOptions,
  TrustedHostPolicy } from '@kaicreator/domain-harness';
// 独立编写的生成期数据合同：不 import SDK 私有文件，不签发运行期权限。
function canonical(value:unknown):string {
  if (value===null||typeof value==='string'||typeof value==='boolean'||typeof value==='number') return JSON.stringify(value);
  if (Array.isArray(value)) return '['+value.map(canonical).join(',')+']';
  if (typeof value!=='object') throw Error('non-JSON fixture descriptor');
  const data=value as Record<string,unknown>;
  return '{'+Object.keys(data).sort().map(key=>JSON.stringify(key)+':'+canonical(data[key])).join(',')+'}';
}
function hash(domain:string,value:unknown):string {
  return createHash('sha256').update(domain+'\0').update(canonical(value)).digest('hex');
}
function fixturePin<I,M extends object,S,O,C extends string>(d:DurableWorkflowDefinition<I,M,S,O,C>,manifestDigest:string):string {
  const {codecManifestDigest:unused,...pin}=d.pin;void unused;
  const codec=(value:{id:string;version:number})=>({id:value.id,version:value.version});
  return hash('dh-definition-codec-manifest-v1',{...pin,manifest:manifestDigest,
    input:codec(d.input),state:codec(d.state),output:codec(d.output),memory:[],continuations:['finish'],
    limits:d.limits,durableLimits:{},completion:{goal:d.completion.goal,required:[],terminalReads:0,hasObserver:false}});
}

function take<T>(reply:DurableReply<T>):T {
  if (reply.kind!=='accepted') throw Error(reply.code);
  return reply.value;
}
const positiveBigInt:DurableValueCodec<bigint>={id:'catalog-quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
const date:DurableValueCodec<Date>={id:'inspection-date',version:1,encode:v=>v.toISOString(),
  decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};

function fixture<I,S>(id:string,manifest:DurableRebindManifest,manifestDigest:string,input:DurableValueCodec<I>,state:DurableValueCodec<S>,prepare:(v:I)=>S,
  onContinuation:()=>void):DurableWorkflowDefinition<I,Record<never,never>,S,S,'finish'> {
  const d:DurableWorkflowDefinition<I,Record<never,never>,S,S,'finish'>={
    pin:{definitionId:id,version:'1',packageId:'public-domain-fixtures',packageDigest:'a'.repeat(64),schemaVersion:1,
      codecId:state.id,codecVersion:state.version,codecManifestDigest:'0'.repeat(64)},
    input,state,output:state,memory:{},manifest,limits:{maxCalls:10,maxSteps:15,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true}),
    completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'finish',state:prepare(v)}),
    continuations:{finish:async(_ctx,v)=>{onContinuation();return {kind:'complete',outcome:{status:'COMPLETE',value:v}};}},
  };
  return {...d,pin:{...d.pin,codecManifestDigest:fixturePin(d,manifestDigest)}};
}
test('T01d: package-root catalog demand and maintenance scheduling create typed tasks and query after reopen',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-foundation-'));
  const path=join(realpathSync(dir),'client.sqlite');
  const demandSlot=createWorkflowSlot('demand',(v):v is bigint=>typeof v==='bigint'&&v>0n);
  const inspectionSlot=createWorkflowSlot('inspection',(v):v is Date=>v instanceof Date&&Number.isFinite(v.getTime()));
  const demand={key:'catalog-demand',slot:demandSlot,codec:positiveBigInt};
  const inspection={key:'maintenance-inspection',slot:inspectionSlot,codec:date};
  const catalogManifest=DurableRebindManifest.declare(r=>r.slot(demand));
  const maintenanceManifest=DurableRebindManifest.declare(r=>r.slot(inspection));
  const manifest=DurableRebindManifest.declare(r=>{r.slot(inspection);r.slot(demand);});
  // 只根据公开生成期数据合同独立计算，不借用 SDK 私有函数。
  const demandDescriptor={kind:'slot',key:demand.key,descriptor:{key:demand.key,slotId:demandSlot.id,codec:{id:positiveBigInt.id,version:1}}};
  const inspectionDescriptor={kind:'slot',key:inspection.key,descriptor:{key:inspection.key,slotId:inspectionSlot.id,codec:{id:date.id,version:1}}};
  const manifestDigest=hash('dh-rebind-manifest-v1',[demandDescriptor,inspectionDescriptor]);
  let continuations=0;
  const catalog=fixture('catalog-restock',catalogManifest,hash('dh-rebind-manifest-v1',[demandDescriptor]),positiveBigInt,positiveBigInt,
    v=>{if(v>100n)throw Error('inventory bound');return v*7n;},()=>continuations++);
  const maintenance=fixture('maintenance-next-inspection',maintenanceManifest,hash('dh-rebind-manifest-v1',[inspectionDescriptor]),date,date,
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
    assert.deepEqual(p.limits,defaultDurableStoreLimits());
    identity={path,namespace:options.namespace,storeId:options.storeId,generation:0,
      manifestDigest,policyRevision:p.revision,policyDigest:p.digest};
    assert.equal(store.bind({...catalog,pin:{...catalog.pin,codecManifestDigest:'0'.repeat(64)}}).kind,'rejected');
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
    const rebind=take(store.bind(catalog));
    assert.equal(take(await rebind.start('restock-1',9n)).id,first.id);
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

test('T01 member pairs: distinct catalog and maintenance stores exercise public configuration and custody',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-member-pairs-'));
  const domains=['catalog','maintenance'] as const;
  const active:ClientWorkflowStoreElement[]=[];
  try {
    for(const domain of domains) {
      const path=join(realpathSync(dir),domain+'.sqlite');
      const slot=createWorkflowSlot(domain+'-quantity',(v):v is bigint=>typeof v==='bigint'&&v>0n);
      const entry={key:domain+'-quantity',slot,codec:positiveBigInt};
      const manifest=DurableRebindManifest.declare(r=>r.slot(entry));
      const manifestDigest=hash('dh-rebind-manifest-v1',[{kind:'slot',key:entry.key,descriptor:{
        key:entry.key,slotId:slot.id,codec:{id:positiveBigInt.id,version:1}}}]);
      let called=0;
      const definition=fixture(domain+'-plan',manifest,manifestDigest,positiveBigInt,positiveBigInt,
        v=>domain==='catalog'?v*7n:v*24n,()=>called++);
      let known:KnownStoreIdentity|undefined;
      let exclusive=false,permit=true,foreign=false,wrongOwner=false;
      const policy:TrustedHostPolicy={
        authorize:()=>permit&&!foreign?{kind:'accepted',value:undefined}:{kind:'rejected',code:'SCOPE_DENIED'},
        currentOwner:()=>({id:domain,hostId:'local',processId:wrongOwner?0:process.pid,incarnationNonce:domain}),
        trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'clock'}}),
        confirmContinuity:i=>known&&canonical(i)===canonical(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
        confirmExclusiveMaintenance:()=>exclusive?{kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'},
        confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
        verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
      };
      const options:StoreOptions={path,namespace:domain,storeId:domain,declarations:manifest,policy,
        limits:{maxRecordBytes:131072}};
      assert.equal(ClientWorkflowStoreElement.open(options,'open-known').kind,'rejected');
      let store=take(ClientWorkflowStoreElement.open(options,'create-new'));active.push(store);
      const initial=take(store.inspectLimits());
      known={path,namespace:domain,storeId:domain,generation:0,manifestDigest,policyRevision:initial.revision,policyDigest:initial.digest};
      const defaults=defaultDurableStoreLimits();assert.ok(Object.isFrozen(defaults));
      assert.notEqual(defaults,defaultDurableStoreLimits());assert.equal(defaults.maxRecordBytes,65536);
      assert.throws(()=>Object.assign(defaults,{maxRecordBytes:1}));
      assert.equal(store.bind({...definition,pin:{...definition.pin,codecManifestDigest:'0'.repeat(64)}}).kind,'rejected');
      const bound=take(store.bind(definition));
      const run=take(await bound.start(domain+'-request',3n));
      const second=take(await bound.start(domain+'-request-2',4n));
      const large=BigInt('1'.repeat(70000));
      assert.equal((await bound.start(domain+'-too-large',large,{maxRecordBytes:65536})).kind,'rejected');
      const expanded=take(await bound.start(domain+'-large',large));
      assert.equal(expanded.phase,'CREATED');
      assert.equal(take(await bound.start(domain+'-request',3n)).id,run.id);
      assert.equal((await bound.start(domain+'-request',4n)).kind,'rejected');
      assert.equal(take(store.inspect(run.id)).id,run.id);
      const page=take(store.list(1));assert.ok(page.nextCursor);
      assert.equal(store.list(1,'forged').kind,'rejected');
      foreign=true;
      assert.deepEqual(store.inspect(run.id),{kind:'rejected',code:'SCOPE_DENIED'});
      assert.deepEqual(store.list(1,page.nextCursor),{kind:'rejected',code:'SCOPE_DENIED'});
      assert.equal(store.configureLimits(0,{maxRuns:2000}).kind,'rejected');
      foreign=false;
      assert.equal(store.configureLimits(0,{maxRuns:2000}).kind,'rejected');
      assert.deepEqual(take(store.inspectLimits()),initial);
      exclusive=true;wrongOwner=true;
      assert.deepEqual(store.configureLimits(0,{maxRuns:2000}),{kind:'unknown',code:'OWNER_UNPROVEN'});
      wrongOwner=false;
      assert.equal(store.configureLimits(0,{unknownKey:1} as never).kind,'rejected');
      assert.equal(store.configureLimits(0,Object.defineProperty({},'maxRuns',{get:()=>{throw Error('accessor');},enumerable:true})).kind,'rejected');
      const raw=new DatabaseSync(path,{readOnly:true});
      try {
        const prior=raw.prepare('SELECT initial_policy_json,initial_policy_digest,budget_json,deadline_ms FROM dh_runs WHERE run_id=?').get(run.id);
        const configured=take(store.configureLimits(0,{maxRuns:2000}));
        assert.equal(configured.revision,1);assert.equal(configured.limits.maxRuns,2000);
        assert.ok(Object.isFrozen(configured.limits));
        known={...known,policyRevision:configured.revision,policyDigest:configured.digest};
        assert.equal(store.configureLimits(0,{maxRuns:3000}).kind,'rejected');
        assert.deepEqual(take(store.inspectLimits()),configured);
        assert.deepEqual(raw.prepare('SELECT initial_policy_json,initial_policy_digest,budget_json,deadline_ms FROM dh_runs WHERE run_id=?').get(run.id),prior);
        assert.equal(raw.prepare('SELECT count(*) n FROM dh_runs').get()?.n,3);
        const table=String(raw.prepare('SELECT physical_name FROM dh_definitions').get()?.physical_name);
        assert.match(table,/^dh_wf_[0-9a-f]{64}$/);
        const stored=raw.prepare('SELECT length(checkpoint) AS n FROM '+table+' WHERE run_id=?').get(expanded.id);
        assert.ok(Number(stored?.n)>65536);
      } finally {raw.close();}
      take(store.close());
      assert.equal(store.inspect(run.id).kind,'rejected');
      assert.equal(ClientWorkflowStoreElement.open({...options,limits:{}},'open-known').kind,'rejected');
      const {limits:unused,...implicit}=options;void unused;
      store=take(ClientWorkflowStoreElement.open(implicit,'open-known'));active.push(store);
      assert.equal(take(store.inspectLimits()).revision,1);
      assert.deepEqual(take(store.inspect(run.id)),run);
      assert.deepEqual(take(store.inspect(second.id)),second);
      assert.deepEqual(take(store.inspect(expanded.id)),expanded);
      assert.equal(store.list(1,page.nextCursor).kind,'rejected');
      permit=false;assert.equal(store.list(2).kind,'rejected');permit=true;
      assert.equal(called,0);
      take(store.close());
    }
  } finally {for(const store of active)store.close();rmSync(dir,{recursive:true,force:true});}
});
