import { DurableClientStore } from './durable-store.js';
import { accepted } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, DurableWorkflowDefinition, EffectiveStorePolicy, KnownStoreIdentity, RunPage, RunView, DurableResultView, StoreOptions, WorkflowMemoryAccess, MemoryDomain, MemoryCandidate, MemoryScope, MemoryRef, MemoryRecord, MemoryQuery, MemoryPage, MemoryMetadata, OperationObservation, PendingWaitView, WaitEvent, DueWaitPage, ControlAction } from './durable-contract.js';
import type { BoundDefinition } from './durable-codec.js';

type WorkflowFactory=<I,M extends object,S,O,C extends string>(
  store:DurableClientStore,bound:BoundDefinition<I,M,S,O,C>,
)=>DurableWorkflowElement<I,M,S,O,C>;
let issueWorkflow:WorkflowFactory;
const workflowSeal=Symbol('durable-workflow');
const storeSeal=Symbol('durable-client');

/** 受信定义绑定的持久 Workflow 入口。创建、推进、结果读取分别受当前授权及持久证明约束。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class DurableWorkflowElement<I,M extends object,S,O,C extends string> {
  readonly #store:DurableClientStore;
  readonly #bound:BoundDefinition<I,M,S,O,C>;
  private constructor(token:symbol,store:DurableClientStore,bound:BoundDefinition<I,M,S,O,C>) {
    if (token!==workflowSeal) throw Error('DH_DURABLE_WORKFLOW_UNADMITTED');
    this.#store=store;this.#bound=bound;
  }
  static {
    issueWorkflow=<I,M extends object,S,O,C extends string>(store:DurableClientStore,bound:BoundDefinition<I,M,S,O,C>)=>
      new DurableWorkflowElement<I,M,S,O,C>(workflowSeal,store,bound);
  }

  /** 接纳稳定请求，原子创建根状态和初始状态；基础阶段返回 CREATED 而不是业务完成。 */
  start(requestKey:string,input:I,limits?:Readonly<Partial<DurableStoreLimits>>):Promise<DurableReply<RunView>> {
    return Promise.resolve().then(()=>this.#store.createRun(this.#bound,requestKey,input,limits));
  }
  /** 推进当前已接纳根或安全封存的根检查点；不自动重放未知执行。 */
  resume(runId:string,expectedRevision:number):Promise<DurableReply<RunView>> {
    return this.#store.resumeBound(this.#bound,runId,expectedRevision);
  }

  /** 确认精确已发布结果；重复确认不重新执行。 */
  acknowledgeResult(runId:string,resultRevision:number):DurableReply<RunView> {return this.#store.acknowledgeBoundResult(this.#bound,runId,resultRevision);}

  /** 只读取当前授权、经真实完成验证和原子发布的类型化结果。 */
  readResult(runId:string):DurableReply<DurableResultView<O>> {
    return this.#store.readBoundResult(this.#bound,runId);
  }

  /** 当前授权下的单个等待视图；不触发执行。 */
  pendingWait(runId:string,waitId:string):DurableReply<PendingWaitView> {return this.#store.pendingWaitBound(this.#bound,runId,waitId);}
  /** 有界键集分页：pending 或已消费未并入的等待，供 Host 发现 prompt 与发布状态。 */
  listPendingWaits(runId:string,limit:number,cursor?:string):DurableReply<Readonly<{records:readonly PendingWaitView[];complete:boolean;nextCursor?:string}>> {
    return this.#store.listPendingWaitsBound(this.#bound,runId,limit,cursor);
  }
  /** 确认已按精确发布修订对外发布；重复确认幂等。 */
  acknowledgeWaitPublication(runId:string,waitId:string,expectedRevision:number):DurableReply<void> {
    return this.#store.acknowledgeWaitPublicationBound(this.#bound,runId,waitId,expectedRevision);
  }
  /** 显式消费等待：登记来源在事务外验证发送者，事务内复核后原子写入事件；之后由 resume 继续。 */
  resolveWait(runId:string,event:WaitEvent):Promise<DurableReply<RunView>> {return this.#store.resolveWaitBound(this.#bound,runId,event);}

}

const memorySeal=Symbol('durable-memory');
type MemoryFactory=<M extends object>(store:DurableClientStore,domain:MemoryDomain<M>)=>WorkflowMemoryElement<M>;
let issueMemory:MemoryFactory;
let issueLiveMemory:<M extends object>(access:WorkflowMemoryAccess<M>)=>WorkflowMemoryElement<M>;

/** 内部作用域 Memory 句柄由真实存储访问器签发，非 SDK 根入口。 */
export function createLiveWorkflowMemory<M extends object>(access:WorkflowMemoryAccess<M>):WorkflowMemoryElement<M> {
  return issueLiveMemory(access);
}

/** 受信领域的类型化记忆管理入口；句柄不授予额外作用域权限。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class WorkflowMemoryElement<M extends object> implements WorkflowMemoryAccess<M> {
  readonly #access:WorkflowMemoryAccess<M>;
  private constructor(token:symbol,access:WorkflowMemoryAccess<M>) {
    if (token!==memorySeal) throw Error('DH_DURABLE_MEMORY_UNADMITTED');
    this.#access=Object.freeze(access);
  }
  static {
    issueLiveMemory=<M extends object>(access:WorkflowMemoryAccess<M>)=>new WorkflowMemoryElement(memorySeal,access);
    issueMemory=<M extends object>(store:DurableClientStore,domain:MemoryDomain<M>)=>new WorkflowMemoryElement<M>(memorySeal,{
      read:(key,ref)=>store.readSharedMemoryRecord(domain,key,ref),
      query:(key,request)=>store.querySharedMemory(domain,key,request),
      capture:(key,scope,candidate)=>store.captureSharedMemory(domain,key,scope,candidate),
      correct:(key,ref,candidate)=>store.correctSharedMemory(domain,key,ref,candidate),
      metadata:ref=>{const key=store.memoryFieldKey(domain,ref);return key.kind==='accepted'?store.metadataSharedMemory(domain,key.value,ref):key;},
      queryMetadata:(key,request)=>store.querySharedMemoryMetadata(domain,key,request),
      revoke:ref=>{const key=store.memoryFieldKey(domain,ref);return key.kind==='accepted'?store.revokeSharedMemory(domain,key.value,ref):key;},
      remove:ref=>{const key=store.memoryFieldKey(domain,ref);return key.kind==='accepted'?store.removeSharedMemory(domain,key.value,ref):key;},
      handoff:(ref,target)=>{const key=store.memoryFieldKey(domain,ref);return key.kind==='accepted'?store.handoffSharedMemory(domain,key.value,ref,target):key;},
    });
  }
  read<K extends keyof M & string>(key:K,ref:MemoryRef):DurableReply<MemoryRecord<M[K]>> {
    return this.#access.read(key,ref);
  }
  query<K extends keyof M & string>(key:K,request:MemoryQuery):DurableReply<MemoryPage<M[K]>> {
    return this.#access.query(key,request);
  }
  capture<K extends keyof M & string>(key:K,scope:MemoryScope,candidate:MemoryCandidate<M[K]>):DurableReply<MemoryRef> {
    return this.#access.capture(key,scope,candidate);
  }
  correct<K extends keyof M & string>(key:K,ref:MemoryRef,candidate:MemoryCandidate<M[K]>):DurableReply<MemoryRef> {
    return this.#access.correct(key,ref,candidate);
  }
  metadata(ref:MemoryRef):DurableReply<MemoryMetadata> {
    return this.#access.metadata(ref);
  }
  queryMetadata(key:keyof M & string,request:MemoryQuery):DurableReply<Readonly<{records:readonly MemoryMetadata[];examined:number;complete:boolean;nextCursor?:string}>> {
    return this.#access.queryMetadata(key,request);
  }
  revoke(ref:MemoryRef):DurableReply<void> {
    return this.#access.revoke(ref);
  }
  remove(ref:MemoryRef):DurableReply<void> {
    return this.#access.remove(ref);
  }
  handoff(ref:MemoryRef,target:MemoryScope):DurableReply<MemoryRef> {
    return this.#access.handoff(ref,target);
  }
}

/** 本地客户端 Memory/Workflow 状态的受信存储入口，不是外部业务数据库。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class ClientWorkflowStoreElement {
  readonly #store:DurableClientStore;
  private constructor(token:symbol,store:DurableClientStore) {
    if (token!==storeSeal) throw Error('DH_DURABLE_STORE_UNADMITTED');
    this.#store=store;
  }

  static open(options:StoreOptions,mode:'create-new'|'open-known'):DurableReply<ClientWorkflowStoreElement> {
    const opened=DurableClientStore.open(options,mode);
    return opened.kind==='accepted'?accepted(new ClientWorkflowStoreElement(storeSeal,opened.value)):opened;
  }

  /** 宿主保存首次建立的实际存储身份，用于之后的 open-known；不会自行证明连续性。 */
  inspectIdentity():DurableReply<KnownStoreIdentity> {
    const current=this.#store.inspectLimits();
    return current.kind==='accepted'?accepted(this.#store.identity):current;
  }

  inspectLimits():DurableReply<EffectiveStorePolicy> {return this.#store.inspectLimits();}
  configureLimits(expectedRevision:number,limits:Readonly<Partial<DurableStoreLimits>>):DurableReply<EffectiveStorePolicy> {
    return this.#store.configureLimits(expectedRevision,limits);
  }
  bind<I,M extends object,S,O,C extends string>(
    definition:DurableWorkflowDefinition<I,M,S,O,C>,
  ):DurableReply<DurableWorkflowElement<I,M,S,O,C>> {
    const bound=this.#store.bind(definition);
    return bound.kind==='accepted'?accepted(issueWorkflow(this.#store,bound.value)):bound;
  }
  /** 只从已注册的真实领域声明签发管理句柄。 */
  memory<M extends object>(domain:MemoryDomain<M>):DurableReply<WorkflowMemoryElement<M>> {
    const admitted=this.#store.admitMemoryDomain(domain);
    return admitted.kind==='accepted'?accepted(issueMemory(this.#store,admitted.value)):admitted;
  }
  /** 仅观察已登记原始外部操作；不接纳执行。 */
  observeOperation(operationId:string):Promise<DurableReply<OperationObservation>> {return this.#store.observeOperation(operationId);}
  /** 对持久根执行授权控制 CAS；恢复控制不调用业务。 */
  control(runId:string,expectedControlRevision:number,action:ControlAction):DurableReply<RunView> {return this.#store.control(runId,expectedControlRevision,action);}
  inspect(runId:string):DurableReply<RunView> {return this.#store.inspect(runId);}
  list(limit:number,cursor?:string):DurableReply<RunPage> {return this.#store.list(limit,cursor);}
  /** 到期页只是观察而非回调或推进许可。 */
  listDue(limit:number,cursor?:string):DurableReply<DueWaitPage> {return this.#store.listDueBound(limit,cursor);}
  close():DurableReply<void> {return this.#store.close();}
}
