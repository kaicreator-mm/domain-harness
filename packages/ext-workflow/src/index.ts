import {randomUUID} from 'node:crypto';
import {HttpElement,StandardWorkflowSession,type NativeWorkflowContext,type StandardWorkflowOutcome,type WorkflowLimits,type StandardJsonValue} from '@kaicreator/domain-harness';
import {IpcElement} from '@kaicreator/dh-ext-network';
export interface WorkflowIdentity {readonly contract:string;readonly revision:string;readonly packagePin:string}
export interface WorkflowCall extends WorkflowIdentity {readonly correlation:string;readonly parentRun:string;readonly parentScope:string;readonly input:StandardJsonValue}
export interface WorkflowReply extends WorkflowIdentity {readonly correlation:string;readonly parentRun:string;readonly parentScope:string;readonly childRun:string;readonly childScope:string;readonly outcome:StandardWorkflowOutcome<StandardJsonValue>}
export type WorkflowTransport=(request:WorkflowCall,signal:AbortSignal)=>Promise<unknown>;
export interface WorkflowEndpointOptions {readonly identity:WorkflowIdentity;readonly limits:WorkflowLimits;readonly authorize:(request:WorkflowCall)=>boolean;readonly handle:(input:StandardJsonValue,root:NativeWorkflowContext)=>Promise<StandardWorkflowOutcome<StandardJsonValue>>}
const id=(x:unknown):x is string=>typeof x==='string'&&x.length>0&&x.length<=1024;
const validIdentity=(x:WorkflowIdentity)=>id(x.contract)&&id(x.revision)&&/^[a-f0-9]{64}$/u.test(x.packagePin);
const object=(x:unknown):x is Record<string,unknown>=>!!x&&typeof x==='object'&&!Array.isArray(x);
const stop=(status:'UNKNOWN'|'REJECT',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
function json(value:unknown):StandardJsonValue{
  const text=JSON.stringify(value,(_key,v:unknown)=>{
    if(v===null||typeof v==='string'||typeof v==='boolean'||typeof v==='number'&&Number.isFinite(v))return v;
    if(typeof v==='object'&&v!==null&&(Array.isArray(v)||Object.getPrototypeOf(v)===Object.prototype||Object.getPrototypeOf(v)===null))return v;
    throw Error('WORKFLOW_WIRE_VALUE');
  });
  if(typeof text!=='string'||Buffer.byteLength(text)>65536)throw Error('WORKFLOW_WIRE_LIMIT');
  return JSON.parse(text) as StandardJsonValue;
}
function matches(x:Record<string,unknown>,expected:WorkflowIdentity){return x.contract===expected.contract&&x.revision===expected.revision&&x.packagePin===expected.packagePin;}
function validOutcome(value:unknown):value is StandardWorkflowOutcome<StandardJsonValue>{
  if(!object(value))return false;
  if(value.status==='COMPLETE')return Object.hasOwn(value,'value');
  return ['REJECT','UNKNOWN','FAILED','ASK','WAIT'].includes(String(value.status))&&object(value.reason)&&id(value.reason.code)&&typeof value.reason.message==='string';
}
/** Trusted host entry: independent child session, bounded JSON, explicit authorization.
 * Transport endpoint ownership/authentication and durable effects stay with host/Business.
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
/** Parent-owned external Workflow invocation. No retry or distributed shared budget.
 * Only actual correlated reply plus caller verification can authorize consumption.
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
        if(!object(r)||!matches(r,q)||r.correlation!==q.correlation||r.parentRun!==q.parentRun||r.parentScope!==q.parentScope||!id(r.childRun)||!id(r.childScope)||r.childRun===q.parentRun||!validOutcome(r.outcome))return stop('UNKNOWN','WORKFLOW_REPLY_UNPROVEN');
        if(root.signal.aborted||current()!==true)return stop('UNKNOWN','WORKFLOW_CALL_STALE');
        const reply=r as unknown as WorkflowReply;
        if(reply.outcome.status==='COMPLETE'&&verify(reply.outcome.value,reply)!==true)return stop('UNKNOWN','WORKFLOW_RESULT_UNPROVEN');
        return reply.outcome;
      }catch{return stop('UNKNOWN','WORKFLOW_TRANSPORT_UNPROVEN');}
    });
  }
}
/** Trusted local IPC transport; caller owns endpoint permission. */
export function ipcWorkflowTransport(ipc:IpcElement,endpoint:string):WorkflowTransport{
  return async(q,signal)=>JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await ipc.request(endpoint,Buffer.from(JSON.stringify(q)),signal))) as unknown;
}
/** HTTP transport. Credentials provided by trusted host, not part of workflow evidence. */
export function httpWorkflowTransport(http:HttpElement,url:string,headers:Readonly<Record<string,string>>={}):WorkflowTransport{
  return async(q,signal)=>{
    const response=await http.request({url,method:'POST',headers:{...headers,'content-type':'application/json'},body:JSON.stringify(q)},signal);
    if(response.status!==200)throw Error('WORKFLOW_HTTP_UNPROVEN');
    return JSON.parse(response.body) as unknown;
  };
}
