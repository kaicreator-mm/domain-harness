import { types } from 'node:util';
import { accepted, rejected, canonicalPolicy, policyDigest, resolveDurableLimits } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, EffectiveStorePolicy, RunView, DefinitionPin, TrustedHostPolicy, OwnerIncarnation, TrustedTime } from './durable-contract.js';
import { canonicalDurableJson, durableDigest, encodeDurableValue, decodeDurableValue } from './durable-codec.js';
import type { BoundDefinition } from './durable-codec.js';
import { encodeInitialCheckpoint } from './durable-checkpoint.js';
import { validManagedControl, validManagedCompletion, snapshotCompletionRequirements, managedRootCharge } from './workflow-managed-runtime.js';
import type { WorkflowControlLimits, WorkflowControlOptions } from './workflow-managed-contract.js';
import { WorkflowResourceLedger } from './workflow-resource-control.js';
import type { WorkflowLimits } from './native-workflow-composition.js';

export interface InitialRun {
  readonly inputDigest:string;
  readonly policyJson:string;
  readonly policyDigest:string;
  readonly policyRevision:number;
  readonly budgetJson:string;
  readonly deadline:number|null;
  readonly now:number;
  readonly continuation:string;
  readonly checkpoint:Uint8Array;
}
export interface RunRow {
  readonly run_id:string;
  readonly scope_id:string;
  readonly root_id:string;
  readonly parent_id:string|null;
  readonly def_key:string;
  readonly request_key:string;
  readonly input_digest:string;
  readonly revision:number;
  readonly control_revision:number;
  readonly epoch:number;
  readonly owner_incarnation:string|null;
  readonly phase:RunView['phase'];
  readonly stop_intent:'none'|'pause'|'cancel'|'timeout';
  readonly deadline_ms:number|null;
  readonly last_trusted_ms:number;
  readonly budget_json:string;
  readonly initial_policy_revision:number;
  readonly initial_policy_digest:string;
  readonly initial_policy_json:string;
  readonly delivery:RunView['delivery'];
}
const integer=(n:unknown,max=Number.MAX_SAFE_INTEGER):n is number=>typeof n==='number' && Number.isSafeInteger(n) && n>=0 && n<=max;
const id=(v:unknown,max:number):v is string=>typeof v==='string' && !!v.trim() && !v.includes('\0') && Buffer.byteLength(v)<=max;
const phases=new Set(['CREATED','RUNNING','WAITING','PAUSED','RECOVERING','UNKNOWN','SUCCEEDED','FAILED','REJECTED','CANCELLED','TIMED_OUT']);

function record(value:unknown):Readonly<Record<string,unknown>>|undefined {
  if (!value || typeof value!=='object' || types.isProxy(value)) return undefined;
  if (types.isPromise(value)) {
    void Promise.prototype.then.call(value,undefined,()=>undefined);
    return undefined;
  }
  const proto:unknown=Object.getPrototypeOf(value);
  if (proto!==Object.prototype && proto!==null) return undefined;
  const copy:Record<string,unknown>=Object.create(null) as Record<string,unknown>;
  for (const k of Reflect.ownKeys(value)) {
    if (typeof k!=='string') return undefined;
    const d=Object.getOwnPropertyDescriptor(value,k);
    if (!d || !('value' in d) || !d.enumerable) return undefined;
    copy[k]=d.value;
  }
  return Object.freeze(copy);
}

/** 初始持久账本使用现有 native 资源维度和表示范围，尚不发放执行票据。 */
function nativeProfile(native:WorkflowLimits,control:WorkflowControlLimits):DurableReply<Readonly<Record<string,unknown>>> {
  const n=record(native), c=record(control);
  if (!n || !c || Object.keys(n).length!==3) return rejected('INVALID_DEFINITION');
  const max=0x7fffffff;
  if (!integer(n.maxCalls,max)||!integer(n.maxSteps,max)||!integer(n.maxDepth,max)||
      !integer(c.maxWork,max)||!integer(c.maxActiveMs,max)||!integer(c.maxSettlementMs,max)||
      !integer(c.maxNoProgress,max)||!integer(c.maxEvents,65536)||!integer(c.maxActiveScopes,4096)||
      (c.maxWallMs!==undefined && !integer(c.maxWallMs,max))) return rejected('BOUND_EXCEEDED');
  const keys=['maxWork','maxActiveMs','maxWallMs','maxSettlementMs','maxNoProgress','maxEvents','maxActiveScopes','model'];
  if (Object.keys(c).some(k=>!keys.includes(k))) return rejected('INVALID_DEFINITION');
  const model=c.model===undefined?undefined:record(c.model);
  if (c.model!==undefined && (!model || Object.keys(model).length!==3 ||
      !integer(model.maxCalls,max)||!integer(model.maxRetries,max)||!integer(model.maxOutputTokens,max))) return rejected('BOUND_EXCEEDED');
  const profile={maxCalls:n.maxCalls,maxSteps:n.maxSteps,maxDepth:n.maxDepth,maxWork:c.maxWork,maxEvents:c.maxEvents,
    maxActiveScopes:c.maxActiveScopes,maxActiveMs:c.maxActiveMs,maxSettlementMs:c.maxSettlementMs,maxNoProgress:c.maxNoProgress,
    ...(c.maxWallMs===undefined?{}:{maxWallMs:c.maxWallMs}),
    ...(model===undefined?{}:{model:{maxCalls:model.maxCalls,maxRetries:model.maxRetries,maxOutputTokens:model.maxOutputTokens}})};
  return accepted(Object.freeze(profile));
}

export function currentTrustedTime(policy:TrustedHostPolicy,maxKeyBytes:number):DurableReply<TrustedTime> {
  try {
    const response=record(policy.trustedNow());
    if (response?.kind!=='accepted') return {kind:'unknown',code:'CLOCK_UNPROVEN'};
    const time=record(response.value);
    if (!time || !integer(time.wallMs)||!id(time.sourceId,maxKeyBytes)) return {kind:'unknown',code:'CLOCK_UNPROVEN'};
    return accepted(Object.freeze({wallMs:time.wallMs,sourceId:time.sourceId}));
  } catch {return {kind:'unknown',code:'CLOCK_UNPROVEN'};}
}

export function currentOwner(policy:TrustedHostPolicy,maxKeyBytes:number):DurableReply<OwnerIncarnation> {
  try {
    const owner=record(policy.currentOwner());
    if (!owner || Object.keys(owner).length!==4 || !id(owner.id,maxKeyBytes)||!id(owner.hostId,maxKeyBytes)||
        !id(owner.incarnationNonce,maxKeyBytes)||owner.processId!==process.pid) return {kind:'unknown',code:'OWNER_UNPROVEN'};
    return accepted(Object.freeze({id:owner.id,hostId:owner.hostId,processId:process.pid,incarnationNonce:owner.incarnationNonce}));
  } catch {return {kind:'unknown',code:'OWNER_UNPROVEN'};}
}

/** 原生控制与根准入描述的同一快照；检查不产生业务执行权限。 */
export function prepareNativeRoot<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,limits:DurableStoreLimits,
):DurableReply<Readonly<Record<string,unknown>>> {
  try {
    if (!bound.current()) return rejected('PIN_MISMATCH');
    const def=bound.definition;
    const control=record(def.control());
    if (!control || !record(control.limits) || !record(control.knowledge) ||
        (control.evidence!==undefined && !record(control.evidence)) ||
        !validManagedControl(control as unknown as WorkflowControlOptions)) return rejected('INVALID_DEFINITION');
    const managed=control as unknown as WorkflowControlOptions;
    if (!validManagedCompletion(def.completion,managed.knowledge.maxItems)||!snapshotCompletionRequirements(def.completion)) {
      return rejected('INVALID_DEFINITION');
    }
    const native=nativeProfile(def.limits,managed.limits);
    if (native.kind!=='accepted') return native;
    if (def.limits.maxDepth>limits.maxDepth) return rejected('BOUND_EXCEEDED');
    // 此局部账本仅用原生算法预检初始容量；不签发持久票据、不扣除真实持久余额。
    const charge=managedRootCharge(managed.knowledge.maxItems,managed.limits.maxEvents,def.completion.terminalReads,def.completion.observe!==undefined);
    const probe=new WorkflowResourceLedger(def.limits.maxCalls,def.limits.maxSteps,managed.limits);
    const check=probe.reserve({},charge);
    if (!check.ok) return rejected('BUDGET_EXHAUSTED');
    if (managed.limits.maxActiveMs===0 || managed.limits.maxWallMs===0 || managed.signal?.aborted) return rejected('CONTROL_STOPPED');
    const nativeDescriptor=Object.freeze({...native.value,rootCharge:charge,knowledgeMaxItems:managed.knowledge.maxItems});
    if (!bound.current()) return rejected('PIN_MISMATCH');
    return accepted(nativeDescriptor);
  } catch {return rejected('INVALID_DEFINITION');}
}

export interface RunIdentity {
  readonly inputDigest:string;
  readonly policyJson:string;
  readonly policyDigest:string;
  readonly policyRevision:number;
  readonly native:Readonly<Record<string,unknown>>;
  readonly limits:Readonly<DurableStoreLimits>;
  readonly inputJson:string;
}
export function prepareRunIdentity<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,input:I,overrides:Readonly<Partial<DurableStoreLimits>>|undefined,
  policy:EffectiveStorePolicy,
):DurableReply<RunIdentity> {
  try {
    if (!bound.current()) return rejected('PIN_MISMATCH');
    const def=bound.definition;
    const effective=resolveDurableLimits(overrides,bound.limits,'run');
    if (effective.kind!=='accepted') return effective;
    const inputJson=encodeDurableValue(def.input,input,effective.value,effective.value.maxRecordBytes);
    if (inputJson.kind!=='accepted') return inputJson;
    if (decodeDurableValue(def.input,inputJson.value,effective.value,effective.value.maxRecordBytes).kind!=='accepted') return rejected('CODEC_INVALID');
    const root=prepareNativeRoot(bound,effective.value);
    if (root.kind!=='accepted') return root;
    const nativeDescriptor=root.value;
    const nativeJson=canonicalDurableJson(nativeDescriptor,effective.value,effective.value.maxCheckpointBytes);
    if (nativeJson.kind!=='accepted') return nativeJson;
    const profile=canonicalPolicy(effective.value),digest=policyDigest(effective.value);
    const key=durableDigest(JSON.stringify(['dh-run-request-v1',bound.key,inputJson.value,policy.revision,digest,nativeJson.value]));
    if (!bound.current()) return rejected('PIN_MISMATCH');
    return accepted({inputDigest:key,policyJson:profile,policyDigest:digest,policyRevision:policy.revision,
      native:nativeDescriptor,limits:effective.value,inputJson:inputJson.value});
  } catch {return rejected('INVALID_DEFINITION');}
}

export function initializeRun<I,M extends object,S,O,C extends string>(
  bound:BoundDefinition<I,M,S,O,C>,identity:RunIdentity,time:TrustedTime,rootId:string,
):DurableReply<InitialRun> {
  try {
    const d=bound.definition,p=identity.limits;
    if (!id(rootId,p.maxKeyBytes)) return rejected('BOUND_EXCEEDED');
    const input=decodeDurableValue(d.input,identity.inputJson,p,p.maxRecordBytes);
    if (input.kind!=='accepted') return input;
    const initial=d.initialize(input.value);
    const v=record(initial);
    if (!v || !id(v.next,p.maxKeyBytes) || !Object.hasOwn(d.continuations,v.next)) return rejected('INVALID_DEFINITION');
    const checkpoint=encodeInitialCheckpoint(bound,rootId,identity.inputDigest,v.next as C,initial.state,p);
    if (checkpoint.kind!=='accepted') return checkpoint;
    const n=identity.native;
    const model=record(n.model);
    const deadline=n.maxWallMs===undefined?null:time.wallMs+Number(n.maxWallMs);
    if (deadline!==null && (!integer(deadline)||deadline<=time.wallMs)) return rejected('DEADLINE_EXPIRED');
    const budget=canonicalDurableJson({rootId,native:n,clockSource:time.sourceId,remaining:{
      calls:n.maxCalls,steps:n.maxSteps,work:n.maxWork,events:n.maxEvents,activeScopes:n.maxActiveScopes,
      activeMs:n.maxActiveMs,modelCalls:model?.maxCalls??0,modelRetries:model?.maxRetries??0},
      requestDigest:identity.inputDigest},p,p.maxCheckpointBytes);
    if (budget.kind!=='accepted') return budget;
    if (!bound.current()) return rejected('PIN_MISMATCH');
    return accepted({inputDigest:identity.inputDigest,policyJson:identity.policyJson,policyDigest:identity.policyDigest,
      policyRevision:identity.policyRevision,budgetJson:budget.value,deadline,now:time.wallMs,continuation:v.next,
      checkpoint:checkpoint.value});
  } catch {return rejected('INVALID_DEFINITION');}
}

export function runView(row:Pick<RunRow,'run_id'|'root_id'|'parent_id'|'revision'|'control_revision'|'epoch'|'phase'|'delivery'>&Partial<Pick<RunRow,'stop_intent'>>,pin:DefinitionPin):DurableReply<RunView> {
  if (!phases.has(row.phase)||!integer(row.revision)||!integer(row.control_revision)||!integer(row.epoch)||
      !['pending','acknowledged','unavailable'].includes(row.delivery) || !row.run_id || !row.root_id) return rejected('STORE_CORRUPT');
  return accepted(Object.freeze({id:row.run_id,rootId:row.root_id,...(row.parent_id===null?{}:{parentId:row.parent_id}),
    pin,phase:row.phase,revision:row.revision,controlRevision:row.control_revision,epoch:row.epoch,delivery:row.delivery,...(['RUNNING','RECOVERING'].includes(row.phase)&&row.stop_intent==='cancel'?{reason:'STOP_CANCEL_REQUESTED'}:['RUNNING','RECOVERING'].includes(row.phase)&&row.stop_intent==='timeout'?{reason:'STOP_TIMEOUT_REQUESTED'}:['RUNNING','RECOVERING'].includes(row.phase)&&row.stop_intent==='pause'?{reason:'STOP_PAUSE_REQUESTED'}:{})}));
}
