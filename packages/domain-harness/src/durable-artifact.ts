import { accepted,rejected } from './durable-contract.js';
import type { ArtifactReference,DurableReply,DurableStoreLimits } from './durable-contract.js';
import { canonicalDurableJson } from './durable-codec.js';
import type { NativeWorkflowContext } from './native-workflow-composition.js';

/** 只接受完整规范化引用；引用不包含文件内容或访问凭据。 */
export function artifactIdentity(ref:ArtifactReference,runId:string,scope:string,p:DurableStoreLimits):DurableReply<{ref:ArtifactReference;json:string}> {
  try{
    const json=canonicalDurableJson(ref,p,p.maxRecordBytes);if(json.kind!=='accepted')return json;
    const x=JSON.parse(json.value) as ArtifactReference;
    const key=(v:unknown):v is string=>typeof v==='string'&&!!v.trim()&&!v.includes('\0')&&Buffer.byteLength(v)<=p.maxKeyBytes;
    if(!x||!x.owner||x.owner.kind!=='app'||x.owner.id!==scope||x.runId!==runId||x.occurrenceId!==runId||![x.id,x.runId,x.occurrenceId,x.owner.id,x.resourceKind,x.version].every(key)||(x.digest!==undefined&&!key(x.digest)))return rejected('ARTIFACT_STALE');
    const safe=Object.freeze({id:x.id,owner:Object.freeze({kind:'app' as const,id:x.owner.id}),runId:x.runId,occurrenceId:x.occurrenceId,resourceKind:x.resourceKind,version:x.version,...(x.digest===undefined?{}:{digest:x.digest})});
    const exact=canonicalDurableJson(safe,p,p.maxRecordBytes);
    return exact.kind==='accepted'&&exact.value===json.value?accepted({ref:safe,json:exact.value}):rejected('ARTIFACT_STALE');
  }catch{return rejected('ARTIFACT_STALE');}
}
type ArtifactRunner=<T>(ref:ArtifactReference,verify:(ref:ArtifactReference)=>Promise<DurableReply<T>>)=>Promise<DurableReply<T>>;
const liveArtifacts=new WeakMap<NativeWorkflowContext,ArtifactRunner>();
export function attachDurableArtifacts(root:NativeWorkflowContext,runner:ArtifactRunner):()=>void {
  if(liveArtifacts.has(root))throw Error('DH_ARTIFACT_SCOPE');liveArtifacts.set(root,runner);return ()=>{liveArtifacts.delete(root);};
}
/** 已接纳持久根中的类型化引用核验，每次使用必须通过真实外部当前性验证。
 * @dhKind function
 * @dhCapability workflow
 */
export function validateArtifactReference<T>(root:NativeWorkflowContext,ref:ArtifactReference,verify:(ref:ArtifactReference)=>Promise<DurableReply<T>>):Promise<DurableReply<T>> {
  const runner=liveArtifacts.get(root);return runner?runner(ref,verify):Promise.resolve(rejected('CONTROL_STOPPED'));
}
