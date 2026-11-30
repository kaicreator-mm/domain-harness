import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync, realpathSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { createHash } from 'node:crypto';
import { ClientWorkflowStoreElement, DurableWorkflowElement, DurableRebindManifest,
  defaultDurableStoreLimits, StandardWorkflowSession, createWorkflowSlot, WorkflowMemoryElement } from '@kaicreator/domain-harness';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity, StoreOptions,
  TrustedHostPolicy, MemoryDomain, MemoryScope, MemoryCandidate } from '@kaicreator/domain-harness';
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
        assert.equal((JSON.parse(Buffer.from(checkpoint?.checkpoint as Uint8Array).toString()) as {stateJson:string}).stateJson,expected[i]);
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

test('T02d candidate: public shared memory management supplies typed inputs to two actual native business workflows',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-memory-'));
  const path=join(realpathSync(dir),'client.sqlite');
  const scope:MemoryScope={kind:'user',id:'buyer'},session:MemoryScope={kind:'session',id:'next-task'};
  let now=1000,permit=true,targetPermit=true,sourceCurrent=true,maintenanceCurrent=true,sourceUnknown=false,crossAllowed=true,continuity=true,deniedRun:string|undefined,known:KnownStoreIdentity|undefined;
  const task:MemoryScope={kind:'task',id:'order-task'},targetTask:MemoryScope={kind:'task',id:'next-task'},foreignTask:MemoryScope={kind:'task',id:'foreign-task'};
  let taskMember=true,targetTaskMember=true,withdrawOnConfirm=false;
  function domain<T>(id:string,codec:DurableValueCodec<T>):MemoryDomain<{plan:T}> {
    return {id,pin:'v1',fields:{plan:{codec,scopes:['app','user','session','task'],maxEntries:8,retentionMs:1000,
      confirm:c=>{
        if(withdrawOnConfirm&&c.provenance[0]?.scope.kind==='task') targetTaskMember=false;
        const source=c.provenance[0];
        if (!source||source.sourceId!==id+'-source'||id==='catalog'&&source.revision==='v1'&&!sourceCurrent) return {kind:'rejected',code:'SCOPE_DENIED'};
        if (sourceUnknown&&id==='maintenance') return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
        if (id==='maintenance'&&!maintenanceCurrent) return {kind:'rejected',code:'SCOPE_DENIED'};
        if (c.sources.some(r=>r.domainId!==id)&&(!crossAllowed||id!=='catalog'||c.sources.length!==2||
            c.sources[0]?.domainId!=='catalog'||c.sources[1]?.domainId!=='maintenance'||c.sources[1]?.fieldKey!=='plan'||
            c.sources[1]?.codecId!==date.id)) return {kind:'rejected',code:'SCOPE_DENIED'};
        if (c.origin!=='user'&&c.origin!=='derived') return {kind:'rejected',code:'SCOPE_DENIED'};
        return {kind:'accepted',value:{value:c.value,confirmation:{status:c.origin==='user'?'confirmed':'derived',source}}};
      }}}};
  }
  const catalog=domain('catalog',positiveBigInt),maintenance=domain('maintenance',date);
  const manifest=DurableRebindManifest.declare(r=>{r.memory(catalog);r.memory(maintenance);});
  const descriptor=<T>(d:MemoryDomain<{plan:T}>)=>({kind:'memory',key:d.id,descriptor:{id:d.id,pin:d.pin,
    fields:[{key:'plan',codec:{id:d.fields.plan.codec.id,version:d.fields.plan.codec.version},
      scopes:['app','session','task','user'],maxEntries:8,retentionMs:1000}]}});
  const manifestDigest=hash('dh-rebind-manifest-v1',[descriptor(catalog),descriptor(maintenance)]);
  const policy:TrustedHostPolicy={
    authorize:r=>!permit||r.scope.kind==='session'&&r.scope.id===session.id&&!targetPermit||r.action==='memory-read'&&r.scope.kind==='workflow'&&r.runId===deniedRun||r.scope.kind==='task'&&!(r.scope.id===task.id&&taskMember||r.scope.id===targetTask.id&&targetTaskMember)?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'public-memory',hostId:'local',processId:process.pid,incarnationNonce:'fixture'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>continuity&&known!==undefined&&Object.keys(known).every(k=>i[k as keyof KnownStoreIdentity]===known?.[k as keyof KnownStoreIdentity])?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'app',storeId:'public-memory',declarations:manifest,policy};
  const candidate=<T>(id:string,value:T,revision='v1'):MemoryCandidate<T>=>({value,origin:'user',sources:[],
    provenance:[{sourceId:id+'-source',revision,scope}]});
  let store:ClientWorkflowStoreElement|undefined;
  try {
    store=take(ClientWorkflowStoreElement.open(options,'create-new'));
    const p=take(store.inspectLimits());
    known={storeId:options.storeId,namespace:options.namespace,path,generation:0,manifestDigest,policyRevision:p.revision,policyDigest:p.digest};
    const a=take(store.memory(catalog)),b=take(store.memory(maintenance));
    // task 由受信 Host 成员资格决定，不能把 task 字符串或同名 session 当成 Run/授权。
    const taskCandidate=<T>(id:string,value:T,revision='task-v1'):MemoryCandidate<T>=>({value,origin:'user',sources:[],
      provenance:[{sourceId:id+'-source',revision,scope:task}]});
    const taskDate=new Date('2027-02-01T00:00:00Z');
    const taskQty=take(a.capture('plan',task,taskCandidate('catalog',9n)));
    const taskDue=take(b.capture('plan',task,taskCandidate('maintenance',taskDate)));
    const taskDerived=take(a.capture('plan',task,{value:27n,origin:'derived',sources:[taskQty,taskDue],
      provenance:[...taskCandidate('catalog',9n).provenance,...taskCandidate('maintenance',taskDate).provenance]}));
    const rawTask=new DatabaseSync(path);
    try {
      const snapshot=()=>({rows:rawTask.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all(),
        locators:rawTask.prepare('SELECT * FROM dh_memory_locator ORDER BY locator_key').all(),
        edges:rawTask.prepare('SELECT * FROM dh_memory_dependency ORDER BY dependent_key,source_key').all(),meta:rawTask.prepare('SELECT * FROM dh_meta').get()});
      const before=snapshot();
      assert.equal(take(a.read('plan',taskQty)).value,9n);
      assert.deepEqual(take(b.read('plan',taskDue)).value,taskDate);
      assert.equal(take(a.read('plan',taskDerived)).value,27n);
      assert.equal(take(a.query('plan',{scope:task,limit:2,maxExamined:2})).records.length,2);
      assert.equal(take(b.queryMetadata('plan',{scope:task,limit:1,maxExamined:1})).records[0]?.ref.id,taskDue.id);
      assert.deepEqual(take(a.handoff(taskDerived,targetTask)),taskDerived);
      assert.deepEqual(take(b.handoff(taskDue,targetTask)),taskDue);
      assert.equal(a.handoff(taskQty,foreignTask).kind,'rejected');
      assert.equal(a.read('plan',{...taskQty,scope:foreignTask}).kind,'rejected');
      assert.equal(a.read('plan',{...taskQty,scope:{kind:'session',id:task.id}}).kind,'rejected');
      assert.equal(a.capture('plan',foreignTask,{...taskCandidate('catalog',9n),provenance:[{sourceId:'catalog-source',revision:'task-v1',scope:foreignTask}]}).kind,'rejected');
      assert.equal(a.query('plan',{scope:foreignTask,limit:1,maxExamined:1}).kind,'rejected');
      assert.equal(a.queryMetadata('plan',{scope:foreignTask,limit:1,maxExamined:1}).kind,'rejected');
      targetTaskMember=false;assert.equal(a.handoff(taskDerived,targetTask).kind,'rejected');targetTaskMember=true;
      withdrawOnConfirm=true;assert.equal(a.handoff(taskDerived,targetTask).kind,'rejected');
      withdrawOnConfirm=false;targetTaskMember=true;
      taskMember=false;
      assert.equal(a.read('plan',taskQty).kind,'rejected');
      assert.equal(a.metadata(taskQty).kind,'rejected');
      assert.equal(a.query('plan',{scope:task,limit:1,maxExamined:1}).kind,'rejected');
      assert.equal(a.queryMetadata('plan',{scope:task,limit:1,maxExamined:1}).kind,'rejected');
      assert.equal(a.handoff(taskQty,targetTask).kind,'rejected');
      assert.equal(a.correct('plan',taskQty,taskCandidate('catalog',10n,'task-v2')).kind,'rejected');
      assert.equal(b.revoke(taskDue).kind,'rejected');
      assert.deepEqual(snapshot(),before);
      taskMember=true;
      const revisedTask=take(a.correct('plan',taskQty,taskCandidate('catalog',10n,'task-v2')));
      assert.equal(a.read('plan',taskQty).kind,'rejected');
      assert.equal(a.read('plan',taskDerived).kind,'rejected');
      assert.equal(take(a.read('plan',revisedTask)).value,10n);
      assert.equal(take(a.metadata({...taskDerived,revision:taskDerived.revision+1})).status,'invalidated');
      take(b.revoke(taskDue));
      assert.equal(b.read('plan',taskDue).kind,'rejected');
      assert.equal(take(b.metadata({...taskDue,revision:taskDue.revision+1})).status,'revoked');
      assert.equal(a.capture('plan',task,taskCandidate('catalog',9n)).kind,'rejected');
    } finally {rawTask.close();}

    // 实际接纳的请求/消费 Run；普通原生业务成员消费原引用，不将 CREATED 宣告为完成。
    const catalogOnly=DurableRebindManifest.declare(r=>r.memory(catalog));
    const maintenanceOnly=DurableRebindManifest.declare(r=>r.memory(maintenance));
    const request=fixture('request',catalogOnly,hash('dh-rebind-manifest-v1',[descriptor(catalog)]),positiveBigInt,positiveBigInt,v=>v,()=>{});
    const reserveDef=fixture('reserve',catalogOnly,hash('dh-rebind-manifest-v1',[descriptor(catalog)]),positiveBigInt,positiveBigInt,v=>v,()=>{});
    const plan=fixture('repair-plan',maintenanceOnly,hash('dh-rebind-manifest-v1',[descriptor(maintenance)]),date,date,v=>v,()=>{});
    const scheduleDef=fixture('schedule',maintenanceOnly,hash('dh-rebind-manifest-v1',[descriptor(maintenance)]),date,date,v=>v,()=>{});
    const both=fixture('combined',manifest,manifestDigest,positiveBigInt,positiveBigInt,v=>v,()=>{});
    const requestRun=take(await take(store.bind(request)).start('request',12n));
    const reserveRun=take(await take(store.bind(reserveDef)).start('reserve',12n));
    const planRun=take(await take(store.bind(plan)).start('repair',new Date('2027-01-01T00:00:00Z')));
    const scheduleRun=take(await take(store.bind(scheduleDef)).start('schedule',new Date('2027-01-01T00:00:00Z')));
    const bothRun=take(await take(store.bind(both)).start('combined',12n));
    const target=(id:string):MemoryScope=>({kind:'workflow',id});

    assert.ok(a instanceof WorkflowMemoryElement);assert.ok(b instanceof WorkflowMemoryElement);
    assert.throws(()=>Reflect.construct(WorkflowMemoryElement,[Symbol('fake'),store,catalog]),/DH_DURABLE_MEMORY_UNADMITTED/);
    assert.equal(store.memory({...catalog}).kind,'rejected');
    const demand=take(a.capture('plan',scope,candidate('catalog',12n)));
    const inspection=new Date('2027-01-01T00:00:00.000Z');
    const dateRef=take(b.capture('plan',scope,candidate('maintenance',inspection)));
    const derived=take(a.capture('plan',scope,{...candidate('catalog',24n),origin:'derived',sources:[demand]}));
    assert.deepEqual(take(a.read('plan',derived)).sources,[demand]);
    assert.equal(take(a.read('plan',demand)).value,12n);
    assert.equal(b.read('plan',demand).kind,'rejected');
    assert.equal(b.metadata(demand).kind,'rejected');
    assert.equal(b.revoke(demand).kind,'rejected');
    const forged=Object.defineProperty({...demand},'fieldKey',{enumerable:true,get(){throw Error('untrusted accessor');}});
    assert.equal(a.metadata(forged).kind,'rejected');
    assert.equal(a.remove(forged).kind,'rejected');
    assert.equal(a.handoff(forged,session).kind,'rejected');
    assert.equal(a.metadata(null as never).kind,'rejected');
    assert.equal(a.query('plan',{scope,limit:2,maxExamined:2}).kind,'accepted');
    assert.equal(take(a.queryMetadata('plan',{scope,limit:2,maxExamined:2})).records.some(v=>Object.hasOwn(v,'value')),false);
    assert.deepEqual(take(a.handoff(demand,session)),demand);
    assert.deepEqual(take(b.handoff(dateRef,session)),dateRef);
    targetPermit=false;assert.equal(a.handoff(demand,session).kind,'rejected');targetPermit=true;
    assert.deepEqual(take(a.handoff(demand,target(requestRun.id))),demand);
    assert.deepEqual(take(b.handoff(dateRef,target(planRun.id))),dateRef);
    const reserve=()=>new StandardWorkflowSession({maxCalls:1,maxSteps:3,maxDepth:0}).run(()=>{
      const h=a.handoff(demand,target(reserveRun.id));
      const r=h.kind==='accepted'?a.read('plan',h.value):h;
      return r.kind==='accepted'?{status:'COMPLETE' as const,value:r.value.value*7n}:{status:'REJECT' as const,reason:{code:'MEMORY_DENIED',message:'source unavailable'}};
    });
    const schedule=()=>new StandardWorkflowSession({maxCalls:1,maxSteps:3,maxDepth:0}).run(()=>{
      const h=b.handoff(dateRef,target(scheduleRun.id));
      const r=h.kind==='accepted'?b.read('plan',h.value):h;
      return r.kind==='accepted'?{status:'COMPLETE' as const,value:new Date(r.value.value.getTime()+7*86400000)}:{status:'REJECT' as const,reason:{code:'MEMORY_DENIED',message:'source unavailable'}};
    });
    assert.deepEqual(await reserve(),{status:'COMPLETE',value:84n});
    assert.deepEqual(await schedule(),{status:'COMPLETE',value:new Date('2027-01-08T00:00:00.000Z')});
    deniedRun=reserveRun.id;
    assert.equal((await reserve()).status,'REJECT');assert.equal((await schedule()).status,'COMPLETE');
    deniedRun=undefined;
    sourceUnknown=true;
    assert.deepEqual(b.read('plan',dateRef),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.deepEqual(b.query('plan',{scope,limit:2,maxExamined:2}),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.deepEqual(b.handoff(dateRef,target(scheduleRun.id)),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.equal((await schedule()).status,'REJECT');
    assert.equal((await reserve()).status,'COMPLETE');
    sourceUnknown=false;
    // 用户记忆的跨 session / 新任务交接不复制值；伪造 scope 与 LLM 推断不能晋升。
    assert.equal(a.capture('plan',session,{...candidate('catalog',12n),origin:'inferred'}).kind,'rejected');
    assert.equal(a.read('plan',{...demand,scope:session}).kind,'rejected');
    const preference=take(a.capture('plan',session,{value:4n,origin:'user',sources:[],provenance:[{sourceId:'catalog-source',revision:'preference',scope:session}],validUntil:1500}));
    assert.deepEqual(take(a.handoff(preference,target(reserveRun.id))),preference);
    assert.equal(take(a.read('plan',preference)).value,4n);
    assert.equal(take(a.metadata(preference)).retentionUntil,2000);
    assert.equal(take(a.metadata(preference)).validUntil,1500);
    sourceCurrent=false;
    assert.equal((await reserve()).status,'REJECT');
    assert.equal(a.read('plan',derived).kind,'rejected');
    assert.equal((await schedule()).status,'COMPLETE');
    sourceCurrent=true;
    const revised=take(a.correct('plan',demand,candidate('catalog',15n,'v2')));
    assert.equal(a.read('plan',demand).kind,'rejected');
    assert.equal(a.read('plan',derived).kind,'rejected');
    assert.equal(take(a.metadata({...derived,revision:derived.revision+1})).status,'invalidated');
    assert.equal(take(a.read('plan',revised)).value,15n);
    const crossCandidate:MemoryCandidate<bigint>={value:45n,origin:'derived',sources:[revised,dateRef],
      provenance:[...candidate('catalog',15n,'v2').provenance,...candidate('maintenance',inspection).provenance]};
    crossAllowed=false;assert.equal(a.capture('plan',scope,crossCandidate).kind,'rejected');crossAllowed=true;
    assert.equal(a.capture('plan',scope,{...crossCandidate,sources:[revised,{...dateRef,domainPin:'forged'}]}).kind,'rejected');
    assert.equal(a.capture('plan',scope,{...crossCandidate,sources:[revised,{...dateRef,codecId:positiveBigInt.id}]}).kind,'rejected');
    const cross=take(a.capture('plan',scope,crossCandidate));
    assert.deepEqual(take(a.read('plan',cross)).sources,[revised,dateRef]);
    assert.equal(take(a.read('plan',cross)).value,45n);
    assert.equal(b.read('plan',cross).kind,'rejected');
    assert.equal(a.handoff(cross,target(reserveRun.id)).kind,'rejected');
    assert.deepEqual(take(a.handoff(cross,target(bothRun.id))),cross);
    sourceUnknown=true;
    assert.deepEqual(a.read('plan',cross),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    assert.deepEqual(a.handoff(cross,target(bothRun.id)),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
    sourceUnknown=false;
    maintenanceCurrent=false;assert.equal(a.read('plan',cross).kind,'rejected');
    assert.equal(take(a.read('plan',revised)).value,15n);
    maintenanceCurrent=true;crossAllowed=false;assert.equal(a.read('plan',cross).kind,'rejected');crossAllowed=true;
    const raw=new DatabaseSync(path);
    try {
      const before=raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all();
      const meta=raw.prepare('SELECT * FROM dh_meta').get();
      raw.exec("CREATE TRIGGER cross_fault BEFORE UPDATE ON dh_memory WHEN OLD.status='confirmed' BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(b.revoke(dateRef).kind,'rejected');raw.exec('DROP TRIGGER cross_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all(),before);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),meta);
    } finally {raw.close();}
    take(b.revoke(dateRef));
    assert.equal(a.read('plan',cross).kind,'rejected');
    assert.equal(take(a.metadata({...cross,revision:cross.revision+1})).status,'invalidated');
    assert.equal(take(a.read('plan',revised)).value,15n);
    assert.equal((await schedule()).status,'REJECT');
    const tomb={...dateRef,revision:dateRef.revision+1};
    assert.equal(take(b.metadata(tomb)).status,'revoked');
    take(b.remove(tomb));
    permit=false;assert.equal(store.memory(catalog).kind,'rejected');assert.equal(a.read('plan',revised).kind,'rejected');permit=true;
    take(store.close());
    assert.equal(a.read('plan',revised).kind,'rejected');assert.equal(store.memory(catalog).kind,'rejected');
    continuity=false;
    assert.deepEqual(ClientWorkflowStoreElement.open(options,'open-known'),{kind:'rejected',code:'RESTORE_UNPROVEN'});
    continuity=true;
    store=take(ClientWorkflowStoreElement.open(options,'open-known'));
    const reopened=take(store.memory(catalog));
    assert.equal(take(reopened.read('plan',revised)).value,15n);
    assert.equal(reopened.read('plan',demand).kind,'rejected');
    now=1500;
    assert.equal(reopened.read('plan',preference).kind,'rejected');
    assert.equal(take(reopened.read('plan',revised)).value,15n);
    now=2000;
    assert.equal(reopened.read('plan',revised).kind,'rejected');
    const reopenedMaintenance=take(store.memory(maintenance));
    assert.equal(take(reopenedMaintenance.metadata(tomb)).status,'revoked');
    assert.equal(reopenedMaintenance.read('plan',tomb).kind,'rejected');
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03b: public resume/readResult executes typed two-stage roots and rejects substituted terminal value',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-resume-')),path=join(realpathSync(dir),'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{}),manifestDigest=hash('dh-rebind-manifest-v1',[]);
  let identity:KnownStoreIdentity|undefined,dispatch=true,read=true;
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='dispatch'&&!dispatch||r.action==='read'&&!read?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'public-resume',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'test-clock'}}),
    confirmContinuity:i=>identity!==undefined&&Object.keys(identity).every(k=>i[k as keyof KnownStoreIdentity]===identity?.[k as keyof KnownStoreIdentity])?
      {kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),confirmExclusiveMaintenance:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'domain-fixtures',storeId:'public-resume',declarations:manifest,policy};
  let store:ClientWorkflowStoreElement|undefined;
  try{
    store=take(ClientWorkflowStoreElement.open(options,'create-new'));
    const p=take(store.inspectLimits());
    identity={path,namespace:options.namespace,storeId:options.storeId,generation:0,manifestDigest,policyRevision:p.revision,policyDigest:p.digest};
    let first=0,second=0,validated=0;
    function two<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,output:T):DurableWorkflowDefinition<T,Record<never,never>,T,T,'finish'>{
      const base=fixture(id,manifest,manifestDigest,codec,codec,v=>v,()=>{});
      return {...base,completion:{...base.completion,validate:v=>{validated++;assert.deepEqual(v,output);return {status:'COMPLETE',value:undefined};}},
        continuations:{finish:async(_ctx,v)=>{
          if(JSON.stringify(codec.encode(v))===JSON.stringify(codec.encode(input))){
            first++;return {kind:'checkpoint',next:'finish',state:next};
          }
          second++;assert.deepEqual(v,next);return {kind:'complete',outcome:{status:'COMPLETE',value:output}};
        }}};
    }
    const catalog=two('catalog-public-resume',positiveBigInt,12n,24n,36n);
    const maintenance=two('maintenance-public-resume',date,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));
    let a=take(store.bind(catalog)),b=take(store.bind(maintenance));
    const x=take(await a.start('catalog',12n)),y=take(await b.start('maintenance',new Date('2027-01-01T00:00:00Z')));
    assert.deepEqual(take(a.readResult(x.id)),{run:x});assert.equal(a.readResult(y.id).kind,'rejected');
    dispatch=false;assert.equal((await a.resume(x.id,x.revision)).kind,'rejected');assert.deepEqual(take(store.inspect(x.id)),x);dispatch=true;
    const [r1,r2]=await Promise.all([a.resume(x.id,x.revision),b.resume(y.id,y.revision)]);
    const s1=take(r1),s2=take(r2);
    assert.equal(first,2);assert.equal(second,0);assert.equal(validated,0);
    assert.deepEqual(take(a.readResult(x.id)),{run:s1});assert.deepEqual(take(b.readResult(y.id)),{run:s2});
    assert.equal((await a.resume(x.id,x.revision)).kind,'rejected');
    take(store.close());store=take(ClientWorkflowStoreElement.open(options,'open-known'));a=take(store.bind(catalog));b=take(store.bind(maintenance));
    const [f1,f2]=await Promise.all([a.resume(x.id,s1.revision),b.resume(y.id,s2.revision)]);
    const final1=take(f1),final2=take(f2);assert.equal(final1.phase,'SUCCEEDED');assert.equal(final2.phase,'SUCCEEDED');
    assert.equal(first,2);assert.equal(second,2);assert.equal(validated,2);
    assert.deepEqual(take(a.readResult(x.id)),{run:final1,outcome:{status:'COMPLETE',value:36n},resultRevision:final1.revision});
    assert.deepEqual(take(b.readResult(y.id)),{run:final2,outcome:{status:'COMPLETE',value:new Date('2027-01-08T00:00:00Z')},resultRevision:final2.revision});
    assert.equal((await a.resume(x.id,final1.revision)).kind,'rejected');
    read=false;assert.equal(a.readResult(x.id).kind,'rejected');read=true;
    const raw=new DatabaseSync(path);
    try{
      const row=raw.prepare('SELECT outcome_json FROM dh_runs WHERE run_id=?').get(x.id)!;
      const exact=String(row.outcome_json),data=JSON.parse(exact) as {outputJson:string};
      // 同身份、合法 Codec、同长度和 canonical key order 仍不得替换实际已接受结果。
      data.outputJson='"37"';const substitute=JSON.stringify(data);assert.equal(substitute.length,exact.length);
      raw.prepare('UPDATE dh_runs SET outcome_json=? WHERE run_id=?').run(substitute,x.id);
      assert.equal(a.readResult(x.id).kind,'rejected');
      raw.prepare('UPDATE dh_runs SET outcome_json=? WHERE run_id=?').run(exact,x.id);
      const table=String(raw.prepare('SELECT physical_name FROM dh_definitions WHERE definition_id=?').get(catalog.pin.definitionId)?.physical_name);
      assert.match(table,/^dh_wf_[0-9a-f]{64}$/);
      const checkpoint=raw.prepare('SELECT checkpoint FROM '+table+' WHERE run_id=?').get(x.id)?.checkpoint as Uint8Array;
      const projected=JSON.parse(Buffer.from(checkpoint).toString('utf8')) as {stateJson:string};
      projected.stateJson='"25"';
      raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(Buffer.from(JSON.stringify(projected)),x.id);
      assert.equal(a.readResult(x.id).kind,'rejected');
      raw.prepare('UPDATE '+table+' SET checkpoint=? WHERE run_id=?').run(checkpoint,x.id);
      assert.deepEqual(take(a.readResult(x.id)).outcome,{status:'COMPLETE',value:36n});
    }finally{raw.close();}
    assert.equal(first,2);assert.equal(second,2);assert.equal(validated,2);
  }finally{store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03b: package-root child composition and accepted result reuse across reopen',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-public-child-composition-')),path=join(realpathSync(dir),'client.sqlite');
  const empty=DurableRebindManifest.declare(()=>{}),emptyDigest=hash('dh-rebind-manifest-v1',[]);
  let initialized=0,executed=0,rootSteps=0,identity:KnownStoreIdentity|undefined,error:unknown;
  const child=fixture('catalog-child',empty,emptyDigest,positiveBigInt,positiveBigInt,v=>{initialized++;return v*3n;},()=>executed++);
  const slot={key:'catalog-child',pin:child.pin,input:child.input,output:child.output};
  const manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
  const codec={id:positiveBigInt.id,version:positiveBigInt.version};
  const manifestDigest=hash('dh-rebind-manifest-v1',[{kind:'child',key:slot.key,descriptor:{key:slot.key,pin:child.pin,input:codec,output:codec,childManifest:child.pin.codecManifestDigest}}]);
  const base=fixture('catalog-parent',manifest,manifestDigest,positiveBigInt,positiveBigInt,v=>v,()=>{});
  const root:typeof base={...base,continuations:{finish:async(ctx,v)=>{
    try{
      rootSteps++;
      assert.deepEqual(await ctx.child(slot,'order',12n),{status:'COMPLETE',value:36n});
      if(v===12n)return {kind:'checkpoint',next:'finish',state:24n};
      assert.equal(v,24n);return {kind:'complete',outcome:{status:'COMPLETE',value:36n}};
    }catch(e){error=e;throw e;}
  }}};
  const options:StoreOptions={path,namespace:'domain-fixtures',storeId:'public-child',declarations:manifest,policy:{
    authorize:()=>({kind:'accepted',value:undefined}),currentOwner:()=>({id:'public-child',hostId:'local',processId:process.pid,incarnationNonce:'one'}),trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'test-clock'}}),
    confirmContinuity:i=>identity!==undefined&&Object.keys(identity).every(k=>i[k as keyof KnownStoreIdentity]===identity?.[k as keyof KnownStoreIdentity])?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),confirmExclusiveMaintenance:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'})}};
  let store:ClientWorkflowStoreElement|undefined;
  try{
    store=take(ClientWorkflowStoreElement.open(options,'create-new'));const p=take(store.inspectLimits());
    identity={path,namespace:options.namespace,storeId:options.storeId,generation:0,manifestDigest,policyRevision:p.revision,policyDigest:p.digest};
    let workflow=take(store.bind(root));const started=take(await workflow.start('catalog',12n));
    const first=await workflow.resume(started.id,started.revision);if(error)throw error;
    const suspended=take(first);assert.equal(suspended.phase,'RUNNING');assert.equal(initialized,1);assert.equal(executed,1);
    take(store.close());store=take(ClientWorkflowStoreElement.open(options,'open-known'));workflow=take(store.bind(root));
    const second=await workflow.resume(started.id,suspended.revision);if(error)throw error;
    const finished=take(second);assert.equal(finished.phase,'SUCCEEDED');assert.equal(rootSteps,2);assert.equal(initialized,1);assert.equal(executed,1);
    assert.deepEqual(take(workflow.readResult(started.id)),{run:finished,outcome:{status:'COMPLETE',value:36n},resultRevision:finished.revision});
  }finally{store?.close();rmSync(dir,{recursive:true,force:true});}
});
