import { createHash } from 'node:crypto';
import { types } from 'node:util';
import type { SQLiteDatabaseOptions, SQLiteDatabaseElement } from './standard-sqlite.js';
import type { StandardJsonValue } from './standard-files.js';
import type { NativeWorkflowContext, WorkflowLimits } from './native-workflow-composition.js';
import type { WorkflowControlOptions, WorkflowCompletionPolicy } from './workflow-managed-contract.js';
import type { StandardWorkflowOutcome } from './standard-workflow.js';
import type { WorkflowSlot } from './workflow-slots.js';
import type { WorkflowRegionDefinition } from './workflow-region-contract.js';
import type { DurableRebindManifest } from './durable-codec.js';
import type { WorkflowMemoryElement } from './durable-workflow.js';
export type { DurableRebindManifest } from './durable-codec.js';

/** 持久操作的脱敏错误码。
 * @dhKind type
 * @dhCapability workflow
 */
export type DurableErrorCode =
  'INVALID_DEFINITION' | 'PIN_MISMATCH' | 'CODEC_INVALID' | 'BOUND_EXCEEDED' | 'SCOPE_DENIED' |
  'REVISION_CONFLICT' | 'OWNER_UNPROVEN' | 'OWNER_BUSY' | 'STALE_EPOCH' | 'CONTROL_STOPPED' |
  'WAIT_MISMATCH' | 'WAIT_EXPIRED' | 'CONFLICT_ACTIVE' | 'STORE_UNADMITTED' | 'STORE_CORRUPT' |
  'STORE_IO' | 'STORE_BUSY' | 'COMMIT_UNKNOWN' | 'RESTORE_UNPROVEN' | 'PROVIDER_UNKNOWN' |
  'MODEL_UNKNOWN' | 'ARTIFACT_STALE' | 'CLOCK_UNPROVEN' | 'DEADLINE_EXPIRED' | 'BUDGET_EXHAUSTED';

/** 持久操作的接纳、拒绝或不确定结果。
 * @dhKind type
 * @dhCapability workflow
 */
export type DurableReply<T> = Readonly<{ kind: 'accepted'; value: T }> |
  Readonly<{ kind: 'rejected' | 'unknown'; code: DurableErrorCode }>;

/** 定义、包及 Codec 清单的精确持久身份。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DefinitionPin {
  readonly definitionId: string;
  readonly version: string;
  readonly packageId: string;
  readonly packageDigest: string;
  readonly schemaVersion: number;
  readonly codecId: string;
  readonly codecVersion: number;
  readonly codecManifestDigest: string;
}

/** 可信业务值的类型化编码与解码。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DurableValueCodec<T> {
  readonly id: string;
  readonly version: number;
  encode(value: T): StandardJsonValue;
  decode(encoded: StandardJsonValue): DurableReply<T>;
}

/** 可配置的客户端存储及运行资源边界。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DurableStoreLimits {
  readonly maxRecordBytes: number;
  readonly maxCheckpointBytes: number;
  readonly maxLocalMemoryBytes: number;
  readonly maxReturnItems: number;
  readonly maxExaminedItems: number;
  /** 总保留运行数，包含已确认交付的终态运行；不是并发数。 */
  readonly maxRuns: number;
  readonly maxMemoryRecords: number;
  readonly maxOccurrencesPerRun: number;
  readonly maxWaitsPerRun: number;
  readonly maxOperationsPerRun: number;
  readonly maxDependencyVertices: number;
  readonly maxDependencyEdges: number;
  readonly maxDepth: number;
  readonly maxJsonItems: number;
  readonly maxKeyBytes: number;
  readonly maxPayloadBytes: number;
  readonly maxPhysicalBytes: number;
  readonly busyTimeoutMs: number;
  readonly activeSliceMs: number;
  readonly maxSafeRetries: number;
  readonly localOperationMs: number;
  readonly pageOperationMs: number;
  readonly maintenanceMs: number;
  readonly observationMs: number;
  readonly maxObservationsPerOperation: number;
  readonly maxStageSubjects: number;
  readonly maxManagedFiles: number;
  readonly maxRetainedBackups: number;
  readonly maxReconcileSubjectsPerCall: number;
}

/** 当前客户端配置的版本、摘要及完整限额。
 * @dhKind type
 * @dhCapability workflow
 */
export interface EffectiveStorePolicy {
  readonly revision: number;
  readonly digest: string;
  readonly limits: Readonly<DurableStoreLimits>;
}

const defaults: Readonly<DurableStoreLimits> = Object.freeze({
  maxRecordBytes: 65536, maxCheckpointBytes: 1048576, maxLocalMemoryBytes: 1048576,
  maxReturnItems: 100, maxExaminedItems: 1000, maxRuns: 1000, maxMemoryRecords: 10000,
  maxOccurrencesPerRun: 1000, maxWaitsPerRun: 1000, maxOperationsPerRun: 1000,
  maxDependencyVertices: 1000, maxDependencyEdges: 4000, maxDepth: 64,
  maxJsonItems: 16384, maxKeyBytes: 256, maxPayloadBytes: 268435456, maxPhysicalBytes: 536870912,
  busyTimeoutMs: 100, activeSliceMs: 1000, maxSafeRetries: 1,
  localOperationMs: 2000, pageOperationMs: 5000, maintenanceMs: 60000, observationMs: 10000,
  maxObservationsPerOperation: 16, maxStageSubjects: 20000,
  maxManagedFiles: 32, maxRetainedBackups: 2, maxReconcileSubjectsPerCall: 100,
});

const keys = Object.keys(defaults).sort() as (keyof DurableStoreLimits)[];
const keySet = new Set<string>(keys);
const storeOnly = new Set<keyof DurableStoreLimits>([
  'maxRuns', 'maxMemoryRecords', 'maxStageSubjects', 'maxManagedFiles',
  'maxRetainedBackups', 'maxPayloadBytes', 'maxPhysicalBytes', 'busyTimeoutMs',
  'maintenanceMs', 'maxReconcileSubjectsPerCall',
]);
const byteKeys = new Set<keyof DurableStoreLimits>([
  'maxRecordBytes', 'maxCheckpointBytes', 'maxLocalMemoryBytes', 'maxKeyBytes',
  'maxPayloadBytes', 'maxPhysicalBytes',
]);

/** 默认值是可覆盖的初始策略，不是部署硬上限。
 * @dhKind function
 * @dhCapability workflow
 */
export function defaultDurableStoreLimits(): Readonly<DurableStoreLimits> {
  return Object.freeze({ ...defaults });
}

export function accepted<T>(value: T): DurableReply<T> {
  return { kind: 'accepted', value };
}

export function rejected<T>(code: DurableErrorCode): DurableReply<T> {
  return { kind: 'rejected', code };
}

/** 内部配置解析：仅读取普通对象自身的数据属性，拒绝访问器、代理和未知键。 */
export function resolveDurableLimits(
  override?: Readonly<Partial<DurableStoreLimits>>,
  base: Readonly<DurableStoreLimits> = defaults,
  level: 'store' | 'workflow' | 'run' = 'store',
): DurableReply<Readonly<DurableStoreLimits>> {
  const result = { ...base };
  if (override !== undefined) {
    if (override === null || typeof override !== 'object' || types.isProxy(override)) return rejected('INVALID_DEFINITION');
    const proto: unknown = Object.getPrototypeOf(override);
    if (proto !== Object.prototype && proto !== null) return rejected('INVALID_DEFINITION');
    for (const k of Reflect.ownKeys(override)) {
      if (typeof k !== 'string' || !keySet.has(k)) return rejected('INVALID_DEFINITION');
      const key = k as keyof DurableStoreLimits;
      const d = Object.getOwnPropertyDescriptor(override, key);
      if (!d || !('value' in d) || !d.enumerable) return rejected('INVALID_DEFINITION');
      const v: unknown = d.value;
      if (typeof v !== 'number' || !Number.isSafeInteger(v)) return rejected('BOUND_EXCEEDED');
      if (level !== 'store' && (storeOnly.has(key) || v > base[key])) return rejected('BOUND_EXCEEDED');
      result[key] = v;
    }
  }
  for (const k of keys) {
    const n = result[k];
    const min = k === 'maxSafeRetries' || k === 'maxRetainedBackups' ? 0 : 1;
    if (!Number.isSafeInteger(n) || n < min || (!byteKeys.has(k) && n > 0x7fffffff)) {
      return rejected('BOUND_EXCEEDED');
    }
  }
  const p = result;
  if (p.maxDepth > Math.min(p.maxJsonItems, p.maxDependencyVertices, p.maxOccurrencesPerRun) ||
      p.maxReturnItems > p.maxExaminedItems || (level === 'store' && p.maxReconcileSubjectsPerCall > p.maxReturnItems) ||
      p.maxRecordBytes > Math.min(p.maxLocalMemoryBytes, p.maxPayloadBytes) ||
      p.maxCheckpointBytes > p.maxPayloadBytes || p.maxLocalMemoryBytes > p.maxPayloadBytes ||
      p.maxPayloadBytes > p.maxPhysicalBytes || p.maxKeyBytes > p.maxRecordBytes ||
      Math.max(p.maxRuns, p.maxMemoryRecords, p.maxOccurrencesPerRun, p.maxWaitsPerRun, p.maxOperationsPerRun) > p.maxStageSubjects ||
      p.maxRetainedBackups > p.maxManagedFiles ||
      p.activeSliceMs > p.localOperationMs || p.busyTimeoutMs > p.localOperationMs) {
    return rejected('BOUND_EXCEEDED');
  }
  return accepted(Object.freeze(p));
}

/**
 * 原始 Run 的限制和当前部署限制逐项取较小值。旧 Run 不获得新配置带来的额外额度。
 * 运行局部策略与存储级预算是两种约束；此函数不创建新预算或修改持久快照。
 */
export function intersectDurableLimits(original:Readonly<DurableStoreLimits>,current:Readonly<DurableStoreLimits>):DurableReply<Readonly<DurableStoreLimits>> {
  const result={...original};
  for (const key of keys) result[key]=Math.min(original[key],current[key]);
  // 当前局部返回额度下调不应使存储级恢复批量额度变成非法配置。
  return resolveDurableLimits(undefined,result,'run');
}

/** 配置摘要包含完整的固定排序数字字段，版本另由持久化状态管理。 */
export function canonicalPolicy(limits: Readonly<DurableStoreLimits>): string {
  return JSON.stringify(Object.fromEntries(keys.map(k => [k, limits[k]])));
}

export function policyDigest(limits: Readonly<DurableStoreLimits>): string {
  return createHash('sha256').update('dh-store-policy-v1\0').update(canonicalPolicy(limits)).digest('hex');
}

/** 读取已持久化的完整策略时拒绝缺项或非规范编码。 */
export function decodePolicy(json: string, digest: string, level:'store'|'run'='store'): DurableReply<Readonly<DurableStoreLimits>> {
  if (typeof json !== 'string' || Buffer.byteLength(json) > 8192) return rejected('STORE_CORRUPT');
  try {
    const raw: unknown = JSON.parse(json);
    if (raw === null || typeof raw !== 'object' || Object.keys(raw).length !== keys.length || !keys.every(key=>Object.hasOwn(raw,key))) return rejected('STORE_CORRUPT');
    const resolved = level==='store'?resolveDurableLimits(raw):resolveDurableLimits(undefined,raw as DurableStoreLimits,'run');
    if (resolved.kind !== 'accepted' || canonicalPolicy(resolved.value) !== json ||
        policyDigest(resolved.value) !== digest) return rejected('STORE_CORRUPT');
    return resolved;
  } catch {
    return rejected('STORE_CORRUPT');
  }
}

/** 受信定义的身份是完整 pin，不接受部分字段或同名替换。 */
const pinKeys = [
  'codecId', 'codecManifestDigest', 'codecVersion', 'definitionId', 'packageDigest',
  'packageId', 'schemaVersion', 'version',
] as const;

export function snapshotDefinitionPin(pin: DefinitionPin, maxKeyBytes: number): DurableReply<Readonly<DefinitionPin>> {
  if (pin === null || typeof pin !== 'object' || types.isProxy(pin) ||
      !Number.isSafeInteger(maxKeyBytes) || maxKeyBytes <= 0) return rejected('INVALID_DEFINITION');
  const proto: unknown = Object.getPrototypeOf(pin);
  if (proto !== Object.prototype && proto !== null) return rejected('INVALID_DEFINITION');
  const keys = Reflect.ownKeys(pin);
  if (keys.length !== pinKeys.length || keys.some(k => typeof k !== 'string' || !pinKeys.some(p => p === k))) {
    return rejected('INVALID_DEFINITION');
  }
  const fields: Record<string, string | number> = {};
  for (const k of pinKeys) {
    const d = Object.getOwnPropertyDescriptor(pin, k);
    if (!d || !('value' in d) || !d.enumerable) return rejected('INVALID_DEFINITION');
    const v: unknown = d.value;
    if (k === 'schemaVersion' || k === 'codecVersion') {
      if (typeof v !== 'number' || !Number.isSafeInteger(v) || v < 1 || v > 0x7fffffff) return rejected('INVALID_DEFINITION');
    } else {
      if (typeof v !== 'string' || !v.trim() || v.includes('\0') ||
          Buffer.byteLength(v) > maxKeyBytes) return rejected('INVALID_DEFINITION');
      if ((k === 'packageDigest' || k === 'codecManifestDigest') && !/^[0-9a-f]{64}$/.test(v)) return rejected('PIN_MISMATCH');
    }
    fields[k] = v;
  }
  return accepted(Object.freeze(fields as unknown as DefinitionPin));
}

/** 规范定义身份用于表名和持久绑定；同名不同包或版本不能替代。 */
export function definitionPinDigest(pin: DefinitionPin, maxKeyBytes: number): DurableReply<string> {
  const snapshot = snapshotDefinitionPin(pin, maxKeyBytes);
  if (snapshot.kind !== 'accepted') return snapshot;
  return accepted(createHash('sha256').update('dh-definition-pin-v1\0')
    .update(JSON.stringify(snapshot.value)).digest('hex'));
}

/** 持久逻辑运行的操作阶段，独立于业务 Outcome。
 * @dhKind type
 * @dhCapability workflow
 */
export type RunPhase='CREATED'|'RUNNING'|'WAITING'|'PAUSED'|'RECOVERING'|'UNKNOWN'|
 'SUCCEEDED'|'FAILED'|'REJECTED'|'CANCELLED'|'TIMED_OUT';
export type TerminalPhase=Extract<RunPhase,'SUCCEEDED'|'FAILED'|'REJECTED'|'CANCELLED'|'TIMED_OUT'>;

/** 当前授权下返回的持久运行状态投影。
 * @dhKind type
 * @dhCapability workflow
 */
export interface RunView {readonly id:string;readonly rootId:string;readonly parentId?:string;readonly pin:DefinitionPin;
 readonly phase:RunPhase;readonly revision:number;readonly controlRevision:number;readonly epoch:number;
 readonly delivery:'pending'|'acknowledged'|'unavailable';readonly reason?:string}
/** 当前受信 Run 状态及已验证的持久业务结果；非终态没有业务结果。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DurableResultView<O> {readonly run:RunView;readonly outcome?:StandardWorkflowOutcome<O>;readonly resultRevision?:number}
/** 有界的任务状态页及不透明游标。
 * @dhKind type
 * @dhCapability workflow
 */
export interface RunPage {readonly records:readonly RunView[];readonly complete:boolean;readonly nextCursor?:string}
/** 持久记忆及任务授权的作用域种类.
 * @dhKind type
 * @dhCapability workflow
 */
export type MemoryScopeKind='step'|'workflow'|'task'|'session'|'user'|'app';
/** 领域授权所使用的明确作用域身份。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryScope {readonly kind:MemoryScopeKind;readonly id:string}
/** 记忆的精确领域、编码、作用域、位置及修订引用。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryRef {readonly id:string;readonly revision:number;readonly scope:MemoryScope;readonly fieldKey:string;readonly domainId:string;readonly domainPin:string;readonly codecId:string;readonly codecVersion:number;readonly location:Readonly<{kind:'local';runId:string;definitionId:string}|{kind:'shared'}>}
/** 受信来源身份、修订及可选有效期。
 * @dhKind type
 * @dhCapability workflow
 */
export interface SourceReference {readonly sourceId:string;readonly revision:string;readonly scope:MemoryScope;readonly validUntil?:number}
/** 领域确认及其来源，不代表永久授权。
 * @dhKind type
 * @dhCapability workflow
 */
export interface ConfirmationView {readonly status:'confirmed'|'observed'|'derived'|'inferred'|'invalidated'|'revoked';readonly source:SourceReference;readonly confirmedAt?:number}
/** 经授权的记忆元数据，不包含业务值。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryMetadata {readonly ref:MemoryRef;readonly status:ConfirmationView['status'];readonly provenance:readonly SourceReference[];readonly confirmations:readonly ConfirmationView[];readonly retentionUntil:number;readonly validUntil?:number}
/** 带精确引用、来源及状态的类型化业务记忆。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryRecord<T> {readonly ref:MemoryRef;readonly value:T;readonly status:'confirmed'|'observed'|'derived'|'inferred';
 readonly sources:readonly MemoryRef[];readonly provenance:readonly SourceReference[];readonly validUntil?:number}
/** 尚待领域确认的类型化记忆候选。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryCandidate<T> {readonly value:T;readonly origin:'user'|'authority'|'derived'|'inferred';
 readonly sources:readonly MemoryRef[];readonly provenance:readonly SourceReference[];readonly validUntil?:number}
/** 受信字段的编码、作用域、保留期与确认规则。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryField<T> {readonly codec:DurableValueCodec<T>;readonly scopes:readonly MemoryScopeKind[];
 /** 未撤销/未失效的记录数上限；全局记录及字节额度仍包含墓碑。 */
 readonly maxEntries:number;readonly retentionMs:number;readonly confirm:(candidate:MemoryCandidate<T>)=>DurableReply<Readonly<{value:T;confirmation:ConfirmationView}>>}
/** 领域记忆字段与值类型映射。
 * @dhKind type
 * @dhCapability workflow
 */
export type MemoryFields<M extends object>={readonly [K in keyof M]:MemoryField<M[K]>};
/** 有界记忆查询及连接游标。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryQuery {readonly scope:MemoryScope;readonly limit:number;readonly maxExamined:number;readonly cursor?:string}
/** 有界查询记录、检查计数及完成状态。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryPage<T>{readonly records:readonly MemoryRecord<T>[];readonly examined:number;
 readonly complete:boolean;readonly nextCursor?:string}
/** 在受信应用组合阶段注册的记忆领域。
 * @dhKind type
 * @dhCapability workflow
 */
export interface MemoryDomain<M extends object>{readonly id:string;readonly pin:string;readonly fields:MemoryFields<M>}

export interface WorkflowMemoryAccess<M extends object> {

 read<K extends keyof M & string>(key:K,ref:MemoryRef):DurableReply<MemoryRecord<M[K]>>;
 query<K extends keyof M & string>(key:K,request:MemoryQuery):DurableReply<MemoryPage<M[K]>>;
 capture<K extends keyof M & string>(key:K,scope:MemoryScope,candidate:MemoryCandidate<M[K]>):DurableReply<MemoryRef>;
 correct<K extends keyof M & string>(key:K,ref:MemoryRef,candidate:MemoryCandidate<M[K]>):DurableReply<MemoryRef>;
 metadata(ref:MemoryRef):DurableReply<MemoryMetadata>;
 queryMetadata(key:keyof M & string,request:MemoryQuery):DurableReply<Readonly<{records:readonly MemoryMetadata[];examined:number;complete:boolean;nextCursor?:string}>>;
 revoke(ref:MemoryRef):DurableReply<void>;
 remove(ref:MemoryRef):DurableReply<void>;
 handoff(ref:MemoryRef,target:MemoryScope):DurableReply<MemoryRef>;
}

/** 等待的业务种类。
 * @dhKind type
 * @dhCapability workflow
 */
export type WaitKind='user'|'approval'|'child'|'external-job'|'time'|'dependency'|'readback';
/** 来源验证结果：类型化投影、来源修订与非授权的证据引用；不含可重用的审批令牌或凭据。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WaitVerification<P> {readonly value:P;readonly sourceRevision:string;readonly evidenceRef:string}
/** 登记的等待来源：原生身份、pin、类型化 codec 与事务外的真实验证；不是字符串授权。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WaitSource<P> {readonly id:string;readonly pin:string;readonly codec:DurableValueCodec<P>;
 readonly verify:(event:WaitEvent)=>Promise<DurableReply<WaitVerification<P>>>}
/** 当前授权下的等待视图；发布状态与期望修订用于精确确认和重入。
 * @dhKind type
 * @dhCapability workflow
 */
export interface PendingWaitView {readonly runId:string;readonly waitId:string;readonly spec:WaitSpec;
 readonly expectedRevision:number;readonly publicationRevision:number;readonly expectedControlRevision:number;readonly phase:'pending'|'consumed';readonly publication:'pending'|'acknowledged'}
/** 到期等待的受信投影；到期页只是观察，不是回调或推进许可。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DueWaitView {readonly runId:string;readonly waitId:string;readonly dueAt:number;readonly expectedRevision:number;readonly expectedControlRevision:number}
/** 有界的到期等待页及不透明游标。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DueWaitPage {readonly records:readonly DueWaitView[];readonly complete:boolean;readonly nextCursor?:string}
/** 等待规格：来源、关联、决策键、可选时效与无秘密的 Host 提示投影。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WaitSpec {readonly kind:WaitKind;readonly sourceId:string;readonly correlation:string;readonly decisionKey:string;
 readonly expiresAt?:number;readonly dueAt?:number;readonly inputCodecId:string;readonly prompt:StandardJsonValue}
/** 等待事件：Host 提交的输入投影；只有经登记来源验证后才成为已接受输入。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WaitEvent {readonly waitId:string;readonly eventId:string;readonly expectedRevision:number;
 readonly correlation:string;readonly sourceId:string;readonly decisionKey:string;readonly expectedControlRevision:number;readonly payload:StandardJsonValue}
type FinalBusiness<O>=Extract<StandardWorkflowOutcome<O>,{readonly status:'COMPLETE'}>|
 Readonly<{status:'REJECT'|'FAILED';reason:{code:string;message:string}}>;
export type DurableStep<S,O,C extends string> =
 | Readonly<{kind:'complete';outcome:FinalBusiness<O>}>
 | Readonly<{kind:'checkpoint';next:C;state:S}>
 | Readonly<{kind:'wait';next:C;state:S;businessStatus:'ASK'|'WAIT';wait:WaitSpec}>
 | Readonly<{kind:'unknown';next:C;state:S;reason:string}>;
/** 已接受等待输入：由持久已接受事件重水化的类型化值，不是授权或可重放的凭据。
 * @dhKind type
 * @dhCapability workflow
 */
export interface AcceptedWaitInput<P> {readonly eventId:string;readonly waitId:string;readonly sourceId:string;readonly value:P}
export interface PersistentChild<I,O> {readonly key:string;readonly pin:DefinitionPin;readonly input:DurableValueCodec<I>;readonly output:DurableValueCodec<O>}
export interface PersistentSlot<T> {readonly key:string;readonly slot:WorkflowSlot<T>;readonly codec:DurableValueCodec<T>}
export interface PersistentActor<I,O> {readonly key:string;readonly pin:DefinitionPin;readonly input:DurableValueCodec<I>;readonly output:DurableValueCodec<O>;
 readonly stages:readonly string[];readonly validateStage:(stage:string,input:I)=>DurableReply<void>;readonly runStage:(stage:string,input:I,root:NativeWorkflowContext)=>Promise<StandardWorkflowOutcome<O>>}
export interface PersistentRegion<I,O> {readonly key:string;readonly pin:DefinitionPin;readonly input:DurableValueCodec<I>;readonly output:DurableValueCodec<O>;readonly definition:WorkflowRegionDefinition<I,O>}

/** 受信定义的有限声明注册器。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DurableDeclarationRegistry {
 child<I,CM extends object,S,O,C extends string>(slot:PersistentChild<I,O>,definition:DurableWorkflowDefinition<I,CM,S,O,C>):void;
 actor<I,O>(actor:PersistentActor<I,O>):void;
 region<I,O>(region:PersistentRegion<I,O>):void;
 slot<T>(slot:PersistentSlot<T>):void;
 wait<P>(source:WaitSource<P>):void;
 memory<M extends object>(domain:MemoryDomain<M>):void;
 operation<I,D,O>(adapter:OperationAdapter<I,D,O>):void;
}
export interface DurableExecutionContext<M extends object> {readonly root:NativeWorkflowContext;
 readonly memory:WorkflowMemoryElement<M>;readonly run:RunView;
 child<I,O>(slot:PersistentChild<I,O>,instanceKey:string,input:I):Promise<StandardWorkflowOutcome<O>>;
 actor<I,O>(slot:PersistentActor<I,O>,instanceKey:string,stage:string,input:I):Promise<StandardWorkflowOutcome<O>>;
 region<I,O>(slot:PersistentRegion<I,O>,instanceKey:string,input:I):Promise<StandardWorkflowOutcome<O>>;
 acceptedWait<P>(source:WaitSource<P>):DurableReply<AcceptedWaitInput<P>|undefined>}
type StepHandler<M extends object,S,O,C extends string>=(context:DurableExecutionContext<M>,
 state:S)=>Promise<DurableStep<S,O,C>>;
/** 可信持久 Workflow 的类型化定义与声明合同。
 * @dhKind type
 * @dhCapability workflow
 */
export interface DurableWorkflowDefinition<I,M extends object,S,O,C extends string> {
 readonly pin:DefinitionPin;readonly input:DurableValueCodec<I>;readonly state:DurableValueCodec<S>;
 readonly output:DurableValueCodec<O>;readonly memory:MemoryFields<M>;
 readonly manifest:DurableRebindManifest;
 readonly limits:WorkflowLimits;readonly durableLimits?:Readonly<Partial<DurableStoreLimits>>;readonly control:()=>WorkflowControlOptions;
 readonly completion:WorkflowCompletionPolicy<O>;
 readonly initialize:(input:I)=>Readonly<{next:C;state:S}>;
 readonly continuations:Readonly<Record<C,StepHandler<M,S,O,C>>>;
 /** 显式的单操作恢复边界：专用 handler 仅读回该 Slot，验证后才完成或封存下一步。 */
 readonly operationRecovery?:Readonly<Partial<Record<C,Readonly<{slot:string;resume:C}>>>>;
}
/** 持久控制请求；恢复控制仅解除暂停，不自动执行 continuation。
 * @dhKind type
 * @dhCapability workflow
 */
export type ControlAction='pause'|'resume'|'cancel';
/** 由应用授权策略检查的作用域和操作。
 * @dhKind type
 * @dhCapability workflow
 */
export interface AccessRequest {readonly action:'create'|'read'|'memory-read'|'memory-write'|'advance'|'dispatch'|'control'|'restore'|'settle'|'configure-limits';readonly scope:MemoryScope;readonly runId?:string}
/** 实际 Host 进程的受信 incarnation 身份。
 * @dhKind type
 * @dhCapability workflow
 */
export interface OwnerIncarnation {readonly id:string;readonly hostId:string;readonly processId:number;readonly incarnationNonce:string}
export interface RestoreSubject {readonly storeId:string;readonly namespace:string;readonly generation:number;
 readonly sourcePolicyDigest:string;readonly destinationPolicyDigest:string;readonly pinDigest:string;readonly subjectDigest:string;readonly dependencyDigest:string;readonly attemptRevision:number;
 readonly target:Readonly<{kind:'run'|'artifact'|'operation'|'wait';id:string}|{kind:'memory';ref:MemoryRef}>}
export type CurrentnessEvidence =
 | Readonly<{kind:'current';sourceId:string;sourceRevision:string;subjectDigest:string}>
 | Readonly<{kind:'superseded'|'unprovable';reason:string}>;
/** 外部可信连续性校验所使用的精确存储身份。
 * @dhKind type
 * @dhCapability workflow
 */
export interface KnownStoreIdentity {readonly storeId:string;readonly namespace:string;
 readonly path:string;readonly generation:number;readonly manifestDigest:string;readonly policyRevision:number;readonly policyDigest:string}
/** 受信时钟读数及其来源。
 * @dhKind type
 * @dhCapability workflow
 */
export interface TrustedTime {readonly wallMs:number;readonly sourceId:string}
/** 应用当前授权、时钟、连续性及所有权的可信边界。
 * @dhKind type
 * @dhCapability workflow
 */
export interface TrustedHostPolicy {readonly currentOwner:()=>OwnerIncarnation;
 readonly confirmContinuity:(identity:KnownStoreIdentity)=>DurableReply<void>;
 readonly trustedNow:()=>DurableReply<TrustedTime>;
 readonly verifyCurrentness:(subject:RestoreSubject)=>Promise<DurableReply<CurrentnessEvidence>>;
 readonly authorize:(request:AccessRequest)=>DurableReply<void>;
 readonly confirmExclusiveMaintenance:(identity:KnownStoreIdentity)=>DurableReply<void>;
 readonly confirmFormerStopped:(previous:OwnerIncarnation)=>DurableReply<void>}

/** 可信 Host 提供的客户端存储启动选项。
 * @dhKind type
 * @dhCapability workflow
 */
export interface StoreOptions {readonly path:string;readonly namespace:string;readonly storeId:string;readonly policy:TrustedHostPolicy;
 readonly limits?:Readonly<Partial<DurableStoreLimits>>;readonly declarations:DurableRebindManifest}

/** 类型化外部资源引用，不是资源本身或可转授的权限。
 * @dhKind type
 * @dhCapability workflow
 */
export interface ArtifactReference {readonly id:string;readonly owner:MemoryScope;readonly runId:string;
 readonly occurrenceId:string;readonly resourceKind:string;readonly version:string;readonly digest?:string}
/** 跨 incarnation 保持同一逻辑操作身份与资源冲突键。
 * @dhKind type
 * @dhCapability workflow
 */
export interface OperationRef {readonly operationId:string;readonly providerId:string;readonly resourceNamespace:string;readonly inputDigest:string;readonly resourceKey:string;readonly operationSlot:string}
/** 仅由真实原始 Provider 权威证明得到的观察分类。
 * @dhKind type
 * @dhCapability workflow
 */
export type OperationObservation =
 | Readonly<{kind:'committed'|'authoritative-no-effect'|'definitively-never-committed';operationId:string;receiptRef:string}>
 | Readonly<{kind:'unknown';operationId:string;code:DurableErrorCode}>;
/** 受信 Adapter 使用的原始身份与类型化描述符。
 * @dhKind type
 * @dhCapability workflow
 */
export interface OperationReadback<D> {readonly original:OperationRef;readonly descriptor:D}
/** 可信注册的外部操作、原始读回和分类合同；不授予外部授权。
 * @dhKind type
 * @dhCapability workflow
 */
export interface OperationAdapter<I,D,O> {readonly providerId:string;readonly adapterId:string;readonly adapterPin:string;
 readonly resourceNamespace:(input:I)=>string;readonly input:DurableValueCodec<I>;readonly descriptor:DurableValueCodec<D>;readonly output:DurableValueCodec<O>;
 readonly makeReadback:(ref:OperationRef,input:I)=>D;
 readonly replay:'never'|'verified-not-committed-same-id';readonly resourceKey:(input:I)=>string;
 readonly dispatch:(ref:OperationRef,input:I,signal:AbortSignal)=>Promise<StandardWorkflowOutcome<O>>;
 readonly readback:(original:OperationReadback<D>,signal:AbortSignal)=>Promise<StandardWorkflowOutcome<O>>;
 readonly classify:(original:OperationReadback<D>,outcome:StandardWorkflowOutcome<O>)=>DurableReply<OperationObservation>}

type DurableConnectionMode = 'create-new' | 'open-known';
const connectionRequests=new WeakMap<SQLiteDatabaseOptions,DurableConnectionMode>();
interface DurableConnectionControl {readonly length:()=>number;readonly busy:(ms:number)=>void;readonly geometry:()=>Readonly<{pageSize:number;pageCount:number}>}
const connections=new WeakMap<SQLiteDatabaseElement,DurableConnectionControl>();

/** 内部一次性连接声明，包根不提供此入口，也不暴露事务控制替换机制。 */
export function durableConnectionOptions(mode:DurableConnectionMode,busyTimeoutMs:number):SQLiteDatabaseOptions {
  const options=Object.freeze({busyTimeoutMs});
  connectionRequests.set(options,mode);
  return options;
}
export function takeDurableConnectionMode(options:SQLiteDatabaseOptions):DurableConnectionMode|undefined {
  const mode=connectionRequests.get(options);
  connectionRequests.delete(options);
  return mode;
}
export function registerDurableConnection(db:SQLiteDatabaseElement,control:DurableConnectionControl):void {
  if (connections.has(db)) throw Error('DH_DURABLE_CONNECTION');
  connections.set(db,Object.freeze(control));
}
export function forgetDurableConnection(db:SQLiteDatabaseElement):void {connections.delete(db);}
export function durableSQLiteLength(db:SQLiteDatabaseElement):number {
  const control=connections.get(db);
  if (!control) throw Error('DH_DURABLE_CONNECTION');
  return control.length();
}
export function setDurableBusyTimeout(db:SQLiteDatabaseElement,ms:number):void {
  const control=connections.get(db);
  if (!control || !Number.isSafeInteger(ms) || ms<1 || ms>0x7fffffff) throw Error('DH_DURABLE_CONNECTION');
  control.busy(ms);
}

/** 只在 SDK 私有的活动短事务中读取实际页几何，不开放 PRAGMA 字符串。 */
export function durableSQLiteGeometry(db:SQLiteDatabaseElement):Readonly<{pageSize:number;pageCount:number}> {
  const control=connections.get(db);
  if (!control) throw Error('DH_DURABLE_CONNECTION');
  return control.geometry();
}
