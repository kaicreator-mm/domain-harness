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
  MemoryCandidate, MemoryField, MemoryDomain, MemoryMetadata, StoreOptions, TrustedHostPolicy } from '../../src/durable-contract.js';

const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
let quantityDecodes=0;
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>{quantityDecodes++;return typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'};}};
const inspection:DurableValueCodec<Date>={id:'inspection',version:1,encode:v=>v.toISOString(),
  decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};

function definition<T>(id:string,codec:DurableValueCodec<T>,manifest:DurableRebindManifest,onConfirm:()=>void):Omit<DurableWorkflowDefinition<T,{plan:T},T,T,'finish'>,'operationRecovery'> {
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
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,19n)).kind,'rejected');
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
      const scope={kind:'workflow' as const,id:one.id};
      const plan=raw.prepare("EXPLAIN QUERY PLAN SELECT CASE WHEN length(CAST(locator_key AS BLOB))=64 THEN locator_key ELSE NULL END AS locator_key FROM dh_memory_locator WHERE domain_id=? AND domain_pin=? AND scope_kind='workflow' AND scope_id=? AND field_key=? AND codec_id=? AND codec_version=? AND locator_key>? ORDER BY dh_memory_locator.locator_key LIMIT 1").all(
        c.domainId,c.domainPin,one.id,'plan',c.codecId,c.codecVersion,'');
      assert.ok(plan.some(row=>String(row.detail).includes('dh_memory_locator_scope')));
      assert.ok(plan.every(row=>!String(row.detail).includes('TEMP B-TREE')));
      const firstPage=take(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1}));
      assert.equal(firstPage.records[0]?.value,19n);
      assert.equal(firstPage.examined,1);assert.ok(firstPage.nextCursor);
      assert.equal(store.queryLocalMemory(a,two.id,'plan',{scope:{kind:'workflow',id:two.id},limit:1,maxExamined:1,cursor:firstPage.nextCursor!}).kind,'rejected');
      assert.equal(store.queryLocalMemoryMetadata(a,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:firstPage.nextCursor!}).kind,'rejected');
      const second=take(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,20n)));
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:firstPage.nextCursor!}).kind,'rejected');
      const page=take(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1}));
      assert.equal(page.examined,1);assert.ok(page.nextCursor);
      const next=take(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:page.nextCursor!}));
      assert.equal(next.examined,1);assert.ok(next.nextCursor);
      assert.deepEqual(new Set([page.records[0]?.value,next.records[0]?.value]),new Set([19n,20n]));
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:page.nextCursor!}).kind,'rejected');
      const end=take(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:next.nextCursor!}));
      assert.equal(end.complete,true);assert.equal(end.examined,0);
      const beforeDecode=quantityDecodes;
      const metaView=take(store.metadataLocalMemory(a,one.id,'plan',second));
      assert.equal(metaView.ref.id,second.id);assert.equal(metaView.status,'observed');
      assert.equal(Object.hasOwn(metaView,'value'),false);
      assert.equal(Object.hasOwn(metaView,'valueJson'),false);
      const metaPage=take(store.queryLocalMemoryMetadata(a,one.id,'plan',{scope,limit:5,maxExamined:5}));
      assert.equal(metaPage.records.length,2);assert.equal(metaPage.examined,2);assert.equal(metaPage.complete,true);
      assert.ok(metaPage.records.every(r=>!Object.hasOwn(r,'value')&&!Object.hasOwn(r,'valueJson')));
      assert.equal(quantityDecodes,beforeDecode);
      const locator=raw.prepare('SELECT locator_key FROM dh_memory_locator WHERE local_record_id=?').get(second.id)?.locator_key;
      assert.equal(typeof locator,'string');
      raw.prepare("UPDATE dh_memory_locator SET locator_key='' WHERE local_record_id=?").run(second.id);
      assert.deepEqual(store.queryLocalMemory(a,one.id,'plan',{scope,limit:5,maxExamined:5}),{kind:'rejected',code:'STORE_CORRUPT'});
      raw.prepare("UPDATE dh_memory_locator SET locator_key=? WHERE local_record_id=?").run(locator,second.id);
      assert.equal(take(store.queryLocalMemory(a,one.id,'plan',{scope,limit:5,maxExamined:5})).records.length,2);
      const maintenancePage=take(store.queryLocalMemory(b,three.id,'plan',{scope:{kind:'workflow',id:three.id},limit:2,maxExamined:2}));
      assert.deepEqual(maintenancePage.records[0]?.value,v);
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:2,maxExamined:1}).kind,'rejected');
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:101,maxExamined:101}).kind,'rejected');
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1001}).kind,'rejected');
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1,fieldKey:'foreign'} as never).kind,'rejected');
      permitted=false;
      assert.equal(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1}).kind,'rejected');
      assert.equal(store.metadataLocalMemory(a,one.id,'plan',c).kind,'rejected');
      permitted=true;
      const stalePage=take(store.queryLocalMemory(a,one.id,'plan',{scope,limit:1,maxExamined:1}));
      assert.equal(store.captureLocalMemory(a,one.id,'plan',candidate('catalog',one.id,21n)).kind,'rejected');
      take(store.close());
      store=take(DurableClientStore.open(options,'open-known'));
      const aa=take(store.bind(catalog)),bb=take(store.bind(maintenance));
      assert.equal(take(store.readLocalMemory(aa,one.id,'plan',c)),19n);
      assert.deepEqual(take(store.readLocalMemory(bb,three.id,'plan',m)),v);
      assert.equal(store.queryLocalMemory(aa,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:stalePage.nextCursor!}).kind,'rejected');
      // Lowering the growth quota must not hide an already admitted local record.
      take(store.configureLimits(0,{maxMemoryRecords:1}));known=store.identity;
      assert.equal(store.readLocalMemory(aa,one.id,'plan',c).kind,'rejected');
      const reduced=take(store.bind(catalog));
      assert.equal(take(store.queryLocalMemory(reduced,one.id,'plan',{scope,limit:5,maxExamined:5})).records.length,2);
      assert.equal(take(store.readLocalMemory(reduced,one.id,'plan',c)),19n);
      assert.equal(store.captureLocalMemory(reduced,two.id,'plan',candidate('catalog',two.id,10n)).kind,'rejected');
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      const currentA=take(store.bind(catalog)),currentB=take(store.bind(maintenance));
      assert.equal(take(store.readLocalMemory(currentA,one.id,'plan',c)),19n);
      const currentPage=take(store.queryLocalMemory(currentA,one.id,'plan',{scope,limit:1,maxExamined:1}));
      const correction:MemoryCandidate<bigint>={...candidate('catalog',one.id,27n),
        provenance:[{sourceId:'catalog-authority',revision:'v2',scope}]};
      const priorRow=raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      const priorMeta=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      assert.equal(store.correctLocalMemory(currentA,one.id,'plan',c,candidate('catalog',one.id,27n)).kind,'rejected');
      assert.equal(store.correctLocalMemory(currentA,two.id,'plan',c,correction).kind,'rejected');
      raw.exec("CREATE TRIGGER correction_fault BEFORE UPDATE ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.correctLocalMemory(currentA,one.id,'plan',c,correction).kind,'rejected');
      raw.exec('DROP TRIGGER correction_fault');
      assert.deepEqual(raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id),priorRow);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),priorMeta);
      const revised=take(store.correctLocalMemory(currentA,one.id,'plan',c,correction));
      assert.equal(revised.id,c.id);assert.equal(revised.revision,c.revision+1);
      assert.deepEqual(store.correctLocalMemory(currentA,one.id,'plan',revised,candidate('catalog',one.id,19n)),{kind:'rejected',code:'REVISION_CONFLICT'});
      assert.equal(take(store.readLocalMemory(currentA,one.id,'plan',revised)),27n);
      assert.equal(store.readLocalMemory(currentA,one.id,'plan',c).kind,'rejected');
      assert.equal(store.correctLocalMemory(currentA,one.id,'plan',c,correction).kind,'rejected');
      assert.equal(store.queryLocalMemory(currentA,one.id,'plan',{scope,limit:1,maxExamined:1,cursor:currentPage.nextCursor!}).kind,'rejected');
      const revisedRow=raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      assert.deepEqual(revisedRow?.checkpoint,priorRow?.checkpoint);
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,priorMeta?.subject_count);
      const dateScope={kind:'workflow' as const,id:three.id};
      const newDate=new Date('2027-02-01T00:00:00Z');
      const revisedDate=take(store.correctLocalMemory(currentB,three.id,'plan',m,{...candidate('maintenance',three.id,newDate),
        provenance:[{sourceId:'maintenance-authority',revision:'v2',scope:dateScope}]}));
      assert.deepEqual(take(store.readLocalMemory(currentB,three.id,'plan',revisedDate)),newDate);
      assert.equal(store.readLocalMemory(currentB,three.id,'plan',m).kind,'rejected');
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      const finalA=take(store.bind(catalog)),finalB=take(store.bind(maintenance));
      assert.equal(take(store.readLocalMemory(finalA,one.id,'plan',revised)),27n);
      denyAfterConfirm=true;
      assert.equal(store.readLocalMemory(finalA,one.id,'plan',revised).kind,'rejected');
      denyAfterConfirm=false;permitted=true;
      assert.equal(take(store.readLocalMemory(finalA,one.id,'plan',revised)),27n);
      assert.deepEqual(take(store.readLocalMemory(finalB,three.id,'plan',revisedDate)),newDate);
      now=2000;
      const expired=take(store.queryLocalMemory(finalA,one.id,'plan',{scope,limit:1,maxExamined:1}));
      assert.equal(expired.records.length,0);assert.equal(expired.examined,1);assert.ok(expired.nextCursor);
      assert.equal(store.metadataLocalMemory(finalA,one.id,'plan',revised).kind,'rejected');
      assert.equal(store.readLocalMemory(finalA,one.id,'plan',revised).kind,'rejected');
      assert.equal(store.readLocalMemory(finalB,three.id,'plan',revisedDate).kind,'rejected');
      const beforeRevoke=raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      const beforeRevokeMeta=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      permitted=false;
      assert.equal(store.revokeLocalMemory(finalA,one.id,'plan',revised).kind,'rejected');
      permitted=true;
      raw.exec("CREATE TRIGGER revoke_fault BEFORE UPDATE ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.revokeLocalMemory(finalA,one.id,'plan',revised).kind,'rejected');
      raw.exec('DROP TRIGGER revoke_fault');
      assert.deepEqual(raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id),beforeRevoke);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),beforeRevokeMeta);
      take(store.revokeLocalMemory(finalA,one.id,'plan',revised));
      const tomb={...revised,revision:revised.revision+1};
      const view=take(store.metadataLocalMemory(finalA,one.id,'plan',tomb));
      assert.equal(view.status,'revoked');
      assert.deepEqual(view.provenance,[]);assert.deepEqual(view.confirmations,[]);
      assert.equal(store.readLocalMemory(finalA,one.id,'plan',tomb).kind,'rejected');
      assert.equal(store.metadataLocalMemory(finalA,one.id,'plan',revised).kind,'rejected');
      assert.equal(store.correctLocalMemory(finalA,one.id,'plan',tomb,correction).kind,'rejected');
      const revokedPage=take(store.queryLocalMemoryMetadata(finalA,one.id,'plan',{scope,limit:5,maxExamined:5}));
      assert.deepEqual(revokedPage.records,[view]);
      const afterRevoke=raw.prepare('SELECT checkpoint,local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(one.id);
      assert.deepEqual(afterRevoke?.checkpoint,beforeRevoke?.checkpoint);
      const payload=JSON.parse(Buffer.from(afterRevoke?.local_memory as Uint8Array).toString()) as Record<string,unknown>;
      const revokedKey=raw.prepare('SELECT locator_key FROM dh_memory_locator WHERE local_record_id=?').get(revised.id)?.locator_key;
      assert.equal(typeof revokedKey,'string');
      const tombData=payload[String(revokedKey)] as {retired:string[]};
      assert.deepEqual(payload[String(revokedKey)],{ref:tomb,status:'revoked',retentionUntil:view.retentionUntil,retired:tombData.retired});
      assert.equal(tombData.retired.length,2);assert.ok(tombData.retired.every(v=>/^[0-9a-f]{64}$/.test(v)));
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,beforeRevokeMeta?.subject_count);
      const afterRevokeMeta=raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get();
      const expectedDelta=(afterRevoke?.local_memory as Uint8Array).byteLength-(beforeRevoke?.local_memory as Uint8Array).byteLength;
      assert.equal(Number(afterRevokeMeta?.logical_payload_bytes)-Number(beforeRevokeMeta?.logical_payload_bytes),expectedDelta);
      take(store.removeLocalMemory(finalB,three.id,'plan',revisedDate));
      const dateTomb={...revisedDate,revision:revisedDate.revision+1};
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      const lastA=take(store.bind(catalog)),lastB=take(store.bind(maintenance));
      assert.equal(take(store.metadataLocalMemory(lastA,one.id,'plan',tomb)).status,'revoked');
      assert.equal(take(store.metadataLocalMemory(lastB,three.id,'plan',dateTomb)).status,'revoked');
      assert.equal(store.readLocalMemory(lastA,one.id,'plan',tomb).kind,'rejected');
      take(store.removeLocalMemory(lastA,one.id,'plan',tomb));
      now=1000;
      assert.deepEqual(store.readLocalMemory(lastA,one.id,'plan',revised),{kind:'unknown',code:'CLOCK_UNPROVEN'});
      assert.deepEqual(store.readLocalMemory(lastA,one.id,'plan',tomb),{kind:'unknown',code:'CLOCK_UNPROVEN'});

    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T02b: same shared reference across two actual admitted workflow roots with current permissions',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-workflow-handoff-'));
  const path=join(dir,'client.sqlite');
  const user={kind:'user' as const,id:'buyer'};
  const shared:MemoryDomain<{plan:bigint}>={id:'shared-catalog',pin:'v1',fields:{plan:{
    codec:quantity,scopes:['user'],maxEntries:2,retentionMs:1000,
    confirm:c=>c.origin==='user'&&c.provenance[0]?.sourceId==='buyer-confirmed'?
      {kind:'accepted',value:{value:c.value,confirmation:{status:'confirmed',source:c.provenance[0]}}}:
      {kind:'rejected',code:'SCOPE_DENIED'},
  }}};
  const manifest=DurableRebindManifest.declare(r=>r.memory(shared));
  const first=definition('request',quantity,manifest,()=>{}),second=definition('reservation',quantity,manifest,()=>{});
  const noMemory=definition('unrelated',quantity,DurableRebindManifest.declare(()=>{}),()=>{});
  let known:KnownStoreIdentity|undefined,deniedRun:string|undefined,sourceAllowed=true,now=1000;
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'&&((r.scope.kind==='user'&&!sourceAllowed)||
      (r.scope.kind==='workflow'&&r.runId===deniedRun))?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'handoff-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'app',storeId:'handoff',declarations:manifest,policy};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const a=take(store.bind(first)),b=take(store.bind(second));
    const one=take(store.createRun(a,'request-1',12n)),two=take(store.createRun(b,'reservation-1',12n));
    const unrelated=take(store.createRun(take(store.bind(noMemory)),'unrelated-1',12n));
    const ref=take(store.captureSharedMemory(shared,'plan',user,{value:12n,origin:'user',sources:[],
      provenance:[{sourceId:'buyer-confirmed',revision:'v1',scope:user}]}));
    const raw=new DatabaseSync(path);
    try {
      const before=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      assert.equal(store.handoffSharedMemory(shared,'plan',ref,{kind:'workflow',id:unrelated.id}).kind,'rejected');
      const sourceRef=take(store.handoffSharedMemory(shared,'plan',ref,{kind:'workflow',id:one.id}));
      const targetRef=take(store.handoffSharedMemory(shared,'plan',sourceRef,{kind:'workflow',id:two.id}));
      assert.deepEqual(targetRef,ref);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      assert.equal(store.handoffSharedMemory(shared,'plan',ref,{kind:'workflow',id:two.id}).kind,'rejected');
      take(store.bind(second));
      assert.deepEqual(take(store.handoffSharedMemory(shared,'plan',ref,{kind:'workflow',id:two.id})),ref);
      assert.equal(take(store.readSharedMemory(shared,'plan',targetRef)),12n);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),before);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_memory').get()?.n,1);
      deniedRun=two.id;
      assert.equal(store.handoffSharedMemory(shared,'plan',sourceRef,{kind:'workflow',id:two.id}).kind,'rejected');
      deniedRun=undefined;sourceAllowed=false;
      assert.equal(store.handoffSharedMemory(shared,'plan',sourceRef,{kind:'workflow',id:two.id}).kind,'rejected');
      assert.equal(store.readSharedMemory(shared,'plan',targetRef).kind,'rejected');
      sourceAllowed=true;
      const expiryControl=take(store.captureSharedMemory(shared,'plan',user,{value:13n,origin:'user',sources:[],
        provenance:[{sourceId:'buyer-confirmed',revision:'v2',scope:user}]}));
      take(store.revokeSharedMemory(shared,'plan',ref));
      assert.equal(store.handoffSharedMemory(shared,'plan',ref,{kind:'workflow',id:two.id}).kind,'rejected');
      assert.equal(store.readSharedMemory(shared,'plan',ref).kind,'rejected');
      assert.equal(take(store.readSharedMemory(shared,'plan',expiryControl)),13n);
      now=2000;
      assert.equal(store.handoffSharedMemory(shared,'plan',expiryControl,{kind:'workflow',id:two.id}).kind,'rejected');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T02c: actual mixed dependency graph, exact cross-location invalidation and conservative fallback',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-local-derived-')),path=join(dir,'client.sqlite');
  const scope={kind:'user' as const,id:'customer'};
  let known:KnownStoreIdentity|undefined,now=1000,sharedRead=true,localRead=true,allowCross=true,sourceCurrent=true;
  const shared:MemoryDomain<{due:Date}>={id:'repair',pin:'v1',fields:{due:{codec:inspection,scopes:['user'],maxEntries:8,retentionMs:1000,
    confirm:c=>sourceCurrent&&c.origin==='user'&&c.provenance[0]?.sourceId==='repair-confirmed'?
      {kind:'accepted',value:{value:c.value,confirmation:{status:'confirmed',source:c.provenance[0]}}}:{kind:'rejected',code:'SCOPE_DENIED'}}}};
  const manifest=DurableRebindManifest.declare(r=>r.memory(shared));
  const base=definition('catalog',quantity,manifest,()=>{});
  const mixed:MemoryField<bigint>={...base.memory.plan,maxEntries:12,confirm:c=>{
    if(c.origin==='authority') return base.memory.plan.confirm(c);
    if(c.origin!=='derived'||!c.provenance[0]||c.sources.some(r=>r.location.kind==='shared')&&!allowCross) return {kind:'rejected',code:'SCOPE_DENIED'};
    return {kind:'accepted',value:{value:c.value,confirmation:{status:'derived',source:c.provenance[0]}}};
  }};
  const rawDef={...base,memory:{plan:mixed}};
  const def={...rawDef,pin:{...rawDef.pin,codecManifestDigest:take(definitionManifestDigest(rawDef,defaultDurableStoreLimits()))}};
  const otherBase=definition('other',quantity,DurableRebindManifest.declare(()=>{}),()=>{});
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'&&(r.scope.kind==='user'&&!sharedRead||r.scope.kind==='workflow'&&!localRead)?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'mixed-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'app',storeId:'mixed',declarations:manifest,policy};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let bound=take(store.bind(def));
    const unrelated=take(store.bind(otherBase));
    const one=take(store.createRun(bound,'order',4n)),two=take(store.createRun(bound,'other-order',3n)),three=take(store.createRun(unrelated,'unrelated',5n));
    const direct=candidate('catalog',one.id,4n),local=take(store.captureLocalMemory(bound,one.id,'plan',direct));
    const date=new Date('2027-01-01T00:00:00Z');
    const sourceCandidate:MemoryCandidate<Date>={value:date,origin:'user',sources:[],provenance:[{sourceId:'repair-confirmed',revision:'v1',scope,validUntil:1600}]};
    const due=take(store.captureSharedMemory(shared,'due',scope,sourceCandidate));
    const localDerived:MemoryCandidate<bigint>={...direct,value:8n,origin:'derived',sources:[local]};
    const combined:MemoryCandidate<bigint>={...direct,value:12n,origin:'derived',sources:[local,due],provenance:[...direct.provenance,...sourceCandidate.provenance]};
    assert.equal(store.captureLocalMemory(bound,two.id,'plan',combined).kind,'rejected');
    assert.equal(store.captureLocalMemory(unrelated,three.id,'plan',{...combined,sources:[due],provenance:sourceCandidate.provenance}).kind,'rejected');
    allowCross=false;assert.equal(store.captureLocalMemory(bound,one.id,'plan',combined).kind,'rejected');allowCross=true;
    sharedRead=false;assert.equal(store.captureLocalMemory(bound,one.id,'plan',combined).kind,'rejected');sharedRead=true;
    localRead=false;assert.equal(store.captureLocalMemory(bound,one.id,'plan',localDerived).kind,'rejected');localRead=true;
    assert.equal(store.captureLocalMemory(bound,one.id,'plan',{...combined,provenance:direct.provenance}).kind,'rejected');
    const raw=new DatabaseSync(path);
    try {
      const baseRows=raw.prepare('SELECT * FROM dh_wf_'+bound.key+' ORDER BY run_id').all();
      const baseMeta=raw.prepare('SELECT * FROM dh_meta').get();
      const dueLocator=String(raw.prepare('SELECT locator_key FROM dh_memory_locator WHERE shared_id=?').get(due.id)?.locator_key);
      raw.exec("CREATE TRIGGER second_edge_fault BEFORE INSERT ON dh_memory_dependency WHEN NEW.source_key='"+dueLocator+"' BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.captureLocalMemory(bound,one.id,'plan',combined).kind,'rejected');
      raw.exec('DROP TRIGGER second_edge_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_wf_'+bound.key+' ORDER BY run_id').all(),baseRows);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),baseMeta);
      const left=take(store.captureLocalMemory(bound,one.id,'plan',localDerived));
      const right=take(store.captureLocalMemory(bound,one.id,'plan',combined));
      const joinRef=take(store.captureLocalMemory(bound,one.id,'plan',{...combined,value:20n,sources:[left,right]}));
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',joinRef)),20n);
      assert.equal(take(store.metadataLocalMemory(bound,one.id,'plan',joinRef)).validUntil,1600);
      const page=take(store.queryLocalMemory(bound,one.id,'plan',{scope:{kind:'workflow',id:one.id},limit:8,maxExamined:8}));
      assert.deepEqual(page.records.find(r=>r.ref.id===joinRef.id)?.sources,[left,right]);
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_memory').get()?.n,1);
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_memory_dependency').get()?.n,5);
      sourceCurrent=false;assert.equal(store.readLocalMemory(bound,one.id,'plan',joinRef).kind,'rejected');
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',left)),8n);sourceCurrent=true;
      sharedRead=false;assert.equal(store.readLocalMemory(bound,one.id,'plan',right).kind,'rejected');
      assert.equal(store.metadataLocalMemory(bound,one.id,'plan',right).kind,'rejected');sharedRead=true;
      // 第二个真实 Run 也引用共享来源；撤销应合并每个 Run 的实际 blob 写入。
      const otherLocal=take(store.captureLocalMemory(bound,two.id,'plan',candidate('catalog',two.id,3n)));
      const otherDerived=take(store.captureLocalMemory(bound,two.id,'plan',{value:9n,origin:'derived',sources:[due],provenance:sourceCandidate.provenance}));
      const otherIndependent=take(store.captureLocalMemory(bound,two.id,'plan',{...candidate('catalog',two.id,6n),origin:'derived',sources:[otherLocal]}));
      const before=raw.prepare('SELECT * FROM dh_meta').get();
      const localBefore=raw.prepare('SELECT * FROM dh_wf_'+bound.key+' ORDER BY run_id').all();
      const measure=(table:string,cols:string[])=>Number(raw.prepare('SELECT sum('+cols.map(col=>'coalesce(length(CAST('+col+' AS BLOB)),0)').join('+')+') AS n FROM '+table).get()?.n);
      const measured=()=>measure('dh_wf_'+bound.key,['local_memory','memory_revision'])+
        measure('dh_memory',['memory_id','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','revision','status','value','source_json','valid_until','retention_until'])+
        measure('dh_memory_locator',['locator_key','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','kind','local_run_id','local_run_scope','local_def_key','local_record_id','shared_id','revision','validity_generation','status'])+
        measure('dh_memory_dependency',['dependent_key','source_key','source_revision','source_generation']);
      const beforeBytes=measured();
      raw.exec("CREATE TRIGGER source_fault BEFORE UPDATE ON dh_memory BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.revokeSharedMemory(shared,'due',due).kind,'rejected');raw.exec('DROP TRIGGER source_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),before);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_wf_'+bound.key+' ORDER BY run_id').all(),localBefore);
      take(store.revokeSharedMemory(shared,'due',due));
      const after=raw.prepare('SELECT * FROM dh_meta').get();
      assert.equal(Number(after?.memory_validity_generation)-Number(before?.memory_validity_generation),1);
      assert.equal(Number(after?.logical_payload_bytes)-Number(before?.logical_payload_bytes),measured()-beforeBytes);
      for(const [run,ref] of [[one.id,right],[one.id,joinRef],[two.id,otherDerived]] as const){
        assert.equal(store.readLocalMemory(bound,run,'plan',ref).kind,'rejected');
        const view:MemoryMetadata=take(store.metadataLocalMemory(bound,run,'plan',{...ref,revision:ref.revision+1}));
        assert.equal(view.status,'invalidated');assert.deepEqual(view.provenance,[]);
        const locatorRow=raw.prepare('SELECT revision,status FROM dh_memory_locator WHERE local_record_id=?').get(ref.id);
        assert.equal(locatorRow?.revision,ref.revision+1);assert.equal(locatorRow?.status,'invalidated');
      }
      for(const old of localBefore){
        const changed=raw.prepare('SELECT checkpoint,memory_revision FROM dh_wf_'+bound.key+' WHERE run_id=?').get(old.run_id);
        assert.deepEqual(changed?.checkpoint,old.checkpoint);
        assert.equal(changed?.memory_revision,Number(old.memory_revision)+1);
      }
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',local)),4n);
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',left)),8n);
      assert.equal(take(store.readLocalMemory(bound,two.id,'plan',otherIndependent)),6n);
      const rebuilt=take(store.captureLocalMemory(bound,one.id,'plan',localDerived));
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',rebuilt)),8n);
      take(store.removeLocalMemory(bound,one.id,'plan',{...right,revision:right.revision+1}));
      assert.equal(take(store.metadataLocalMemory(bound,one.id,'plan',{...right,revision:right.revision+1})).status,'invalidated');
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
      assert.equal(store.readLocalMemory(bound,one.id,'plan',joinRef).kind,'rejected');
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',rebuilt)),8n);
      const prior=raw.prepare('SELECT * FROM dh_meta').get(),priorBytes=measured();
      const corrected=take(store.correctLocalMemory(bound,one.id,'plan',local,{...direct,value:5n,provenance:[{...direct.provenance[0]!,revision:'v2'}]}));
      assert.equal(store.readLocalMemory(bound,one.id,'plan',rebuilt).kind,'rejected');
      assert.equal(take(store.metadataLocalMemory(bound,one.id,'plan',{...rebuilt,revision:rebuilt.revision+1})).status,'invalidated');
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',corrected)),5n);
      assert.equal(take(store.readLocalMemory(bound,two.id,'plan',otherIndependent)),6n);
      const afterCorrection=raw.prepare('SELECT * FROM dh_meta').get();
      assert.equal(Number(afterCorrection?.logical_payload_bytes)-Number(prior?.logical_payload_bytes),measured()-priorBytes);
      // 接收定义不在当前连接真实绑定时，仍允许撤销共享来源，但只宣告全局保守隔离。
      const freshDate=take(store.captureSharedMemory(shared,'due',scope,{...sourceCandidate,value:new Date('2027-01-02T00:00:00Z'),
        provenance:[{...sourceCandidate.provenance[0]!,revision:'v2'}]}));
      const mixedAgain=take(store.captureLocalMemory(bound,one.id,'plan',{value:10n,origin:'derived',sources:[freshDate],provenance:[{...sourceCandidate.provenance[0]!,revision:'v2'}]}));
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      const beforeFallback=raw.prepare('SELECT memory_validity_generation FROM dh_meta').get();
      take(store.revokeSharedMemory(shared,'due',freshDate));
      const afterFallback=raw.prepare('SELECT memory_validity_generation FROM dh_meta').get();
      assert.ok(Number(afterFallback?.memory_validity_generation)-Number(beforeFallback?.memory_validity_generation)>1);
      bound=take(store.bind(def));
      assert.equal(store.readLocalMemory(bound,one.id,'plan',mixedAgain).kind,'rejected');
      assert.equal(take(store.metadataLocalMemory(bound,one.id,'plan',mixedAgain)).status,'invalidated');
      assert.equal(take(store.metadataLocalMemory(bound,two.id,'plan',otherIndependent)).status,'invalidated');
      const fresh=take(store.captureLocalMemory(bound,one.id,'plan',{value:15n,origin:'derived',sources:[corrected],
        provenance:[{...direct.provenance[0]!,revision:'v2'}]}));
      take(store.removeLocalMemory(bound,one.id,'plan',mixedAgain));
      assert.equal(take(store.metadataLocalMemory(bound,one.id,'plan',{...mixedAgain,revision:mixedAgain.revision+1})).status,'revoked');
      assert.equal(take(store.readLocalMemory(bound,one.id,'plan',fresh)),15n);
      now=2000;assert.equal(store.readLocalMemory(bound,one.id,'plan',corrected).kind,'rejected');
    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T03b: real initial continuation reads live typed local Memory and atomically publishes native validated completion',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-live-continuation-'));
  const manifest=DurableRebindManifest.declare(()=>{});
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,value:T,mode:'success'|'validator'|'fault'|'dispatch'|'stale-output'):Promise<void>{
    const path=join(dir,id+'.sqlite');
    let known:KnownStoreIdentity|undefined,entered=0,validated=0,dispatch=true,readAllowed=true,liveError:unknown;
    let saved:import('../../src/durable-workflow.js').WorkflowMemoryElement<{plan:T}>|undefined;
    let ref:import('../../src/durable-contract.js').MemoryRef;
    const policy:TrustedHostPolicy={
      authorize:r=>(r.action==='dispatch'&&!dispatch||r.action==='read'&&!readAllowed)?{kind:'rejected',code:'SCOPE_DENIED'}:
        (r.action==='memory-read'||r.action==='memory-write')&&(r.scope.kind!=='workflow'||r.scope.id!==r.runId)?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
      currentOwner:()=>({id:'live-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
      trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'clock'}}),
      confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
      confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
      verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    };
    const base=definition(id,codec,manifest,()=>{});
    const d:typeof base={...base,completion:{...base.completion,validate:(output)=>{
      validated++;
      assert.deepEqual(output,value);
      if(mode==='validator') return {status:'REJECT',reason:{code:'FIXTURE_REJECT',message:'Not accepted'}};
      if(mode==='stale-output'&&output instanceof Date) output.setUTCDate(output.getUTCDate()+1);
      return {status:'COMPLETE',value:undefined};
    }},continuations:{finish:async(ctx,state)=>{
      entered++;
      try{
        assert.deepEqual(state,input);assert.equal(ctx.root.runId,ctx.run.id);assert.equal(ctx.run.phase,'RUNNING');
        saved=ctx.memory;
        assert.deepEqual(take(ctx.memory.read('plan',ref)).value,value);
        const page=take(ctx.memory.query('plan',{scope:{kind:'workflow',id:ctx.run.id},limit:1,maxExamined:2}));
        assert.equal(page.records.length,1);assert.deepEqual(page.records[0]?.value,value);
        assert.equal(ctx.memory.capture('plan',{kind:'workflow',id:ctx.run.id},candidate(id,ctx.run.id,value)).kind,'rejected');
        assert.equal(ctx.memory.read('plan',{...ref,scope:{kind:'workflow',id:'foreign'}}).kind,'rejected');
        return {kind:'complete',outcome:{status:'COMPLETE',value}};
      }catch(e){liveError=e;throw e;}
    }}};
    const def={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let bound=take(store.bind(def));const run=take(store.createRun(bound,'request',input));
      ref=take(store.captureLocalMemory(bound,run.id,'plan',candidate(id,run.id,value)));
      const claimed=take(store.claimRun(bound,run.id,0));
      const raw=new DatabaseSync(path);
      try{
        const snapshot=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(run.id),
          local:raw.prepare('SELECT * FROM dh_wf_'+bound.key+' WHERE run_id=?').get(run.id),
          occ:raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=?').get(run.id),
          res:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=?').all(run.id),meta:raw.prepare('SELECT * FROM dh_meta').get()});
        const before=snapshot();
        assert.equal(store.readLocalMemory(bound,run.id,'plan',ref).kind,'rejected');
        if(mode==='fault') raw.exec("CREATE TRIGGER publish_fault BEFORE UPDATE OF outcome_json ON dh_runs WHEN NEW.outcome_json IS NOT NULL BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        if(mode==='dispatch') dispatch=false;
        const result=await store.executeInitialContinuation(bound,run.id,claimed);
        if(liveError) throw liveError;
        const after=snapshot();
        assert.deepEqual(after.local?.local_memory,before.local?.local_memory);assert.equal(after.local?.memory_revision,before.local?.memory_revision);
        if(mode==='dispatch'){assert.equal(result.kind,'rejected');assert.equal(entered,0);assert.equal(validated,0);assert.deepEqual(after,before);return;}
        assert.equal(entered,1);assert.equal(validated,1);
        assert.equal(saved!.read('plan',ref).kind,'rejected');
        const calls=after.res.filter(r=>String(r.admission_id).startsWith('call:'));
        assert.equal(calls.length,1);
        const debit=JSON.parse(String(calls[0]?.charge_json)) as {calls:number;steps:number};
        assert.equal(debit.calls,5);assert.equal(debit.steps,5);
        if(mode==='success'){
          assert.equal(take(result).phase,'SUCCEEDED');
          assert.equal(after.run?.phase,'SUCCEEDED');assert.equal(after.run?.result_revision,after.run?.revision);
          const data=JSON.parse(String(after.run?.outcome_json)) as {status:string;outputJson:string;rootId:string;definitionKey:string};
          assert.equal(data.status,'COMPLETE');assert.equal(data.rootId,run.id);assert.equal(data.definitionKey,bound.key);
          assert.deepEqual(take(codec.decode(JSON.parse(data.outputJson))),value);
          assert.equal(after.occ?.status,'accepted');assert.equal(after.occ?.revision,1);
          assert.equal(after.res.find(x=>x.admission_id==='root:1')?.state,'settled');
        }else{
          assert.notEqual(result.kind,'accepted');assert.equal(after.run?.phase,'RUNNING');
          assert.equal(after.run?.outcome_json,null);assert.equal(after.run?.result_revision,null);
          assert.equal(after.occ?.status,'pending');assert.deepEqual(after.local?.checkpoint,before.local?.checkpoint);
          assert.equal(after.res.find(x=>x.admission_id==='root:1')?.state,mode==='fault'?'open':'settled');
        }
        const measure=(row:Record<string,unknown>|undefined)=>Object.values(row??{}).reduce<number>((n,v)=>n+(v===null||v===undefined?0:v instanceof Uint8Array?v.byteLength:Buffer.byteLength(String(v))),0);
        const total=(v:ReturnType<typeof snapshot>)=>measure(v.run)+measure(v.local)+measure(v.occ)+v.res.reduce((n,r)=>n+measure(r),0);
        assert.equal(Number(after.meta?.logical_payload_bytes)-Number(before.meta?.logical_payload_bytes),total(after)-total(before));
        assert.equal((await store.executeInitialContinuation(bound,run.id,claimed)).kind,'rejected');assert.deepEqual(snapshot(),after);
        if(mode==='fault')raw.exec('DROP TRIGGER publish_fault');
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
        assert.equal(take(store.inspect(run.id)).phase,mode==='success'?'SUCCEEDED':'RUNNING');
        if(mode==='success'){
          const read=take(store.readInitialResult(bound,run.id));
          assert.equal(read.run.phase,'SUCCEEDED');assert.deepEqual(read.outcome,{status:'COMPLETE',value});assert.equal(read.resultRevision,after.run?.revision);
          readAllowed=false;assert.equal(store.readInitialResult(bound,run.id).kind,'rejected');readAllowed=true;
          raw.prepare('UPDATE dh_runs SET outcome_json=? WHERE run_id=?').run(JSON.stringify({...JSON.parse(String(after.run?.outcome_json)) as object,rootId:'foreign'}),run.id);
          assert.equal(store.readInitialResult(bound,run.id).kind,'rejected');
          raw.prepare('UPDATE dh_runs SET outcome_json=? WHERE run_id=?').run(after.run?.outcome_json,run.id);
        }else assert.equal(store.readInitialResult(bound,run.id).kind,'rejected');
        assert.equal(saved!.read('plan',ref).kind,'rejected');
        assert.deepEqual(snapshot(),after);
      }finally{raw.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('live-catalog',quantity,12n,19n,'success');
    await exercise('live-maintenance',inspection,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),'success');
    await exercise('live-validator',quantity,12n,19n,'validator');
    await exercise('live-fault',quantity,12n,19n,'fault');
    await exercise('live-dispatch',quantity,12n,19n,'dispatch');
    await exercise('live-mutated',inspection,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),'stale-output');
  }finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03b: real named continuation suspends atomically and resumes only a sealed checkpoint with remaining budgets',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-safe-continuation-')),manifest=DurableRebindManifest.declare(()=>{});
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,output:T,mode:'same'|'takeover'|'fault'|'tamper'|'deadline'|'unchanged'|'exhausted'|'unjoined'):Promise<void>{
    const path=join(dir,id+'.sqlite');
    let known:KnownStoreIdentity|undefined,owner='one',formerStopped=false,now=1000,first=0,second=0,validations=0,error:unknown;
    const base=definition(id,codec,manifest,()=>{});
    const limits=mode==='exhausted'?{...base.limits,maxCalls:2}:base.limits;
    let ref:import('../../src/durable-contract.js').MemoryRef;
    const d:DurableWorkflowDefinition<T,{plan:T},T,T,'first'|'next'>={...base,limits,
      completion:{...base.completion,validate:value=>{validations++;assert.deepEqual(value,output);return {status:'COMPLETE',value:undefined};}},
      initialize:value=>({next:'first',state:value}),
      continuations:{
        first:async(ctx,state)=>{
          first++;
          try{
            assert.deepEqual(state,input);assert.equal(ctx.run.epoch,1);
            if(mode==='unjoined'){
              void ctx.root.work(1,async()=>{await new Promise(resolve=>setTimeout(resolve,10));return {status:'COMPLETE',value:undefined};});
            }
            return {kind:'checkpoint',next:mode==='unchanged'?'first':'next',state:mode==='unchanged'?input:next};
          }catch(e){error=e;throw e;}
        },
        next:async(ctx,state)=>{
          second++;
          try{
            assert.deepEqual(state,next);assert.equal(ctx.run.epoch,2);assert.equal(ctx.root.runId,ctx.run.id);
            assert.deepEqual(take(ctx.memory.read('plan',ref)).value,output);
            return {kind:'complete',outcome:{status:'COMPLETE',value:output}};
          }catch(e){error=e;throw e;}
        },
      }};
    const def={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
    const policy:TrustedHostPolicy={
      authorize:()=>({kind:'accepted',value:undefined}),currentOwner:()=>({id:'runtime',hostId:'local',processId:process.pid,incarnationNonce:owner}),
      trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
      confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
      confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>formerStopped?{kind:'accepted',value:undefined}:{kind:'rejected',code:'OWNER_UNPROVEN'},
      verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    };
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let b=take(store.bind(def));const created=take(store.createRun(b,'request',input)),idRun=created.id;
      ref=take(store.captureLocalMemory(b,idRun,'plan',candidate(id,idRun,output)));
      const claimed=take(store.claimRun(b,idRun,0)),raw=new DatabaseSync(path);
      try{
        const snap=()=>({run:raw.prepare('SELECT * FROM dh_runs WHERE run_id=?').get(idRun),
          local:raw.prepare('SELECT * FROM dh_wf_'+b.key+' WHERE run_id=?').get(idRun),
          occ:raw.prepare('SELECT * FROM dh_occurrences WHERE root_id=?').get(idRun),
          res:raw.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(idRun),
          meta:raw.prepare('SELECT * FROM dh_meta').get()});
        const balance=(v:ReturnType<typeof snap>)=>(JSON.parse(String(v.run?.budget_json)) as {remaining:Record<string,number>}).remaining;
        const initial=snap();
        if(mode==='fault')raw.exec("CREATE TRIGGER checkpoint_fault BEFORE UPDATE OF checkpoint ON dh_wf_"+b.key+" BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
        const step=await store.executeInitialContinuation(b,idRun,claimed);
        if(error)throw error;
        const saved=snap();
        assert.equal(first,1);assert.equal(second,0);assert.equal(validations,0);
        assert.equal(saved.run?.outcome_json,null);assert.equal(saved.run?.result_revision,null);assert.equal(saved.occ?.status,'pending');
        if(mode==='fault'||mode==='unchanged'||mode==='unjoined'){
          assert.notEqual(step.kind,'accepted');assert.deepEqual(saved.local?.checkpoint,initial.local?.checkpoint);
          assert.equal(store.claimRun(b,idRun,Number(saved.run?.revision)).kind,'rejected');
          if(mode==='fault')raw.exec('DROP TRIGGER checkpoint_fault');
          return;
        }
        const suspended=take(step);
        assert.equal(suspended.phase,'RUNNING');assert.equal(suspended.epoch,1);
        assert.equal(saved.local?.continuation,'next');assert.equal(saved.occ?.revision,1);
        const root=saved.res.find(x=>x.admission_id==='root:1')!;
        const seal=JSON.parse(String(root.charge_json)) as {checkpoint:{revision:number;occurrenceRevision:number;digest:string};consumedMs:number};
        assert.equal(root.state,'settled');assert.equal(seal.checkpoint.revision,suspended.revision);assert.equal(seal.checkpoint.occurrenceRevision,1);
        assert.equal(balance(saved).calls,balance(initial).calls!-2);
        assert.equal(balance(saved).activeMs,balance(initial).activeMs!-seal.consumedMs);
        assert.equal((await store.executeInitialContinuation(b,idRun,suspended)).kind,'rejected');assert.deepEqual(snap(),saved);
        take(store.close());store=take(DurableClientStore.open(options,'open-known'));b=take(store.bind(def));
        if(mode==='tamper'){
          const blob=JSON.parse(Buffer.from(saved.local?.checkpoint as Uint8Array).toString('utf8')) as {stateJson:string};
          blob.stateJson=JSON.stringify(codec.encode(input));
          const tampered=Buffer.from(JSON.stringify(blob));
          raw.prepare('UPDATE dh_wf_'+b.key+' SET checkpoint=? WHERE run_id=?').run(tampered,idRun);
          assert.notEqual(store.claimRun(b,idRun,suspended.revision).kind,'accepted');assert.equal(second,0);return;
        }
        if(mode==='deadline'){now=6000;assert.equal(store.claimRun(b,idRun,suspended.revision).kind,'rejected');assert.deepEqual(snap(),saved);return;}
        if(mode==='takeover'){
          owner='two';
          assert.deepEqual(store.claimRun(b,idRun,suspended.revision),{kind:'unknown',code:'OWNER_UNPROVEN'});
          assert.deepEqual(snap(),saved);formerStopped=true;
        }
        const recovered=take(store.claimRun(b,idRun,suspended.revision));
        assert.equal(recovered.phase,'RECOVERING');assert.equal(recovered.epoch,2);
        const beforeResume=snap();assert.deepEqual(balance(beforeResume),balance(saved));
        assert.equal(store.claimRun(b,idRun,recovered.revision).kind,'rejected');
        const result=await store.executeInitialContinuation(b,idRun,recovered);
        if(error)throw error;
        const final=snap();
        if(mode==='exhausted'){assert.notEqual(result.kind,'accepted');assert.equal(second,0);assert.deepEqual(snap(),beforeResume);return;}
        assert.equal(take(result).phase,'SUCCEEDED');assert.equal(first,1);assert.equal(second,1);assert.equal(validations,1);
        assert.equal(final.res.find(x=>x.admission_id==='root:2')?.state,'settled');
        assert.equal(balance(final).calls,balance(saved).calls!-3);
        assert.equal(final.run?.deadline_ms,initial.run?.deadline_ms);assert.equal(final.occ?.revision,2);
        assert.deepEqual(take(store.readInitialResult(b,idRun)).outcome,{status:'COMPLETE',value:output});
        const measure=(row:Record<string,unknown>|undefined)=>Object.values(row??{}).reduce<number>((n,v)=>n+(v===null||v===undefined?0:v instanceof Uint8Array?v.byteLength:Buffer.byteLength(String(v))),0);
        const total=(v:ReturnType<typeof snap>)=>measure(v.run)+measure(v.local)+measure(v.occ)+v.res.reduce((n,r)=>n+measure(r),0);
        assert.equal(Number(final.meta?.logical_payload_bytes)-Number(initial.meta?.logical_payload_bytes),total(final)-total(initial));
      }finally{raw.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('checkpoint-catalog',quantity,12n,24n,36n,'same');
    await exercise('checkpoint-maintenance',inspection,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'),'takeover');
    for(const mode of ['fault','tamper','deadline','unchanged','exhausted','unjoined'] as const)
      await exercise('checkpoint-'+mode,quantity,12n,24n,36n,mode);
  }finally{rmSync(dir,{recursive:true,force:true});}
});

test('T03b: live typed capture is charged, authorized and durable across a real checkpoint',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-live-memory-write-')),manifest=DurableRebindManifest.declare(()=>{});
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,next:T,value:T):Promise<void>{
    const path=join(dir,id+'.sqlite');
    let known:KnownStoreIdentity|undefined,permit=true,withdraw=false,confirmations=0,first=0,second=0;
    let ref:import('../../src/durable-contract.js').MemoryRef|undefined;
    let saved:import('../../src/durable-workflow.js').WorkflowMemoryElement<{plan:T}>|undefined;
    let raw:InstanceType<typeof DatabaseSync>|undefined,runId='',key='',error:unknown;
    const base=definition(id,codec,manifest,()=>{confirmations++;if(withdraw)permit=false;});
    const memoryState=()=>({local:raw!.prepare('SELECT memory_revision,local_memory FROM dh_wf_'+key+' WHERE run_id=?').get(runId),
      locators:raw!.prepare('SELECT * FROM dh_memory_locator WHERE local_run_id=?').all(runId),
      subjects:raw!.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count});
    const d:DurableWorkflowDefinition<T,{plan:T},T,T,'first'|'next'>={...base,
      initialize:v=>({next:'first',state:v}),continuations:{
      first:async(ctx,state)=>{
        first++;saved=ctx.memory;
        try{
          assert.deepEqual(state,input);
          const before=memoryState();
          assert.equal(ctx.memory.capture('plan',{kind:'workflow',id:'foreign'},candidate(id,'foreign',value)).kind,'rejected');
          assert.equal(confirmations,0);assert.deepEqual(memoryState(),before);
          withdraw=true;
          assert.notEqual(ctx.memory.capture('plan',{kind:'workflow',id:runId},candidate(id,runId,value)).kind,'accepted');
          withdraw=false;permit=true;assert.equal(confirmations,1);
          // 扣账保留，但撤权的采集不留下 payload 或 locator。
          assert.deepEqual(memoryState().local,before.local);assert.deepEqual(memoryState().locators,before.locators);
          raw!.exec("CREATE TRIGGER live_capture_fault BEFORE INSERT ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture fault'); END");
          try{assert.notEqual(ctx.memory.capture('plan',{kind:'workflow',id:runId},candidate(id,runId,value)).kind,'accepted');}
          finally{raw!.exec('DROP TRIGGER live_capture_fault');}
          assert.deepEqual(memoryState().local,before.local);assert.deepEqual(memoryState().locators,before.locators);
          ref=take(ctx.memory.capture('plan',{kind:'workflow',id:runId},candidate(id,runId,value)));
          assert.equal(confirmations,3);assert.equal(memoryState().local?.memory_revision,1);assert.equal(memoryState().locators.length,1);
          assert.equal(ref.location.kind,'local');assert.equal(ref.scope.id,runId);
          assert.deepEqual(take(ctx.memory.read('plan',ref)).value,value);
          return {kind:'checkpoint',next:'next',state:next};
        }catch(e){error=e;throw e;}
      },next:async(ctx,state)=>{
        second++;
        try{
          assert.deepEqual(state,next);assert.equal(ctx.run.epoch,2);
          assert.deepEqual(take(ctx.memory.read('plan',ref!)).value,value);
          return {kind:'complete',outcome:{status:'COMPLETE',value}};
        }catch(e){error=e;throw e;}
      }}};
    const def={...d,pin:{...d.pin,codecManifestDigest:take(definitionManifestDigest(d,defaultDurableStoreLimits()))}};
    const policy:TrustedHostPolicy={
      authorize:r=>r.action==='memory-write'&&!permit?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
      currentOwner:()=>({id:'runtime',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
      trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'clock'}}),
      confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
      confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
      verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
    };
    const options:StoreOptions={path,namespace:'app',storeId:id,declarations:manifest,policy};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
      let bound=take(store.bind(def));const created=take(store.createRun(bound,'request',input));runId=created.id;key=bound.key;
      raw=new DatabaseSync(path);
      const initial=memoryState();const result=await store.resumeBound(bound,runId,created.revision);if(error)throw error;
      const suspended=take(result);assert.equal(suspended.phase,'RUNNING');assert.equal(first,1);assert.equal(second,0);
      assert.equal(memoryState().local?.memory_revision,1);assert.equal(memoryState().locators.length,1);
      const history=()=>raw!.prepare('SELECT * FROM dh_reservation WHERE root_id=? ORDER BY admission_id').all(runId);
      const prior=history(),calls=prior.filter(r=>String(r.admission_id).startsWith('call:'));
      assert.equal(calls.length,1);
      const debit=JSON.parse(String(calls[0]?.charge_json)) as {calls:number;steps:number};
      assert.equal(debit.calls,5);assert.equal(debit.steps,5);
      assert.equal(memoryState().subjects,Number(initial.subjects)+prior.length+1);
      assert.equal(saved!.capture('plan',{kind:'workflow',id:runId},candidate(id,runId,value)).kind,'rejected');
      const captured=memoryState();take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
      const finished=await store.resumeBound(bound,runId,suspended.revision);if(error)throw error;
      assert.equal(take(finished).phase,'SUCCEEDED');assert.equal(second,1);assert.equal(first,1);
      assert.deepEqual(memoryState().local,captured.local);assert.deepEqual(memoryState().locators,captured.locators);
      assert.deepEqual(history().filter(r=>r.epoch===1),prior);
      assert.deepEqual(take(store.readInitialResult(bound,runId)).outcome,{status:'COMPLETE',value});
    }finally{raw?.close();store?.close();}
  }
  try{
    await exercise('live-write-catalog',quantity,12n,24n,36n);
    await exercise('live-write-maintenance',inspection,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-02T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));
  }finally{rmSync(dir,{recursive:true,force:true});}
});

import { executeDeclaredChild } from '../../src/native-workflow-composition.js';
import type { MemoryRef } from '../../src/durable-contract.js';
import type { WorkflowMemoryElement } from '../../src/durable-workflow.js';
test('T03b/c: real child workflow captures and reads its own typed local Memory under root and child reservations',async()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-child-memory-'));
  async function exercise<T>(id:string,codec:DurableValueCodec<T>,input:T,stored:T):Promise<void>{
    const path=join(dir,id+'.sqlite'),empty=DurableRebindManifest.declare(()=>{});
    let known:KnownStoreIdentity|undefined,rootId='',childId='',confirmations=0,error:unknown,ref:MemoryRef|undefined,rootRef:MemoryRef|undefined;
    let saved:WorkflowMemoryElement<{plan:T}>|undefined;
    const base=definition(id+'-child',codec,empty,()=>{confirmations++;});
    const child:typeof base={...base,continuations:{finish:async(ctx,state)=>{
      try{
        assert.deepEqual(state,input);assert.equal(ctx.run.id,childId);saved=ctx.memory;
        assert.equal(ctx.memory.capture('plan',{kind:'workflow',id:rootId},candidate(id+'-child',rootId,stored)).kind,'rejected');
        assert.equal(ctx.memory.read('plan',rootRef!).kind,'rejected');
        assert.equal(confirmations,0);
        ref=take(ctx.memory.capture('plan',{kind:'workflow',id:childId},candidate(id+'-child',childId,stored)));
        assert.equal(confirmations,1);
        assert.deepEqual(take(ctx.memory.read('plan',ref)).value,stored);
        assert.equal(take(ctx.memory.metadata(ref)).status,'observed');
        assert.equal(confirmations,2);
        return {kind:'complete',outcome:{status:'COMPLETE',value:stored}};
      }catch(e){error=e;throw e;}
    }}};
    const slot={key:'child',pin:child.pin,input:codec,output:codec},manifest=DurableRebindManifest.declare(r=>r.child(slot,child));
    const root=definition(id+'-root',codec,manifest,()=>{});
    const policy:TrustedHostPolicy={authorize:()=>({kind:'accepted',value:undefined}),
      currentOwner:()=>({id:'test-owner',hostId:'local',processId:process.pid,incarnationNonce:'one'}),trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'clock'}}),
      confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
      confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'})};
    let store:DurableClientStore|undefined;
    try{
      store=take(DurableClientStore.open({path,namespace:'app',storeId:id,declarations:manifest,policy},'create-new'));known=store.identity;
      const a=take(store.bind(root)),b=take(store.bind(child)),created=take(store.createRun(a,'request',input));rootId=created.id;
      rootRef=take(store.captureLocalMemory(a,rootId,'plan',candidate(id+'-root',rootId,input)));
      const claimed=take(store.claimRun(a,rootId,0));
      const staged=take(store.rootCheckpoint(a,rootId,claimed,{next:'finish',state:input,pending:{parentId:rootId,kind:'child',declaration:slot,instanceKey:'one',input}}));childId=staged.pending[0]!.id;
      take(store.materializePendingChild(a,rootId,staged.run,b,childId));
      assert.equal(store.captureLocalMemory(b,childId,'plan',candidate(id+'-child',childId,stored)).kind,'rejected');
      const session=take(store.bindInitialNativeSession(a,rootId,staged.run)),raw=new DatabaseSync(path);
      try{
        const rootMemory=()=>raw.prepare('SELECT local_memory,memory_revision FROM dh_wf_'+a.key+' WHERE run_id=?').get(rootId);
        const before=rootMemory();
        let outcome:unknown;
        await session.run(async native=>{
          outcome=await executeDeclaredChild(native,childId);
          return {status:'FAILED',reason:{code:'FIXTURE_STOP',message:'Candidate scope only'}};
        },root.completion);
        if(error)throw error;
        assert.deepEqual(outcome,{status:'COMPLETE',value:stored});assert.equal(confirmations,2);
        assert.equal(raw.prepare('SELECT phase FROM dh_runs WHERE run_id=?').get(childId)?.phase,'SUCCEEDED');
        assert.equal(raw.prepare('SELECT status FROM dh_occurrences WHERE root_id=? AND occurrence_id=?').get(rootId,childId)?.status,'accepted');
        assert.deepEqual(rootMemory(),before);
        assert.equal(raw.prepare('SELECT memory_revision FROM dh_wf_'+b.key+' WHERE run_id=?').get(childId)?.memory_revision,1);
        const loc=raw.prepare('SELECT local_run_id,local_def_key FROM dh_memory_locator WHERE local_run_id=?').all(childId);
        assert.deepEqual(loc.map(r=>[r.local_run_id,r.local_def_key]),[[childId,b.key]]);
        const charges=raw.prepare('SELECT charge_json FROM dh_reservation WHERE root_id=? AND occurrence_id=? ORDER BY admission_id').all(rootId,childId);
        const work=charges.reduce((sum,r)=>{const v=JSON.parse(String(r.charge_json)) as {work?:number;charge?:{work?:number}};return sum+(v.charge?.work??v.work??0);},0);
        assert.equal(raw.prepare('SELECT remaining_work FROM dh_local_budget WHERE root_id=? AND occurrence_id=?').get(rootId,childId)?.remaining_work,1000000-work);
        assert.equal(charges.length,6);assert.equal(saved!.read('plan',ref!).kind,'rejected');
        assert.equal(store.readLocalMemory(b,childId,'plan',ref!).kind,'rejected');
      }finally{raw.close();}
    }finally{store?.close();}
  }
  try{
    await exercise('child-memory-catalog',quantity,12n,36n);
    await exercise('child-memory-repair',inspection,new Date('2027-01-01T00:00:00Z'),new Date('2027-01-08T00:00:00Z'));
  }finally{rmSync(dir,{recursive:true,force:true});}
});

test('T06: local and shared field slots are reusable after removal, with retained global quota and stale fact denial',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-t06-memory-capacity-')),path=join(dir,'client.sqlite');
  const user={kind:'user' as const,id:'buyer'};
  const shared:MemoryDomain<{plan:bigint}>={id:'capacity-budget',pin:'v1',fields:{plan:{
    codec:quantity,scopes:['user'],maxEntries:2,retentionMs:1000,confirm:c=>{
      const source=c.provenance[0];
      return c.origin==='user'&&source?.sourceId==='buyer-confirmed'?
        {kind:'accepted',value:{value:c.value,confirmation:{status:'confirmed',source}}}:{kind:'rejected',code:'SCOPE_DENIED'};
    }
  }}};
  const manifest=DurableRebindManifest.declare(r=>r.memory(shared));
  const def=definition('catalog',quantity,manifest,()=>{});
  let known:KnownStoreIdentity|undefined,store:DurableClientStore|undefined;
  const policy:TrustedHostPolicy={
    authorize:()=>({kind:'accepted',value:undefined}),
    currentOwner:()=>({id:'capacity-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:1000,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'})
  };
  const options:StoreOptions={path,namespace:'app',storeId:'capacity',declarations:manifest,policy,limits:{maxMemoryRecords:6}};
  const sharedFact=(value:bigint):MemoryCandidate<bigint>=>({value,origin:'user',sources:[],provenance:[{sourceId:'buyer-confirmed',revision:value.toString(),scope:user}]});
  const full={kind:'rejected',code:'BOUND_EXCEEDED'};
  try{
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    let bound=take(store.bind(def));
    const run=take(store.createRun(bound,'quote',1n));
    const localFact=(v:bigint)=>candidate('catalog',run.id,v);
    const a=take(store.captureLocalMemory(bound,run.id,'plan',localFact(10n)));
    const b=take(store.captureLocalMemory(bound,run.id,'plan',localFact(20n)));
    const c=take(store.captureSharedMemory(shared,'plan',user,sharedFact(100n)));
    const d=take(store.captureSharedMemory(shared,'plan',user,sharedFact(200n)));
    assert.deepEqual(store.captureLocalMemory(bound,run.id,'plan',localFact(30n)),full);
    assert.deepEqual(store.captureSharedMemory(shared,'plan',user,sharedFact(300n)),full);
    take(store.removeLocalMemory(bound,run.id,'plan',a));take(store.removeSharedMemory(shared,'plan',c));
    take(store.close());store=take(DurableClientStore.open(options,'open-known'));bound=take(store.bind(def));
    assert.deepEqual(store.captureLocalMemory(bound,run.id,'plan',localFact(10n)),{kind:'rejected',code:'REVISION_CONFLICT'});
    assert.deepEqual(store.captureSharedMemory(shared,'plan',user,sharedFact(100n)),{kind:'rejected',code:'REVISION_CONFLICT'});
    const e=take(store.captureLocalMemory(bound,run.id,'plan',localFact(30n)));
    const f=take(store.captureSharedMemory(shared,'plan',user,sharedFact(300n)));
    assert.equal(take(store.readLocalMemory(bound,run.id,'plan',e)),30n);
    assert.equal(take(store.readSharedMemory(shared,'plan',f)),300n);
    assert.equal(store.readLocalMemory(bound,run.id,'plan',a).kind,'rejected');
    assert.equal(store.readSharedMemory(shared,'plan',c).kind,'rejected');
    take(store.removeLocalMemory(bound,run.id,'plan',b));take(store.removeSharedMemory(shared,'plan',d));
    assert.deepEqual(store.captureLocalMemory(bound,run.id,'plan',localFact(40n)),full);
    assert.deepEqual(store.captureSharedMemory(shared,'plan',user,sharedFact(400n)),full);
    const raw=new DatabaseSync(path);
    try{
      assert.equal(raw.prepare('SELECT count(*) AS n FROM dh_memory_locator').get()?.n,6);
      assert.equal(raw.prepare("SELECT count(*) AS n FROM dh_memory_locator WHERE status='revoked'").get()?.n,4);
    }finally{raw.close();}
  }finally{store?.close();rmSync(dir,{recursive:true,force:true});}
});
