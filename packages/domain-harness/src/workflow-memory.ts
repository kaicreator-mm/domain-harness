import { createHash } from 'node:crypto';
import { types } from 'node:util';
import { accepted, rejected } from './durable-contract.js';
import type { ConfirmationView, DurableReply, DurableStoreLimits, MemoryCandidate, MemoryField, MemoryRef, SourceReference } from './durable-contract.js';
import { canonicalDurableJson, decodeDurableValue, encodeDurableValue } from './durable-codec.js';

/** 本地 Memory 的身份来自受信 Run/定义绑定，而不是调用者提供的领域字符串。 */
export interface LocalMemoryIdentity {
  readonly namespace:string;
  readonly runId:string;
  readonly definitionId:string;
  readonly definitionKey:string;
}
export interface LocalMemoryEntry {
  readonly ref:MemoryRef;
  readonly valueJson:string;
  readonly confirmation:ConfirmationView;
  readonly provenance:readonly SourceReference[];
  readonly retentionUntil:number;
  readonly validUntil?:number;
}
export type LocalMemoryPayload=Readonly<Record<string,LocalMemoryEntry>>;

function record(v:unknown,required:readonly string[],optional:readonly string[]=[]):Readonly<Record<string,unknown>>|undefined {
  if (!v||typeof v!=='object'||types.isProxy(v)) return undefined;
  const proto:unknown=Object.getPrototypeOf(v);
  if (proto!==Object.prototype&&proto!==null) return undefined;
  const out:Record<string,unknown>=Object.create(null) as Record<string,unknown>;
  const keys=Reflect.ownKeys(v);
  if (keys.length<required.length||keys.length>required.length+optional.length) return undefined;
  for(const k of keys) {
    if (typeof k!=='string'||!required.includes(k)&&!optional.includes(k)) return undefined;
    const d=Object.getOwnPropertyDescriptor(v,k);
    if (!d||!('value' in d)||!d.enumerable) return undefined;
    out[k]=d.value;
  }
  return required.every(k=>Object.hasOwn(out,k))?out:undefined;
}
const key=(v:unknown,p:DurableStoreLimits):v is string=>typeof v==='string'&&!!v.trim()&&!v.includes('\0')&&Buffer.byteLength(v)<=p.maxKeyBytes;
const time=(v:unknown):v is number=>typeof v==='number'&&Number.isSafeInteger(v)&&v>=0;
function source(v:unknown,identity:LocalMemoryIdentity,p:DurableStoreLimits):SourceReference|undefined {
  const s=record(v,['sourceId','revision','scope'],['validUntil']);
  if (!s||!key(s.sourceId,p)||!key(s.revision,p)) return undefined;
  const scope=record(s.scope,['kind','id']);
  if (!scope||scope.kind!=='workflow'||scope.id!==identity.runId) return undefined;
  if (Object.hasOwn(s,'validUntil')&&!time(s.validUntil)) return undefined;
  return Object.freeze({sourceId:s.sourceId,revision:s.revision,scope:Object.freeze({kind:'workflow',id:identity.runId}),
    ...(typeof s.validUntil==='number'?{validUntil:s.validUntil}:{})});
}

/** 固定本地身份的完整 locator；摘要不代替授权或精确字段核验。 */
export function localMemoryRef<T>(identity:LocalMemoryIdentity,fieldKey:string,field:MemoryField<T>,id:string,revision:number,p:DurableStoreLimits):DurableReply<MemoryRef> {
  if (![identity.namespace,identity.runId,identity.definitionId,fieldKey,field.codec.id,id].every(v=>key(v,p))||
      !/^[0-9a-f]{64}$/.test(identity.definitionKey)||!time(revision)||!time(field.codec.version)||field.codec.version===0||
      !field.scopes.includes('workflow')) return rejected('PIN_MISMATCH');
  return accepted(Object.freeze({id,revision,scope:Object.freeze({kind:'workflow',id:identity.runId}),fieldKey,
    domainId:identity.definitionId,domainPin:identity.definitionKey,codecId:field.codec.id,codecVersion:field.codec.version,
    location:Object.freeze({kind:'local',runId:identity.runId,definitionId:identity.definitionId})}));
}
export function localMemoryLocator(identity:LocalMemoryIdentity,ref:MemoryRef,p:DurableStoreLimits):DurableReply<string> {
  const tuple={namespace:identity.namespace,securityScope:identity.namespace,scope:ref.scope,domainId:ref.domainId,domainPin:ref.domainPin,
    fieldKey:ref.fieldKey,codecId:ref.codecId,codecVersion:ref.codecVersion,id:ref.id,location:ref.location,localDefKey:identity.definitionKey};
  const encoded=canonicalDurableJson(tuple,p,p.maxRecordBytes);
  return encoded.kind==='accepted'?accepted(createHash('sha256').update('dh-memory-locator-v1\0').update(encoded.value).digest('hex')):encoded;
}

/**
 * T02a 仅接纳直接、当前 workflow 范围的可信确认。
 * 衍生/推断、跨域来源与依赖图尚未接线，必须明确拒绝，不能将候选当成已确认记忆。
 */
export function prepareLocalMemoryEntry<T>(identity:LocalMemoryIdentity,fieldKey:string,field:MemoryField<T>,
  id:string,candidate:MemoryCandidate<T>,now:number,p:DurableStoreLimits):DurableReply<LocalMemoryEntry> {
  try {
    const ref=localMemoryRef(identity,fieldKey,field,id,0,p);
    if (ref.kind!=='accepted') return ref;
    const c=record(candidate,['value','origin','sources','provenance'],['validUntil']);
    if (!c||(c.origin!=='user'&&c.origin!=='authority')||!time(now)) return rejected('SCOPE_DENIED');
    // 先校验不可信数组的规范数据，拒绝代理、访问器、特殊对象和超限封装。
    const sources=canonicalDurableJson(c.sources,p,p.maxRecordBytes);
    if (sources.kind!=='accepted'||sources.value!=='[]') return rejected('SCOPE_DENIED');
    const prov=canonicalDurableJson(c.provenance,p,p.maxRecordBytes);
    if (prov.kind!=='accepted') return prov;
    const parsed:unknown=JSON.parse(prov.value);
    if (!Array.isArray(parsed)||parsed.length!==1) return rejected('SCOPE_DENIED');
    const origin=source(parsed[0],identity,p);
    if (!origin) return rejected('SCOPE_DENIED');
    if (Object.hasOwn(c,'validUntil')&&!time(c.validUntil)) return rejected('CODEC_INVALID');
    const encoded=encodeDurableValue(field.codec,c.value as T,p,p.maxRecordBytes);
    if (encoded.kind!=='accepted') return encoded;
    const typed=decodeDurableValue(field.codec,encoded.value,p,p.maxRecordBytes);
    if (typed.kind!=='accepted') return typed;
    const input:MemoryCandidate<T>=Object.freeze({value:typed.value,origin:c.origin,sources:Object.freeze([]),provenance:Object.freeze([origin]),
      ...(typeof c.validUntil==='number'?{validUntil:c.validUntil}:{})});
    const result=field.confirm(input);
    if (types.isPromise(result)) {void Promise.prototype.then.call(result,undefined,()=>undefined);return rejected('INVALID_DEFINITION');}
    const uncertain=record(result,['kind','code']);
    if (uncertain?.kind==='unknown') return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const reply=record(result,['kind','value']);
    if (!reply||reply.kind!=='accepted') return rejected('SCOPE_DENIED');
    const confirmed=record(reply.value,['value','confirmation']);
    const view=record(confirmed?.confirmation,['status','source'],['confirmedAt']);
    if (!confirmed||!view||(c.origin==='user'?view.status!=='confirmed':view.status!=='observed'&&view.status!=='confirmed')) return rejected('SCOPE_DENIED');
    const evidence=source(view.source,identity,p);
    if (!evidence||JSON.stringify(evidence)!==JSON.stringify(origin)||
        Object.hasOwn(view,'confirmedAt')&&(!time(view.confirmedAt)||view.confirmedAt>now)) return rejected('SCOPE_DENIED');
    // T02a 直接采集不得静默替换候选值。
    const verified=encodeDurableValue(field.codec,confirmed.value as T,p,p.maxRecordBytes);
    if (verified.kind!=='accepted'||verified.value!==encoded.value) return rejected('CODEC_INVALID');
    const retentionUntil=now+field.retentionMs;
    const validUntil=Math.min(retentionUntil,origin.validUntil??retentionUntil,typeof c.validUntil==='number'?c.validUntil:retentionUntil);
    if (!time(retentionUntil)||validUntil<=now) return rejected('SCOPE_DENIED');
    const confirmation:ConfirmationView=Object.freeze({status:view.status as 'confirmed'|'observed',source:evidence,
      ...(typeof view.confirmedAt==='number'?{confirmedAt:view.confirmedAt}:{})});
    return accepted(Object.freeze({ref:ref.value,valueJson:encoded.value,confirmation,provenance:Object.freeze([origin]),retentionUntil,validUntil}));
  } catch {return rejected('CODEC_INVALID');}
}

export function decodeLocalMemoryPayload(text:string,p:DurableStoreLimits):DurableReply<LocalMemoryPayload> {
  if (Buffer.byteLength(text)>p.maxLocalMemoryBytes) return rejected('BOUND_EXCEEDED');
  try {
    const value:unknown=JSON.parse(text);
    const checked=canonicalDurableJson(value,p,p.maxLocalMemoryBytes);
    if (checked.kind!=='accepted') return checked;
    if (checked.value!==text||!value||typeof value!=='object'||Array.isArray(value)) return rejected('STORE_CORRUPT');
    const keys=Object.keys(value);
    if (keys.length>p.maxMemoryRecords||keys.some(k=>!/^[0-9a-f]{64}$/.test(k))) return rejected('STORE_CORRUPT');
    return accepted(value as LocalMemoryPayload);
  } catch {return rejected('STORE_CORRUPT');}
}

/** 读取前核验完整身份、规范 envelope、有效期和 typed codec；没有可信绑定不返回值。 */
export function readLocalMemoryEntry<T>(identity:LocalMemoryIdentity,fieldKey:string,field:MemoryField<T>,
  entry:unknown,expected:MemoryRef,now:number,p:DurableStoreLimits):DurableReply<T> {
  try {
    const v=record(entry,['ref','valueJson','confirmation','provenance','retentionUntil'],['validUntil']);
    if (!v||!time(now)||!time(v.retentionUntil)||v.retentionUntil<=now||typeof v.valueJson!=='string') return rejected('SCOPE_DENIED');
    if (Object.hasOwn(v,'validUntil')&&(!time(v.validUntil)||v.validUntil<=now)) return rejected('SCOPE_DENIED');
    const supplied=canonicalDurableJson(expected,p,p.maxRecordBytes);
    if (supplied.kind!=='accepted') return supplied;
    const ref=localMemoryRef(identity,fieldKey,field,expected.id,expected.revision,p);
    if (ref.kind!=='accepted') return ref;
    const wanted=canonicalDurableJson(ref.value,p,p.maxRecordBytes);
    const stored=canonicalDurableJson(v.ref,p,p.maxRecordBytes);
    if (wanted.kind!=='accepted'||stored.kind!=='accepted'||
        wanted.value!==supplied.value||wanted.value!==stored.value) return rejected('SCOPE_DENIED');
    const confirmation=record(v.confirmation,['status','source'],['confirmedAt']);
    if (!confirmation||(confirmation.status!=='confirmed'&&confirmation.status!=='observed')) return rejected('SCOPE_DENIED');
    const origin=source(confirmation.source,identity,p);
    if (!origin||origin.validUntil!==undefined&&origin.validUntil<=now||
        Object.hasOwn(confirmation,'confirmedAt')&&(!time(confirmation.confirmedAt)||confirmation.confirmedAt>now)) return rejected('SCOPE_DENIED');
    const provenance=canonicalDurableJson(v.provenance,p,p.maxRecordBytes);
    const exact=canonicalDurableJson([origin],p,p.maxRecordBytes);
    if (provenance.kind!=='accepted'||exact.kind!=='accepted'||provenance.value!==exact.value) return rejected('SCOPE_DENIED');
    return decodeDurableValue(field.codec,v.valueJson,p,p.maxRecordBytes);
  } catch {return rejected('CODEC_INVALID');}
}
