import { types } from 'node:util';
import { randomUUID } from 'node:crypto';
import type { DetachedRegionProof } from './workflow-slots.js';
import { resolveEvidence } from './standard-evidence.js';
import type { EvidenceObservation, EvidenceRequirement, EvidenceResolution } from './standard-evidence.js';
import type { StandardWorkflowOutcome } from './standard-workflow.js';
import type {
  WorkflowControlOptions, WorkflowCompletionPolicy, WorkflowContextView,
  WorkflowKnowledgeFrame, WorkflowObservation, ExecutionFlowRecord, ExecutionFlowSnapshot, WorkflowTerminalContext, WorkflowKnowledgePolicy, WorkflowNodeOptions,
} from './workflow-managed-contract.js';
import {
  EVENT_SCAN_WORK, frameScanWork, knowledgeScanWork, leaseScanWork, WorkflowClock, installAdmissionBoundary,
} from './workflow-resource-control.js';
import type { ResourceCharge, ResourceTicket, WorkflowResourceLedger, LocalWorkQuota, AdmissionBoundary } from './workflow-resource-control.js';

type Outcome<T> = StandardWorkflowOutcome<T>;
type Frame = WorkflowKnowledgeFrame;
type ScopeRecord = Extract<WorkflowObservation, { kind: 'scope' }>;
type Delivery = ScopeRecord['delivery'];
const ok = <T>(value: T): Outcome<T> => ({ status: 'COMPLETE', value });
export function managedFailure<T>(code: string): Outcome<T> {
  return { status: 'FAILED', reason: { code, message: 'Managed workflow did not complete' } };
}
const unknown = <T>(code: string): Outcome<T> => ({
  status: 'UNKNOWN', reason: { code, message: 'Managed workflow result not accepted' },
});
export const valid = (n: number, max = 2 ** 31 - 1) => Number.isSafeInteger(n) && n >= 0 && n <= max;
export const boundedText = (s: unknown): s is string => typeof s === 'string' && s.length > 0 && s.length <= 1024;
const array = (value: unknown): boolean => Array.isArray(value);
export const dense = (xs: readonly unknown[]) => {
  for (let i = 0; i < xs.length; i++) if (!Object.hasOwn(xs, i)) return false;
  return true;
};
function sync(value: unknown): boolean {
  if (!types.isPromise(value)) return true;
  void Promise.prototype.then.call(value, undefined, () => undefined);
  return false;
}
export function isManagedOutcome(value: unknown): value is Outcome<unknown> {
  return typeof value === 'object' && value !== null && 'status' in value
    && (value.status === 'COMPLETE' ? Object.hasOwn(value, 'value')
      : ['REJECT', 'ASK', 'WAIT', 'UNKNOWN', 'FAILED'].includes(String(value.status))
      && 'reason' in value && typeof value.reason === 'object' && value.reason !== null
      && 'code' in value.reason && typeof value.reason.code === 'string'
      && 'message' in value.reason && typeof value.reason.message === 'string');
}
/** 复制结果外壳；原生业务值仍由可信域负责不可变性，不递归复制。 */
export function snapshotOutcome<T>(value: Outcome<T>): Outcome<T> {
  if (!isManagedOutcome(value)) return managedFailure('WORKFLOW_INVALID_OUTCOME');
  if (value.status === 'COMPLETE') return Object.freeze({ status: 'COMPLETE', value: value.value });
  return Object.freeze({ status: value.status, reason: Object.freeze({ code: value.reason.code, message: value.reason.message }) });
}
export function redact(value: Outcome<unknown>): Outcome<void> {
  if (value.status === 'COMPLETE') return Object.freeze(ok(undefined));
  // 不将业务值、错误文本或凭据放入公开观察。
  return Object.freeze({ status: value.status, reason: Object.freeze({
    code: 'WORKFLOW_NON_SUCCESS', message: 'Workflow result not accepted',
  }) });
}

/** 接纳时固定的前序义务校验，随当前节点作用域向下继承。
 * work 是一次 frame capture 额外检查的有限上界，不再单独扣账。
 */
export interface PredecessorFence {
  readonly work: number;
  readonly check: (frame: WorkflowKnowledgeFrame) => boolean;
}

export interface ManagedScope {
  readonly id: string;
  readonly parentId?: string;
  readonly owner: object;
  readonly ticket: ResourceTicket;
  delivery: Delivery;
  diagnostic: boolean;
  readonly parent?: ManagedScope;
  readonly local?: LocalWorkQuota;
  readonly actor?: { remaining: number; frame?: ScopeFrames };
  readonly policy?: LocalFramePolicy;
  readonly predecessorFence?: PredecessorFence;
  bound?: ScopeFrames;
  resolved?: EvidenceResolution<string, unknown>;
  finalCurrent?: (frame: Frame) => boolean;
  feedbackCount?: number;
  unsafeReplay?: boolean;
  prepaidChildWork?: number;
}

export interface LocalFramePolicy {
  readonly knowledge: WorkflowKnowledgePolicy;
  readonly current: () => boolean;
  last?: Frame;
}
export interface ScopeFrames {
  readonly root: Frame;
  readonly locals: readonly Readonly<{ policy: LocalFramePolicy; frame: Frame }>[];
}


export function snapshotControl(control: WorkflowControlOptions): WorkflowControlOptions {
  const limits = control.limits;
  return Object.freeze({ ...control, limits: Object.freeze({ ...limits,
    ...(limits.model === undefined ? {} : { model: Object.freeze({ ...limits.model }) }),
  }), knowledge: Object.freeze({ ...control.knowledge }),
  ...(control.executionFlow === undefined ? {} : { executionFlow: Object.freeze({ ...control.executionFlow }) }),
  ...(control.evidence === undefined ? {} : { evidence: Object.freeze({ ...control.evidence }) }) });
}

/** Native 与持久定义共用此校验，不能建立无法由现有 ManagedRuntime 接纳的根。 */
export function validManagedControl(control: WorkflowControlOptions): boolean {
  const l = control.limits;
  return valid(l.maxNoProgress) && valid(control.knowledge.maxItems, 4096)
    && typeof control.current === 'function' && typeof control.knowledge.current === 'function'
    && typeof control.knowledge.equal === 'function'
    && (control.knowledge.rank === undefined || typeof control.knowledge.rank === 'function')
    && (control.executionFlow === undefined || (valid(control.executionFlow.maxRecords, l.maxEvents) && control.executionFlow.maxRecords > 0))
    && (control.observe === undefined || typeof control.observe === 'function')
    && (control.evidence === undefined || (typeof control.evidence.emit === 'function'
      && typeof control.evidence.required === 'boolean'));
}

/** 持久创建与 native 入口使用相同完成声明验证，不执行任何业务回调。 */
export function validManagedCompletion<T>(policy:WorkflowCompletionPolicy<T>|undefined,maxItems:number):policy is WorkflowCompletionPolicy<T> {
    return policy !== undefined && policy !== null && boundedText(policy.goal) && array(policy.requiredKnowledge)
      && policy.requiredKnowledge.length <= maxItems && valid(policy.terminalReads)
      && (policy.requiredKnowledge.length === 0 || typeof policy.observe === 'function')
      && (policy.observe === undefined || typeof policy.observe === 'function')
      && typeof policy.validate === 'function' && !types.isAsyncFunction(policy.validate);
}
export function snapshotCompletionRequirements(policy:{readonly requiredKnowledge:readonly EvidenceRequirement<string>[]}):readonly EvidenceRequirement<string>[]|undefined {
    const reqs = policy.requiredKnowledge;
    if (!dense(reqs)) return undefined;
    const keys = new Set<string>();
    const result: EvidenceRequirement<string>[] = [];
    for (const req of reqs) {
      if (!boundedText(req.key) || keys.has(req.key) || !array(req.accepts)
        || req.accepts.length < 1 || req.accepts.length > 4 || !dense(req.accepts)
        || new Set(req.accepts).size !== req.accepts.length
        || req.accepts.some(x => !['authority', 'user', 'derived', 'default'].includes(x))) return undefined;
      keys.add(req.key);
      result.push(Object.freeze({ key: req.key, accepts: Object.freeze([...req.accepts]) }));
    }
    return Object.freeze(result);
}

export interface FixedNodeChargeSpec {
  readonly nodeId:string;readonly maxItems:number;readonly knowledge:boolean;readonly cleanup:boolean;readonly context:boolean;
  readonly binding?:Readonly<{maxBindings:number;predecessorWork:number;proofWork:number;instanceId:string;attempt:number;planRevision:number}>;
}
/** 与普通固定节点使用相同公式；不包含动态绑定或额外终止读取。 */
export function fixedNodeCharge(spec:FixedNodeChargeSpec,parentFrame:number,progress:number):ResourceCharge {
  const N=4+Number(spec.knowledge)+Number(spec.cleanup)+Number(spec.context)+(spec.binding?2:0);
  const F=parentFrame+frameScanWork(spec.maxItems)+(spec.binding?.predecessorWork??0);
  return Object.freeze({calls:N,steps:N,work:N+4+4*EVENT_SCAN_WORK+16*F+knowledgeScanWork(spec.maxItems)+
    2*progress+(spec.binding?2*leaseScanWork(spec.binding.maxBindings)+15*spec.binding.proofWork:0)+(spec.context?4*4096+Math.ceil(65536/256):0),events:4,activeScopes:1,terminalReads:0});
}

/** 原生根作用域的确定性预付计划；持久准入和原生 reserveScope 共用，不发放票据。 */
export function managedRootCharge(maxItems:number,maxEvents:number,terminalReads:number,hasObserver:boolean):ResourceCharge {
  if (!valid(maxItems,4096)||!valid(maxEvents,65536)||!valid(terminalReads)) throw RangeError('Invalid root charge');
  const finalCalls=1+Number(hasObserver)+terminalReads;
  return Object.freeze({calls:finalCalls,steps:1+finalCalls,
    work:4+3*EVENT_SCAN_WORK+finalCalls+knowledgeScanWork(maxItems)+(8+terminalReads)*frameScanWork(maxItems)+Math.floor(maxEvents/4),
    events:3,activeScopes:1,terminalReads});
}

/** 原生非预付 Region 入口和持久预约共享同一个保守计费公式。 */
export function managedRegionEntryCharge(parentFrameCost:number,maxItems:number):ResourceCharge {
  if(!valid(parentFrameCost)||!valid(maxItems,4096)) throw RangeError('Invalid region entry charge');
  return Object.freeze({calls:0,steps:1,work:4+3*EVENT_SCAN_WORK+4*(parentFrameCost+frameScanWork(maxItems)),
    events:3,activeScopes:1,terminalReads:0});
}

/** 直接子作用域保守预付自身完成验证；根与局部使用同一公式。 */
export function managedChildEntryCharge(parentFrameCost:number,maxItems:number,maxEvents:number):ResourceCharge {
  if(!valid(maxEvents,65536)) throw RangeError('Invalid child charge');
  const entry=managedRegionEntryCharge(parentFrameCost,maxItems);
  return Object.freeze({...entry,calls:1,steps:2,work:(entry.work??0)+1+knowledgeScanWork(maxItems)+8*(parentFrameCost+frameScanWork(maxItems))+Math.floor(maxEvents/4)});
}

/** 原生 Region 操作的统一计费公式。 */
export interface RegionOperationChargeSpec {
  readonly units:number;readonly calls:number;readonly extraChecks:number;readonly events:number;
}
export function managedRegionOperationCharge(spec:RegionOperationChargeSpec,frameCost:number):ResourceCharge {
  if(!valid(spec.units)||spec.units<1||!valid(spec.calls)||spec.calls<1||!valid(spec.extraChecks,256)||
    !valid(spec.events,129)||!valid(frameCost)) throw RangeError('Invalid region operation charge');
  return Object.freeze({calls:spec.calls,steps:spec.calls,work:spec.units+(8+spec.extraChecks)*frameCost+spec.events*EVENT_SCAN_WORK,events:spec.events});
}

/** 原生 Actor 入口和持久阶段共用同一预付公式。 */
export function managedActorEntryCharge(parentFrame:number,projections:number):ResourceCharge {
  if(!valid(parentFrame)||!valid(projections,65536)||projections<1) throw RangeError('Invalid actor charge');
  return Object.freeze({calls:1,steps:2,work:4+3*EVENT_SCAN_WORK+4*parentFrame+1+projections*(1+EVENT_SCAN_WORK+parentFrame),
    events:3+projections,activeScopes:1,terminalReads:0});
}

/** 原生根标识由 SDK 分配；持久模式在创建事务前分配，重开时不得重新生成。 */
export function allocateNativeRootId():string {return randomUUID();}

/** 根账本、时钟和输出归属同一个 Session；内部机制不从 SDK 根导出。 */
export class ManagedRuntime {
  readonly runId:string;
  #reservationKind:"root"|"call"|"node"|"actor"|"region"|"region-op"|"region-node"|"child-entry"|"child-call"|undefined;
  #declaredOccurrence:string|undefined;
  #regionSpec:RegionOperationChargeSpec|undefined;
  readonly #durableRegions=new WeakSet<ManagedScope>();
  readonly #durableActors=new WeakSet<ManagedScope>();
  readonly #durableChildren=new WeakSet<ManagedScope>();
  #nodeSpec:FixedNodeChargeSpec|undefined;
  #durableScope:ManagedScope|undefined;
  readonly #durableRoot:boolean;
  readonly #finishDurableRoot:((result:Outcome<unknown>,current:()=>boolean)=>boolean)|undefined;
  readonly #finishDurableChild:((id:string,result:Outcome<unknown>,current:()=>boolean)=>boolean)|undefined;
  readonly clock: WorkflowClock;
  readonly #final: WorkflowObservation[] = [];
  #seq = 0;
  readonly #nodeFinal = new Map<string, Extract<WorkflowObservation, { kind: 'node' }>>();
  readonly #progress = new Map<string, Map<string, WorkflowContextView['progress'][number]>>();

  public sequence(): number { return ++this.#seq; }
  public observedSequence():number {return this.#seq;}

  /** 每个实际节点至少预留四个累计事件；独立于记录扫描额度预付进度复制。
   * 同一根可能并发接纳新节点，按根声明的最大事件数计算上界而非接纳时当前长度。
   */
  public get progressScanCost(): number { return Math.floor(this.control.limits.maxEvents / 4); }

  /** 仅供已预留的固定节点两次、根完成一次投影；每项已是冻结元数据。 */
  public progress(scopeId: string): WorkflowContextView['progress'] {
    const progress = this.#progress.get(scopeId);
    if (progress && progress.size > this.progressScanCost) throw new RangeError('WORKFLOW_PROGRESS_LIMIT');
    return Object.freeze([...(progress?.values() ?? [])]);
  }

  public noteNode(record: Extract<WorkflowObservation, { kind: 'node' }>, scope?: ManagedScope): void {
    const { instanceId, definitionId } = record.occurrence;
    const state = record.phase === 'enter' ? 'running' : record.acceptance === 'accepted' ? 'accepted'
      : record.effect === 'unknown' ? 'unknown' : record.acceptance === 'stale' ? 'stale' : 'rejected';
    const parent = record.parentScopeId ?? record.scopeId;
    let progress = this.#progress.get(parent);
    if (!progress) { progress = new Map(); this.#progress.set(parent, progress); }
    progress.set(instanceId, Object.freeze({ instanceId, definitionId, state }));
    if (record.phase === 'disposition') {
      this.captureFlow(record); this.#final.push(record); this.#nodeFinal.set(instanceId, record);
      // 子区域的所有实际后代（含域直接调用的受控节点）都参与保守重执行资格。
      if (record.entered && (record.effect !== 'none' || record.acceptance !== 'accepted')) {
        for (let s = scope; s !== undefined; s = s.parent) if (s.feedbackCount !== undefined) s.unsafeReplay = true;
      }
    }
  }
  /** 区域逻辑跳过不是执行尝试；仅记录已提交的本地裁定，不污染实际节点索引。 */
  public noteSkip(record: Extract<WorkflowObservation, { kind: 'node' }>): void {
    this.captureFlow(record); this.#final.push(record);
  }
  public nodeDisposition(instanceId: string) { return this.#nodeFinal.get(instanceId); }
  public localRemaining(scope: ManagedScope): number {
    return scope.local === undefined ? this.ledger.remaining().work : this.ledger.localRemaining(scope.local);
  }
  public get criticalFailed(): boolean { return this.#criticalFailed; }

  #activeLeaves = 0;
  #waitingLeaves = 0;

  /** 只接收已拥有操作的叶子状态变化；时钟需要是否存在，不新增额度维度。 */
  public activity(activeDelta: number, waitingDelta: number): void {
    this.#activeLeaves += activeDelta;
    this.#waitingLeaves += waitingDelta;
    this.clock.activity(Number(this.#activeLeaves > 0), Number(this.#waitingLeaves > 0));
  }

  #callback = false;
  #criticalFailed = false;
  #last: Frame | undefined;

  constructor(readonly control: WorkflowControlOptions, readonly ledger: WorkflowResourceLedger,
    durable?:Readonly<{runId:string;reserve:(kind:"root"|"call"|"node"|"actor"|"region"|"region-op"|"region-node"|"child-entry"|"child-call",charge:Parameters<AdmissionBoundary>[0],local:Parameters<AdmissionBoundary>[1],spec?:FixedNodeChargeSpec,occurrenceId?:string,regionSpec?:RegionOperationChargeSpec)=>ReturnType<AdmissionBoundary>;finishRoot?:(result:Outcome<unknown>,current:()=>boolean)=>boolean;finishChild?:(id:string,result:Outcome<unknown>,current:()=>boolean)=>boolean}>) {
    this.runId=durable?.runId??allocateNativeRootId();
    this.#durableRoot=durable!==undefined;
    this.#finishDurableRoot=durable?.finishRoot;
    this.#finishDurableChild=durable?.finishChild;
    if(durable) installAdmissionBoundary(ledger,(charge,local)=>this.#reservationKind?durable.reserve(this.#reservationKind,charge,local,this.#nodeSpec,this.#declaredOccurrence,this.#regionSpec):undefined);
    const l = control.limits;
    if (!validManagedControl(control)) throw new RangeError('Invalid managed workflow options');
    this.clock = new WorkflowClock(l.maxActiveMs, l.maxWallMs, l.maxSettlementMs, control.signal);
  }

  public get signal() { return this.clock.signal; }
  public get frameCost() { return frameScanWork(this.control.knowledge.maxItems); }
  public available(): boolean { return !this.#callback && !this.#criticalFailed && this.clock.check(); }
  #flow: ExecutionFlowRecord[] | undefined;
  #flowStarted = new Map<string,number>();
  private freezeFlow<T>(value:T):T {
    if(value!==null&&typeof value==='object'){
      for(const child of Object.values(value))this.freezeFlow(child);
      Object.freeze(value);
    }
    return value;
  }
  #flowSeen = new Set<number>();
  #flowDropped = false;
  #flowTerminal = false;
  public executionFlow(): ExecutionFlowSnapshot {
    return Object.freeze({ status: this.control.executionFlow === undefined ? 'disabled' : this.#flowTerminal && !this.#flowDropped ? 'complete' : 'incomplete',
      records: Object.freeze([...(this.#flow ?? [])].sort((a,b)=>a.seq-b.seq)) });
  }
  public captureFlow(record: WorkflowObservation, origin?: ExecutionFlowRecord['metadata']): void {
    const limit = this.control.executionFlow?.maxRecords;
    if (limit === undefined || this.#flowDropped || this.#flowSeen.has(record.seq)) return;
    if ((this.#flow?.length ?? 0) >= limit) { this.#flowDropped = true; return; }
    try {
    const {runId,scopeId,seq,factRevision,parentScopeId,planRevision}=record;
    const base={runId,scopeId,seq,factRevision,...(parentScopeId===undefined?{}:{parentScopeId}),...(planRevision===undefined?{}:{planRevision})};
    let phase: ExecutionFlowRecord['phase'];
    let metadata: ExecutionFlowRecord['metadata'];
    switch(record.kind){
      case 'scope': phase=record.phase; metadata={status:record.outcome?.status??null,outcomeCode:record.outcome&&record.outcome.status!=='COMPLETE'?record.outcome.reason.code:null,delivery:record.delivery,reason:record.reason??null,candidateSeq:record.candidateSeq??null}; break;
      case 'node': phase=record.phase; metadata={definitionId:record.occurrence.definitionId,instanceId:record.occurrence.instanceId,attempt:record.occurrence.attempt??null,entered:record.entered,acceptance:record.acceptance,effect:record.effect,post:record.post,status:record.outcome?.status??null,outcomeCode:record.outcome&&record.outcome.status!=='COMPLETE'?record.outcome.reason.code:null,reason:record.reason??null,candidateSeq:record.candidateSeq??null,receiptId:record.receiptId??null,sources:record.sources.map(s=>({key:s.key,id:s.id,scope:s.scope,revision:s.revision,status:s.status}))}; break;
      case 'region': phase=record.action==='edit'?'candidate':record.action; metadata={regionId:record.regionId,beforeRevision:record.beforeRevision,afterRevision:record.afterRevision,reason:record.reason,...(origin===undefined?{}:{origin})}; break;
      case 'model': phase=record.action; metadata='requestId' in record?{requestId:record.requestId,attempt:record.attempt,profileId:record.profileId,model:record.model,protocol:record.protocol,...(record.action==='result'?{result:record.detail}:{}),usage:{...record.usage},reason:record.reason??null}:{decisionId:record.decisionId,usage:{...record.usage},reason:record.reason??null}; break;
      case 'actor': phase='actual'; metadata={definitionId:record.definitionId}; break;
      case 'evidence': phase='failed'; metadata={required:record.required}; break;
    }
    if(record.kind==='model'&&'requestId'in record){
      const key=`model:${scopeId}:${record.requestId}:${record.attempt}`;
      if(record.action!=='result')this.#flowStarted.set(key,performance.now());
      else {
        const start=this.#flowStarted.get(key);
        if(start!==undefined){metadata={...(metadata as Record<string,ExecutionFlowRecord['metadata']>),elapsedMs:Math.max(0,performance.now()-start)};this.#flowStarted.delete(key);}
      }
    }
    if(record.kind==='scope'||record.kind==='node'){
      const key=record.kind==='scope'?`scope:${scopeId}`:`node:${scopeId}:${record.occurrence.instanceId}:${record.occurrence.attempt}`;
      if(record.phase==='open'||record.phase==='enter')this.#flowStarted.set(key,performance.now());
      if(record.phase==='closed'||record.phase==='disposition'){
        const start=this.#flowStarted.get(key);
        if(start!==undefined){metadata={...(metadata as Record<string,ExecutionFlowRecord['metadata']>),elapsedMs:Math.max(0,performance.now()-start)};this.#flowStarted.delete(key);}
      }
    }
    this.#flowSeen.add(seq);
    (this.#flow??=[]).push(Object.freeze({...base,kind:record.kind,phase,metadata:this.freezeFlow(metadata)}) as ExecutionFlowRecord);
    if(record.kind==='scope'&&record.phase==='closed'&&record.parentScopeId===undefined&&record.outcome!==undefined)this.#flowTerminal=true;
    } catch { this.#flowDropped=true; }
  }
  public hasFlowDecision(scope: ManagedScope, seq: number, factRevision: number): boolean {
    return this.#flow?.some(r=>r.kind==='decision'&&r.phase==='selected'&&r.seq===seq&&r.scopeId===scope.id&&r.factRevision===factRevision)??false;
  }
  public captureDecision(scope: ManagedScope, input: Readonly<{rule:string;version:string;applicability:string;selected:string;reason:string;domain?:string;package?:string;strategy?:string;verification?:'authority-readback'|'app-assertion'|'model-assessment'|'unknown';feedback?:string;domainVersion?:string;packageVersion?:string;strategyVersion?:string;workflowRef?:string;factsRef?:string;resultRef?:string;guardRef?:string;validityRef?:string;phase?:'selected'|'tool-proposed'|'tool-actual'|'verification'|'feedback';occurrenceRef?:string;requestRef?:string;decisionRef?:string;outcomeStatus?:string;planRevision?:number;hostCostRef?:string}>): Outcome<number | undefined> {
    const limit=this.control.executionFlow?.maxRecords;
    if(limit===undefined||this.#flowDropped)return ok(undefined);
    if((this.#flow?.length??0)>=limit){this.#flowDropped=true;return ok(undefined);}
    try {
      const {rule,version,applicability,selected,reason,domain,package:packageId,strategy,verification,feedback,domainVersion,packageVersion,strategyVersion,workflowRef,factsRef,resultRef,guardRef,validityRef,phase,occurrenceRef,requestRef,decisionRef,outcomeStatus,planRevision,hostCostRef}=input;
      if(![rule,version,applicability,selected,reason,...[domain,packageId,strategy,feedback,domainVersion,packageVersion,strategyVersion,workflowRef,factsRef,resultRef,guardRef,validityRef,occurrenceRef,requestRef,decisionRef,outcomeStatus,hostCostRef].filter(x=>x!==undefined)].every(x=>typeof x==='string'&&x.length>0&&x.length<=1024)){this.#flowDropped=true;return ok(undefined);}
      if(verification!==undefined&&!(['authority-readback','app-assertion','model-assessment','unknown'].includes(verification))){this.#flowDropped=true;return ok(undefined);}
      if(phase!==undefined&&!['selected','tool-proposed','tool-actual','verification','feedback'].includes(phase)){this.#flowDropped=true;return ok(undefined);}
      const factRevision=scope.bound?.locals.at(-1)?.frame.epoch??scope.policy?.last?.epoch??scope.bound?.root.epoch??this.#last?.epoch;
      if(factRevision===undefined||(planRevision!==undefined&&(!Number.isSafeInteger(planRevision)||planRevision<0))){this.#flowDropped=true;return ok(undefined);}
      const seq=this.sequence();
      const metadata={rule,version,applicability,selected,reason,...(domain===undefined?{}:{domain}),...(packageId===undefined?{}:{package:packageId}),...(strategy===undefined?{}:{strategy}),...(verification===undefined?{}:{verification}),...(feedback===undefined?{}:{feedback}),...Object.fromEntries(Object.entries({domainVersion,packageVersion,strategyVersion,workflowRef,factsRef,resultRef,guardRef,validityRef,occurrenceRef,requestRef,decisionRef,outcomeStatus,hostCostRef}).filter(([,v])=>v!==undefined))};
      (this.#flow??=[]).push(Object.freeze({runId:this.runId,scopeId:scope.id,...(scope.parentId===undefined?{}:{parentScopeId:scope.parentId}),seq,factRevision,...(planRevision===undefined?{}:{planRevision}),kind:'decision',phase:phase??'selected',metadata:this.freezeFlow(metadata)}));
      return ok(seq);
    }catch{this.#flowDropped=true;return ok(undefined);}
  }
  public captureRegionStructure(scope: ManagedScope, regionId: string, phase: 'initial' | 'committed', revision: number, factRevision: number, project: () => ExecutionFlowRecord['metadata']): void {
    const limit = this.control.executionFlow?.maxRecords;
    if (limit === undefined || this.#flowDropped) return;
    if ((this.#flow?.length ?? 0) >= limit) { this.#flowDropped = true; return; }
    try {
      const metadata = {regionId, structure: project()};
      (this.#flow??=[]).push(Object.freeze({runId:this.runId,scopeId:scope.id,...(scope.parentId===undefined?{}:{parentScopeId:scope.parentId}),seq:this.sequence(),factRevision,planRevision:revision,kind:'region',phase,metadata:this.freezeFlow(metadata)}));
    } catch { this.#flowDropped = true; }
  }
  public dispositions(): readonly WorkflowObservation[] { return Object.freeze([...this.#final]); }

  public guarded<T>(callback: () => T): T;
  public guarded<T, R>(callback: () => T, project: (value: T) => R): R;
  public guarded<T, R>(callback: () => T, project?: (value: T) => R): T | R {
    if (this.#callback || types.isAsyncFunction(callback)) throw new Error('WORKFLOW_REENTRANT');
    this.#callback = true;
    try {
      const value = callback();
      // 在读取投影字段或转换 JSON 前观察意外 Promise，仍保持重入围栏。
      if (!sync(value)) throw new Error('WORKFLOW_ASYNC_POLICY');
      return project === undefined ? value : project(value);
    } finally { this.#callback = false; }
  }

  /** 只在已预留的 frame ticket 内读取可信策略，不序列化领域值。 */
  private capture(knowledge: WorkflowKnowledgePolicy, current: () => boolean, last?: Frame): Frame | undefined {
    if (!this.available()) return undefined;
    try {
      if (types.isAsyncFunction(current) || types.isAsyncFunction(knowledge.current)) return undefined;
      if (this.guarded(current) !== true) return undefined;
      const actual = this.guarded(knowledge.current);
      const context = actual.context;
      if (!valid(actual.epoch, Number.MAX_SAFE_INTEGER) || !boundedText(context.scope)
        || context.revisions.size > knowledge.maxItems
        || (context.asOf !== undefined && !Number.isFinite(context.asOf))) return undefined;
      const revisions = new Map<string, string>();
      let visited = 0;
      for (const [key, revision] of context.revisions) {
        if (++visited > knowledge.maxItems || revisions.has(key) || !boundedText(key) || !boundedText(revision)) return undefined;
        revisions.set(key, revision);
      }
      if (revisions.size !== context.revisions.size) return undefined;
      const frame: Frame = { epoch: actual.epoch, context: { scope: context.scope, revisions,
        ...(context.asOf === undefined ? {} : { asOf: context.asOf }),
      } };
      if (last && (frame.epoch < last.epoch || frame.context.scope !== last.context.scope
        || (frame.epoch === last.epoch && !this.same(last, frame)))) return undefined;
      return this.available() ? frame : undefined;
    } catch { return undefined; }
  }

  public frame(): Frame | undefined {
    const frame = this.capture(this.control.knowledge, this.control.current, this.#last);
    if (frame !== undefined) this.#last = frame;
    return frame;
  }

  private policies(scope?: ManagedScope): LocalFramePolicy[] {
    const result: LocalFramePolicy[] = [];
    for (let s = scope; s !== undefined; s = s.parent) if (s.policy !== undefined) result.push(s.policy);
    return result.reverse();
  }

  public frameChainCost(scope?: ManagedScope): number {
    let cost=this.frameCost;
    for(let owner=scope;owner!==undefined;owner=owner.parent){
      if(owner.policy)cost+=frameScanWork(owner.policy.knowledge.maxItems);
      cost+=owner.predecessorFence?.work??0;
    }
    return cost;
  }

  public frames(scope: ManagedScope): ScopeFrames | undefined {
    const root = this.frame();
    if (!root) return undefined;
    const locals: { policy: LocalFramePolicy; frame: Frame }[] = [];
    for (const policy of this.policies(scope)) {
      const frame = this.capture(policy.knowledge, policy.current, policy.last);
      if (!frame) return undefined;
      policy.last = frame;
      locals.push({ policy, frame });
    }
    const captured = { root, locals };
    // 祖先绑定在接纳时已验证其更早祖先；逐层检查自身绑定与最深的根绑定，避免重复扫描所有前缀。
    let rootChecked = false;
    let index = locals.length - 1;
    for (let owner: ManagedScope | undefined = scope; owner !== undefined; owner = owner.parent) {
      const bound = owner.bound;
      if (bound && !rootChecked) {
        if (!this.same(bound.root, root)) return undefined;
        rootChecked = true;
      }
      if (owner.policy === undefined) continue;
      const current = locals[index--];
      if (!current || current.policy !== owner.policy) return undefined;
      if (owner.predecessorFence && !owner.predecessorFence.check(current.frame)) return undefined;
      if (!bound) continue;
      const own = bound.locals.at(-1);
      if (!own || own.policy !== current.policy || !this.same(own.frame, current.frame)
        || !this.evidenceCurrent(current.frame, owner.resolved)) return undefined;
    }
    return captured;
  }

  public checkFrames(scope: ManagedScope, captured: ScopeFrames,
    resolution?: EvidenceResolution<string, unknown>,
    validate?: (frame: Frame) => boolean): boolean {
    const now = this.frames(scope);
    if (!now || !this.same(captured.root, now.root) || now.locals.length !== captured.locals.length) return false;
    if (!captured.locals.every((x, i) => x.policy === now.locals[i]?.policy && this.same(x.frame, now.locals[i].frame))) return false;
    const frame = now.locals.at(-1)?.frame ?? now.root;
    return this.evidenceCurrent(frame, resolution) && (validate?.(frame) ?? true);
  }

  /** 已知私有子域证明的有限扫描计划，不调用可信策略。 */
  public detachedPlan(proofs: readonly DetachedRegionProof[]): Readonly<{ work: number; check: () => boolean }> | undefined {
    if (!this.available() || proofs.length > 256) return undefined;
    if (proofs.length === 0) return Object.freeze({ work: 0, check: () => true });
    const seen = new Set<DetachedRegionProof>(), pending = [...proofs];
    let work = 1, links = 0;
    for (let i = 0; i < pending.length; i++) {
      const p = pending[i]!;
      if (seen.has(p)) continue;
      if (seen.size >= 256 || p.children.length > 256 || !valid(p.knowledge.maxItems, 4096)
        || (links += p.sources.length + p.children.length) > 16384) return undefined;
      seen.add(p);
      work += frameScanWork(p.knowledge.maxItems) + 4 * (p.sources.length + p.children.length);
      for (const child of p.children) if (!seen.has(child)) pending.push(child);
    }
    return Object.freeze({ work, check: () => {
      for (const p of seen) {
        const now = this.capture(p.knowledge, p.current, p.frame);
        if (!now || !this.same(p.frame, now)) return false;
        for (const source of p.sources) {
          const t = source.validity, asOf = now.context.asOf;
          if (source.scope !== now.context.scope || now.context.revisions.get(source.id) !== source.revision
            || (t && (asOf === undefined || asOf < t.from || asOf >= t.until))) return false;
        }
      }
      return this.available();
    } });
  }

  /** 区域普通阶段按已有 work 额度校验；节点已知输入证明在整次接纳中预留。 */
  public checkDetached(scope: ManagedScope, proofs: readonly DetachedRegionProof[]): boolean {
    const plan = this.detachedPlan(proofs);
    if (!plan) return false;
    if (plan.work === 0) return true;
    const admission = this.ledger.reserve(scope.owner, { calls: 0, steps: 0, work: plan.work }, scope.local);
    if (!admission.ok) return false;
    try { return plan.check(); }
    finally { admission.ticket.close(scope.owner); }
  }

  private same(a: Frame, b: Frame): boolean {
    return a.epoch === b.epoch && a.context.scope === b.context.scope
      && a.context.revisions.size === b.context.revisions.size
      && [...a.context.revisions].every(([k, v]) => b.context.revisions.get(k) === v)
      && (a.context.asOf === undefined || (b.context.asOf !== undefined && b.context.asOf >= a.context.asOf));
  }

  public check(frame: Frame, resolution?: EvidenceResolution<string, unknown>): boolean {
    const now = this.frame();
    if (!now || !this.same(frame, now)) return false;
    return this.evidenceCurrent(now, resolution);
  }

  private evidenceCurrent(now: Frame, resolution?: EvidenceResolution<string, unknown>): boolean {
    if (resolution?.complete) {
      for (const item of resolution.items) for (const observation of item.evidence) {
        const validity = observation.source.validity, asOf = now.context.asOf;
        if (validity && (asOf === undefined || asOf < validity.from || asOf >= validity.until)) return false;
      }
    }
    return true;
  }

  public reserveScope(parentId?: string, completion?: WorkflowCompletionPolicy<unknown>, parent?: ManagedScope, maxLocalWork?: number, actorProjections?: number, region?: WorkflowNodeOptions, prepaid = false, occurrenceId?:string,declaredChild=false):
    { scope: ManagedScope } | { code: string } {
    if (!this.available()||this.#reservationKind!==undefined) return { code: 'WORKFLOW_STOPPED' };
    if(declaredChild&&(!occurrenceId||!region||!this.#durableRoot||maxLocalWork===undefined)) return {code:'WORKFLOW_DURABLE_ADMISSION'};
    if(occurrenceId!==undefined&&(!this.#durableRoot||(!parent||parent!==this.#durableScope&&!(declaredChild&&this.#durableChildren.has(parent)))||completion||prepaid||(region?actorProjections!==undefined||maxLocalWork===undefined:actorProjections!==1||maxLocalWork!==undefined))) return {code:"WORKFLOW_DURABLE_ADMISSION"};
    if (actorProjections !== undefined && (!valid(actorProjections, 65536) || actorProjections < 1
      || completion !== undefined || parent === undefined)) return { code: 'WORKFLOW_INVALID_LIMIT' };
    if (region && (completion || !parent || !valid(region.knowledge.maxItems, 4096)
      || typeof region.current !== 'function' || typeof region.knowledge.current !== 'function'
      || typeof region.knowledge.equal !== 'function')) return { code: 'WORKFLOW_INVALID_LIMIT' };
    const P = actorProjections ?? 0;
    const actorCalls = Number(actorProjections !== undefined);
    const owner = {};
    const reads = completion?.terminalReads ?? 0;
    const finalCalls = completion === undefined ? 0 : 1 + Number(completion.observe !== undefined) + reads;
    const charge: ResourceCharge = !parent && parentId===undefined && completion!==undefined && actorProjections===undefined && !region
      ? managedRootCharge(this.control.knowledge.maxItems,this.control.limits.maxEvents,reads,completion.observe!==undefined)
      : declaredChild&&region?managedChildEntryCharge(this.frameChainCost(parent),region.knowledge.maxItems,this.control.limits.maxEvents)
      : region && actorProjections===undefined
      ? managedRegionEntryCharge(this.frameChainCost(parent),region.knowledge.maxItems)
      : actorProjections!==undefined?managedActorEntryCharge(this.frameChainCost(parent),actorProjections)
      : { calls: finalCalls + actorCalls, steps: 1 + finalCalls + actorCalls,
      work: 4 + 3 * EVENT_SCAN_WORK + finalCalls + (completion === undefined
        ? 4 * (this.frameChainCost(parent) + (region ? frameScanWork(region.knowledge.maxItems) : 0)) : knowledgeScanWork(this.control.knowledge.maxItems) + (8 + reads) * this.frameCost + this.progressScanCost)
        + actorCalls + P * (1 + EVENT_SCAN_WORK + this.frameChainCost(parent)),
      events: 3 + P, activeScopes: 1, terminalReads: reads };
    if (maxLocalWork !== undefined && !valid(maxLocalWork)) return { code: 'WORKFLOW_INVALID_LIMIT' };
    // 局部额度包含作用域自身准入、所有后代及终止预留；不从根转移或复制实际余额。
    let local: LocalWorkQuota | undefined, ticket: ResourceTicket;
    if (prepaid) {
      if (!parent || !region || parent.prepaidChildWork === undefined || completion || actorProjections !== undefined
        || maxLocalWork === undefined || charge.work === undefined || charge.work > parent.prepaidChildWork) return { code: 'WORKFLOW_CHILD_ADMISSION' };
      if (maxLocalWork < charge.work) return { code: 'WORKFLOW_LOCAL_WORK_BUDGET' };
      local = this.ledger.prepaidLocal(maxLocalWork, charge.work, parent.local);
      const split = parent.ticket.splitChild(parent.owner, owner);
      if (!split) return { code: 'WORKFLOW_CHILD_ADMISSION' };
      delete parent.prepaidChildWork;
      ticket = split;
    } else {
      local = maxLocalWork === undefined ? parent?.local : this.ledger.local(maxLocalWork, parent?.local);
      const root=!parent&&parentId===undefined&&completion!==undefined&&actorProjections===undefined&&!region;
      this.#reservationKind=root?"root":occurrenceId!==undefined?(declaredChild?"child-entry":region?"region":"actor"):undefined;
      this.#declaredOccurrence=occurrenceId;
      let admission:ReturnType<WorkflowResourceLedger['reserve']>;
      try {admission=this.ledger.reserve(owner,charge,local);}
      finally {this.#reservationKind=undefined;this.#declaredOccurrence=undefined;}
      if (!admission.ok) return { code: admission.code };
      ticket = admission.ticket;
    }
    const scope:ManagedScope={ id: occurrenceId??(this.#durableRoot&&!parent&&parentId===undefined?this.runId:randomUUID()), ...(parentId === undefined ? {} : { parentId }),
      owner, ticket, delivery: 'not-required', diagnostic: false, ...(parent === undefined ? {} : { parent }), ...(local === undefined ? {} : { local }),
      ...(actorProjections === undefined ? {} : { actor: { remaining: P } }),
      ...(region ? { policy: { knowledge: Object.freeze({ ...region.knowledge }), current: region.current }, ...(declaredChild?{}:{feedbackCount: 0}) } : {}) };
    if(this.#durableRoot&&!parent&&parentId===undefined) this.#durableScope=scope;
    if(this.#durableRoot&&occurrenceId!==undefined){if(declaredChild)this.#durableChildren.add(scope);else if(region)this.#durableRegions.add(scope);else this.#durableActors.add(scope);}
    return {scope};
  }

  /** 固定纯只读节点使用原生预付票据；动态或嵌套节点暂不接纳。 */
  public reserveFixedNode(parent:ManagedScope,owner:object,charge:ResourceCharge,spec:FixedNodeChargeSpec|undefined):ReturnType<WorkflowResourceLedger['reserve']> {
    if(!this.#durableRoot) return this.ledger.reserve(owner,charge,parent.local);
    if(!this.available()||this.#reservationKind!==undefined||!spec||parent!==this.#durableScope&&!(this.#durableRegions.has(parent)&&spec.binding)) return {ok:false,code:'WORKFLOW_DURABLE_ADMISSION'};
    this.#reservationKind=spec.binding?'region-node':'node';this.#nodeSpec=spec;
    if(spec.binding)this.#declaredOccurrence=parent.id;
    try {return this.ledger.reserve(owner,charge,parent.local);}
    finally {this.#reservationKind=undefined;this.#nodeSpec=undefined;this.#declaredOccurrence=undefined;}
  }

  /** 持久 Region 只接纳实际原生阶段的资源申请，不接纳任意调用。 */
  public reserveRegionOperation(scope:ManagedScope,spec:RegionOperationChargeSpec):ReturnType<WorkflowResourceLedger['reserve']> {
    let charge:ResourceCharge;
    try {charge=managedRegionOperationCharge(spec,this.frameChainCost(scope));}
    catch {return {ok:false,code:'WORKFLOW_INVALID_LIMIT'};}
    if(!this.#durableRoot) return this.ledger.reserve(scope.owner,charge,scope.local);
    if(!this.available()||this.#reservationKind!==undefined||!this.#durableRegions.has(scope)||!scope.local) return {ok:false,code:'WORKFLOW_DURABLE_ADMISSION'};
    this.#reservationKind='region-op';this.#declaredOccurrence=scope.id;this.#regionSpec=spec;
    try{return this.ledger.reserve(scope.owner,charge,scope.local);}
    finally{this.#reservationKind=undefined;this.#declaredOccurrence=undefined;this.#regionSpec=undefined;}
  }

  /** 只为受控记忆请求复用持久根的普通调用记录；临时 Workflow 保留原模型预算。 */
  public reserveModel(scope:ManagedScope,charge:ResourceCharge,memoryBound:boolean):ReturnType<WorkflowResourceLedger['reserve']> {
    if(!this.#durableRoot)return this.ledger.reserve(scope.owner,charge,scope.local);
    if(!memoryBound||scope!==this.#durableScope||!this.available()||this.#reservationKind!==undefined)return {ok:false,code:'WORKFLOW_DURABLE_ADMISSION'};
    this.#reservationKind='call';
    try{return this.ledger.reserve(scope.owner,charge,scope.local);}
    finally{this.#reservationKind=undefined;}
  }

  public reserveCall(scope: ManagedScope, calls: number, units: number):
    { frame: ScopeFrames } | { code: string } {
    if (!this.available()) return { code: 'WORKFLOW_STOPPED' };
    if(this.#reservationKind!==undefined) return {code:'WORKFLOW_STOPPED'};
    const child=this.#durableChildren.has(scope);
    this.#reservationKind=this.#durableScope===scope?'call':child?'child-call':undefined;
    if(child)this.#declaredOccurrence=scope.id;
    let admission:ReturnType<WorkflowResourceLedger['reserve']>;
    try {admission=this.ledger.reserve(scope.owner,{calls,steps:calls,work:units+4*calls*this.frameChainCost(scope)},scope.local);}
    finally {this.#reservationKind=undefined;this.#declaredOccurrence=undefined;}
    if (!admission.ok) return { code: admission.code };
    if(!admission.ticket.close(scope.owner)) return {code:'WORKFLOW_DURABLE_ADMISSION'};
    if(!this.available()) return {code:'WORKFLOW_STOPPED'};
    const frame = this.frames(scope);
    return frame === undefined ? { code: 'WORKFLOW_CURRENTNESS' } : { frame };
  }

  /** 用户响应实际进入分析前预留检查点；真实响应由 Interaction 保存，
   * 区域的反馈/重规划观察由实际 Region 产生，不虚构 region 标识。
   */
  public feedbackCheckpoint(scope: ManagedScope): Outcome<void> {
    if (!this.available()) return managedFailure('WORKFLOW_STOPPED');
    const charge = this.ledger.reserve(scope.owner, { calls: 1, steps: 1,
      work: 1 + 4 * this.frameChainCost(scope), events: 1 }, scope.local);
    if (!charge.ok) return managedFailure(charge.code);
    try {
      const frame = this.frames(scope);
      if (!frame || !this.checkFrames(scope, frame)) return unknown('WORKFLOW_CURRENTNESS');
      if (!charge.ticket.event(scope.owner)) return managedFailure('WORKFLOW_EVENT_BUDGET');
      for (let owner: ManagedScope | undefined = scope; owner !== undefined; owner = owner.parent) {
        if (owner.feedbackCount !== undefined) {
          if (!Number.isSafeInteger(owner.feedbackCount + 1)) return managedFailure('WORKFLOW_FEEDBACK_LIMIT');
          owner.feedbackCount++; break;
        }
      }
      return ok(undefined);
    } finally { charge.ticket.close(scope.owner); }
  }

  public modelDecision(scope: ManagedScope, reason: string, action: 'not-needed' | 'unavailable'): Outcome<void> {
    if (!this.available() || !boundedText(reason) || Buffer.byteLength(reason) > 1024
      || (action !== 'not-needed' && action !== 'unavailable')) return managedFailure('WORKFLOW_MODEL_DECISION_INVALID');
    // 复用现有作用域当前性检查，交付前后各一次；不足时不运行策略或观察回调。
    const charge = this.ledger.reserve(scope.owner, { calls: 0, steps: 1,
      work: 1 + EVENT_SCAN_WORK + 2 * this.frameChainCost(scope), events: 1 }, scope.local);
    if (!charge.ok) return managedFailure(charge.code);
    try {
      const frame = this.frames(scope);
      if (!frame) return unknown('WORKFLOW_CURRENTNESS');
      if (!charge.ticket.event(scope.owner)) return managedFailure('WORKFLOW_EVENT_BUDGET');
      const record = Object.freeze({ kind: 'model' as const, action, decisionId: randomUUID(), reason,
        usage: Object.freeze({ input: null, output: null, total: null, kind: 'unavailable' as const }), detail: null,
        runId: this.runId, scopeId: scope.id, ...(scope.parentId === undefined ? {} : { parentScopeId: scope.parentId }),
        seq: this.sequence(), factRevision: frame.locals.at(-1)?.frame.epoch ?? frame.root.epoch, stage: 'model-decision' });
      if (!this.deliver(scope, record)) return managedFailure('WORKFLOW_EVIDENCE_FAILED');
      return this.checkFrames(scope, frame) ? ok(undefined) : unknown('WORKFLOW_CURRENTNESS');
    } finally { charge.ticket.close(scope.owner); }
  }

  private record(scope: ManagedScope, phase: ScopeRecord['phase'], reason: string,
    quiescent: boolean, delivery: Delivery, value?: Outcome<unknown>, candidateSeq?: number): ScopeRecord {
    return Object.freeze({ kind: 'scope', phase, runId: this.runId, scopeId: scope.id,
      ...(scope.parentId === undefined ? {} : { parentScopeId: scope.parentId }),
      seq: ++this.#seq, factRevision: this.#last?.epoch ?? 0, stage: scope.parentId === undefined ? 'root' : 'child',
      reason, localQuiescent: quiescent, delivery,
      ...(value === undefined ? {} : { outcome: redact(value) }),
      ...(candidateSeq === undefined ? {} : { candidateSeq }) });
  }

  public deliver(scope: ManagedScope, record: WorkflowObservation, origin?: ExecutionFlowRecord['metadata']): boolean {
    // 此处仅序列化经过限定的观察元数据，不读取原生业务值。
    if (Buffer.byteLength(JSON.stringify(record)) > 65536) {
      scope.diagnostic = true;
      if (this.control.evidence?.required) { scope.delivery = 'failed'; this.#criticalFailed = true; }
      return false;
    }
    this.captureFlow(record, origin);
    const { observe, evidence } = this.control;
    let requiredOk = true;
    try {
      if (observe !== undefined) {
        if (types.isAsyncFunction(observe)) throw new Error('WORKFLOW_ASYNC_OBSERVER');
        this.guarded(() => observe(record));
      }
    } catch { scope.diagnostic = true; }
    if (evidence !== undefined) {
      try {
        if (types.isAsyncFunction(evidence.emit)) throw new Error('WORKFLOW_ASYNC_EVIDENCE');
        const result = this.guarded(() => evidence.emit(record));
        if (!isManagedOutcome(result) || result.status !== 'COMPLETE') throw new Error('WORKFLOW_EVIDENCE_FAILED');
        if (scope.delivery !== 'failed') scope.delivery = 'satisfied';
      } catch { scope.delivery = 'failed'; requiredOk = !evidence.required; if (evidence.required) this.#criticalFailed = true; }
    }
    return requiredOk;
  }

  public open(scope: ManagedScope): boolean {
    if (!scope.ticket.event(scope.owner)) return false;
    return this.deliver(scope, this.record(scope, 'open', 'WORKFLOW_SCOPE_OPEN', false,
      this.control.evidence === undefined ? 'not-required' : 'pending'));
  }

  /** 先候选交付，再检查当前性，最后不调用用户代码地提交唯一裁定。 */
  public close<T>(scope: ManagedScope, value: Outcome<T>, frame?: Frame,
    resolution?: EvidenceResolution<string, unknown>, chain?: ScopeFrames): Outcome<T> {
    let result = snapshotOutcome(value);
    let seq: number | undefined, candidateDelivered=false;
    if (scope.ticket.event(scope.owner)) {
      const candidate = this.record(scope, 'candidate', 'WORKFLOW_SCOPE_CANDIDATE', true,
        this.control.evidence === undefined ? 'not-required' : 'pending', result);
      seq = candidate.seq;
      const delivered = this.deliver(scope, candidate);
      candidateDelivered=delivered;
      if (!delivered && result.status === 'COMPLETE') result = managedFailure('WORKFLOW_EVIDENCE_FAILED');
    } else if (result.status === 'COMPLETE') result = managedFailure('WORKFLOW_EVENT_BUDGET');
    if (result.status === 'COMPLETE' && this.#criticalFailed) result = managedFailure('WORKFLOW_EVIDENCE_FAILED');
    if (result.status === 'COMPLETE' && (chain ? !this.checkFrames(scope, chain, resolution, scope.finalCurrent) : !frame || !this.check(frame, resolution))) result = unknown('WORKFLOW_CURRENTNESS');
    if (!scope.ticket.event(scope.owner)) {
      if(!scope.ticket.close(scope.owner)) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
      return result.status === 'COMPLETE' ? managedFailure('WORKFLOW_EVENT_BUDGET') : result;
    }
    if(scope===this.#durableScope&&this.#finishDurableRoot&&(result.status==='COMPLETE'||(['REJECT','FAILED'].includes(result.status)&&candidateDelivered&&frame!==undefined&&!this.#criticalFailed&&this.available()&&this.check(frame)))){
      try {if(!this.#finishDurableRoot(result,()=>frame!==undefined&&this.check(frame,resolution))) result=managedFailure('WORKFLOW_DURABLE_ADMISSION');}
      catch {result=managedFailure('WORKFLOW_DURABLE_ADMISSION');}
    }
    // 上方已执行完整原生最终证明；持久 Region 仅支持无副作用的已登记能力。
    // 同步提交再次检查作用域事实帧，不重复消耗 Region 最终证明。
    if((this.#durableChildren.has(scope)||this.#durableActors.has(scope)||this.#durableRegions.has(scope))&&result.status==='COMPLETE'){
      try{if(!this.#finishDurableChild?.(scope.id,result,()=>chain!==undefined&&this.checkFrames(scope,chain,resolution)))result=managedFailure('WORKFLOW_DURABLE_ADMISSION');}
      catch{result=managedFailure('WORKFLOW_DURABLE_ADMISSION');}
    }
    const reason = scope.diagnostic ? 'WORKFLOW_OBSERVER_FAILED'
      : result.status === 'COMPLETE' ? 'WORKFLOW_ACCEPTED' : 'WORKFLOW_NOT_ACCEPTED';
    if(!scope.ticket.close(scope.owner)) return managedFailure('WORKFLOW_DURABLE_ADMISSION');
    const closed = this.record(scope, 'closed', reason, true, scope.delivery, result, seq);
    this.captureFlow(closed); this.#final.push(closed);
    return result;
  }

  /** 真正静默后的安全挂起不调用业务完成验证，也不发布业务 outcome。 */
  public suspendRoot(scope:ManagedScope,prepare:(current:()=>boolean)=>boolean,frame:Frame):boolean {
    if(scope!==this.#durableScope||!this.available()||!this.check(frame)||!scope.ticket.event(scope.owner)) return false;
    const candidate=this.record(scope,'candidate','WORKFLOW_CHECKPOINT',true,this.control.evidence===undefined?'not-required':'pending');
    if(!this.deliver(scope,candidate)||this.#criticalFailed||!this.check(frame)||!scope.ticket.event(scope.owner)) return false;
    if(!prepare(()=>this.available()&&this.check(frame))) return false;
    if(!scope.ticket.close(scope.owner)) return false;
    this.#final.push(this.record(scope,'closed','WORKFLOW_CHECKPOINT',true,scope.delivery,undefined,candidate.seq));
    return true;
  }

  public validCompletion<T>(policy: WorkflowCompletionPolicy<T> | undefined): policy is WorkflowCompletionPolicy<T> {
    return validManagedCompletion(policy,this.control.knowledge.maxItems);
  }

  /** 根入口预留后验证完整声明；在任何业务回调前拒绝重复、非法 origin。 */
  public requirements(policy: { readonly requiredKnowledge: readonly EvidenceRequirement<string>[] }): readonly EvidenceRequirement<string>[] | undefined {
    return snapshotCompletionRequirements(policy);
  }

  public async complete<T>(scope: ManagedScope, value: Outcome<T>, policy: WorkflowCompletionPolicy<T>,
    requirements: readonly EvidenceRequirement<string>[], depth: number,local=false):
    Promise<{ result: Outcome<T>; frame?: Frame; resolution?: EvidenceResolution<string, unknown>;chain?:ScopeFrames }> {
    value = snapshotOutcome(value);
    if (value.status !== 'COMPLETE') {
      const frame=scope===this.#durableScope&&this.available()&&['REJECT','FAILED'].includes(value.status)?this.frame():undefined;
      return {result:value,...(frame?{frame}:{})};
    }
    if (!this.available()) return { result: unknown('WORKFLOW_STOPPED') };
    if(local&&(!this.#durableChildren.has(scope)||policy.observe!==undefined||policy.terminalReads!==0||requirements.length!==0)) return {result:managedFailure('WORKFLOW_DURABLE_ADMISSION')};
    const chain=local?this.frames(scope):undefined;
    const frame=local?chain?.locals.at(-1)?.frame:this.frame();
    const knowledge=local?scope.policy?.knowledge:this.control.knowledge;
    if (!frame||!knowledge) return { result: managedFailure('WORKFLOW_CURRENTNESS') };
    const check=(resolution?:EvidenceResolution<string,unknown>)=>local?chain!==undefined&&this.checkFrames(scope,chain,resolution):this.check(frame,resolution);
    let raw: readonly EvidenceObservation<string, unknown>[] = [];
    if (policy.observe !== undefined) {
      const terminal = this.terminal(scope, frame);
      try {
        const observed = await policy.observe(value.value, terminal.context);
        const unjoined = await terminal.close();
        if (unjoined || !isManagedOutcome(observed) || observed.status !== 'COMPLETE') {
          return { result: managedFailure('WORKFLOW_COMPLETION_OBSERVATION') };
        }
        raw = observed.value;
      } catch {
        await terminal.close();
        return { result: managedFailure('WORKFLOW_COMPLETION_OBSERVATION') };
      }
    }
    if (!check() || !array(raw) || raw.length > knowledge.maxItems
      || !dense(raw) || raw.some(o => !boundedText(o?.key) || !boundedText(o?.source?.id)
        || !boundedText(o?.source?.scope) || !boundedText(o?.source?.revision))) {
      return { result: managedFailure('WORKFLOW_CURRENTNESS') };
    }
    let resolution: EvidenceResolution<string, unknown>;
    try {
      resolution = this.guarded(() => resolveEvidence(requirements, raw, frame.context,
        knowledge, knowledge.maxItems));
    } catch { return { result: managedFailure('WORKFLOW_COMPLETION_KNOWLEDGE') }; }
    if (!resolution.complete || resolution.items.some(i => i.status !== 'resolved')
      || !check(resolution)) return { result: managedFailure('WORKFLOW_COMPLETION_KNOWLEDGE') };
    const remaining = this.ledger.remaining();
    const view: WorkflowContextView = Object.freeze({ runId: this.runId, scopeId: scope.id,
      goal: policy.goal, stage: 'completion', factRevision: frame.epoch, knowledge: resolution,
      capabilities: Object.freeze([]), constraints: Object.freeze([]), progress: this.progress(scope.id),
      feedbackRevision: 0, remaining: Object.freeze({ calls: remaining.calls, steps: remaining.steps,
        maxDescendantDepth: depth, work: remaining.work, events: remaining.events,
        ...this.clock.remaining(), localWork: this.localRemaining(scope) }) });
    try {
      const validated = this.guarded(() => policy.validate(value.value, view));
      if (!isManagedOutcome(validated)) return { result: managedFailure('WORKFLOW_COMPLETION_INVALID') };
      if (validated.status !== 'COMPLETE') return { result: snapshotOutcome(validated) };
      if (!check(resolution)) return { result: unknown('WORKFLOW_CURRENTNESS') };
    } catch { return { result: managedFailure('WORKFLOW_COMPLETION_INVALID') }; }
    return { result: value, frame, resolution,...(chain?{chain}:{}) };
  }

  public terminal(scope: ManagedScope, frame?: Frame, chain?: ScopeFrames, actualObservation = false) {
    const controller = new AbortController();
    const pending = new Set<Promise<void>>();
    let open = true;
    let invalid = false;
    const remaining = this.clock.reason === undefined ? this.control.limits.maxSettlementMs : this.clock.beginSettlement();
    const started = performance.now();
    const left = () => Math.min(Math.max(0, remaining - (performance.now() - started)), this.clock.reason === undefined ? Infinity : this.clock.settlementRemaining());
    const timeout = setTimeout(() => { controller.abort('settlement-timeout'); }, Math.max(1, Math.ceil(remaining)));
    const context: WorkflowTerminalContext = Object.freeze({
      signal: controller.signal,
      read: async <T>(action: (signal: AbortSignal) => Outcome<T> | Promise<Outcome<T>>): Promise<Outcome<T>> => {
        if (!open || this.#callback || controller.signal.aborted || left() <= 0
          || !scope.ticket.terminalRead(scope.owner)) {
          invalid = true;
          return managedFailure('WORKFLOW_TERMINAL_READ_DENIED');
        }
        let release!: () => void;
        const joined = new Promise<void>(resolve => { release = resolve; });
        pending.add(joined);
        try {
          const rawValue = await action(controller.signal);
          const value = snapshotOutcome(rawValue);
          const current = chain ? this.checkFrames(scope, chain) : frame !== undefined && this.check(frame);
          if (!isManagedOutcome(rawValue) || (!actualObservation && !current) || controller.signal.aborted
            || left() <= 0) {
            invalid = true;
            return managedFailure('WORKFLOW_TERMINAL_READ_STALE');
          }
          return value;
        } catch { invalid = true; return managedFailure('WORKFLOW_TERMINAL_READ_FAILED'); }
        finally { pending.delete(joined); release(); }
      },
    });
    return { context, close: async () => {
      open = false;
      const work = [...pending];
      await Promise.all(work);
      clearTimeout(timeout);
      const expired = controller.signal.aborted || left() <= 0;
      controller.abort('terminal-closed');
      return work.length > 0 || invalid || expired;
    } };
  }
}
