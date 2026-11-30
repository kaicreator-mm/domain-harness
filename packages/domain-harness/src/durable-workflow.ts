import { DurableClientStore } from './durable-store.js';
import { accepted } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, DurableWorkflowDefinition, EffectiveStorePolicy, RunPage, RunView, StoreOptions, WorkflowMemoryAccess, MemoryDomain, MemoryCandidate, MemoryScope, MemoryRef, MemoryRecord, MemoryQuery, MemoryPage, MemoryMetadata } from './durable-contract.js';
import type { BoundDefinition } from './durable-codec.js';

type WorkflowFactory=<I,M extends object,S,O,C extends string>(
  store:DurableClientStore,bound:BoundDefinition<I,M,S,O,C>,
)=>DurableWorkflowElement<I,M,S,O,C>;
let issueWorkflow:WorkflowFactory;
const workflowSeal=Symbol('durable-workflow');
const storeSeal=Symbol('durable-client');

/** 受信定义绑定的持久 Workflow 入口。基础阶段只接纳并创建 Run，不提前执行 continuation。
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
}

const memorySeal=Symbol('durable-memory');
type MemoryFactory=<M extends object>(store:DurableClientStore,domain:MemoryDomain<M>)=>WorkflowMemoryElement<M>;
let issueMemory:MemoryFactory;

/** 受信领域的类型化记忆管理入口；句柄不授予额外作用域权限。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class WorkflowMemoryElement<M extends object> implements WorkflowMemoryAccess<M> {
  readonly #store:DurableClientStore;
  readonly #domain:MemoryDomain<M>;
  private constructor(token:symbol,store:DurableClientStore,domain:MemoryDomain<M>) {
    if (token!==memorySeal) throw Error('DH_DURABLE_MEMORY_UNADMITTED');
    this.#store=store;this.#domain=domain;
  }
  static {
    issueMemory=<M extends object>(store:DurableClientStore,domain:MemoryDomain<M>)=>new WorkflowMemoryElement(memorySeal,store,domain);
  }
  read<K extends keyof M & string>(key:K,ref:MemoryRef):DurableReply<MemoryRecord<M[K]>> {
    return this.#store.readSharedMemoryRecord(this.#domain,key,ref);
  }
  query<K extends keyof M & string>(key:K,request:MemoryQuery):DurableReply<MemoryPage<M[K]>> {
    return this.#store.querySharedMemory(this.#domain,key,request);
  }
  capture<K extends keyof M & string>(key:K,scope:MemoryScope,candidate:MemoryCandidate<M[K]>):DurableReply<MemoryRef> {
    return this.#store.captureSharedMemory(this.#domain,key,scope,candidate);
  }
  correct<K extends keyof M & string>(key:K,ref:MemoryRef,candidate:MemoryCandidate<M[K]>):DurableReply<MemoryRef> {
    return this.#store.correctSharedMemory(this.#domain,key,ref,candidate);
  }
  metadata(ref:MemoryRef):DurableReply<MemoryMetadata> {
    const key=this.#store.memoryFieldKey(this.#domain,ref);
    return key.kind==='accepted'?this.#store.metadataSharedMemory(this.#domain,key.value,ref):key;
  }
  queryMetadata(key:keyof M & string,request:MemoryQuery):DurableReply<Readonly<{records:readonly MemoryMetadata[];examined:number;complete:boolean;nextCursor?:string}>> {
    return this.#store.querySharedMemoryMetadata(this.#domain,key,request);
  }
  revoke(ref:MemoryRef):DurableReply<void> {
    const key=this.#store.memoryFieldKey(this.#domain,ref);
    return key.kind==='accepted'?this.#store.revokeSharedMemory(this.#domain,key.value,ref):key;
  }
  remove(ref:MemoryRef):DurableReply<void> {
    const key=this.#store.memoryFieldKey(this.#domain,ref);
    return key.kind==='accepted'?this.#store.removeSharedMemory(this.#domain,key.value,ref):key;
  }
  handoff(ref:MemoryRef,target:MemoryScope):DurableReply<MemoryRef> {
    const key=this.#store.memoryFieldKey(this.#domain,ref);
    return key.kind==='accepted'?this.#store.handoffSharedMemory(this.#domain,key.value,ref,target):key;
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
  inspect(runId:string):DurableReply<RunView> {return this.#store.inspect(runId);}
  list(limit:number,cursor?:string):DurableReply<RunPage> {return this.#store.list(limit,cursor);}
  close():DurableReply<void> {return this.#store.close();}
}
