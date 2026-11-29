import { constants } from 'node:buffer';
import { closeSync, lstatSync, openSync, realpathSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { types } from 'node:util';
import { SQLiteDatabaseError, SQLiteDatabaseElement } from './standard-sqlite.js';
import type { SQLiteTransaction } from './standard-sqlite.js';
import { accepted, rejected, canonicalPolicy, policyDigest, decodePolicy, resolveDurableLimits, durableConnectionOptions, durableSQLiteLength, setDurableBusyTimeout } from './durable-contract.js';
import type { AccessRequest, DurableReply, DurableStoreLimits, EffectiveStorePolicy, KnownStoreIdentity, StoreOptions, DurableWorkflowDefinition } from './durable-contract.js';
import { inspectRebindManifest, bindDurableDefinition } from './durable-codec.js';
import type { BoundDefinition } from './durable-codec.js';
import { DURABLE_SCHEMA_VERSION, installDurableSchema, verifyDurableSchema, installDurableDefinition, durableDefinitionTable, durableDefinitionSql } from './durable-schema.js';

type Mode = 'create-new' | 'open-known';
interface Metadata {
  readonly store_id: string;
  readonly namespace: string;
  readonly manifest_digest: string;
  readonly schema_version: number;
  readonly generation: number;
  readonly policy_revision: number;
  readonly policy_digest: string;
  readonly policy_json: string;
  readonly logical_payload_bytes: number;
  readonly subject_count: number;
}
const seal = Symbol('durable-store');
const metaSql = 'SELECT store_id,namespace,manifest_digest,schema_version,generation,policy_revision,policy_digest,policy_json,logical_payload_bytes,subject_count FROM dh_meta WHERE singleton=1 AND length(CAST(policy_json AS BLOB))<=8192 AND length(CAST(store_id AS BLOB))<=8192 AND length(CAST(namespace AS BLOB))<=8192 AND length(manifest_digest)=64 AND length(policy_digest)=64';

function failure<T>(error: unknown): DurableReply<T> {
  if (error instanceof SQLiteDatabaseError) {
    if (error.code==='COMMIT_UNKNOWN' || error.code==='ROLLBACK_FAILED') return {kind:'unknown',code:'COMMIT_UNKNOWN'};
    if (error.code==='BUSY' || error.code==='LOCKED') return rejected('STORE_BUSY');
    if (error.code==='AUTH') return rejected('STORE_UNADMITTED');
    if (error.code==='CONSTRAINT' || error.code==='SQL') return rejected('STORE_CORRUPT');
  }
  return rejected('STORE_IO');
}
function identifier(value: unknown, max:number): value is string {
  return typeof value==='string' && value.trim().length>0 && !value.includes('\0') && Buffer.byteLength(value)<=max;
}
function natural(value: unknown): value is number {
  return typeof value==='number' && Number.isSafeInteger(value) && value>=0;
}
function trustedDecision(call:()=>unknown):boolean {
  try {
    const result=call();
    if (types.isPromise(result)) {
      void Promise.prototype.then.call(result,undefined,()=>undefined);
      return false;
    }
    if (!result || typeof result!=='object' || types.isProxy(result)) return false;
    const kind=Object.getOwnPropertyDescriptor(result,'kind');
    return !!kind && 'value' in kind && kind.value==='accepted';
  } catch {return false;}
}
function allowed(options: StoreOptions, action: AccessRequest['action'],runId?:string): boolean {
  return trustedDecision(()=>options.policy.authorize({action,scope:{kind:'app',id:options.namespace},...(runId?{runId}:{})}));
}
function trustedOptions(options:StoreOptions): StoreOptions | undefined {
  if (!options || typeof options!=='object' || types.isProxy(options)) return undefined;
  const proto:unknown=Object.getPrototypeOf(options);
  if (proto!==Object.prototype && proto!==null) return undefined;
  for (const key of Reflect.ownKeys(options)) {
    if (typeof key!=='string' || !['path','namespace','storeId','policy','limits','declarations'].includes(key)) return undefined;
    const d=Object.getOwnPropertyDescriptor(options,key);
    if (!d || !('value' in d) || !d.enumerable) return undefined;
  }
  const policy=options.policy;
  if (!policy || typeof policy!=='object' || types.isProxy(policy)) return undefined;
  const methods=['authorize','currentOwner','confirmContinuity','trustedNow','verifyCurrentness','confirmExclusiveMaintenance','confirmFormerStopped'] as const;
  for (const key of methods) {
    const d=Object.getOwnPropertyDescriptor(policy,key);
    if (!d || !('value' in d) || typeof d.value!=='function' || types.isProxy(d.value)) return undefined;
    if (key!=='verifyCurrentness' && types.isAsyncFunction(d.value)) return undefined;
  }
  // 受信 Host 可通过闭包读取当前授权；对象上的替换不能改变已绑定的函数。
  return Object.freeze({...options,policy:Object.freeze({
    authorize:policy.authorize,currentOwner:policy.currentOwner,confirmContinuity:policy.confirmContinuity,
    trustedNow:policy.trustedNow,verifyCurrentness:policy.verifyCurrentness,
    confirmExclusiveMaintenance:policy.confirmExclusiveMaintenance,confirmFormerStopped:policy.confirmFormerStopped,
  })});
}
function storagePath(path:string, mode:Mode):string {
  if (!identifier(path,8192)) throw Error('DH_DURABLE_STORE_PATH');
  if (path===':memory:') {
    if (mode!=='create-new') throw Error('DH_DURABLE_STORE_PATH');
    return path;
  }
  const absolute=resolve(path);
  const canonical=join(realpathSync(dirname(absolute)),basename(absolute));
  if (mode==='open-known') {
    const st=lstatSync(canonical);
    if (!st.isFile() || st.isSymbolicLink() || st.nlink!==1) throw Error('DH_DURABLE_STORE_PATH');
  }
  return canonical;
}
function reserveFile(path:string):void {
  if (path===':memory:') return;
  for (const suffix of ['-wal','-shm','-journal']) {
    try {
      lstatSync(path+suffix);
      throw Error('DH_DURABLE_EXISTING_SIDECAR');
    } catch (error) {
      if ((error as NodeJS.ErrnoException|null)?.code!=='ENOENT') throw error;
    }
  }
  closeSync(openSync(path,'wx',0o600));
}
function safeFamily(path:string):boolean {
  if (path===':memory:') return true;
  for (const name of [path,path+'-wal',path+'-shm',path+'-journal']) {
    try {
      const info=lstatSync(name);
      if (!info.isFile() || info.isSymbolicLink() || info.nlink!==1) return false;
    } catch (error) {
      if (name===path || (error as NodeJS.ErrnoException|null)?.code!=='ENOENT') return false;
    }
  }
  return true;
}
function fileFamilyBytes(path:string,limits:DurableStoreLimits): boolean {
  if (path===':memory:') return true;
  let total=0,files=0;
  for (const name of [path,path+'-wal',path+'-shm',path+'-journal']) {
    try {
      const info=lstatSync(name);
      if (!info.isFile() || info.isSymbolicLink() || !natural(info.size)) return false;
      if (info.size>limits.maxPhysicalBytes-total) return false;
      total+=info.size;files++;
    } catch (error) {
      if (name===path || (error as NodeJS.ErrnoException | null)?.code!=='ENOENT') return false;
    }
  }
  return files<=limits.maxManagedFiles;
}

/** 按真实驱动长度、Node 字符串/缓冲区以及完整行预算验证配置表示范围。 */
function providerSupports(db:SQLiteDatabaseElement,limits:DurableStoreLimits):boolean {
  const provider=durableSQLiteLength(db);
  const rowEnvelope=32*limits.maxKeyBytes+16384;
  const row=limits.maxCheckpointBytes+limits.maxLocalMemoryBytes+rowEnvelope;
  return natural(provider) && natural(rowEnvelope) && natural(row) && row<=provider &&
    limits.maxRecordBytes<=provider-rowEnvelope && limits.maxCheckpointBytes<=constants.MAX_STRING_LENGTH &&
    limits.maxLocalMemoryBytes<=constants.MAX_LENGTH && limits.maxRecordBytes<=constants.MAX_STRING_LENGTH;
}
function metadata(tx:SQLiteTransaction):Metadata|undefined {
  return tx.get<Metadata>(metaSql,[]);
}
function identityFor(row:Metadata,path:string):KnownStoreIdentity {
  return Object.freeze({storeId:row.store_id,namespace:row.namespace,path,generation:row.generation,
    manifestDigest:row.manifest_digest,policyRevision:row.policy_revision,policyDigest:row.policy_digest});
}
function validMetadata(row:Metadata|undefined,options:StoreOptions):row is Metadata {
  return !!row && row.store_id===options.storeId && row.namespace===options.namespace &&
    row.schema_version===DURABLE_SCHEMA_VERSION && natural(row.generation) && natural(row.policy_revision) &&
    natural(row.logical_payload_bytes) && natural(row.subject_count) &&
    /^[0-9a-f]{64}$/.test(row.manifest_digest) && /^[0-9a-f]{64}$/.test(row.policy_digest);
}

/** 内部客户端存储生命周期。公开 Element 及执行能力在 T01d 接入，不暴露任意 SQL。 */
export class DurableClientStore {
  #closed=false;
  readonly #options:StoreOptions;
  readonly #db:SQLiteDatabaseElement;
  #identity:KnownStoreIdentity;
  #effective:EffectiveStorePolicy;
  get identity():KnownStoreIdentity {return this.#identity;}
  private constructor(
    token:symbol, options:StoreOptions, db:SQLiteDatabaseElement,
    identity:KnownStoreIdentity, effective:EffectiveStorePolicy,
  ) {
    if (token!==seal) throw Error('DH_DURABLE_STORE_UNADMITTED');
    this.#options=options;this.#db=db;this.#identity=identity;this.#effective=effective;
  }

  static open(input:StoreOptions,mode:Mode):DurableReply<DurableClientStore> {
    let db:SQLiteDatabaseElement|undefined;
    let delivered=false;
    try {
      const options=trustedOptions(input);
      if (!options || (mode!=='create-new' && mode!=='open-known') ||
          !identifier(options.storeId,8192) || !identifier(options.namespace,8192)) return rejected('INVALID_DEFINITION');
      const proposed=resolveDurableLimits(options.limits);
      if (proposed.kind!=='accepted') return proposed;
      if (!allowed(options,mode==='create-new'?'create':'read')) return rejected('SCOPE_DENIED');
      if (mode==='create-new') {
        const declaration=inspectRebindManifest(options.declarations,proposed.value);
        if (declaration.kind!=='accepted') return declaration;
      }
      const path=storagePath(options.path,mode);
      if (mode==='create-new') reserveFile(path);
      if (!safeFamily(path)) return rejected('STORE_UNADMITTED');
      db=new SQLiteDatabaseElement(path,durableConnectionOptions(mode,proposed.value.busyTimeoutMs));
      if (mode==='create-new') {
        const p=proposed.value;
        if (!providerSupports(db,p) || !identifier(options.storeId,p.maxKeyBytes) || !identifier(options.namespace,p.maxKeyBytes) ||
            !fileFamilyBytes(path,p)) return rejected('BOUND_EXCEEDED');
        const manifest=inspectRebindManifest(options.declarations,p);
        if (manifest.kind!=='accepted') return manifest;
        const json=canonicalPolicy(p),digest=policyDigest(p);
        const bytes=Buffer.byteLength(json)+Buffer.byteLength(digest)+Buffer.byteLength(manifest.value)+
          Buffer.byteLength(options.storeId)+Buffer.byteLength(options.namespace);
        if (bytes>p.maxPayloadBytes) return rejected('BOUND_EXCEEDED');
        db.transaction(tx=>{
          installDurableSchema(tx);
          tx.run('INSERT INTO dh_meta(singleton,store_id,namespace,manifest_digest,schema_version,generation,logical_payload_bytes,policy_revision,policy_digest,policy_json) VALUES(1,?,?,?,?,0,?,0,?,?)',
            [options.storeId,options.namespace,manifest.value,DURABLE_SCHEMA_VERSION,bytes,digest,json]);
        });
      }
      const row=db.transaction(tx=>metadata(tx));
      if (!validMetadata(row,options)) return rejected('STORE_UNADMITTED');
      const limits=decodePolicy(row.policy_json,row.policy_digest);
      if (limits.kind!=='accepted') return limits;
      if (!providerSupports(db,limits.value) || !identifier(options.storeId,limits.value.maxKeyBytes) ||
          !identifier(options.namespace,limits.value.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
      if (mode==='open-known' && options.limits!==undefined && policyDigest(proposed.value)!==row.policy_digest) return rejected('PIN_MISMATCH');
      const manifest=inspectRebindManifest(options.declarations,limits.value);
      if (manifest.kind!=='accepted' || manifest.value!==row.manifest_digest) return rejected('PIN_MISMATCH');
      const id=identityFor(row,path);
      if (mode==='open-known' && !trustedDecision(()=>options.policy.confirmContinuity(id))) return rejected('RESTORE_UNPROVEN');
      setDurableBusyTimeout(db,limits.value.busyTimeoutMs);
      const verified=db.transaction(tx=>{
        const current=metadata(tx);
        return validMetadata(current,options) && current.policy_revision===row.policy_revision &&
          current.policy_digest===row.policy_digest && current.generation===row.generation &&
          current.manifest_digest===row.manifest_digest &&
          tx.get<{n:number}>('SELECT count(*) AS n FROM dh_restore_manifest',[])?.n===0 &&
          verifyDurableSchema(tx,limits.value.maxStageSubjects);
      });
      if (!verified || !allowed(options,mode==='create-new'?'create':'read')) return rejected('STORE_UNADMITTED');
      if (mode==='create-new' && !fileFamilyBytes(path,limits.value)) return rejected('BOUND_EXCEEDED');
      // 已有超限数据不删除；后续写入门禁负责拒绝增长。
      const effective=Object.freeze({revision:row.policy_revision,digest:row.policy_digest,limits:limits.value});
      const store=new DurableClientStore(seal,options,db,id,effective);
      delivered=true;
      return accepted(store);
    } catch (error) {return failure(error);}
    finally {if (!delivered) try{db?.close();}catch{ /* 保留初始失败；不会删除或重建存储。 */ }}
  }

  #current(row:Metadata|undefined):row is Metadata {
    return validMetadata(row,this.#options) && row.generation===this.#identity.generation &&
      row.manifest_digest===this.#identity.manifestDigest && row.policy_revision===this.#effective.revision &&
      row.policy_digest===this.#effective.digest && row.policy_json===canonicalPolicy(this.#effective.limits);
  }
  inspectLimits():DurableReply<EffectiveStorePolicy> {
    if (this.#closed) return rejected('STORE_UNADMITTED');
    if (!allowed(this.#options,'read')) return rejected('SCOPE_DENIED');
    try {
      const row=this.#db.transaction(tx=>metadata(tx));
      if (!this.#current(row)) return rejected('REVISION_CONFLICT');
      return accepted(this.#effective);
    } catch (error) {return failure(error);}
  }

  /** 只允许受信应用在明确独占维护期间变更当前策略；旧 Run 快照不得改写。 */
  configureLimits(expectedRevision:number, overrides:Readonly<Partial<DurableStoreLimits>>):DurableReply<EffectiveStorePolicy> {
    if (this.#closed) return rejected('STORE_UNADMITTED');
    if (!natural(expectedRevision) || expectedRevision!==this.#effective.revision) return rejected('REVISION_CONFLICT');
    if (!allowed(this.#options,'configure-limits')) return rejected('SCOPE_DENIED');
    if (!trustedDecision(()=>this.#options.policy.confirmContinuity(this.#identity))) return rejected('RESTORE_UNPROVEN');
    if (!trustedDecision(()=>this.#options.policy.confirmExclusiveMaintenance(this.#identity))) return rejected('OWNER_UNPROVEN');
    const next=resolveDurableLimits(overrides,this.#effective.limits,'store');
    if (next.kind!=='accepted') return next;
    try {
      if (!providerSupports(this.#db,next.value)) return rejected('BOUND_EXCEEDED');
      const manifest=inspectRebindManifest(this.#options.declarations,next.value);
      if (manifest.kind!=='accepted' || manifest.value!==this.#identity.manifestDigest) return rejected('PIN_MISMATCH');
      const json=canonicalPolicy(next.value),digest=policyDigest(next.value);
      const result=this.#db.transaction(tx=>{
        const row=metadata(tx);
        if (!this.#current(row) || row.policy_revision!==expectedRevision) return rejected<EffectiveStorePolicy>('REVISION_CONFLICT');
        if (!allowed(this.#options,'configure-limits')) return rejected<EffectiveStorePolicy>('SCOPE_DENIED');
        if (digest===row.policy_digest && json===row.policy_json) return accepted(this.#effective);
        const bytes=row.logical_payload_bytes+Buffer.byteLength(json)-Buffer.byteLength(row.policy_json);
        if (!natural(bytes) || !natural(row.policy_revision+1)) return rejected<EffectiveStorePolicy>('BOUND_EXCEEDED');
        // 限额下调允许超占用；不删除任何业务状态、未决操作、历史策略或 Run 预算。
        const changed=tx.run('UPDATE dh_meta SET policy_revision=policy_revision+1,policy_digest=?,policy_json=?,logical_payload_bytes=? WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
          [digest,json,bytes,row.policy_revision,row.policy_digest]).changes;
        if (changed!==1) return rejected<EffectiveStorePolicy>('REVISION_CONFLICT');
        return accepted(Object.freeze({revision:row.policy_revision+1,digest,limits:next.value}));
      });
      if (result.kind!=='accepted') return result;
      this.#effective=result.value;
      this.#identity=Object.freeze({...this.#identity,policyRevision:result.value.revision,policyDigest:result.value.digest});
      try {setDurableBusyTimeout(this.#db,result.value.limits.busyTimeoutMs);}
      catch {this.close();return {kind:'unknown',code:'STORE_IO'};}
      return result;
    } catch (error) {return failure(error);}
  }

  /** 实际绑定与定义表的注册共用同一连接；旧定义身份不会被静默替换。 */
  bind<I,M extends object,S,O,C extends string>(
    definition:DurableWorkflowDefinition<I,M,S,O,C>,
  ):DurableReply<BoundDefinition<I,M,S,O,C>> {
    if (this.#closed) return rejected('STORE_UNADMITTED');
    if (!allowed(this.#options,'read')) return rejected('SCOPE_DENIED');
    const policy=this.#effective;
    const bound=bindDurableDefinition(definition,this.#options.declarations,policy.limits);
    if (bound.kind!=='accepted') return bound;
    const b=bound.value,pin=b.pin;
    try {
      return this.#db.transaction(tx=>{
        const meta=metadata(tx);
        if (!this.#current(meta) || this.#effective!==policy) return rejected<BoundDefinition<I,M,S,O,C>>('REVISION_CONFLICT');
        if (!allowed(this.#options,'read') || !b.current()) return rejected<BoundDefinition<I,M,S,O,C>>('PIN_MISMATCH');
        const key=b.key,table=durableDefinitionTable(key);
        const row=tx.get<{def_key:string;pin_digest:string;package_id:string;package_digest:string;definition_id:string;definition_version:string;schema_version:number;codec_manifest:string;physical_name:string}>(
          'SELECT def_key,pin_digest,package_id,package_digest,definition_id,definition_version,schema_version,codec_manifest,physical_name FROM dh_definitions WHERE def_key=?',[key]);
        if (row) {
          const actual=tx.get<{sql:string}>('SELECT sql FROM sqlite_schema WHERE type=? AND name=?',['table',table]);
          return row.pin_digest===key && row.package_id===pin.packageId && row.package_digest===pin.packageDigest &&
            row.definition_id===pin.definitionId && row.definition_version===pin.version && row.schema_version===pin.schemaVersion &&
            row.codec_manifest===pin.codecManifestDigest && row.physical_name===table && actual?.sql===durableDefinitionSql(key)
            ?bound:rejected<BoundDefinition<I,M,S,O,C>>('PIN_MISMATCH');
        }
        if (!allowed(this.#options,'create')) return rejected<BoundDefinition<I,M,S,O,C>>('SCOPE_DENIED');
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_definitions LIMIT ?)',[policy.limits.maxStageSubjects])?.n;
        if (count===undefined || count>=policy.limits.maxStageSubjects || !fileFamilyBytes(this.#identity.path,policy.limits)) {
          return rejected<BoundDefinition<I,M,S,O,C>>('BOUND_EXCEEDED');
        }
        const previous=tx.get<{def_key:string}>('SELECT def_key FROM dh_definitions WHERE package_id=? AND definition_id=? AND definition_version=? LIMIT 1',
          [pin.packageId,pin.definitionId,pin.version]);
        if (previous) return rejected<BoundDefinition<I,M,S,O,C>>('PIN_MISMATCH');
        const fields=[key,key,pin.packageId,pin.packageDigest,pin.definitionId,pin.version,pin.schemaVersion,pin.codecManifestDigest,table] as const;
        const bytes=fields.reduce<number>((sum,v)=>sum+Buffer.byteLength(String(v)),meta.logical_payload_bytes);
        if (!natural(bytes) || bytes>policy.limits.maxPayloadBytes) return rejected<BoundDefinition<I,M,S,O,C>>('BOUND_EXCEEDED');
        installDurableDefinition(tx,key);
        tx.run('INSERT INTO dh_definitions VALUES(?,?,?,?,?,?,?,?,?)',fields);
        const changed=tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
          [bytes,policy.revision,policy.digest]).changes;
        if (changed!==1) throw Error('DH_DURABLE_BIND_CONFLICT');
        return bound;
      });
    } catch (error) {return failure(error);}
  }

  close():DurableReply<void> {
    if (this.#closed) return accepted(undefined);
    try {this.#db.close();this.#closed=true;return accepted(undefined);}
    catch (error) {return failure(error);}
  }
}
