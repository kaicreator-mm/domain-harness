import { randomUUID } from 'node:crypto';
import { snapshotJson } from './model-json.js';
import type { NativeWorkflowContext } from './native-workflow-composition.js';
import type { StandardWorkflowOutcome } from './standard-workflow.js';
import type { StandardJsonValue } from './standard-files.js';

/** 非对话决策适配器收到的语义投影，不包含运行或资产引用。
 * @dhKind type
 * @dhCapability workflow
 */
export interface TypedDecisionProjection {
  readonly decisionId: string;
  readonly goal: string;
  readonly context: StandardJsonValue;
  readonly candidates: readonly Readonly<{id:string; definition:string}>[];
}
/** 当前决策及业务提供的事实、计划、资产版本引用。
 * @dhKind type
 * @dhCapability workflow
 */
export interface TypedDecisionRequest extends TypedDecisionProjection {
  readonly revision:string;
  readonly factsRef:string;
  readonly planRef:string;
  readonly assetRefs:readonly string[];
}
/** 类型化结果只提出候选，不授权执行业务效果。
 * @dhKind type
 * @dhCapability workflow
 */
export type TypedDecisionResult = Readonly<{kind:'choice';candidateId:string;score?:number}> |
  Readonly<{kind:'abstain'}>;
/** 可信宿主提供的真实推理适配器，必须在取消后有界结算自身操作。
 * @dhKind type
 * @dhCapability workflow
 */
export interface TypedDecisionAdapter {
  readonly id:string;
  readonly revision:string;
  readonly limits:Readonly<{requestBytes:number;responseBytes:number;timeoutMs:number}>;
  readonly scoreSemantics?:string;
  infer(projection:TypedDecisionProjection,signal:AbortSignal):Promise<TypedDecisionResult>;
}
const stop=(status:'UNKNOWN'|'FAILED',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
const id=(v:unknown):v is string=>typeof v==='string'&&v.trim().length>0&&v.length<=1024;
const positive=(v:number)=>Number.isSafeInteger(v)&&v>0;
const isArray=(v:unknown):boolean=>Array.isArray(v);

/** 单次有界非对话推理；使用原根 Workflow 预算与记录，不增加模型 token 账本。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class TypedDecisionElement {
  readonly #adapter:TypedDecisionAdapter;
  constructor(adapter:TypedDecisionAdapter){
    const {limits}=adapter;
    if(!id(adapter.id)||!id(adapter.revision)||typeof adapter.infer!=='function'||
      ![limits.requestBytes,limits.responseBytes,limits.timeoutMs].every(positive)||limits.timeoutMs>2147483647||
      adapter.scoreSemantics!==undefined&&!id(adapter.scoreSemantics))throw Error('TYPED_DECISION_ADAPTER_INVALID');
    this.#adapter=Object.freeze({id:adapter.id,revision:adapter.revision,limits:Object.freeze({...limits}),
      ...(adapter.scoreSemantics===undefined?{}:{scoreSemantics:adapter.scoreSemantics}),infer:adapter.infer.bind(adapter)});
  }
  public async decide(root:NativeWorkflowContext,request:TypedDecisionRequest,current:()=>boolean):Promise<StandardWorkflowOutcome<TypedDecisionResult>>{
    const a=this.#adapter;
    const fresh=()=>{try{return current()===true;}catch{return false;}};
    if(root.signal.aborted)return stop('FAILED','TYPED_DECISION_CANCELLED');
    if(!fresh())return stop('UNKNOWN','TYPED_DECISION_STALE');
    let r:TypedDecisionRequest,projection:TypedDecisionProjection;
    try{
      r=snapshotJson(request,a.limits.requestBytes) as unknown as TypedDecisionRequest;
      if(!id(r.decisionId)||!id(r.revision)||!id(r.goal)||!id(r.factsRef)||!id(r.planRef)||
        !isArray(r.assetRefs)||!r.assetRefs.every(id)||!isArray(r.candidates)||!r.candidates.length||
        !r.candidates.every(c=>c&&id(c.id)&&id(c.definition))||new Set(r.candidates.map(c=>c.id)).size!==r.candidates.length||
        r.context===undefined)throw Error('TYPED_DECISION_REQUEST_INVALID');
      projection=Object.freeze({decisionId:r.decisionId,goal:r.goal,context:r.context,
        candidates:Object.freeze(r.candidates.map(c=>Object.freeze({id:c.id,definition:c.definition})))});
    }catch{return stop('FAILED','TYPED_DECISION_REQUEST_INVALID');}
    return root.invokeOutcome<TypedDecisionResult>(async()=>{
      if(root.signal.aborted)return stop('FAILED','TYPED_DECISION_CANCELLED');
      if(!fresh())return stop('UNKNOWN','TYPED_DECISION_STALE');
      const occurrenceRef=randomUUID();
      const metadata={rule:r.decisionId,version:r.revision,applicability:'eligible',strategy:a.id,strategyVersion:a.revision,
        factsRef:r.factsRef,guardRef:r.planRef,occurrenceRef};
      const admitted=root.recordDecision({...metadata,selected:a.id,reason:'typed-inference-admitted',phase:'selected'});
      if(admitted.status!=='COMPLETE')return stop('FAILED','TYPED_DECISION_CONTROL_REQUIRED');
      const timer=AbortSignal.timeout(a.limits.timeoutMs),signal=AbortSignal.any([root.signal,timer]);
      let result:StandardWorkflowOutcome<TypedDecisionResult>;
      try{
        // 不以抢跑 Promise 代替真实结算；宿主适配器必须遵循 AbortSignal 合同。
        const raw=await a.infer(projection,signal);
        if(root.signal.aborted)result=stop('FAILED','TYPED_DECISION_CANCELLED');
        else if(timer.aborted)result=stop('FAILED','TYPED_DECISION_TIMEOUT');
        else if(!fresh())result=stop('UNKNOWN','TYPED_DECISION_STALE');
        else {
          const value=snapshotJson(raw,a.limits.responseBytes) as unknown as TypedDecisionResult;
          if(value.kind==='abstain'&&Object.keys(value).length===1)result={status:'COMPLETE',value};
          else if(value.kind==='choice'&&Object.keys(value).every(k=>['kind','candidateId','score'].includes(k))&&
            r.candidates.some(c=>c.id===value.candidateId)&&
            (value.score===undefined||a.scoreSemantics!==undefined&&Number.isFinite(value.score)))result={status:'COMPLETE',value};
          else result=stop('UNKNOWN','TYPED_DECISION_INVALID_RESULT');
        }
      }catch{
        result=stop('FAILED',root.signal.aborted?'TYPED_DECISION_CANCELLED':timer.aborted?'TYPED_DECISION_TIMEOUT':'TYPED_DECISION_INFERENCE_FAILED');
      }
      // 记录返回结果是否被合同接纳，不能声称领域验证已经通过。
      root.recordDecision({...metadata,phase:'verification',verification:'unknown',
        selected:result.status==='COMPLETE'?(result.value.kind==='choice'?result.value.candidateId:'abstain'):a.id,
        reason:result.status==='COMPLETE'?'typed-result-contract-valid':result.reason.code,outcomeStatus:result.status});
      return result;
    });
  }
}
