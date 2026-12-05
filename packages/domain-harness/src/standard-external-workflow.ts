import {randomUUID} from 'node:crypto';
import {StandardWorkflowSession} from './native-workflow-composition.js';
import type {NativeWorkflowContext,WorkflowLimits} from './native-workflow-composition.js';
import type {StandardWorkflowOutcome} from './standard-workflow.js';
import type {StandardJsonValue} from './standard-files.js';
import {snapshotJson} from './model-json.js';
/** 业务声明的外部 Workflow 合同、修订及包指纹。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WorkflowIdentity {readonly contract:string;readonly revision:string;readonly packagePin:string}
/** 外部调用与父运行、作用域关联。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WorkflowCall extends WorkflowIdentity {readonly correlation:string;readonly parentRun:string;readonly parentScope:string;readonly input:StandardJsonValue}
/** 外部子运行、作用域与实际结果。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WorkflowReply extends WorkflowIdentity {readonly correlation:string;readonly parentRun:string;readonly parentScope:string;readonly childRun:string;readonly childScope:string;readonly outcome:StandardWorkflowOutcome<StandardJsonValue>}
/** 可信宿主提供的有界请求响应传输；不保证远端效果取消。
 * @dhKind type
 * @dhCapability workflow
 */
export type WorkflowTransport=(request:WorkflowCall,signal:AbortSignal)=>Promise<unknown>;
/** 独立子任务预算及宿主授权、领域执行回调。
 * @dhKind type
 * @dhCapability workflow
 */
export interface WorkflowEndpointOptions {readonly identity:WorkflowIdentity;readonly limits:WorkflowLimits;readonly authorize:(request:WorkflowCall)=>boolean;readonly handle:(input:StandardJsonValue,root:NativeWorkflowContext)=>Promise<StandardWorkflowOutcome<StandardJsonValue>>}
const id=(x:unknown):x is string=>typeof x==='string'&&x.length>0&&x.length<=1024;
const validIdentity=(x:WorkflowIdentity)=>id(x.contract)&&id(x.revision)&&/^[a-f0-9]{64}$/u.test(x.packagePin);
const object=(x:unknown):x is Record<string,unknown>=>!!x&&typeof x==='object'&&!Array.isArray(x);
const stop=(status:'UNKNOWN'|'REJECT',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
function json(value:unknown):StandardJsonValue{return snapshotJson(value,65536);}
function matches(x:Record<string,unknown>,expected:WorkflowIdentity){return x.contract===expected.contract&&x.revision===expected.revision&&x.packagePin===expected.packagePin;}
function validOutcome(value:unknown):value is StandardWorkflowOutcome<StandardJsonValue>{
  if(!object(value))return false;
  if(value.status==='COMPLETE')return Object.hasOwn(value,'value');
  return typeof value.status==='string'&&['REJECT','UNKNOWN','FAILED','ASK','WAIT'].includes(value.status)&&object(value.reason)&&id(value.reason.code)&&typeof value.reason.message==='string';
}
/** 可信宿主入口：独立子任务会话、有界 JSON、显式授权。
 * 端点归属、认证及持久效果由宿主或业务负责。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class WorkflowEndpointElement{
  readonly #options:WorkflowEndpointOptions;
  constructor(options:WorkflowEndpointOptions){
    if(!validIdentity(options.identity)||typeof options.authorize!=='function'||typeof options.handle!=='function')throw Error('WORKFLOW_ENDPOINT_CONFIG');
    this.#options=Object.freeze({...options,identity:Object.freeze({...options.identity}),limits:Object.freeze({...options.limits})});
  }
  async handle(raw:unknown):Promise<WorkflowReply>{
    const q=json(raw);
    const o=this.#options;
    if(!object(q)||!matches(q,o.identity)||!id(q.correlation)||!id(q.parentRun)||!id(q.parentScope)||!Object.hasOwn(q,'input')||!o.authorize(q as unknown as WorkflowCall))throw Error('WORKFLOW_REQUEST_DENIED');
    const request=q as unknown as WorkflowCall;
    let childRun='',childScope='';
    const outcome=await new StandardWorkflowSession(o.limits).run(root=>{
      childRun=root.runId;childScope=root.scopeId;return o.handle(request.input,root);
    });
    if(!childRun||!childScope||!validOutcome(outcome))throw Error('WORKFLOW_CHILD_OUTCOME');
    return json({...o.identity,correlation:request.correlation,parentRun:request.parentRun,parentScope:request.parentScope,childRun,childScope,outcome}) as unknown as WorkflowReply;
  }
}
/** 父任务拥有外部调用；无自动重试或分布式共享预算。
 * 仅接纳真实关联响应及调用方已验证的结果。
 * @dhKind standard-element
 * @dhCapability workflow
 */
export class ExternalWorkflowElement{
  readonly #identity:WorkflowIdentity;
  constructor(identity:WorkflowIdentity,private readonly transport:WorkflowTransport){
    if(!validIdentity(identity)||typeof transport!=='function')throw Error('WORKFLOW_CALL_CONFIG');
    this.#identity=Object.freeze({...identity});
  }
  async invoke(root:NativeWorkflowContext,input:StandardJsonValue,current:()=>boolean,verify:(value:StandardJsonValue,reply:WorkflowReply)=>boolean):Promise<StandardWorkflowOutcome<StandardJsonValue>>{
    return root.invokeOutcome(async()=>{
      try{
        if(root.signal.aborted||current()!==true)return stop('UNKNOWN','WORKFLOW_CALL_STALE');
        const q={...this.#identity,correlation:randomUUID(),parentRun:root.runId,parentScope:root.scopeId,input:json(input)};
        const r=json(await this.transport(q,root.signal));
        if(!object(r)||!matches(r,q)||r.correlation!==q.correlation||r.parentRun!==q.parentRun||r.parentScope!==q.parentScope||!id(r.childRun)||!id(r.childScope)||(r.childRun===q.parentRun||r.childScope===q.parentScope)||!validOutcome(r.outcome))return stop('UNKNOWN','WORKFLOW_REPLY_UNPROVEN');
        if(root.signal.aborted||current()!==true)return stop('UNKNOWN','WORKFLOW_CALL_STALE');
        const reply=r as unknown as WorkflowReply;
        if(reply.outcome.status==='COMPLETE'&&verify(reply.outcome.value,reply)!==true)return stop('UNKNOWN','WORKFLOW_RESULT_UNPROVEN');
        return reply.outcome;
      }catch{return stop('UNKNOWN','WORKFLOW_TRANSPORT_UNPROVEN');}
    });
  }
}
