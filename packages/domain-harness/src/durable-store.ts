import { attachMemoryContext, projectMemoryRecords } from './workflow-memory-context.js';
import type { ContextProjection, MemorySelection } from './workflow-memory-context.js';
import { artifactIdentity, attachDurableArtifacts } from './durable-artifact.js';
import { attachDurableOperations, operationIntent, classifyOperation, operationUnknown } from './durable-operation.js';
import type { OperationIntent } from './durable-operation.js';
import { lookupSlotByToken } from './durable-codec.js';
import { capabilityData } from './workflow-capabilities.js';
import type { NativeRegionProjection } from './workflow-region.js';
import { constants } from 'node:buffer';
import { randomUUID } from 'node:crypto';
import { allocateNativeRootId, ManagedRuntime, snapshotControl, managedFailure, snapshotOutcome } from './workflow-managed-runtime.js';
import { WorkflowResourceLedger } from './workflow-resource-control.js';
import { runDeclaredWorkflowRegion } from './workflow-region.js';
import { createAdmissionBoundSession, borrowActorScope, borrowDeclaredChildScope, executeDeclaredActorStage, executeDeclaredRegion, guardLiveMemory } from './native-workflow-composition.js';
import { createLiveWorkflowMemory } from './durable-workflow.js';
import type { NativeWorkflowContext, StandardWorkflowSession } from './native-workflow-composition.js';
import type { FixedNodeChargeSpec, RegionOperationChargeSpec } from './workflow-managed-runtime.js';
import type { ResourceCharge } from './workflow-resource-control.js';
import { closeSync, lstatSync, openSync, realpathSync } from 'node:fs';
import { basename, dirname, join, resolve } from 'node:path';
import { types } from 'node:util';
import { SQLiteDatabaseError, SQLiteDatabaseElement } from './standard-sqlite.js';
import type { SQLiteTransaction, SQLiteNonThenable } from './standard-sqlite.js';
import { accepted, rejected, canonicalPolicy, policyDigest, decodePolicy, resolveDurableLimits, intersectDurableLimits, durableConnectionOptions, durableSQLiteLength, durableSQLiteGeometry, setDurableBusyTimeout, snapshotDefinitionPin, definitionPinDigest } from './durable-contract.js';
import type { AccessRequest, DurableReply, DurableStoreLimits, EffectiveStorePolicy, KnownStoreIdentity, StoreOptions, DurableWorkflowDefinition, RunView, DefinitionPin, RunPage, MemoryCandidate, MemoryRef, MemoryField, MemoryMetadata, MemoryQuery, MemoryPage, MemoryRecord, MemoryDomain, MemoryScope, TrustedTime, DurableRebindManifest, PersistentActor, PersistentChild, PersistentRegion, DurableExecutionContext, WorkflowMemoryAccess, DurableResultView, OperationAdapter, ArtifactReference, OperationObservation, OperationReadback, WaitEvent, WaitSource, WaitSpec, PendingWaitView, DueWaitPage, DueWaitView, AcceptedWaitInput, ControlAction } from './durable-contract.js';
import type { StandardJsonValue } from './standard-files.js';
import { inspectRebindManifest, memoryOnlyManifest, bindDurableDefinition, canonicalDurableJson, registeredMemoryDomain, lookupRegisteredMemoryDomain, decodeDurableValue, encodeDurableValue, lookupOccurrenceDeclaration, durableDigest, registeredOperationAdapter, lookupOperationAdapter, registeredWaitSource, lookupWaitSource } from './durable-codec.js';
import { waitSelect, waitEventSelect, waitIdentity, canonicalWaitSpec, pendingWaitView, waitEventDigest, waitClosure, waitCheckpointRevision, acceptedWaitPayload } from './durable-wait.js';
import type { WaitRow, WaitEventRow } from './durable-wait.js';
import type { BoundDefinition } from './durable-codec.js';
import { currentOwner, currentTrustedTime, prepareRunIdentity, prepareNativeRoot, initializeRun, runView } from './durable-run.js';
import type { RunRow, RunIdentity } from './durable-run.js';
import { decodeRootCheckpoint, decodeRootCheckpointProjection, encodeRootCheckpoint, encodeOccurrenceOutputProjection, validateCheckpointProjection, initialRootOccurrence, validatePendingClosure, preparePendingOccurrence, prepareInitialRegionProjection, encodeSlotProjection, validateRegionProjection, encodeTerminalResultProjection, decodeTerminalResultProjection } from './durable-checkpoint.js';
import type { RootCheckpointState, PendingOccurrenceRequest, PendingOccurrence, TerminalResultProjection, OccurrenceData } from './durable-checkpoint.js';
import { requireDurableCapacity, DurableCapacityError, logicalBytes } from './durable-storage-budget.js';
import { localMemoryRef, localMemoryLocator, decodeLocalMemoryPayload, inspectLocalMemoryEntry, currentLocalMemory, memoryExpiry, snapshotLocalMemoryQuery, snapshotSharedMemoryQuery, sharedMemoryRef, sharedMemoryLocator, prepareDirectMemoryEntry, inspectDirectMemoryEntry, derivedMemorySources, mergeMemoryProvenance, revalidateMemoryValue, memoryFactDigest, memoryRetiredDigests, retireMemoryFact } from './workflow-memory.js';
import type { LocalMemoryIdentity, LocalMemoryPayload, LocalMemoryEntry } from './workflow-memory.js';
import { ownerEncoding, readOwner, validateRunClock, readRootAdmissionLedger, prepareRootAdmission, prepareRootRecovery, prepareRootSettlement, prepareRootCall, prepareRootNode, prepareNodeSettlement, prepareActorEntry, prepareLiveRegion, prepareLiveChild, hasOpenChildChain, encodeChildResult, matchesSafeCheckpoint, matchesSafeHistory, interruptedOccurrences, settledAdmission } from './durable-admission.js';
import type { ChildBudget, OperationRecoverySeal } from './durable-admission.js';
import { DURABLE_SCHEMA_VERSION, installDurableSchema, verifyDurableSchema, installDurableDefinition, durableDefinitionTable, durableDefinitionSql, durableStructuralDefinitionBound } from './durable-schema.js';

type Mode = 'create-new' | 'open-known';
type RootTerminalCandidate=Readonly<{status:'COMPLETE';output:string}>|Readonly<{status:'REJECT'|'FAILED';reason:Readonly<{code:string;message:string}>}>;
type RootTerminalPublication=Readonly<{candidate:RootTerminalCandidate;current:()=>boolean}>;
interface ArtifactRow {readonly artifact_id:string;readonly run_id:string;readonly scope_id:string;readonly occurrence_id:string;readonly resource_kind:string;readonly resource_version:string;readonly digest:string|null;readonly reference:Uint8Array}
function validArtifactRow(row:ArtifactRow,runId:string,scope:string,p:DurableStoreLimits):boolean {
  try{
    const json=Buffer.from(row.reference).toString('utf8'),identity=artifactIdentity(JSON.parse(json) as ArtifactReference,runId,scope,p);
    if(identity.kind!=='accepted'||identity.value.json!==json)return false;
    const r=identity.value.ref;
    return row.artifact_id===r.id&&row.run_id===r.runId&&row.scope_id===r.owner.id&&row.occurrence_id===r.occurrenceId&&row.resource_kind===r.resourceKind&&row.resource_version===r.version&&row.digest===(r.digest??null);
  }catch{return false;}
}
function validArtifactClosure(tx:SQLiteTransaction,runId:string,scope:string,p:DurableStoreLimits):boolean {
  const count=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_artifact WHERE run_id=?',[runId])?.n;
  if(count===undefined||count>p.maxOperationsPerRun)return false;
  if(count===0)return true;
  // 查询先限长、限量；不因其他 Run 持有引用而阻止当前 Run。
  let cursor='';
  for(let i=0;i<count;i++){
    const row=tx.get<ArtifactRow>('SELECT * FROM dh_artifact WHERE run_id=? AND artifact_id>? AND length(reference)<=? ORDER BY artifact_id LIMIT 1',[runId,cursor,p.maxRecordBytes]);
    if(!row||!validArtifactRow(row,runId,scope,p))return false;
    cursor=row.artifact_id;
  }
  return true;
}
interface OperationRow {readonly operation_id:string;readonly run_id:string;readonly scope_id:string;readonly occurrence_id:string;readonly provider_id:string;readonly resource_namespace:string;readonly conflict_key:string;readonly operation_slot:string;readonly input_digest:string;readonly state:string;readonly fence_active:number;readonly adapter_id:string;readonly adapter_pin:string;readonly descriptor_codec:string;readonly descriptor:Uint8Array;readonly descriptor_digest:string;readonly observation_revision:number;readonly observation_count:number;readonly observed_output:Uint8Array|null;readonly observation_kind:string;readonly receipt_ref:string|null;readonly delivery:string}

type RootAdmissionReceipt=Readonly<{run:RunView;admissionId:string;child?:Readonly<{budget:ChildBudget;view:RunView}>}>;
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
  readonly memory_validity_generation:number;
}
interface LocalMemoryRow {
  readonly revision:number;
  readonly memory_revision:number;
  readonly local_memory:Uint8Array;
}
interface LocalMemoryAccess<T> {
  readonly tx:SQLiteTransaction;
  readonly meta:Metadata;
  readonly row:RunRow;
  readonly local:LocalMemoryRow;
  readonly identity:LocalMemoryIdentity;
  readonly field:MemoryField<T>;
  readonly payload:LocalMemoryPayload;
  readonly limits:DurableStoreLimits;
  readonly now:number;
  readonly manifest:DurableRebindManifest;
  readonly sourceAuth:(ref:MemoryRef)=>boolean;
}
interface LocalMemoryNode {
  readonly view:MemoryMetadata;
  readonly generation:number;
  readonly locator:string;
  readonly stored:LocalMemoryPayload[string];
  readonly sources:readonly MemoryRef[];
  readonly quarantined:boolean;
}

interface MemoryInvalidationPlan {
  readonly delta:number;
  readonly quarantine:boolean;
  readonly localPayload?:LocalMemoryPayload;
  readonly apply:()=>void;
}
interface LocalMemoryCursor {
  readonly token:string;
  readonly after:string;
  readonly runId:string;
  readonly defKey:string;
  readonly fieldKey:string;
  readonly metadataOnly:boolean;
  readonly memoryRevision:number;
  readonly validityGeneration:number;
  readonly policy:EffectiveStorePolicy;
}
interface SharedMemoryCursor {
  readonly token:string;
  readonly after:string;
  readonly binding:string;
  readonly metadataOnly:boolean;
  readonly subjects:number;
  readonly bytes:number;
  readonly generation:number;
  readonly policy:EffectiveStorePolicy;
}
interface SharedMemoryEntry {
  readonly view:MemoryMetadata;
  readonly valueJson:string;
  readonly sourceJson:string;
  readonly sources:readonly MemoryRef[];
  readonly generation:number;
  readonly depth:number;
  readonly closure?:Readonly<{vertices:readonly string[];refs:readonly MemoryRef[];edges:number}>;
  readonly origin?:MemoryCandidate<unknown>['origin'];
  readonly retired:readonly string[];
  readonly quarantined?:boolean;
}
/** 高位表示保守失效纪元，低位表示当前纪元内的写入序号；不改变冻结的物理结构。 */
const memoryGenerationStride=2**32;
const memoryEpoch=(generation:number):number=>Math.floor(generation/memoryGenerationStride);
function advanceMemoryGeneration(generation:number,quarantine:boolean):number {
  return quarantine?(memoryEpoch(generation)+1)*memoryGenerationStride:generation+1;
}
type LocalMemoryPage<T>=Readonly<{records:readonly T[];examined:number;complete:boolean;nextCursor?:string}>;
const seal = Symbol('durable-store');
type StatusRow = Pick<RunRow,'run_id'|'scope_id'|'root_id'|'parent_id'|'def_key'|'revision'|'control_revision'|'epoch'|'phase'|'delivery'|'stop_intent'>;
const statusSelect='SELECT run_id,scope_id,root_id,parent_id,def_key,revision,control_revision,epoch,phase,delivery,stop_intent FROM dh_runs';
const runBounds = ' AND length(CAST(budget_json AS BLOB))<=? AND length(CAST(initial_policy_json AS BLOB))<=8192 AND (owner_incarnation IS NULL OR length(CAST(owner_incarnation AS BLOB))<=?)';
const runSelect = 'SELECT run_id,scope_id,root_id,parent_id,def_key,request_key,input_digest,revision,control_revision,epoch,owner_incarnation,phase,stop_intent,deadline_ms,last_trusted_ms,budget_json,initial_policy_revision,initial_policy_digest,initial_policy_json,delivery FROM dh_runs';
const metaSql = 'SELECT store_id,namespace,manifest_digest,schema_version,generation,policy_revision,policy_digest,policy_json,logical_payload_bytes,subject_count,memory_validity_generation FROM dh_meta WHERE singleton=1 AND length(CAST(policy_json AS BLOB))<=8192 AND length(CAST(store_id AS BLOB))<=8192 AND length(CAST(namespace AS BLOB))<=8192 AND length(manifest_digest)=64 AND length(policy_digest)=64';

function failure<T>(error: unknown): DurableReply<T> {
  if (error instanceof DurableCapacityError) return rejected('BOUND_EXCEEDED');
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
      if (!info.isFile() || info.isSymbolicLink() || info.nlink!==1 || !natural(info.size)) return false;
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
    natural(row.logical_payload_bytes) && natural(row.subject_count) && natural(row.memory_validity_generation) &&
    /^[0-9a-f]{64}$/.test(row.manifest_digest) && /^[0-9a-f]{64}$/.test(row.policy_digest);
}

/** 同步短操作的合作式时间门禁。不能抢占可信回调、SQLite 提交或 OS IO。 */
function timeGate(start:number,limit:number):void {
  if (performance.now()-start>=limit) throw new DurableCapacityError();
}

/** 内部客户端存储生命周期。公开 Element 及执行能力在 T01d 接入，不暴露任意 SQL。 */
export class DurableClientStore {
  #closed=false;
  #creating=false;
  readonly #bindings=new WeakMap<object,EffectiveStorePolicy>();
  readonly #memoryTargets=new Map<string,Readonly<{policy:EffectiveStorePolicy;manifest:DurableRebindManifest;current:()=>boolean;definitionId:string;limits:DurableStoreLimits;field:(key:string)=>MemoryField<unknown>|undefined}>>();
  #memoryCursor:LocalMemoryCursor|undefined;
  #memoryClock:TrustedTime|undefined;
  #sharedCursor:SharedMemoryCursor|undefined;
  #pageCursor:Readonly<{token:string;after:string;policy:EffectiveStorePolicy}>|undefined;
  #dueCursor:Readonly<{token:string;due:number;id:string;policy:EffectiveStorePolicy}>|undefined;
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
    const started=performance.now();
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
      if (mode==='create-new') {
        const p=proposed.value;
        // 先验证实际同一驱动的表示范围；非法配置不能占用目标路径。
        // 不删除任何已存在、已初始化或归属不明的文件。
        if (!identifier(options.storeId,p.maxKeyBytes)||!identifier(options.namespace,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
        if (path!==':memory:') {
          const probe=new SQLiteDatabaseElement(':memory:',durableConnectionOptions('create-new',p.busyTimeoutMs));
          try {if (!providerSupports(probe,p)) return rejected('BOUND_EXCEEDED');}
          finally {probe.close();}
        }
        timeGate(started,p.maintenanceMs);
        reserveFile(path);
      }
      if (!safeFamily(path)) return rejected('STORE_UNADMITTED');
      db=new SQLiteDatabaseElement(path,durableConnectionOptions(mode,proposed.value.busyTimeoutMs));
      if (mode==='create-new') {
        const p=proposed.value;
        if (!providerSupports(db,p) || !identifier(options.storeId,p.maxKeyBytes) || !identifier(options.namespace,p.maxKeyBytes) ||
            !fileFamilyBytes(path,p)) return rejected('BOUND_EXCEEDED');
        const manifest=inspectRebindManifest(options.declarations,p);
        if (manifest.kind!=='accepted') return manifest;
        const json=canonicalPolicy(p),digest=policyDigest(p);
        const bytes=logicalBytes([json,digest,manifest.value,options.storeId,options.namespace]);
        if (bytes>p.maxPayloadBytes) return rejected('BOUND_EXCEEDED');
        db.transaction(tx=>{
          timeGate(started,p.maintenanceMs);
          requireDurableCapacity(db!,path,p,bytes);
          installDurableSchema(tx);
          tx.run('INSERT INTO dh_meta(singleton,store_id,namespace,manifest_digest,schema_version,generation,logical_payload_bytes,policy_revision,policy_digest,policy_json) VALUES(1,?,?,?,?,0,?,0,?,?)',
            [options.storeId,options.namespace,manifest.value,DURABLE_SCHEMA_VERSION,bytes,digest,json]);
          requireDurableCapacity(db!,path,p,0);
          timeGate(started,p.maintenanceMs);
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
          verifyDurableSchema(tx,durableStructuralDefinitionBound(durableSQLiteGeometry(db!).pageCount,current.logical_payload_bytes),
            ()=>timeGate(started,limits.value.maintenanceMs));
      });
      if (!verified || !allowed(options,mode==='create-new'?'create':'read')) return rejected('STORE_UNADMITTED');
      if (mode==='create-new' && !fileFamilyBytes(path,limits.value)) return rejected('BOUND_EXCEEDED');
      // 已有超限数据不删除；后续写入门禁负责拒绝增长。
      const effective=Object.freeze({revision:row.policy_revision,digest:row.policy_digest,limits:limits.value});
      timeGate(started,limits.value.maintenanceMs);
      const store=new DurableClientStore(seal,options,db,id,effective);
      delivered=true;
      return accepted(store);
    } catch (error) {return failure(error);}
    finally {if (!delivered) try{db?.close();}catch{ /* 保留初始失败；不会删除或重建存储。 */ }}
  }

  #timedTx<T>(start:number,limit:number,action:(tx:SQLiteTransaction)=>T & SQLiteNonThenable<T>):T {
    timeGate(start,limit);
    return this.#db.transaction<T>(tx=>{
      timeGate(start,limit);
      const result=action(tx);
      timeGate(start,limit);
      return result;
    });
  }

  #current(row:Metadata|undefined):row is Metadata {
    return validMetadata(row,this.#options) && row.generation===this.#identity.generation &&
      row.manifest_digest===this.#identity.manifestDigest && row.policy_revision===this.#effective.revision &&
      row.policy_digest===this.#effective.digest && row.policy_json===canonicalPolicy(this.#effective.limits);
  }
  inspectLimits():DurableReply<EffectiveStorePolicy> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const started=performance.now(),timeLimit=this.#effective.limits.localOperationMs;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'read')) return rejected('SCOPE_DENIED');
      try {
        const row=this.#timedTx(started,timeLimit,tx=>allowed(this.#options,'read')?metadata(tx):undefined);
        if (!this.#current(row)) return rejected('REVISION_CONFLICT');
        return accepted(this.#effective);
      } catch (error) {return failure(error);}
    } finally {this.#creating=false;}
  }

  /** 管理入口只签发当前实际注册的领域；每次业务操作仍重新核验。 */
  admitMemoryDomain<M extends object>(domain:MemoryDomain<M>):DurableReply<MemoryDomain<M>> {
    const policy=this.inspectLimits();
    if (policy.kind!=='accepted') return policy;
    return registeredMemoryDomain(this.#options.declarations,domain,policy.value.limits);
  }

  /** 无字段参数的管理操作先安全解析引用，再由正常存储路径核验完整身份。 */
  memoryFieldKey<M extends object>(domain:MemoryDomain<M>,ref:MemoryRef):DurableReply<keyof M & string> {
    const p=this.#effective.limits;
    const canonical=canonicalDurableJson(ref,p,p.maxRecordBytes);
    if (canonical.kind!=='accepted') return canonical;
    const admitted=this.admitMemoryDomain(domain);
    if (admitted.kind!=='accepted') return admitted;
    const parsed:unknown=JSON.parse(canonical.value);
    if (!parsed||typeof parsed!=='object'||Array.isArray(parsed)) return rejected('SCOPE_DENIED');
    const field=(parsed as Record<string,unknown>).fieldKey;
    if (!identifier(field,p.maxKeyBytes)||!Object.hasOwn(domain.fields,field)) return rejected('SCOPE_DENIED');
    return accepted(field as keyof M & string);
  }

  /** 只允许受信应用在明确独占维护期间变更当前策略；旧 Run 快照不得改写。 */
  configureLimits(expectedRevision:number, overrides:Readonly<Partial<DurableStoreLimits>>):DurableReply<EffectiveStorePolicy> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const started=performance.now(),timeLimit=this.#effective.limits.maintenanceMs;
    this.#creating=true;
    try {
      if (!natural(expectedRevision) || expectedRevision!==this.#effective.revision) return rejected('REVISION_CONFLICT');
      if (!allowed(this.#options,'configure-limits')) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,this.#effective.limits.maxKeyBytes);
      if (owner.kind!=='accepted') return owner;
      if (!trustedDecision(()=>this.#options.policy.confirmContinuity(this.#identity))) return rejected('RESTORE_UNPROVEN');
      if (!trustedDecision(()=>this.#options.policy.confirmExclusiveMaintenance(this.#identity))) return rejected('OWNER_UNPROVEN');
      const next=resolveDurableLimits(overrides,this.#effective.limits,'store');
      if (next.kind!=='accepted') return next;
      try {
        if (!providerSupports(this.#db,next.value)) return rejected('BOUND_EXCEEDED');
        const manifest=inspectRebindManifest(this.#options.declarations,next.value);
        if (manifest.kind!=='accepted' || manifest.value!==this.#identity.manifestDigest) return rejected('PIN_MISMATCH');
        const json=canonicalPolicy(next.value),digest=policyDigest(next.value);
        const result=this.#timedTx(started,timeLimit,tx=>{
          const row=metadata(tx);
          if (!this.#current(row) || row.policy_revision!==expectedRevision) return rejected<EffectiveStorePolicy>('REVISION_CONFLICT');
          if (!allowed(this.#options,'configure-limits')) return rejected<EffectiveStorePolicy>('SCOPE_DENIED');
          const current=currentOwner(this.#options.policy,this.#effective.limits.maxKeyBytes);
          if (current.kind!=='accepted'||JSON.stringify(current.value)!==JSON.stringify(owner.value)) return {kind:'unknown' as const,code:'OWNER_UNPROVEN' as const};
          if (!trustedDecision(()=>this.#options.policy.confirmExclusiveMaintenance(this.#identity))) return rejected<EffectiveStorePolicy>('OWNER_UNPROVEN');
          if (digest===row.policy_digest && json===row.policy_json) return accepted(this.#effective);
          const bytes=row.logical_payload_bytes+Buffer.byteLength(json)-Buffer.byteLength(row.policy_json);
          if (!natural(bytes) || !natural(row.policy_revision+1)) return rejected<EffectiveStorePolicy>('BOUND_EXCEEDED');
          // 限额下调允许超占用；不删除任何业务状态、未决操作、历史策略或 Run 预算。
          const maintenanceLimits={...this.#effective.limits,maxPhysicalBytes:Math.max(this.#effective.limits.maxPhysicalBytes,next.value.maxPhysicalBytes),
            maxManagedFiles:Math.max(this.#effective.limits.maxManagedFiles,next.value.maxManagedFiles)};
          requireDurableCapacity(this.#db,this.#identity.path,maintenanceLimits,Math.max(0,bytes-row.logical_payload_bytes));
          const changed=tx.run('UPDATE dh_meta SET policy_revision=policy_revision+1,policy_digest=?,policy_json=?,logical_payload_bytes=? WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
            [digest,json,bytes,row.policy_revision,row.policy_digest]).changes;
          if (changed!==1) return rejected<EffectiveStorePolicy>('REVISION_CONFLICT');
          requireDurableCapacity(this.#db,this.#identity.path,maintenanceLimits,0);
          return accepted(Object.freeze({revision:row.policy_revision+1,digest,limits:next.value}));
        });
        if (result.kind!=='accepted') return result;
        if (this.#effective!==result.value) {this.#memoryTargets.clear();this.#pageCursor=undefined;this.#dueCursor=undefined;this.#memoryCursor=undefined;this.#sharedCursor=undefined;}
        this.#effective=result.value;
        this.#identity=Object.freeze({...this.#identity,policyRevision:result.value.revision,policyDigest:result.value.digest});
        try {setDurableBusyTimeout(this.#db,result.value.limits.busyTimeoutMs);}
        catch {
          this.#closed=true;this.#pageCursor=undefined;this.#dueCursor=undefined;this.#memoryCursor=undefined;this.#sharedCursor=undefined;
          try {this.#db.close();}catch{ /* 不再接纳操作，保留已提交策略。 */ }
          return {kind:'unknown',code:'STORE_IO'};
        }
        return result;
      } catch (error) {return failure(error);}
    } finally {this.#creating=false;}
  }

  /** 实际绑定与定义表的注册共用同一连接；旧定义身份不会被静默替换。 */
  bind<I,M extends object,S,O,C extends string>(
    definition:DurableWorkflowDefinition<I,M,S,O,C>,
  ):DurableReply<BoundDefinition<I,M,S,O,C>> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const started=performance.now(),timeLimit=this.#effective.limits.localOperationMs;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'read')) return rejected('SCOPE_DENIED');
      const policy=this.#effective;
      const bound=bindDurableDefinition(definition,this.#options.declarations,policy.limits);
      if (bound.kind!=='accepted') return bound;
      const b=bound.value,pin=b.pin;
      try {
        const result=this.#timedTx(started,timeLimit,tx=>{
          const meta=metadata(tx);
          if (!this.#current(meta) || this.#effective!==policy) return rejected<BoundDefinition<I,M,S,O,C>>('REVISION_CONFLICT');
          if (!allowed(this.#options,'read') || !b.current()) return rejected<BoundDefinition<I,M,S,O,C>>('PIN_MISMATCH');
          const key=b.key,table=durableDefinitionTable(key);
          const row=tx.get<{def_key:string;pin_digest:string;package_id:string;package_digest:string;definition_id:string;definition_version:string;schema_version:number;codec_manifest:string;physical_name:string;pin_json:string}>(
            'SELECT def_key,pin_digest,package_id,package_digest,definition_id,definition_version,schema_version,codec_manifest,physical_name,pin_json FROM dh_definitions WHERE def_key=?',[key]);
          if (row) {
            const actual=tx.get<{sql:string}>('SELECT sql FROM sqlite_schema WHERE type=? AND name=?',['table',table]);
            return row.pin_digest===key && row.package_id===pin.packageId && row.package_digest===pin.packageDigest &&
              row.definition_id===pin.definitionId && row.definition_version===pin.version && row.schema_version===pin.schemaVersion &&
              row.codec_manifest===pin.codecManifestDigest && row.physical_name===table && row.pin_json===JSON.stringify(pin) && actual?.sql===durableDefinitionSql(key)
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
          const fields=[key,key,pin.packageId,pin.packageDigest,pin.definitionId,pin.version,pin.schemaVersion,pin.codecManifestDigest,table,JSON.stringify(pin)] as const;
          const bytes=meta.logical_payload_bytes+logicalBytes(fields);
          if (!natural(bytes) || bytes>policy.limits.maxPayloadBytes) return rejected<BoundDefinition<I,M,S,O,C>>('BOUND_EXCEEDED');
          requireDurableCapacity(this.#db,this.#identity.path,policy.limits,bytes-meta.logical_payload_bytes);
          installDurableDefinition(tx,key);
          tx.run('INSERT INTO dh_definitions VALUES(?,?,?,?,?,?,?,?,?,?)',fields);
          const changed=tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
            [bytes,policy.revision,policy.digest]).changes;
          if (changed!==1) throw Error('DH_DURABLE_BIND_CONFLICT');
          requireDurableCapacity(this.#db,this.#identity.path,policy.limits,0);
          return bound;
        });
        if (result.kind==='accepted') {
          this.#bindings.set(result.value,policy);
          this.#memoryTargets.set(b.key,{policy,manifest:definition.manifest,current:b.current,definitionId:b.pin.definitionId,limits:b.limits,
            field:key=>Object.hasOwn(definition.memory,key)?definition.memory[key as keyof M] as unknown as MemoryField<unknown>:undefined});
        }
        return result;
      } catch (error) {return failure(error);}
    } finally {this.#creating=false;}
  }

  /** 只接收本存储签发的真实定义绑定。创建逻辑 Run 不等于执行或取得进程推进权。 */
  createRun<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,requestKey:string,input:I,overrides?:Readonly<Partial<DurableStoreLimits>>,
  ):DurableReply<RunView> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective;
    if (this.#bindings.get(bound)!==policy) return rejected('PIN_MISMATCH');
    if (!identifier(requestKey,policy.limits.maxKeyBytes)) return rejected('INVALID_DEFINITION');
    const started=performance.now();
    let timeLimit=this.#effective.limits.localOperationMs;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'create')) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,policy.limits.maxKeyBytes);
      if (owner.kind!=='accepted') return owner;
      const prepared=prepareRunIdentity(bound,input,overrides,policy);
      if (prepared.kind!=='accepted') return prepared;
      timeLimit=Math.min(timeLimit,prepared.value.limits.localOperationMs);
      if (!identifier(requestKey,prepared.value.limits.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
      const scope=this.#options.namespace;
      const before=this.#timedTx(started,timeLimit,tx=>{
        if (!this.#current(metadata(tx))) return rejected<RunView|undefined>('REVISION_CONFLICT');
        if (!allowed(this.#options,'create') || !bound.current()) return rejected<RunView|undefined>('SCOPE_DENIED');
        return this.#existingRun(tx,bound,requestKey,prepared.value);
      });
      if (before.kind!=='accepted') return before;
      if (before.value!==undefined) return accepted(before.value);
      const now=currentTrustedTime(this.#options.policy,policy.limits.maxKeyBytes);
      if (now.kind!=='accepted') return now;
      const runId=allocateNativeRootId();
      const initial=initializeRun(bound,prepared.value,now.value,runId);
      if (initial.kind!=='accepted') return initial;
      const value=initial.value;
      return this.#timedTx(started,timeLimit,tx=>{
        const meta=metadata(tx);
        if (!this.#current(meta)) return rejected<RunView>('REVISION_CONFLICT');
        if (!allowed(this.#options,'create') || !bound.current()) return rejected<RunView>('SCOPE_DENIED');
        const existing=this.#existingRun(tx,bound,requestKey,prepared.value);
        if (existing.kind!=='accepted') return existing;
        if (existing.value!==undefined) return accepted(existing.value);
        const clock=currentTrustedTime(this.#options.policy,policy.limits.maxKeyBytes);
        if (clock.kind!=='accepted') return clock;
        if (clock.value.sourceId!==now.value.sourceId || clock.value.wallMs<value.now) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
        if (value.deadline!==null && clock.value.wallMs>=value.deadline) return rejected<RunView>('DEADLINE_EXPIRED');
        const currentOwnerReply=currentOwner(this.#options.policy,policy.limits.maxKeyBytes);
        if (currentOwnerReply.kind!=='accepted' || JSON.stringify(currentOwnerReply.value)!==JSON.stringify(owner.value)) return {kind:'unknown',code:'OWNER_UNPROVEN'};
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_runs LIMIT ?)',[policy.limits.maxRuns])?.n;
        if (count===undefined || count>=policy.limits.maxRuns || meta.subject_count>=policy.limits.maxStageSubjects ||
            !fileFamilyBytes(this.#identity.path,policy.limits)) return rejected<RunView>('BOUND_EXCEEDED');
        const local=Buffer.from('{}');
        const occurrence=initialRootOccurrence(runId,bound.key,value.inputDigest,prepared.value.limits);
        if (occurrence.kind!=='accepted') return occurrence;
        const fields=[runId,scope,runId,bound.key,requestKey,value.inputDigest,clock.value.wallMs,value.deadline,
          value.budgetJson,value.policyRevision,value.policyDigest,value.policyJson] as const;
        const bytes=meta.logical_payload_bytes+logicalBytes([...fields,runId,scope,bound.key,value.continuation,value.checkpoint,local,'CREATED','pending','none',0,0,0,0,0])+logicalBytes(occurrence.value);
        if (!natural(bytes)||bytes>policy.limits.maxPayloadBytes) return rejected<RunView>('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,policy.limits,bytes-meta.logical_payload_bytes);
        tx.run("INSERT INTO dh_runs(run_id,scope_id,root_id,def_key,request_key,input_digest,last_trusted_ms,deadline_ms,budget_json,initial_policy_revision,initial_policy_digest,initial_policy_json,phase) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,'CREATED')",fields);
        tx.run('INSERT INTO '+durableDefinitionTable(bound.key)+'(run_id,scope_id,def_key,revision,memory_revision,continuation,checkpoint,local_memory) VALUES(?,?,?,0,0,?,?,?)',
          [runId,scope,bound.key,value.continuation,value.checkpoint,local]);
        if (tx.run('INSERT INTO dh_occurrences(root_id,occurrence_id,parent_occurrence,declaration_key,instance_key,pin_digest,input_digest,status,payload,revision) VALUES(?,?,?,?,?,?,?,?,?,?)',occurrence.value).changes!==1)
          throw Error('DH_DURABLE_CREATE_OCCURRENCE');
        const changed=tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+1 WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
          [bytes,policy.revision,policy.digest]).changes;
        if (changed!==1) throw Error('DH_DURABLE_CREATE_CONFLICT');
        requireDurableCapacity(this.#db,this.#identity.path,policy.limits,0);
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=?',[runId,scope]);
        if (!row) throw Error('DH_DURABLE_CREATE_MISSING');
        const view=runView(row,bound.pin);
        if (view.kind!=='accepted') throw Error('DH_DURABLE_CREATE_INVALID');
        return view;
      });
    } catch (error) {return failure(error);}
    finally {this.#creating=false;}
  }

  #existingRun<I,M extends object,S,O,C extends string>(
    tx:SQLiteTransaction,bound:BoundDefinition<I,M,S,O,C>,requestKey:string,identity:RunIdentity,
  ):DurableReply<RunView|undefined> {
    const row=tx.get<RunRow>(runSelect+' WHERE scope_id=? AND request_key=?'+runBounds,[this.#options.namespace,requestKey,this.#effective.limits.maxCheckpointBytes,this.#effective.limits.maxRecordBytes]);
    if (!row) {
      const present=tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE scope_id=? AND request_key=?',[this.#options.namespace,requestKey]);
      return present?rejected('BOUND_EXCEEDED'):accepted(undefined);
    }
    if (!allowed(this.#options,'read',row.run_id)) return rejected('SCOPE_DENIED');
    if (row.parent_id!==null||row.root_id!==row.run_id) return rejected('REVISION_CONFLICT');
    if (row.def_key!==bound.key || row.input_digest!==identity.inputDigest ||
        row.initial_policy_revision!==identity.policyRevision || row.initial_policy_digest!==identity.policyDigest ||
        row.initial_policy_json!==identity.policyJson) return rejected('REVISION_CONFLICT');
    const local=tx.get<{revision:number}>('SELECT revision FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=?',
      [row.run_id,row.scope_id,row.def_key]);
    if (!local || local.revision!==row.revision) return rejected('STORE_CORRUPT');
    return runView(row,bound.pin);
  }

  /** 当前连接保留可信时钟观测高水位；拒绝回退或未证明的来源切换，不把内存观测当作跨重启证明。 */
  #observeMemoryClock(limits:DurableStoreLimits):DurableReply<TrustedTime> {
    const clock=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
    if (clock.kind!=='accepted') return clock;
    if (this.#memoryClock&&(clock.value.sourceId!==this.#memoryClock.sourceId||clock.value.wallMs<this.#memoryClock.wallMs))
      return {kind:'unknown',code:'CLOCK_UNPROVEN'};
    this.#memoryClock=clock.value;
    return clock;
  }

  /**
   * T02a 私有存储接线：只接纳当前未执行的根 Run、受信定义中的 workflow-local 字段及已授权来源。
   * 后续治理/执行接线前不暴露为 SDK 公共 Memory Element。
   */
  #localMemory<I,M extends object,S,O,C extends string,K extends keyof M & string,R>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,action:'memory-read'|'memory-write',
    use:(access:LocalMemoryAccess<M[K]>)=>DurableReply<Readonly<{value:R;validUntil:number}>>,page=false,live?:()=>RunView|undefined,liveCurrent?:()=>boolean,
  ):DurableReply<R> {
    if(!identifier(key,this.#effective.limits.maxKeyBytes)||!Object.hasOwn(bound.definition.memory,key)||
      !bound.definition.memory[key].scopes.includes('workflow'))return rejected('SCOPE_DENIED');
    return this.#memoryTransaction(bound,runId,action,a=>use({...a,field:bound.definition.memory[key]}),page,live,liveCurrent);
  }

  /** 共享与本地投影共用原有 Run 栅栏、事务及最终授权核验；不要求虚构本地字段。 */
  #memoryTransaction<I,M extends object,S,O,C extends string,R>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,action:'memory-read'|'memory-write',
    use:(access:Omit<LocalMemoryAccess<unknown>,'field'>)=>DurableReply<Readonly<{value:R;validUntil:number}>>,
    page=false,live?:()=>RunView|undefined,liveCurrent?:()=>boolean,
  ):DurableReply<R> {
    if (this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits;
    if (this.#bindings.get(bound)!==policy||!bound.current()||!identifier(runId,p.maxKeyBytes)) return rejected('SCOPE_DENIED');
    const auth=()=>allowed(this.#options,'read',runId)&&trustedDecision(()=>this.#options.policy.authorize({action,scope:{kind:'workflow',id:runId},runId}));
    const started=performance.now();
    this.#creating=true;
    try {
      if (!auth()) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,p.maxKeyBytes);
      if (owner.kind!=='accepted') return owner;
      return this.#timedTx(started,page?p.pageOperationMs:p.localOperationMs,tx=>{
        const meta=metadata(tx);
        if (!this.#current(meta)) return rejected<R>('REVISION_CONFLICT');
        if (!bound.current()||!auth()) return rejected<R>('SCOPE_DENIED');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,
          [runId,this.#options.namespace,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if (!row) return rejected<R>('SCOPE_DENIED');
        // 子级只能在真实父子预约均开放时访问自身 Memory。
        const parent=live?this.#liveMemoryParents.get(live):undefined;
        const child=row.parent_id!==null;
        if(child?!parent:row.root_id!==runId||parent!==undefined) return rejected<R>('CONTROL_STOPPED');
        if(live&&!this.#liveMemoryViews.has(live)) return rejected<R>('SCOPE_DENIED');
        const liveView=live?.();
        const parentView=parent?.();
        if(live){
          const encoded=ownerEncoding(owner.value,p);
          if(action==='memory-write'&&!liveCurrent||!liveView||encoded.kind!=='accepted'||!['RUNNING','RECOVERING'].includes(row.phase)||row.stop_intent!=='none'||
            liveView.id!==runId||liveView.rootId!==row.root_id||row.owner_incarnation!==encoded.value||row.epoch!==liveView.epoch||row.revision!==liveView.revision||row.control_revision!==liveView.controlRevision||
            !tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND admission_id=? AND owner_incarnation=? AND epoch=? AND state='open'",
              [row.root_id,'root:'+row.epoch,encoded.value,row.epoch])) return rejected<R>('CONTROL_STOPPED');
          if(child&&(!parentView||parentView.id!==row.root_id||parentView.epoch!==row.epoch||!allowed(this.#options,'advance',row.root_id)||!allowed(this.#options,'dispatch',row.root_id)||!allowed(this.#options,'dispatch',runId)||
            !tx.get<{n:number}>("SELECT 1 AS n FROM dh_runs WHERE run_id=? AND root_id=run_id AND parent_id IS NULL AND scope_id=? AND revision=? AND control_revision=? AND epoch=? AND owner_incarnation=? AND phase IN ('RUNNING','RECOVERING') AND stop_intent='none'",[row.root_id,row.scope_id,parentView.revision,parentView.controlRevision,row.epoch,encoded.value])||
            !tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND occurrence_id=? AND admission_id LIKE 'child-entry:%' AND owner_incarnation=? AND epoch=? AND state='open'",[row.root_id,runId,encoded.value,row.epoch]))) return rejected<R>('CONTROL_STOPPED');
          if(child){
            let ancestor=row.parent_id;const seen=new Set<string>();
            while(ancestor&&ancestor!==row.root_id){
              if(seen.has(ancestor)||seen.size>=p.maxDepth||!allowed(this.#options,'dispatch',ancestor))return rejected<R>('CONTROL_STOPPED');
              seen.add(ancestor);
              const prior=tx.get<{parent_id:string}>("SELECT parent_id FROM dh_runs WHERE run_id=? AND root_id=? AND scope_id=? AND owner_incarnation=? AND epoch=? AND phase='RUNNING' AND stop_intent='none'",[ancestor,row.root_id,row.scope_id,encoded.value,row.epoch]);
              if(!prior||!tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND occurrence_id=? AND admission_id LIKE 'child-entry:%' AND owner_incarnation=? AND epoch=? AND state='open'",[row.root_id,ancestor,encoded.value,row.epoch]))return rejected<R>('CONTROL_STOPPED');
              ancestor=prior.parent_id;
            }
            if(ancestor!==row.root_id)return rejected<R>('CONTROL_STOPPED');
          }
          if(liveCurrent&&!liveCurrent()) return rejected<R>('CONTROL_STOPPED');
        } else if (row.phase!=='CREATED'||row.owner_incarnation!==null||row.stop_intent!=='none') return rejected<R>('CONTROL_STOPPED');
        const initial=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
        if (initial.kind!=='accepted') return initial;
        const effective=intersectDurableLimits(initial.value,bound.limits);
        if (effective.kind!=='accepted') return effective;
        const limits=effective.value;
        timeGate(started,page?limits.pageOperationMs:limits.localOperationMs);
        if (row.initial_policy_revision>policy.revision) return rejected<R>('REVISION_CONFLICT');
        const clock=this.#observeMemoryClock(limits);
        if (clock.kind!=='accepted') return clock;
        const valid=validateRunClock(row,clock.value,limits);
        if (valid.kind!=='accepted') return valid;
        const local=tx.get<LocalMemoryRow>('SELECT revision,memory_revision,local_memory FROM '+durableDefinitionTable(bound.key)+
          ' WHERE run_id=? AND scope_id=? AND def_key=? AND length(local_memory)<=?',
          [runId,row.scope_id,bound.key,limits.maxLocalMemoryBytes]);
        if (!local||local.revision!==row.revision||!natural(local.memory_revision)||!(local.local_memory instanceof Uint8Array)) return rejected<R>('STORE_CORRUPT');
        const encoded=Buffer.from(local.local_memory).toString('utf8');
        if (!Buffer.from(encoded).equals(Buffer.from(local.local_memory))) return rejected<R>('STORE_CORRUPT');
        const payload=decodeLocalMemoryPayload(encoded,limits);
        if (payload.kind!=='accepted') return payload;
        const identity=Object.freeze({namespace:this.#options.namespace,runId,definitionId:bound.pin.definitionId,definitionKey:bound.key});
        const sourceScopes=new Map<string,MemoryScope>();
        let localRead=false;
        const sourceAuth=(ref:MemoryRef)=>{
          if (ref.location.kind==='local') {
            const granted=ref.scope.kind==='workflow'&&ref.scope.id===runId&&trustedDecision(()=>this.#options.policy.authorize({action:'memory-read',scope:ref.scope,runId}));
            localRead||=granted;return granted;
          }
          const scope=ref.scope;
          const allowed=trustedDecision(()=>this.#options.policy.authorize({action:'memory-read',scope}));
          if (allowed) sourceScopes.set(JSON.stringify(scope),scope);
          return allowed;
        };
        const result=use({tx,meta,row,local,identity,payload:payload.value,limits,now:clock.value.wallMs,manifest:bound.definition.manifest,sourceAuth});
        // 操作结束后的授权拒绝必须回滚所有写入，不能提交部分变更。
        if (result.kind==='accepted'){
          if (live&&!live()||parent&&(!parent()||!allowed(this.#options,'advance',row.root_id)||!allowed(this.#options,'dispatch',row.root_id)||!allowed(this.#options,'dispatch',runId))||!auth()||!bound.current()||localRead&&!trustedDecision(()=>this.#options.policy.authorize({action:'memory-read',scope:{kind:'workflow',id:runId},runId}))||!Array.from(sourceScopes.values()).every(scope=>trustedDecision(()=>this.#options.policy.authorize({action:'memory-read',scope})))) throw Error('DH_DURABLE_MEMORY_AUTH_CHANGED');
          const current=currentOwner(this.#options.policy,limits.maxKeyBytes);
          if (current.kind!=='accepted'||JSON.stringify(current.value)!==JSON.stringify(owner.value)) throw Error('DH_DURABLE_MEMORY_OWNER_CHANGED');
          const finalClock=this.#observeMemoryClock(limits);
          if (finalClock.kind!=='accepted'||finalClock.value.sourceId!==clock.value.sourceId||
              finalClock.value.wallMs<clock.value.wallMs) throw Error('DH_DURABLE_MEMORY_CLOCK_CHANGED');
          if (finalClock.value.wallMs>=result.value.validUntil||
              row.deadline_ms!==null&&finalClock.value.wallMs>=row.deadline_ms) throw Error('DH_DURABLE_MEMORY_EXPIRED');
          if(liveCurrent&&!liveCurrent()) throw Error('DH_DURABLE_MEMORY_AUTH_CHANGED');
          timeGate(started,page?limits.pageOperationMs:limits.localOperationMs);
          return accepted(result.value.value);
        }
        return result;
      });
    } catch(error) {
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_AUTH_CHANGED') return rejected('SCOPE_DENIED');
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_OWNER_CHANGED') return {kind:'unknown',code:'OWNER_UNPROVEN'};
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_CLOCK_CHANGED') return {kind:'unknown',code:'CLOCK_UNPROVEN'};
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_EXPIRED') return rejected('SCOPE_DENIED');
      return failure(error);
    } finally {this.#creating=false;}
  }

  /** 防止已撤销/修正的精确事实借新记录 ID 复活；扫描同一字段的有界真实索引。 */
  #localFactAvailable<T>(a:LocalMemoryAccess<T>,key:string,entry:LocalMemoryEntry):DurableReply<void> {
    const digest=memoryFactDigest(entry,entry.valueJson,a.limits);
    if (digest.kind!=='accepted') return digest;
    let examined=0;
    const started=performance.now();
    for (const [locator,stored] of Object.entries(a.payload)) {
      timeGate(started,a.limits.localOperationMs);
      if (++examined>a.limits.maxExaminedItems) return rejected('BOUND_EXCEEDED');
      if (stored.ref.fieldKey!==key) continue;
      const old=this.#localNode(a,key,stored.ref);
      if (old.kind!=='accepted') return old;
      if(old.value.view.status==='derived'||old.value.quarantined) continue;
      const retired=memoryRetiredDigests(stored.retired,a.limits);
      if (retired.kind!=='accepted') return retired;
      if (retired.value.includes(digest.value)) return rejected('REVISION_CONFLICT');
      if ('valueJson' in stored) {
        const current=memoryFactDigest(old.value.view,stored.valueJson,a.limits);
        if (current.kind!=='accepted') return current;
        if (current.value===digest.value) return rejected('REVISION_CONFLICT');
      }
      const expected=localMemoryLocator(a.identity,old.value.view.ref,a.limits);
      if (expected.kind!=='accepted'||expected.value!==locator) return rejected('STORE_CORRUPT');
    }
    return accepted(undefined);
  }

  /** 内部本地直接/派生确认记录；单一 local blob 与 locator/依赖边同事务写入。 */
  captureLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,candidate:MemoryCandidate<M[K]>,live?:()=>RunView|undefined,liveCurrent?:()=>boolean,
  ):DurableReply<MemoryRef> {
    return this.#localMemory<I,M,S,O,C,K,MemoryRef>(bound,runId,key,'memory-write',a=>{
      const {tx,meta,row,local,identity,field,payload,limits,now}=a;
      const dependencies=derivedMemorySources(candidate,limits);
      if(dependencies.kind!=='accepted') return dependencies;
      const refResult=localMemoryRef(identity,key,field,randomUUID(),0,limits);
      if(refResult.kind!=='accepted') return refResult;
      const proofs:Array<Readonly<{ref:MemoryRef;view:MemoryMetadata;generation:number;locator:string}>>=[];
      const vertices=new Set<string>();let edges=dependencies.value.length;
      for(const dep of dependencies.value){
        const source=this.#localSource(a,key,dep,true);
        if(source.kind!=='accepted') return source;
        if(!currentLocalMemory(source.value.view,now)) return rejected('SCOPE_DENIED');
        for(const v of source.value.vertices) vertices.add(v);
        edges+=source.value.edges;
        if(source.value.depth>=limits.maxDepth||vertices.size+1>limits.maxDependencyVertices||edges>limits.maxDependencyEdges) return rejected('BOUND_EXCEEDED');
        proofs.push({ref:source.value.view.ref,view:source.value.view,generation:source.value.generation,locator:source.value.locator});
      }
      if(proofs.length){
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_dependency LIMIT ?)',[limits.maxDependencyEdges])?.n;
        if(count===undefined||count+proofs.length>limits.maxDependencyEdges) return rejected('BOUND_EXCEEDED');
      }
      const prepared=prepareDirectMemoryEntry(refResult.value,field,candidate,now,limits,proofs.length?proofs:undefined);
      if(prepared.kind!=='accepted') return prepared;
      const entry:LocalMemoryEntry=proofs.length?{...prepared.value,sources:Object.freeze(proofs.map(p=>p.ref))}:prepared.value,ref=entry.ref;
      if(!proofs.length){
        const fresh=this.#localFactAvailable(a,key,entry);
        if(fresh.kind!=='accepted') return fresh;
      }
      const locator=localMemoryLocator(identity,ref,limits);
      if (locator.kind!=='accepted') return locator;
      const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_locator LIMIT ?)',[limits.maxMemoryRecords])?.n;
      const fieldCount=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_locator WHERE local_run_id=? AND local_def_key=? AND field_key=? AND status=\'current\' LIMIT ?)',
        [runId,bound.key,key,field.maxEntries])?.n;
      if (count===undefined||count>=limits.maxMemoryRecords||fieldCount===undefined||fieldCount>=field.maxEntries||
          meta.subject_count>=limits.maxStageSubjects||Object.hasOwn(payload,locator.value)) return rejected('BOUND_EXCEEDED');
      const encoded=canonicalDurableJson({...payload,[locator.value]:entry},limits,limits.maxLocalMemoryBytes);
      if (encoded.kind!=='accepted') return encoded;
      const blob=Buffer.from(encoded.value);
      const next=local.memory_revision+1;
      const fields=[locator.value,ref.scope.kind,ref.scope.id,key,ref.domainId,ref.domainPin,ref.codecId,ref.codecVersion,
        'local',runId,row.scope_id,bound.key,ref.id,null,ref.revision,meta.memory_validity_generation,'current'] as const;
      const edgesToWrite=proofs.map(p=>[locator.value,p.locator,p.ref.revision,p.generation] as const);
      const bytes=meta.logical_payload_bytes+logicalBytes(fields)+edgesToWrite.reduce((sum,edge)=>sum+logicalBytes(edge),0)+blob.byteLength-local.local_memory.byteLength+
        logicalBytes([next,now])-logicalBytes([local.memory_revision,row.last_trusted_ms]);
      if (!natural(next)||!natural(bytes)||bytes>limits.maxPayloadBytes||!natural(meta.subject_count+1)) return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
      const changed=tx.run('UPDATE '+durableDefinitionTable(bound.key)+' SET local_memory=?,memory_revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND memory_revision=?',
        [blob,next,runId,row.scope_id,bound.key,row.revision,local.memory_revision]).changes;
      if (changed!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      tx.run('INSERT INTO dh_memory_locator VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',fields);
      for(const edge of edgesToWrite) tx.run('INSERT INTO dh_memory_dependency VALUES(?,?,?,?)',edge);
      const runUpdate=live?tx.run("UPDATE dh_runs SET last_trusted_ms=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND control_revision=? AND owner_incarnation=? AND phase=? AND stop_intent='none'",
          [now,runId,row.scope_id,bound.key,row.revision,row.epoch,row.control_revision,row.owner_incarnation,row.phase]):
        tx.run("UPDATE dh_runs SET last_trusted_ms=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND phase='CREATED' AND owner_incarnation IS NULL AND stop_intent='none'",
          [now,runId,row.scope_id,bound.key,row.revision,row.epoch]);
      if (runUpdate.changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+1 WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
          [bytes,meta.policy_revision,meta.policy_digest]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      requireDurableCapacity(this.#db,this.#identity.path,limits,0);
      return accepted({value:ref,validUntil:entry.validUntil??entry.retentionUntil});
    },false,live,liveCurrent);
  }

  /** 直接本地记录修正使用 CAS；完整反向闭包与源修改同事务，超限时保守隔离。 */
  correctLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,ref:MemoryRef,candidate:MemoryCandidate<M[K]>,
  ):DurableReply<MemoryRef> {
    return this.#localMemory<I,M,S,O,C,K,MemoryRef>(bound,runId,key,'memory-write',a=>{
      const {tx,meta,row,local,identity,field,payload,limits,now}=a;
      const old=this.#localEntry(a,key,ref);
      if (old.kind!=='accepted') return old;
      if (!currentLocalMemory(old.value,now)||old.value.status==='derived') return rejected('SCOPE_DENIED');
      const locator=localMemoryLocator(identity,old.value.ref,limits);
      if (locator.kind!=='accepted') return locator;
      const invalidation=this.#planMemoryInvalidation(tx,meta,old.value.ref,locator.value,limits,a);
      if(invalidation.kind!=='accepted') return invalidation;
      const generation=advanceMemoryGeneration(meta.memory_validity_generation,invalidation.value.quarantine);
      if(!natural(generation)) return rejected('BOUND_EXCEEDED');
      const next=local.memory_revision+1;
      if (!natural(next)||!natural(old.value.ref.revision+1)) return rejected('BOUND_EXCEEDED');
      const newRef=localMemoryRef(identity,key,field,old.value.ref.id,old.value.ref.revision+1,limits);
      if (newRef.kind!=='accepted') return newRef;
      const prepared=prepareDirectMemoryEntry(newRef.value,field,candidate,now,limits);
      if (prepared.kind!=='accepted') return prepared;
      if (prepared.value.provenance[0]?.sourceId!==old.value.provenance[0]?.sourceId||
          prepared.value.provenance[0]?.revision===old.value.provenance[0]?.revision) return rejected('REVISION_CONFLICT');
      const available=this.#localFactAvailable(a,key,prepared.value);
      if (available.kind!=='accepted') return available;
      const stored=payload[locator.value];
      if (!stored||!('valueJson' in stored)) return rejected('STORE_CORRUPT');
      const fingerprint=memoryFactDigest(old.value,stored.valueJson,limits);
      if (fingerprint.kind!=='accepted') return fingerprint;
      const retired=retireMemoryFact(stored.retired,fingerprint.value,limits);
      if (retired.kind!=='accepted') return retired;
      const encoded=canonicalDurableJson({...invalidation.value.localPayload??payload,[locator.value]:{...prepared.value,retired:retired.value}},limits,limits.maxLocalMemoryBytes);
      if (encoded.kind!=='accepted') return encoded;
      const blob=Buffer.from(encoded.value);
      const bytes=meta.logical_payload_bytes+invalidation.value.delta+blob.byteLength-local.local_memory.byteLength+
        logicalBytes([next,now,newRef.value.revision])-logicalBytes([local.memory_revision,row.last_trusted_ms,old.value.ref.revision]);
      if (!natural(bytes)||(bytes>limits.maxPayloadBytes&&bytes>meta.logical_payload_bytes)) return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
      invalidation.value.apply();
      if (tx.run('UPDATE '+durableDefinitionTable(bound.key)+' SET local_memory=?,memory_revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND memory_revision=?',
          [blob,next,runId,row.scope_id,bound.key,row.revision,local.memory_revision]).changes!==1||
          tx.run("UPDATE dh_memory_locator SET revision=? WHERE locator_key=? AND revision=? AND status='current' AND validity_generation<=?",
          [newRef.value.revision,locator.value,old.value.ref.revision,meta.memory_validity_generation]).changes!==1||
          tx.run("UPDATE dh_runs SET last_trusted_ms=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND phase='CREATED' AND owner_incarnation IS NULL AND stop_intent='none'",
          [now,runId,row.scope_id,bound.key,row.revision,row.epoch]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,memory_validity_generation=? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND memory_validity_generation=?',
          [bytes,generation,meta.policy_revision,meta.policy_digest,meta.logical_payload_bytes,meta.memory_validity_generation]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      requireDurableCapacity(this.#db,this.#identity.path,limits,0);
      return accepted({value:newRef.value,validUntil:prepared.value.validUntil??prepared.value.retentionUntil});
    });
  }

  /** 撤销或移除直接本地值，保留最小身份墓碑，绝不删除检查点。 */
  revokeLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,ref:MemoryRef,
  ):DurableReply<void> {
    return this.#localMemory<I,M,S,O,C,K,void>(bound,runId,key,'memory-write',a=>{
      const {tx,meta,row,local,identity,field,payload,limits,now}=a;
      const node=this.#localNode(a,key,ref);
      if(node.kind!=='accepted') return node;
      const old=node.value.view;
      if (old.status==='revoked'||old.status==='invalidated'&&!node.value.quarantined) return accepted({value:undefined,validUntil:Number.MAX_SAFE_INTEGER});
      const locator=localMemoryLocator(identity,old.ref,limits);
      if (locator.kind!=='accepted') return locator;
      const invalidation=this.#planMemoryInvalidation(tx,meta,old.ref,locator.value,limits,a);
      if(invalidation.kind!=='accepted') return invalidation;
      const generation=advanceMemoryGeneration(meta.memory_validity_generation,invalidation.value.quarantine);
      if(!natural(generation)) return rejected('BOUND_EXCEEDED');
      const next=local.memory_revision+1;
      if (!natural(next)||!natural(old.ref.revision+1)) return rejected('BOUND_EXCEEDED');
      const newRef=localMemoryRef(identity,key,field,old.ref.id,old.ref.revision+1,limits);
      if (newRef.kind!=='accepted') return newRef;
      const stored=payload[locator.value];
      if (!stored||!('valueJson' in stored)) return rejected('STORE_CORRUPT');
      let retired:readonly string[]=stored.retired;
      if(stored.origin!=='derived'){
        const fingerprint=memoryFactDigest(old,stored.valueJson,limits);
        if(fingerprint.kind!=='accepted') return fingerprint;
        const history=retireMemoryFact(retired,fingerprint.value,limits);
        if(history.kind!=='accepted') return history;
        retired=history.value;
      }
      const encoded=canonicalDurableJson({...invalidation.value.localPayload??payload,[locator.value]:{ref:newRef.value,status:'revoked',retentionUntil:old.retentionUntil,retired}},limits,limits.maxLocalMemoryBytes);
      if (encoded.kind!=='accepted') return encoded;
      const blob=Buffer.from(encoded.value);
      const bytes=meta.logical_payload_bytes+invalidation.value.delta+blob.byteLength-local.local_memory.byteLength+
        logicalBytes([next,now,newRef.value.revision,'revoked'])-logicalBytes([local.memory_revision,row.last_trusted_ms,old.ref.revision,'current']);
      if (!natural(bytes)||(bytes>limits.maxPayloadBytes&&bytes>meta.logical_payload_bytes)) return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
      invalidation.value.apply();
      if (tx.run('UPDATE '+durableDefinitionTable(bound.key)+' SET local_memory=?,memory_revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND memory_revision=?',
          [blob,next,runId,row.scope_id,bound.key,row.revision,local.memory_revision]).changes!==1||
          tx.run("UPDATE dh_memory_locator SET revision=?,status='revoked' WHERE locator_key=? AND revision=? AND status='current' AND validity_generation<=?",
          [newRef.value.revision,locator.value,old.ref.revision,meta.memory_validity_generation]).changes!==1||
          tx.run("UPDATE dh_runs SET last_trusted_ms=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND phase='CREATED' AND owner_incarnation IS NULL AND stop_intent='none'",
          [now,runId,row.scope_id,bound.key,row.revision,row.epoch]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,memory_validity_generation=? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND memory_validity_generation=?',
          [bytes,generation,meta.policy_revision,meta.policy_digest,meta.logical_payload_bytes,meta.memory_validity_generation]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      requireDurableCapacity(this.#db,this.#identity.path,limits,0);
      return accepted({value:undefined,validUntil:Number.MAX_SAFE_INTEGER});
    });
  }

  removeLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,ref:MemoryRef,
  ):DurableReply<void> {
    return this.revokeLocalMemory(bound,runId,key,ref);
  }

  /** 本地值仅来自真实 Run 的单一 blob；locator 包含精确身份和失效纪元。 */
  #localNode<T>(a:LocalMemoryAccess<T>,key:string,ref:MemoryRef):DurableReply<LocalMemoryNode> {
    const {tx,meta,row,identity,field,payload,limits}=a;
    const canonical=canonicalDurableJson(ref,limits,limits.maxRecordBytes);
    if (canonical.kind!=='accepted') return canonical;
    const expectedRef=localMemoryRef(identity,key,field,ref.id,ref.revision,limits);
    if (expectedRef.kind!=='accepted') return expectedRef;
    const exact=canonicalDurableJson(expectedRef.value,limits,limits.maxRecordBytes);
    if (exact.kind!=='accepted'||exact.value!==canonical.value) return rejected('SCOPE_DENIED');
    const locator=localMemoryLocator(identity,expectedRef.value,limits);
    if (locator.kind!=='accepted') return locator;
    const expected=tx.get<{status:string;generation:number}>("SELECT status,validity_generation AS generation FROM dh_memory_locator WHERE locator_key=? AND scope_kind='workflow' AND scope_id=? AND field_key=? AND domain_id=? AND domain_pin=? AND codec_id=? AND codec_version=? AND kind='local' AND local_run_id=? AND local_run_scope=? AND local_def_key=? AND local_record_id=? AND revision=? AND validity_generation<=? AND status IN ('current','revoked','invalidated')",
      [locator.value,identity.runId,key,identity.definitionId,identity.definitionKey,field.codec.id,field.codec.version,
        identity.runId,row.scope_id,identity.definitionKey,ref.id,ref.revision,meta.memory_validity_generation]);
    const stored=payload[locator.value];
    if (!expected||!stored||!natural(expected.generation)) return rejected('SCOPE_DENIED');
    const view=inspectLocalMemoryEntry(identity,key,field,stored,expectedRef.value,limits);
    if (view.kind!=='accepted') return view;
    const status=view.value.status;
    if (expected.status!==(status==='revoked'||status==='invalidated'?status:'current')) return rejected('STORE_CORRUPT');
    const base={generation:expected.generation,locator:locator.value,stored};
    if (status==='derived'&&memoryEpoch(expected.generation)!==memoryEpoch(meta.memory_validity_generation))
      return accepted({...base,view:Object.freeze({ref:expectedRef.value,status:'invalidated',provenance:Object.freeze([]),confirmations:Object.freeze([]),
        retentionUntil:view.value.retentionUntil}),sources:Object.freeze([]),quarantined:true});
    if (status==='derived'){
      if (!('valueJson' in stored)||!Array.isArray(stored.sources)||!stored.sources.length||stored.sources.length>Math.min(limits.maxDependencyEdges,limits.maxDependencyVertices-1)) return rejected('BOUND_EXCEEDED');
      const ids=new Set<string>();
      for (const dep of stored.sources as readonly MemoryRef[]){
        if (!dep||typeof dep!=='object'||!identifier(dep.id,limits.maxKeyBytes)||!natural(dep.revision)||dep.id===ref.id||ids.has(dep.id)) return rejected('STORE_CORRUPT');
        ids.add(dep.id);
      }
      return accepted({...base,view:view.value,sources:stored.sources,quarantined:false});
    }
    if (status!=='revoked'&&status!=='invalidated'&&tx.get('SELECT 1 AS n FROM dh_memory_dependency WHERE dependent_key=? LIMIT 1',[locator.value])) return rejected('STORE_CORRUPT');
    return accepted({...base,view:view.value,sources:Object.freeze([]),quarantined:false});
  }

  /** 源必须是本 Run 同字段或定义明确注册的共享领域；不能将本地值交给其他 Run。 */
  #localSource<T>(a:LocalMemoryAccess<T>,key:string,ref:MemoryRef,values:boolean):DurableReply<Readonly<{view:MemoryMetadata;generation:number;locator:string;depth:number;vertices:readonly string[];edges:number}>> {
    if (ref.location?.kind==='local') {
      if (!a.sourceAuth(ref)) return rejected('SCOPE_DENIED');
      return this.#localGraph(a,key,ref,values);
    }
    const actual=this.#resolveSharedRef(ref,a.limits);
    if (actual.kind!=='accepted') return actual;
    if (registeredMemoryDomain(a.manifest,actual.value.domain,a.limits).kind!=='accepted'||!a.sourceAuth(actual.value.ref)) return rejected('SCOPE_DENIED');
    const entry=this.#sharedEntry(a.tx,a.meta,actual.value.ref,a.limits);
    if (entry.kind!=='accepted') return entry;
    const closure=entry.value.closure;
    if (!closure) return rejected('STORE_CORRUPT');
    for(const source of closure.refs){
      const resolved=this.#resolveSharedRef(source,a.limits);
      if (resolved.kind!=='accepted'||registeredMemoryDomain(a.manifest,resolved.value.domain,a.limits).kind!=='accepted'||!a.sourceAuth(source)) return rejected('SCOPE_DENIED');
    }
    if(values){
      const checked=this.#sharedEntry(a.tx,a.meta,actual.value.ref,a.limits,{now:a.now});
      if(checked.kind!=='accepted') return checked;
    }
    const locator=sharedMemoryLocator(this.#options.namespace,actual.value.ref,a.limits);
    if (locator.kind!=='accepted') return locator;
    return accepted({view:entry.value.view,generation:entry.value.generation,locator:locator.value,depth:entry.value.depth,vertices:closure.vertices,edges:closure.edges});
  }

  /** 有界后序核验，局部祖先去重，混合来源单独使用共享图的原生 Codec。 */
  #localGraph<T>(a:LocalMemoryAccess<T>,key:string,ref:MemoryRef,values:boolean):DurableReply<LocalMemoryNode&Readonly<{depth:number;vertices:readonly string[];edges:number}>> {
    const first=this.#localNode(a,key,ref);
    if (first.kind!=='accepted') return first;
    const {tx,limits,now}=a;
    type Proof={view:MemoryMetadata;generation:number;locator:string;depth:number};
    type Frame={node:LocalMemoryNode;next:number;parents:Proof[];path:number};
    const stack:Frame[]=[{node:first.value,next:0,parents:[],path:1}],active=new Set<string>([ref.id]);
    const done=new Map<string,LocalMemoryNode&{depth:number}>(),vertices=new Set<string>([ref.id]);
    let edges=0;
    const started=performance.now();
    while(stack.length){
      timeGate(started,limits.localOperationMs);
      const frame=stack[stack.length-1]!,node=frame.node;
      if(frame.next<node.sources.length){
        const wanted=node.sources[frame.next]!;
        if (frame.path>=limits.maxDepth) return rejected('BOUND_EXCEEDED');
        if (!a.sourceAuth(wanted)) return rejected('SCOPE_DENIED');
        const compare=(source:Proof)=>{
          const actual=canonicalDurableJson(source.view.ref,limits,limits.maxRecordBytes),expected=canonicalDurableJson(wanted,limits,limits.maxRecordBytes);
          const edge=tx.get<{source_revision:number;source_generation:number}>('SELECT source_revision,source_generation FROM dh_memory_dependency WHERE dependent_key=? AND source_key=?',[node.locator,source.locator]);
          return actual.kind==='accepted'&&expected.kind==='accepted'&&actual.value===expected.value&&edge?.source_revision===wanted.revision&&edge.source_generation===source.generation&&
            ['confirmed','observed','derived'].includes(source.view.status)&&memoryExpiry(node.view)<=memoryExpiry(source.view)&&
            node.view.confirmations.every(c=>c.confirmedAt!==undefined&&source.view.confirmations.every(s=>s.confirmedAt===undefined||s.confirmedAt<=c.confirmedAt!));
        };
        if (wanted.location?.kind==='local'){
          if (active.has(wanted.id)) return rejected('STORE_CORRUPT');
          const cached=done.get(wanted.id);
          if(cached){
            if(++edges>limits.maxDependencyEdges) return rejected('BOUND_EXCEEDED');
            if(!compare(cached)) return rejected('STORE_CORRUPT');
            frame.parents.push(cached);frame.next++;continue;
          }
          const prior=this.#localNode(a,key,wanted);
          if(prior.kind!=='accepted') return prior;
          vertices.add(wanted.id);
          if(vertices.size>limits.maxDependencyVertices) return rejected('BOUND_EXCEEDED');
          active.add(wanted.id);stack.push({node:prior.value,next:0,parents:[],path:frame.path+1});continue;
        }
        const source=this.#localSource(a,key,wanted,values);
        if(source.kind!=='accepted') return source;
        if(!compare(source.value)) return rejected('STORE_CORRUPT');
        edges+=source.value.edges+1;
        for(const v of source.value.vertices) vertices.add(v);
        if(edges>limits.maxDependencyEdges||vertices.size>limits.maxDependencyVertices) return rejected('BOUND_EXCEEDED');
        frame.parents.push(source.value);frame.next++;continue;
      }
      if(node.view.status==='derived'){
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_dependency WHERE dependent_key=? LIMIT ?)',[node.locator,node.sources.length+1])?.n;
        if(count!==node.sources.length||frame.parents.length!==node.sources.length) return rejected('STORE_CORRUPT');
        const merged=mergeMemoryProvenance(frame.parents.map(p=>p.view),limits);
        if(merged.kind!=='accepted') return merged;
        const expected=canonicalDurableJson(merged.value,limits,limits.maxRecordBytes),stored=canonicalDurableJson(node.view.provenance,limits,limits.maxRecordBytes);
        if(expected.kind!=='accepted'||stored.kind!=='accepted'||expected.value!==stored.value) return rejected('STORE_CORRUPT');
      }
      if(values&&'valueJson' in node.stored){
        const check=revalidateMemoryValue(a.field,node.view,node.stored.origin,node.stored.valueJson,node.sources,now,limits);
        if(check.kind!=='accepted') return check;
      }
      const depth=frame.parents.reduce((max,p)=>Math.max(max,p.depth+1),1);
      if(depth>limits.maxDepth) return rejected('BOUND_EXCEEDED');
      done.set(node.view.ref.id,{...node,depth});active.delete(node.view.ref.id);stack.pop();
    }
    const result=done.get(ref.id);
    return result?accepted({...result,vertices:Object.freeze([...vertices]),edges}):rejected('STORE_CORRUPT');
  }

  #localEntry<T>(a:LocalMemoryAccess<T>,key:string,ref:MemoryRef):DurableReply<MemoryMetadata> {
    const result=this.#localGraph(a,key,ref,false);
    return result.kind==='accepted'?accepted(result.value.view):result;
  }

  readLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,ref:MemoryRef,
  ):DurableReply<M[K]> {
    return this.#localMemory<I,M,S,O,C,K,M[K]>(bound,runId,key,'memory-read',a=>{
      const graph=this.#localGraph(a,key,ref,true);
      if(graph.kind!=='accepted') return graph;
      const {view,stored}=graph.value;
      if(!currentLocalMemory(view,a.now)||!('valueJson' in stored)) return rejected('SCOPE_DENIED');
      const value=decodeDurableValue(a.field.codec,stored.valueJson,a.limits,a.limits.maxRecordBytes);
      if(value.kind!=='accepted') return value;
      return accepted({value:value.value,validUntil:memoryExpiry(view)});
    });
  }

  metadataLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,ref:MemoryRef,
  ):DurableReply<MemoryMetadata> {
    return this.#localMemory<I,M,S,O,C,K,MemoryMetadata>(bound,runId,key,'memory-read',a=>{
      const view=this.#localEntry(a,key,ref);
      if (view.kind!=='accepted') return view;
      if (view.value.status==='revoked'||view.value.status==='invalidated') return accepted({value:view.value,validUntil:Number.MAX_SAFE_INTEGER});
      if (!currentLocalMemory(view.value,a.now)) return rejected('SCOPE_DENIED');
      return accepted({value:view.value,validUntil:memoryExpiry(view.value)});
    });
  }

  /** 查询先按领域/Codec/作用域索引定位；每页最多检查 maxExamined 个真实候选。 */
  #queryLocal<I,M extends object,S,O,C extends string,K extends keyof M & string,R>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,request:MemoryQuery,metadataOnly:boolean,
    project:(a:LocalMemoryAccess<M[K]>,view:MemoryMetadata,locator:string)=>DurableReply<R>,live?:()=>RunView|undefined,
  ):DurableReply<LocalMemoryPage<R>> {
    const result=this.#localMemory<I,M,S,O,C,K,{page:LocalMemoryPage<R>;cursor?:LocalMemoryCursor}>(bound,runId,key,'memory-read',a=>{
      const {tx,meta,local,identity,field,limits,now,payload}=a;
      const q=snapshotLocalMemoryQuery(request,runId,limits);
      if (q.kind!=='accepted') return q;
      const prior=this.#memoryCursor,policy=this.#effective;
      if (q.value.cursor!==undefined&&(!prior||prior.token!==q.value.cursor||prior.policy!==policy||
          prior.runId!==runId||prior.defKey!==bound.key||prior.fieldKey!==key||prior.metadataOnly!==metadataOnly||
          prior.memoryRevision!==local.memory_revision||prior.validityGeneration!==meta.memory_validity_generation)) return rejected('SCOPE_DENIED');
      let after=q.value.cursor===undefined?'':prior!.after;
      let examined=0,validUntil=Number.MAX_SAFE_INTEGER;
      const records:R[]=[];
      const started=performance.now();
      let complete=false;
      while(examined<q.value.maxExamined&&records.length<q.value.limit){
        timeGate(started,limits.pageOperationMs);
        const prefix="SELECT CASE WHEN length(CAST(locator_key AS BLOB))=64 THEN locator_key ELSE NULL END AS locator_key FROM dh_memory_locator WHERE domain_id=? AND domain_pin=? AND scope_kind='workflow' AND scope_id=? AND field_key=? AND codec_id=? AND codec_version=?";
        const args=[identity.definitionId,identity.definitionKey,runId,key,field.codec.id,field.codec.version] as const;
        const row=after===''?tx.get<{locator_key:string|null}>(prefix+' ORDER BY dh_memory_locator.locator_key LIMIT 1',args):
          tx.get<{locator_key:string|null}>(prefix+' AND locator_key>? ORDER BY dh_memory_locator.locator_key LIMIT 1',[...args,after]);
        if (!row){complete=true;break;}
        examined++;
        if (typeof row.locator_key!=='string'||!/^[0-9a-f]{64}$/.test(row.locator_key)||!Object.hasOwn(payload,row.locator_key)) return rejected('STORE_CORRUPT');
        after=row.locator_key;
        const entry=payload[after];
        if (!entry) return rejected('STORE_CORRUPT');
        const view=this.#localEntry(a,key,entry.ref);
        if (view.kind!=='accepted') return view;
        const exact=localMemoryLocator(identity,view.value.ref,limits);
        if (exact.kind!=='accepted'||exact.value!==after) return rejected('STORE_CORRUPT');
        if (!currentLocalMemory(view.value,now)&&!(metadataOnly&&(view.value.status==='revoked'||view.value.status==='invalidated'))) continue;
        const item=project(a,view.value,after);
        if (item.kind!=='accepted') return item;
        records.push(item.value);
        if (view.value.status!=='revoked'&&view.value.status!=='invalidated') validUntil=Math.min(validUntil,memoryExpiry(view.value));
      }
      const cursor=complete?undefined:Object.freeze({token:randomUUID(),after,runId,defKey:bound.key,fieldKey:key,metadataOnly,
        memoryRevision:local.memory_revision,validityGeneration:meta.memory_validity_generation,policy});
      return accepted({value:{page:Object.freeze({records:Object.freeze(records),examined,complete,
        ...(cursor?{nextCursor:cursor.token}:{})}),...(cursor?{cursor}:{})},validUntil});
    },true,live);
    if (result.kind!=='accepted') return result;
    this.#memoryCursor=result.value.cursor;
    return accepted(result.value.page);
  }

  queryLocalMemory<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,request:MemoryQuery,live?:()=>RunView|undefined,
  ):DurableReply<MemoryPage<M[K]>> {
    return this.#queryLocal<I,M,S,O,C,K,MemoryRecord<M[K]>>(bound,runId,key,request,false,(a,view,locator)=>{
      const graph=this.#localGraph(a,key,view.ref,true);
      if(graph.kind!=='accepted') return graph;
      const stored=a.payload[locator];
      if(!stored||!('valueJson' in stored)) return rejected('STORE_CORRUPT');
      const value=decodeDurableValue(a.field.codec,stored.valueJson,a.limits,a.limits.maxRecordBytes);
      if (value.kind!=='accepted') return value;
      if (view.status!=='confirmed'&&view.status!=='observed'&&view.status!=='derived') return rejected('SCOPE_DENIED');
      return accepted(Object.freeze({ref:view.ref,value:value.value,status:view.status,sources:graph.value.sources,provenance:view.provenance,
        ...(view.validUntil===undefined?{}:{validUntil:view.validUntil})}));
    },live);
  }

  queryLocalMemoryMetadata<I,M extends object,S,O,C extends string,K extends keyof M & string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,key:K,request:MemoryQuery,live?:()=>RunView|undefined,
  ):DurableReply<LocalMemoryPage<MemoryMetadata>> {
    return this.#queryLocal<I,M,S,O,C,K,MemoryMetadata>(bound,runId,key,request,true,(_a,view)=>accepted(view),live);
  }

  /** 当前真实注册的共享领域与授权作用域；不将 ref 或注册摘要当作权限。 */
  #sharedDirect<M extends object,K extends keyof M & string,R>(
    domain:MemoryDomain<M>,key:K,scope:MemoryScope,id:string,revision:number,action:'memory-read'|'memory-write',
    use:(tx:SQLiteTransaction,meta:Metadata,ref:MemoryRef,field:MemoryField<M[K]>,limits:DurableStoreLimits,now:number)=>DurableReply<Readonly<{value:R;validUntil:number}>>,page=false,extraAuth:()=>boolean=()=>true,
  ):DurableReply<R> {
    if (this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const started=performance.now(),limits=this.#effective.limits;
    this.#creating=true;
    try {
      const registered=registeredMemoryDomain(this.#options.declarations,domain,limits);
      if (registered.kind!=='accepted') return registered;
      const ref=sharedMemoryRef(this.#options.namespace,registered.value,key,scope,id,revision,limits);
      if (ref.kind!=='accepted') return ref;
      const auth=()=>allowed(this.#options,'read')&&trustedDecision(()=>this.#options.policy.authorize({action,scope:ref.value.scope}))&&extraAuth();
      if (!auth()) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,limits.maxKeyBytes);
      if (owner.kind!=='accepted') return owner;
      return this.#timedTx(started,page?limits.pageOperationMs:limits.localOperationMs,tx=>{
        const meta=metadata(tx);
        if (!this.#current(meta)) return rejected<R>('REVISION_CONFLICT');
        if (!auth()||registeredMemoryDomain(this.#options.declarations,domain,limits).kind!=='accepted') return rejected<R>('SCOPE_DENIED');
        const clock=this.#observeMemoryClock(limits);
        if (clock.kind!=='accepted') return clock;
        const result=use(tx,meta,ref.value,domain.fields[key],limits,clock.value.wallMs);
        if (result.kind!=='accepted') return result;
        if (!auth()||registeredMemoryDomain(this.#options.declarations,domain,limits).kind!=='accepted') throw Error('DH_DURABLE_MEMORY_AUTH_CHANGED');
        const current=currentOwner(this.#options.policy,limits.maxKeyBytes);
        if (current.kind!=='accepted'||JSON.stringify(current.value)!==JSON.stringify(owner.value)) throw Error('DH_DURABLE_MEMORY_OWNER_CHANGED');
        const finalClock=this.#observeMemoryClock(limits);
        if (finalClock.kind!=='accepted'||finalClock.value.sourceId!==clock.value.sourceId||finalClock.value.wallMs<clock.value.wallMs) throw Error('DH_DURABLE_MEMORY_CLOCK_CHANGED');
        if (finalClock.value.wallMs>=result.value.validUntil) throw Error('DH_DURABLE_MEMORY_EXPIRED');
        return accepted(result.value.value);
      });
    } catch(error) {
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_AUTH_CHANGED') return rejected('SCOPE_DENIED');
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_OWNER_CHANGED') return {kind:'unknown',code:'OWNER_UNPROVEN'};
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_CLOCK_CHANGED') return {kind:'unknown',code:'CLOCK_UNPROVEN'};
      if (error instanceof Error&&error.message==='DH_DURABLE_MEMORY_EXPIRED') return rejected('SCOPE_DENIED');
      return failure(error);
    } finally {this.#creating=false;}
  }

  /** 按实际同域同字段同作用域索引检查精确事实历史，超限时拒绝而非忽略墓碑。 */
  #sharedFactAvailable(tx:SQLiteTransaction,meta:Metadata,entry:LocalMemoryEntry,limits:DurableStoreLimits):DurableReply<void> {
    const digest=memoryFactDigest(entry,entry.valueJson,limits);
    if (digest.kind!=='accepted') return digest;
    const ref=entry.ref,started=performance.now();
    let after='',examined=0;
    const args=[ref.domainId,ref.domainPin,ref.scope.kind,ref.scope.id,ref.fieldKey,ref.codecId,ref.codecVersion] as const;
    while(true){
      timeGate(started,limits.localOperationMs);
      const sql='SELECT CASE WHEN length(CAST(memory_id AS BLOB))<=? THEN memory_id ELSE NULL END AS memory_id,revision FROM dh_memory WHERE domain_id=? AND domain_pin=? AND scope_kind=? AND scope_id=? AND field_key=? AND codec_id=? AND codec_version=?';
      type Row={memory_id:string|null;revision:number};
      const row=after===''?tx.get<Row>(sql+' ORDER BY memory_id LIMIT 1',[limits.maxKeyBytes,...args]):
        tx.get<Row>(sql+' AND memory_id>? ORDER BY memory_id LIMIT 1',[limits.maxKeyBytes,...args,after]);
      if (!row) return accepted(undefined);
      if (++examined>limits.maxExaminedItems) return rejected('BOUND_EXCEEDED');
      if (!identifier(row.memory_id,limits.maxKeyBytes)||!natural(row.revision)) return rejected('STORE_CORRUPT');
      after=row.memory_id;
      const old=this.#sharedEntryRow(tx,meta,Object.freeze({...ref,id:after,revision:row.revision}),limits);
      if (old.kind!=='accepted') return old;
      if (old.value.retired.includes(digest.value)) return rejected('REVISION_CONFLICT');
      if (old.value.view.status==='confirmed'||old.value.view.status==='observed') {
        const current=memoryFactDigest(old.value.view,old.value.valueJson,limits);
        if (current.kind!=='accepted') return current;
        if (current.value===digest.value) return rejected('REVISION_CONFLICT');
      }
    }
  }

  /** 跨字段/领域只从受信清单重建完整引用，不替换源编码，也不扩大逻辑作用域。 */
  #resolveSharedRef(ref:MemoryRef,limits:DurableStoreLimits):DurableReply<Readonly<{ref:MemoryRef;domain:MemoryDomain<Record<string,unknown>>;field:MemoryField<unknown>}>> {
    const snapshot=canonicalDurableJson(ref,limits,limits.maxRecordBytes);
    if (snapshot.kind!=='accepted') return snapshot;
    if (!ref||typeof ref!=='object'||Array.isArray(ref)) return rejected('SCOPE_DENIED');
    const supplied=JSON.parse(snapshot.value) as MemoryRef;
    if (!identifier(supplied.domainId,limits.maxKeyBytes)||!identifier(supplied.domainPin,limits.maxKeyBytes)||
        !identifier(supplied.fieldKey,limits.maxKeyBytes)) return rejected('SCOPE_DENIED');
    const source=lookupRegisteredMemoryDomain(this.#options.declarations,supplied.domainId,supplied.domainPin,limits);
    if (source.kind!=='accepted') return source;
    const expected=sharedMemoryRef(this.#options.namespace,source.value,supplied.fieldKey,supplied.scope,supplied.id,supplied.revision,limits);
    if (expected.kind!=='accepted') return expected;
    const exact=canonicalDurableJson(expected.value,limits,limits.maxRecordBytes);
    if (exact.kind!=='accepted'||exact.value!==snapshot.value) return rejected('SCOPE_DENIED');
    return accepted({ref:expected.value,domain:source.value,field:source.value.fields[supplied.fieldKey]!});
  }

  /** T02b 直接共享采集。值只存 dh_memory，locator 与计量在同一事务更新。 */
  captureSharedMemory<M extends object,K extends keyof M & string>(
    domain:MemoryDomain<M>,key:K,scope:MemoryScope,candidate:MemoryCandidate<M[K]>,
  ):DurableReply<MemoryRef> {
    const dependency=derivedMemorySources(candidate,this.#effective.limits);
    if (dependency.kind!=='accepted') return dependency;
    const deps=dependency.value;
    const scopes:MemoryScope[]=[];
    for (const dep of deps) {
      const checked=snapshotSharedMemoryQuery({scope:dep.scope,limit:1,maxExamined:1},this.#effective.limits);
      if (checked.kind!=='accepted') return checked;
      scopes.push(checked.value.scope);
    }
    const sourceRead=()=>scopes.every(scope=>trustedDecision(()=>this.#options.policy.authorize({action:'memory-read',scope})));
    return this.#sharedDirect<M,K,MemoryRef>(domain,key,scope,randomUUID(),0,'memory-write',(tx,meta,ref,field,limits,now)=>{
      const proofs:Array<Readonly<{ref:MemoryRef;view:MemoryMetadata;generation:number;locator:string}>>=[];
      const vertices=new Set<string>();let edges=deps.length;
      const started=performance.now();
      for (const dep of deps) {
        timeGate(started,limits.localOperationMs);
        const expected=this.#resolveSharedRef(dep,limits);
        if (expected.kind!=='accepted') return expected;
        if (expected.value.ref.scope.kind!==ref.scope.kind||expected.value.ref.scope.id!==ref.scope.id) return rejected('SCOPE_DENIED');
        const old=this.#sharedEntry(tx,meta,expected.value.ref,limits,{now});
        if (old.kind!=='accepted') return old;
        if (!currentLocalMemory(old.value.view,now)) return rejected('SCOPE_DENIED');
        if (!old.value.closure||old.value.depth>=limits.maxDepth) return rejected('BOUND_EXCEEDED');
        for (const vertex of old.value.closure.vertices) vertices.add(vertex);
        edges+=old.value.closure.edges;
        if (vertices.size+1>limits.maxDependencyVertices||edges>limits.maxDependencyEdges) return rejected('BOUND_EXCEEDED');
        const loc=sharedMemoryLocator(this.#options.namespace,expected.value.ref,limits);
        if (loc.kind!=='accepted') return loc;
        proofs.push({ref:expected.value.ref,view:old.value.view,generation:old.value.generation,locator:loc.value});
      }
      if (proofs.length) {
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_dependency LIMIT ?)',[limits.maxDependencyEdges])?.n;
        if (count===undefined||count+proofs.length>limits.maxDependencyEdges) return rejected('BOUND_EXCEEDED');
      }
      const prepared=prepareDirectMemoryEntry(ref,field,candidate,now,limits,proofs.length?proofs:undefined);
      if (prepared.kind!=='accepted') return prepared;
      const entry=prepared.value;
      if (!proofs.length) {
        const fresh=this.#sharedFactAvailable(tx,meta,entry,limits);
        if (fresh.kind!=='accepted') return fresh;
      }
      const locator=sharedMemoryLocator(this.#options.namespace,ref,limits);
      if (locator.kind!=='accepted') return locator;
      const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_locator LIMIT ?)',[limits.maxMemoryRecords])?.n;
      const fieldCount=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory WHERE domain_id=? AND domain_pin=? AND scope_kind=? AND scope_id=? AND field_key=? AND codec_id=? AND codec_version=? AND status NOT IN (\'revoked\',\'invalidated\') LIMIT ?)',
        [ref.domainId,ref.domainPin,ref.scope.kind,ref.scope.id,key,ref.codecId,ref.codecVersion,field.maxEntries])?.n;
      if (count===undefined||count>=limits.maxMemoryRecords||fieldCount===undefined||fieldCount>=field.maxEntries||meta.subject_count>=limits.maxStageSubjects) return rejected('BOUND_EXCEEDED');
      const source=canonicalDurableJson({ref,origin:entry.origin,confirmation:entry.confirmation,provenance:entry.provenance,retired:entry.retired,...(proofs.length?{sources:proofs.map(p=>p.ref)}:{})},limits,limits.maxRecordBytes);
      if (source.kind!=='accepted') return source;
      const fields=[ref.id,ref.scope.kind,ref.scope.id,key,ref.domainId,ref.domainPin,ref.codecId,ref.codecVersion,ref.revision,
        entry.confirmation.status,Buffer.from(entry.valueJson),source.value,entry.validUntil??null,entry.retentionUntil] as const;
      const locatorFields=[locator.value,ref.scope.kind,ref.scope.id,key,ref.domainId,ref.domainPin,ref.codecId,ref.codecVersion,
        'shared',null,null,null,null,ref.id,ref.revision,meta.memory_validity_generation,'current'] as const;
      const edgesToWrite=proofs.map(p=>[locator.value,p.locator,p.ref.revision,p.generation] as const);
      const bytes=meta.logical_payload_bytes+logicalBytes(fields)+logicalBytes(locatorFields)+edgesToWrite.reduce((sum,edge)=>sum+logicalBytes(edge),0);
      if (!natural(bytes)||bytes>limits.maxPayloadBytes||!natural(meta.subject_count+1)) return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,limits,bytes-meta.logical_payload_bytes);
      tx.run('INSERT INTO dh_memory VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',fields);
      tx.run('INSERT INTO dh_memory_locator VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',locatorFields);
      for (const edge of edgesToWrite) tx.run('INSERT INTO dh_memory_dependency VALUES(?,?,?,?)',edge);
      if (tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+1 WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
          [bytes,meta.policy_revision,meta.policy_digest]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      requireDurableCapacity(this.#db,this.#identity.path,limits,0);
      return accepted({value:ref,validUntil:entry.validUntil??entry.retentionUntil});
    },false,sourceRead);
  }

  /** 共享值和元数据共用实际 locator、完整身份及规范 envelope 校验。 */
  #sharedEntryRow(tx:SQLiteTransaction,meta:Metadata,expected:MemoryRef,limits:DurableStoreLimits,cleanup=false):DurableReply<SharedMemoryEntry> {
      const locator=sharedMemoryLocator(this.#options.namespace,expected,limits);
      if (locator.kind!=='accepted') return locator;
      const row=tx.get<{value:Uint8Array|null;source_json:string;status:string;locator_status:string;generation:number;valid_until:number|null;retention_until:number}>(
        "SELECT m.value,m.source_json,m.status,l.status AS locator_status,l.validity_generation AS generation,m.valid_until,m.retention_until FROM dh_memory m JOIN dh_memory_locator l ON l.shared_id=m.memory_id WHERE l.locator_key=? AND l.kind='shared' AND l.status IN ('current','revoked','invalidated') AND l.validity_generation<=? AND l.revision=m.revision AND m.memory_id=? AND m.scope_kind=? AND m.scope_id=? AND m.field_key=? AND m.domain_id=? AND m.domain_pin=? AND m.codec_id=? AND m.codec_version=? AND m.revision=? AND l.scope_kind=m.scope_kind AND l.scope_id=m.scope_id AND l.field_key=m.field_key AND l.domain_id=m.domain_id AND l.domain_pin=m.domain_pin AND l.codec_id=m.codec_id AND l.codec_version=m.codec_version AND (m.value IS NULL OR length(m.value)<=?) AND length(CAST(m.source_json AS BLOB))<=?",
        [locator.value,meta.memory_validity_generation,expected.id,expected.scope.kind,expected.scope.id,expected.fieldKey,expected.domainId,expected.domainPin,expected.codecId,expected.codecVersion,expected.revision,limits.maxRecordBytes,limits.maxRecordBytes]);
      if (!row) return rejected('SCOPE_DENIED');
      const revoked=row.status==='revoked'||row.status==='invalidated';
      const derived=row.status==='derived';
      if (!natural(row.generation)||revoked!==(row.locator_status==='revoked'||row.locator_status==='invalidated')||revoked&&row.locator_status!==row.status||revoked&&row.value!==null||!revoked&&!(row.value instanceof Uint8Array)) return rejected('STORE_CORRUPT');
      const valueJson=row.value===null?'':Buffer.from(row.value).toString('utf8');
      if (row.value!==null&&!Buffer.from(valueJson).equals(Buffer.from(row.value))) return rejected('STORE_CORRUPT');
      const source:unknown=JSON.parse(row.source_json);
      const checked=canonicalDurableJson(source,limits,limits.maxRecordBytes);
      if (checked.kind!=='accepted'||checked.value!==row.source_json||!source||typeof source!=='object'||Array.isArray(source)||
          (!revoked&&(Object.keys(source).length!==(derived?6:5)||!Object.hasOwn(source,'ref')||!Object.hasOwn(source,'confirmation')||!Object.hasOwn(source,'provenance')))||
          (revoked&&(Object.keys(source).length!==3||!Object.hasOwn(source,'ref')||!Object.hasOwn(source,'status')||row.valid_until!==null))) return rejected('STORE_CORRUPT');
      const envelope=source as Record<string,unknown>;
      const entry=revoked?{...source,retentionUntil:row.retention_until}:
        {ref:envelope.ref,origin:envelope.origin,retired:envelope.retired,confirmation:envelope.confirmation,provenance:envelope.provenance,valueJson,
          retentionUntil:row.retention_until,...(row.valid_until===null?{}:{validUntil:row.valid_until})};
      const retired=memoryRetiredDigests(envelope.retired,limits);
      if (retired.kind!=='accepted') return retired;
      const view=inspectDirectMemoryEntry(entry,expected,expected,limits,derived);
      if (view.kind!=='accepted') return view;
      if (view.value.status!==row.status) return rejected('SCOPE_DENIED');
      if (derived&&memoryEpoch(row.generation)!==memoryEpoch(meta.memory_validity_generation)) {
        return accepted({view:Object.freeze({ref:expected,status:'invalidated',provenance:Object.freeze([]),confirmations:Object.freeze([]),
          retentionUntil:view.value.retentionUntil}),valueJson:cleanup?valueJson:'',sourceJson:row.source_json,sources:Object.freeze([]),generation:row.generation,depth:1,retired:retired.value,quarantined:true});
      }
      let sources:readonly MemoryRef[]=Object.freeze([]);
      if (!revoked&&!derived&&tx.get('SELECT 1 AS n FROM dh_memory_dependency WHERE dependent_key=? LIMIT 1',[locator.value])) return rejected('STORE_CORRUPT');
      if (derived) {
        if (!Array.isArray(envelope.sources)||envelope.sources.length<1) return rejected('STORE_CORRUPT');
        if (envelope.sources.length>Math.min(limits.maxDependencyEdges,limits.maxDependencyVertices-1)) return rejected('BOUND_EXCEEDED');
        const refs:MemoryRef[]=[],ids=new Set<string>();
        for (const dep of envelope.sources as MemoryRef[]) {
          if (!dep||typeof dep!=='object'||!natural(dep.revision)||!identifier(dep.id,limits.maxKeyBytes)||dep.id===expected.id||ids.has(dep.id)) return rejected('STORE_CORRUPT');
          const wanted=this.#resolveSharedRef(dep,limits);
          if (wanted.kind!=='accepted') return wanted;
          if (wanted.value.ref.scope.kind!==expected.scope.kind||wanted.value.ref.scope.id!==expected.scope.id) return rejected('SCOPE_DENIED');
          ids.add(dep.id);refs.push(wanted.value.ref);
        }
        sources=Object.freeze(refs);
      }
      return accepted({view:view.value,valueJson,sourceJson:row.source_json,sources,generation:row.generation,depth:1,retired:retired.value,...(revoked?{}:{origin:envelope.origin as MemoryCandidate<unknown>['origin']})});
  }

  /** 有界后序 DAG 核验：共享祖先复用已验证结果，回边/修订冲突/额外边均拒绝。 */
  #sharedEntry(tx:SQLiteTransaction,meta:Metadata,expected:MemoryRef,limits:DurableStoreLimits,use?:Readonly<{now:number}>):DurableReply<SharedMemoryEntry> {
    const registered=this.#resolveSharedRef(expected,limits);
    if (registered.kind!=='accepted') return registered;
    const first=this.#sharedEntryRow(tx,meta,registered.value.ref,limits);
    if (first.kind!=='accepted') return first;
    if (use&&!currentLocalMemory(first.value.view,use.now)) use=undefined;
    type Frame={entry:SharedMemoryEntry;index:number;parents:SharedMemoryEntry[];pathDepth:number};
    const stack:Frame[]=[{entry:first.value,index:0,parents:[],pathDepth:1}];
    const active=new Set<string>([expected.id]),done=new Map<string,SharedMemoryEntry>();
    let examinedEdges=0;
    const started=performance.now();
    while (stack.length) {
      timeGate(started,limits.localOperationMs);
      const frame=stack[stack.length-1]!,current=frame.entry,ref=current.view.ref;
      if (frame.index<current.sources.length) {
        const wanted=current.sources[frame.index++]!;
        if (++examinedEdges>limits.maxDependencyEdges||frame.pathDepth>=limits.maxDepth) return rejected('BOUND_EXCEEDED');
        if (active.has(wanted.id)) return rejected('STORE_CORRUPT');
        const dependentKey=sharedMemoryLocator(this.#options.namespace,ref,limits),sourceKey=sharedMemoryLocator(this.#options.namespace,wanted,limits);
        if (dependentKey.kind!=='accepted'||sourceKey.kind!=='accepted') return rejected('SCOPE_DENIED');
        const edge=tx.get<{source_revision:number;source_generation:number}>('SELECT source_revision,source_generation FROM dh_memory_dependency WHERE dependent_key=? AND source_key=?',[dependentKey.value,sourceKey.value]);
        if (!edge||edge.source_revision!==wanted.revision) return rejected('STORE_CORRUPT');
        const cached=done.get(wanted.id);
        if (!cached&&active.size+done.size>=limits.maxDependencyVertices) return rejected('BOUND_EXCEEDED');
        const prior=cached?accepted(cached):this.#sharedEntryRow(tx,meta,wanted,limits);
        if (prior.kind!=='accepted') return prior;
        const old=prior.value;
        const actual=canonicalDurableJson(old.view.ref,limits,limits.maxRecordBytes),requested=canonicalDurableJson(wanted,limits,limits.maxRecordBytes);
        if (actual.kind!=='accepted'||requested.kind!=='accepted'||actual.value!==requested.value||old.generation!==edge.source_generation||
            !['confirmed','observed','derived'].includes(old.view.status)||memoryExpiry(current.view)>memoryExpiry(old.view)||
            current.view.confirmations.some(c=>c.confirmedAt===undefined||old.view.confirmations.some(o=>o.confirmedAt!==undefined&&c.confirmedAt!<o.confirmedAt))) return rejected('SCOPE_DENIED');
        if (cached) frame.parents.push(cached);
        else {active.add(wanted.id);stack.push({entry:old,index:0,parents:[],pathDepth:frame.pathDepth+1});}
        continue;
      }
      if (current.view.status==='derived') {
        const locator=sharedMemoryLocator(this.#options.namespace,ref,limits);
        if (locator.kind!=='accepted') return locator;
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_memory_dependency WHERE dependent_key=? LIMIT ?)',[locator.value,current.sources.length+1])?.n;
        if (count!==current.sources.length||frame.parents.length!==current.sources.length) return rejected('STORE_CORRUPT');
        const merged=mergeMemoryProvenance(frame.parents.map(e=>e.view),limits);
        if (merged.kind!=='accepted') return merged;
        const exact=canonicalDurableJson(merged.value,limits,limits.maxRecordBytes),stored=canonicalDurableJson(current.view.provenance,limits,limits.maxRecordBytes);
        if (exact.kind!=='accepted'||stored.kind!=='accepted'||exact.value!==stored.value) return rejected('SCOPE_DENIED');
      }
      if (use&&current.origin) {
        const binding=this.#resolveSharedRef(ref,limits);
        if (binding.kind!=='accepted') return binding;
        if (!trustedDecision(()=>this.#options.policy.authorize({action:'memory-read',scope:ref.scope}))) return rejected('SCOPE_DENIED');
        const check=revalidateMemoryValue(binding.value.field,current.view,current.origin,current.valueJson,current.sources,use.now,limits);
        if (check.kind!=='accepted') return check;
      }
      const depth=frame.parents.reduce((max,e)=>Math.max(max,e.depth+1),1);
      if (depth>limits.maxDepth) return rejected('BOUND_EXCEEDED');
      const verified={...current,depth};
      done.set(ref.id,verified);active.delete(ref.id);stack.pop();
      stack[stack.length-1]?.parents.push(verified);
    }
    const result=done.get(expected.id);
    return result?accepted({...result,closure:{vertices:Object.freeze([...done.keys()]),refs:Object.freeze([...done.values()].map(e=>e.view.ref)),edges:examinedEdges}}):rejected('STORE_CORRUPT');
  }

  /** 交接只传递同一个当前引用，不复制值或转移权限；收件方必须仍具备当前源读取权限。 */
  handoffSharedMemory<M extends object,K extends keyof M & string>(
    domain:MemoryDomain<M>,key:K,ref:MemoryRef,target:MemoryScope,
  ):DurableReply<MemoryRef> {
    const limits=this.#effective.limits;
    const snapshot=canonicalDurableJson(ref,limits,limits.maxRecordBytes);
    if (snapshot.kind!=='accepted') return snapshot;
    const destination=canonicalDurableJson(target,limits,limits.maxRecordBytes);
    if (destination.kind!=='accepted') return destination;
    if (!ref||typeof ref!=='object'||Array.isArray(ref)||!target||typeof target!=='object'||Array.isArray(target)) return rejected('SCOPE_DENIED');
    const supplied=JSON.parse(snapshot.value) as MemoryRef;
    const recipient=JSON.parse(destination.value) as MemoryScope;
    if (Object.keys(recipient).length!==2||!identifier(recipient.id,limits.maxKeyBytes)||
        !['workflow','app','user','session','task'].includes(recipient.kind)||recipient.kind==='app'&&recipient.id!==this.#options.namespace) return rejected('SCOPE_DENIED');
    // task 为 Host 管理的逻辑成员资格，非 SDK Run 主键；当前授权在事务前、中、后重复核验。
    const runId=recipient.kind==='workflow'?recipient.id:undefined;
    let declaredTarget:(()=>boolean)|undefined;
    let targetManifest:DurableRebindManifest|undefined;
    const targetAuth=()=> (!declaredTarget||declaredTarget())&&allowed(this.#options,'read',runId)&&trustedDecision(()=>this.#options.policy.authorize(
      {action:'memory-read',scope:recipient,...(runId?{runId}:{})}));
    return this.#sharedDirect<M,K,MemoryRef>(domain,key,supplied.scope,supplied.id,supplied.revision,'memory-read',(tx,meta,expected,_field,p,now)=>{
      const canonical=canonicalDurableJson(expected,p,p.maxRecordBytes);
      if (canonical.kind!=='accepted'||canonical.value!==snapshot.value) return rejected('SCOPE_DENIED');
      if (runId) {
        const targetRun=tx.get<{def_key:string}>("SELECT def_key FROM dh_runs WHERE run_id=? AND scope_id=? AND phase='CREATED' AND owner_incarnation IS NULL AND stop_intent='none'",[runId,this.#options.namespace]);
        if (!targetRun) return rejected('SCOPE_DENIED');
        const binding=this.#memoryTargets.get(targetRun.def_key);
        targetManifest=binding?.manifest;
        declaredTarget=()=>!!binding&&binding.policy===this.#effective&&binding.current()&&registeredMemoryDomain(binding.manifest,domain,p).kind==='accepted';
        if (!declaredTarget()) return rejected('SCOPE_DENIED');
      }
      const old=this.#sharedEntry(tx,meta,expected,p,{now});
      if (old.kind!=='accepted') return old;
      if (!currentLocalMemory(old.value.view,now)) return rejected('SCOPE_DENIED');
      if (runId) {
        const base=declaredTarget,manifest=targetManifest,closure=old.value.closure;
        if (!base||!manifest||!closure) return rejected('SCOPE_DENIED');
        declaredTarget=()=>base()&&closure.refs.every(ref=>{
          const actual=this.#resolveSharedRef(ref,p);
          return actual.kind==='accepted'&&registeredMemoryDomain(manifest,actual.value.domain,p).kind==='accepted';
        });
        if (!declaredTarget()) return rejected('SCOPE_DENIED');
      }
      return accepted({value:old.value.view.ref,validUntil:memoryExpiry(old.value.view)});
    },false,targetAuth);
  }

  /** 内部失效只核对结构，不调用业务确认、也不把其他 Run 的值或证明交付调用者。 */
  #invalidationLocalAccess(tx:SQLiteTransaction,meta:Metadata,runId:string,defKey:string,fieldKey:string,limits:DurableStoreLimits):
    DurableReply<LocalMemoryAccess<unknown>|undefined> {
    const binding=this.#memoryTargets.get(defKey);
    if(!binding||binding.policy!==this.#effective||!binding.current()) return accepted(undefined);
    const field=binding.field(fieldKey);
    if(!field||!field.scopes.includes('workflow')) return rejected('STORE_CORRUPT');
    const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,
      [runId,this.#options.namespace,defKey,limits.maxCheckpointBytes,limits.maxRecordBytes]);
    if(!row) return rejected('STORE_CORRUPT');
    // 尚无活跃执行器协调合同，不能直接修改被拥有或已推进的 Run。
    if(row.phase!=='CREATED'||row.owner_incarnation!==null||row.stop_intent!=='none') return accepted(undefined);
    const initial=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
    if(initial.kind!=='accepted') return initial;
    const effective=intersectDurableLimits(initial.value,binding.limits);
    if(effective.kind!=='accepted') return effective;
    const bounded=intersectDurableLimits(effective.value,limits);
    if(bounded.kind!=='accepted') return bounded;
    const p=bounded.value;
    const local=tx.get<LocalMemoryRow>('SELECT revision,memory_revision,local_memory FROM '+durableDefinitionTable(defKey)+
      ' WHERE run_id=? AND scope_id=? AND def_key=? AND length(local_memory)<=?', [runId,row.scope_id,defKey,p.maxLocalMemoryBytes]);
    if(!local||local.revision!==row.revision||!natural(local.memory_revision)||!(local.local_memory instanceof Uint8Array)) return rejected('STORE_CORRUPT');
    const encoded=Buffer.from(local.local_memory).toString('utf8');
    if(!Buffer.from(encoded).equals(Buffer.from(local.local_memory))) return rejected('STORE_CORRUPT');
    const payload=decodeLocalMemoryPayload(encoded,p);
    if(payload.kind!=='accepted') return payload;
    return accepted({tx,meta,row,local,identity:{namespace:this.#options.namespace,runId,definitionId:binding.definitionId,definitionKey:defKey},
      field,payload:payload.value,limits:p,now:row.last_trusted_ms,manifest:binding.manifest,sourceAuth:()=>true});
  }

  /** 统一有界反向闭包。每个实际 local blob 只更新一次；无法获得当前绑定/超限时保守隔离全部派生。 */
  #planMemoryInvalidation<T>(tx:SQLiteTransaction,meta:Metadata,ref:MemoryRef,locator:string,limits:DurableStoreLimits,
    localRoot?:LocalMemoryAccess<T>):DurableReply<MemoryInvalidationPlan> {
    const fallback=():DurableReply<MemoryInvalidationPlan>=>accepted({delta:0,quarantine:true,apply:()=>{}});
    let delta=0,examined=0,graphWork=0;
    const started=performance.now(),seen=new Set<string>([locator]);
    const rootLocal=localRoot?this.#localNode(localRoot,ref.fieldKey,ref):undefined;
    if(rootLocal&&rootLocal.kind!=='accepted') return rootLocal;
    const rootShared=localRoot?undefined:this.#sharedEntryRow(tx,meta,ref,limits,true);
    if(rootShared&&rootShared.kind!=='accepted') return rootShared;
    const rootGeneration=rootLocal?.value.generation??rootShared?.value.generation;
    if(rootGeneration===undefined) return rejected('STORE_CORRUPT');
    const queue:Array<Readonly<{ref:MemoryRef;key:string;depth:number;generation:number}>>=[{ref,key:locator,depth:1,generation:rootGeneration}];
    const sharedUpdates:Array<Readonly<{id:string;key:string;revision:number;source:string}>>=[];
    const localUpdates:Array<Readonly<{key:string;revision:number}>>=[];
    type LocalGroup={access:LocalMemoryAccess<unknown>;payload:Record<string,LocalMemoryPayload[string]>;root:boolean};
    const groups=new Map<string,LocalGroup>(),contexts=new Map<string,LocalMemoryAccess<unknown>>();
    const groupKey=(defKey:string,runId:string)=>JSON.stringify([defKey,runId]);
    const rootKey=localRoot?groupKey(localRoot.identity.definitionKey,localRoot.identity.runId):undefined;
    for(let i=0;i<queue.length;i++){
      const parent=queue[i]!;
      let after='';
      while(true){
        timeGate(started,limits.localOperationMs);
        type Edge={dependent_key:string|null;source_revision:number;source_generation:number;shared_id:string|null;revision:number;status:string;generation:number;kind:string;
          local_run_id:string|null;local_def_key:string|null;local_record_id:string|null;field_key:string|null};
        const sql='SELECT CASE WHEN length(d.dependent_key)=64 THEN d.dependent_key ELSE NULL END AS dependent_key,d.source_revision,d.source_generation,CASE WHEN length(CAST(l.shared_id AS BLOB))<=? THEN l.shared_id ELSE NULL END AS shared_id,l.revision,l.status,l.validity_generation AS generation,l.kind,CASE WHEN length(CAST(l.local_run_id AS BLOB))<=? THEN l.local_run_id ELSE NULL END AS local_run_id,CASE WHEN length(l.local_def_key)=64 THEN l.local_def_key ELSE NULL END AS local_def_key,CASE WHEN length(CAST(l.local_record_id AS BLOB))<=? THEN l.local_record_id ELSE NULL END AS local_record_id,CASE WHEN length(CAST(l.field_key AS BLOB))<=? THEN l.field_key ELSE NULL END AS field_key FROM dh_memory_dependency d JOIN dh_memory_locator l ON l.locator_key=d.dependent_key WHERE d.source_key=?';
        const args=[limits.maxKeyBytes,limits.maxKeyBytes,limits.maxKeyBytes,limits.maxKeyBytes,parent.key] as const;
        const row=after===''?tx.get<Edge>(sql+' ORDER BY d.dependent_key LIMIT 1',args):
          tx.get<Edge>(sql+' AND d.dependent_key>? ORDER BY d.dependent_key LIMIT 1',[...args,after]);
        if(!row) break;
        if(++examined>limits.maxDependencyEdges||parent.depth>=limits.maxDepth) return fallback();
        if(typeof row.dependent_key!=='string'||!/^[0-9a-f]{64}$/.test(row.dependent_key)||!natural(row.generation)) return rejected('STORE_CORRUPT');
        after=row.dependent_key;
        if(row.status==='invalidated'||row.status==='revoked'||memoryEpoch(row.generation)<memoryEpoch(meta.memory_validity_generation)) continue;
        if(row.status!=='current'||row.source_revision!==parent.ref.revision||row.source_generation!==parent.generation||
          !natural(row.revision)||!natural(row.revision+1)||after===locator) return rejected('STORE_CORRUPT');
        const already=seen.has(after);
        if(!already&&seen.size>=limits.maxDependencyVertices) return fallback();
        let dependent:MemoryRef;
        if(row.kind==='local'){
          if(!identifier(row.local_run_id,limits.maxKeyBytes)||!identifier(row.local_record_id,limits.maxKeyBytes)||
             !row.local_def_key||!/^[0-9a-f]{64}$/.test(row.local_def_key)||!identifier(row.field_key,limits.maxKeyBytes)) return rejected('STORE_CORRUPT');
          const gkey=groupKey(row.local_def_key,row.local_run_id),ckey=JSON.stringify([gkey,row.field_key]);
          let a=contexts.get(ckey);
          if(!a){
            const loaded=this.#invalidationLocalAccess(tx,meta,row.local_run_id,row.local_def_key,row.field_key,limits);
            if(loaded.kind!=='accepted') return loaded.kind==='rejected'&&loaded.code==='BOUND_EXCEEDED'?fallback():loaded;
            if(!loaded.value) return fallback();
            a=loaded.value;contexts.set(ckey,a);
          }
          if(parent.ref.location.kind==='local'&&(parent.ref.location.runId!==a.identity.runId||parent.ref.domainPin!==a.identity.definitionKey||parent.ref.fieldKey!==row.field_key))
            return rejected('STORE_CORRUPT');
          const expected=localMemoryRef(a.identity,row.field_key,a.field,row.local_record_id,row.revision,a.limits);
          if(expected.kind!=='accepted') return expected;
          dependent=expected.value;
          const graph=this.#localGraph(a,row.field_key,dependent,false);
          if(graph.kind!=='accepted') return graph.kind==='rejected'&&graph.code==='BOUND_EXCEEDED'?fallback():graph;
          graphWork+=graph.value.edges+graph.value.vertices.length;
          if(graphWork>limits.maxDependencyEdges+limits.maxDependencyVertices) return fallback();
          const proof=graph.value;
          const parentRef=proof.sources.find(s=>s.id===parent.ref.id);
          const wanted=canonicalDurableJson(parent.ref,limits,limits.maxRecordBytes),actual=canonicalDurableJson(parentRef,limits,limits.maxRecordBytes);
          if(proof.locator!==after||proof.generation!==row.generation||proof.view.status!=='derived'||wanted.kind!=='accepted'||actual.kind!=='accepted'||wanted.value!==actual.value)
            return rejected('STORE_CORRUPT');
          if(already) continue;
          let group=groups.get(gkey);
          if(!group){group={access:a,payload:{...a.payload},root:gkey===rootKey};groups.set(gkey,group);}
          const next=Object.freeze({...dependent,revision:dependent.revision+1});
          group.payload[after]={ref:next,status:'invalidated',retired:proof.stored.retired,retentionUntil:proof.view.retentionUntil};
          delta+=logicalBytes([next.revision,'invalidated'])-logicalBytes([dependent.revision,'current']);
          localUpdates.push({key:after,revision:dependent.revision});
        }else if(row.kind==='shared'){
          if(parent.ref.location.kind==='local'||!identifier(row.shared_id,limits.maxKeyBytes)) return rejected('STORE_CORRUPT');
          const stored=tx.get<{source_json:string}>('SELECT source_json FROM dh_memory WHERE memory_id=? AND revision=? AND length(CAST(source_json AS BLOB))<=?',[row.shared_id,row.revision,limits.maxRecordBytes]);
          if(!stored) return rejected('STORE_CORRUPT');
          const envelope:unknown=JSON.parse(stored.source_json);
          if(!envelope||typeof envelope!=='object'||Array.isArray(envelope)) return rejected('STORE_CORRUPT');
          const resolved=this.#resolveSharedRef((envelope as {ref:MemoryRef}).ref,limits);
          if(resolved.kind!=='accepted') return resolved;
          dependent=resolved.value.ref;
          if(dependent.id!==row.shared_id||dependent.revision!==row.revision||dependent.scope.kind!==parent.ref.scope.kind||dependent.scope.id!==parent.ref.scope.id) return rejected('STORE_CORRUPT');
          const key=sharedMemoryLocator(this.#options.namespace,dependent,limits);
          if(key.kind!=='accepted'||key.value!==after) return rejected('SCOPE_DENIED');
          const old=this.#sharedEntry(tx,meta,dependent,limits);
          if(old.kind!=='accepted') return old.kind==='rejected'&&old.code==='BOUND_EXCEEDED'?fallback():old;
          graphWork+=(old.value.closure?.edges??0)+(old.value.closure?.vertices.length??0);
          if(graphWork>limits.maxDependencyEdges+limits.maxDependencyVertices) return fallback();
          const parentRef=old.value.sources.find(s=>s.id===parent.ref.id);
          const expected=canonicalDurableJson(parent.ref,limits,limits.maxRecordBytes),actual=canonicalDurableJson(parentRef,limits,limits.maxRecordBytes);
          if(old.value.view.status!=='derived'||old.value.generation!==row.generation||expected.kind!=='accepted'||actual.kind!=='accepted'||expected.value!==actual.value)
            return rejected('STORE_CORRUPT');
          if(already) continue;
          const next={...dependent,revision:dependent.revision+1};
          const source=canonicalDurableJson({ref:next,status:'invalidated',retired:old.value.retired},limits,limits.maxRecordBytes);
          if(source.kind!=='accepted') return source;
          const view=old.value.view;
          delta+=logicalBytes([next.revision,'invalidated',source.value,next.revision,'invalidated'])-
            logicalBytes([dependent.revision,'derived',Buffer.from(old.value.valueJson),old.value.sourceJson,view.validUntil??null,dependent.revision,'current']);
          sharedUpdates.push({id:dependent.id,key:after,revision:dependent.revision,source:source.value});
        }else return rejected('STORE_CORRUPT');
        seen.add(after);
        queue.push({ref:dependent,key:after,depth:parent.depth+1,generation:row.generation});
      }
    }
    const writes:Array<Readonly<{a:LocalMemoryAccess<unknown>;blob:Buffer;next:number}>>=[];
    let localPayload:LocalMemoryPayload|undefined;
    for(const group of groups.values()){
      const a=group.access;
      if(group.root){localPayload=group.payload;continue;}
      const encoded=canonicalDurableJson(group.payload,a.limits,a.limits.maxLocalMemoryBytes);
      if(encoded.kind!=='accepted') return encoded.kind==='rejected'&&encoded.code==='BOUND_EXCEEDED'?fallback():encoded;
      const blob=Buffer.from(encoded.value),next=a.local.memory_revision+1;
      if(!natural(next)) return fallback();
      delta+=blob.byteLength-a.local.local_memory.byteLength+logicalBytes([next])-logicalBytes([a.local.memory_revision]);
      writes.push({a,blob,next});
    }
    return accepted({delta,quarantine:false,...(localPayload?{localPayload}:{}),apply:()=>{
      for(const group of groups.values()){
        const binding=this.#memoryTargets.get(group.access.identity.definitionKey);
        if(!binding||binding.policy!==this.#effective||!binding.current()) throw Error('DH_DURABLE_MEMORY_AUTH_CHANGED');
      }
      for(const {a,blob,next} of writes){
        if(tx.run('UPDATE '+durableDefinitionTable(a.identity.definitionKey)+' SET local_memory=?,memory_revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND memory_revision=?',
          [blob,next,a.identity.runId,a.row.scope_id,a.identity.definitionKey,a.row.revision,a.local.memory_revision]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      }
      for(const row of localUpdates){
        if(tx.run("UPDATE dh_memory_locator SET revision=revision+1,status='invalidated' WHERE locator_key=? AND revision=? AND status='current'",[row.key,row.revision]).changes!==1)
          throw Error('DH_DURABLE_MEMORY_CAS');
      }
      for(const row of sharedUpdates){
        if(tx.run("UPDATE dh_memory SET revision=revision+1,status='invalidated',value=NULL,source_json=?,valid_until=NULL WHERE memory_id=? AND revision=? AND status='derived'",
          [row.source,row.id,row.revision]).changes!==1||
          tx.run("UPDATE dh_memory_locator SET revision=revision+1,status='invalidated' WHERE locator_key=? AND revision=? AND status='current'",
          [row.key,row.revision]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      }
    }});
  }

  /** 同一共享记录的直接修正，不创建第二份值；旧版本引用不可再读或改。 */
  correctSharedMemory<M extends object,K extends keyof M & string>(
    domain:MemoryDomain<M>,key:K,ref:MemoryRef,candidate:MemoryCandidate<M[K]>,
  ):DurableReply<MemoryRef> {
    const snapshot=canonicalDurableJson(ref,this.#effective.limits,this.#effective.limits.maxRecordBytes);
    if (snapshot.kind!=='accepted') return snapshot;
    if (!ref||typeof ref!=='object'||Array.isArray(ref)) return rejected('SCOPE_DENIED');
    const supplied=JSON.parse(snapshot.value) as MemoryRef;
    const result=this.#sharedDirect<M,K,MemoryRef>(domain,key,supplied.scope,supplied.id,supplied.revision,'memory-write',(tx,meta,expected,field,limits,now)=>{
      const canonical=canonicalDurableJson(expected,limits,limits.maxRecordBytes);
      if (canonical.kind!=='accepted'||canonical.value!==snapshot.value) return rejected('SCOPE_DENIED');
      const old=this.#sharedEntry(tx,meta,expected,limits);
      if (old.kind!=='accepted') return old;
      if (!currentLocalMemory(old.value.view,now)) return rejected('SCOPE_DENIED');
      const locator=sharedMemoryLocator(this.#options.namespace,expected,limits);
      if (locator.kind!=='accepted') return locator;
      if (old.value.view.status==='derived') return rejected('SCOPE_DENIED');
      const invalidation=this.#planMemoryInvalidation(tx,meta,expected,locator.value,limits);
      if (invalidation.kind!=='accepted') return invalidation;
      const nextGeneration=advanceMemoryGeneration(meta.memory_validity_generation,invalidation.value.quarantine);
      if (!natural(nextGeneration)) return rejected('BOUND_EXCEEDED');
      if (!natural(expected.revision+1)) return rejected('BOUND_EXCEEDED');
      const next:MemoryRef=Object.freeze({...expected,revision:expected.revision+1});
      const prepared=prepareDirectMemoryEntry(next,field,candidate,now,limits);
      if (prepared.kind!=='accepted') return prepared;
      const entry=prepared.value,view=old.value.view;
      if (entry.provenance[0]?.sourceId!==view.provenance[0]?.sourceId||
          entry.provenance[0]?.revision===view.provenance[0]?.revision) return rejected('REVISION_CONFLICT');
      const available=this.#sharedFactAvailable(tx,meta,entry,limits);
      if (available.kind!=='accepted') return available;
      const fingerprint=memoryFactDigest(view,old.value.valueJson,limits);
      if (fingerprint.kind!=='accepted') return fingerprint;
      const retired=retireMemoryFact(old.value.retired,fingerprint.value,limits);
      if (retired.kind!=='accepted') return retired;
      const source=canonicalDurableJson({ref:next,origin:entry.origin,confirmation:entry.confirmation,provenance:entry.provenance,retired:retired.value},limits,limits.maxRecordBytes);
      if (source.kind!=='accepted') return source;
      const fields=[next.revision,entry.confirmation.status,Buffer.from(entry.valueJson),source.value,entry.validUntil??null,entry.retentionUntil] as const;
      const previous=[expected.revision,view.status,Buffer.from(old.value.valueJson),old.value.sourceJson,view.validUntil??null,view.retentionUntil] as const;
      const bytes=meta.logical_payload_bytes+invalidation.value.delta+logicalBytes(fields)+logicalBytes([next.revision])-logicalBytes(previous)-logicalBytes([expected.revision]);
      if (!natural(bytes)||(bytes>limits.maxPayloadBytes&&bytes>meta.logical_payload_bytes)) return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
      invalidation.value.apply();
      if (tx.run('UPDATE dh_memory SET revision=?,status=?,value=?,source_json=?,valid_until=?,retention_until=? WHERE memory_id=? AND revision=?',
          [...fields,expected.id,expected.revision]).changes!==1||
          tx.run("UPDATE dh_memory_locator SET revision=? WHERE locator_key=? AND revision=? AND status='current' AND validity_generation<=?",
          [next.revision,locator.value,expected.revision,meta.memory_validity_generation]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,memory_validity_generation=? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND memory_validity_generation=?',
          [bytes,nextGeneration,meta.policy_revision,meta.policy_digest,meta.logical_payload_bytes,meta.memory_validity_generation]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      requireDurableCapacity(this.#db,this.#identity.path,limits,0);
      return accepted({value:next,validUntil:entry.validUntil??entry.retentionUntil});
    });
    if (result.kind==='accepted') this.#sharedCursor=undefined;
    return result;
  }

  /** 共享撤销与移除仅保留无值墓碑；同一事务更新值表、索引和逻辑计量。 */
  revokeSharedMemory<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,ref:MemoryRef):DurableReply<void> {
    const snapshot=canonicalDurableJson(ref,this.#effective.limits,this.#effective.limits.maxRecordBytes);
    if (snapshot.kind!=='accepted') return snapshot;
    if (!ref||typeof ref!=='object'||Array.isArray(ref)) return rejected('SCOPE_DENIED');
    const supplied=JSON.parse(snapshot.value) as MemoryRef;
    const result=this.#sharedDirect<M,K,void>(domain,key,supplied.scope,supplied.id,supplied.revision,'memory-write',(tx,meta,expected,_field,limits)=>{
      const canonical=canonicalDurableJson(expected,limits,limits.maxRecordBytes);
      if (canonical.kind!=='accepted'||canonical.value!==snapshot.value) return rejected('SCOPE_DENIED');
      const old=this.#sharedEntryRow(tx,meta,expected,limits,true);
      if (old.kind!=='accepted') return old;
      if (!old.value.quarantined&&(old.value.view.status==='revoked'||old.value.view.status==='invalidated')) return accepted({value:undefined,validUntil:Number.MAX_SAFE_INTEGER});
      const locator=sharedMemoryLocator(this.#options.namespace,expected,limits);
      if (locator.kind!=='accepted') return locator;
      const invalidation=old.value.quarantined?accepted({delta:0,quarantine:false,apply:()=>{}}):this.#planMemoryInvalidation(tx,meta,expected,locator.value,limits);
      if (invalidation.kind!=='accepted') return invalidation;
      const nextGeneration=advanceMemoryGeneration(meta.memory_validity_generation,invalidation.value.quarantine);
      if (!natural(nextGeneration)) return rejected('BOUND_EXCEEDED');
      if (!natural(expected.revision+1)) return rejected('BOUND_EXCEEDED');
      const next:MemoryRef=Object.freeze({...expected,revision:expected.revision+1});
      let retired=old.value.retired;
      if (old.value.view.status==='confirmed'||old.value.view.status==='observed') {
        const fingerprint=memoryFactDigest(old.value.view,old.value.valueJson,limits);
        if (fingerprint.kind!=='accepted') return fingerprint;
        const history=retireMemoryFact(retired,fingerprint.value,limits);
        if (history.kind!=='accepted') return history;
        retired=history.value;
      }
      const source=canonicalDurableJson({ref:next,status:'revoked',retired},limits,limits.maxRecordBytes);
      if (source.kind!=='accepted') return source;
      const view=old.value.view;
      const fields=[next.revision,'revoked',null,source.value,null,view.retentionUntil] as const;
      const previousValidity=old.value.quarantined?tx.get<{valid_until:number|null}>("SELECT valid_until FROM dh_memory WHERE memory_id=? AND revision=? AND status='derived'",[expected.id,expected.revision]):undefined;
      if (old.value.quarantined&&!previousValidity) return rejected('STORE_CORRUPT');
      const previous=[expected.revision,old.value.quarantined?'derived':view.status,Buffer.from(old.value.valueJson),old.value.sourceJson,
        previousValidity?previousValidity.valid_until:view.validUntil??null,view.retentionUntil] as const;
      const bytes=meta.logical_payload_bytes+invalidation.value.delta+logicalBytes(fields)+logicalBytes([next.revision,'revoked'])-
        logicalBytes(previous)-logicalBytes([expected.revision,'current']);
      if (!natural(bytes)||(bytes>limits.maxPayloadBytes&&bytes>meta.logical_payload_bytes)) return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
      invalidation.value.apply();
      if (tx.run('UPDATE dh_memory SET revision=?,status=?,value=?,source_json=?,valid_until=?,retention_until=? WHERE memory_id=? AND revision=?',
          [...fields,expected.id,expected.revision]).changes!==1||
          tx.run("UPDATE dh_memory_locator SET revision=?,status='revoked' WHERE locator_key=? AND revision=? AND status='current' AND validity_generation<=?",
          [next.revision,locator.value,expected.revision,meta.memory_validity_generation]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,memory_validity_generation=? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND memory_validity_generation=?',
          [bytes,nextGeneration,meta.policy_revision,meta.policy_digest,meta.logical_payload_bytes,meta.memory_validity_generation]).changes!==1) throw Error('DH_DURABLE_MEMORY_CAS');
      requireDurableCapacity(this.#db,this.#identity.path,limits,0);
      return accepted({value:undefined,validUntil:Number.MAX_SAFE_INTEGER});
    });
    if (result.kind==='accepted') this.#sharedCursor=undefined;
    return result;
  }

  removeSharedMemory<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,ref:MemoryRef):DurableReply<void> {
    return this.revokeSharedMemory(domain,key,ref);
  }

  #readShared<M extends object,K extends keyof M & string,R>(
    domain:MemoryDomain<M>,key:K,ref:MemoryRef,
    project:(view:MemoryMetadata,valueJson:string,field:MemoryField<M[K]>,limits:DurableStoreLimits,sources:readonly MemoryRef[])=>DurableReply<R>,metadataOnly=false,
  ):DurableReply<R> {
    const snapshot=canonicalDurableJson(ref,this.#effective.limits,this.#effective.limits.maxRecordBytes);
    if (snapshot.kind!=='accepted') return snapshot;
    if (!ref||typeof ref!=='object'||Array.isArray(ref)) return rejected('SCOPE_DENIED');
    const supplied=JSON.parse(snapshot.value) as MemoryRef;
    return this.#sharedDirect<M,K,R>(domain,key,supplied.scope,supplied.id,supplied.revision,'memory-read',(tx,meta,expected,field,limits,now)=>{
      const canonical=canonicalDurableJson(expected,limits,limits.maxRecordBytes);
      if (canonical.kind!=='accepted'||canonical.value!==snapshot.value) return rejected('SCOPE_DENIED');
      const entry=this.#sharedEntry(tx,meta,expected,limits,metadataOnly?undefined:{now});
      if (entry.kind!=='accepted') return entry;
      if (!currentLocalMemory(entry.value.view,now)&&!(metadataOnly&&(entry.value.view.status==='revoked'||entry.value.view.status==='invalidated'))) return rejected('SCOPE_DENIED');
      const item=project(entry.value.view,entry.value.valueJson,field,limits,entry.value.sources);
      return item.kind==='accepted'?accepted({value:item.value,validUntil:(entry.value.view.status==='revoked'||entry.value.view.status==='invalidated')?Number.MAX_SAFE_INTEGER:memoryExpiry(entry.value.view)}):item;
    });
  }

  readSharedMemory<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,ref:MemoryRef):DurableReply<M[K]> {
    return this.#readShared<M,K,M[K]>(domain,key,ref,(_view,json,field,limits)=>decodeDurableValue(field.codec,json,limits,limits.maxRecordBytes));
  }

  readSharedMemoryRecord<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,ref:MemoryRef):DurableReply<MemoryRecord<M[K]>> {
    return this.#readShared<M,K,MemoryRecord<M[K]>>(domain,key,ref,(view,json,field,limits,sources)=>{
      if (view.status!=='confirmed'&&view.status!=='observed'&&view.status!=='derived') return rejected('SCOPE_DENIED');
      const value=decodeDurableValue(field.codec,json,limits,limits.maxRecordBytes);
      if (value.kind!=='accepted') return value;
      return accepted(Object.freeze({ref:view.ref,value:value.value,status:view.status,sources,provenance:view.provenance,
        ...(view.validUntil===undefined?{}:{validUntil:view.validUntil})}));
    });
  }

  metadataSharedMemory<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,ref:MemoryRef):DurableReply<MemoryMetadata> {
    return this.#readShared<M,K,MemoryMetadata>(domain,key,ref,view=>accepted(view),true);
  }

  /** 当前直接共享记录的索引分页；游标绑定连接、查询身份、策略及当前插入计量。 */
  #queryShared<M extends object,K extends keyof M & string,R>(
    domain:MemoryDomain<M>,key:K,request:MemoryQuery,metadataOnly:boolean,
    project:(view:MemoryMetadata,valueJson:string,field:MemoryField<M[K]>,limits:DurableStoreLimits,sources:readonly MemoryRef[])=>DurableReply<R>,
  ):DurableReply<LocalMemoryPage<R>> {
    const q=snapshotSharedMemoryQuery(request,this.#effective.limits);
    if (q.kind!=='accepted') return q;
    const result=this.#sharedDirect<M,K,{page:LocalMemoryPage<R>;cursor?:SharedMemoryCursor}>(domain,key,q.value.scope,randomUUID(),0,'memory-read',(tx,meta,ref,field,limits,now)=>{
      const args=[ref.domainId,ref.domainPin,ref.scope.kind,ref.scope.id,key,ref.codecId,ref.codecVersion] as const;
      const binding=JSON.stringify(args),prior=this.#sharedCursor,policy=this.#effective;
      if (q.value.cursor!==undefined&&(!prior||prior.token!==q.value.cursor||prior.policy!==policy||
          prior.binding!==binding||prior.metadataOnly!==metadataOnly||prior.subjects!==meta.subject_count||
          prior.bytes!==meta.logical_payload_bytes||prior.generation!==meta.memory_validity_generation)) return rejected('SCOPE_DENIED');
      let after=q.value.cursor===undefined?'':prior!.after;
      let examined=0,validUntil=Number.MAX_SAFE_INTEGER,complete=false;
      const records:R[]=[];
      const started=performance.now();
      while(examined<q.value.maxExamined&&records.length<q.value.limit){
        timeGate(started,limits.pageOperationMs);
        const prefix="SELECT CASE WHEN length(CAST(locator_key AS BLOB))=64 THEN locator_key ELSE NULL END AS locator_key, CASE WHEN length(CAST(shared_id AS BLOB))<=? THEN shared_id ELSE NULL END AS shared_id,revision,kind,status FROM dh_memory_locator WHERE domain_id=? AND domain_pin=? AND scope_kind=? AND scope_id=? AND field_key=? AND codec_id=? AND codec_version=?";
        const params=[limits.maxKeyBytes,...args] as const;
        type Row={locator_key:string|null;shared_id:string|null;revision:number;kind:string;status:string};
        const row=after===''?tx.get<Row>(prefix+' ORDER BY dh_memory_locator.locator_key LIMIT 1',params):
          tx.get<Row>(prefix+' AND locator_key>? ORDER BY dh_memory_locator.locator_key LIMIT 1',[...params,after]);
        if (!row){complete=true;break;}
        examined++;
        if (typeof row.locator_key!=='string'||!/^[0-9a-f]{64}$/.test(row.locator_key)||row.kind!=='shared'||
            typeof row.shared_id!=='string'||!natural(row.revision)||(row.status!=='current'&&row.status!=='revoked'&&row.status!=='invalidated')) return rejected('STORE_CORRUPT');
        after=row.locator_key;
        const expected:MemoryRef=Object.freeze({...ref,id:row.shared_id,revision:row.revision});
        const locator=sharedMemoryLocator(this.#options.namespace,expected,limits);
        if (locator.kind!=='accepted'||locator.value!==after) return rejected('STORE_CORRUPT');
        const entry=this.#sharedEntry(tx,meta,expected,limits,metadataOnly?undefined:{now});
        if (entry.kind!=='accepted') return entry;
        if (!currentLocalMemory(entry.value.view,now)&&!(metadataOnly&&(entry.value.view.status==='revoked'||entry.value.view.status==='invalidated'))) continue;
        const item=project(entry.value.view,entry.value.valueJson,field,limits,entry.value.sources);
        if (item.kind!=='accepted') return item;
        records.push(item.value);
        if (entry.value.view.status!=='revoked'&&entry.value.view.status!=='invalidated') validUntil=Math.min(validUntil,memoryExpiry(entry.value.view));
      }
      const cursor=complete?undefined:Object.freeze({token:randomUUID(),after,binding,metadataOnly,subjects:meta.subject_count,
        bytes:meta.logical_payload_bytes,generation:meta.memory_validity_generation,policy});
      return accepted({value:{page:Object.freeze({records:Object.freeze(records),examined,complete,
        ...(cursor?{nextCursor:cursor.token}:{})}),...(cursor?{cursor}:{})},validUntil});
    },true);
    if (result.kind!=='accepted') return result;
    this.#sharedCursor=result.value.cursor;
    return accepted(result.value.page);
  }

  querySharedMemory<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,request:MemoryQuery):DurableReply<MemoryPage<M[K]>> {
    return this.#queryShared<M,K,MemoryRecord<M[K]>>(domain,key,request,false,(view,json,field,limits,sources)=>{
      if (view.status!=='confirmed'&&view.status!=='observed'&&view.status!=='derived') return rejected('SCOPE_DENIED');
      const value=decodeDurableValue(field.codec,json,limits,limits.maxRecordBytes);
      if (value.kind!=='accepted') return value;
      return accepted(Object.freeze({ref:view.ref,value:value.value,status:view.status,sources,provenance:view.provenance,
        ...(view.validUntil===undefined?{}:{validUntil:view.validUntil})}));
    });
  }

  querySharedMemoryMetadata<M extends object,K extends keyof M & string>(domain:MemoryDomain<M>,key:K,request:MemoryQuery):DurableReply<LocalMemoryPage<MemoryMetadata>> {
    return this.#queryShared<M,K,MemoryMetadata>(domain,key,request,true,view=>accepted(view));
  }

  /** 按当前应用权限查询持久身份，不要求旧定义在本进程重新注册。 */
  inspect(runId:string):DurableReply<RunView> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const p=this.#effective.limits;
    if (!identifier(runId,p.maxKeyBytes)) return rejected('INVALID_DEFINITION');
    const started=performance.now(),timeLimit=this.#effective.limits.localOperationMs;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
      return this.#timedTx(started,timeLimit,tx=>{
        if (!this.#current(metadata(tx))) return rejected<RunView>('REVISION_CONFLICT');
        if (!allowed(this.#options,'read',runId)) return rejected<RunView>('SCOPE_DENIED');
        const row=tx.get<StatusRow>(statusSelect+' WHERE run_id=? AND scope_id=?',[runId,this.#options.namespace]);
        if (!row) return rejected<RunView>('SCOPE_DENIED');
        return this.#status(tx,row);
      });
    } catch (error) {return failure(error);}
    finally {this.#creating=false;}
  }

  readonly #activeControl=new Map<string,AbortController>();

  /** 控制 CAS：活动取消先登记停止意图，只有实际结算后才能发布终态。 */
  control(runId:string,expectedControlRevision:number,action:ControlAction):DurableReply<RunView> {
    if(!['pause','resume','cancel'].includes(action))return rejected('INVALID_DEFINITION');
    const result=this.#controlRoot(runId,expectedControlRevision,action);
    if(result.kind==='accepted'&&(action==='cancel'||result.value.reason==='STOP_TIMEOUT_REQUESTED'))this.#activeControl.get(runId)?.abort('workflow-control');
    return result;
  }

  #controlRoot(runId:string,expectedControlRevision:number,action:ControlAction|'expire'):DurableReply<RunView> {
    if(this.#closed||this.#creating)return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits,scope=this.#options.namespace,started=performance.now();
    if(!identifier(runId,p.maxKeyBytes)||!natural(expectedControlRevision))return rejected('INVALID_DEFINITION');
    this.#creating=true;
    try{
      if(!allowed(this.#options,'control',runId)||!allowed(this.#options,'read',runId))return rejected('SCOPE_DENIED');
      return this.#timedTx(started,p.localOperationMs,tx=>{
        const meta=metadata(tx);
        if(!this.#current(meta))return rejected('REVISION_CONFLICT');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=?'+runBounds,[runId,scope,p.maxCheckpointBytes,p.maxRecordBytes]);
        if(!row||row.parent_id!==null||row.root_id!==runId||!allowed(this.#options,'control',runId)||!allowed(this.#options,'read',runId))return rejected('SCOPE_DENIED');
        const view=this.#status(tx,row);if(view.kind!=='accepted')return view;
        if(row.control_revision!==expectedControlRevision)return rejected('REVISION_CONFLICT');
        if(['SUCCEEDED','REJECTED','FAILED','CANCELLED','TIMED_OUT'].includes(row.phase))return rejected('CONTROL_STOPPED');
        const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');if(original.kind!=='accepted')return original;
        const effective=intersectDurableLimits(original.value,p);if(effective.kind!=='accepted')return effective;
        const l=effective.value;
        if(row.initial_policy_revision>policy.revision)return rejected('REVISION_CONFLICT');
        const now=currentTrustedTime(this.#options.policy,l.maxKeyBytes);if(now.kind!=='accepted')return now;
        // 即使已超时，也必须先核验原始时钟源，不使用回拨或异源时钟终止业务。
        const clock=validateRunClock({...row,deadline_ms:null},now.value,l);if(clock.kind!=='accepted')return clock;
        const expired=row.deadline_ms!==null&&now.value.wallMs>=row.deadline_ms;
        if(action==='expire'&&!expired)return rejected('CONTROL_STOPPED');
        const active=!!tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND state='open' LIMIT 1",[runId]);
        if(active&&!expired&&action==='resume')return rejected('OWNER_BUSY');
        if(active&&row.stop_intent!=='none')return rejected('CONTROL_STOPPED');
        if(!active&&tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId]))return rejected('CONTROL_STOPPED');
        if(!expired&&action==='resume'&&(row.phase!=='PAUSED'||row.stop_intent!=='pause'))return rejected('CONTROL_STOPPED');
        if(!expired&&action==='pause'&&(row.phase==='PAUSED'||row.stop_intent!=='none'))return rejected('CONTROL_STOPPED');
        const revision=row.control_revision+1;if(!natural(revision))return rejected('BOUND_EXCEEDED');
        const pending=tx.get<{n:number}>("SELECT count(*) AS n FROM (SELECT 1 FROM dh_wait WHERE run_id=? AND scope_id=? AND state='pending' LIMIT ?)",[runId,scope,l.maxWaitsPerRun+1])?.n;
        if(pending===undefined||pending>l.maxWaitsPerRun)return rejected('BOUND_EXCEEDED');
        const eventPending=!!tx.get<{n:number}>("SELECT 1 AS n FROM dh_events WHERE run_id=? AND handler_state='pending' LIMIT 1",[runId]);
        const phase:RunView['phase']=active?row.phase:expired?'TIMED_OUT':action==='cancel'?'CANCELLED':action==='pause'?'PAUSED':row.owner_incarnation===null?'CREATED':pending||eventPending?'WAITING':'RUNNING';
        const intent=expired?'timeout':action==='cancel'?'cancel':action==='pause'?'pause':'none';
        const terminal=phase==='CANCELLED'||phase==='TIMED_OUT',delivery=terminal?'unavailable':row.delivery;
        let delta=logicalBytes([phase,intent,revision,now.value.wallMs,delivery])-logicalBytes([row.phase,row.stop_intent,row.control_revision,row.last_trusted_ms,row.delivery]);
        if(terminal)delta+=pending*(Buffer.byteLength('closed')-Buffer.byteLength('pending'));
        if(action==='resume'&&!expired){
          let cursor='';
          for(let i=0;i<pending;i++){
            const wait=tx.get<WaitRow>(waitSelect+" WHERE run_id=? AND scope_id=? AND state='pending' AND wait_id>? ORDER BY wait_id LIMIT 1",[runId,scope,cursor]);
            if(!wait||pendingWaitView(wait,l).kind!=='accepted')return rejected('STORE_CORRUPT');
            delta+=logicalBytes([revision])-logicalBytes([wait.expected_control_revision]);cursor=wait.wait_id;
          }
        }
        const bytes=meta.logical_payload_bytes+delta;
        if(!natural(bytes)||bytes>l.maxPayloadBytes)return rejected('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,l,Math.max(0,delta));
        if(!allowed(this.#options,'control',runId)||!allowed(this.#options,'read',runId))return rejected('SCOPE_DENIED');
        timeGate(started,l.localOperationMs);
        if(tx.run("UPDATE dh_runs SET phase=?,stop_intent=?,control_revision=?,last_trusted_ms=?,delivery=? WHERE run_id=? AND scope_id=? AND revision=? AND control_revision=? AND epoch=? AND phase=? AND stop_intent=?",
          [phase,intent,revision,now.value.wallMs,delivery,runId,scope,row.revision,row.control_revision,row.epoch,row.phase,row.stop_intent]).changes!==1)return rejected('REVISION_CONFLICT');
        if(terminal&&tx.run("UPDATE dh_wait SET state='closed' WHERE run_id=? AND scope_id=? AND state='pending'",[runId,scope]).changes!==pending)throw Error('DH_CONTROL_WAIT_CLOSE');
        if(action==='resume'&&!expired&&tx.run("UPDATE dh_wait SET expected_control_revision=? WHERE run_id=? AND scope_id=? AND state='pending'",[revision,runId,scope]).changes!==pending)throw Error('DH_CONTROL_WAIT_REBIND');
        if(tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=? AND policy_revision=? AND policy_digest=?',[bytes,meta.logical_payload_bytes,policy.revision,policy.digest]).changes!==1)throw Error('DH_CONTROL_CAS');
        requireDurableCapacity(this.#db,this.#identity.path,l,0);
        timeGate(started,l.localOperationMs);
        return runView({...row,phase,stop_intent:intent,control_revision:revision,delivery},view.value.pin);
      });
    }catch(error){return failure(error);}finally{this.#creating=false;}
  }

  /** 单页游标为本连接签发的不透明令牌；不携带任务 ID，不授权后续读取。 */
  list(limit:number,cursor?:string):DurableReply<RunPage> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits;
    if (!natural(limit)||limit<1||limit>p.maxReturnItems||limit>p.maxExaminedItems) return rejected('BOUND_EXCEEDED');
    const prior=this.#pageCursor;
    if (cursor!==undefined && (!prior||prior.token!==cursor||prior.policy!==policy)) return rejected('SCOPE_DENIED');
    const started=performance.now(),timeLimit=this.#effective.limits.pageOperationMs;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'read')) return rejected('SCOPE_DENIED');
      const result=this.#timedTx(started,timeLimit,tx=>{
        if (!this.#current(metadata(tx))) return rejected<{page:RunPage;after?:string}>('REVISION_CONFLICT');
        if (!allowed(this.#options,'read')) return rejected<{page:RunPage;after?:string}>('SCOPE_DENIED');
        let after=cursor===undefined?'':prior!.after;
        const records:RunView[]=[];
        // 每次仅取一个有索引的记录，避免未授权记录进入返回值或暴露原始游标。
        // 保留一次读取确认末页的额度；额度刚好耗尽则返回不透明的下一页。
        for (let examined=0;examined<limit;examined++) {
          timeGate(started,timeLimit);
          const row=tx.get<StatusRow>(statusSelect+' WHERE scope_id=? AND run_id>? ORDER BY run_id LIMIT 1',[this.#options.namespace,after]);
          if (!row) return accepted<{page:RunPage;after?:string}>({page:Object.freeze({records:Object.freeze(records),complete:true})});
          if (!allowed(this.#options,'read',row.run_id)) return rejected<{page:RunPage;after?:string}>('SCOPE_DENIED');
          const view=this.#status(tx,row);
          if (view.kind!=='accepted') return view;
          records.push(view.value);
          after=row.run_id;
        }
        const token=randomUUID();
        return accepted({page:Object.freeze({records:Object.freeze(records),complete:false,nextCursor:token}),after});
      });
      if (result.kind!=='accepted') return result;
      const {page,after}=result.value;
      this.#pageCursor=page.nextCursor&&after?Object.freeze({token:page.nextCursor,after,policy}):undefined;
      return accepted(page);
    } catch(error) {return failure(error);}
    finally {this.#creating=false;}
  }

  #status(tx:SQLiteTransaction,row:StatusRow):DurableReply<RunView> {
    const p=this.#effective.limits;
    if (!/^[0-9a-f]{64}$/.test(row.def_key)) return rejected('STORE_CORRUPT');
    const stored=tx.get<{pin_json:string;pin_digest:string;physical_name:string;package_id:string;package_digest:string;definition_id:string;definition_version:string;schema_version:number;codec_manifest:string}>(
      'SELECT pin_json,pin_digest,physical_name,package_id,package_digest,definition_id,definition_version,schema_version,codec_manifest FROM dh_definitions WHERE def_key=? AND length(CAST(pin_json AS BLOB))<=?',
      [row.def_key,p.maxCheckpointBytes]);
    if (!stored) return rejected('STORE_CORRUPT');
    let pin:DefinitionPin;
    try {pin=JSON.parse(stored.pin_json) as DefinitionPin;}catch{return rejected('STORE_CORRUPT');}
    const parsed=snapshotDefinitionPin(pin,p.maxKeyBytes);
    if (parsed.kind!=='accepted') return parsed;
    const exact=parsed.value,digest=definitionPinDigest(exact,p.maxKeyBytes);
    const table=durableDefinitionTable(row.def_key);
    if (digest.kind!=='accepted'||digest.value!==row.def_key||stored.pin_digest!==row.def_key||
        JSON.stringify(exact)!==stored.pin_json||stored.physical_name!==table||
        stored.package_id!==exact.packageId||stored.package_digest!==exact.packageDigest||
        stored.definition_id!==exact.definitionId||stored.definition_version!==exact.version||
        stored.schema_version!==exact.schemaVersion||stored.codec_manifest!==exact.codecManifestDigest) return rejected('STORE_CORRUPT');
    const local=tx.get<{revision:number}>('SELECT revision FROM '+table+' WHERE run_id=? AND scope_id=? AND def_key=?',[row.run_id,row.scope_id,row.def_key]);
    if (!local||local.revision!==row.revision) return rejected('STORE_CORRUPT');
    // 子作用域没有独立控制权。根真实终止后，尚未接受的子结果只投影根的终止事实；
    // 原始子行及预约保留为审计账本，不伪造子业务结果或新的子修订。
    if(row.parent_id!==null&&['CREATED','RUNNING','RECOVERING'].includes(row.phase)){
      const root=tx.get<StatusRow>(statusSelect+' WHERE run_id=? AND scope_id=? AND root_id=run_id AND parent_id IS NULL',[row.root_id,row.scope_id]);
      if(!root)return rejected('STORE_CORRUPT');
      if(root.phase==='CANCELLED'||root.phase==='TIMED_OUT'){
        if(tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND state='open' LIMIT 1",[root.run_id]))return rejected('STORE_CORRUPT');
        return runView({...row,phase:root.phase,delivery:'unavailable'},exact);
      }
    }
    return runView(row,exact);
  }

  inspectBoundRun<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,
  ):DurableReply<RunView> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const started=performance.now(),timeLimit=this.#effective.limits.localOperationMs;
    this.#creating=true;
    try {
      if (this.#bindings.get(bound)!==this.#effective || !identifier(runId,this.#effective.limits.maxKeyBytes) || !bound.current()) return rejected('PIN_MISMATCH');
      if (!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
      try {
        return this.#timedTx(started,timeLimit,tx=>{
          if (!this.#current(metadata(tx))) return rejected<RunView>('REVISION_CONFLICT');
          if (!allowed(this.#options,'read',runId)) return rejected<RunView>('SCOPE_DENIED');
          const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,this.#options.namespace,bound.key,this.#effective.limits.maxCheckpointBytes,this.#effective.limits.maxRecordBytes]);
          if (!row) return rejected<RunView>('SCOPE_DENIED');
          const local=tx.get<{revision:number}>('SELECT revision FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=?',[runId,row.scope_id,row.def_key]);
          if (!local || local.revision!==row.revision) return rejected<RunView>('STORE_CORRUPT');
          return runView(row,bound.pin);
        });
      } catch (error) {return failure(error);}
    } finally {this.#creating=false;}
  }

  /** 前序安全阶段的操作须已权威结算；不因同一 Run 有多个已完成操作而拒绝下一恢复边界。 */
  #settledOperationHistory(tx:SQLiteTransaction,manifest:DurableRebindManifest,runId:string,p:DurableStoreLimits):boolean {
    const count=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_operation WHERE run_id=?',[runId])?.n;
    if(count===undefined||count>p.maxOperationsPerRun)return false;
    let cursor='';
    for(let i=0;i<count;i++){
      const op=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE run_id=? AND operation_id>? AND length(descriptor)<=? AND length(observed_output)<=? ORDER BY operation_id LIMIT 1',[runId,cursor,p.maxRecordBytes,p.maxRecordBytes]);
      if(!op||op.state!=='settled'||op.delivery!=='pending'||op.fence_active!==1||
        !['committed','authoritative-no-effect'].includes(op.observation_kind))return false;
      const original=this.#originalObservation(op,p);
      if(original.kind!=='accepted'||!registeredOperationAdapter(manifest,original.value.adapter,p))return false;
      cursor=op.operation_id;
    }
    return true;
  }

  #eligibleOperationRecovery<I,M extends object,S,O,C extends string>(tx:SQLiteTransaction,bound:BoundDefinition<I,M,S,O,C>,row:RunRow,checkpoint:RootCheckpointState<S,C>,blob:Uint8Array,ledger:Extract<ReturnType<typeof readRootAdmissionLedger>,{kind:'accepted'}>['value'],epoch:number,p:DurableStoreLimits,closure:readonly OccurrenceData[]):OperationRecoverySeal|undefined {
    const root=ledger.history.find(x=>x.admission_id==='root:'+epoch),seal=root?.recovery;
    // 已接受的 Child/Actor/Region 闭包由账本安全历史逐项证明；仅未完成的 occurrence 才排除原始操作恢复。
    if(!root||!seal||closure.some(n=>n.status!=='accepted')||checkpoint.next!==seal.continuation||checkpoint.occurrenceRevision!==seal.occurrenceRevision||
      durableDigest(Buffer.from(blob).toString('utf8'))!==seal.digest||!matchesSafeHistory(ledger,epoch-1)||
      ledger.history.some(x=>x.epoch===epoch&&x!==root&&!settledAdmission(ledger,x))||
      tx.get<{n:number}>('SELECT 1 AS n FROM dh_wait WHERE run_id=? LIMIT 1',[row.run_id]))return undefined;
    const declared=bound.definition.operationRecovery?.[checkpoint.next];
    if(!declared||declared.resume!==seal.resume||declared.slot!==seal.slot)return undefined;
    const op=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE operation_id=? AND run_id=? AND length(descriptor)<=? AND length(observed_output)<=?',[seal.operationId,row.run_id,p.maxRecordBytes,p.maxRecordBytes]);
    if(!op||op.state!=='settled'||op.delivery!=='pending'||op.fence_active!==1||op.operation_slot!==seal.slot||op.descriptor_digest!==seal.descriptorDigest||
      !['committed','authoritative-no-effect'].includes(op.observation_kind)||
      !this.#settledOperationHistory(tx,bound.definition.manifest,row.run_id,p))return undefined;
    const original=this.#originalObservation(op,p);
    if(original.kind!=='accepted'||!registeredOperationAdapter(bound.definition.manifest,original.value.adapter,p))return undefined;
    return seal;
  }

  /**
   * 仅建立持久推进所有权。此内部入口不执行 continuation、不发放外部操作票据。
   * 普通崩溃接管只进入 RECOVERING；公共 resume 可对已证明停止的不同前任保守结算既有取消/超时意图，不执行 continuation。
   */
  claimRun<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expectedRevision:number,publicResume=false,
  ):DurableReply<RunView> {
    if (this.#closed || this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits;
    if (this.#bindings.get(bound)!==policy || !bound.current()) return rejected('PIN_MISMATCH');
    if (!identifier(runId,p.maxKeyBytes)||!natural(expectedRevision)) return rejected('INVALID_DEFINITION');
    const started=performance.now();
    let timeLimit=this.#effective.limits.localOperationMs;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,p.maxKeyBytes);
      if (owner.kind!=='accepted') return owner;
      const native=prepareNativeRoot(bound,bound.limits);
      if (native.kind!=='accepted') return native;
      const encoded=ownerEncoding(owner.value,p);
      if (encoded.kind!=='accepted') return encoded;
      const scope=this.#options.namespace;
      return this.#timedTx(started,timeLimit,tx=>{
        const meta=metadata(tx);
        if (!this.#current(meta)) return rejected<RunView>('REVISION_CONFLICT');
        if (!allowed(this.#options,'advance',runId)||!bound.current()) return rejected<RunView>('SCOPE_DENIED');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if (!row) return rejected<RunView>('SCOPE_DENIED');
        if(row.parent_id!==null||row.root_id!==runId) return rejected<RunView>('CONTROL_STOPPED');
        const existingView=runView(row,bound.pin);
        if (existingView.kind!=='accepted') return existingView;
        if (row.revision!==expectedRevision) return rejected<RunView>('REVISION_CONFLICT');
        // WAITING 只在等待已消费后可被接管继续；未消费等待由下方闭包检查拒绝。
        const stopping=publicResume&&(row.stop_intent==='cancel'||row.stop_intent==='timeout')&&
          row.owner_incarnation!==null&&row.owner_incarnation!==encoded.value&&['RUNNING','RECOVERING'].includes(row.phase);
        const canSettleStop=()=>allowed(this.#options,'control',runId)&&allowed(this.#options,'read',runId)&&allowed(this.#options,'settle',runId);
        if(stopping&&!canSettleStop())return rejected('SCOPE_DENIED');
        if (row.stop_intent!=='none'&&!stopping||!['CREATED','RUNNING','RECOVERING','WAITING'].includes(row.phase)) return rejected<RunView>('CONTROL_STOPPED');
        if (row.initial_policy_revision>policy.revision) return rejected<RunView>('REVISION_CONFLICT');
        const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
        if (original.kind!=='accepted') return original;
        const intersection=intersectDurableLimits(original.value,bound.limits);
        if (intersection.kind!=='accepted') return intersection;
        const effective=intersection.value;
        timeLimit=Math.min(timeLimit,effective.localOperationMs);
        timeGate(started,timeLimit);
        if (bound.definition.limits.maxDepth>effective.maxDepth) return rejected<RunView>('BOUND_EXCEEDED');
        const time=currentTrustedTime(this.#options.policy,effective.maxKeyBytes);
        if (time.kind!=='accepted') return time;
        const clock=validateRunClock(stopping?{...row,deadline_ms:null}:row,time.value,effective);
        if (clock.kind!=='accepted') return clock;
        let phase:'RUNNING'|'RECOVERING';
        if (row.owner_incarnation===null) {
          if (row.phase!=='CREATED'||row.epoch!==0) return rejected<RunView>('STORE_CORRUPT');
          phase='RUNNING';
        } else {
          const previous=readOwner(row.owner_incarnation,effective);
          if (previous.kind!=='accepted') return previous;
          if (previous.value.hostId!==owner.value.hostId) return {kind:'unknown',code:'OWNER_UNPROVEN'};
          // 同 owner 仅在实际静默检查点封存后接续，以下在闭包及账本校验后验证。
          if (row.owner_incarnation!==encoded.value&&!trustedDecision(()=>this.#options.policy.confirmFormerStopped(previous.value))) return {kind:'unknown',code:'OWNER_UNPROVEN'};
          phase='RECOVERING';
        }
        const current=currentOwner(this.#options.policy,effective.maxKeyBytes);
        if (current.kind!=='accepted'||JSON.stringify(current.value)!==JSON.stringify(owner.value)) return {kind:'unknown' as const,code:'OWNER_UNPROVEN' as const};
        if (!allowed(this.#options,'advance',runId)||!bound.current()) return rejected<RunView>('SCOPE_DENIED');
        const local=tx.get<{revision:number;checkpoint_bytes:number;memory_bytes:number;memory_revision:number}>('SELECT revision,length(checkpoint) AS checkpoint_bytes,length(local_memory) AS memory_bytes,memory_revision FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=?',[runId,scope,bound.key]);
        if (!local||local.revision!==row.revision) return rejected<RunView>('STORE_CORRUPT');
        if (!natural(local.checkpoint_bytes)||!natural(local.memory_bytes)||local.checkpoint_bytes>effective.maxCheckpointBytes||
            local.memory_bytes>effective.maxLocalMemoryBytes||Buffer.byteLength(encoded.value)>effective.maxRecordBytes||
            !identifier(runId,effective.maxKeyBytes)) return rejected<RunView>('BOUND_EXCEEDED');
        const checkpoint=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(CAST(continuation AS BLOB))<=? AND length(checkpoint)<=?',
          [runId,scope,bound.key,row.revision,effective.maxKeyBytes,effective.maxCheckpointBytes]);
        if (!checkpoint||row.root_id!==runId||row.parent_id!==null) return rejected<RunView>('STORE_CORRUPT');
        const validated=decodeRootCheckpointProjection(bound,runId,row.input_digest,checkpoint.continuation,checkpoint.checkpoint,effective,row.revision);
        if (validated.kind!=='accepted') return validated;
        if(row.phase==='CREATED'&&(validated.value.occurrenceRevision!==0||validated.value.children.length!==0)) return rejected<RunView>('STORE_CORRUPT');
        // Codec/Host 回调之后仍核验当前所有权、授权与定义身份；初始边界只允许与根检查点一致的根 occurrence。
        const occurrence=validateCheckpointProjection(tx,runId,bound.key,row.input_digest,bound.definition.manifest,validated.value.occurrenceRevision,validated.value.children,effective,bound.definition.limits.maxDepth);
        if (occurrence.kind!=='accepted') return occurrence;
        const ledger=readRootAdmissionLedger(tx,row,native.value,effective,bound.definition.manifest,occurrence.value,policy.revision);
        if(ledger.kind!=='accepted') return ledger;
        const operationRecovery=!stopping&&row.epoch>0?this.#eligibleOperationRecovery(tx,bound,row,validated.value,checkpoint.checkpoint,ledger.value,row.epoch,effective,occurrence.value):undefined;
        const closedOperationRecovery=operationRecovery!==undefined&&!ledger.value.history.some(x=>x.state==='open');
        const waits=waitClosure(tx,runId,scope,effective);
        if(waits.kind!=='accepted') return rejected<RunView>('CONTROL_STOPPED');
        if(row.owner_incarnation===encoded.value&&(!closedOperationRecovery&&!matchesSafeCheckpoint(ledger.value,row.epoch,waitCheckpointRevision(waits.value.events,row.revision),validated.value.occurrenceRevision,checkpoint.checkpoint)||
          occurrence.value.some(n=>n.status!=='accepted')||
          tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId]))) return rejected<RunView>('OWNER_BUSY');
        if(!stopping&&row.epoch>0&&ledger.value.history.some(x=>x.epoch===row.epoch&&x.recovery)&&!operationRecovery)return rejected('CONTROL_STOPPED');
        // 公共 resume 在接管事务内先核对既有待接续义务；明显不可执行时不制造空 epoch。
        // 低层 claim 仍可单独取得 RECOVERING 状态供 Host 后续对账，不发放执行许可。
        if(publicResume&&!stopping&&row.epoch>0&&occurrence.value.some(n=>n.status==='pending')){
          const projected={...ledger.value,history:ledger.value.history.map(x=>x.state==='open'?{...x,state:'spent' as const}:x)};
          const interrupted=local.memory_revision===0?interruptedOccurrences(projected,row.epoch):undefined;
          if(!interrupted||!matchesSafeHistory(projected,row.epoch)||occurrence.value.some(n=>n.status==='pending'&&!interrupted.includes(n.id)))return rejected('CONTROL_STOPPED');
          // 三类重入均须读原身份、调度、推进并结算实际 occurrence；根也须可结算。
          if(!allowed(this.#options,'settle',runId))return rejected('SCOPE_DENIED');
          for(const n of occurrence.value)if(n.status==='pending'&&(!allowed(this.#options,'read',n.id)||
            !allowed(this.#options,'advance',n.id)||!allowed(this.#options,'dispatch',n.id)||!allowed(this.#options,'settle',n.id)))return rejected('SCOPE_DENIED');
        }
        const finalOwner=currentOwner(this.#options.policy,effective.maxKeyBytes);
        if (finalOwner.kind!=='accepted'||JSON.stringify(finalOwner.value)!==JSON.stringify(owner.value)) return {kind:'unknown' as const,code:'OWNER_UNPROVEN' as const};
        if (!allowed(this.#options,'advance',runId)||!bound.current()) return rejected<RunView>('SCOPE_DENIED');
        const finalTime=currentTrustedTime(this.#options.policy,effective.maxKeyBytes);
        if (finalTime.kind!=='accepted') return finalTime;
        if (finalTime.value.sourceId!==time.value.sourceId||finalTime.value.wallMs<time.value.wallMs) return {kind:'unknown' as const,code:'CLOCK_UNPROVEN' as const};
        const finalClock=validateRunClock(stopping?{...row,deadline_ms:null}:row,finalTime.value,effective);
        if (finalClock.kind!=='accepted') return finalClock;
        if (!allowed(this.#options,'advance',runId)||!bound.current()) return rejected<RunView>('SCOPE_DENIED');
        timeGate(started,timeLimit);
        const recovery=prepareRootRecovery(row,native.value,ledger.value,effective);
        if(recovery.kind!=='accepted') return recovery;
        if(recovery.value.open.length&&phase!=='RECOVERING') return rejected<RunView>('STORE_CORRUPT');
        // 前任确证停止后保守耗尽其未结预约；不签发新执行票据，不改变原始外部事实与围栏。
        if(stopping&&(!recovery.value.open.length||!tx.get<{n:number}>("SELECT 1 AS n FROM dh_runs WHERE run_id=? AND outcome_json IS NULL AND result_revision IS NULL",[runId])))return rejected('CONTROL_STOPPED');
        if(stopping&&!canSettleStop())return rejected('SCOPE_DENIED');
        const nextPhase:RunView['phase']=stopping?(row.stop_intent==='timeout'?'TIMED_OUT':'CANCELLED'):phase;
        const delivery=stopping?'unavailable':row.delivery;
        const revision=row.revision+1,epoch=row.epoch+1;
        if (!natural(revision)||!natural(epoch)) return rejected<RunView>('BOUND_EXCEEDED');
        const bytes=meta.logical_payload_bytes+Buffer.byteLength(encoded.value)-Buffer.byteLength(row.owner_incarnation??'')+
          Buffer.byteLength(nextPhase)-Buffer.byteLength(row.phase)+Buffer.byteLength(delivery)-Buffer.byteLength(row.delivery)+
          Buffer.byteLength(String(revision))*2-Buffer.byteLength(String(row.revision))*2+
          Buffer.byteLength(String(epoch))-Buffer.byteLength(String(row.epoch))+
          Buffer.byteLength(String(finalTime.value.wallMs))-Buffer.byteLength(String(row.last_trusted_ms))+recovery.value.bytes;
        if (!natural(bytes)||bytes>p.maxPayloadBytes||!fileFamilyBytes(this.#identity.path,p)) return rejected<RunView>('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,p,Math.max(0,bytes-meta.logical_payload_bytes));
        const changed=tx.run("UPDATE dh_runs SET owner_incarnation=?,phase=?,revision=?,epoch=?,last_trusted_ms=?,budget_json=?,delivery=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND control_revision=? AND owner_incarnation IS ? AND stop_intent=?",
          [encoded.value,nextPhase,revision,epoch,finalTime.value.wallMs,recovery.value.budget,delivery,runId,scope,bound.key,row.revision,row.epoch,row.control_revision,row.owner_incarnation,row.stop_intent]).changes;
        if (changed!==1) return rejected<RunView>('REVISION_CONFLICT');
        for(const open of recovery.value.open) if(tx.run("UPDATE dh_reservation SET state='spent' WHERE root_id=? AND admission_id=? AND state='open' AND epoch=? AND owner_incarnation=?",
          [runId,open.admission_id,row.epoch,row.owner_incarnation]).changes!==1) throw Error('DH_DURABLE_RECOVERY_RESERVATION');
        if (tx.run('UPDATE '+durableDefinitionTable(bound.key)+' SET revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=?',
            [revision,runId,scope,bound.key,row.revision]).changes!==1 ||
            tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND policy_revision=? AND policy_digest=?',
            [bytes,policy.revision,policy.digest]).changes!==1) throw Error('DH_DURABLE_CLAIM_CONFLICT');
        requireDurableCapacity(this.#db,this.#identity.path,p,0);
        timeGate(started,timeLimit);
        return runView({...row,phase:nextPhase,revision,epoch,delivery},bound.pin);
      });
    } catch (error) {return failure(error);}
    finally {this.#creating=false;}
  }

  /**
   * 内部根数据边界。尚未接入执行票据或子节点，禁止用作公共 advance 或业务完成。
   * 仅在未执行的声明输入闭包、无预约、等待和外部操作时允许纯数据发布。
   */
  rootCheckpoint<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,
    update?:Readonly<{next:C;state:S;pending?:PendingOccurrenceRequest;region?:Readonly<{id:string;projection:unknown}>}>,
  ):DurableReply<Readonly<{run:RunView;checkpoint:RootCheckpointState<S,C>;pending:readonly PendingOccurrence[]}>> {
    return this.#rootCheckpoint(bound,runId,expected,update);
  }
  #rootCheckpoint<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,
    update?:Readonly<{next:C;state:S;pending?:PendingOccurrenceRequest;region?:Readonly<{id:string;projection:unknown}>}>,live?:()=>boolean,
  ):DurableReply<Readonly<{run:RunView;checkpoint:RootCheckpointState<S,C>;pending:readonly PendingOccurrence[];acceptedChild?:Readonly<{id:string;output:unknown}>;resumable?:Readonly<{id:string}>}>> {
    if (this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits;
    if (this.#bindings.get(bound)!==policy||!bound.current()) return rejected('PIN_MISMATCH');
    if (!identifier(runId,p.maxKeyBytes)||!expected||!natural(expected.revision)||!natural(expected.epoch)||!natural(expected.controlRevision))
      return rejected('INVALID_DEFINITION');
    const expectedRevision=expected.revision,expectedEpoch=expected.epoch,expectedControl=expected.controlRevision;
    const started=performance.now(),scope=this.#options.namespace;
    this.#creating=true;
    try {
      if (!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,p.maxKeyBytes);
      if (owner.kind!=='accepted') return owner;
      const encoded=ownerEncoding(owner.value,p);
      if (encoded.kind!=='accepted') return encoded;
      const native=prepareNativeRoot(bound,bound.limits);
      if (native.kind!=='accepted') return native;
      return this.#timedTx(started,p.localOperationMs,tx=>{
        const meta=metadata(tx);
        if (!this.#current(meta)) return rejected('REVISION_CONFLICT');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if (!row||!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
        if (row.epoch!==expectedEpoch||row.owner_incarnation!==encoded.value) return rejected('STALE_EPOCH');
        if (row.revision!==expectedRevision||row.control_revision!==expectedControl) return rejected('REVISION_CONFLICT');
        if (!['RUNNING','RECOVERING'].includes(row.phase)||row.stop_intent!=='none') return rejected('CONTROL_STOPPED');
        if (row.root_id!==runId||row.parent_id!==null||row.initial_policy_revision>policy.revision) return rejected('STORE_CORRUPT');
        const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
        if (original.kind!=='accepted') return original;
        const intersection=intersectDurableLimits(original.value,bound.limits);
        if (intersection.kind!=='accepted') return intersection;
        const limits=intersection.value;
        timeGate(started,limits.localOperationMs);

        const time=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if (time.kind!=='accepted') return time;
        const clock=validateRunClock(row,time.value,limits);
        if (clock.kind!=='accepted') return clock;
        const table=durableDefinitionTable(bound.key);
        const local=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+table+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(CAST(continuation AS BLOB))<=? AND length(checkpoint)<=? AND length(local_memory)<=?',
          [runId,scope,bound.key,row.revision,limits.maxKeyBytes,limits.maxCheckpointBytes,limits.maxLocalMemoryBytes]);
        if (!local) return rejected('STORE_CORRUPT');
        const prior=(live?decodeRootCheckpointProjection:decodeRootCheckpoint)(bound,runId,row.input_digest,local.continuation,local.checkpoint,limits,row.revision);
        if (prior.kind!=='accepted') return prior;
        const occurrence=(live?validateCheckpointProjection:validatePendingClosure)(tx,runId,bound.key,row.input_digest,bound.definition.manifest,prior.value.occurrenceRevision,prior.value.children,limits,bound.definition.limits.maxDepth);
        if (occurrence.kind!=='accepted') return occurrence;
        const ledger=readRootAdmissionLedger(tx,row,native.value,limits,bound.definition.manifest,occurrence.value,policy.revision);
        if(ledger.kind!=='accepted')return ledger;
        const resumable=new Set(row.epoch>1?interruptedOccurrences(ledger.value,row.epoch-1)??[]:[]);
        if(live){
          if(!live()||(!update?.pending&&!update?.region)||!hasOpenChildChain(ledger.value,runId,update.pending?.parentId??runId))return rejected('CONTROL_STOPPED');
        }else if(ledger.value.history.length||ledger.value.locals.size)return rejected('CONTROL_STOPPED');
        if (
            tx.get<{n:number}>('SELECT 1 AS n FROM dh_wait WHERE run_id=? LIMIT 1',[runId])||
            tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId])||
            !validArtifactClosure(tx,runId,scope,limits)) return rejected('CONTROL_STOPPED');
        const revision=row.revision+1,occurrenceRevision=prior.value.occurrenceRevision+1;
        if (!natural(revision)||!natural(occurrenceRevision)) return rejected('BOUND_EXCEEDED');
        const next=update===undefined?prior.value.next:update.next;
        if(update?.pending!==undefined&&update.region!==undefined) return rejected('INVALID_DEFINITION');
        const pendingNodes=occurrence.value.filter((n):n is PendingOccurrence=>n.status==='pending');
        // 已接受子结果仅在完整账本重建成功后按同一声明及输入身份复用。
        if(live&&update?.pending){
          const request=preparePendingOccurrence(runId,bound.definition.manifest,pendingNodes,update.pending,limits,bound.definition.limits.maxDepth);
          if(request.kind!=='accepted')return request;
          const existing=occurrence.value.find(n=>n.id===request.value.pending.id);
          if(existing){
            if(existing.pinDigest!==request.value.pending.pinDigest||existing.inputDigest!==request.value.pending.inputDigest||existing.stage!==request.value.pending.stage||!allowed(this.#options,'read',existing.id)||!live())return rejected('REVISION_CONFLICT');
            if(existing.status==='pending'){
              // 前任 owner 已停止的待接续 occurrence：同一声明与输入身份下由调度方重新执行，不签发新实例。
              if(!resumable.has(existing.id))return rejected('CONTROL_STOPPED');
              const view=runView(row,bound.pin);if(view.kind!=='accepted')return view;
              return accepted({run:view.value,checkpoint:prior.value,pending:pendingNodes,resumable:Object.freeze({id:existing.id})});
            }
            if(existing.kind==='region'){
              const declared=lookupOccurrenceDeclaration(bound.definition.manifest,'region',existing.declarationKey,limits);
              if(declared.kind!=='accepted'||!declared.value.regionDefinition||existing.regionProjection===undefined)return rejected('PIN_MISMATCH');
              const d=declared.value.regionDefinition,frame=d.knowledge.current();
              if(!d.current()||!frame||validateRegionProjection(runId,bound.definition.manifest,{...existing,status:'pending'},JSON.parse(existing.regionProjection),frame,limits).kind!=='accepted')return rejected('CONTROL_STOPPED');
              if(!live())return rejected('CONTROL_STOPPED');
            }
            const view=runView(row,bound.pin);if(view.kind!=='accepted')return view;
            return accepted({run:view.value,checkpoint:prior.value,pending:pendingNodes,acceptedChild:{id:existing.id,output:existing.output}});
          }
          if(occurrence.value.length+2>limits.maxOccurrencesPerRun||occurrence.value.reduce((sum,n)=>sum+n.encodedBytes,0)+request.value.pending.encodedBytes>limits.maxCheckpointBytes)return rejected('BOUND_EXCEEDED');
        }
        const pending=update?.pending===undefined?accepted(undefined):preparePendingOccurrence(runId,bound.definition.manifest,pendingNodes,update.pending,limits,bound.definition.limits.maxDepth);
        if (pending.kind!=='accepted') return pending;
        const inserted=pending.value?.row;
        const projected=update?.region===undefined?accepted(undefined):prepareInitialRegionProjection(runId,bound.definition.manifest,pendingNodes,update.region.id,update.region.projection,limits);
        if(projected.kind!=='accepted') return projected;
        const projection=projected.value;
        const pendingView=projection?Object.freeze(pendingNodes.map(n=>n.id===projection.ref.id?projection.pending:n)):
          pending.value?.row?Object.freeze([...pendingNodes,pending.value.pending]):pendingNodes;
        if (inserted&&meta.subject_count>=limits.maxStageSubjects) return rejected('BOUND_EXCEEDED');
        const children=projection?prior.value.children.map(ref=>ref.id===projection.ref.id?projection.ref:ref):inserted?[...prior.value.children,{id:inserted[1],revision:0}]:prior.value.children;
        const blob=update===undefined?accepted(local.checkpoint):encodeRootCheckpoint(bound,runId,row.input_digest,next,update.state,limits,occurrenceRevision,children);
        if (blob.kind!=='accepted') return blob;
        const decoded=update===undefined?prior:(live?decodeRootCheckpointProjection:decodeRootCheckpoint)(bound,runId,row.input_digest,next,blob.value,limits,revision);
        if (decoded.kind!=='accepted') return decoded;
        const finalOwner=currentOwner(this.#options.policy,limits.maxKeyBytes);
        if (finalOwner.kind!=='accepted'||JSON.stringify(finalOwner.value)!==JSON.stringify(owner.value)) return {kind:'unknown' as const,code:'OWNER_UNPROVEN' as const};
        const finalTime=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if (finalTime.kind!=='accepted') return finalTime;
        if (finalTime.value.sourceId!==time.value.sourceId||finalTime.value.wallMs<time.value.wallMs) return {kind:'unknown' as const,code:'CLOCK_UNPROVEN' as const};
        const finalClock=validateRunClock(row,finalTime.value,limits);
        if (finalClock.kind!=='accepted') return finalClock;
        if (!allowed(this.#options,'advance',runId)||!bound.current()||live&&!live()) return rejected('SCOPE_DENIED');
        timeGate(started,limits.localOperationMs);
        const view=runView(update===undefined?row:{...row,revision},bound.pin);
        if (view.kind!=='accepted') return view;
        if (update===undefined) return accepted(Object.freeze({run:view.value,checkpoint:decoded.value,pending:pendingNodes}));
        const bytes=meta.logical_payload_bytes+logicalBytes([next,blob.value,revision,revision,occurrenceRevision,finalTime.value.wallMs])-
          logicalBytes([local.continuation,local.checkpoint,row.revision,row.revision,prior.value.occurrenceRevision,row.last_trusted_ms])+ (inserted?logicalBytes(inserted):0)+(projection?projection.row.byteLength-projection.old.byteLength:0);
        if (!natural(bytes)||bytes>limits.maxPayloadBytes) return rejected('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
        if (tx.run("UPDATE dh_runs SET revision=?,last_trusted_ms=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND control_revision=? AND owner_incarnation=? AND stop_intent='none'",
          [revision,finalTime.value.wallMs,runId,scope,bound.key,row.revision,row.epoch,row.control_revision,encoded.value]).changes!==1||
          tx.run('UPDATE '+table+' SET revision=?,continuation=?,checkpoint=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=?',
            [revision,next,blob.value,runId,scope,bound.key,row.revision]).changes!==1||
          tx.run("UPDATE dh_occurrences SET revision=? WHERE root_id=? AND occurrence_id=? AND revision=? AND status='pending'",
            [occurrenceRevision,runId,runId,prior.value.occurrenceRevision]).changes!==1||
          (projection&&tx.run("UPDATE dh_occurrences SET payload=? WHERE root_id=? AND occurrence_id=? AND revision=0 AND status='pending' AND payload=?",
            [projection.row,runId,projection.ref.id,projection.old]).changes!==1)||
          (inserted&&tx.run('INSERT INTO dh_occurrences(root_id,occurrence_id,parent_occurrence,declaration_key,instance_key,pin_digest,input_digest,status,payload,revision) VALUES(?,?,?,?,?,?,?,?,?,?)',inserted).changes!==1)||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND subject_count=?',
            [bytes,inserted?1:0,policy.revision,policy.digest,meta.logical_payload_bytes,meta.subject_count]).changes!==1) throw Error('DH_DURABLE_CHECKPOINT_CONFLICT');
        requireDurableCapacity(this.#db,this.#identity.path,limits,0);
        timeGate(started,limits.localOperationMs);
        return accepted(Object.freeze({run:view.value,checkpoint:decoded.value,pending:pendingView}));
      });
    } catch(error) {return failure(error);}
    finally {this.#creating=false;}
  }

  /** 只物化已登记的直接子节点状态，不签发独立根预算或执行权。 */
  materializePendingChild<I,M extends object,S,O,C extends string,CI,CM extends object,CS,CO,CC extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,
    child:BoundDefinition<CI,CM,CS,CO,CC>,occurrenceId:string,
  ):DurableReply<RunView> {return this.#materializePendingChild(bound,runId,expected,child,occurrenceId);}
  #materializePendingChild<I,M extends object,S,O,C extends string,CI,CM extends object,CS,CO,CC extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,
    child:BoundDefinition<CI,CM,CS,CO,CC>,occurrenceId:string,live?:()=>boolean,
  ):DurableReply<RunView> {
    if(this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits,scope=this.#options.namespace,started=performance.now();
    if(this.#bindings.get(bound)!==policy||this.#bindings.get(child)!==policy||!bound.current()||!child.current()) return rejected('PIN_MISMATCH');
    if(!identifier(runId,p.maxKeyBytes)||!identifier(occurrenceId,p.maxKeyBytes)||runId===occurrenceId||
      !expected||!natural(expected.revision)||!natural(expected.epoch)||!natural(expected.controlRevision)) return rejected('INVALID_DEFINITION');
    const expectedRevision=expected.revision,expectedEpoch=expected.epoch,expectedControl=expected.controlRevision;
    const authorized=()=>allowed(this.#options,'advance',runId)&&allowed(this.#options,'create',occurrenceId)&&allowed(this.#options,'read',occurrenceId)&&bound.current()&&child.current()&&(!live||live());
    this.#creating=true;
    try{
      if(!authorized()) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,p.maxKeyBytes);
      if(owner.kind!=='accepted') return owner;
      const encoded=ownerEncoding(owner.value,p);
      if(encoded.kind!=='accepted') return encoded;
      return this.#timedTx<DurableReply<RunView>>(started,p.localOperationMs,tx=>{
        const meta=metadata(tx);
        if(!this.#current(meta)||!authorized()) return rejected('REVISION_CONFLICT');
        const root=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if(!root||root.root_id!==runId||root.parent_id!==null) return rejected('SCOPE_DENIED');
        if(root.epoch!==expectedEpoch||root.owner_incarnation!==encoded.value) return rejected('STALE_EPOCH');
        if(root.revision!==expectedRevision||root.control_revision!==expectedControl) return rejected('REVISION_CONFLICT');
        if(!['RUNNING','RECOVERING'].includes(root.phase)||root.stop_intent!=='none'||!live&&root.epoch!==1||root.initial_policy_revision>policy.revision) return rejected('CONTROL_STOPPED');
        const original=decodePolicy(root.initial_policy_json,root.initial_policy_digest,'run');
        if(original.kind!=='accepted') return original;
        const rootLimits=intersectDurableLimits(original.value,bound.limits);
        if(rootLimits.kind!=='accepted') return rootLimits;
        const effective=intersectDurableLimits(rootLimits.value,child.limits);
        if(effective.kind!=='accepted') return effective;
        const limits=effective.value;
        timeGate(started,limits.localOperationMs);
        const native=prepareNativeRoot(bound,rootLimits.value);
        if(native.kind!=='accepted') return native;
        if(
          tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId])||
          tx.get<{n:number}>('SELECT 1 AS n FROM dh_wait WHERE run_id=? LIMIT 1',[runId])) return rejected('CONTROL_STOPPED');
        const local=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(checkpoint)<=? AND length(CAST(continuation AS BLOB))<=?',
          [runId,scope,bound.key,root.revision,rootLimits.value.maxCheckpointBytes,rootLimits.value.maxKeyBytes]);
        if(!local) return rejected('STORE_CORRUPT');
        const checkpoint=(live?decodeRootCheckpointProjection:decodeRootCheckpoint)(bound,runId,root.input_digest,local.continuation,local.checkpoint,rootLimits.value,root.revision);
        if(checkpoint.kind!=='accepted') return checkpoint;
        const closure=(live?validateCheckpointProjection:validatePendingClosure)(tx,runId,bound.key,root.input_digest,bound.definition.manifest,checkpoint.value.occurrenceRevision,checkpoint.value.children,rootLimits.value,bound.definition.limits.maxDepth);
        if(closure.kind!=='accepted') return closure;
        const ledger=readRootAdmissionLedger(tx,root,native.value,rootLimits.value,bound.definition.manifest,closure.value,policy.revision);
        if(ledger.kind!=='accepted')return ledger;
        const node=closure.value.find(n=>n.status==='pending'&&n.id===occurrenceId&&n.kind==='child');
        if(!node)return rejected('PIN_MISMATCH');
        const parent=node.parentId===runId?undefined:ledger.value.children.get(node.parentId);
        if(node.parentId!==runId&&!parent)return rejected('CONTROL_STOPPED');
        if(live?(!live()||!hasOpenChildChain(ledger.value,runId,node.parentId)):ledger.value.history.length||ledger.value.locals.size||node.parentId!==runId)return rejected('CONTROL_STOPPED');
        const parentRow=parent?.row??root;
        if(!node||node.pinDigest!==child.key) return rejected('PIN_MISMATCH');
        const declaration=lookupOccurrenceDeclaration(parent?.bound.definition.manifest??bound.definition.manifest,'child',node.declarationKey,limits);
        if(declaration.kind!=='accepted'||declaration.value.childDefinition!==child.definition) return rejected('PIN_MISMATCH');
        const time=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if(time.kind!=='accepted') return time;
        const clock=validateRunClock(root,time.value,limits);
        if(clock.kind!=='accepted') return clock;
        const narrowed={...child,limits,current:()=>bound.current()&&child.current()};
        const input=encodeDurableValue(child.definition.input,node.input as CI,limits,limits.maxRecordBytes);
        if(input.kind!=='accepted'||durableDigest(input.value)!==node.inputDigest) return rejected('CODEC_INVALID');
        const identity=prepareRunIdentity(narrowed,node.input as CI,undefined,policy);
        if(identity.kind!=='accepted') return identity;
        const requestKey='child:'+occurrenceId;
        if(!identifier(requestKey,limits.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
        const table=durableDefinitionTable(child.key);
        const pendingBudget=(blob:Uint8Array,deadline:number|null)=>canonicalDurableJson({kind:'pending-child',rootId:runId,parentId:node.parentId,
          occurrenceId,requestDigest:identity.value.inputDigest,clockSource:time.value.sourceId,checkpointDigest:durableDigest(Buffer.from(blob).toString('utf8')),deadline},limits,limits.maxCheckpointBytes);
        const prior=tx.get<RunRow>(runSelect+' WHERE run_id=?'+runBounds,[occurrenceId,limits.maxCheckpointBytes,limits.maxRecordBytes]);
        if(prior){
          if(prior.scope_id!==scope||prior.root_id!==runId||prior.parent_id!==node.parentId||prior.def_key!==child.key||prior.request_key!==requestKey||
            prior.input_digest!==identity.value.inputDigest||prior.initial_policy_json!==identity.value.policyJson||prior.initial_policy_digest!==identity.value.policyDigest||
            prior.initial_policy_revision!==identity.value.policyRevision||prior.phase!=='CREATED'||prior.owner_incarnation!==null||prior.epoch!==0||prior.revision!==0||
            prior.control_revision!==0||prior.stop_intent!=='none'||prior.delivery!=='pending'||
            parentRow.deadline_ms!==null&&(prior.deadline_ms===null||prior.deadline_ms>parentRow.deadline_ms)||
            !tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND outcome_json IS NULL AND result_revision IS NULL',[occurrenceId])) return rejected('STORE_CORRUPT');
          const existing=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+table+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=0 AND memory_revision=0 AND local_memory=? AND length(checkpoint)<=? AND length(CAST(continuation AS BLOB))<=?',
            [occurrenceId,scope,child.key,Buffer.from('{}'),limits.maxCheckpointBytes,limits.maxKeyBytes]);
          if(!existing) return rejected('STORE_CORRUPT');
          const decoded=decodeRootCheckpoint(narrowed,occurrenceId,prior.input_digest,existing.continuation,existing.checkpoint,limits,0);
          const budget=pendingBudget(existing.checkpoint,prior.deadline_ms);
          if(decoded.kind!=='accepted'||budget.kind!=='accepted'||prior.budget_json!==budget.value||!authorized()) return rejected('STORE_CORRUPT');
          const finalTime=currentTrustedTime(this.#options.policy,limits.maxKeyBytes),finalOwner=currentOwner(this.#options.policy,limits.maxKeyBytes);
          if(finalOwner.kind!=='accepted'||JSON.stringify(finalOwner.value)!==JSON.stringify(owner.value)) return {kind:'unknown',code:'OWNER_UNPROVEN'};
          if(finalTime.kind!=='accepted'||finalTime.value.sourceId!==time.value.sourceId||finalTime.value.wallMs<time.value.wallMs) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
          const rootClock=validateRunClock(root,finalTime.value,limits);
          if(rootClock.kind!=='accepted') return rootClock;
          const valid=validateRunClock(prior,finalTime.value,limits);
          if(valid.kind!=='accepted') return valid;
          if(!authorized()) return rejected('SCOPE_DENIED');
          return runView(prior,child.pin);
        }
        if(tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? OR (scope_id=? AND request_key=?)',[occurrenceId,scope,requestKey])) return rejected('REVISION_CONFLICT');
        const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_runs LIMIT ?)',[limits.maxRuns])?.n;
        if(count===undefined||count>=limits.maxRuns) return rejected('BOUND_EXCEEDED');
        const initial=initializeRun(narrowed,identity.value,time.value,occurrenceId);
        if(initial.kind!=='accepted') return initial;
        const value=initial.value,deadline=parentRow.deadline_ms===null?value.deadline:value.deadline===null?parentRow.deadline_ms:Math.min(parentRow.deadline_ms,value.deadline);
        const finalTime=currentTrustedTime(this.#options.policy,limits.maxKeyBytes),finalOwner=currentOwner(this.#options.policy,limits.maxKeyBytes);
        if(finalOwner.kind!=='accepted'||JSON.stringify(finalOwner.value)!==JSON.stringify(owner.value)) return {kind:'unknown',code:'OWNER_UNPROVEN'};
        if(finalTime.kind!=='accepted'||finalTime.value.sourceId!==time.value.sourceId||finalTime.value.wallMs<time.value.wallMs) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
        if(deadline!==null&&finalTime.value.wallMs>=deadline) return rejected('DEADLINE_EXPIRED');
        if(!authorized()) return rejected('SCOPE_DENIED');
        const budget=pendingBudget(value.checkpoint,deadline);
        if(budget.kind!=='accepted') return budget;
        const empty=Buffer.from('{}');
        const fields=[occurrenceId,scope,runId,node.parentId,child.key,requestKey,value.inputDigest,finalTime.value.wallMs,deadline,budget.value,value.policyRevision,value.policyDigest,value.policyJson] as const;
        const bytes=meta.logical_payload_bytes+logicalBytes([...fields,occurrenceId,scope,child.key,value.continuation,value.checkpoint,empty,'CREATED','pending','none',0,0,0,0,0]);
        if(!natural(bytes)||bytes>limits.maxPayloadBytes) return rejected('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,limits,bytes-meta.logical_payload_bytes);
        // occurrence 已计入 subject_count；子 Run 是该同一逻辑 subject 的物理状态。
        if(tx.run("INSERT INTO dh_runs(run_id,scope_id,root_id,parent_id,def_key,request_key,input_digest,last_trusted_ms,deadline_ms,budget_json,initial_policy_revision,initial_policy_digest,initial_policy_json,phase) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,'CREATED')",fields).changes!==1||
          tx.run('INSERT INTO '+table+'(run_id,scope_id,def_key,revision,memory_revision,continuation,checkpoint,local_memory) VALUES(?,?,?,0,0,?,?,?)',[occurrenceId,scope,child.key,value.continuation,value.checkpoint,empty]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND subject_count=?',[bytes,policy.revision,policy.digest,meta.logical_payload_bytes,meta.subject_count]).changes!==1) throw Error('DH_DURABLE_CHILD_STATE');
        requireDurableCapacity(this.#db,this.#identity.path,limits,0);
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=?',[occurrenceId,scope]);
        if(!row) throw Error('DH_DURABLE_CHILD_STATE');
        return runView(row,child.pin);
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  readonly #liveMemoryViews=new WeakSet<()=>RunView|undefined>();
  readonly #liveMemoryParents=new WeakMap<()=>RunView|undefined,()=>RunView|undefined>();
  readonly #rootAdmissionClocks=new WeakMap<object,{runId:string;epoch:number;revision:number;started:number}>();

  /** 同一当前 continuation 中一次有界事务投影多个本地字段，不组合多个不同修订的读取结果。 */
  #projectLiveMemory<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,root:NativeWorkflowContext,
    live:()=>RunView|undefined,stage:string,selection:MemorySelection,maxItems:number,maxBytes:number):DurableReply<ContextProjection> {
    if(!live()||!bound.current())return rejected('CONTROL_STOPPED');
    const p=bound.limits;
    const snapshot=canonicalDurableJson(selection,p,p.maxLocalMemoryBytes);
    if(snapshot.kind!=='accepted')return snapshot;
    const chosen=JSON.parse(snapshot.value) as MemorySelection;
    if(!chosen||!Array.isArray(chosen.required)||!Array.isArray(chosen.optional))return rejected('INVALID_DEFINITION');
    const count=chosen.required.length+chosen.optional.length;
    if(count>p.maxExaminedItems||!Number.isSafeInteger(maxItems)||maxItems<1||maxItems>p.maxReturnItems||
      !Number.isSafeInteger(maxBytes)||maxBytes<2||maxBytes>p.maxLocalMemoryBytes||chosen.required.length>maxItems)return rejected('BOUND_EXCEEDED');
    const fields=bound.definition.memory;
    const work=1+Math.max(1,count)*(1+4*(p.maxExaminedItems+p.maxDependencyVertices+p.maxDependencyEdges)+Math.ceil(p.maxLocalMemoryBytes/256));
    if(!Number.isSafeInteger(work))return rejected('BOUND_EXCEEDED');
    const result=guardLiveMemory(root,work,(current,view)=>this.#memoryTransaction(bound,root.scopeId,'memory-read',a=>{
      let validUntil=Number.MAX_SAFE_INTEGER;
      const read=(ref:MemoryRef):DurableReply<Readonly<{record:MemoryRecord<unknown>;encoded:string}>>=>{
        let fact:MemoryMetadata,storedJson:string,sources:readonly MemoryRef[],field:MemoryField<unknown>;
        if(ref.location?.kind==='local'){
          const key=ref.fieldKey as keyof M & string;
          if(!Object.hasOwn(fields,key)||!a.sourceAuth(ref)||!fields[key].scopes.includes('workflow'))return rejected('SCOPE_DENIED');
          const access:LocalMemoryAccess<M[typeof key]>={...a,field:fields[key]};
          const graph=this.#localGraph(access,key,ref,true);
          if(graph.kind!=='accepted')return graph;
          if(!('valueJson' in graph.value.stored))return rejected('SCOPE_DENIED');
          fact=graph.value.view;storedJson=graph.value.stored.valueJson;sources=graph.value.sources;
          field=access.field as MemoryField<unknown>;
        }else if(ref.location?.kind==='shared'){
          const actual=this.#resolveSharedRef(ref,a.limits);
          if(actual.kind!=='accepted')return actual;
          if(registeredMemoryDomain(a.manifest,actual.value.domain,a.limits).kind!=='accepted'||!a.sourceAuth(actual.value.ref))return rejected('SCOPE_DENIED');
          const closure=this.#sharedEntry(a.tx,a.meta,actual.value.ref,a.limits);
          if(closure.kind!=='accepted')return closure;
          if(!closure.value.closure)return rejected('STORE_CORRUPT');
          for(const dep of closure.value.closure.refs){
            const resolved=this.#resolveSharedRef(dep,a.limits);
            if(resolved.kind!=='accepted'||registeredMemoryDomain(a.manifest,resolved.value.domain,a.limits).kind!=='accepted'||!a.sourceAuth(dep))return rejected('SCOPE_DENIED');
          }
          const graph=this.#sharedEntry(a.tx,a.meta,actual.value.ref,a.limits,{now:a.now});
          if(graph.kind!=='accepted')return graph;
          fact=graph.value.view;storedJson=graph.value.valueJson;sources=graph.value.sources;field=actual.value.field;
        }else return rejected('SCOPE_DENIED');
        if(!currentLocalMemory(fact,a.now)||(fact.status!=='confirmed'&&fact.status!=='observed'&&fact.status!=='derived'))return rejected('SCOPE_DENIED');
        const value=decodeDurableValue(field.codec,storedJson,a.limits,a.limits.maxRecordBytes);
        if(value.kind!=='accepted')return value;
        validUntil=Math.min(validUntil,memoryExpiry(fact));
        return accepted({record:Object.freeze({ref:fact.ref,value:value.value,status:fact.status,sources,provenance:fact.provenance,
          ...(fact.validUntil===undefined?{}:{validUntil:fact.validUntil})}),encoded:storedJson});
      };
      const facts=projectMemoryRecords(read,chosen,maxItems,maxBytes,a.limits);
      if(facts.kind!=='accepted')return facts;
      const projection:ContextProjection=Object.freeze({...facts.value,current:view(bound.definition.completion.goal,stage),
        projectionRevision:a.local.memory_revision,sharedRevision:a.meta.memory_validity_generation});
      return accepted({value:projection,validUntil});
    },true,live,current),true);
    return result??rejected('BUDGET_EXHAUSTED');
  }

  /** 当前根 continuation 的本地 Memory；读和采集均由原生票据预付。 */
  #runtimeMemory<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,root:NativeWorkflowContext,live:()=>RunView|undefined,parent?:()=>RunView|undefined):WorkflowMemoryAccess<M> {
    this.#liveMemoryViews.add(live);
    if(parent)this.#liveMemoryParents.set(live,parent);
    const id=root.scopeId;
    const gate=<T>(action:(current:()=>boolean)=>DurableReply<T>,mutation=false):DurableReply<T>=>{
      if(!live()) return rejected('CONTROL_STOPPED');
      // 本地查询和依赖遍历使用固定的受信存储上界，不使用调用者声明的工作量。
      const p=bound.limits;
      const work=1+4*(p.maxExaminedItems+p.maxDependencyVertices+p.maxDependencyEdges)+Math.ceil(p.maxLocalMemoryBytes/256);
      let completed:DurableReply<T>|undefined;
      const result=guardLiveMemory(root,work,current=>{completed=action(current);return completed;});
      // 已提交的采集若失去回读当前性，不可报告可重试的拒绝。
      if(result===undefined&&mutation&&completed?.kind==='accepted') return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
      return result??rejected('BUDGET_EXHAUSTED');
    };
    const read=<K extends keyof M & string>(key:K,ref:MemoryRef):DurableReply<MemoryRecord<M[K]>>=>gate(()=>
      this.#localMemory<I,M,S,O,C,K,MemoryRecord<M[K]>>(bound,id,key,'memory-read',a=>{
        const graph=this.#localGraph(a,key,ref,true);
        if(graph.kind!=='accepted') return graph;
        const {view,stored}=graph.value;
        if(!currentLocalMemory(view,a.now)||!('valueJson' in stored)||
          (view.status!=='confirmed'&&view.status!=='observed'&&view.status!=='derived')) return rejected('SCOPE_DENIED');
        const value=decodeDurableValue(a.field.codec,stored.valueJson,a.limits,a.limits.maxRecordBytes);
        if(value.kind!=='accepted') return value;
        return accepted({value:Object.freeze({ref:view.ref,value:value.value,status:view.status,sources:graph.value.sources,provenance:view.provenance,
          ...(view.validUntil===undefined?{}:{validUntil:view.validUntil})}),validUntil:memoryExpiry(view)});
      },false,live));
    return {
      read,query:(key,request)=>gate(()=>this.queryLocalMemory(bound,id,key,request,live)),
      metadata:ref=>gate(()=>this.#localMemory(bound,id,ref.fieldKey as keyof M & string,'memory-read',a=>{
        const view=this.#localEntry(a,ref.fieldKey,ref);
        if(view.kind!=='accepted') return view;
        if(view.value.status==='revoked'||view.value.status==='invalidated') return accepted({value:view.value,validUntil:Number.MAX_SAFE_INTEGER});
        return currentLocalMemory(view.value,a.now)?accepted({value:view.value,validUntil:memoryExpiry(view.value)}):rejected('SCOPE_DENIED');
      },false,live)),
      queryMetadata:(key,request)=>gate(()=>this.queryLocalMemoryMetadata(bound,id,key,request,live)),
      capture:(key,scope,candidate)=>scope.kind==='workflow'&&scope.id===id?gate(current=>this.captureLocalMemory(bound,id,key,candidate,live,current),true):rejected('SCOPE_DENIED'),
      correct:()=>rejected('CONTROL_STOPPED'),
      revoke:()=>rejected('CONTROL_STOPPED'),remove:()=>rejected('CONTROL_STOPPED'),handoff:()=>rejected('CONTROL_STOPPED'),
    };
  }

  /** 重建可执行边界和剩余账本，不从输入或初始配置恢复预算。 */
  #nativeCheckpoint<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:RunView):DurableReply<Readonly<{
    checkpoint:RootCheckpointState<S,C>;pending:readonly PendingOccurrence[];resumable:readonly string[];accepted:readonly WaitEventRow[];waitCount:number;remaining:ReturnType<WorkflowResourceLedger['remaining']>&{activeMs:number};wallMs:number|undefined;activeSliceMs:number;recovery?:OperationRecoverySeal
  }>> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits,scope=this.#options.namespace,started=performance.now();
    this.#creating=true;
    try{
      if(!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,p.maxKeyBytes);
      if(owner.kind!=='accepted') return owner;
      const encoded=ownerEncoding(owner.value,p),native=prepareNativeRoot(bound,bound.limits);
      if(encoded.kind!=='accepted') return encoded;
      if(native.kind!=='accepted') return native;
      return this.#timedTx(started,p.localOperationMs,tx=>{
        if(!this.#current(metadata(tx))) return rejected('REVISION_CONFLICT');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if(!row||row.owner_incarnation!==encoded.value||row.epoch!==expected.epoch||row.revision!==expected.revision||row.control_revision!==expected.controlRevision||
          row.stop_intent!=='none'||!['RUNNING','RECOVERING'].includes(row.phase)||row.phase!==expected.phase||row.initial_policy_revision>policy.revision)
          return rejected('CONTROL_STOPPED');
        const initial=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
        if(initial.kind!=='accepted') return initial;
        const effective=intersectDurableLimits(initial.value,bound.limits);
        if(effective.kind!=='accepted') return effective;
        const limits=effective.value;
        const local=tx.get<{continuation:string;checkpoint:Uint8Array;memory_revision:number}>('SELECT continuation,checkpoint,memory_revision FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(CAST(continuation AS BLOB))<=? AND length(checkpoint)<=? AND length(local_memory)<=?',
          [runId,scope,bound.key,row.revision,limits.maxKeyBytes,limits.maxCheckpointBytes,limits.maxLocalMemoryBytes]);
        if(!local) return rejected('STORE_CORRUPT');
        const checkpoint=decodeRootCheckpointProjection(bound,runId,row.input_digest,local.continuation,local.checkpoint,limits,row.revision);
        if(checkpoint.kind!=='accepted') return checkpoint;
        const pending=validateCheckpointProjection(tx,runId,bound.key,row.input_digest,bound.definition.manifest,checkpoint.value.occurrenceRevision,checkpoint.value.children,limits,bound.definition.limits.maxDepth);
        if(pending.kind!=='accepted') return pending;
        const ledger=readRootAdmissionLedger(tx,row,native.value,limits,bound.definition.manifest,pending.value,policy.revision);
        if(ledger.kind!=='accepted') return ledger;
        // 每个等待都已消费且恰有一个已接受事件才允许继续；未消费等待仍是 WAITING，不进入执行。
        const waits=waitClosure(tx,runId,scope,limits);
        if(waits.kind!=='accepted') return rejected('CONTROL_STOPPED');
        const recovery=row.epoch>1?this.#eligibleOperationRecovery(tx,bound,row,checkpoint.value,local.checkpoint,ledger.value,row.epoch-1,limits,pending.value):undefined;
        // 前任 epoch 中唯一在途且可重入的 occurrence。根自身必须没有任何本地 Memory：memory_revision 单调递增，
        // 无法区分"已封印"与"未封印"的采集，重放 continuation 会重复采集，所以这里要求为 0。
        const interrupted=row.epoch>1&&!recovery&&local.memory_revision===0?interruptedOccurrences(ledger.value,row.epoch-1,waits.value.count>0):undefined;
        if(row.epoch===1){
          if(row.phase!=='RUNNING'||ledger.value.history.length) return rejected('CONTROL_STOPPED');
        }else if(row.phase!=='RECOVERING'||ledger.value.history.some(x=>x.state==='open'||x.epoch===row.epoch)||
          pending.value.some(n=>n.status!=='accepted'&&!interrupted?.includes(n.id))||
          !recovery&&(interrupted===undefined?!matchesSafeCheckpoint(ledger.value,row.epoch-1,waitCheckpointRevision(waits.value.events,row.revision-1),checkpoint.value.occurrenceRevision,local.checkpoint):!matchesSafeHistory(ledger.value,row.epoch-1,waits.value.count>0)))
          return rejected('CONTROL_STOPPED');
        if(tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId])||
          !validArtifactClosure(tx,runId,scope,limits)) return rejected('CONTROL_STOPPED');
        const now=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if(now.kind!=='accepted') return now;
        const clock=validateRunClock(row,now.value,limits);
        if(clock.kind!=='accepted') return clock;
        const current=currentOwner(this.#options.policy,limits.maxKeyBytes);
        if(current.kind!=='accepted'||JSON.stringify(current.value)!==JSON.stringify(owner.value)) return {kind:'unknown',code:'OWNER_UNPROVEN'};
        if(!bound.current()||!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
        const final=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if(final.kind!=='accepted') return final;
        if(final.value.sourceId!==now.value.sourceId||final.value.wallMs<now.value.wallMs) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
        const finalClock=validateRunClock(row,final.value,limits);
        if(finalClock.kind!=='accepted') return finalClock;
        timeGate(started,limits.localOperationMs);
        return accepted({checkpoint:checkpoint.value,pending:pending.value.filter((n):n is PendingOccurrence=>n.status==='pending'),resumable:interrupted??Object.freeze([]),accepted:waits.value.events.filter(e=>e.handler_state==='pending'),waitCount:waits.value.count,remaining:ledger.value.remaining,wallMs:row.deadline_ms===null?undefined:row.deadline_ms-final.value.wallMs,activeSliceMs:limits.activeSliceMs,...(recovery?{recovery}:{})});
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  #operationTx<I,M extends object,S,O,C extends string,R>(bound:BoundDefinition<I,M,S,O,C>,root:NativeWorkflowContext,live:()=>RunView|undefined,
    action:(tx:SQLiteTransaction,meta:Metadata,p:DurableStoreLimits,run:RunRow,current:()=>boolean)=>DurableReply<R>):DurableReply<R> {
    const result=guardLiveMemory(root,1+Math.ceil(bound.limits.maxRecordBytes/256),current=>{
      const expected=live(),policy=this.#effective,runId=root.runId,scope=this.#options.namespace,p=bound.limits,started=performance.now();
      if(!expected||root.scopeId!==runId||this.#closed||this.#creating||this.#bindings.get(bound)!==policy||!bound.current())return rejected<R>('CONTROL_STOPPED');
      this.#creating=true;
      try{
        const owner=currentOwner(this.#options.policy,p.maxKeyBytes);if(owner.kind!=='accepted')return owner;
        const encoded=ownerEncoding(owner.value,p);if(encoded.kind!=='accepted')return encoded;
        return this.#timedTx<DurableReply<R>>(started,p.localOperationMs,tx=>{
          const meta=metadata(tx);if(!this.#current(meta))return rejected('REVISION_CONFLICT');
          const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
          if(!row||row.root_id!==runId||row.parent_id!==null||row.owner_incarnation!==encoded.value||row.epoch!==expected.epoch||row.revision!==expected.revision||row.control_revision!==expected.controlRevision||row.stop_intent!=='none'||!['RUNNING','RECOVERING'].includes(row.phase))return rejected('CONTROL_STOPPED');
          const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');if(original.kind!=='accepted')return original;
          const limits=intersectDurableLimits(original.value,p);if(limits.kind!=='accepted')return limits;
          const l=limits.value;
          const gate=()=>{
            const now=currentTrustedTime(this.#options.policy,l.maxKeyBytes),actual=currentOwner(this.#options.policy,l.maxKeyBytes);
            return now.kind==='accepted'&&actual.kind==='accepted'&&JSON.stringify(actual.value)===JSON.stringify(owner.value)&&validateRunClock(row,now.value,l).kind==='accepted'&&bound.current()&&!!live()&&current()&&allowed(this.#options,'dispatch',runId)&&allowed(this.#options,'advance',runId)&&allowed(this.#options,'settle',runId);
          };
          if(!gate()||!tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND admission_id=? AND epoch=? AND owner_incarnation=? AND state='open'",[runId,'root:'+row.epoch,row.epoch,encoded.value])||tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND admission_id<>? AND state='open' LIMIT 1",[runId,'root:'+row.epoch]))return rejected('CONTROL_STOPPED');
          return action(tx,meta,l,row,gate);
        });
      }catch(error){return failure<R>(error);}finally{this.#creating=false;}
    });
    return result??{kind:'unknown',code:'PROVIDER_UNKNOWN'};
  }

  async #validateArtifact<I,M extends object,S,O,C extends string,T>(bound:BoundDefinition<I,M,S,O,C>,root:NativeWorkflowContext,live:()=>RunView|undefined,ref:ArtifactReference,verify:(ref:ArtifactReference)=>Promise<DurableReply<T>>):Promise<DurableReply<T>> {
    const runId=root.runId,scope=this.#options.namespace;
    const prepared=this.#operationTx<I,M,S,O,C,{ref:ArtifactReference;json:string}>(bound,root,live,(tx,_meta,p,_row,current)=>{
      const identity=artifactIdentity(ref,runId,scope,p);if(identity.kind!=='accepted')return identity;
      const prior=tx.get<ArtifactRow>('SELECT * FROM dh_artifact WHERE artifact_id=? AND length(reference)<=?',[identity.value.ref.id,p.maxRecordBytes]);
      if(prior&&(!validArtifactRow(prior,runId,scope,p)||Buffer.from(prior.reference).toString()!==identity.value.json))return rejected('ARTIFACT_STALE');
      return current()&&allowed(this.#options,'read',runId)?identity:rejected('CONTROL_STOPPED');
    });
    if(prepared.kind!=='accepted')return prepared;
    const identity=prepared.value;
    const verified=await root.work(1,async()=>{
      if(!live()||!allowed(this.#options,'read',runId))return operationUnknown<DurableReply<T>>();
      try{return {status:'COMPLETE',value:await verify(identity.ref)};}catch{return operationUnknown<DurableReply<T>>();}
    });
    if(verified.status!=='COMPLETE')return {kind:'unknown',code:'ARTIFACT_STALE'};
    const result=verified.value;
    if(!result||result.kind!=='accepted')return {kind:'unknown',code:'ARTIFACT_STALE'};
    return this.#operationTx<I,M,S,O,C,T>(bound,root,live,(tx,meta,p,row,current)=>{
      const checked=artifactIdentity(identity.ref,runId,scope,p);if(checked.kind!=='accepted'||checked.value.json!==identity.json)return rejected('ARTIFACT_STALE');
      const prior=tx.get<ArtifactRow>('SELECT * FROM dh_artifact WHERE artifact_id=? AND length(reference)<=?',[identity.ref.id,p.maxRecordBytes]);
      if(!current()||!allowed(this.#options,'read',runId))return rejected('CONTROL_STOPPED');
      if(prior)return validArtifactRow(prior,runId,scope,p)&&Buffer.from(prior.reference).toString()===identity.json?accepted(result.value):rejected('ARTIFACT_STALE');
      const count=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_artifact WHERE run_id=?',[runId])?.n;
      if(count===undefined||count>=p.maxOperationsPerRun||meta.subject_count>=p.maxStageSubjects)return rejected('BOUND_EXCEEDED');
      const r=identity.ref,fields=[r.id,runId,row.scope_id,runId,r.resourceKind,r.version,r.digest??null,Buffer.from(identity.json)] as const;
      const bytes=meta.logical_payload_bytes+logicalBytes(fields);if(!natural(bytes)||bytes>p.maxPayloadBytes)return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,p,bytes-meta.logical_payload_bytes);
      if(!current()||!allowed(this.#options,'read',runId))return rejected('CONTROL_STOPPED');
      if(tx.run('INSERT INTO dh_artifact(artifact_id,run_id,scope_id,occurrence_id,resource_kind,resource_version,digest,reference) VALUES(?,?,?,?,?,?,?,?)',fields).changes!==1||tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+1 WHERE singleton=1 AND logical_payload_bytes=? AND subject_count=?',[bytes,meta.logical_payload_bytes,meta.subject_count]).changes!==1)throw Error('DH_ARTIFACT_REFERENCE');
      return accepted(result.value);
    });
  }

  async #executeOperation<I,M extends object,S,O,C extends string,AI,D,AO>(bound:BoundDefinition<I,M,S,O,C>,root:NativeWorkflowContext,live:()=>RunView|undefined,slot:string,input:AI,adapter:OperationAdapter<AI,D,AO>,recovery?:OperationRecoverySeal):Promise<import('./standard-workflow.js').StandardWorkflowOutcome<AO>> {
    const manifest=bound.definition.manifest,p=bound.limits,runId=root.runId;
    if(!live()||!registeredOperationAdapter(manifest,adapter,p))return operationUnknown();
    let intent:OperationIntent<AI,D>|undefined;
    const prepare=this.#operationTx<I,M,S,O,C,{dispatch:boolean}>(bound,root,live,(tx,meta,l,row,current)=>{
      if(recovery){
        if(slot!==recovery.slot)return rejected('CONTROL_STOPPED');
        const old=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE operation_id=? AND run_id=? AND length(descriptor)<=? AND length(observed_output)<=?',[recovery.operationId,runId,l.maxRecordBytes,l.maxRecordBytes]);
        if(!old||old.descriptor_digest!==recovery.descriptorDigest||old.state!=='settled'||old.delivery!=='pending'||old.fence_active!==1)return rejected('CONTROL_STOPPED');
        const original=this.#originalObservation(old,l),encoded=encodeDurableValue(adapter.input,input,l,l.maxRecordBytes);
        if(original.kind!=='accepted'||original.value.adapter!==adapter||encoded.kind!=='accepted'||durableDigest(encoded.value)!==old.input_digest||!current())return rejected('PIN_MISMATCH');
        const descriptorJson=Buffer.from(old.descriptor).toString('utf8'),descriptor=decodeDurableValue(adapter.descriptor,descriptorJson,l,l.maxRecordBytes);
        if(descriptor.kind!=='accepted')return descriptor;
        intent={ref:original.value.original.original,input,descriptor:descriptor.value,descriptorJson,descriptorDigest:old.descriptor_digest,descriptorCodec:old.descriptor_codec};
        return accepted({dispatch:false});
      }
      const prepared=operationIntent(manifest,runId,runId,slot,input,adapter,l);if(prepared.kind!=='accepted')return prepared;
      intent=prepared.value;const {ref,descriptorJson,descriptorDigest,descriptorCodec}=intent;
      const old=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE run_id=? AND occurrence_id=? AND operation_slot=? AND length(descriptor)<=? AND (observed_output IS NULL OR length(observed_output)<=?)',[runId,runId,slot,l.maxRecordBytes,l.maxRecordBytes]);
      if(old){
        if(!matches(old,intent)||!current())return rejected('REVISION_CONFLICT');
        return accepted({dispatch:false});
      }
      if(tx.get<{n:number}>('SELECT 1 AS n FROM dh_operation WHERE provider_id=? AND resource_namespace=? AND conflict_key=? AND fence_active=1',[ref.providerId,ref.resourceNamespace,ref.resourceKey]))return rejected('CONTROL_STOPPED');
      const count=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_operation WHERE run_id=?',[runId])?.n;
      if(count===undefined||count>=l.maxOperationsPerRun||meta.subject_count>=l.maxStageSubjects)return rejected('BOUND_EXCEEDED');
      const fields=[ref.operationId,runId,row.scope_id,runId,ref.providerId,ref.resourceNamespace,ref.resourceKey,slot,ref.inputDigest,'uncertain',1,adapter.adapterId,adapter.adapterPin,descriptorCodec,Buffer.from(descriptorJson),descriptorDigest,0,0,null,'unknown',null,'pending'] as const;
      let seal:Readonly<{prior:string;next:string}>|undefined;
      if(bound.definition.operationRecovery){
        const local=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND revision=? AND length(checkpoint)<=?',[runId,row.revision,l.maxCheckpointBytes]);
        if(!local)return rejected('STORE_CORRUPT');
        const cp=decodeRootCheckpointProjection(bound,runId,row.input_digest,local.continuation,local.checkpoint,l,row.revision);
        if(cp.kind!=='accepted')return cp;
        const declared=bound.definition.operationRecovery[cp.value.next];
        if(declared){
          // 已接受的闭包可封印原始操作恢复；未完成 occurrence 与当前 epoch 仍在途的其他入场仍排除。
          const closure=validateCheckpointProjection(tx,runId,bound.key,row.input_digest,manifest,cp.value.occurrenceRevision,cp.value.children,l,bound.definition.limits.maxDepth);
          if(declared.slot!==slot||closure.kind!=='accepted'||closure.value.some(n=>n.status!=='accepted')||!this.#settledOperationHistory(tx,manifest,runId,l)||tx.get<{n:number}>("SELECT 1 AS n FROM dh_reservation WHERE root_id=? AND epoch=? AND admission_id<>? AND admission_id NOT LIKE 'call:%' AND state='open' LIMIT 1",[runId,row.epoch,'root:'+row.epoch]))return rejected('CONTROL_STOPPED');
          const reservation=tx.get<{charge_json:string}>("SELECT charge_json FROM dh_reservation WHERE root_id=? AND admission_id=? AND state='open' AND length(charge_json)<=?",[runId,'root:'+row.epoch,l.maxRecordBytes]);
          if(!reservation)return rejected('STORE_CORRUPT');
          const native=prepareNativeRoot(bound,l);if(native.kind!=='accepted')return native;
          const old=canonicalDurableJson(native.value.rootCharge,l,l.maxRecordBytes);
          if(old.kind!=='accepted'||old.value!==reservation.charge_json)return rejected('STORE_CORRUPT');
          const recovery:OperationRecoverySeal={operationId:ref.operationId,descriptorDigest,digest:durableDigest(Buffer.from(local.checkpoint).toString('utf8')),continuation:cp.value.next,resume:declared.resume,slot,revision:row.revision,occurrenceRevision:cp.value.occurrenceRevision};
          const encoded=canonicalDurableJson({charge:native.value.rootCharge,recovery},l,l.maxRecordBytes);
          if(encoded.kind!=='accepted')return encoded;
          seal={prior:old.value,next:encoded.value};
        }
      }
      const bytes=meta.logical_payload_bytes+logicalBytes(fields)+(seal?Buffer.byteLength(seal.next)-Buffer.byteLength(seal.prior):0);
      if(!natural(bytes)||bytes>l.maxPayloadBytes)return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,l,bytes-meta.logical_payload_bytes);
      if(!current()||!registeredOperationAdapter(manifest,adapter,l))return rejected('CONTROL_STOPPED');
      if(seal&&tx.run("UPDATE dh_reservation SET charge_json=? WHERE root_id=? AND admission_id=? AND state='open' AND charge_json=?",[seal.next,runId,'root:'+row.epoch,seal.prior]).changes!==1)throw Error('DH_OPERATION_RECOVERY_SEAL');
      if(tx.run('INSERT INTO dh_operation(operation_id,run_id,scope_id,occurrence_id,provider_id,resource_namespace,conflict_key,operation_slot,input_digest,state,fence_active,adapter_id,adapter_pin,descriptor_codec,descriptor,descriptor_digest,observation_revision,observation_count,observed_output,observation_kind,receipt_ref,delivery) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',fields).changes!==1||
         tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+1 WHERE singleton=1 AND logical_payload_bytes=? AND subject_count=?',[bytes,meta.logical_payload_bytes,meta.subject_count]).changes!==1)throw Error('DH_OPERATION_INTENT');
      return accepted({dispatch:true});
    });
    function matches(old:OperationRow,x:OperationIntent<AI,D>):boolean{
      const r=x.ref;return old.operation_id===r.operationId&&old.run_id===runId&&old.occurrence_id===runId&&old.provider_id===r.providerId&&old.resource_namespace===r.resourceNamespace&&old.conflict_key===r.resourceKey&&old.operation_slot===r.operationSlot&&old.input_digest===r.inputDigest&&old.adapter_id===adapter.adapterId&&old.adapter_pin===adapter.adapterPin&&old.descriptor_codec===x.descriptorCodec&&old.descriptor_digest===x.descriptorDigest&&Buffer.from(old.descriptor).toString('utf8')===x.descriptorJson;
    }
    if(prepare.kind!=='accepted'||!intent)return operationUnknown();
    const original=intent;
    if(prepare.value.dispatch){
      const sent=await root.work(1,async()=>{
        if(!live()||!allowed(this.#options,'dispatch',runId)||!registeredOperationAdapter(manifest,adapter,p))return operationUnknown<void>();
        try{await adapter.dispatch(original.ref,original.input,root.signal);}catch{/* 仅原始权威 readback 能确认已发生的效果。 */}
        return {status:'COMPLETE',value:undefined};
      });
      if(sent.status!=='COMPLETE')return operationUnknown();
    }
    // 每一次实际观察在 I/O 之前独立持久扣次数，不允许未知状态触发重新提交。
    const reserved=this.#operationTx<I,M,S,O,C,number>(bound,root,live,(tx,meta,l,_row,current)=>{
      const old=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE operation_id=? AND length(descriptor)<=? AND (observed_output IS NULL OR length(observed_output)<=?)',[original.ref.operationId,l.maxRecordBytes,l.maxRecordBytes]);
      if(!old||!matches(old,original)||old.observation_count>=l.maxObservationsPerOperation||!current())return rejected('CONTROL_STOPPED');
      const next=old.observation_count+1,revision=old.observation_revision+1;
      const bytes=meta.logical_payload_bytes+logicalBytes([next,revision,'uncertain'])-logicalBytes([old.observation_count,old.observation_revision,old.state]);
      if(!natural(bytes)||bytes>l.maxPayloadBytes)return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,l,Math.max(0,bytes-meta.logical_payload_bytes));
      if(tx.run("UPDATE dh_operation SET state='uncertain',observation_count=?,observation_revision=? WHERE operation_id=? AND observation_revision=? AND observation_count=? AND fence_active=1",[next,revision,old.operation_id,old.observation_revision,old.observation_count]).changes!==1||tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=?',[bytes,meta.logical_payload_bytes]).changes!==1)throw Error('DH_OPERATION_OBSERVATION');
      return accepted(revision);
    });
    if(reserved.kind!=='accepted')return operationUnknown();
    const observation=await root.work(1,async()=>{
      if(!live()||!allowed(this.#options,'dispatch',runId)||!registeredOperationAdapter(manifest,adapter,p))return operationUnknown<AO>();
      const descriptor=decodeDurableValue(adapter.descriptor,original.descriptorJson,p,p.maxRecordBytes);if(descriptor.kind!=='accepted')return operationUnknown<AO>();
      try{return snapshotOutcome(await adapter.readback({original:original.ref,descriptor:descriptor.value},root.signal));}catch{return operationUnknown<AO>();}
    });
    const settled=this.#operationTx<I,M,S,O,C,AO>(bound,root,live,(tx,meta,l,_row,current)=>{
      const old=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE operation_id=? AND length(descriptor)<=? AND (observed_output IS NULL OR length(observed_output)<=?)',[original.ref.operationId,l.maxRecordBytes,l.maxRecordBytes]);
      if(!old||!matches(old,original)||old.observation_revision!==reserved.value||!current())return rejected('REVISION_CONFLICT');
      const descriptor=decodeDurableValue(adapter.descriptor,original.descriptorJson,l,l.maxRecordBytes);if(descriptor.kind!=='accepted')return descriptor;
      const result=classifyOperation(adapter,{original:original.ref,descriptor:descriptor.value},observation,l);if(result.kind!=='accepted')return result;
      const v=result.value,output=Buffer.from(v.output);
      if(old.observed_output!==null&&(old.observation_kind!==v.kind||old.receipt_ref!==v.receipt||!old.observed_output||Buffer.from(old.observed_output).toString()!==v.output))return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
      const bytes=meta.logical_payload_bytes+logicalBytes(['settled',output,v.kind,v.receipt])-logicalBytes([old.state,old.observed_output,old.observation_kind,old.receipt_ref]);
      if(!natural(bytes)||bytes>l.maxPayloadBytes)return rejected('BOUND_EXCEEDED');
      requireDurableCapacity(this.#db,this.#identity.path,l,Math.max(0,bytes-meta.logical_payload_bytes));
      if(!current()||!registeredOperationAdapter(manifest,adapter,l))return rejected('CONTROL_STOPPED');
      if(tx.run("UPDATE dh_operation SET state='settled',observed_output=?,observation_kind=?,receipt_ref=? WHERE operation_id=? AND observation_revision=? AND fence_active=1",[output,v.kind,v.receipt,old.operation_id,reserved.value]).changes!==1||tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=?',[bytes,meta.logical_payload_bytes]).changes!==1)throw Error('DH_OPERATION_SETTLEMENT');
      return v.kind==='definitively-never-committed'?{kind:'unknown',code:'PROVIDER_UNKNOWN'}:accepted(v.value);
    });
    return settled.kind==='accepted'?{status:'COMPLETE',value:settled.value}:operationUnknown();
  }

  /** 单一真实初始 continuation；不开放 wait/child/recovery 或任意业务回调。 */
  async executeInitialContinuation<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:RunView,
  ):Promise<DurableReply<RunView>> {
    const checkpoint=this.#nativeCheckpoint(bound,runId,expected);
    if(checkpoint.kind!=='accepted') return checkpoint;
    // 只有前任 owner 已停止且可安全重入的中断 occurrence 允许随同一 continuation 接续；其余 pending 仍不开放执行。
    if(checkpoint.value.pending.some(n=>!checkpoint.value.resumable.includes(n.id))||!allowed(this.#options,'dispatch',runId)) return rejected('CONTROL_STOPPED');
    let candidate:RootTerminalCandidate|undefined,suspend:Readonly<{next:C;stateJson:string}>|undefined,suspendWait:Readonly<{wait:WaitSpec}>|undefined,publication:DurableReply<RunView>|undefined,current:RunView|undefined;
    let executing=false;
    let scheduleChild:((root:NativeWorkflowContext,kind:'child'|'actor'|'region',slot:PersistentChild<unknown,unknown>|PersistentActor<unknown,unknown>|PersistentRegion<unknown,unknown>,key:string,input:unknown,stage?:string)=>Promise<import('./standard-workflow.js').StandardWorkflowOutcome<unknown>>)|undefined;
    if(this.#activeControl.has(runId))return rejected('OWNER_BUSY');
    const stop=new AbortController();
    const native=this.#bindInitialNativeSession(bound,runId,expected,{
      signal:stop.signal,
      revision:view=>{current=view;},
      schedule:fn=>{scheduleChild=fn;},
      finish:result=>{
        if(candidate===undefined||result.status!==candidate.status)return undefined;
        if(candidate.status!=='COMPLETE')return result.status!=='COMPLETE'&&result.reason.code===candidate.reason.code&&result.reason.message===candidate.reason.message?candidate:undefined;
        if(result.status!=='COMPLETE')return undefined;
        const encoded=encodeDurableValue(bound.definition.output,result.value as O,bound.limits,bound.limits.maxRecordBytes);
        return encoded.kind==='accepted'&&encoded.value===candidate.output?candidate:undefined;
      },
      checkpoint:()=>suspend,
      wait:()=>suspendWait,
      published:result=>{publication=result;}
    });
    if(native.kind!=='accepted') return native;
    this.#activeControl.set(runId,stop);
    let result:import('./standard-workflow.js').StandardWorkflowOutcome<O>;
    try{result=await native.value.run(async root=>{
      if(!current||!bound.current()||!allowed(this.#options,'dispatch',runId)) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
      executing=true;
      const live=()=>executing&&!root.signal.aborted?current:undefined;
      let recovered=false;
      const recovery=checkpoint.value.recovery;
      const detach=attachDurableOperations(root,async(slot,input,adapter)=>{
        const result=await this.#executeOperation(bound,root,live,slot,input,adapter,recovery);
        if(recovery&&slot===recovery.slot&&result.status==='COMPLETE')recovered=true;
        return result;
      });
      const detachArtifacts=attachDurableArtifacts(root,(ref,verify)=>this.#validateArtifact(bound,root,live,ref,verify));
      try {
        const memory=createLiveWorkflowMemory(this.#runtimeMemory(bound,root,live));
        const handler=(recovery?.resume??checkpoint.value.checkpoint.next) as C;
        const detachContext=attachMemoryContext(root,memory,(selection,items,bytes)=>recovery?rejected('CONTROL_STOPPED'):this.#projectLiveMemory(bound,root,live,handler,selection,items,bytes),bound.limits.maxRecordBytes);
        try{return await root.work(1,async()=>{
          if(!current||!bound.current()||!allowed(this.#options,'dispatch',runId)) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          const context:DurableExecutionContext<M>={root,memory,run:current,
            child:async <CI,CO>(slot:PersistentChild<CI,CO>,key:string,input:CI)=>{
              if(recovery||!live()||!scheduleChild)return managedFailure<CO>('WORKFLOW_DURABLE_ADMISSION');
              const result=await scheduleChild(root,'child',slot,key,input);
              return result as import('./standard-workflow.js').StandardWorkflowOutcome<CO>;
            },actor:async <CI,CO>(slot:PersistentActor<CI,CO>,key:string,stage:string,input:CI)=>{
              if(recovery||!live()||!scheduleChild)return managedFailure<CO>('WORKFLOW_DURABLE_ADMISSION');
              return await scheduleChild(root,'actor',slot,key,input,stage) as import('./standard-workflow.js').StandardWorkflowOutcome<CO>;
            },region:async <CI,CO>(slot:PersistentRegion<CI,CO>,key:string,input:CI)=>{
              if(recovery||!live()||!scheduleChild)return managedFailure<CO>('WORKFLOW_DURABLE_ADMISSION');
              return await scheduleChild(root,'region',slot,key,input) as import('./standard-workflow.js').StandardWorkflowOutcome<CO>;
            },acceptedWait:<P>(source:WaitSource<P>)=>{
              // 只从持久已接受事件重水化同一类型化输入；不读取调用者提供的原始事件，已并入的事件不再呈现。
              if(recovery||!registeredWaitSource(bound.definition.manifest,source,bound.limits)) return rejected<AcceptedWaitInput<P>>('PIN_MISMATCH');
              const event=checkpoint.value.accepted.find(e=>e.source_id===source.id);
              if(!event) return accepted<AcceptedWaitInput<P>|undefined>(undefined);
              const decoded=source.codec.decode(JSON.parse(Buffer.from(event.accepted_payload).toString('utf8')) as StandardJsonValue);
              if(decoded.kind!=='accepted') return decoded;
              return accepted(Object.freeze({eventId:event.event_id,waitId:event.wait_id,sourceId:source.id,value:decoded.value}));
            }};
          Object.freeze(context);
          const step=await bound.definition.continuations[handler](context,checkpoint.value.checkpoint.state);
          if(recovery&&!recovered)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          if(step?.kind==='wait'){
            // 持久化先于发布：只登记类型化 WaitSpec 与挂起点，真正的等待行由 Session 的封印事务写入。
            const encoded=encodeDurableValue(bound.definition.state,step.state,bound.limits,bound.limits.maxCheckpointBytes);
            if(encoded.kind!=='accepted'||!Object.hasOwn(bound.definition.continuations,step.next)) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            suspend=Object.freeze({next:step.next,stateJson:encoded.value});
            suspendWait=Object.freeze({wait:step.wait});
            return {status:'COMPLETE',value:undefined as O};
          }
          if(step?.kind==='checkpoint'){
            const encoded=encodeDurableValue(bound.definition.state,step.state,bound.limits,bound.limits.maxCheckpointBytes);
            if(encoded.kind!=='accepted'||!Object.hasOwn(bound.definition.continuations,step.next)) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            suspend=Object.freeze({next:step.next,stateJson:encoded.value});
            // 仅内部 Work 候选；Session 的私有挂起分支不会把它作为业务 COMPLETE。
            return {status:'COMPLETE',value:undefined as O};
          }
          if(!step||step.kind!=='complete')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          if(step.outcome.status==='REJECT'||step.outcome.status==='FAILED'){
            const outcome=snapshotOutcome(step.outcome);
            if(outcome.status!=='REJECT'&&outcome.status!=='FAILED')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            if(!identifier(outcome.reason.code,bound.limits.maxKeyBytes)||!outcome.reason.message.trim()||Buffer.byteLength(outcome.reason.message)>bound.limits.maxRecordBytes)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            candidate=Object.freeze({status:outcome.status,reason:outcome.reason});return outcome;
          }
          if(step.outcome.status!=='COMPLETE')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          const encoded=encodeDurableValue(bound.definition.output,step.outcome.value,bound.limits,bound.limits.maxRecordBytes);
          if(encoded.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          const decoded=decodeDurableValue(bound.definition.output,encoded.value,bound.limits,bound.limits.maxRecordBytes);
          if(decoded.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          candidate=Object.freeze({status:'COMPLETE',output:encoded.value});
          return {status:'COMPLETE',value:decoded.value};
        });}finally{detachContext();}
      }finally{detachArtifacts();detach();executing=false;this.#liveMemoryViews.delete(live);}
    },bound.definition.completion);}finally{this.#activeControl.delete(runId);}
    if(publication&&publication.kind==='accepted'&&['CANCELLED','TIMED_OUT','PAUSED','UNKNOWN'].includes(publication.value.phase))return publication;
    if(publication&&publication.kind!=='accepted') return publication;
    return publication&&(result.status==='COMPLETE'||result.status==='FAILED'||result.status==='REJECT'||suspend!==undefined)?publication:rejected('CONTROL_STOPPED');
  }

  /** 公共 resume 复用同一所有权/执行机制；只有显式原始操作恢复边界允许未封存接续。 */
  async resumeBound<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,expectedRevision:number):Promise<DurableReply<RunView>> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    if(!identifier(runId,bound.limits.maxKeyBytes)||!natural(expectedRevision)) return rejected('INVALID_DEFINITION');
    if(!allowed(this.#options,'dispatch',runId)) return rejected('SCOPE_DENIED');
    const claimed=this.claimRun(bound,runId,expectedRevision,true);
    if(claimed.kind!=='accepted'){
      if(claimed.code==='DEADLINE_EXPIRED'){const current=this.inspect(runId);if(current.kind==='accepted'&&current.value.revision===expectedRevision){const stopped=this.#controlRoot(runId,current.value.controlRevision,'expire');if(stopped.kind==='accepted')return stopped;}}
      return claimed;
    }
    if(['CANCELLED','TIMED_OUT'].includes(claimed.value.phase))return claimed;
    return this.executeInitialContinuation(bound,runId,claimed.value);
  }

  /** 有界等待行读取；只接受本命名空间、本定义的行。 */
  #waitRow(tx:SQLiteTransaction,scope:string,runId:string,waitId:string,limits:DurableStoreLimits):WaitRow|undefined {
    if(!identifier(waitId,limits.maxKeyBytes)) return undefined;
    return tx.get<WaitRow>(waitSelect+' WHERE wait_id=? AND run_id=? AND scope_id=? AND length(CAST(prompt AS BLOB))<=? AND length(CAST(source_pin AS BLOB))<=? AND length(CAST(correlation AS BLOB))<=? AND length(CAST(decision_key AS BLOB))<=?',[waitId,runId,scope,limits.maxRecordBytes,limits.maxKeyBytes,limits.maxKeyBytes,limits.maxKeyBytes]);
  }

  /** 当前授权下的单个等待视图；不触发执行，不改变发布状态。 */
  pendingWaitBound<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,waitId:string):DurableReply<PendingWaitView> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    if(!identifier(runId,bound.limits.maxKeyBytes)||!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
    const started=performance.now();
    this.#creating=true;
    try{
      return this.#timedTx(started,bound.limits.localOperationMs,tx=>{
        if(!this.#current(metadata(tx))||!allowed(this.#options,'read',runId)) return rejected('REVISION_CONFLICT');
        if(!bound.current()||!tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND scope_id=? AND def_key=?',[runId,this.#options.namespace,bound.key]))return rejected('SCOPE_DENIED');
        const row=this.#waitRow(tx,this.#options.namespace,runId,waitId,bound.limits);
        const view=row&&row.state!=='closed'?pendingWaitView(row,bound.limits):rejected<PendingWaitView>('SCOPE_DENIED');
        return bound.current()&&allowed(this.#options,'read',runId)?view:rejected('SCOPE_DENIED');
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  /** 有界键集分页的等待视图：pending 或已消费但尚未并入的等待都可见，供 Host 发现 prompt 与状态。 */
  listPendingWaitsBound<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,limit:number,cursor?:string):DurableReply<Readonly<{records:readonly PendingWaitView[];complete:boolean;nextCursor?:string}>> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    const p=bound.limits;
    if(!identifier(runId,p.maxKeyBytes)||!natural(limit)||limit<1||limit>p.maxReturnItems||cursor!==undefined&&!identifier(cursor,p.maxKeyBytes)||!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
    const started=performance.now(),scope=this.#options.namespace;
    // 已并入的消费等待不再呈现；游标是最后一个可见等待的 id。
    const visible=" AND (state='pending' OR (state='consumed' AND EXISTS(SELECT 1 FROM dh_events e WHERE e.wait_id=dh_wait.wait_id AND e.handler_state='pending')))";
    this.#creating=true;
    try{
      return this.#timedTx(started,p.localOperationMs,tx=>{
        if(!this.#current(metadata(tx))||!allowed(this.#options,'read',runId)) return rejected('REVISION_CONFLICT');
        if(!tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND scope_id=? AND def_key=?',[runId,scope,bound.key])) return rejected('SCOPE_DENIED');
        const records:PendingWaitView[]=[];let after=cursor??'',examined=0,complete=false;
        for(let i=0;i<limit;i++){
          const row=tx.get<WaitRow>(waitSelect+' WHERE run_id=? AND scope_id=? AND wait_id>?'+visible+' ORDER BY wait_id LIMIT 1',[runId,scope,after]);
          examined++;
          if(!row){complete=true;break;}
          const view=pendingWaitView(row,p);
          if(view.kind!=='accepted') return view;
          records.push(view.value);after=row.wait_id;
        }
        if(!complete&&records.length===limit){
          const next=tx.get<{wait_id:string}>(waitSelect+' WHERE run_id=? AND scope_id=? AND wait_id>?'+visible+' ORDER BY wait_id LIMIT 1',[runId,scope,after]);
          complete=next===undefined;examined++;
        }
        if(examined>p.maxExaminedItems) return rejected('BOUND_EXCEEDED');
        if(!bound.current()||!allowed(this.#options,'read',runId))return rejected('SCOPE_DENIED');
        return accepted(Object.freeze({records:Object.freeze(records),complete,...(complete?{}:{nextCursor:after})}));
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  /** Host 确认已按精确发布修订对外发布 prompt；重复确认幂等，丢失确认时可重新发布同一 waitId。 */
  acknowledgeWaitPublicationBound<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,waitId:string,expectedRevision:number):DurableReply<void> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    if(!identifier(runId,bound.limits.maxKeyBytes)||!natural(expectedRevision)||!allowed(this.#options,'advance',runId)||!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
    const started=performance.now(),scope=this.#options.namespace;
    this.#creating=true;
    try{
      return this.#timedTx(started,bound.limits.localOperationMs,tx=>{
        const meta=metadata(tx);
        if(!this.#current(meta)||!allowed(this.#options,'advance',runId)) return rejected('REVISION_CONFLICT');
        if(!bound.current()||!allowed(this.#options,'read',runId)||!tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND scope_id=? AND def_key=?',[runId,scope,bound.key]))return rejected('SCOPE_DENIED');
        const row=this.#waitRow(tx,scope,runId,waitId,bound.limits);
        if(!row) return rejected('SCOPE_DENIED');
        if(row.publication_revision!==expectedRevision) return rejected('REVISION_CONFLICT');
        if(!bound.current()||!allowed(this.#options,'read',runId)||!allowed(this.#options,'advance',runId))return rejected('SCOPE_DENIED');
        if(row.publication==='acknowledged') return accepted(undefined);
        if(row.state==='closed')return rejected('CONTROL_STOPPED');
        const delta=Buffer.byteLength('acknowledged')-Buffer.byteLength('pending'),bytes=meta.logical_payload_bytes+delta;
        if(!natural(bytes)||bytes>bound.limits.maxPayloadBytes)return rejected('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,bound.limits,delta);
        timeGate(started,bound.limits.localOperationMs);
        if(tx.run("UPDATE dh_wait SET publication='acknowledged' WHERE wait_id=? AND run_id=? AND scope_id=? AND publication='pending' AND publication_revision=?",[waitId,runId,scope,expectedRevision]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=? AND policy_revision=? AND policy_digest=?',[bytes,meta.logical_payload_bytes,meta.policy_revision,meta.policy_digest]).changes!==1) throw Error('DH_WAIT_PUBLICATION');
        requireDurableCapacity(this.#db,this.#identity.path,bound.limits,0);
        timeGate(started,bound.limits.localOperationMs);
        return accepted(undefined);
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  /**
   * 显式消费一个等待：事务外由登记来源验证真实发送者，事务内复核等待/Run/控制修订/有效期/当前权限后
   * 原子写入事件身份、输入摘要、已验证载荷与来源证明并置 consumed。重复精确摘要只做观察，冲突摘要或外来来源拒绝。
   * 消费后 Run 仍为 WAITING，由显式 resume 继续；本方法不执行 continuation。
   */
  async resolveWaitBound<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,event:WaitEvent):Promise<DurableReply<RunView>> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    const p=bound.limits,scope=this.#options.namespace;
    if(!identifier(runId,p.maxKeyBytes)||!allowed(this.#options,'advance',runId)||!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
    interface Reviewed{readonly source:WaitSource<unknown>;readonly wait:WaitRow;readonly digest:string;readonly row:RunRow}
    type Duplicate=Readonly<{duplicate:true;run:RunView}>;
    // 两次事务共用的只读复核：任何一项不满足都在写入前拒绝。
    const review=(tx:SQLiteTransaction,l:DurableStoreLimits):DurableReply<Reviewed|Duplicate>=>{
      if(!bound.current()||!allowed(this.#options,'read',runId)||!allowed(this.#options,'advance',runId))return rejected('SCOPE_DENIED');
      const digest=waitEventDigest(event,l);
      if(digest.kind!=='accepted') return digest;
      const wait=this.#waitRow(tx,scope,runId,event.waitId,l);
      if(!wait) return rejected('WAIT_MISMATCH');
      const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,l.maxCheckpointBytes,l.maxRecordBytes]);
      if(!row||row.root_id!==runId||row.parent_id!==null) return rejected('SCOPE_DENIED');
      const view=runView(row,bound.pin);
      if(view.kind!=='accepted') return view;
      const existing=tx.get<WaitEventRow>(waitEventSelect+' WHERE scope_id=? AND source_id=? AND event_id=?',[scope,event.sourceId,event.eventId]);
      if(existing){
        if(existing.wait_id!==wait.wait_id||existing.run_id!==runId||existing.payload_digest!==digest.value) return rejected('WAIT_MISMATCH');
        return bound.current()&&allowed(this.#options,'read',runId)&&allowed(this.#options,'advance',runId)?accepted(Object.freeze({duplicate:true,run:view.value})):rejected('SCOPE_DENIED');
      }
      if(wait.state!=='pending'||row.phase!=='WAITING'||wait.source_id!==event.sourceId||wait.correlation!==event.correlation||wait.decision_key!==event.decisionKey) return rejected('WAIT_MISMATCH');
      if(wait.expected_revision!==event.expectedRevision||wait.expected_control_revision!==event.expectedControlRevision||row.revision!==event.expectedRevision||row.control_revision!==event.expectedControlRevision) return rejected('REVISION_CONFLICT');
      if(row.stop_intent!=='none') return rejected('CONTROL_STOPPED');
      const source=lookupWaitSource(bound.definition.manifest,wait.source_id,l);
      if(source.kind!=='accepted') return source;
      if(source.value.pin!==wait.source_pin||source.value.codec.id!==wait.codec_id||source.value.codec.version!==wait.codec_version) return rejected('PIN_MISMATCH');
      const time=currentTrustedTime(this.#options.policy,l.maxKeyBytes);
      if(time.kind!=='accepted') return time;
      const clock=validateRunClock(row,time.value,l);if(clock.kind!=='accepted')return clock;
      if(wait.expires_at!==null&&time.value.wallMs>=wait.expires_at) return rejected('WAIT_EXPIRED');
      return accepted(Object.freeze({source:source.value,wait,digest:digest.value,row}));
    };
    let prepared:DurableReply<Reviewed|Duplicate>;
    const started=performance.now();
    this.#creating=true;
    try{
      prepared=this.#timedTx(started,p.localOperationMs,tx=>{
        if(!this.#current(metadata(tx))||!allowed(this.#options,'advance',runId)) return rejected('REVISION_CONFLICT');
        return review(tx,p);
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
    if(prepared.kind!=='accepted') return prepared;
    if('duplicate' in prepared.value) return accepted(prepared.value.run);
    const {source,wait,digest,row}=prepared.value;
    // 事务外验证真实发送者/到期依据；回调不能持有事务，返回的值要经登记 codec 重新编码核验。
    let verified:DurableReply<{value:unknown;sourceRevision:string;evidenceRef:string}>;
    try{
      const result:unknown=source.verify(event);
      verified=(types.isPromise(result)?await result:result) as DurableReply<{value:unknown;sourceRevision:string;evidenceRef:string}>;
    }catch{return {kind:'unknown',code:'PROVIDER_UNKNOWN'};}
    if(verified.kind==='unknown') return verified;
    if(!verified||verified.kind!=='accepted'||!verified.value||!identifier(verified.value.sourceRevision,p.maxKeyBytes)||!identifier(verified.value.evidenceRef,p.maxKeyBytes)) return rejected('WAIT_MISMATCH');
    const payload=acceptedWaitPayload(source.codec as {encode(value:unknown):unknown;decode(encoded:unknown):DurableReply<unknown>},verified.value.value,p);
    if(payload.kind!=='accepted') return payload;
    this.#creating=true;
    try{
      return this.#timedTx(started,p.localOperationMs,tx=>{
        const meta=metadata(tx);
        if(!this.#current(meta)||!allowed(this.#options,'advance',runId)||!bound.current()) return rejected('REVISION_CONFLICT');
        const again=review(tx,p);
        if(again.kind!=='accepted') return again;
        if('duplicate' in again.value) return accepted(again.value.run);
        const current=again.value.row;
        if(again.value.wait.wait_id!==wait.wait_id||again.value.digest!==digest||current.revision!==row.revision||current.control_revision!==row.control_revision) return rejected('REVISION_CONFLICT');
        // 消费原子推进全局和局部修订，事件引用新修订。原等待封印及账本不改写。
        const revision=current.revision+1,table=durableDefinitionTable(bound.key);
        if(!natural(revision))return rejected('BOUND_EXCEEDED');
        const local=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+table+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(checkpoint)<=?',[runId,scope,bound.key,current.revision,p.maxCheckpointBytes]);
        if(!local)return rejected('STORE_CORRUPT');
        const checkpoint=decodeRootCheckpointProjection(bound,runId,current.input_digest,local.continuation,local.checkpoint,p,current.revision);
        if(checkpoint.kind!=='accepted')return checkpoint;
        const native=prepareNativeRoot(bound,p);
        if(native.kind!=='accepted')return native;
        const closure=validateCheckpointProjection(tx,runId,bound.key,current.input_digest,bound.definition.manifest,checkpoint.value.occurrenceRevision,checkpoint.value.children,p,bound.definition.limits.maxDepth);
        if(closure.kind!=='accepted')return closure;
        const ledger=readRootAdmissionLedger(tx,current,native.value,p,bound.definition.manifest,closure.value,meta.policy_revision);
        if(ledger.kind!=='accepted')return ledger;
        if(!matchesSafeCheckpoint(ledger.value,current.epoch,current.revision,checkpoint.value.occurrenceRevision,local.checkpoint))return rejected('CONTROL_STOPPED');
        const time=currentTrustedTime(this.#options.policy,p.maxKeyBytes);
        if(time.kind!=='accepted') return time;
        const clock=validateRunClock(current,time.value,p);
        if(clock.kind!=='accepted')return clock;
        if(wait.expires_at!==null&&time.value.wallMs>=wait.expires_at)return rejected('WAIT_EXPIRED');
        const fields=[scope,event.sourceId,event.eventId,wait.wait_id,runId,digest,payload.value,verified.value.sourceRevision,verified.value.evidenceRef,revision] as const;
        const bytes=meta.logical_payload_bytes+logicalBytes([...fields,'pending'])+Buffer.byteLength('consumed')-Buffer.byteLength('pending')+2*(Buffer.byteLength(String(revision))-Buffer.byteLength(String(current.revision)));
        if(!natural(bytes)||bytes>p.maxPayloadBytes||meta.subject_count>=p.maxStageSubjects) return rejected('BOUND_EXCEEDED');
        requireDurableCapacity(this.#db,this.#identity.path,p,Math.max(0,bytes-meta.logical_payload_bytes));
        if(!bound.current()||!allowed(this.#options,'read',runId)||!allowed(this.#options,'advance',runId))return rejected('SCOPE_DENIED');
        if(tx.run("UPDATE dh_wait SET state='consumed' WHERE wait_id=? AND run_id=? AND scope_id=? AND state='pending' AND expected_revision=? AND expected_control_revision=?",[wait.wait_id,runId,scope,event.expectedRevision,event.expectedControlRevision]).changes!==1||
          tx.run("INSERT INTO dh_events(scope_id,source_id,event_id,wait_id,run_id,payload_digest,accepted_payload,source_revision,source_evidence_ref,input_revision,handler_state) VALUES(?,?,?,?,?,?,?,?,?,?,'pending')",[...fields]).changes!==1||
          tx.run("UPDATE dh_runs SET revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND phase='WAITING' AND stop_intent='none' AND revision=? AND control_revision=?",[revision,runId,scope,bound.key,current.revision,current.control_revision]).changes!==1||
          tx.run('UPDATE '+table+' SET revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=?',[revision,runId,scope,bound.key,current.revision]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+1 WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND subject_count=?',[bytes,meta.policy_revision,meta.policy_digest,meta.logical_payload_bytes,meta.subject_count]).changes!==1) throw Error('DH_WAIT_CONSUME');
        requireDurableCapacity(this.#db,this.#identity.path,p,0);
        timeGate(started,p.localOperationMs);
        return runView({...current,revision},bound.pin);
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  /** 到期页是观察而非回调：返回当前授权范围内 dueAt 不晚于受信当前时间的 pending 等待，按 (dueAt, waitId) 键集分页。 */
  listDueBound(limit:number,cursor?:string):DurableReply<DueWaitPage> {
    if(this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const p=this.#effective.limits,scope=this.#options.namespace;
    if(!natural(limit)||limit<1||limit>p.maxReturnItems)return rejected('INVALID_DEFINITION');
    const prior=this.#dueCursor,policy=this.#effective;
    if(cursor!==undefined&&(!prior||prior.token!==cursor||prior.policy!==policy))return rejected('SCOPE_DENIED');
    const started=performance.now();
    this.#creating=true;
    try{
      const result=this.#timedTx<DurableReply<{page:DueWaitPage;next?:Readonly<{token:string;due:number;id:string;policy:EffectiveStorePolicy}>}>>(started,p.pageOperationMs,tx=>{
        if(!this.#current(metadata(tx))) return rejected('REVISION_CONFLICT');
        const time=currentTrustedTime(this.#options.policy,p.maxKeyBytes);
        if(time.kind!=='accepted') return time;
        let afterDue=cursor===undefined?-1:prior!.due,afterId=cursor===undefined?'':prior!.id;
        const records:DueWaitView[]=[];
        let complete=false,hasMore=false,last:{due:number;id:string}|undefined;
        for(let examined=0;examined<p.maxExaminedItems;examined++){
          const row=tx.get<{wait_id:string;run_id:string;due_at:number;expected_revision:number;expected_control_revision:number}>(waitSelect+" WHERE scope_id=? AND state='pending' AND due_at IS NOT NULL AND due_at<=? AND (due_at>? OR (due_at=? AND wait_id>?)) ORDER BY due_at,wait_id LIMIT 1",[scope,time.value.wallMs,afterDue,afterDue,afterId]);
          if(!row){complete=true;break;}
          // 每次扫描均前进，包括不可见行；对外游标只使用已授权的可见记录。
          afterDue=row.due_at;afterId=row.wait_id;
          if(!allowed(this.#options,'read',row.run_id)) continue;
          if(records.length===limit){hasMore=true;break;}
          records.push(Object.freeze({runId:row.run_id,waitId:row.wait_id,dueAt:row.due_at,expectedRevision:row.expected_revision,expectedControlRevision:row.expected_control_revision}));
          last={due:row.due_at,id:row.wait_id};
        }
        if(!complete&&!hasMore)return rejected('BOUND_EXCEEDED');
        const next=complete||!last?undefined:Object.freeze({token:randomUUID(),...last,policy});
        return accepted({page:Object.freeze({records:Object.freeze(records),complete,...(next?{nextCursor:next.token}:{})}),...(next?{next}:{})});
      });
      if(result.kind!=='accepted')return result;
      this.#dueCursor=result.value.next;
      return accepted(result.value.page);
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  /** 观察只使用持久原始描述符，不调用 makeReadback、dispatch 或 continuation。 */
  #originalObservation(row:OperationRow,p:DurableStoreLimits):DurableReply<{adapter:OperationAdapter<unknown,unknown,unknown>;original:OperationReadback<unknown>}> {
    try{
      if(row.scope_id!==this.#options.namespace||row.run_id!==row.occurrence_id||
        ![row.operation_id,row.run_id,row.provider_id,row.adapter_id,row.adapter_pin,row.resource_namespace,row.conflict_key,row.operation_slot].every(v=>identifier(v,p.maxKeyBytes))||
        row.operation_id!==durableDigest(JSON.stringify(['dh-operation-v1',row.run_id,row.occurrence_id,row.operation_slot]))||
        !/^[0-9a-f]{64}$/.test(row.input_digest)||!natural(row.observation_count)||!natural(row.observation_revision)||row.observation_count!==row.observation_revision||
        row.observation_count>p.maxObservationsPerOperation||!['reserved','uncertain','observed','settled'].includes(row.state)||
        !['pending','acknowledged','unavailable'].includes(row.delivery)||![0,1].includes(row.fence_active)||
        row.fence_active===0&&(row.state!=='settled'||row.delivery!=='acknowledged'))return rejected('STORE_CORRUPT');
      const adapter=lookupOperationAdapter(this.#options.declarations,row.provider_id,row.adapter_id,row.adapter_pin,p);
      if(adapter.kind!=='accepted')return adapter;
      const json=Buffer.from(row.descriptor).toString('utf8'),codec=canonicalDurableJson([adapter.value.descriptor.id,adapter.value.descriptor.version],p,p.maxRecordBytes);
      if(codec.kind!=='accepted'||codec.value!==row.descriptor_codec||durableDigest(json)!==row.descriptor_digest)return rejected('PIN_MISMATCH');
      const descriptor=decodeDurableValue(adapter.value.descriptor,json,p,p.maxRecordBytes);
      if(descriptor.kind!=='accepted')return descriptor;
      if(row.state==='settled'&&(!row.receipt_ref||!identifier(row.receipt_ref,p.maxKeyBytes)||!row.observed_output||
         !['committed','authoritative-no-effect','definitively-never-committed'].includes(row.observation_kind)||
         decodeDurableValue(adapter.value.output,Buffer.from(row.observed_output).toString('utf8'),p,p.maxRecordBytes).kind!=='accepted'))return rejected('STORE_CORRUPT');
      return accepted({adapter:adapter.value,original:Object.freeze({original:Object.freeze({operationId:row.operation_id,providerId:row.provider_id,resourceNamespace:row.resource_namespace,inputDigest:row.input_digest,resourceKey:row.conflict_key,operationSlot:row.operation_slot}),descriptor:descriptor.value})});
    }catch{return rejected('STORE_CORRUPT');}
  }

  /** 独立有限观察额度；不改变 Run 的控制、owner、执行预算或终态。 */
  async observeOperation(operationId:string):Promise<DurableReply<OperationObservation>> {
    if(this.#closed||this.#creating||!identifier(operationId,this.#effective.limits.maxKeyBytes))return rejected('STORE_UNADMITTED');
    const policy=this.#effective,scope=this.#options.namespace,p=policy.limits;
    const read=(tx:SQLiteTransaction)=>tx.get<OperationRow>('SELECT * FROM dh_operation WHERE operation_id=? AND scope_id=? AND length(descriptor)<=? AND (observed_output IS NULL OR length(observed_output)<=?)',[operationId,scope,p.maxRecordBytes,p.maxRecordBytes]);
    const access=(row:OperationRow)=>allowed(this.#options,'read',row.run_id)&&allowed(this.#options,'settle',row.run_id);
    const limitsFor=(tx:SQLiteTransaction,row:OperationRow):DurableReply<DurableStoreLimits>=>{
      const run=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=?'+runBounds,[row.run_id,scope,p.maxCheckpointBytes,p.maxRecordBytes]);
      if(!run||run.root_id!==row.run_id)return rejected('STORE_CORRUPT');
      const initial=decodePolicy(run.initial_policy_json,run.initial_policy_digest,'run');
      return initial.kind==='accepted'?intersectDurableLimits(initial.value,p):initial;
    };
    type Reservation={row:OperationRow;limits:DurableStoreLimits;adapter:OperationAdapter<unknown,unknown,unknown>;original:OperationReadback<unknown>;revision:number};
    let reserved:DurableReply<Reservation>;
    this.#creating=true;
    try{
      reserved=this.#timedTx<DurableReply<Reservation>>(performance.now(),p.localOperationMs,tx=>{
        const meta=metadata(tx);if(!this.#current(meta))return rejected('REVISION_CONFLICT');
        const row=read(tx);if(!row||!access(row))return rejected('SCOPE_DENIED');
        const limits=limitsFor(tx,row);if(limits.kind!=='accepted')return limits;
        const l=limits.value,original=this.#originalObservation(row,l);
        if(original.kind!=='accepted')return original;
        if(row.observation_count>=l.maxObservationsPerOperation)return rejected('BUDGET_EXHAUSTED');
        const revision=row.observation_revision+1,count=row.observation_count+1;
        const bytes=meta.logical_payload_bytes+logicalBytes([revision,count])-logicalBytes([row.observation_revision,row.observation_count]);
        if(!natural(bytes)||bytes>l.maxPayloadBytes||!access(row))return rejected('CONTROL_STOPPED');
        requireDurableCapacity(this.#db,this.#identity.path,l,Math.max(0,bytes-meta.logical_payload_bytes));
        if(tx.run('UPDATE dh_operation SET observation_revision=?,observation_count=? WHERE operation_id=? AND observation_revision=? AND observation_count=?',[revision,count,operationId,row.observation_revision,row.observation_count]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=?',[bytes,meta.logical_payload_bytes]).changes!==1)throw Error('DH_OPERATION_OBSERVATION');
        return accepted({row,limits:l,...original.value,revision});
      });
    }catch(error){return failure(error);}finally{this.#creating=false;}
    if(reserved.kind!=='accepted')return reserved;
    const v=reserved.value,controller=new AbortController();
    if(!access(v.row)||this.#closed||this.#effective!==policy||!registeredOperationAdapter(this.#options.declarations,v.adapter,v.limits))return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const timeout=setTimeout(()=>controller.abort(),v.limits.observationMs);
    let observation:import('./standard-workflow.js').StandardWorkflowOutcome<unknown>;
    try{
      observation=await Promise.race([Promise.resolve().then(()=>v.adapter.readback(v.original,controller.signal)),new Promise<import('./standard-workflow.js').StandardWorkflowOutcome<unknown>>(resolve=>controller.signal.addEventListener('abort',()=>resolve(operationUnknown()),{once:true}))]);
    }catch{return {kind:'unknown',code:'PROVIDER_UNKNOWN'};}finally{clearTimeout(timeout);}
    if(this.#closed||this.#creating||this.#effective!==policy||controller.signal.aborted)return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    this.#creating=true;
    try{
      return this.#timedTx<DurableReply<OperationObservation>>(performance.now(),p.localOperationMs,tx=>{
        const meta=metadata(tx);if(!this.#current(meta))return rejected('REVISION_CONFLICT');
        const row=read(tx);if(!row||!access(row)||row.observation_revision!==v.revision||row.observation_count!==v.revision||
          row.descriptor_digest!==v.row.descriptor_digest||row.input_digest!==v.row.input_digest||row.adapter_pin!==v.row.adapter_pin||row.state!==v.row.state||row.delivery!==v.row.delivery||row.fence_active!==v.row.fence_active)return rejected('REVISION_CONFLICT');
        const exact=this.#originalObservation(row,v.limits);if(exact.kind!=='accepted'||exact.value.adapter!==v.adapter)return rejected('PIN_MISMATCH');
        const result=classifyOperation(v.adapter,exact.value.original,observation,v.limits);
        if(result.kind!=='accepted')return result;
        const value=result.value,output=Buffer.from(value.output);
        if(row.observed_output!==null&&(row.observation_kind!==value.kind||row.receipt_ref!==value.receipt||Buffer.from(row.observed_output).toString()!==value.output))return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
        const bytes=meta.logical_payload_bytes+logicalBytes(['settled',output,value.kind,value.receipt])-logicalBytes([row.state,row.observed_output,row.observation_kind,row.receipt_ref]);
        if(!natural(bytes)||bytes>v.limits.maxPayloadBytes||!access(row)||!registeredOperationAdapter(this.#options.declarations,v.adapter,v.limits))return rejected('CONTROL_STOPPED');
        requireDurableCapacity(this.#db,this.#identity.path,v.limits,Math.max(0,bytes-meta.logical_payload_bytes));
        if(tx.run("UPDATE dh_operation SET state='settled',observed_output=?,observation_kind=?,receipt_ref=? WHERE operation_id=? AND observation_revision=? AND state=? AND delivery=? AND fence_active=?",[output,value.kind,value.receipt,operationId,v.revision,row.state,row.delivery,row.fence_active]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=?',[bytes,meta.logical_payload_bytes]).changes!==1)throw Error('DH_OPERATION_SETTLEMENT');
        return accepted({kind:value.kind,operationId,receiptRef:value.receipt});
      });
    }catch(error){return failure(error);}finally{this.#creating=false;}
  }

  /** ACK 绑定已发布的不可变结果版本，不推进业务状态，不重放副作用。 */
  acknowledgeBoundResult<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,resultRevision:number):DurableReply<RunView> {
    if(!natural(resultRevision)||!allowed(this.#options,'settle',runId))return rejected('SCOPE_DENIED');
    const proof=this.readInitialResult(bound,runId);
    if(proof.kind!=='accepted')return proof;
    if(proof.value.resultRevision!==resultRevision)return rejected('REVISION_CONFLICT');
    const policy=this.#effective,p=bound.limits,scope=this.#options.namespace;
    this.#creating=true;
    try{
      return this.#timedTx<DurableReply<RunView>>(performance.now(),p.localOperationMs,tx=>{
        const meta=metadata(tx);if(!this.#current(meta)||this.#bindings.get(bound)!==policy||!bound.current())return rejected('REVISION_CONFLICT');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=? AND result_revision=?'+runBounds,[runId,scope,bound.key,resultRevision,p.maxCheckpointBytes,p.maxRecordBytes]);
        const gate=()=>bound.current()&&allowed(this.#options,'read',runId)&&allowed(this.#options,'settle',runId);
        if(!row||!['SUCCEEDED','REJECTED','FAILED'].includes(row.phase)||row.stop_intent!=='none'||row.revision!==proof.value.run.revision||row.control_revision!==proof.value.run.controlRevision||!gate())return rejected('REVISION_CONFLICT');
        if(row.delivery==='unavailable')return rejected('CONTROL_STOPPED');
        const initial=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');if(initial.kind!=='accepted')return initial;
        const effective=intersectDurableLimits(initial.value,p);if(effective.kind!=='accepted')return effective;
        const l=effective.value,count=tx.get<{n:number}>('SELECT count(*) AS n FROM dh_operation WHERE run_id=?',[runId])?.n;
        if(count===undefined||count>l.maxOperationsPerRun)return rejected('BOUND_EXCEEDED');
        let bytes=meta.logical_payload_bytes,cursor='';
        const release:OperationRow[]=[];
        for(let i=0;i<count;i++){
          const op=tx.get<OperationRow>('SELECT * FROM dh_operation WHERE run_id=? AND operation_id>? AND length(descriptor)<=? AND length(observed_output)<=? ORDER BY operation_id LIMIT 1',[runId,cursor,l.maxRecordBytes,l.maxRecordBytes]);
          if(!op||op.state!=='settled'||this.#originalObservation(op,l).kind!=='accepted'||!['committed','authoritative-no-effect'].includes(op.observation_kind))return rejected('CONTROL_STOPPED');
          if(row.delivery==='acknowledged'?(op.delivery!=='acknowledged'||op.fence_active!==0):(op.delivery!=='pending'||op.fence_active!==1))return rejected('STORE_CORRUPT');
          cursor=op.operation_id;if(row.delivery==='pending'){release.push(op);bytes+=logicalBytes(['acknowledged',0])-logicalBytes([op.delivery,op.fence_active]);}
        }
        if(row.delivery==='acknowledged')return runView(row,bound.pin);
        bytes+=logicalBytes(['acknowledged'])-logicalBytes([row.delivery]);
        if(!natural(bytes)||bytes>l.maxPayloadBytes||!gate())return rejected('CONTROL_STOPPED');
        requireDurableCapacity(this.#db,this.#identity.path,l,Math.max(0,bytes-meta.logical_payload_bytes));
        for(const op of release)if(tx.run("UPDATE dh_operation SET delivery='acknowledged',fence_active=0 WHERE operation_id=? AND observation_revision=? AND state='settled' AND delivery='pending' AND fence_active=1",[op.operation_id,op.observation_revision]).changes!==1)throw Error('DH_OPERATION_ACK');
        if(tx.run("UPDATE dh_runs SET delivery='acknowledged' WHERE run_id=? AND result_revision=? AND revision=? AND control_revision=? AND phase IN ('SUCCEEDED','REJECTED','FAILED') AND delivery='pending'",[runId,resultRevision,row.revision,row.control_revision]).changes!==1||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=? WHERE singleton=1 AND logical_payload_bytes=?',[bytes,meta.logical_payload_bytes]).changes!==1)throw Error('DH_RESULT_ACK');
        return runView({...row,delivery:'acknowledged'},bound.pin);
      });
    }catch(error){return failure(error);}finally{this.#creating=false;}
  }

  /** 未完成只返回授权状态；终态结果走精确的原子发布证明，不启动执行。 */
  readBoundResult<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string):DurableReply<DurableResultView<O>> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    const run=this.inspect(runId);
    if(run.kind!=='accepted') return run;
    const pin=definitionPinDigest(run.value.pin,bound.limits.maxKeyBytes);
    if(pin.kind!=='accepted'||pin.value!==bound.key||!bound.current()||!allowed(this.#options,'read',runId)) return rejected('PIN_MISMATCH');
    return ['SUCCEEDED','REJECTED','FAILED'].includes(run.value.phase)?this.readInitialResult(bound,runId):accepted(Object.freeze({run:run.value}));
  }

  /** 受信定义的初始根结果读取；不把状态投影或任意 SQL 值当作结果。 */
  readInitialResult<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string):DurableReply<Readonly<{
    run:RunView;outcome:TerminalResultProjection<O>;resultRevision:number
  }>> {
    if(this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits,scope=this.#options.namespace,started=performance.now();
    if(this.#bindings.get(bound)!==policy||!bound.current()||!identifier(runId,p.maxKeyBytes)) return rejected('PIN_MISMATCH');
    this.#creating=true;
    try{
      if(!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
      const native=prepareNativeRoot(bound,bound.limits);
      if(native.kind!=='accepted') return native;
      return this.#timedTx(started,p.localOperationMs,tx=>{
        if(!this.#current(metadata(tx))) return rejected('REVISION_CONFLICT');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if(!row||!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
        if(!['SUCCEEDED','REJECTED','FAILED'].includes(row.phase)||row.root_id!==runId||row.parent_id!==null||row.epoch<1||row.stop_intent!=='none') return rejected('CONTROL_STOPPED');
        const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
        if(original.kind!=='accepted') return original;
        const effective=intersectDurableLimits(original.value,bound.limits);
        if(effective.kind!=='accepted') return effective;
        const limits=effective.value;
        timeGate(started,limits.localOperationMs);
        const stored=tx.get<{outcome_json:string;result_revision:number}>('SELECT outcome_json,result_revision FROM dh_runs WHERE run_id=? AND revision=? AND result_revision=? AND length(CAST(outcome_json AS BLOB))<=?',
          [runId,row.revision,row.revision,limits.maxRecordBytes]);
        const local=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+durableDefinitionTable(bound.key)+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(CAST(continuation AS BLOB))<=? AND length(checkpoint)<=?',
          [runId,scope,bound.key,row.revision,limits.maxKeyBytes,limits.maxCheckpointBytes]);
        if(!stored||!local||!validArtifactClosure(tx,runId,scope,limits)||tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId])) return rejected('STORE_CORRUPT');
        const checkpoint=decodeRootCheckpointProjection(bound,runId,row.input_digest,local.continuation,local.checkpoint,limits,row.revision);
        if(checkpoint.kind!=='accepted') return checkpoint;
        if(checkpoint.value.children.some(c=>c.revision!==1)||checkpoint.value.occurrenceRevision<1) return rejected('STORE_CORRUPT');
        const occurrence=validateCheckpointProjection(tx,runId,bound.key,row.input_digest,bound.definition.manifest,checkpoint.value.occurrenceRevision,checkpoint.value.children,limits,bound.definition.limits.maxDepth,true);
        if(occurrence.kind!=='accepted') return occurrence;
        const ledger=readRootAdmissionLedger(tx,row,native.value,limits,bound.definition.manifest,occurrence.value,policy.revision);
        if(ledger.kind!=='accepted') return ledger;
        // 读取终态结果同样要求全部既往 epoch 可跨越：等待续接中断按同一规则核对。
        const waits=waitClosure(tx,runId,scope,limits);
        if(!matchesSafeHistory(ledger.value,row.epoch-1,waits.kind==='accepted'&&waits.value.count>0)||!ledger.value.history.some(x=>x.admission_id==='root:'+row.epoch&&x.state==='settled'&&!x.checkpoint)||ledger.value.history.some(x=>x.state==='open')) return rejected('STORE_CORRUPT');
        const seal=ledger.value.history.find(x=>x.admission_id==='root:'+row.epoch)?.result;
        if(!seal||seal.revision!==stored.result_revision||seal.occurrenceRevision!==checkpoint.value.occurrenceRevision||seal.digest!==durableDigest(JSON.stringify([stored.outcome_json,Buffer.from(local.checkpoint).toString('utf8')]))) return rejected('PIN_MISMATCH');
        let result:TerminalResultProjection<O>;
        if(row.phase==='SUCCEEDED'){
          const outcome=JSON.parse(stored.outcome_json) as {outputJson?:unknown};
          if(typeof outcome.outputJson!=='string')return rejected('CODEC_INVALID');
          const exact=canonicalDurableJson({version:1,rootId:runId,definitionKey:bound.key,requestDigest:row.input_digest,status:'COMPLETE',outputJson:outcome.outputJson},limits,limits.maxRecordBytes);
          if(exact.kind!=='accepted'||exact.value!==stored.outcome_json)return rejected('PIN_MISMATCH');
          const value=decodeDurableValue(bound.definition.output,outcome.outputJson,limits,limits.maxRecordBytes);
          if(value.kind!=='accepted')return value;
          result=Object.freeze({status:'COMPLETE',value:value.value});
        }else{
          const identity={rootId:runId,definitionKey:bound.key,requestDigest:row.input_digest,resultRevision:stored.result_revision,checkpointDigest:durableDigest(Buffer.from(local.checkpoint).toString('utf8')),phase:row.phase};
          const decoded=decodeTerminalResultProjection(bound,identity,stored.outcome_json,local.checkpoint,local.continuation,row.revision,limits);
          if(decoded.kind!=='accepted')return decoded;
          result=decoded.value;
        }
        if(!bound.current()||!allowed(this.#options,'read',runId)) return rejected('SCOPE_DENIED');
        const run=runView(row,bound.pin);
        if(run.kind!=='accepted') return run;
        timeGate(started,limits.localOperationMs);
        return accepted(Object.freeze({run:run.value,outcome:result,resultRevision:stored.result_revision}));
      });
    }catch(error){return failure(error);}
    finally{this.#creating=false;}
  }

  /**
   * 仅初始根作用域及受限调用、固定节点和登记 Actor 阶段准入；恢复运行尚未接线。
   * 当前持久事务是唯一签发权限，内存账本只能进一步拒绝。
   */
  bindInitialNativeSession<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:RunView,
  ):DurableReply<StandardWorkflowSession> {
    return this.#bindInitialNativeSession(bound,runId,expected);
  }

  #bindInitialNativeSession<I,M extends object,S,O,C extends string>(bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:RunView,
    terminal?:{signal?:AbortSignal;revision:(view:RunView)=>void;schedule:(fn:(root:NativeWorkflowContext,kind:'child'|'actor'|'region',slot:PersistentChild<unknown,unknown>|PersistentActor<unknown,unknown>|PersistentRegion<unknown,unknown>,key:string,input:unknown,stage?:string)=>Promise<import('./standard-workflow.js').StandardWorkflowOutcome<unknown>>)=>void;finish:(result:import('./standard-workflow.js').StandardWorkflowOutcome<unknown>)=>RootTerminalCandidate|undefined;checkpoint:()=>Readonly<{next:C;stateJson:string}>|undefined;wait?:()=>Readonly<{wait:WaitSpec}>|undefined;published:(result:DurableReply<RunView>)=>void},
  ):DurableReply<StandardWorkflowSession> {
    if(this.#closed||this.#creating||this.#bindings.get(bound)!==this.#effective||!bound.current()) return rejected('STORE_UNADMITTED');
    if(expected.id!==runId||(!terminal&&(expected.epoch!==1||expected.phase!=='RUNNING'))) return rejected('CONTROL_STOPPED');
    try {
      const native=prepareNativeRoot(bound,bound.limits);
      if(native.kind!=='accepted') return native;
      const control=snapshotControl(bound.definition.control());
      const n=native.value,charge=n.rootCharge as ResourceCharge;
      const keys=['calls','steps','work','events','activeScopes','modelCalls','modelRetries','outputTokens','terminalReads'] as const;

      const l=control.limits;
      if(l.maxWork!==n.maxWork||l.maxEvents!==n.maxEvents||l.maxActiveScopes!==n.maxActiveScopes||
        l.maxActiveMs!==n.maxActiveMs||l.maxWallMs!==n.maxWallMs||l.maxSettlementMs!==n.maxSettlementMs||
        l.maxNoProgress!==n.maxNoProgress||control.knowledge.maxItems!==n.knowledgeMaxItems||
        JSON.stringify(l.model)!==JSON.stringify(n.model)) return rejected('PIN_MISMATCH');
      let revision=Object.freeze({...expected});
      let issued=false,publication:RootTerminalPublication|undefined,checkpointPublication:Readonly<{next:C;stateJson:string;current:()=>boolean}>|undefined;
      let waitPublication:Readonly<{wait:WaitSpec;current:()=>boolean}>|undefined;
      const pending=this.#nativeCheckpoint(bound,runId,expected);
      if(pending.kind!=='accepted') return pending;
      const remaining=pending.value.remaining;
      if(remaining.activeMs<1||pending.value.wallMs!==undefined&&pending.value.wallMs<1) return rejected('BUDGET_EXHAUSTED');
      const ledger=new WorkflowResourceLedger(remaining.calls,remaining.steps,{maxWork:remaining.work,maxEvents:remaining.events,maxActiveScopes:remaining.activeScopes,
        ...(l.model?{model:{...l.model,maxCalls:remaining.modelCalls,maxRetries:remaining.modelRetries}}:{})});
      const liveControl={...control,...(terminal?.signal?{signal:control.signal?AbortSignal.any([control.signal,terminal.signal]):terminal.signal}:{}),limits:{...l,maxActiveMs:Math.min(remaining.activeMs,pending.value.activeSliceMs),
        ...(pending.value.wallMs===undefined?{}:{maxWallMs:pending.value.wallMs})}};
      const actors=new Map(pending.value.pending.filter(x=>x.kind==='actor'&&x.parentId===runId).map(x=>[x.id,x]));
      const regions=new Map(pending.value.pending.filter(x=>x.kind==='region'&&x.parentId===runId&&x.regionProjection!==undefined).map(x=>[x.id,x]));
      const children=new Map(pending.value.pending.filter(x=>x.kind==='child'&&x.parentId===runId).map(x=>[x.id,x]));
      const childEntries=new Map<string,NonNullable<RootAdmissionReceipt['child']>>();
      const childCandidates=new Map<string,string>();
      const childPublications=new Map<string,Readonly<{id:string;output:string;current:()=>boolean;regionProjection?:string}>>();
      const regionProjections=new Map<string,string>();
      // 默认确定性根：普通 Function 使用原生内存计数器，在业务边界累计落盘。
      // 已登记效果、等待、子作用域及模型路径仍沿用原准入；无封印的简单根不可自动重放。
      const batchCalls=!!terminal&&n.model===undefined&&memoryOnlyManifest(bound.definition.manifest)&&
        pending.value.waitCount===0&&!pending.value.recovery&&pending.value.pending.length===0;
      let pendingCalls:ResourceCharge|undefined;
      const flushCalls=(closing=false):boolean=>{
        if(!pendingCalls)return true;
        const result=this.#rootAdmission(bound,runId,revision,undefined,undefined,pendingCalls,
          undefined,undefined,undefined,undefined,undefined,undefined,undefined,undefined,closing?'closing':undefined);
        if(result.kind!=='accepted')return false;
        pendingCalls=undefined;revision=result.value.run;terminal?.revision(revision);return true;
      };
      const runtime=new ManagedRuntime(liveControl,ledger,{runId,finishChild:(id,result,current)=>{
        const entry=childEntries.get(id),candidate=childCandidates.get(id);
        if(!entry){
          if(!terminal)return true;
          const occurrence=actors.get(id)??regions.get(id);
          if(!occurrence||result.status!=='COMPLETE'||!current())return false;
          const declaration=lookupOccurrenceDeclaration(bound.definition.manifest,occurrence.kind,occurrence.declarationKey,bound.limits);
          if(declaration.kind!=='accepted')return false;
          const encoded=encodeDurableValue(declaration.value.output,result.value,bound.limits,bound.limits.maxRecordBytes);
          if(encoded.kind!=='accepted')return false;
          const projection=regionProjections.get(id);
          if(occurrence.kind==='region'&&!projection&&occurrence.regionProjection===undefined)return false;
          childPublications.set(id,Object.freeze({id,output:encoded.value,current,...(projection?{regionProjection:projection}:{})}));return true;
        }
        if(candidate===undefined||result.status!=='COMPLETE'||!current())return false;
        const p=entry.budget.bound.limits,encoded=encodeDurableValue(entry.budget.bound.definition.output,result.value,p,p.maxRecordBytes);
        if(encoded.kind!=='accepted'||encoded.value!==candidate)return false;
        childPublications.set(id,Object.freeze({id,output:candidate,current}));return true;
      },...(terminal?{finishRoot:(result:import('./standard-workflow.js').StandardWorkflowOutcome<unknown>,current:()=>boolean)=>{const candidate=terminal.finish(result);if(candidate===undefined)return result.status!=='COMPLETE';if(!current())return false;publication=Object.freeze({candidate,current});return true;}}:{}),reserve:(kind,actual,local,spec,occurrenceId,regionSpec)=>{
        if(terminal&&!allowed(this.#options,'dispatch',runId)) return undefined;
        if(kind!=='call'&&!flushCalls())return undefined;
        if(kind==='child-entry'||kind==='child-call'){
          if(!issued||!local||!occurrenceId||!children.has(occurrenceId)||!allowed(this.#options,'dispatch',occurrenceId)) return undefined;
          const result=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,undefined,undefined,{id:occurrenceId,charge:actual,child:kind==='child-entry'?'entry':'call'});
          if(result.kind!=='accepted') return undefined;
          revision=result.value.run;terminal?.revision(revision);
          if(kind==='child-entry'){
            if(!result.value.child)return undefined;
            childEntries.set(occurrenceId,result.value.child);
          }
          return {settle:()=>{
            if(kind==='child-call')return true;
            const settled=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,result.value.admissionId,undefined,undefined,undefined,undefined,childPublications.get(occurrenceId));
            childEntries.delete(occurrenceId);childPublications.delete(occurrenceId);childCandidates.delete(occurrenceId);
            if(settled.kind!=='accepted') return false;
            revision=settled.value.run;terminal?.revision(revision);return true;
          }};
        }
        if(kind==='region'||kind==='region-op'||kind==='region-node'){
          if(!issued||!local||!occurrenceId||!regions.has(occurrenceId)||!allowed(this.#options,'dispatch',occurrenceId)||kind==='region-op'&&!regionSpec||kind==='region-node'&&!spec) return undefined;
          const result=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,undefined,undefined,{id:occurrenceId,charge:actual,...(regionSpec?{spec:regionSpec}:{}),...(kind==='region-node'&&spec?{nodeSpec:spec}:{})});
          if(result.kind!=='accepted') return undefined;
          revision=result.value.run;terminal?.revision(revision);
          if(terminal&&!allowed(this.#options,'dispatch',runId)) return undefined;
          return {settle:()=>{
            if(kind==='region-op') return true;
            const settled=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,result.value.admissionId,undefined,undefined,undefined,undefined,kind==='region-node'?undefined:childPublications.get(occurrenceId));
            if(kind!=='region-node'){childPublications.delete(occurrenceId);regionProjections.delete(occurrenceId);}
            if(settled.kind!=='accepted') return false;
            revision=settled.value.run;terminal?.revision(revision);return true;
          }};
        }
        if(kind==='actor'){
          if(!issued||local!==undefined||!occurrenceId||!actors.has(occurrenceId)||!allowed(this.#options,'dispatch',occurrenceId)) return undefined;
          const result=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,undefined,{id:occurrenceId,charge:actual});
          if(result.kind!=='accepted') return undefined;
          revision=result.value.run;terminal?.revision(revision);
          if(terminal&&!allowed(this.#options,'dispatch',runId)) return undefined;
          return {settle:()=>{
            const settled=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,result.value.admissionId,undefined,undefined,undefined,undefined,childPublications.get(occurrenceId));
            childPublications.delete(occurrenceId);
            if(settled.kind!=='accepted') return false;
            revision=settled.value.run;terminal?.revision(revision);return true;
          }};
        }
        if(kind==='node'){
          if(!issued||local!==undefined||!spec) return undefined;
          const result=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,{spec,charge:actual});
          if(result.kind!=='accepted') return undefined;
          revision=result.value.run;terminal?.revision(revision);
          if(terminal&&!allowed(this.#options,'dispatch',runId)) return undefined;
          return {settle:()=>{
            const settled=this.#rootAdmission(bound,runId,revision,undefined,undefined,undefined,undefined,result.value.admissionId);
            if(settled.kind!=='accepted') return false;
            revision=settled.value.run;return true;
          }};
        }
        if(kind==='call'){
          const model=(actual.modelCalls??0)>0;
          if(!issued||local!==undefined||keys.filter(k=>!(model?['calls','steps','work','events','modelCalls','modelRetries','outputTokens']:['calls','steps','work']).includes(k)).some(k=>(actual[k]??0)!==0)) return undefined;
          const call={calls:actual.calls,steps:actual.steps,work:actual.work??0,...(model?{events:actual.events??0,modelCalls:actual.modelCalls??0,modelRetries:actual.modelRetries??0,outputTokens:actual.outputTokens??0}:{})};
          if(batchCalls&&!model){
            const accumulated={calls:(pendingCalls?.calls??0)+call.calls,steps:(pendingCalls?.steps??0)+call.steps,
              work:(pendingCalls?.work??0)+call.work};
            // 沿用现有授权、修订、截止时间和累计上限检查，但不写调用行或推进持久修订。
            const checked=this.#rootAdmission(bound,runId,revision,undefined,undefined,accumulated,
              undefined,undefined,undefined,undefined,undefined,undefined,undefined,undefined,'check');
            if(checked.kind!=='accepted')return undefined;
            pendingCalls=accumulated;return {settle:()=>true};
          }
          if(!flushCalls())return undefined;
          const result=this.#rootAdmission(bound,runId,revision,undefined,undefined,call);
          if(result.kind!=='accepted') return undefined;
          revision=result.value.run;terminal?.revision(revision);
          if(terminal&&!allowed(this.#options,'dispatch',runId)) return undefined;
          return {settle:()=>true};
        }
        if(issued||local!==undefined||keys.some(k=>(actual[k]??0)!==(charge[k]??0))) return undefined;
        const receipt=this.reserveRootEntry(bound,runId,revision);
        if(receipt.kind!=='accepted') return undefined;
        issued=true;
        revision=receipt.value.run;terminal?.revision(revision);
        if(terminal&&!allowed(this.#options,'dispatch',runId)) return undefined;
        return {settle:()=>{
          const clock=this.#rootAdmissionClocks.get(receipt.value);
          if(!clock) return false;
          const flushed=flushCalls(true);
          if(!flushed){publication=undefined;checkpointPublication=undefined;waitPublication=undefined;}
          const result=this.#rootAdmission(bound,runId,revision,clock,undefined,undefined,undefined,undefined,undefined,undefined,publication,checkpointPublication,undefined,waitPublication);
          if(result.kind==='accepted'&&['CANCELLED','TIMED_OUT','PAUSED','UNKNOWN'].includes(result.value.run.phase))terminal?.published(accepted(result.value.run));
          else if(publication!==undefined||checkpointPublication!==undefined)terminal?.published(result.kind!=='accepted'?result:
            publication!==undefined&&!['SUCCEEDED','FAILED','REJECTED'].includes(result.value.run.phase)?rejected('CONTROL_STOPPED'):accepted(result.value.run));
          if(result.kind!=='accepted') return false;
          this.#rootAdmissionClocks.delete(receipt.value);
          return flushed||['CANCELLED','TIMED_OUT','UNKNOWN'].includes(result.value.run.phase);
        }};
      }});
      const schedule=async(root:NativeWorkflowContext,kind:'child'|'actor'|'region',slot:PersistentChild<unknown,unknown>|PersistentActor<unknown,unknown>|PersistentRegion<unknown,unknown>,key:string,input:unknown,stage?:string):Promise<import('./standard-workflow.js').StandardWorkflowOutcome<unknown>>=>{
        const parentId=root.scopeId,parent=parentId===runId?undefined:childEntries.get(parentId);
        if(!terminal||root.runId!==runId||!issued||!bound.current()||parentId!==runId&&(!parent||kind!=='child'))return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const decl=lookupOccurrenceDeclaration(parent?.budget.bound.definition.manifest??bound.definition.manifest,kind,slot.key,bound.limits);
        if(decl.kind!=='accepted'||decl.value.original!==slot||kind==='child'&&!decl.value.childDefinition)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        if(kind==='region'){
          const d=decl.value.regionDefinition;
          if(!d||d.replay!=='pure-read-only'||d.capabilities.some(c=>c.kind!=='function'||capabilityData(c)?.replay!=='pure-read-only')||d.clarify!==undefined)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        }
        const staged=guardLiveMemory<DurableReply<{id:string;reused:true;output:unknown}|{id:string;reused:false}>>(root,1+bound.limits.maxOccurrencesPerRun,current=>{
          const state={next:pending.value.checkpoint.next,state:pending.value.checkpoint.state};
          const data=this.#rootCheckpoint(bound,runId,revision,{...state,pending:{kind,parentId,declaration:slot,instanceKey:key,input,...(stage===undefined?{}:{stage})}},current);
          if(data.kind!=='accepted')return data;
          revision=data.value.run;terminal.revision(revision);
          if(data.value.acceptedChild)return accepted({id:data.value.acceptedChild.id,reused:true as const,output:data.value.acceptedChild.output});
          const node=data.value.pending.find(n=>n.kind===kind&&n.parentId===parentId&&n.declarationKey===slot.key&&n.instanceKey===key);
          if(!node)return rejected('STORE_CORRUPT');
          if(data.value.resumable){
            // 中断 occurrence 的重入：保持稳定实例身份，由同一原生入口重新执行；不重新物化。
            if(kind==='child'){const registered=this.bind(decl.value.childDefinition as DurableWorkflowDefinition<unknown,Record<string,unknown>,unknown,unknown,string>);if(registered.kind!=='accepted')return registered;children.set(node.id,node);}
            else if(kind==='actor')actors.set(node.id,node);
            else regions.set(node.id,node);
            return accepted({id:node.id,reused:false as const});
          }
          if(kind==='child'){
            const def=decl.value.childDefinition as DurableWorkflowDefinition<unknown,Record<string,unknown>,unknown,unknown,string>;
            const child=this.bind(def);if(child.kind!=='accepted')return child;
            const materialized=this.#materializePendingChild(bound,runId,revision,child.value,node.id,current);
            if(materialized.kind!=='accepted')return materialized;
            children.set(node.id,node);
          }else if(kind==='actor')actors.set(node.id,node);
          else if(decl.value.regionDefinition?.layout.length||decl.value.regionDefinition?.capabilities.length||Object.keys(decl.value.regionDefinition?.contextSlots??{}).length){
            regions.set(node.id,node);
          }else{
            const draft={version:1,rootId:runId,occurrenceId:node.id,pinDigest:node.pinDigest,scopeId:node.id,planRevision:0,factRevision:0,feedbackRevision:0,observationSequence:0,nodes:[],slots:[],edits:[],obligations:[]};
            const projected=this.#rootCheckpoint(bound,runId,revision,{...state,region:{id:node.id,projection:draft}},current);
            if(projected.kind!=='accepted')return projected;
            revision=projected.value.run;terminal.revision(revision);
            const region=projected.value.pending.find(n=>n.id===node.id);if(!region)return rejected('STORE_CORRUPT');
            regions.set(node.id,region);
          }
          return accepted({id:node.id,reused:false as const});
        });
        if(!staged||staged.kind!=='accepted')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        if(staged.value.reused)return {status:'COMPLETE',value:staged.value.output};
        return kind==='child'?runChild(root,staged.value.id):kind==='actor'?executeDeclaredActorStage(root,staged.value.id):executeDeclaredRegion(root,staged.value.id);
      };
      terminal?.schedule(schedule);
      const runChild=async(root:NativeWorkflowContext,id:string):Promise<import('./standard-workflow.js').StandardWorkflowOutcome<unknown>>=>{
        const occurrence=children.get(id);
        if(!occurrence||root.scopeId!==occurrence.parentId||root.runId!==runId||!bound.current()||!allowed(this.#options,'dispatch',runId)||!allowed(this.#options,'dispatch',id))return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const parent=occurrence.parentId===runId?undefined:childEntries.get(occurrence.parentId);
        if(occurrence.parentId!==runId&&!parent)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const declared=lookupOccurrenceDeclaration(parent?.budget.bound.definition.manifest??bound.definition.manifest,'child',occurrence.declarationKey,bound.limits);
        if(declared.kind!=='accepted'||!declared.value.childDefinition)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const definition=declared.value.childDefinition as DurableWorkflowDefinition<unknown,Record<string,unknown>,unknown,unknown,string>;
        const childControl=snapshotControl(definition.control()),completion=definition.completion;
        if(childControl.signal!==undefined||childControl.evidence!==undefined||childControl.observe!==undefined||completion.observe!==undefined||completion.requiredKnowledge.length||completion.terminalReads!==0)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        let candidate:string|undefined;
        const current=()=>{
          const entry=childEntries.get(id);
          if(!entry||!bound.current()||!entry.budget.bound.current()||!allowed(this.#options,'dispatch',runId)||!allowed(this.#options,'dispatch',id)||!childControl.current())return false;
          const time=currentTrustedTime(this.#options.policy,entry.budget.bound.limits.maxKeyBytes);
          return time.kind==='accepted'&&validateRunClock(entry.budget.row,time.value,entry.budget.bound.limits).kind==='accepted';
        };
        const result=await borrowDeclaredChildScope(root,id,definition.limits.maxDepth,childControl.limits.maxWork,{knowledge:childControl.knowledge,current},
          {...completion,validate:(output,view)=>{
            const entry=childEntries.get(id);
            if(!entry||candidate===undefined)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            const p=entry.budget.bound.limits,codec=definition.output;
            const before=encodeDurableValue(codec,output,p,p.maxRecordBytes);
            if(before.kind!=='accepted'||before.value!==candidate)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            const checked=snapshotOutcome(completion.validate(output,view));
            const after=encodeDurableValue(codec,output,p,p.maxRecordBytes);
            if(after.kind!=='accepted'||after.value!==candidate)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            if(checked.status==='COMPLETE')childCandidates.set(id,candidate);
            return checked;
          }},async scope=>{
            const entry=childEntries.get(id);
            if(!entry||entry.budget.bound.definition!==definition||scope.scopeId!==id||scope.runId!==runId||!current())return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            const p=entry.budget.bound.limits,profile=entry.budget.native,limits=childControl.limits;
            if(profile.knowledgeMaxItems!==childControl.knowledge.maxItems||limits.maxWork!==profile.maxWork||
              limits.maxEvents!==profile.maxEvents||limits.maxActiveMs!==profile.maxActiveMs||limits.maxWallMs!==profile.maxWallMs||limits.maxSettlementMs!==profile.maxSettlementMs||limits.maxActiveScopes!==profile.maxActiveScopes||limits.maxNoProgress!==profile.maxNoProgress||limits.model!==undefined)return managedFailure('WORKFLOW_DURABLE_ADMISSION');
            // 使用真实登记的子定义和当前子作用域；不借用根的 Memory。
            const blocked=()=>rejected<never>('CONTROL_STOPPED');
            const childBound=entry.budget.bound;
            this.#bindings.set(childBound,this.#effective);
            const live=()=>childEntries.get(id)===entry&&!scope.signal.aborted?entry.view:undefined;
            const memory=createLiveWorkflowMemory(this.#runtimeMemory(childBound,scope,live,()=>live()?revision:undefined));
            const context:DurableExecutionContext<Record<string,unknown>>=Object.freeze({root:scope,memory,run:entry.view,
              child:async <CI,CO>(slot:PersistentChild<CI,CO>,key:string,input:CI)=>{
                if(!live()||!terminal)return managedFailure<CO>('WORKFLOW_DURABLE_ADMISSION');
                return await schedule(scope,'child',slot,key,input) as import('./standard-workflow.js').StandardWorkflowOutcome<CO>;
              },actor:()=>Promise.resolve(managedFailure<never>('WORKFLOW_DURABLE_ADMISSION')),
              region:()=>Promise.resolve(managedFailure<never>('WORKFLOW_DURABLE_ADMISSION')),acceptedWait:blocked});
            const detachContext=attachMemoryContext(scope,memory,(selection,items,bytes)=>this.#projectLiveMemory(childBound,scope,live,entry.budget.next,selection,items,bytes),childBound.limits.maxRecordBytes);
            try{return await scope.work(1,async()=>{
              const handler=definition.continuations[entry.budget.next];
              if(!handler||!current())return managedFailure('WORKFLOW_DURABLE_ADMISSION');
              const step=await handler(context,entry.budget.state);
              if(!step||step.kind!=='complete'||step.outcome.status!=='COMPLETE')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
              const encoded=encodeDurableValue(definition.output,step.outcome.value,p,p.maxRecordBytes);
              if(encoded.kind!=='accepted')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
              const value=decodeDurableValue(definition.output,encoded.value,p,p.maxRecordBytes);
              if(value.kind!=='accepted')return managedFailure('WORKFLOW_DURABLE_ADMISSION');
              candidate=encoded.value;return {status:'COMPLETE',value:value.value};
            });}finally{detachContext();this.#liveMemoryViews.delete(live);this.#liveMemoryParents.delete(live);}
          });
        return result;
      };
      return accepted(createAdmissionBoundSession(bound.definition.limits,runtime,async(root,id)=>{
        const occurrence=actors.get(id);
        if(!occurrence||!occurrence.stage||root.runId!==runId||root.scopeId!==runId||!bound.current()) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const declaration=lookupOccurrenceDeclaration(bound.definition.manifest,'actor',occurrence.declarationKey,bound.limits);
        if(declaration.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const actor=declaration.value.original as PersistentActor<unknown,unknown>,stage=occurrence.stage;
        const encoded=encodeDurableValue(actor.input,occurrence.input,bound.limits,bound.limits.maxRecordBytes);
        if(encoded.kind!=='accepted'||durableDigest(encoded.value)!==occurrence.inputDigest) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const input=decodeDurableValue(actor.input,encoded.value,bound.limits,bound.limits.maxRecordBytes);
        if(input.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        return borrowActorScope(root,1,async(scope,attached)=>{
          if(scope.scopeId!==id||!bound.current()) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          // 只调用登记的真实阶段，不能由借用方替换业务回调。
          const result=snapshotOutcome(await actor.runStage(stage,input.value,scope));
          if(result.status!=='COMPLETE') return result;
          if(!bound.current()) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          if(!attached.project(actor.key,()=>({stage}))) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          const output=encodeDurableValue(actor.output,result.value,bound.limits,bound.limits.maxRecordBytes);
          if(output.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
          const value=decodeDurableValue(actor.output,output.value,bound.limits,bound.limits.maxRecordBytes);
          return value.kind==='accepted'?{status:'COMPLETE',value:value.value}:managedFailure('WORKFLOW_DURABLE_ADMISSION');
        },id);
      },async(root,id)=>{
        const occurrence=regions.get(id);
        if(!occurrence||root.runId!==runId||root.scopeId!==runId||!bound.current()) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const declaration=lookupOccurrenceDeclaration(bound.definition.manifest,'region',occurrence.declarationKey,bound.limits);
        if(declaration.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const d=declaration.value.regionDefinition;
        if(!d||d.replay!=='pure-read-only'||d.capabilities.some(c=>c.kind!=='function'||capabilityData(c)?.replay!=='pure-read-only')||d.clarify!==undefined) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const encoded=encodeDurableValue(declaration.value.input,occurrence.input,bound.limits,bound.limits.maxRecordBytes);
        if(encoded.kind!=='accepted'||durableDigest(encoded.value)!==occurrence.inputDigest) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const input=decodeDurableValue(declaration.value.input,encoded.value,bound.limits,bound.limits.maxRecordBytes);
        if(input.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const capture=(native:NativeRegionProjection):boolean=>{
          try{
            const manifest=bound.definition.manifest,p=bound.limits,slots:{nodeId:string|null;name:string;declarationKey:string;data:string}[]=[];
            const collect=(nodeId:string|null,entries:NativeRegionProjection['context'])=>{
              for(const [name,e] of entries){
                const declaration=lookupSlotByToken(manifest,e.slot,p);if(declaration.kind!=='accepted')return false;
                const data=encodeSlotProjection(manifest,{rootId:runId,occurrenceId:id,name:JSON.stringify([nodeId,name]),declarationKey:declaration.value.key},declaration.value,e.value,e.sources,native.frame,p);
                if(data.kind!=='accepted')return false;
                slots.push({nodeId,name,declarationKey:declaration.value.key,data:data.value});
              }return true;
            };
            if(!collect(null,native.context))return false;
            const nodes=native.nodes.map(n=>{
              if(n.outputs&&!collect(n.id,n.outputs))throw Error('DH_REGION_SLOT');
              return {id:n.id,section:n.section,required:n.required,state:n.state,attempt:n.attempt,node:n.node,...(n.obligation?{obligation:{epoch:n.obligation.epoch,scope:n.obligation.scope,evidenceKeys:n.obligation.evidenceKeys,sources:n.obligation.sources}}:{})};
            });
            const graph={version:1,rootId:runId,occurrenceId:id,pinDigest:occurrence.pinDigest,scopeId:id,planRevision:native.planRevision,factRevision:native.frame.epoch,feedbackRevision:native.feedbackRevision,observationSequence:native.observationSequence,nodes,slots,edits:native.edits,obligations:[]};
            const checked=validateRegionProjection(runId,manifest,occurrence,graph,native.frame,p);
            if(checked.kind!=='accepted')return false;
            regionProjections.set(id,checked.value);return true;
          }catch{return false;}
        };
        const result=await runDeclaredWorkflowRegion(root,d,input.value,id,terminal?capture:undefined);
        if(result.status!=='COMPLETE') return result;
        if(!bound.current()) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const output=encodeDurableValue(declaration.value.output,result.value,bound.limits,bound.limits.maxRecordBytes);
        if(output.kind!=='accepted') return managedFailure('WORKFLOW_DURABLE_ADMISSION');
        const value=decodeDurableValue(declaration.value.output,output.value,bound.limits,bound.limits.maxRecordBytes);
        return value.kind==='accepted'?{status:'COMPLETE',value:value.value}:managedFailure('WORKFLOW_DURABLE_ADMISSION');
      },terminal!==undefined,terminal?{requested:()=>terminal.checkpoint()!==undefined,prepare:current=>{
        const candidate=terminal.checkpoint();
        if(!candidate||!current())return false;
        const wait=terminal.wait?terminal.wait():undefined;
        checkpointPublication=Object.freeze({...candidate,current});
        waitPublication=wait?Object.freeze({wait:wait.wait,current}):undefined;
        return true;
      }}:undefined,runChild));
    } catch {return rejected('INVALID_DEFINITION');}
  }

  /** 根入口真实持久预约；内部收据尚不是 native 执行票据。 */
  reserveRootEntry<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,
  ):DurableReply<Readonly<{run:RunView;admissionId:string}>> {
    return this.#rootAdmission(bound,runId,expected);
  }

  /** 仅允许已发布的直属 Region 数据边界；内部收据不构成 native 调度授权。 */
  reserveRegionEntry<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,occurrenceId:string,
  ):DurableReply<Readonly<{run:RunView;admissionId:string}>> {
    return this.#rootAdmission(bound,runId,expected,undefined,occurrenceId);
  }

  /** 只结算本连接真实签发的根预约；重开不能恢复单调时间证明。 */
  settleRootEntry<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,receipt:Readonly<{run:RunView;admissionId:string}>,
  ):DurableReply<RunView> {
    const clock=this.#rootAdmissionClocks.get(receipt);
    if(!clock||clock.runId!==runId||clock.epoch!==receipt.run.epoch||clock.revision!==receipt.run.revision) return rejected('REVISION_CONFLICT');
    const result=this.#rootAdmission(bound,runId,receipt.run,clock);
    if(result.kind!=='accepted') return result;
    this.#rootAdmissionClocks.delete(receipt);
    return accepted(result.value.run);
  }

  #rootAdmission<I,M extends object,S,O,C extends string>(
    bound:BoundDefinition<I,M,S,O,C>,runId:string,expected:Pick<RunView,'revision'|'epoch'|'controlRevision'>,
    settlement?:Readonly<{runId:string;epoch:number;revision:number;started:number}>,regionId?:string,call?:ResourceCharge,node?:{spec:FixedNodeChargeSpec;charge:ResourceCharge},nodeSettlement?:string,actor?:{id:string;charge:ResourceCharge},liveRegion?:{id:string;charge:ResourceCharge;spec?:RegionOperationChargeSpec;nodeSpec?:FixedNodeChargeSpec;child?:'entry'|'call'},publication?:RootTerminalPublication,checkpointPublication?:Readonly<{next:C;stateJson:string;current:()=>boolean}>,childPublication?:Readonly<{id:string;output:string;current:()=>boolean;regionProjection?:string}>,
    waitPublication?:Readonly<{wait:WaitSpec;current:()=>boolean}>,
    callMode?:'check'|'closing',
  ):DurableReply<RootAdmissionReceipt> {
    if(this.#closed||this.#creating) return rejected('STORE_UNADMITTED');
    const policy=this.#effective,p=policy.limits,scope=this.#options.namespace;
    if(this.#bindings.get(bound)!==policy||!bound.current()) return rejected('PIN_MISMATCH');
    if(!identifier(runId,p.maxKeyBytes)||!expected||!natural(expected.revision)||!natural(expected.epoch)||!natural(expected.controlRevision)) return rejected('INVALID_DEFINITION');
    const expectedRevision=expected.revision,expectedEpoch=expected.epoch,expectedControl=expected.controlRevision,started=performance.now();
    this.#creating=true;
    try {
      if(!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
      const owner=currentOwner(this.#options.policy,p.maxKeyBytes);
      if(owner.kind!=='accepted') return owner;
      const encoded=ownerEncoding(owner.value,p);
      if(encoded.kind!=='accepted') return encoded;
      const native=prepareNativeRoot(bound,bound.limits);
      if(native.kind!=='accepted') return native;
      const result=this.#timedTx<DurableReply<RootAdmissionReceipt>>(started,p.localOperationMs,tx=>{
        const meta=metadata(tx);
        if(!this.#current(meta)) return rejected('REVISION_CONFLICT');
        const row=tx.get<RunRow>(runSelect+' WHERE run_id=? AND scope_id=? AND def_key=?'+runBounds,[runId,scope,bound.key,p.maxCheckpointBytes,p.maxRecordBytes]);
        if(!row||!allowed(this.#options,'advance',runId)) return rejected('SCOPE_DENIED');
        if(row.epoch!==expectedEpoch||row.owner_incarnation!==encoded.value) return rejected('STALE_EPOCH');
        const closing=!!settlement||!!nodeSettlement||callMode==='closing';
        const stopped=closing&&(row.stop_intent==='cancel'||row.stop_intent==='timeout');
        const pausing=closing&&row.stop_intent==='pause';
        if(row.revision!==expectedRevision||row.control_revision!==expectedControl&&!((stopped||pausing)&&row.control_revision===expectedControl+1)) return rejected('REVISION_CONFLICT');
        if(!['RUNNING','RECOVERING'].includes(row.phase)||row.stop_intent!=='none'&&!stopped&&!pausing) return rejected('CONTROL_STOPPED');
        const original=decodePolicy(row.initial_policy_json,row.initial_policy_digest,'run');
        if(original.kind!=='accepted') return original;
        const intersection=intersectDurableLimits(original.value,bound.limits);
        if(intersection.kind!=='accepted') return intersection;
        const limits=intersection.value;
        timeGate(started,limits.localOperationMs);
        if(row.initial_policy_revision>policy.revision||bound.definition.limits.maxDepth>limits.maxDepth) return rejected('REVISION_CONFLICT');
        const time=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if(time.kind!=='accepted') return time;
        let deadline=closing&&row.deadline_ms!==null&&time.value.wallMs>=row.deadline_ms;
        let stopping=stopped||deadline;
        if(stopping){
          if(!allowed(this.#options,'settle',runId))return rejected('SCOPE_DENIED');
          publication=undefined;checkpointPublication=undefined;childPublication=undefined;waitPublication=undefined;
        }
        const clock=validateRunClock(stopping?{...row,deadline_ms:null}:row,time.value,limits);
        if(clock.kind!=='accepted') return clock;
        const table=durableDefinitionTable(bound.key);
        const local=tx.get<{continuation:string;checkpoint:Uint8Array}>('SELECT continuation,checkpoint FROM '+table+' WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND length(CAST(continuation AS BLOB))<=? AND length(checkpoint)<=? AND length(local_memory)<=?',
          [runId,scope,bound.key,row.revision,limits.maxKeyBytes,limits.maxCheckpointBytes,limits.maxLocalMemoryBytes]);
        if(!local) return rejected('STORE_CORRUPT');
        const checkpoint=decodeRootCheckpointProjection(bound,runId,row.input_digest,local.continuation,local.checkpoint,limits,row.revision);
        if(checkpoint.kind!=='accepted') return checkpoint;
        const closure=validateCheckpointProjection(tx,runId,bound.key,row.input_digest,bound.definition.manifest,checkpoint.value.occurrenceRevision,checkpoint.value.children,limits,bound.definition.limits.maxDepth);
        if(closure.kind!=='accepted') return closure;
        const unresolvedOperation=tx.get<{n:number}>("SELECT 1 AS n FROM dh_operation WHERE run_id=? AND state<>'settled' LIMIT 1",[runId]);
        // 业务失败不能结清未知的外部事实；根预约仍可正常结算并保留恢复证明。
        if(settlement&&publication?.candidate.status!=='COMPLETE'&&unresolvedOperation)publication=undefined;
        if(pausing&&settlement&&(unresolvedOperation||closure.value.some(n=>n.status!=='accepted'))){publication=undefined;checkpointPublication=undefined;waitPublication=undefined;}
        // 等待闭包必须一致（每个等待已消费且恰有一个事件）；本次封印同时把这些事件标记为已并入。
        const waits=waitClosure(tx,runId,scope,limits);
        if(waits.kind!=='accepted'||
           (!stopping&&!call&&(!settlement||publication!==undefined||checkpointPublication!==undefined)&&unresolvedOperation)||
           !validArtifactClosure(tx,runId,scope,limits)) return rejected('CONTROL_STOPPED');
        const ledger=readRootAdmissionLedger(tx,row,native.value,limits,bound.definition.manifest,closure.value,policy.revision);
        if(ledger.kind!=='accepted') return ledger;
        if(!settlement&&!nodeSettlement&&(meta.subject_count>=limits.maxStageSubjects||ledger.value.history.length>=limits.maxOperationsPerRun)) return rejected('BOUND_EXCEEDED');
        const activeChild=liveRegion?.child?ledger.value.children.get(liveRegion.id):undefined;
        const childEntry=liveRegion?.child==='entry'?activeChild:undefined;
        if(liveRegion?.child&&(!activeChild||!activeChild.bound.current()||!allowed(this.#options,'advance',activeChild.id)||!allowed(this.#options,'dispatch',activeChild.id)))return rejected('SCOPE_DENIED');
        if(activeChild){const childClock=validateRunClock(activeChild.row,time.value,activeChild.bound.limits);if(childClock.kind!=='accepted')return childClock;}
        const reservation=settlement||nodeSettlement?undefined:liveRegion?.child?prepareLiveChild(row,native.value,ledger.value,limits,liveRegion.id,liveRegion.charge,liveRegion.child==='call'):liveRegion?prepareLiveRegion(row,native.value,ledger.value,limits,liveRegion.id,liveRegion.charge,liveRegion.spec,liveRegion.nodeSpec):actor?prepareActorEntry(row,native.value,ledger.value,limits,actor.id,actor.charge):node?prepareRootNode(row,native.value,ledger.value,limits,node.spec,node.charge):call?prepareRootCall(row,native.value,ledger.value,limits,call):prepareRootAdmission(row,native.value,ledger.value,limits,regionId);
        if(reservation&&reservation.kind!=='accepted') return reservation;
        const finalOwner=currentOwner(this.#options.policy,limits.maxKeyBytes);
        if(finalOwner.kind!=='accepted'||JSON.stringify(finalOwner.value)!==JSON.stringify(owner.value)) return {kind:'unknown' as const,code:'OWNER_UNPROVEN' as const};
        let finalTime=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
        if(finalTime.kind!=='accepted') return finalTime;
        if(finalTime.value.sourceId!==time.value.sourceId||finalTime.value.wallMs<time.value.wallMs) return {kind:'unknown' as const,code:'CLOCK_UNPROVEN' as const};
        if(closing&&!stopping&&row.deadline_ms!==null&&finalTime.value.wallMs>=row.deadline_ms){
          deadline=true;stopping=true;
          if(!allowed(this.#options,'settle',runId))return rejected('SCOPE_DENIED');
          publication=undefined;checkpointPublication=undefined;childPublication=undefined;waitPublication=undefined;
        }
        const finalClock=validateRunClock(stopping?{...row,deadline_ms:null}:row,finalTime.value,limits);
        if(finalClock.kind!=='accepted') return finalClock;
        if(!allowed(this.#options,'advance',runId)||!bound.current()) return rejected('SCOPE_DENIED');
        if(callMode==='check'){
          if(!call||!reservation||!allowed(this.#options,'dispatch',runId))return rejected('SCOPE_DENIED');
          const view=runView(row,bound.pin);
          return view.kind==='accepted'?accepted({run:view.value,admissionId:'root:'+row.epoch}):view;
        }
        let settled=nodeSettlement?prepareNodeSettlement(row,native.value,ledger.value,nodeSettlement,limits):settlement?prepareRootSettlement(row,native.value,ledger.value,Math.max(1,Math.ceil(performance.now()-settlement.started)),limits):undefined;
        if(settled&&settled.kind!=='accepted') return settled;
        if(!reservation&&!settled) return rejected('STORE_CORRUPT');
        const localDebit=reservation?.value.local;
        const debits=localDebit?[localDebit,...(localDebit.ancestors??[])]:[];
        const subjects=settlement||nodeSettlement?0:1+Number(localDebit!==undefined&&localDebit.prior===undefined);
        if(meta.subject_count+subjects>limits.maxStageSubjects) return rejected('BOUND_EXCEEDED');
        const revision=row.revision+1;
        let terminalJson:string|undefined,terminalBlob:Uint8Array|undefined,terminalOccurrenceRevision:number|undefined,terminalPhase:'SUCCEEDED'|'REJECTED'|'FAILED'='SUCCEEDED';
        if(publication!==undefined){
          if(!settlement||!settled||settled.value.open.occurrence_id!==runId||settled.value.open.admission_id!=='root:'+row.epoch||
             !matchesSafeHistory(ledger.value,row.epoch-1,waits.value.count>0)||closure.value.some(n=>n.status!=='accepted')||!allowed(this.#options,'settle',runId)||!allowed(this.#options,'dispatch',runId)||
             !tx.get<{n:number}>('SELECT 1 AS n FROM dh_runs WHERE run_id=? AND outcome_json IS NULL AND result_revision IS NULL',[runId])) return rejected('CONTROL_STOPPED');
          const candidate=publication.candidate;
          terminalPhase=candidate.status==='COMPLETE'?'SUCCEEDED':candidate.status==='REJECT'?'REJECTED':'FAILED';
          if(candidate.status==='COMPLETE'){
            const value=decodeDurableValue(bound.definition.output,candidate.output,limits,limits.maxRecordBytes);
            if(value.kind!=='accepted')return value;
            const canonical=canonicalDurableJson({version:1,rootId:runId,definitionKey:bound.key,requestDigest:row.input_digest,status:'COMPLETE',outputJson:candidate.output},limits,limits.maxRecordBytes);
            if(canonical.kind!=='accepted')return canonical;
            terminalJson=canonical.value;
          }
          terminalOccurrenceRevision=checkpoint.value.occurrenceRevision+1;
          const blob=encodeRootCheckpoint(bound,runId,row.input_digest,checkpoint.value.next,checkpoint.value.state,limits,terminalOccurrenceRevision,checkpoint.value.children);
          if(blob.kind!=='accepted') return blob;
          terminalBlob=blob.value;
          if(candidate.status!=='COMPLETE'){
            const identity={rootId:runId,definitionKey:bound.key,requestDigest:row.input_digest,resultRevision:revision,checkpointDigest:durableDigest(Buffer.from(terminalBlob).toString('utf8')),phase:terminalPhase};
            const encoded=encodeTerminalResultProjection(bound,identity,candidate,terminalBlob,checkpoint.value.next,revision,limits);
            if(encoded.kind!=='accepted')return encoded;
            terminalJson=encoded.value;
          }
          if(!publication.current()) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
          const ownerAfter=currentOwner(this.#options.policy,limits.maxKeyBytes),timeAfter=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
          if(ownerAfter.kind!=='accepted'||JSON.stringify(ownerAfter.value)!==JSON.stringify(owner.value)) return {kind:'unknown',code:'OWNER_UNPROVEN'};
          if(timeAfter.kind!=='accepted'||timeAfter.value.sourceId!==finalTime.value.sourceId||timeAfter.value.wallMs<finalTime.value.wallMs) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
          const afterClock=validateRunClock(row,timeAfter.value,limits);
          if(afterClock.kind!=='accepted') return afterClock;
          finalTime=timeAfter;
          if(!bound.current()||!allowed(this.#options,'advance',runId)||!allowed(this.#options,'dispatch',runId)||!allowed(this.#options,'settle',runId)) return rejected('SCOPE_DENIED');
        }
        if(terminalJson!==undefined){
          if(!settlement||terminalOccurrenceRevision===undefined) return rejected('STORE_CORRUPT');
          settled=prepareRootSettlement(row,native.value,ledger.value,Math.max(1,Math.ceil(performance.now()-settlement.started)),limits,undefined,
            {digest:durableDigest(JSON.stringify([terminalJson,Buffer.from(terminalBlob!).toString('utf8')])),revision,occurrenceRevision:terminalOccurrenceRevision});
          if(settled.kind!=='accepted') return settled;
        }
        let safeBlob:Uint8Array|undefined,safeOccurrenceRevision:number|undefined;
        if(checkpointPublication){
          if(publication||!settlement||!settled||settled.value.open.admission_id!=='root:'+row.epoch||!matchesSafeHistory(ledger.value,row.epoch-1,waits.value.count>0)||
            closure.value.some(n=>n.status!=='accepted')||ledger.value.history.some(x=>!x.admission_id.startsWith('root:')&&!x.admission_id.startsWith('call:')&&!x.admission_id.startsWith('child-entry:')&&!x.admission_id.startsWith('child-call:')&&!x.admission_id.startsWith('actor:')&&!x.admission_id.startsWith('region-live:')&&!x.admission_id.startsWith('region-op:')&&!x.admission_id.startsWith('region-node:'))||
            !allowed(this.#options,'settle',runId)||!allowed(this.#options,'dispatch',runId)) return rejected('CONTROL_STOPPED');
          const state=decodeDurableValue(bound.definition.state,checkpointPublication.stateJson,limits,limits.maxCheckpointBytes);
          const old=encodeDurableValue(bound.definition.state,checkpoint.value.state,limits,limits.maxCheckpointBytes);
          if(state.kind!=='accepted') return state;
          if(old.kind!=='accepted') return old;
          if(checkpointPublication.next===checkpoint.value.next&&checkpointPublication.stateJson===old.value) return rejected('CONTROL_STOPPED');
          safeOccurrenceRevision=checkpoint.value.occurrenceRevision+1;
          const blob=encodeRootCheckpoint(bound,runId,row.input_digest,checkpointPublication.next,state.value,limits,safeOccurrenceRevision,checkpoint.value.children);
          if(blob.kind!=='accepted') return blob;
          safeBlob=blob.value;
          if(!checkpointPublication.current()) return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
          const ownerAfter=currentOwner(this.#options.policy,limits.maxKeyBytes),timeAfter=currentTrustedTime(this.#options.policy,limits.maxKeyBytes);
          if(ownerAfter.kind!=='accepted'||JSON.stringify(ownerAfter.value)!==JSON.stringify(owner.value)) return {kind:'unknown',code:'OWNER_UNPROVEN'};
          if(timeAfter.kind!=='accepted'||timeAfter.value.sourceId!==finalTime.value.sourceId||timeAfter.value.wallMs<finalTime.value.wallMs) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
          const afterClock=validateRunClock(row,timeAfter.value,limits);
          if(afterClock.kind!=='accepted') return afterClock;
          finalTime=timeAfter;
          if(!bound.current()||!allowed(this.#options,'advance',runId)||!allowed(this.#options,'dispatch',runId)||!allowed(this.#options,'settle',runId)) return rejected('SCOPE_DENIED');
          settled=prepareRootSettlement(row,native.value,ledger.value,Math.max(1,Math.ceil(performance.now()-settlement.started)),limits,
            {digest:durableDigest(Buffer.from(safeBlob).toString('utf8')),revision,occurrenceRevision:safeOccurrenceRevision});
          if(settled.kind!=='accepted') return settled;
        }
        // 等待随检查点挂起一起封印：continuation/state、检查点封印、等待行与 WAITING 在同一事务落盘，之后才允许 Host 发布 prompt。
        let waitRow:Readonly<{id:string;fields:readonly (string|number|Uint8Array|null)[];sourceId:string}>|undefined;
        if(waitPublication){
          if(!checkpointPublication||safeBlob===undefined||publication||!waitPublication.current()) return rejected('CONTROL_STOPPED');
          const spec=canonicalWaitSpec(waitPublication.wait,limits);
          if(spec.kind!=='accepted') return spec;
          const source=lookupWaitSource(bound.definition.manifest,spec.value.sourceId,limits);
          if(source.kind!=='accepted') return source;
          if(spec.value.inputCodecId!==source.value.codec.id) return rejected('PIN_MISMATCH');
          const id=waitIdentity(runId,spec.value.correlation,revision,limits);
          if(id.kind!=='accepted') return id;
          if(tx.get<{n:number}>('SELECT 1 AS n FROM dh_wait WHERE run_id=? AND correlation=? LIMIT 1',[runId,spec.value.correlation])) return rejected('REVISION_CONFLICT');
          const count=tx.get<{n:number}>('SELECT count(*) AS n FROM (SELECT 1 FROM dh_wait WHERE run_id=? LIMIT ?)',[runId,limits.maxWaitsPerRun+1])?.n;
          if(count===undefined||count>=limits.maxWaitsPerRun||meta.subject_count>=limits.maxStageSubjects) return rejected('BOUND_EXCEEDED');
          const prompt=canonicalDurableJson(spec.value,limits,limits.maxRecordBytes);
          if(prompt.kind!=='accepted') return prompt;
          if(!natural(source.value.codec.version)) return rejected('PIN_MISMATCH');
          waitRow=Object.freeze({id:id.value,sourceId:spec.value.sourceId,fields:Object.freeze([id.value,runId,scope,runId,spec.value.sourceId,spec.value.correlation,spec.value.decisionKey,
            revision,spec.value.kind,'pending',source.value.pin,source.value.codec.id,source.value.codec.version,Buffer.from(prompt.value),revision,'pending',row.control_revision,
            spec.value.dueAt??null,spec.value.expiresAt??null])});
        }
        // 本次若是封印（结果/检查点/等待），把 handler 已读取的已接受事件标记为已并入；普通入场不动事件。
        const incorporate=!!settlement&&(publication!==undefined||checkpointPublication!==undefined)?waits.value.events.filter(e=>e.handler_state==='pending').length:0;
        if(activeChild){
          const childClock=validateRunClock(activeChild.row,finalTime.value,activeChild.bound.limits);
          if(childClock.kind!=='accepted')return childClock;
          if(!activeChild.bound.current()||!allowed(this.#options,'advance',activeChild.id)||!allowed(this.#options,'dispatch',activeChild.id))return rejected('SCOPE_DENIED');
        }
        // 原生子作用域完成验证后，将结果、子 occurrence、根 checkpoint 与预约结算一次提交。
        let childResult:Readonly<{id:string;child?:ChildBudget;json?:string;payload:Uint8Array;oldPayload:Uint8Array;checkpoint:Uint8Array;occurrenceRevision:number;bytes:number}>|undefined;
        if(childPublication){
          const id=childPublication.id,child=ledger.value.children.get(id),node=closure.value.find(n=>n.id===id);
          if(!node||node.status!=='pending'||!settled||!nodeSettlement||settled.value.open.occurrence_id!==id||
            !(node.kind==='child'&&child?.row.phase==='RUNNING'&&nodeSettlement.startsWith('child-entry:')||node.kind==='actor'&&nodeSettlement.startsWith('actor:')||node.kind==='region'&&nodeSettlement.startsWith('region-live:'))||
            !allowed(this.#options,'settle',runId)||!allowed(this.#options,'settle',id)||!allowed(this.#options,'dispatch',id)||!allowed(this.#options,'dispatch',runId))return rejected('CONTROL_STOPPED');
          const p=child?.bound.limits??limits,decl=lookupOccurrenceDeclaration(ledger.value.children.get(node.parentId)?.bound.definition.manifest??bound.definition.manifest,node.kind,node.declarationKey,p);
          if(decl.kind!=='accepted')return decl;
          const value=decodeDurableValue(decl.value.output,childPublication.output,p,p.maxRecordBytes);
          if(value.kind!=='accepted')return value;
          const output=child?encodeChildResult(runId,id,child.bound.key,child.row.input_digest,childPublication.output,p):accepted(childPublication.output);
          if(output.kind!=='accepted')return output;
          const payload=encodeOccurrenceOutputProjection(runId,bound.definition.manifest,closure.value,id,value.value,limits,true,childPublication.regionProjection);
          if(payload.kind!=='accepted')return payload;
          const occurrenceRevision=checkpoint.value.occurrenceRevision+1;
          const projection=childPublication.regionProjection;
          const refs=checkpoint.value.children.map(c=>c.id===id?{...c,revision:1,...(projection?{projectionDigest:durableDigest(projection)}:{})}:c);
          const rootBlob=encodeRootCheckpoint(bound,runId,row.input_digest,checkpoint.value.next,checkpoint.value.state,limits,occurrenceRevision,refs);
          if(rootBlob.kind!=='accepted')return rootBlob;
          const old=tx.get<{payload:Uint8Array}>("SELECT payload FROM dh_occurrences WHERE root_id=? AND occurrence_id=? AND status='pending' AND revision=0 AND length(payload)=?",[runId,id,node.encodedBytes]);
          if(!old||!childPublication.current())return rejected('CONTROL_STOPPED');
          const ownerAfter=currentOwner(this.#options.policy,p.maxKeyBytes),timeAfter=currentTrustedTime(this.#options.policy,p.maxKeyBytes);
          if(ownerAfter.kind!=='accepted'||JSON.stringify(ownerAfter.value)!==JSON.stringify(owner.value))return {kind:'unknown',code:'OWNER_UNPROVEN'};
          if(timeAfter.kind!=='accepted'||timeAfter.value.sourceId!==finalTime.value.sourceId||timeAfter.value.wallMs<finalTime.value.wallMs)return {kind:'unknown',code:'CLOCK_UNPROVEN'};
          for(const r of [row,...(child?[child.row]:[])]){const clock=validateRunClock(r,timeAfter.value,p);if(clock.kind!=='accepted')return clock;}
          finalTime=timeAfter;
          if(!bound.current()||child&&!child.bound.current()||!allowed(this.#options,'advance',runId)||!allowed(this.#options,'advance',id)||!allowed(this.#options,'dispatch',runId)||!allowed(this.#options,'dispatch',id)||!allowed(this.#options,'settle',runId)||!allowed(this.#options,'settle',id))return rejected('SCOPE_DENIED');
          settled=prepareNodeSettlement(row,native.value,ledger.value,nodeSettlement,limits,durableDigest(output.value),childPublication.regionProjection?durableDigest(childPublication.regionProjection):undefined);
          if(settled.kind!=='accepted')return settled;
          const bytes=logicalBytes(['accepted',1,payload.value,rootBlob.value,occurrenceRevision])-logicalBytes(['pending',0,old.payload,local.checkpoint,checkpoint.value.occurrenceRevision])+
            (child?logicalBytes(['SUCCEEDED',output.value,child.row.revision+1,child.row.revision+1,child.row.revision+1,finalTime.value.wallMs])-logicalBytes(['RUNNING',child.row.revision,child.row.revision,child.row.last_trusted_ms]):0);
          childResult={id,...(child?{child,json:output.value}:{}),payload:payload.value,oldPayload:old.payload,checkpoint:rootBlob.value,occurrenceRevision,bytes};
        }
        const childView=childEntry?runView({...childEntry.row,phase:'RUNNING',revision:childEntry.row.revision+1,epoch:row.epoch},childEntry.bound.pin):undefined;
        if(childView&&childView.kind!=='accepted')return childView;
        // 首次入场从 CREATED 物化行进入 RUNNING；中断重入在原 RUNNING 行上递增 revision、epoch 与 owner。
        const childReentry=childEntry&&childEntry.row.phase==='RUNNING';
        const childBytes=childEntry?logicalBytes([encoded.value,'RUNNING',childEntry.row.revision+1,childEntry.row.revision+1,row.epoch,finalTime.value.wallMs])-
          logicalBytes([childReentry?childEntry.row.owner_incarnation:null,childReentry?'RUNNING':'CREATED',childEntry.row.revision,childEntry.row.revision,childReentry?childEntry.row.epoch:0,childEntry.row.last_trusted_ms]):0;
        const mutation=settled?.value??reservation!.value;
        const stopFinal=stopping&&settlement!==undefined&&settled?.value.open.admission_id==='root:'+row.epoch;
        const pauseFinal=pausing&&!stopping&&settlement!==undefined&&settled?.value.open.admission_id==='root:'+row.epoch;
        // 只承认真实封存边界；业务已完成则允许终态胜出，没有封印也没有结果则保留 UNKNOWN。
        const stopIntent=stopping?(stopped?row.stop_intent:deadline?'timeout':'cancel'):pauseFinal&&terminalJson!==undefined?'none':row.stop_intent;
        const nextControl=row.control_revision+Number(stopping&&row.stop_intent!==stopIntent);
        const nextPhase:RunView['phase']=stopFinal?(stopIntent==='timeout'?'TIMED_OUT':'CANCELLED'):pauseFinal&&terminalJson===undefined?(safeBlob===undefined?'UNKNOWN':'PAUSED'):waitRow?'WAITING':row.phase;
        const delivery=stopFinal?'unavailable':row.delivery;
        const stopBytes=logicalBytes([nextControl,stopIntent,delivery])-logicalBytes([row.control_revision,row.stop_intent,row.delivery])+
          ((stopFinal||pauseFinal&&terminalJson===undefined)&&!waitRow?Buffer.byteLength(nextPhase)-Buffer.byteLength(row.phase):0);
        const safeBytes=safeBlob===undefined?0:logicalBytes([checkpointPublication!.next,safeBlob,safeOccurrenceRevision!])-
          logicalBytes([local.continuation,local.checkpoint,checkpoint.value.occurrenceRevision]);
        const terminalBytes=terminalJson===undefined?0:logicalBytes([terminalPhase,terminalJson,revision,'accepted',terminalOccurrenceRevision!,terminalBlob!])-
          logicalBytes([row.phase,'pending',checkpoint.value.occurrenceRevision,local.checkpoint]);
        const waitBytes=(waitRow?logicalBytes(waitRow.fields):0)+incorporate*(Buffer.byteLength('incorporated')-Buffer.byteLength('pending'))+
          (waitRow?Buffer.byteLength(nextPhase)-Buffer.byteLength(row.phase):0);
        const bytes=meta.logical_payload_bytes+mutation.bytes+terminalBytes+safeBytes+childBytes+(childResult?.bytes??0)+waitBytes+stopBytes+2*(Buffer.byteLength(String(revision))-Buffer.byteLength(String(row.revision)))+
          Buffer.byteLength(String(finalTime.value.wallMs))-Buffer.byteLength(String(row.last_trusted_ms));
        if(!natural(revision)||!natural(nextControl)||!natural(bytes)||bytes>limits.maxPayloadBytes) return rejected('BOUND_EXCEEDED');
        const view=runView({...row,revision,control_revision:nextControl,stop_intent:stopIntent,delivery,phase:terminalJson===undefined?nextPhase:terminalPhase},bound.pin);
        if(view.kind!=='accepted') return view;
        timeGate(started,limits.localOperationMs);
        requireDurableCapacity(this.#db,this.#identity.path,limits,Math.max(0,bytes-meta.logical_payload_bytes));
        if(tx.run("UPDATE dh_runs SET revision=?,last_trusted_ms=?,budget_json=?,phase=?,control_revision=?,stop_intent=?,delivery=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND control_revision=? AND owner_incarnation=? AND stop_intent=?",
          [revision,finalTime.value.wallMs,mutation.budget,nextPhase,nextControl,stopIntent,delivery,runId,scope,bound.key,row.revision,row.epoch,row.control_revision,encoded.value,row.stop_intent]).changes!==1||
          tx.run('UPDATE '+table+' SET revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=?',[revision,runId,scope,bound.key,row.revision]).changes!==1||
          (settled?tx.run("UPDATE dh_reservation SET state='settled',charge_json=? WHERE root_id=? AND admission_id=? AND epoch=? AND owner_incarnation=? AND state='open' AND charge_json=?",
            [settled.value.chargeJson,runId,settled.value.open.admission_id,row.epoch,encoded.value,settled.value.open.charge_json]).changes!==1:
            tx.run('INSERT INTO dh_reservation(root_id,admission_id,occurrence_id,epoch,owner_incarnation,charge_json,active_reserved_ms,state) VALUES(?,?,?,?,?,?,?,?)',reservation!.value.fields).changes!==1)||
          debits.some(d=>d.prior===undefined?
            tx.run('INSERT INTO dh_local_budget(root_id,occurrence_id,parent_occurrence,remaining_work) VALUES(?,?,?,?)',[runId,d.id,d.parent??null,d.remaining]).changes!==1:
            tx.run('UPDATE dh_local_budget SET remaining_work=? WHERE root_id=? AND occurrence_id=? AND parent_occurrence IS ? AND remaining_work=?',[d.remaining,runId,d.id,d.parent??null,d.prior]).changes!==1)||
          (childEntry&&(childReentry?
            tx.run("UPDATE dh_runs SET revision=?,epoch=?,owner_incarnation=?,last_trusted_ms=? WHERE run_id=? AND root_id=? AND parent_id=? AND scope_id=? AND def_key=? AND revision=? AND epoch=? AND owner_incarnation=? AND control_revision=0 AND phase='RUNNING' AND stop_intent='none' AND outcome_json IS NULL AND result_revision IS NULL AND budget_json=?",
              [childEntry.row.revision+1,row.epoch,encoded.value,finalTime.value.wallMs,childEntry.id,runId,childEntry.row.parent_id,scope,childEntry.bound.key,childEntry.row.revision,childEntry.row.epoch,childEntry.row.owner_incarnation,childEntry.row.budget_json]).changes!==1||
            tx.run('UPDATE '+durableDefinitionTable(childEntry.bound.key)+' SET revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=? AND memory_revision=0',[childEntry.row.revision+1,childEntry.id,scope,childEntry.bound.key,childEntry.row.revision]).changes!==1:
            tx.run("UPDATE dh_runs SET phase='RUNNING',revision=1,epoch=?,owner_incarnation=?,last_trusted_ms=? WHERE run_id=? AND root_id=? AND parent_id=? AND scope_id=? AND def_key=? AND revision=0 AND epoch=0 AND control_revision=0 AND owner_incarnation IS NULL AND phase='CREATED' AND stop_intent='none' AND budget_json=?",
              [row.epoch,encoded.value,finalTime.value.wallMs,childEntry.id,runId,childEntry.row.parent_id,scope,childEntry.bound.key,childEntry.row.budget_json]).changes!==1||
            tx.run('UPDATE '+durableDefinitionTable(childEntry.bound.key)+' SET revision=1 WHERE run_id=? AND scope_id=? AND def_key=? AND revision=0 AND memory_revision=0',[childEntry.id,scope,childEntry.bound.key]).changes!==1))||
          (childResult?.child&&(
            tx.run("UPDATE dh_runs SET phase='SUCCEEDED',revision=?,outcome_json=?,result_revision=?,last_trusted_ms=? WHERE run_id=? AND root_id=? AND parent_id=? AND owner_incarnation=? AND epoch=? AND revision=? AND control_revision=0 AND phase='RUNNING' AND stop_intent='none' AND outcome_json IS NULL AND result_revision IS NULL",
              [childResult.child.row.revision+1,childResult.json!,childResult.child.row.revision+1,finalTime.value.wallMs,childResult.child.id,runId,childResult.child.row.parent_id,encoded.value,row.epoch,childResult.child.row.revision]).changes!==1||
            tx.run('UPDATE '+durableDefinitionTable(childResult.child.bound.key)+' SET revision=? WHERE run_id=? AND scope_id=? AND def_key=? AND revision=?',[childResult.child.row.revision+1,childResult.child.id,scope,childResult.child.bound.key,childResult.child.row.revision]).changes!==1))||
          (childResult&&(tx.run("UPDATE dh_occurrences SET status='accepted',revision=1,payload=? WHERE root_id=? AND occurrence_id=? AND status='pending' AND revision=0 AND payload=?",[childResult.payload,runId,childResult.id,childResult.oldPayload]).changes!==1||
            tx.run('UPDATE '+table+' SET checkpoint=? WHERE run_id=? AND revision=? AND checkpoint=?',[childResult.checkpoint,runId,revision,local.checkpoint]).changes!==1||
            tx.run("UPDATE dh_occurrences SET revision=? WHERE root_id=? AND occurrence_id=? AND status='pending' AND revision=?",[childResult.occurrenceRevision,runId,runId,checkpoint.value.occurrenceRevision]).changes!==1))||
          (safeBlob!==undefined&&(
            tx.run('UPDATE '+table+' SET continuation=?,checkpoint=? WHERE run_id=? AND revision=? AND checkpoint=?',
              [checkpointPublication!.next,safeBlob,runId,revision,local.checkpoint]).changes!==1||
            tx.run("UPDATE dh_occurrences SET revision=? WHERE root_id=? AND occurrence_id=? AND revision=? AND status='pending'",
              [safeOccurrenceRevision!,runId,runId,checkpoint.value.occurrenceRevision]).changes!==1))||
          (terminalJson!==undefined&&(
            tx.run("UPDATE dh_runs SET phase=?,outcome_json=?,result_revision=? WHERE run_id=? AND revision=? AND epoch=? AND control_revision=? AND owner_incarnation=? AND phase IN ('RUNNING','RECOVERING') AND outcome_json IS NULL AND result_revision IS NULL",
              [terminalPhase,terminalJson,revision,runId,revision,row.epoch,row.control_revision,encoded.value]).changes!==1||
            tx.run('UPDATE '+table+' SET checkpoint=? WHERE run_id=? AND revision=? AND checkpoint=?',[terminalBlob!,runId,revision,local.checkpoint]).changes!==1||
            tx.run("UPDATE dh_occurrences SET status='accepted',revision=? WHERE root_id=? AND occurrence_id=? AND revision=? AND status='pending'",
              [terminalOccurrenceRevision!,runId,runId,checkpoint.value.occurrenceRevision]).changes!==1))||
          (waitRow&&tx.run('INSERT INTO dh_wait(wait_id,run_id,scope_id,occurrence_id,source_id,correlation,decision_key,expected_revision,kind,state,source_pin,codec_id,codec_version,prompt,publication_revision,publication,expected_control_revision,due_at,expires_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',waitRow.fields).changes!==1)||
          (incorporate>0&&tx.run("UPDATE dh_events SET handler_state='incorporated' WHERE run_id=? AND handler_state='pending'",[runId]).changes!==incorporate)||
          tx.run('UPDATE dh_meta SET logical_payload_bytes=?,subject_count=subject_count+? WHERE singleton=1 AND policy_revision=? AND policy_digest=? AND logical_payload_bytes=? AND subject_count=?',
            [bytes,subjects+(waitRow?1:0),policy.revision,policy.digest,meta.logical_payload_bytes,meta.subject_count]).changes!==1) throw Error('DH_DURABLE_ROOT_RESERVATION');
        requireDurableCapacity(this.#db,this.#identity.path,limits,0);
        timeGate(started,limits.localOperationMs);
        return accepted(Object.freeze({run:view.value,admissionId:settled?.value.open.admission_id??reservation!.value.fields[1],...(childEntry&&childView?.kind==='accepted'?{child:{budget:childEntry,view:childView.value}}:{})}));
      });
      if(result.kind==='accepted'&&!settlement&&!call&&!node&&!nodeSettlement&&!actor&&!liveRegion) this.#rootAdmissionClocks.set(result.value,{runId,epoch:result.value.run.epoch,revision:result.value.run.revision,started});
      return result;
    } catch(error) {return failure(error);}
    finally {this.#creating=false;}
  }

  close():DurableReply<void> {
    if(this.#activeControl.size)return rejected('OWNER_BUSY');
    if (this.#creating) return rejected('STORE_UNADMITTED');
    if (this.#closed) return accepted(undefined);
    try {this.#db.close();this.#closed=true;this.#pageCursor=undefined;this.#dueCursor=undefined;this.#memoryCursor=undefined;this.#sharedCursor=undefined;return accepted(undefined);}
    catch (error) {return failure(error);}
  }
}
