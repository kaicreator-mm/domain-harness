import { accepted,rejected } from './durable-contract.js';
import type { DurableReply,DurableStoreLimits,OperationAdapter,OperationRef,OperationReadback } from './durable-contract.js';
import { canonicalDurableJson,decodeDurableValue,encodeDurableValue,durableDigest,registeredOperationAdapter } from './durable-codec.js';
import type { DurableRebindManifest } from './durable-codec.js';
import type { NativeWorkflowContext } from './native-workflow-composition.js';
import type { StandardWorkflowOutcome as Outcome } from './standard-workflow.js';
import { snapshotOutcome } from './workflow-managed-runtime.js';

export interface OperationIntent<I,D> {
  readonly ref:OperationRef;readonly input:I;readonly descriptor:D;readonly descriptorJson:string;readonly descriptorDigest:string;readonly descriptorCodec:string;
}
const key=(v:unknown,p:DurableStoreLimits):v is string=>typeof v==='string'&&!!v.trim()&&!v.includes('\0')&&Buffer.byteLength(v)<=p.maxKeyBytes;
export const operationUnknown=<O>():Outcome<O>=>({status:'UNKNOWN',reason:{code:'WORKFLOW_OPERATION_UNKNOWN',message:'Original operation not authoritatively settled'}});
/** 原始操作身份绑定逻辑 Run、Occurrence、Slot，不随执行 incarnation 或调用者变化。 */
export function operationIntent<I,D,O>(manifest:DurableRebindManifest,rootId:string,occurrenceId:string,slot:string,input:I,adapter:OperationAdapter<I,D,O>,p:DurableStoreLimits):DurableReply<OperationIntent<I,D>> {
  try{
    if(!registeredOperationAdapter(manifest,adapter,p)||![rootId,occurrenceId,slot,adapter.providerId,adapter.adapterId,adapter.adapterPin].every(v=>key(v,p)))return rejected('PIN_MISMATCH');
    const encoded=encodeDurableValue(adapter.input,input,p,p.maxRecordBytes);if(encoded.kind!=='accepted')return encoded;
    const decoded=decodeDurableValue(adapter.input,encoded.value,p,p.maxRecordBytes);if(decoded.kind!=='accepted')return decoded;
    const resourceNamespace=adapter.resourceNamespace(decoded.value),resourceKey=adapter.resourceKey(decoded.value);
    if(!key(resourceNamespace,p)||!key(resourceKey,p))return rejected('INVALID_DEFINITION');
    const ref=Object.freeze({operationId:durableDigest(JSON.stringify(['dh-operation-v1',rootId,occurrenceId,slot])),providerId:adapter.providerId,resourceNamespace,inputDigest:durableDigest(encoded.value),resourceKey,operationSlot:slot});
    const original=adapter.makeReadback(ref,decoded.value);
    const descriptor=encodeDurableValue(adapter.descriptor,original,p,p.maxRecordBytes);if(descriptor.kind!=='accepted')return descriptor;
    const safe=decodeDurableValue(adapter.descriptor,descriptor.value,p,p.maxRecordBytes);if(safe.kind!=='accepted')return safe;
    const codec=canonicalDurableJson([adapter.descriptor.id,adapter.descriptor.version],p,p.maxRecordBytes);if(codec.kind!=='accepted')return codec;
    const inputAgain=encodeDurableValue(adapter.input,decoded.value,p,p.maxRecordBytes);
    if(inputAgain.kind!=='accepted'||inputAgain.value!==encoded.value||!registeredOperationAdapter(manifest,adapter,p))return rejected('PIN_MISMATCH');
    return accepted({ref,input:decoded.value,descriptor:safe.value,descriptorJson:descriptor.value,descriptorDigest:durableDigest(descriptor.value),descriptorCodec:codec.value});
  }catch{return rejected('CODEC_INVALID');}
}
/** 仅真实权威读回可形成类型化结果；dispatch 返回值不等于权威证据。 */
export function classifyOperation<I,D,O>(adapter:OperationAdapter<I,D,O>,original:OperationReadback<D>,outcome:Outcome<O>,p:DurableStoreLimits):DurableReply<Readonly<{kind:'committed'|'authoritative-no-effect'|'definitively-never-committed';receipt:string;output:string;value:O}>> {
  try{
    const observed=snapshotOutcome(outcome),classification=adapter.classify(original,observed);
    if(classification.kind!=='accepted')return classification;
    const c=classification.value;
    if(c.operationId!==original.original.operationId||c.kind==='unknown'||!key(c.receiptRef,p)||observed.status!=='COMPLETE')return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const output=encodeDurableValue(adapter.output,observed.value,p,p.maxRecordBytes);if(output.kind!=='accepted')return output;
    const decoded=decodeDurableValue(adapter.output,output.value,p,p.maxRecordBytes);if(decoded.kind!=='accepted')return decoded;
    return accepted({kind:c.kind,receipt:c.receiptRef,output:output.value,value:decoded.value});
  }catch{return {kind:'unknown',code:'PROVIDER_UNKNOWN'};}
}

type OperationRunner=<I,D,O>(slot:string,input:I,adapter:OperationAdapter<I,D,O>)=>Promise<Outcome<O>>;
const liveRunners=new WeakMap<NativeWorkflowContext,OperationRunner>();
export function attachDurableOperations(root:NativeWorkflowContext,runner:OperationRunner):()=>void {
  if(liveRunners.has(root))throw Error('DH_OPERATION_SCOPE');liveRunners.set(root,runner);return ()=>{liveRunners.delete(root);};
}
/** 仅实际已接纳持久根作用域可调度原始外部操作；必须先持久化意图并权威读回。
 * @dhKind function
 * @dhCapability workflow
 */
export function executeDurableOperation<I,D,O>(root:NativeWorkflowContext,operationSlot:string,input:I,adapter:OperationAdapter<I,D,O>):Promise<Outcome<O>> {
  const runner=liveRunners.get(root);return runner?runner(operationSlot,input,adapter):Promise.resolve(operationUnknown());
}
