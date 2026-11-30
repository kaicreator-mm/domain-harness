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
  let known:KnownStoreIdentity|undefined,now=1000,clockSource='clock',permit=true,allowOther=true,denyAfterConfirm=false;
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
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:clockSource}}),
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
      const tombSource=JSON.parse(String(stored?.source_json)) as {retired:string[]};
      assert.deepEqual(tombSource,{ref:tomb,status:'revoked',retired:tombSource.retired});
      assert.equal(tombSource.retired.length,2);assert.ok(tombSource.retired.every(v=>/^[0-9a-f]{64}$/.test(v)));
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
      // 即使最后的过期读取没有业务返回，当前连接也不能接受时钟回退。
      now=1000;
      assert.deepEqual(store.readSharedMemory(catalog,'plan',revised),{kind:'unknown',code:'CLOCK_UNPROVEN'});
      assert.deepEqual(store.readSharedMemory(catalog,'plan',tomb),{kind:'unknown',code:'CLOCK_UNPROVEN'});
      assert.deepEqual(store.readSharedMemory(catalog,'plan',common),{kind:'unknown',code:'CLOCK_UNPROVEN'});
      now=2000;clockSource='unproven-other-clock';
      assert.deepEqual(store.metadataSharedMemory(catalog,'plan',tomb),{kind:'unknown',code:'CLOCK_UNPROVEN'});
      clockSource='clock';
      assert.equal(take(store.metadataSharedMemory(catalog,'plan',tomb)).status,'revoked');

    } finally {raw.close();}
  } finally {store?.close();rmSync(dir,{recursive:true,force:true});}
});

test('T02c: direct source revision invalidates bounded derived shared record and cross-connection cursor',()=>{
  const dir=mkdtempSync(join(tmpdir(),'dh-shared-derived-'));
  const path=join(dir,'client.sqlite');
  const scope:MemoryScope={kind:'user',id:'buyer'},other:MemoryScope={kind:'user',id:'other'};
  let known:KnownStoreIdentity|undefined,now=1000,readAllowed=true,sourceCurrent=true,sourceUnknown=false,secondaryCurrent=true;
  const makeDomain=<T>(id:string,codec:DurableValueCodec<T>):MemoryDomain<{plan:T}>=>({id,pin:'v1',fields:{plan:{
    codec,scopes:['user'],maxEntries:8,retentionMs:1000,confirm:c=>{
      const origin=c.provenance[0];
      if (!origin||origin.sourceId!==id+'-confirmed') return {kind:'rejected',code:'SCOPE_DENIED'};
      if (id==='catalog'&&origin.revision==='v1'&&sourceUnknown) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
      if (id==='catalog'&&origin.revision==='v1'&&!sourceCurrent) return {kind:'rejected',code:'SCOPE_DENIED'};
      if (id==='catalog'&&origin.revision==='secondary'&&!secondaryCurrent) return {kind:'rejected',code:'SCOPE_DENIED'};
      return c.origin==='user'||c.origin==='derived'?
        {kind:'accepted',value:{value:c.value,confirmation:{status:c.origin==='user'?'confirmed':'derived',source:origin}}}:
        {kind:'rejected',code:'SCOPE_DENIED'};
    },
  }}});
  const catalog=makeDomain('catalog',quantity),repair=makeDomain('repair',date);
  const manifest=DurableRebindManifest.declare(r=>{r.memory(catalog);r.memory(repair);});
  const policy:TrustedHostPolicy={
    authorize:r=>r.action==='memory-read'&&!readAllowed?{kind:'rejected',code:'SCOPE_DENIED'}:{kind:'accepted',value:undefined},
    currentOwner:()=>({id:'derived-test',hostId:'local',processId:process.pid,incarnationNonce:'one'}),
    trustedNow:()=>({kind:'accepted',value:{wallMs:now,sourceId:'clock'}}),
    confirmContinuity:i=>JSON.stringify(i)===JSON.stringify(known)?{kind:'accepted',value:undefined}:{kind:'rejected',code:'RESTORE_UNPROVEN'},
    confirmExclusiveMaintenance:()=>({kind:'accepted',value:undefined}),confirmFormerStopped:()=>({kind:'rejected',code:'OWNER_UNPROVEN'}),
    verifyCurrentness:async()=>({kind:'rejected',code:'RESTORE_UNPROVEN'}),
  };
  const options:StoreOptions={path,namespace:'app',storeId:'derived',declarations:manifest,policy};
  let store:DurableClientStore|undefined,peer:DurableClientStore|undefined;
  try {
    store=take(DurableClientStore.open(options,'create-new'));known=store.identity;
    const measureBase=new DatabaseSync(path);
    const baseBytes=Number(measureBase.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes);
    measureBase.close();
    const a=take(store.captureSharedMemory(catalog,'plan',scope,candidate('catalog',scope,12n)));
    const d=new Date('2027-01-08T00:00:00Z'),d2=new Date('2027-01-09T00:00:00Z');
    const b=take(store.captureSharedMemory(repair,'plan',scope,candidate('repair',scope,d)));
    const derived:MemoryCandidate<bigint>={...candidate('catalog',scope,24n),origin:'derived',sources:[a]};
    const derivedDate:MemoryCandidate<Date>={...candidate('repair',scope,d2),origin:'derived',sources:[b]};
    const raw=new DatabaseSync(path);
    try {
      readAllowed=false;
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,derived).kind,'rejected');
      readAllowed=true;
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,{...derived,origin:'inferred'}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,{...derived,sources:[{...a,revision:1}]}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',other,{...derived,provenance:candidate('catalog',other,24n).provenance}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,{...derived,sources:[b]}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,{...derived,sources:[a,a]}).kind,'rejected');
      const before=raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get();
      raw.exec("CREATE TRIGGER edge_fault BEFORE INSERT ON dh_memory_dependency BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,derived).kind,'rejected');
      raw.exec('DROP TRIGGER edge_fault');
      assert.deepEqual(raw.prepare('SELECT logical_payload_bytes,subject_count FROM dh_meta').get(),before);
      const x=take(store.captureSharedMemory(catalog,'plan',scope,derived));
      const y=take(store.captureSharedMemory(repair,'plan',scope,derivedDate));
      assert.equal(take(store.readSharedMemory(catalog,'plan',x)),24n);
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',y)),d2);
      const z=take(store.captureSharedMemory(catalog,'plan',scope,{...derived,value:48n,sources:[x]}));
      assert.equal(take(store.readSharedMemory(catalog,'plan',z)),48n);
      sourceCurrent=false;
      assert.equal(store.readSharedMemory(catalog,'plan',a).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',x).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',z).kind,'rejected');
      assert.equal(store.handoffSharedMemory(catalog,'plan',z,{kind:'session',id:'new-session'}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,derived).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',scope,candidate('catalog',scope,12n)).kind,'rejected');
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',y)),d2);
      sourceCurrent=true;sourceUnknown=true;
      assert.deepEqual(store.readSharedMemory(catalog,'plan',z),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
      assert.deepEqual(store.querySharedMemory(catalog,'plan',{scope,limit:4,maxExamined:4}),{kind:'unknown',code:'PROVIDER_UNKNOWN'});
      sourceUnknown=false;
      assert.equal(take(store.readSharedMemory(catalog,'plan',z)),48n);

      const values=take(store.querySharedMemory(catalog,'plan',{scope,limit:4,maxExamined:4}));
      const derivedRecord=values.records.find(v=>v.ref.id===x.id);
      assert.equal(derivedRecord?.status,'derived');assert.deepEqual(derivedRecord?.sources,[a]);
      assert.equal(take(store.metadataSharedMemory(catalog,'plan',x)).status,'derived');
      const edge=raw.prepare('SELECT * FROM dh_memory_dependency WHERE dependent_key=(SELECT locator_key FROM dh_memory_locator WHERE shared_id=?)').get(x.id);
      assert.ok(edge);
      raw.prepare('UPDATE dh_memory_dependency SET source_generation=source_generation+1 WHERE dependent_key=?').run(edge.dependent_key);
      assert.equal(store.readSharedMemory(catalog,'plan',x).kind,'rejected');
      raw.prepare('UPDATE dh_memory_dependency SET source_generation=? WHERE dependent_key=?').run(edge.source_generation,edge.dependent_key);
      const measure=(table:string,cols:string[])=>Number(raw.prepare('SELECT sum('+cols.map(col=>'coalesce(length(CAST('+col+' AS BLOB)),0)').join('+')+') AS n FROM '+table).get()?.n);
      const measured=()=>measure('dh_memory',['memory_id','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','revision','status','value','source_json','valid_until','retention_until'])+
        measure('dh_memory_locator',['locator_key','scope_kind','scope_id','field_key','domain_id','domain_pin','codec_id','codec_version','kind','local_run_id','local_run_scope','local_def_key','local_record_id','shared_id','revision','validity_generation','status'])+
        measure('dh_memory_dependency',['dependent_key','source_key','source_revision','source_generation']);
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-baseBytes,measured());
      peer=take(DurableClientStore.open(options,'open-known'));
      const q={scope,limit:1,maxExamined:1};
      const cursor=take(peer.querySharedMemory(catalog,'plan',q)).nextCursor!;
      const corrected:MemoryCandidate<bigint>={...candidate('catalog',scope,13n),provenance:[{sourceId:'catalog-confirmed',revision:'v2',scope}]};
      const preRows=raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all();
      const preMeta=raw.prepare('SELECT * FROM dh_meta').get();
      raw.exec("CREATE TRIGGER source_fault BEFORE UPDATE ON dh_memory WHEN OLD.status='confirmed' BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.correctSharedMemory(catalog,'plan',a,corrected).kind,'rejected');
      raw.exec('DROP TRIGGER source_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all(),preRows);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),preMeta);
      const next=take(store.correctSharedMemory(catalog,'plan',a,corrected));
      assert.equal(take(peer.readSharedMemory(catalog,'plan',next)),13n);
      assert.equal(peer.querySharedMemory(catalog,'plan',{...q,cursor}).kind,'rejected');
      assert.equal(peer.readSharedMemory(catalog,'plan',x).kind,'rejected');
      assert.equal(peer.readSharedMemory(catalog,'plan',z).kind,'rejected');
      assert.equal(take(peer.metadataSharedMemory(catalog,'plan',{...z,revision:z.revision+1})).status,'invalidated');
      const tomb={...x,revision:x.revision+1};
      assert.equal(take(peer.metadataSharedMemory(catalog,'plan',tomb)).status,'invalidated');
      assert.equal(peer.readSharedMemory(catalog,'plan',tomb).kind,'rejected');
      const invalidated=raw.prepare('SELECT status,value FROM dh_memory WHERE memory_id=?').get(x.id);
      assert.equal(invalidated?.status,'invalidated');assert.equal(invalidated?.value,null);
      assert.equal(take(peer.querySharedMemory(catalog,'plan',{scope,limit:4,maxExamined:4})).records.length,1);
      assert.equal(take(peer.querySharedMemoryMetadata(catalog,'plan',{scope,limit:4,maxExamined:4})).records.length,3);
      assert.deepEqual(take(peer.readSharedMemory(repair,'plan',y)),d2);
      // 跨连接修正追加退役事实摘要，旧游标仍必须失效。
      const sameSizeCursor=take(peer.querySharedMemory(catalog,'plan',q)).nextCursor!;
      const sameSizeMeta=raw.prepare('SELECT logical_payload_bytes,subject_count,memory_validity_generation FROM dh_meta').get();
      const next2=take(store.correctSharedMemory(catalog,'plan',next,{...corrected,value:14n,
        provenance:[{sourceId:'catalog-confirmed',revision:'v3',scope}]}));
      const sameSizeAfter=raw.prepare('SELECT logical_payload_bytes,subject_count,memory_validity_generation FROM dh_meta').get();
      assert.ok(Number(sameSizeAfter?.logical_payload_bytes)>Number(sameSizeMeta?.logical_payload_bytes));
      assert.equal(sameSizeAfter?.subject_count,sameSizeMeta?.subject_count);
      assert.equal(Number(sameSizeAfter?.memory_validity_generation),Number(sameSizeMeta?.memory_validity_generation)+1);
      assert.equal(peer.querySharedMemory(catalog,'plan',{...q,cursor:sameSizeCursor}).kind,'rejected');
      assert.equal(take(peer.readSharedMemory(catalog,'plan',next2)),14n);
      assert.deepEqual(store.captureSharedMemory(catalog,'plan',scope,{...candidate('catalog',scope,12n),validUntil:1900}),{kind:'rejected',code:'REVISION_CONFLICT'});
      assert.deepEqual(peer.captureSharedMemory(catalog,'plan',scope,corrected),{kind:'rejected',code:'REVISION_CONFLICT'});
      assert.deepEqual(store.correctSharedMemory(catalog,'plan',next2,corrected),{kind:'rejected',code:'REVISION_CONFLICT'});
      assert.deepEqual(store.captureSharedMemory(catalog,'plan',scope,{...corrected,value:14n,
        provenance:[{sourceId:'catalog-confirmed',revision:'v3',scope}]}),{kind:'rejected',code:'REVISION_CONFLICT'});

      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-baseBytes,measured());
      take(store.revokeSharedMemory(repair,'plan',b));
      assert.deepEqual(peer.captureSharedMemory(repair,'plan',scope,candidate('repair',scope,d)),{kind:'rejected',code:'REVISION_CONFLICT'});
      assert.equal(peer.readSharedMemory(repair,'plan',y).kind,'rejected');
      assert.equal(take(peer.metadataSharedMemory(repair,'plan',{...y,revision:y.revision+1})).status,'invalidated');
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-baseBytes,measured());
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      assert.equal(store.readSharedMemory(catalog,'plan',x).kind,'rejected');
      assert.equal(take(store.readSharedMemory(catalog,'plan',next2)),14n);
      assert.deepEqual(store.captureSharedMemory(catalog,'plan',scope,candidate('catalog',scope,12n)),{kind:'rejected',code:'REVISION_CONFLICT'});
      // 降低闭包上限后仍允许撤销来源，旧纪元派生值全部隔离。
      const fresh=take(store.captureSharedMemory(catalog,'plan',other,candidate('catalog',other,30n)));
      const child=take(store.captureSharedMemory(catalog,'plan',other,{...candidate('catalog',other,60n),origin:'derived',sources:[fresh]}));
      const grandchild=take(store.captureSharedMemory(catalog,'plan',other,{...candidate('catalog',other,120n),origin:'derived',sources:[child]}));
      const independent=take(store.captureSharedMemory(repair,'plan',other,candidate('repair',other,d)));
      const independentDerived=take(store.captureSharedMemory(repair,'plan',other,{...candidate('repair',other,d2),origin:'derived',sources:[independent]}));
      take(peer.close());peer=undefined;
      take(store.configureLimits(0,{maxDependencyEdges:1}));
      known=store.identity;
      const prior=raw.prepare('SELECT memory_validity_generation FROM dh_meta').get();
      take(store.revokeSharedMemory(catalog,'plan',fresh));
      const changed=raw.prepare('SELECT memory_validity_generation FROM dh_meta').get();
      assert.ok(Number(changed?.memory_validity_generation)-Number(prior?.memory_validity_generation)>1);
      assert.equal(store.readSharedMemory(catalog,'plan',child).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',grandchild).kind,'rejected');
      assert.equal(store.readSharedMemory(repair,'plan',independentDerived).kind,'rejected');
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',independent)),d);
      const quarantined=take(store.metadataSharedMemory(repair,'plan',independentDerived));
      assert.equal(quarantined.status,'invalidated');assert.deepEqual(quarantined.provenance,[]);
      assert.equal(raw.prepare('SELECT status FROM dh_memory WHERE memory_id=?').get(independentDerived.id)?.status,'derived');
      const beforeCleanup=raw.prepare('SELECT * FROM dh_memory WHERE memory_id=?').get(independentDerived.id);
      const beforeCleanupMeta=raw.prepare('SELECT * FROM dh_meta').get();
      raw.exec("CREATE TRIGGER cleanup_fault BEFORE UPDATE ON dh_memory_locator BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.removeSharedMemory(repair,'plan',independentDerived).kind,'rejected');
      raw.exec('DROP TRIGGER cleanup_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory WHERE memory_id=?').get(independentDerived.id),beforeCleanup);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),beforeCleanupMeta);
      const beforeCleanupBytes=measured();
      take(store.removeSharedMemory(repair,'plan',independentDerived));
      const afterCleanup=raw.prepare('SELECT status,value FROM dh_memory WHERE memory_id=?').get(independentDerived.id);
      assert.equal(afterCleanup?.status,'revoked');assert.equal(afterCleanup?.value,null);
      const cleanupRef={...independentDerived,revision:independentDerived.revision+1};
      assert.equal(take(store.metadataSharedMemory(repair,'plan',cleanupRef)).status,'revoked');
      assert.equal(store.metadataSharedMemory(repair,'plan',independentDerived).kind,'rejected');
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-Number(beforeCleanupMeta?.logical_payload_bytes),measured()-beforeCleanupBytes);
      assert.deepEqual(take(store.querySharedMemory(repair,'plan',{scope:other,limit:4,maxExamined:4})).records.map(v=>v.value),[d]);
      assert.equal(store.captureSharedMemory(repair,'plan',other,{...candidate('repair',other,d2),origin:'derived',sources:[independent]}).kind,'rejected');
      take(store.configureLimits(1,{maxDependencyEdges:4000}));known=store.identity;
      const rebuilt=take(store.captureSharedMemory(repair,'plan',other,{...candidate('repair',other,d2),origin:'derived',sources:[independent]}));
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',rebuilt)),d2);
      assert.equal(store.captureSharedMemory(repair,'plan',other,{...candidate('repair',other,d),origin:'derived',sources:[independentDerived]}).kind,'rejected');
      take(store.close());store=take(DurableClientStore.open(options,'open-known'));
      assert.equal(store.readSharedMemory(repair,'plan',independentDerived).kind,'rejected');
      assert.deepEqual(take(store.readSharedMemory(repair,'plan',rebuilt)),d2);
      // 独立的多来源菱形图：两个不同来源、共享祖先、次要来源权限/有效性与原子闭包。
      const multi:MemoryScope={kind:'user',id:'multi'};
      const firstCandidate=candidate('catalog',multi,31n);
      const secondCandidate:MemoryCandidate<bigint>={...candidate('catalog',multi,7n),provenance:[{sourceId:'catalog-confirmed',revision:'secondary',scope:multi,validUntil:1500}]};
      const first=take(store.captureSharedMemory(catalog,'plan',multi,firstCandidate));
      const second=take(store.captureSharedMemory(catalog,'plan',multi,secondCandidate));
      const provenance=[...firstCandidate.provenance,...secondCandidate.provenance];
      const left=take(store.captureSharedMemory(catalog,'plan',multi,{...firstCandidate,value:62n,origin:'derived',sources:[first]}));
      const rightCandidate:MemoryCandidate<bigint>={...firstCandidate,value:38n,origin:'derived',sources:[first,second],provenance};
      assert.equal(store.captureSharedMemory(catalog,'plan',multi,{...rightCandidate,provenance:firstCandidate.provenance}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',multi,{...rightCandidate,provenance:[...provenance,...provenance]}).kind,'rejected');
      assert.equal(store.captureSharedMemory(catalog,'plan',multi,{...rightCandidate,sources:[first,{...second,revision:1}]}).kind,'rejected');
      const multiBefore=raw.prepare('SELECT * FROM dh_meta').get();
      const multiRows=raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all();
      const secondLocator=String(raw.prepare('SELECT locator_key FROM dh_memory_locator WHERE shared_id=?').get(second.id)?.locator_key);
      raw.exec("CREATE TRIGGER second_edge_fault BEFORE INSERT ON dh_memory_dependency WHEN NEW.source_key='"+secondLocator+"' BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.captureSharedMemory(catalog,'plan',multi,rightCandidate).kind,'rejected');
      raw.exec('DROP TRIGGER second_edge_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),multiBefore);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all(),multiRows);
      const right=take(store.captureSharedMemory(catalog,'plan',multi,rightCandidate));
      const joined=take(store.captureSharedMemory(catalog,'plan',multi,{...rightCandidate,value:100n,sources:[left,right]}));
      assert.equal(take(store.readSharedMemory(catalog,'plan',joined)),100n);
      const joinedView=take(store.metadataSharedMemory(catalog,'plan',joined));
      assert.deepEqual(joinedView.provenance,provenance);
      assert.equal(joinedView.validUntil,1500);
      const joinRecord=take(store.querySharedMemory(catalog,'plan',{scope:multi,limit:5,maxExamined:5})).records.find(v=>v.ref.id===joined.id);
      assert.deepEqual(joinRecord?.sources,[left,right]);
      secondaryCurrent=false;
      assert.equal(store.readSharedMemory(catalog,'plan',joined).kind,'rejected');
      assert.equal(store.readSharedMemory(catalog,'plan',right).kind,'rejected');
      assert.equal(take(store.readSharedMemory(catalog,'plan',left)),62n);
      secondaryCurrent=true;
      const rightKey=String(raw.prepare('SELECT locator_key FROM dh_memory_locator WHERE shared_id=?').get(right.id)?.locator_key);
      const missingEdge=raw.prepare('SELECT * FROM dh_memory_dependency WHERE dependent_key=? AND source_key=?').get(rightKey,secondLocator);
      assert.ok(missingEdge);
      raw.prepare('DELETE FROM dh_memory_dependency WHERE dependent_key=? AND source_key=?').run(rightKey,secondLocator);
      assert.equal(store.readSharedMemory(catalog,'plan',joined).kind,'rejected');
      raw.prepare('INSERT INTO dh_memory_dependency VALUES(?,?,?,?)').run(missingEdge.dependent_key,missingEdge.source_key,missingEdge.source_revision,missingEdge.source_generation);
      assert.equal(take(store.readSharedMemory(catalog,'plan',joined)),100n);
      const extraKey=String(raw.prepare('SELECT locator_key FROM dh_memory_locator WHERE shared_id=?').get(left.id)?.locator_key);
      raw.prepare('INSERT INTO dh_memory_dependency VALUES(?,?,?,?)').run(rightKey,extraKey,left.revision,missingEdge.source_generation);
      assert.equal(store.readSharedMemory(catalog,'plan',joined).kind,'rejected');
      raw.prepare('DELETE FROM dh_memory_dependency WHERE dependent_key=? AND source_key=?').run(rightKey,extraKey);
      const beforeGraph=raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all(),beforeGraphMeta=raw.prepare('SELECT * FROM dh_meta').get();
      raw.exec("CREATE TRIGGER diamond_fault BEFORE UPDATE ON dh_memory WHEN OLD.status='confirmed' BEGIN SELECT RAISE(ABORT,'fixture'); END");
      assert.equal(store.revokeSharedMemory(catalog,'plan',first).kind,'rejected');
      raw.exec('DROP TRIGGER diamond_fault');
      assert.deepEqual(raw.prepare('SELECT * FROM dh_memory ORDER BY memory_id').all(),beforeGraph);
      assert.deepEqual(raw.prepare('SELECT * FROM dh_meta').get(),beforeGraphMeta);
      const graphBytes=measured();
      take(store.revokeSharedMemory(catalog,'plan',first));
      for (const ref of [left,right,joined]){
        assert.equal(store.readSharedMemory(catalog,'plan',ref).kind,'rejected');
        assert.equal(take(store.metadataSharedMemory(catalog,'plan',{...ref,revision:ref.revision+1})).status,'invalidated');
        const row=raw.prepare('SELECT status,revision,value FROM dh_memory WHERE memory_id=?').get(ref.id);
        assert.equal(row?.revision,ref.revision+1);assert.equal(row?.value,null);
      }
      assert.equal(take(store.readSharedMemory(catalog,'plan',second)),7n);
      assert.equal(Number(raw.prepare('SELECT logical_payload_bytes FROM dh_meta').get()?.logical_payload_bytes)-Number(beforeGraphMeta?.logical_payload_bytes),measured()-graphBytes);
      now=2000;
      assert.equal(store.readSharedMemory(catalog,'plan',next2).kind,'rejected');
    } finally {raw.close();}
  } finally {peer?.close();store?.close();rmSync(dir,{recursive:true,force:true});}
});
