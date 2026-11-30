import assert from 'node:assert/strict';
import test from 'node:test';
import { mkdtempSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from '@photostructure/sqlite';
import { DurableClientStore } from '../../src/durable-store.js';
import { DurableRebindManifest } from '../../src/durable-codec.js';
import type { DurableReply, DurableValueCodec, KnownStoreIdentity, MemoryCandidate, MemoryDomain,
  MemoryScope, StoreOptions, TrustedHostPolicy } from '../../src/durable-contract.js';

const take=<T>(r:DurableReply<T>):T=>{if(r.kind!=='accepted')throw Error(r.code);return r.value;};
const quantity:DurableValueCodec<bigint>={id:'quantity',version:1,encode:v=>v.toString(),
  decode:v=>typeof v==='string'&&/^[1-9]\d*$/.test(v)?{kind:'accepted',value:BigInt(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
const date:DurableValueCodec<Date>={id:'date',version:1,encode:v=>v.toISOString(),
  decode:v=>typeof v==='string'&&Number.isFinite(Date.parse(v))?{kind:'accepted',value:new Date(v)}:{kind:'rejected',code:'CODEC_INVALID'}};
function domain<T>(id:string,codec:DurableValueCodec<T>,onConfirm:()=>void=()=>{}):MemoryDomain<{plan:T}> {
  return {id,pin:'v1',fields:{plan:{codec,scopes:['user','session','app'],maxEntries:2,retentionMs:1000,
    confirm:c=>{
      onConfirm();
      const origin=c.provenance[0];
      return c.origin==='user'&&origin?.sourceId===id+'-confirmed'?
        {kind:'accepted',value:{value:c.value,confirmation:{status:'confirmed',source:origin}}}:{kind:'rejected',code:'SCOPE_DENIED'};
    }}}};
}
function candidate<T>(name:string,scope:MemoryScope,value:T):MemoryCandidate<T> {
  return {value,origin:'user',sources:[],provenance:[{sourceId:name+'-confirmed',revision:'v1',scope}]};
}

test('T02b: registered shared domain direct values, scope and same codec/field isolation, atomic persistence',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-shared-memory-'));
  const path=join(dir,'client.sqlite');
  const user:MemoryScope={kind:'user',id:'alice'},other:MemoryScope={kind:'user',id:'bob'};
  const session:MemoryScope={kind:'session',id:'session-one'},app:MemoryScope={kind:'app',id:'app'};
  let known:KnownStoreIdentity|undefined,now=1000,permit=true,allowOther=true,denyAfterConfirm=false;
  let decoded=0;
  const catalog=domain('catalog',{...quantity,decode:v=>{decoded++;return quantity.decode(v);}},()=>{if(denyAfterConfirm)permit=false;});
  const repair=domain('repair',date);
  const procurement=domain('procurement',quantity);
  const manifest=DurableRebindManifest.declare(r=>{r.memory(catalog);r.memory(repair);r.memory(procurement);});
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'||r.action==='memory-write'?
      permit&&(allowOther||r.scope.id!==other.id)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'SCOPE_DENIED'}:
      {kind:'accepted',value:undefined},
    currentOwner:()=>({id:'shared-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'app',storeId:'shared',declarations:manifest,policy};
  let store:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const raw=new DatabaseSync(path);
    try {
      const before=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      denyAfterConfirm=true;
      assert.equal(store.captureSharedMemory(catalog,'plan',user,candidate('catalog',user,11n)).kind,'rejected');
      denyAfterConfirm=false;permit=true;
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),before);
      assert.equal(raw.prepare('SELECT count(*) n FROM dh_memory').get()?.n,0);
      const c=take(store.captureSharedMemory(catalog,'plan',user,candidate('catalog',user,12n)));
      const d=new Date('2027-01-08T00:00:00Z');
      const r=take(store.captureSharedMemory(repair,'plan',session,candidate('repair',session,d)));
      const p=take(store.captureSharedMemory(procurement,'plan',user,candidate('procurement',user,22n)));
      const o=take(store.captureSharedMemory(catalog,'plan',other,candidate('catalog',other,44n)));
      const common=take(store.captureSharedMemory(catalog,'plan',app,candidate('catalog',app,55n)));
      assert.equal(take(store.readSharedMemory(catalog,'plan',c)),12n);
      assert.equal(take(store.readSharedMemory(procurement,'plan',p)),22n);
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',r)),d);
      assert.equal(take(store.readSharedMemory(catalog,'plan',common)),55n);
      const beforeHandoff=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      assert.deepEqual(take(store.handoffSharedMemory(catalog,'plan',c,session)),c);
      assert.deepEqual(take(store.handoffSharedMemory(catalog,'plan',c,app)),c);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),beforeHandoff);
      assert.equal(store.handoffSharedMemory(procurement,'plan',c,session).kind,'rejected');
      assert.equal(store.handoffSharedMemory(catalog,'plan',{...c,revision:1},session).kind,'rejected');
      assert.equal(store.handoffSharedMemory(catalog,'plan',c,{kind:'workflow',id:'missing-run'}).kind,'rejected');
      assert.equal(store.handoffSharedMemory(catalog,'plan',c,{kind:'app',id:'foreign'}).kind,'rejected');
      allowOther=false;
      assert.equal(store.handoffSharedMemory(catalog,'plan',c,other).kind,'rejected');
      assert.equal(store.handoffSharedMemory(catalog,'plan',o,session).kind,'rejected');
      allowOther=true;

      const query={scope:user,limit:1,maxExamined:1};
      const page=take(store.querySharedMemory(catalog,'plan',query));
      assert.equal(page.records[0]?.value,12n);
      assert.equal(page.examined,1);
      assert.ok(page.nextCursor);
      assert.equal(store.querySharedMemory(procurement,'plan',{...query,cursor:page.nextCursor}).kind,'rejected');
      assert.equal(store.querySharedMemoryMetadata(catalog,'plan',{...query,cursor:page.nextCursor}).kind,'rejected');
      assert.equal(store.querySharedMemory(catalog,'plan',{...query,scope:other,cursor:page.nextCursor}).kind,'rejected');
      const exhausted=take(store.querySharedMemory(catalog,'plan',{...query,cursor:page.nextCursor}));
      assert.equal(exhausted.complete,true);
      assert.equal(exhausted.examined,0);
      const beforeDecode=decoded;
      const metadata=take(store.metadataSharedMemory(catalog,'plan',c));
      assert.equal(metadata.ref.id,c.id);
      assert.equal(Object.hasOwn(metadata,'value'),false);
      const metadataPage=take(store.querySharedMemoryMetadata(catalog,'plan',query));
      assert.equal(metadataPage.records[0]?.ref.id,c.id);
      assert.equal(Object.hasOwn(metadataPage.records[0]??{},'valueJson'),false);
      assert.equal(decoded,beforeDecode);
      assert.equal(store.querySharedMemory(catalog,'plan',{...query,limit:2,maxExamined:1}).kind,'rejected');
      assert.equal(take(store.querySharedMemory(repair,'plan',{...query,scope:session})).records[0]?.value.toISOString(),d.toISOString());
      assert.equal(take(store.querySharedMemory(procurement,'plan',query)).records[0]?.value,22n);
      assert.equal(store.metadataSharedMemory(procurement,'plan',c).kind,'rejected');
      assert.equal(store.querySharedMemory(catalog,'plan',{...query,scope:{kind:'app',id:'foreign'}}).kind,'rejected');

      assert.equal(store.readSharedMemory(procurement,'plan',c).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',p).kind,'rejected');
      assert.equal(store.readSharedMemory({...catalog},'plan',c).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',{...c,domainPin:'v2'}).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',{...c,scope:other}).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',{...c,codecVersion:2}).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',null as never).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',user,candidate('catalog',other,30n)).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',{kind:'app',id:'foreign'},candidate('catalog',app,30n)).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',{kind:'task',id:'unbound'},candidate('catalog',app,30n)).kind,'rejected');
      allowOther=false;
      assert.equal(store.querySharedMemory(catalog,'plan',{...query,scope:other}).kind,'rejected');
      assert.equal(store.metadataSharedMemory(catalog,'plan',o).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',o).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',other,candidate('catalog',other,33n)).kind,'rejected');
      allowOther=true;
      Object.assign(catalog,{pin:'mutated'});
      assert.equal(store.readSharedMemory(catalog,'plan',c).kind,'rejected');
      Object.assign(catalog,{pin:'v1'});
      assert.equal(take(store.readSharedMemory(catalog,'plan',c)),12n);
      const saved=raw.prepare('SELECT source_json,value FROM dh_memory WHERE memory_id=?').get(c.id);
      assert.ok(saved);
      raw.prepare('UPDATE dh_memory SET source_json=? WHERE memory_id=?').run('{}',c.id);
      assert.equal(store.readSharedMemory(catalog,'plan',c).kind,'rejected');
      raw.prepare('UPDATE dh_memory SET source_json=?,value=? WHERE memory_id=?').run(saved.source_json,Buffer.from([0xff]),c.id);
      assert.equal(store.readSharedMemory(catalog,'plan',c).kind,'rejected');
      raw.prepare('UPDATE dh_memory SET value=? WHERE memory_id=?').run(saved.value,c.id);
      assert.equal(take(store.readSharedMemory(catalog,'plan',c)),12n);
      const count=raw.prepare('SELECT count(*) n FROM dh_memory').get();
      assert.equal(count?.n,5);
      assert.equal(raw.prepare("SELECT count(*) n FROM dh_memory_locator WHERE kind='shared' AND local_run_id IS NULL").get()?.n,5);
      const measure=(table:string,cols:string[])=>Number(raw.prepare('SELECT sum('+cols.map(col=>'coalesce(length(CAST('+col+' AS BLOB)),0)').join('+')+') AS n FROM '+table).get()?.n);
      const measured=measure('dh_memory',['memory_id','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','revision','status','value','source_json','valid_until','retention_until'])+
        measure('dh_memory_locator',['locator_key','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','kind','local_run_id','local_run_scope','local_def_key','local_record_id','shared_id','revision','validity_generation','status']);
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-Number(before?.logical_payload_bytes),measured);
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,5);
      // 真实 locator 失败发生在共享值写入后；两者及计量必须共同回滚。
      const state=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      raw.exec("CREATE TRIGGER shared_locator_fault BEFORE INSERT ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.captureSharedMemory(catalog,'plan',user,candidate('catalog',user,14n)).kind,'rejected');
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),state);
      assert.deepEqual(raw.prepare('SELECT count(*) n FROM dh_memory').get(),count);
      raw.exec('DROP TRIGGER shared_locator_fault');
      const stale=take(store.querySharedMemory(catalog,'plan',query));
      take(store.captureSharedMemory(catalog,'plan',user,candidate('catalog',user,14n)));
      assert.equal(store.querySharedMemory(catalog,'plan',{...query,cursor:stale.nextCursor!}).kind,'rejected');
      const both=take(store.querySharedMemory(catalog,'plan',{scope:user,limit:2,maxExamined:2}));
      assert.deepEqual(both.records.map(v=>v.value).sort(),[12n,14n]);
      assert.equal(store.captureSharedMemory(catalog,'plan',user,candidate('catalog',user,15n)).kind,'rejected');
      take(store.close());
      store=take(DurableClientStore.open(options,'open-known'));
      assert.equal(take(store.readSharedMemory(catalog,'plan',c)),12n);
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',r)),d);
      const correction:MemoryCandidate<bigint>={...candidate('catalog',user,17n),
        provenance:[{sourceId:'catalog-confirmed',revision:'v2',scope:user}]};
      const staleCorrection=take(store.querySharedMemory(catalog,'plan',query));
      const original=raw.prepare('SELECT * FROM dh_memory WHERE memory_id=?').get(c.id);
      const originalMeta=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      assert.equal(store.correctSharedMemory(catalog,'plan',c,candidate('catalog',user,17n)).kind,'rejected');
      assert.equal(store.correctSharedMemory(procurement,'plan',c,correction).kind,'rejected');
      denyAfterConfirm=true;
      assert.equal(store.correctSharedMemory(catalog,'plan',c,correction).kind,'rejected');
      denyAfterConfirm=false;permit=true;
      raw.exec("CREATE TRIGGER correction_fault BEFORE UPDATE ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.correctSharedMemory(catalog,'plan',c,correction).kind,'rejected');
      raw.exec('DROP TRIGGER correction_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory WHERE memory_id=?').get(c.id),original);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),originalMeta);
      const revised=take(store.correctSharedMemory(catalog,'plan',c,correction));
      assert.equal(revised.id,c.id);assert.equal(revised.revision,c.revision+1);
      assert.equal(take(store.readSharedMemory(catalog,'plan',revised)),17n);
      assert.equal(store.readSharedMemory(catalog,'plan',c).kind,'rejected');
      assert.equal(store.correctSharedMemory(catalog,'plan',c,correction).kind,'rejected');
      assert.equal(store.querySharedMemory(catalog,'plan',{...query,cursor:staleCorrection.nextCursor!}).kind,'rejected');
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,originalMeta?.subject_count);
      const d2=new Date('2027-02-01T00:00:00Z');
      const revisedDate=take(store.correctSharedMemory(repair,'plan',r,{...candidate('repair',session,d2),
        provenance:[{sourceId:'repair-confirmed',revision:'v2',scope:session}]}));
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',revisedDate)),d2);
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      assert.equal(take(store.readSharedMemory(catalog,'plan',revised)),17n);
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',revisedDate)),d2);
      now=2000;
      const expired=take(store.querySharedMemory(catalog,'plan',{scope:user,limit:2,maxExamined:2}));
      assert.equal(expired.examined,2);
      assert.deepEqual(expired.records,[]);
      assert.equal(store.metadataSharedMemory(catalog,'plan',revised).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',revised).kind,'rejected');
      assert.equal(store.readSharedMemory(repair,'plan',revisedDate).kind,'rejected');
      const beforeRevoke=raw.prepare('SELECT * FROM dh_memory WHERE memory_id=?').get(revised.id);
      const beforeRevokeMeta=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      const beforeRevokeBytes=measure('dh_memory',['memory_id','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','revision','status','value','source_json','valid_until','retention_until'])+
        measure('dh_memory_locator',['locator_key','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','kind','local_run_id','local_run_scope','local_def_key','local_record_id','shared_id','revision','validity_generation','status']);
      permit=false;
      assert.equal(store.revokeSharedMemory(catalog,'plan',revised).kind,'rejected');
      permit=true;
      raw.exec("CREATE TRIGGER revoke_fault BEFORE UPDATE ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.revokeSharedMemory(catalog,'plan',revised).kind,'rejected');
      raw.exec('DROP TRIGGER revoke_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory WHERE memory_id=?').get(revised.id),beforeRevoke);
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),beforeRevokeMeta);
      take(store.revokeSharedMemory(catalog,'plan',revised));
      const tomb={...revised,revision:revised.revision+1};
      const view=take(store.metadataSharedMemory(catalog,'plan',tomb));
      assert.equal(view.status,'revoked');assert.deepEqual(view.provenance,[]);assert.deepEqual(view.confirmations,[]);
      assert.equal(store.readSharedMemory(catalog,'plan',tomb).kind,'rejected');
      assert.equal(store.metadataSharedMemory(catalog,'plan',revised).kind,'rejected');
      assert.equal(store.correctSharedMemory(catalog,'plan',tomb,correction).kind,'rejected');
      assert.equal(store.handoffSharedMemory(catalog,'plan',tomb,session).kind,'rejected');
      assert.deepEqual(take(store.querySharedMemoryMetadata(catalog,'plan',{scope:user,limit:5,maxExamined:5})).records,[view]);
      const stored=raw.prepare('SELECT value,status,source_json,valid_until FROM dh_memory WHERE memory_id=?').get(revised.id);
      assert.equal(stored?.value,null);assert.equal(stored?.status,'revoked');assert.equal(stored?.valid_until,null);
      assert.deepEqual(JSON.parse(String(stored?.source_json)),{ref:tomb,status:'revoked'});
      const afterBytes=measure('dh_memory',['memory_id','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','revision','status','value','source_json','valid_until','retention_until'])+
        measure('dh_memory_locator',['locator_key','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','kind','local_run_id','local_run_scope','local_def_key','local_record_id','shared_id','revision','validity_generation','status']);
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-Number(beforeRevokeMeta?.logical_payload_bytes),afterBytes-beforeRevokeBytes);
      assert.equal(raw.prepare('SELECT subject_count FROM dh_meta').get()?.subject_count,beforeRevokeMeta?.subject_count);
      take(store.removeSharedMemory(repair,'plan',revisedDate));
      const dateTomb={...revisedDate,revision:revisedDate.revision+1};
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      assert.equal(take(store.metadataSharedMemory(catalog,'plan',tomb)).status,'revoked');
      assert.equal(take(store.metadataSharedMemory(repair,'plan',dateTomb)).status,'revoked');
      take(store.removeSharedMemory(catalog,'plan',tomb));
      now=1000;
      assert.equal(store.readSharedMemory(catalog,'plan',revised).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',tomb).kind,'rejected');

    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});
