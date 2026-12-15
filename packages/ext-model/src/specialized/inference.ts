import {createHash,randomUUID} from 'node:crypto';
import type {NativeWorkflowContext,StandardWorkflowOutcome} from '@kaicreator/domain-harness';

export interface SpecializedModelIdentity {
  readonly id:string; readonly revision:string; readonly architecture:string;
  readonly schema:string; readonly scope:string; readonly recipe:string;
  readonly artifactSha256:string; readonly runtimeSha256:string;
}
export interface SpecializedModelLimits {
  readonly requestBytes:number; readonly responseBytes:number; readonly timeoutMs:number;
  readonly artifactBytes:number; readonly runtimeBytes:number; readonly workUnits:number;
}
export type SpecializedPrediction<O> = Readonly<{kind:'prediction';value:O}> | Readonly<{kind:'abstain'}>;
export interface SpecializedInferenceRequest<I> {
  readonly identity:SpecializedModelIdentity; readonly factsRef:string; readonly planRef:string; readonly input:I;
}
/** Trusted host loader. Bind exact artifact/runtime bytes; adapter must bound work and settle on cancellation. */
export interface SpecializedModelBackend<I,O> {
  readonly validateInput:(input:unknown)=>input is I;
  readonly validateOutput:(output:unknown,input:I)=>output is O;
  readonly infer:(input:I,signal:AbortSignal)=>SpecializedPrediction<O>|Promise<SpecializedPrediction<O>>;
}
export interface SpecializedModelConfiguration<I,O> {
  readonly identity:SpecializedModelIdentity; readonly limits:SpecializedModelLimits;
  readonly artifact:Uint8Array; readonly runtime:Uint8Array;
  readonly load:(artifact:Uint8Array,runtime:Uint8Array)=>SpecializedModelBackend<I,O>;
}
const hash=(b:Uint8Array)=>createHash('sha256').update(b).digest('hex');
const fields=['id','revision','architecture','schema','scope','recipe','artifactSha256','runtimeSha256'] as const;
const text=(v:unknown):v is string=>typeof v==='string'&&v.trim().length>0&&v.length<=1024;
const digest=(v:unknown):v is string=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
const limit=(v:number,max:number)=>Number.isSafeInteger(v)&&v>0&&v<=max;
const stop=(status:'FAILED'|'UNKNOWN',code:string):StandardWorkflowOutcome<never>=>({status,reason:{code,message:code}});
/** Reject lossy JSON coercion and bound traversal before serialization. */
function snapshot(value:unknown,bytes:number):unknown{
  let count=0,encoded=0;
  const charge=(n:number)=>{encoded+=n;if(encoded>bytes)throw Error('SPECIALIZED_JSON_LIMIT');};
  function visit(x:unknown,depth:number):unknown{
    charge(1);
    if(++count>bytes||depth>32)throw Error('SPECIALIZED_JSON_LIMIT');
    if(x===null||typeof x==='boolean')return x;
    if(typeof x==='number'&&Number.isFinite(x))return x;
    if(typeof x==='string'){charge(Buffer.byteLength(x));return x;}
    if(!x||typeof x!=='object')throw Error('SPECIALIZED_JSON_TYPE');
    if(Array.isArray(x)){
      if(x.length>bytes||Object.keys(x).length!==x.length)throw Error('SPECIALIZED_JSON_ARRAY');
      const items:unknown[]=[];
      for(let i=0;i<x.length;i++){const d=Object.getOwnPropertyDescriptor(x,String(i));if(!d||!('value' in d))throw Error('SPECIALIZED_JSON_ARRAY');items.push(visit(d.value,depth+1));}
      return Object.freeze(items);
    }
    if(Object.getPrototypeOf(x)!==Object.prototype&&Object.getPrototypeOf(x)!==null)throw Error('SPECIALIZED_JSON_TYPE');
    const out:Record<string,unknown>=Object.create(null) as Record<string,unknown>;
    for(const k of Reflect.ownKeys(x)){
      if(typeof k!=='string'||Buffer.byteLength(k)>bytes)throw Error('SPECIALIZED_JSON_KEY');
      charge(Buffer.byteLength(k));
      const d=Object.getOwnPropertyDescriptor(x,k);
      if(!d?.enumerable||!('value' in d))throw Error('SPECIALIZED_JSON_PROPERTY');
      out[k]=visit(d.value,depth+1);
    }
    return Object.freeze(out);
  }
  const out=visit(value,0);
  if(Buffer.byteLength(JSON.stringify(out))>bytes)throw Error('SPECIALIZED_JSON_LIMIT');
  return out;
}
/** Typed specialized inference on an existing native Workflow root; never authorizes business effects. */
export class SpecializedModelElement<I,O>{
  readonly identity:SpecializedModelIdentity;
  readonly limits:SpecializedModelLimits;
  readonly #backend:SpecializedModelBackend<I,O>;
  constructor(config:SpecializedModelConfiguration<I,O>){
    const {identity:i,limits:l}=config;
    if(!fields.every(k=>text(i[k]))||!digest(i.artifactSha256)||!digest(i.runtimeSha256)||
      !limit(l.requestBytes,16*1024*1024)||!limit(l.responseBytes,16*1024*1024)||!limit(l.timeoutMs,2147483647))throw Error('SPECIALIZED_CONFIG');
    if(!limit(l.artifactBytes,1024*1024*1024)||!limit(l.runtimeBytes,64*1024*1024)||!limit(l.workUnits,2**31-1)||
      !(config.artifact instanceof Uint8Array)||!(config.runtime instanceof Uint8Array)||
      config.artifact.byteLength>l.artifactBytes||config.runtime.byteLength>l.runtimeBytes)throw Error('SPECIALIZED_LOAD_LIMIT');
    const artifact=Uint8Array.from(config.artifact),runtime=Uint8Array.from(config.runtime);
    if(!artifact.length||!runtime.length||hash(artifact)!==i.artifactSha256||hash(runtime)!==i.runtimeSha256)throw Error('SPECIALIZED_IDENTITY');
    this.identity=Object.freeze({...i});this.limits=Object.freeze({...l});
    const b=config.load(artifact,runtime);
    if(typeof b.validateInput!=='function'||typeof b.validateOutput!=='function'||typeof b.infer!=='function')throw Error('SPECIALIZED_BACKEND');
    this.#backend=Object.freeze({validateInput:b.validateInput.bind(b),validateOutput:b.validateOutput.bind(b),infer:b.infer.bind(b)});
    Object.freeze(this);
  }
  async infer(root:NativeWorkflowContext,request:SpecializedInferenceRequest<I>,current:()=>boolean):Promise<StandardWorkflowOutcome<SpecializedPrediction<O>>>{
    const a=this.#backend,i=this.identity,l=this.limits;
    const fresh=()=>{try{return current()===true;}catch{return false;}};
    if(root.signal.aborted)return stop('FAILED','SPECIALIZED_CANCELLED');
    if(!fresh())return stop('UNKNOWN','SPECIALIZED_STALE');
    return root.work<SpecializedPrediction<O>>(l.workUnits+Math.ceil((l.requestBytes+l.responseBytes)/256)+1,async()=>{
      if(root.signal.aborted)return stop('FAILED','SPECIALIZED_CANCELLED');
      if(!fresh())return stop('UNKNOWN','SPECIALIZED_STALE');
      let r:SpecializedInferenceRequest<I>;
      try{
      r=snapshot(request,l.requestBytes) as SpecializedInferenceRequest<I>;
      if(!r||!r.identity||!fields.every(k=>r.identity[k]===i[k])||!text(r.factsRef)||!text(r.planRef)||!a.validateInput(r.input))throw Error('SPECIALIZED_REQUEST');
      }catch{return stop('FAILED','SPECIALIZED_REQUEST');}
      if(root.signal.aborted)return stop('FAILED','SPECIALIZED_CANCELLED');
      if(!fresh())return stop('UNKNOWN','SPECIALIZED_STALE');
      const metadata={rule:i.id,version:i.revision,applicability:i.scope,strategy:i.architecture,strategyVersion:i.artifactSha256,
        factsRef:r.factsRef,guardRef:r.planRef,occurrenceRef:randomUUID(),validityRef:i.runtimeSha256};
      if(root.recordDecision({...metadata,selected:i.id,reason:'specialized-inference-admitted',phase:'selected'}).status!=='COMPLETE')
        return stop('FAILED','SPECIALIZED_CONTROL_REQUIRED');
      const started=performance.now(),timer=AbortSignal.timeout(l.timeoutMs),signal=AbortSignal.any([root.signal,timer]);
      let result:StandardWorkflowOutcome<SpecializedPrediction<O>>;
      try{
        const raw=await a.infer(r.input,signal);
        if(root.signal.aborted)result=stop('FAILED','SPECIALIZED_CANCELLED');
        else if(timer.aborted||performance.now()-started>=l.timeoutMs)result=stop('FAILED','SPECIALIZED_TIMEOUT');
        else if(!fresh())result=stop('UNKNOWN','SPECIALIZED_STALE');
        else{
          const v=snapshot(raw,l.responseBytes) as SpecializedPrediction<O>;
          if(v?.kind==='abstain'&&Object.keys(v).length===1)result={status:'COMPLETE',value:v};
          else if(v?.kind==='prediction'&&Object.keys(v).length===2&&a.validateOutput(v.value,r.input))result={status:'COMPLETE',value:v};
          else result=stop('UNKNOWN','SPECIALIZED_RESULT');
        }
      }catch{result=stop('FAILED',root.signal.aborted?'SPECIALIZED_CANCELLED':timer.aborted||performance.now()-started>=l.timeoutMs?'SPECIALIZED_TIMEOUT':'SPECIALIZED_INFERENCE');}
      if(result.status==='COMPLETE'){
        if(root.signal.aborted)result=stop('FAILED','SPECIALIZED_CANCELLED');
        else if(timer.aborted||performance.now()-started>=l.timeoutMs)result=stop('FAILED','SPECIALIZED_TIMEOUT');
        else if(!fresh())result=stop('UNKNOWN','SPECIALIZED_STALE');
      }
      const recorded=root.recordDecision({...metadata,phase:'verification',verification:'unknown',selected:i.id,
        reason:result.status==='COMPLETE'?'specialized-result-contract-valid':result.reason.code,outcomeStatus:result.status});
      return recorded.status==='COMPLETE'?result:stop('FAILED','SPECIALIZED_EVIDENCE');
    });
  }
}
