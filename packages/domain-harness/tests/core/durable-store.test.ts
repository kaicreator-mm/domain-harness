import assert from 'node:assert/strict';
import test from 'node:test';
import { SQLiteDatabaseElement } from '../../src/standard-sqlite.js';
import { durableDefinitionTable, installDurableSchema, installDurableDefinition, verifyDurableSchema } from '../../src/durable-schema.js';

test('T01b: exact fixed schema and trusted per-definition table identity',()=>{
  const db=new SQLiteDatabaseElement(':memory:');
  try {
    db.transaction(tx=>{
      installDurableSchema(tx);
      assert.equal(verifyDurableSchema(tx,0),true);
      for (const [key,id] of [['a'.repeat(64),'catalog'],['b'.repeat(64),'maintenance']] as const) {
        const table=installDurableDefinition(tx,key);
        tx.run('INSERT INTO dh_definitions VALUES(?,?,?,?,?,?,?,?,?,?)',[key,key,'fixture','digest',id,'1',1,'manifest',table,'{}']);
      }
      assert.equal(verifyDurableSchema(tx,2),true);
      assert.equal(verifyDurableSchema(tx,1),false);
      assert.throws(()=>durableDefinitionTable('a; DROP TABLE dh_meta'));
    });
    db.transaction(tx=>{
      tx.run('CREATE TABLE rogue (id INTEGER)',[]);
      assert.equal(verifyDurableSchema(tx,2),false);
      tx.run('DROP TABLE rogue',[]);
      assert.equal(verifyDurableSchema(tx,2),true);
    });
  } finally {db.close();}
});
test('T01b: complete schema initialization rollback leaves no tables',()=>{
  const db=new SQLiteDatabaseElement(':memory:');
  try {
    assert.throws(()=>db.transaction(tx=>{installDurableSchema(tx);throw Error('test rollback');}));
    assert.equal(db.select('SELECT name FROM sqlite_schema WHERE sql IS NOT NULL',[],1).length,0);
    db.transaction(tx=>{installDurableSchema(tx);assert.equal(verifyDurableSchema(tx,0),true);});
  } finally {db.close();}
});

import { mkdtempSync, rmSync, existsSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { DurableClientStore } from '../../src/durable-store.js';
import { DurableRebindManifest } from '../../src/durable-codec.js';
import { canonicalPolicy, policyDigest, defaultDurableStoreLimits } from '../../src/durable-contract.js';
import type { DurableReply, KnownStoreIdentity, StoreOptions, TrustedHostPolicy } from '../../src/durable-contract.js';

function acceptedValue<T>(v:DurableReply<T>):T {
  if (v.kind!=='accepted') throw Error(v.code);
  return v.value;
}
function host(continuity:(id:KnownStoreIdentity)=>boolean, allowed=()=>true):TrustedHostPolicy {
  return {
    authorize:()=>allowed()?{kind:'accepted',value:undefined}:{kind:'rejected',code:'SCOPE_DENIED'},
    currentOwner:()=>({id:'fixture',hostId:'local',processId:process.pid,incarnationNonce:'fixture-1'}),
    confirmContinuity:id=>continuity(id)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'fixture'}}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    confirmExclusiveMaintenance:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
  };
}

test('T01b: actual store create/reopen preserves exact custom policy and continuity',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-durable-store-'));
  const file=join(dir,'store.sqlite');
  let known:KnownStoreIdentity|undefined;
  const declarations=DurableRebindManifest.declare(()=>{});
  let permitted=true;
  const base:StoreOptions={path:file,storeId:'catalog-store',namespace:'catalog',
    declarations,policy:host(id=>JSON.stringify(id)===JSON.stringify(known),()=>permitted)};
  let store:DurableClientStore|undefined;
  try {
    const options={...base,limits:{maxRecordBytes:131072,maxRuns:2000,busyTimeoutMs:500}};
    store=acceptedValue(DurableClientStore.open(options,'create-new'));
    known=store.identity;
    const original=acceptedValue(store.inspectLimits());
    assert.equal(original.limits.maxRecordBytes,131072);
    assert.equal(original.digest,policyDigest(original.limits));
    assert.equal(original.revision,0);
    assert.ok(Object.isFrozen(original.limits));
    assert.throws(()=>new SQLiteDatabaseElement(file),/DH_STD_SQLITE_AUTH/);
    assert.equal(DurableClientStore.open(options,'create-new').kind,'rejected');
    assert.equal(store.close().kind,'accepted');
    assert.equal(DurableClientStore.open({...base,limits:{}},'open-known').kind,'rejected');
    store=acceptedValue(DurableClientStore.open(base,'open-known'));
    assert.deepEqual(acceptedValue(store.inspectLimits()),original);
    permitted=false;
    assert.equal(store.inspectLimits().kind,'rejected');
    permitted=true;
    const raw=new DatabaseSync(file);
    try {
      assert.equal(raw.prepare('SELECT policy_json FROM dh_meta').get()?.policy_json,canonicalPolicy(original.limits));
      assert.equal(raw.prepare('PRAGMA journal_mode').get()?.journal_mode,'wal');
      raw.exec('UPDATE dh_meta SET policy_revision=1');
    } finally {raw.close();}
    assert.equal(store.inspectLimits().kind,'rejected');
    store.close();store=undefined;
    assert.equal(DurableClientStore.open(base,'open-known').kind,'rejected');
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
test('T01b: no-config memory store, missing/unauthorized/corrupt known stores fail closed',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-durable-invalid-'));
  const file=join(dir,'unknown.sqlite');
  const base:StoreOptions={path:file,storeId:'maintenance-store',namespace:'maintenance',
    declarations:DurableRebindManifest.declare(()=>{}),policy:host(()=>true)};
  try {
    assert.equal(DurableClientStore.open(base,'open-known').kind,'rejected');
    assert.equal(existsSync(file),false);
    assert.equal(DurableClientStore.open({...base,policy:host(()=>true,()=>false)},'create-new').kind,'rejected');
    assert.equal(existsSync(file),false);
    writeFileSync(file,'not a database');
    const before=readFileSync(file);
    assert.equal(DurableClientStore.open(base,'open-known').kind,'rejected');
    assert.deepEqual(readFileSync(file),before);
    const mem=acceptedValue(DurableClientStore.open({...base,path:':memory:'},'create-new'));
    try {assert.deepEqual(acceptedValue(mem.inspectLimits()).limits,defaultDurableStoreLimits());}
    finally {mem.close();}
  } finally {rmSync(dir,{recursive:true,force:true});}
});
test('T01b: actual staged metadata denies ordinary reopen',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-durable-stage-'));
  const file=join(dir,'store.sqlite');
  const base:StoreOptions={path:file,storeId:'test-store',namespace:'catalog',
    declarations:DurableRebindManifest.declare(()=>{}),policy:host(()=>true)};
  try {
    const store=acceptedValue(DurableClientStore.open(base,'create-new'));
    const id=store.identity;store.close();
    const raw=new DatabaseSync(file);
    try {
      raw.prepare("INSERT INTO dh_restore_manifest VALUES(1,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
        .run('stage','test-store',0,'snapshot','test-store',1,'catalog',id.manifestDigest,0,id.policyDigest,0,id.policyDigest,'STAGED',0);
    } finally {raw.close();}
    assert.equal(DurableClientStore.open(base,'open-known').kind,'rejected');
  } finally {rmSync(dir,{recursive:true,force:true});}
});
test('T01b/c: authorized policy CAS, exact no-op and stale connection refusal',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-durable-config-'));
  const file=join(dir,'store.sqlite');
  let exclusive=false;
  let known:KnownStoreIdentity|undefined;
  const policy={...host(id=>JSON.stringify(id)===JSON.stringify(known)),
    confirmExclusiveMaintenance:()=>exclusive?{kind:'accepted' as const,value:undefined}:{kind:'rejected' as const,code:'OWNER_UNPROVEN' as const}};
  const base:StoreOptions={path:file,storeId:'catalog-store',namespace:'catalog',declarations:DurableRebindManifest.declare(()=>{}),policy};
  let a:DurableClientStore|undefined,b:DurableClientStore|undefined;
  try {
    a=acceptedValue(DurableClientStore.open(base,'create-new'));known=a.identity;
    b=acceptedValue(DurableClientStore.open(base,'open-known'));
    assert.equal(a.configureLimits(0,{maxRuns:2000}).kind,'rejected');
    // 真实调用端独占维护的前提由测试关闭其他实例建立，不把普通布尔值当作进程停止证明。
    b.close();b=undefined;exclusive=true;
    const high=acceptedValue(a.configureLimits(0,{maxRuns:2000,maxRecordBytes:131072}));
    assert.equal(high.revision,1);assert.equal(high.limits.maxRuns,2000);
    known=a.identity;
    assert.equal(acceptedValue(a.configureLimits(1,{maxRuns:2000})).revision,1);
    assert.equal(a.configureLimits(0,{maxRuns:500}).kind,'rejected');
    known=a.identity;exclusive=false;
    b=acceptedValue(DurableClientStore.open(base,'open-known'));
    assert.equal(acceptedValue(b.inspectLimits()).revision,1);
    // 外部受控故障模拟新策略已提交但旧连接仍存在；不得把它当作合法独占维护。
    const raw=new DatabaseSync(file);
    try {raw.exec('UPDATE dh_meta SET policy_revision=2');} finally {raw.close();}
    assert.equal(a.inspectLimits().kind,'rejected');
    assert.equal(b.inspectLimits().kind,'rejected');
  } finally {a?.close();b?.close();rmSync(dir,{recursive:true,force:true});}
});
import { definitionManifestDigest } from '../../src/durable-codec.js';
import type { DurableValueCodec, DurableWorkflowDefinition } from '../../src/durable-contract.js';
function typedDefinition<T>(id:string,codec:DurableValueCodec<T>,valid:(value:T)=>boolean,manifest:DurableRebindManifest):DurableWorkflowDefinition<T,Record<never,never>,T,T,'validate'> {
  const definition:DurableWorkflowDefinition<T,Record<never,never>,T,T,'validate'>={
    pin:{definitionId:id,version:'1',packageId:'domain-fixture',packageDigest:'a'.repeat(64),schemaVersion:1,
      codecId:codec.id,codecVersion:codec.version,codecManifestDigest:'0'.repeat(64)},
    input:codec,state:codec,output:codec,memory:{},manifest,limits:{maxCalls:10,maxSteps:10,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true}),
    initialize:v=>({next:'validate',state:v}),completion:{goal:id,requiredKnowledge:[],terminalReads:0,
      validate:v=>valid(v)?{status:'COMPLETE',value:undefined}:{status:'REJECT',reason:{code:'DOMAIN_INVALID',message:'invalid'}}},
    continuations:{validate:async(_ctx,v)=>valid(v)?{kind:'complete',outcome:{status:'COMPLETE',value:v}}:
      {kind:'complete',outcome:{status:'REJECT',reason:{code:'DOMAIN_INVALID',message:'invalid'}}}},
  };
  return {...definition,pin:{...definition.pin,codecManifestDigest:acceptedValue(definitionManifestDigest(definition,defaultDurableStoreLimits()))}};
}
test('T01b: actual typed definition binding persists two distinct tables and refuses pin substitution',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-durable-def-'));
  const file=join(dir,'store.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  const quantity:DurableValueCodec<bigint>={id:'catalog-quantity',version:1,encode:v=>v.toString(),
    decode:v=>typeof v==='string' && /^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
  const deadline:DurableValueCodec<Date>={id:'maintenance-deadline',version:1,encode:v=>v.toISOString(),
    decode:v=>typeof v==='string' && Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
  const catalog=typedDefinition('catalog-demand',quantity,v=>v>0n,manifest);
  const maintenance=typedDefinition('maintenance-deadline',deadline,v=>v.getTime()>0,manifest);
  const options:StoreOptions={path:file,storeId:'typed-store',namespace:'domain-fixture',declarations:manifest,policy:host(()=>true)};
  let store:DurableClientStore|undefined;
  try {
    store=acceptedValue(DurableClientStore.open(options,'create-new'));
    const a=acceptedValue(store.bind(catalog)),b=acceptedValue(store.bind(maintenance));
    assert.notEqual(a.key,b.key);
    assert.equal(acceptedValue(store.bind(catalog)).key,a.key);
    store.close();store=undefined;
    const raw=new DatabaseSync(file,{readOnly:true});
    try {
      const rows=raw.prepare('SELECT physical_name FROM dh_definitions ORDER BY physical_name').all();
      assert.deepEqual(rows.map(x=>x.physical_name),[durableDefinitionTable(a.key),durableDefinitionTable(b.key)].sort());
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_runs').get()?.n,0);
    } finally {raw.close();}
    store=acceptedValue(DurableClientStore.open(options,'open-known'));
    assert.equal(acceptedValue(store.bind(maintenance)).key,b.key);
    const changed={...catalog,pin:{...catalog.pin,packageDigest:'b'.repeat(64)}};
    const revised={...changed,pin:{...changed.pin,codecManifestDigest:acceptedValue(definitionManifestDigest(changed,defaultDurableStoreLimits()))}};
    assert.equal(store.bind(revised).kind,'rejected');
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T01b: trusted host callbacks cannot reenter or close the same active store',()=>{
  const manifest=DurableRebindManifest.declare(()=>{});
  let store:DurableClientStore|undefined;
  let known:KnownStoreIdentity|undefined;
  let reenter=false;
  let checks=0;
  const base=host(i=>JSON.stringify(i)===JSON.stringify(known));
  const policy:TrustedHostPolicy={...base,
    authorize:()=>{
      if(reenter&&store){
        checks++;
        assert.deepEqual(store.close(),{kind:'rejected',code:'STORE_UNADMITTED'});
        assert.deepEqual(store.inspectLimits(),{kind:'rejected',code:'STORE_UNADMITTED'});
        assert.deepEqual(store.configureLimits(0,{maxRuns:2000}),{kind:'rejected',code:'STORE_UNADMITTED'});
      }
      return {kind:'accepted',value:undefined};
    },
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),
  };
  try {
    store=acceptedValue(DurableClientStore.open({path:':memory:',storeId:'reentry',namespace:'app',declarations:manifest,policy},'create-new'));
    known=store.identity;reenter=true;
    assert.equal(acceptedValue(store.inspectLimits()).revision,0);
    assert.equal(acceptedValue(store.configureLimits(0,{maxRuns:2000})).revision,1);
    known=store.identity;
    assert.equal(acceptedValue(store.inspectLimits()).revision,1);
    assert.ok(checks>=4);
  } finally {store?.close();}
});

test('R71 P2: unsupported provider profile leaves no file or sidecar; same path retry succeeds in both domains',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-profile-preflight-'));
  const manifest=DurableRebindManifest.declare(()=>{});
  try {
    for(const domain of ['catalog','maintenance']){
      const path=join(dir,domain+'.sqlite');
      const options:StoreOptions={path,namespace:domain,storeId:domain,declarations:manifest,policy:host(()=>false)};
      const invalid=DurableClientStore.open({...options,limits:{maxCheckpointBytes:600000000,maxLocalMemoryBytes:600000000,
        maxPayloadBytes:1500000000,maxPhysicalBytes:2000000000}},'create-new');
      assert.deepEqual(invalid,{kind:'rejected',code:'BOUND_EXCEEDED'});
      for(const suffix of ['','-wal','-shm','-journal'])assert.equal(existsSync(path+suffix),false);
      const store=acceptedValue(DurableClientStore.open(options,'create-new'));
      acceptedValue(store.close());
      const prior=readFileSync(path);
      assert.equal(DurableClientStore.open({...options,limits:{maxCheckpointBytes:600000000,maxLocalMemoryBytes:600000000,
        maxPayloadBytes:1500000000,maxPhysicalBytes:2000000000}},'create-new').kind,'rejected');
      assert.deepEqual(readFileSync(path),prior);
      assert.equal(DurableClientStore.open(options,'create-new').kind,'rejected');
      assert.deepEqual(readFileSync(path),prior);
    }
  } finally {rmSync(dir,{recursive:true,force:true});}
});

test('R73: restrictive stage cap preserves admitted schema across restart; growth still uses current cap',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-stage-overoccupancy-'));
  const manifest=DurableRebindManifest.declare(()=>{});
  const codec:DurableValueCodec<string>={id:'text',version:1,encode:v=>v,
    decode:v=>typeof v==='string'?{kind:'accepted',value:v}:{kind:'rejected',code:'CODEC_INVALID'}};
  const active:DurableClientStore[]=[];
  try {
    for(const domain of ['catalog','maintenance']){
      for(const cap of [8,9]){
        const path=join(dir,domain+'-'+cap+'.sqlite');
        let known:KnownStoreIdentity|undefined;
        const policy={...host(id=>JSON.stringify(id)===JSON.stringify(known)),
          confirmExclusiveMaintenance:()=>({kind:'accepted' as const,value:undefined})};
        const options:StoreOptions={path,namespace:domain,storeId:domain,declarations:manifest,policy};
        let store=acceptedValue(DurableClientStore.open(options,'create-new'));active.push(store);known=store.identity;
        const definitions=Array.from({length:10},(_,i)=>typedDefinition(domain+'-'+i,codec,v=>v.length>0,manifest));
        for(const d of definitions.slice(0,9))acceptedValue(store.bind(d));
        const first=definitions[0]!;
        const run=acceptedValue(store.createRun(acceptedValue(store.bind(first)),'first','typed'));
        const prior=acceptedValue(store.inspect(run.id));
        const old=acceptedValue(store.inspectLimits());
        const raw=new DatabaseSync(path,{readOnly:true});
        const rows=()=>raw.prepare('SELECT def_key,physical_name,pin_json FROM dh_definitions ORDER BY def_key').all();
        const before=rows();
        try {
          assert.equal(before.length,9);
          const lowered=acceptedValue(store.configureLimits(0,{maxStageSubjects:cap,maxRuns:8,maxMemoryRecords:8,maxOccurrencesPerRun:8,
            maxWaitsPerRun:8,maxOperationsPerRun:8,maxDepth:8}));
          known=store.identity;
          assert.deepEqual(acceptedValue(store.inspect(run.id)),prior);
          assert.equal(store.bind(definitions[9]!).kind,'rejected');
          assert.deepEqual(rows(),before);
          acceptedValue(store.close());
          assert.equal(DurableClientStore.open({...options,limits:old.limits},'open-known').kind,'rejected');
          for(const opts of [options,{...options,limits:lowered.limits}]){
            store=acceptedValue(DurableClientStore.open(opts,'open-known'));active.push(store);
            assert.deepEqual(acceptedValue(store.inspect(run.id)),prior);
            assert.deepEqual(acceptedValue(store.inspectLimits()),lowered);
            assert.equal(store.bind(first).kind,'accepted');
            assert.deepEqual(store.bind(definitions[9]!),{kind:'rejected',code:'BOUND_EXCEEDED'});
            assert.deepEqual(rows(),before);
            acceptedValue(store.close());
          }
          store=acceptedValue(DurableClientStore.open(options,'open-known'));active.push(store);
          const raised=acceptedValue(store.configureLimits(1,{maxStageSubjects:10}));
          known=store.identity;
          assert.equal(raised.revision,2);
          acceptedValue(store.bind(definitions[9]!));
          assert.equal(rows().length,10);
          assert.deepEqual(acceptedValue(store.inspect(run.id)),prior);
        } finally {raw.close();store.close();}
      }
    }
  } finally {for(const store of active)store.close();rmSync(dir,{recursive:true,force:true});}
});

test('R73: structural validation still rejects rogue schema, invalid keys and insufficient structural accounting',()=>{
  const db=new SQLiteDatabaseElement(':memory:');
  try {
    db.transaction(tx=>{
      installDurableSchema(tx);
      const key='a'.repeat(64),table=installDurableDefinition(tx,key);
      tx.run('INSERT INTO dh_definitions VALUES(?,?,?,?,?,?,?,?,?,?)',[key,key,'fixture','digest','one','1',1,'manifest',table,'{}']);
      assert.equal(verifyDurableSchema(tx,1),true);
      assert.equal(verifyDurableSchema(tx,0),false);
      tx.run("UPDATE dh_definitions SET def_key='' WHERE def_key=?",[key]);
      assert.equal(verifyDurableSchema(tx,1),false);
      tx.run("UPDATE dh_definitions SET def_key=? WHERE def_key='' ",[key]);
      tx.run('CREATE VIEW rogue AS SELECT 1',[]);
      assert.equal(verifyDurableSchema(tx,1),false);
      tx.run('DROP VIEW rogue',[]);
      assert.throws(()=>verifyDurableSchema(tx,1,()=>{throw Error('elapsed');}),/elapsed/);
      assert.equal(verifyDurableSchema(tx,1),true);
    });
  } finally {db.close();}
});
