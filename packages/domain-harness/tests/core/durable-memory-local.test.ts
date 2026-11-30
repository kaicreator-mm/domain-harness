import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { DurableClientStore } from '../../src/durable-store.js';
import { DurableRebindManifest, definitionManifestDigest } from '../../src/durable-codec.js';
import { defaultDurableStoreLimits } from '../../src/durable-contract.js';
import type { DurableReply, DurableValueCodec, DurableWorkflowDefinition, KnownStoreIdentity,
  MemoryCandidate, MemoryField, StoreOptions, TrustedHostPolicy } from '../../src/durable-contract.js';

const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
const inspection:DurableValueCodec<Date>={id:'inspection',version:1,encode:v=>v.toISOString(),
  decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};

function definition<T>(id:string,codec:DurableValueCodec<T>,manifest:DurableRebindManifest,onConfirm:()=>void):DurableWorkflowDefinition<T,{plan:T},T,T,'finish'> {
  const field:MemoryField<T>={codec,scopes:['workflow'],maxEntries:2,retentionMs:1000,confirm:c=>{
    onConfirm();
    const source=c.provenance[0];
    return source?.sourceId===id+'-authority'&&c.origin==='authority'?
      {kind:'accepted',value:{value:c.value,confirmation:{status:'observed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};
  }};
  const d:DurableWorkflowDefinition<T,{plan:T},T,T,'finish'>={
    pin:{definitionId:id,version:'1',packageId:'memory-test',packageDigest:'a'.repeat(64),schemaVersion:1,
      codecId:codec.id,codecVersion:codec.version,codecManifestDigest:'0'.repeat(64)},
    input:codec,state:codec,output:codec,memory:{plan:field},manifest,limits:{maxCalls:10,maxSteps:15,maxDepth:4},
    control:()=>({limits:{maxWork:1000000,maxActiveMs:1000,maxWallMs:5000,maxSettlementMs:100,maxNoProgress:5,maxEvents:100,maxActiveScopes:4},
      knowledge:{maxItems:10,equal:Object.is,current:()=>({epoch:0,context:{scope:id,revisions:new Map()}})},current:()=>true}),
    completion:{goal:id,requiredKnowledge:[],terminalReads:0,validate:()=>({status:'COMPLETE',value:undefined})},
    initialize:v=>({next:'finish',state:v}),
    continuations:{finish:async(_ctx,v)=>({kind:'complete',outcome:{status:'COMPLETE',value:v}})},
  };
  return {...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
}
function candidate<T>(domain:string,runId:string,value:T):MemoryCandidate<T> {
  return {value,origin:'authority',sources:[],provenance:[{sourceId:domain+'-authority',revision:'v1',scope:{kind:'workflow',id:runId}}]};
}

test('T02a: real two-domain local typed Memory, one authoritative blob, indexed locator, restart and isolation',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-local-memory-'));
  const path=join(dir,'client.sqlite');
  const manifest=DurableRebindManifest.declare(()=>{});
  let known:KnownStoreIdentity|undefined,now=1000,permitted=true,denyAfterConfirm=false,rollbackClock=false;
  const catalog=definition('catalog',quantity,manifest,()=>{if(denyAfterConfirm)permitted=false;if(rollbackClock)now=900;});
  const maintenance=definition('maintenance',inspection,manifest,()=>{});
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'||r.action==='memory-write'?
      permitted&&r.scope.kind==='workflow'&&r.scope.id===r.runId?{kind:'accepted',value:undefined}:{kind:'rejected',code:'SCOPE_DENIED'}:
      {kind:'accepted',value:undefined},
    currentOwner:()=>({id:'local-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'app',storeId:'memory',declarations:manifest,policy};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const a=take(store.bind(catalog)),b=take(store.bind(maintenance));
    const one=take(store.createRun(a,'order-1',12n)),two=take(store.createRun(a,'order-2',8n));
    const three=take(store.createRun(b,'inspection-1',new Date('2027-01-01T00:00:00Z')));
    const raw=new DatabaseSync(path);
    try {
      const before=raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      const meta=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      denyAfterConfirm=true;
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,19n)).kind,'rejected');
      denyAfterConfirm=false;permitted=true;
      assert.deepEqual(raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id),before);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),meta);
      rollbackClock=true;
      assert.deepEqual(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,19n)),{kind:'unknown',code:'CLOCK_UNPROVEN'});
      rollbackClock=false;now=1000;
      assert.deepEqual(raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id),before);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),meta);
      let getterInvoked=false;
      const malformed=Object.defineProperty(candidate('catalog',one.id,19n),'value',{enumerable:true,get:()=>{getterInvoked=true;return 19n;}});
      assert.equal(store.captureLocalMemory(a,one.id,'plan',malformed).kind,'rejected');
      assert.equal(getterInvoked,false);
      const c=take(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,19n)));
      const v=new Date('2027-01-08T00:00:00Z');
      const m=take(store.captureLocalMemory(b,three.id,'plan',candidate('maintenance',three.id,v)));
      assert.equal(take(store.readLocalMemory(a,one.id,'plan',c)),19n);
      assert.deepEqual(take(store.readLocalMemory(b,three.id,'plan',m)),v);
      assert.equal(store.readLocalMemory(a,two.id,'plan',c).kind,'rejected');
      assert.equal(store.readLocalMemory(a,one.id,'plan',m).kind,'rejected');
      assert.equal(store.readLocalMemory(a,one.id,'plan',{...c,codecVersion:2}).kind,'rejected');
      assert.equal(store.readLocalMemory(a,one.id,'plan',{...c,revision:1}).kind,'rejected');
      assert.equal(store.captureLocalMemory(a,one.id,'plan',{...candidate('catalog',one.id,20n),origin:'inferred'}).kind,'rejected');
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',two.id,20n)).kind,'rejected');
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('wrong',one.id,20n)).kind,'rejected');
      permitted=false;assert.equal(store.readLocalMemory(a,one.id,'plan',c).kind,'rejected');permitted=true;
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_memory').get()?.n,0);
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_memory_locator').get()?.n,2);
      // Independently measure the new locator and local-memory payload columns.
      const locatorCols=['locator_key','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','kind','local_run_id','local_run_scope','local_def_key','local_record_id','shared_id','revision','validity_generation','status'];
      const expression=locatorCols.map(col=>'coalesce(length(CAST('+col+' AS BLOB)),0)').join('+');
      const locatorBytes=Number(raw.prepare('SELECT sum('+expression+') AS n FROM dh_memory_locator').get()?.n);
      const localBytes=[a.key,b.key].reduce((sum,key)=>sum+Number(raw.prepare('SELECT sum(length(local_memory)-2) AS n FROM dh_wf_'+key).get()?.n),0);
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-Number(meta?.logical_payload_bytes),locatorBytes+localBytes);

      const after=raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      assert.deepEqual(after?.checkpoint,before?.checkpoint);
      assert.equal(after?.memory_revision,1);
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,5);
      assert.equal(Buffer.from(raw.prepare('SELECT local_memory FROM dh_wf_'+a.key+' WHERE run_id=?').get(two.id)?.local_memory as Uint8Array).toString(),'{}');
      // Locator insert fault occurs after blob CAS; both must rollback.
      raw.exec("CREATE TRIGGER memory_fault BEFORE INSERT ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      const accounted=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,20n)).kind,'rejected');
      assert.deepEqual(raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id),after);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),accounted);
      raw.exec('DROP TRIGGER memory_fault');
      take(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,20n)));
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,21n)).kind,'rejected');
      take(store.close());
      store=take(DurableClientStore.open(options,'open-known'));
      const aa=take(store.bind(catalog)),bb=take(store.bind(maintenance));
      assert.equal(take(store.readLocalMemory(aa,one.id,'plan',c)),19n);
      assert.deepEqual(take(store.readLocalMemory(bb,three.id,'plan',m)),v);
      now=2000;
      assert.equal(store.readLocalMemory(aa,one.id,'plan',c).kind,'rejected');
      assert.equal(store.readLocalMemory(bb,three.id,'plan',m).kind,'rejected');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
