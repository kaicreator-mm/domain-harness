import { createHash } from 'node:crypto';
import { types } from 'node:util';
import { accepted, rejected } from './durable-contract.js';
import type { ConfirmationView, DurableReply, DurableStoreLimits, MemoryCandidate, MemoryField, MemoryRef, MemoryMetadata, MemoryQuery, MemoryScope, MemoryDomain, SourceReference } from './durable-contract.js';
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
  readonly sources?:readonly MemoryRef[];
  readonly retired:readonly string[];
  readonly origin:MemoryCandidate<unknown>['origin'];
  readonly confirmation:ConfirmationView;
  readonly provenance:readonly SourceReference[];
  readonly retentionUntil:number;
  readonly validUntil?:number;
}
/** 撤销后保留最小身份记录；不保留值或原始来源。 */
export interface MemoryTombstone {
  readonly ref:MemoryRef;
  readonly status:'revoked'|'invalidated';
  readonly retired:readonly string[];
  readonly retentionUntil:number;
}
export type LocalMemoryPayload=Readonly<Record<string,LocalMemoryEntry|MemoryTombstone>>;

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
function source(v:unknown,expected:MemoryScope|undefined,p:DurableStoreLimits):SourceReference|undefined {
  const s=record(v,['sourceId','revision','scope'],['validUntil']);
  if (!s||!key(s.sourceId,p)||!key(s.revision,p)) return undefined;
  const scope=record(s.scope,['kind','id']);
  if (!scope||!key(scope.id,p)||typeof scope.kind!=='string'||!['step','workflow','task','session','user','app'].includes(scope.kind)||expected&&(scope.kind!==expected.kind||scope.id!==expected.id)) return undefined;
  if (Object.hasOwn(s,'validUntil')&&!time(s.validUntil)) return undefined;
  return Object.freeze({sourceId:s.sourceId,revision:s.revision,scope:Object.freeze({kind:scope.kind as MemoryScope['kind'],id:scope.id}),
    ...(typeof s.validUntil==='number'?{validUntil:s.validUntil}:{})});
}

/** 仅保留精确事实的不可逆摘要；同一来源的其他业务值不因单条撤销而自动失效。 */
export function memoryFactDigest(view:Pick<MemoryMetadata,'ref'|'provenance'>,valueJson:string,p:DurableStoreLimits):DurableReply<string> {
  const origin=view.provenance[0];
  if (!origin) return rejected('STORE_CORRUPT');
  const ref=view.ref;
  const identity=canonicalDurableJson({domainId:ref.domainId,domainPin:ref.domainPin,fieldKey:ref.fieldKey,codecId:ref.codecId,
    codecVersion:ref.codecVersion,scope:ref.scope,sourceId:origin.sourceId,sourceRevision:origin.revision},p,p.maxRecordBytes);
  return identity.kind==='accepted'?accepted(createHash('sha256').update('dh-memory-fact-v1\0').update(identity.value).update('\0').update(valueJson).digest('hex')):identity;
}
export function memoryRetiredDigests(value:unknown,p:DurableStoreLimits):DurableReply<readonly string[]> {
  if (!Array.isArray(value)||value.length>p.maxJsonItems||value.length>Math.floor(p.maxRecordBytes/67)) return rejected('STORE_CORRUPT');
  const result:string[]=[];
  for (const item of value as unknown[]) {
    if (typeof item!=='string'||!/^[0-9a-f]{64}$/.test(item)||(result.length>0&&result[result.length-1]!>=item)) return rejected('STORE_CORRUPT');
    result.push(item);
  }
  return accepted(Object.freeze(result));
}
export function retireMemoryFact(history:readonly string[],digest:string,p:DurableStoreLimits):DurableReply<readonly string[]> {
  return memoryRetiredDigests([...new Set([...history,digest])].sort(),p);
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
  const ref=localMemoryRef(identity,fieldKey,field,id,0,p);
  if (ref.kind!=='accepted') return ref;
  return prepareDirectMemoryEntry(ref.value,field,candidate,now,p);
}

/** 按来源引用顺序合并真实来源证明；菱形图共享祖先只保留一份证明。 */
export function mergeMemoryProvenance(views:readonly MemoryMetadata[],p:DurableStoreLimits):DurableReply<readonly SourceReference[]> {
  const result:SourceReference[]=[],seen=new Set<string>();
  for (const view of views) for (const item of view.provenance) {
    const encoded=canonicalDurableJson(item,p,p.maxRecordBytes);
    if (encoded.kind!=='accepted') return encoded;
    if (seen.has(encoded.value)) continue;
    if (result.length>=p.maxDependencyVertices) return rejected('BOUND_EXCEEDED');
    seen.add(encoded.value);result.push(item);
  }
  return accepted(Object.freeze(result));
}

/** 本地和共享直接记录共用候选、确认、来源及 Codec 验证。 */
export function prepareDirectMemoryEntry<T>(ref:MemoryRef,field:MemoryField<T>,
  candidate:MemoryCandidate<T>,now:number,p:DurableStoreLimits,dependencies?:readonly Readonly<{ref:MemoryRef;view:MemoryMetadata}>[]):DurableReply<LocalMemoryEntry> {
  try {
    const c=record(candidate,['value','origin','sources','provenance'],['validUntil']);
    if (!c||(dependencies?c.origin!=='derived':c.origin!=='user'&&c.origin!=='authority')||!time(now)) return rejected('SCOPE_DENIED');
    // 先校验不可信数组的规范数据，拒绝代理、访问器、特殊对象和超限封装。
    const sources=canonicalDurableJson(c.sources,p,p.maxRecordBytes);
    const expectedSources=canonicalDurableJson(dependencies?dependencies.map(d=>d.ref):[],p,p.maxRecordBytes);
    if (sources.kind!=='accepted'||expectedSources.kind!=='accepted'||sources.value!==expectedSources.value) return rejected('SCOPE_DENIED');
    const prov=canonicalDurableJson(c.provenance,p,p.maxRecordBytes);
    if (prov.kind!=='accepted') return prov;
    const parsed:unknown=JSON.parse(prov.value);
    if (!Array.isArray(parsed)||parsed.length<1||parsed.length>p.maxDependencyVertices||!dependencies&&parsed.length!==1) return rejected('SCOPE_DENIED');
    const provenance:SourceReference[]=[];
    for (const item of parsed as unknown[]) {
      const valid=source(item,dependencies?undefined:ref.scope,p);
      if (!valid) return rejected('SCOPE_DENIED');
      provenance.push(valid);
    }
    const origin=provenance[0]!;
    if (dependencies) {
      const inherited=mergeMemoryProvenance(dependencies.map(d=>d.view),p);
      if (inherited.kind!=='accepted') return inherited;
      const exact=canonicalDurableJson(inherited.value,p,p.maxRecordBytes);
      if (exact.kind!=='accepted'||exact.value!==prov.value) return rejected('SCOPE_DENIED');
    }
    if (Object.hasOwn(c,'validUntil')&&!time(c.validUntil)) return rejected('CODEC_INVALID');
    const encoded=encodeDurableValue(field.codec,c.value as T,p,p.maxRecordBytes);
    if (encoded.kind!=='accepted') return encoded;
    const typed=decodeDurableValue(field.codec,encoded.value,p,p.maxRecordBytes);
    if (typed.kind!=='accepted') return typed;
    const input:MemoryCandidate<T>=Object.freeze({value:typed.value,origin:c.origin as MemoryCandidate<T>['origin'],sources:Object.freeze(dependencies?dependencies.map(d=>d.ref):[]),provenance:Object.freeze(provenance),
      ...(typeof c.validUntil==='number'?{validUntil:c.validUntil}:{})});
    const result=field.confirm(input);
    if (types.isPromise(result)) {void Promise.prototype.then.call(result,undefined,()=>undefined);return rejected('INVALID_DEFINITION');}
    const uncertain=record(result,['kind','code']);
    if (uncertain?.kind==='unknown') return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const reply=record(result,['kind','value']);
    if (!reply||reply.kind!=='accepted') return rejected('SCOPE_DENIED');
    const confirmed=record(reply.value,['value','confirmation']);
    const view=record(confirmed?.confirmation,['status','source'],['confirmedAt']);
    if (!confirmed||!view||(dependencies?view.status!=='derived':c.origin==='user'?view.status!=='confirmed':view.status!=='observed'&&view.status!=='confirmed')) return rejected('SCOPE_DENIED');
    const evidence=source(view.source,origin.scope,p);
    if (!evidence||JSON.stringify(evidence)!==JSON.stringify(origin)||
        Object.hasOwn(view,'confirmedAt')&&(!time(view.confirmedAt)||view.confirmedAt>now)) return rejected('SCOPE_DENIED');
    // T02a 直接采集不得静默替换候选值。
    const verified=encodeDurableValue(field.codec,confirmed.value as T,p,p.maxRecordBytes);
    if (verified.kind!=='accepted'||verified.value!==encoded.value) return rejected('CODEC_INVALID');
    const retentionUntil=now+field.retentionMs;
    let validUntil=Math.min(retentionUntil,typeof c.validUntil==='number'?c.validUntil:retentionUntil);
    for(const item of provenance) validUntil=Math.min(validUntil,item.validUntil??retentionUntil);
    for(const item of dependencies??[]) validUntil=Math.min(validUntil,memoryExpiry(item.view));
    if (!time(retentionUntil)||validUntil<=now) return rejected('SCOPE_DENIED');
    const confirmation:ConfirmationView=Object.freeze({status:view.status as 'confirmed'|'observed'|'derived',source:evidence,
      confirmedAt:now});
    return accepted(Object.freeze({ref,valueJson:encoded.value,retired:Object.freeze([]),origin:c.origin as MemoryCandidate<T>['origin'],confirmation,provenance:Object.freeze(provenance),retentionUntil,validUntil}));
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
    if (keys.length>p.maxJsonItems||keys.some(k=>!/^[0-9a-f]{64}$/.test(k))) return rejected('STORE_CORRUPT');
    return accepted(value as LocalMemoryPayload);
  } catch {return rejected('STORE_CORRUPT');}
}

/** 元数据和业务值使用同一身份与来源校验，元数据路径不调用业务值解码器。 */
export function inspectLocalMemoryEntry<T>(identity:LocalMemoryIdentity,fieldKey:string,field:MemoryField<T>,
  entry:unknown,expected:MemoryRef,p:DurableStoreLimits):DurableReply<MemoryMetadata> {
  const supplied=canonicalDurableJson(expected,p,p.maxRecordBytes);
  if (supplied.kind!=='accepted') return supplied;
  const ref=localMemoryRef(identity,fieldKey,field,expected.id,expected.revision,p);
  if (ref.kind!=='accepted') return ref;
  return inspectDirectMemoryEntry(entry,expected,ref.value,p,true);
}

/** 统一直接记录 envelope 验证。调用者必须先用实际可信声明构造 ref。 */
export function inspectDirectMemoryEntry(entry:unknown,expected:MemoryRef,ref:MemoryRef,p:DurableStoreLimits,allowDerived=false):DurableReply<MemoryMetadata> {
  try {
    const tombstone=record(entry,['ref','status','retentionUntil','retired']);
    if (tombstone?.status==='revoked'||tombstone?.status==='invalidated') {
      if (!time(tombstone.retentionUntil)||memoryRetiredDigests(tombstone.retired,p).kind!=='accepted') return rejected('STORE_CORRUPT');
      const a=canonicalDurableJson(expected,p,p.maxRecordBytes);
      const b=canonicalDurableJson(ref,p,p.maxRecordBytes);
      const c=canonicalDurableJson(tombstone.ref,p,p.maxRecordBytes);
      if (a.kind!=='accepted'||b.kind!=='accepted'||c.kind!=='accepted'||a.value!==b.value||b.value!==c.value) return rejected('SCOPE_DENIED');
      return accepted(Object.freeze({ref,status:tombstone.status,provenance:Object.freeze([]),confirmations:Object.freeze([]),
        retentionUntil:tombstone.retentionUntil}));
    }
    const v=record(entry,['ref','valueJson','origin','confirmation','provenance','retentionUntil','retired'],['validUntil','sources']);
    if (!v||memoryRetiredDigests(v.retired,p).kind!=='accepted'||!time(v.retentionUntil)||typeof v.valueJson!=='string'||Buffer.byteLength(v.valueJson)>p.maxRecordBytes) return rejected('STORE_CORRUPT');
    if (Object.hasOwn(v,'validUntil')&&(!time(v.validUntil)||v.validUntil>v.retentionUntil)) return rejected('STORE_CORRUPT');
    const supplied=canonicalDurableJson(expected,p,p.maxRecordBytes);
    if (supplied.kind!=='accepted') return supplied;
    const wanted=canonicalDurableJson(ref,p,p.maxRecordBytes);
    const stored=canonicalDurableJson(v.ref,p,p.maxRecordBytes);
    if (wanted.kind!=='accepted'||stored.kind!=='accepted'||wanted.value!==supplied.value||wanted.value!==stored.value) return rejected('SCOPE_DENIED');
    const confirmation=record(v.confirmation,['status','source'],['confirmedAt']);
    if (!confirmation||(confirmation.status!=='confirmed'&&confirmation.status!=='observed'&&!(allowDerived&&confirmation.status==='derived'))) return rejected('STORE_CORRUPT');
    if (Object.hasOwn(v,'sources')&&confirmation.status!=='derived') return rejected('STORE_CORRUPT');
    if (confirmation.status==='derived'?v.origin!=='derived':confirmation.status==='observed'?v.origin!=='authority':v.origin!=='user'&&v.origin!=='authority') return rejected('STORE_CORRUPT');
    const origin=source(confirmation.source,confirmation.status==='derived'?undefined:ref.scope,p);
    if (!origin||Object.hasOwn(confirmation,'confirmedAt')&&(!time(confirmation.confirmedAt)||confirmation.confirmedAt>=v.retentionUntil)) return rejected('STORE_CORRUPT');
    if (origin.validUntil!==undefined&&(v.validUntil===undefined||Number(v.validUntil)>origin.validUntil)) return rejected('STORE_CORRUPT');
    const provenance:SourceReference[]=[];
    if (!Array.isArray(v.provenance)||v.provenance.length<1||v.provenance.length>p.maxDependencyVertices||
        confirmation.status!=='derived'&&v.provenance.length!==1) return rejected('STORE_CORRUPT');
    const seen=new Set<string>();
    for(const item of v.provenance as unknown[]){
      const actual=source(item,confirmation.status==='derived'?undefined:ref.scope,p);
      if (!actual||actual.validUntil!==undefined&&(v.validUntil===undefined||Number(v.validUntil)>actual.validUntil)) return rejected('STORE_CORRUPT');
      const encoded=canonicalDurableJson(actual,p,p.maxRecordBytes);
      if (encoded.kind!=='accepted'||seen.has(encoded.value)) return rejected('STORE_CORRUPT');
      seen.add(encoded.value);provenance.push(actual);
    }
    if (JSON.stringify(provenance[0])!==JSON.stringify(origin)) return rejected('STORE_CORRUPT');
    const retired=memoryRetiredDigests(v.retired,p);
    if (retired.kind!=='accepted') return retired;
    const current=memoryFactDigest({ref,provenance:[origin]},v.valueJson,p);
    if (current.kind!=='accepted') return current;
    if (retired.value.includes(current.value)||confirmation.status==='derived'&&retired.value.length!==0) return rejected('STORE_CORRUPT');
    const view:ConfirmationView=Object.freeze({status:confirmation.status,source:origin,
      ...(typeof confirmation.confirmedAt==='number'?{confirmedAt:confirmation.confirmedAt}:{})});
    return accepted(Object.freeze({ref,status:view.status,provenance:Object.freeze(provenance),confirmations:Object.freeze([view]),
      retentionUntil:v.retentionUntil,...(typeof v.validUntil==='number'?{validUntil:v.validUntil}:{})}));
  } catch {return rejected('CODEC_INVALID');}
}

export function memoryExpiry(v:MemoryMetadata):number {
  return Math.min(v.retentionUntil,v.validUntil??v.retentionUntil);
}
export function currentLocalMemory(v:MemoryMetadata,now:number):boolean {
  return (v.status==='confirmed'||v.status==='observed'||v.status==='derived')&&time(now)&&memoryExpiry(v)>now&&v.confirmations.every(c=>c.confirmedAt===undefined||c.confirmedAt<=now);
}

/** 读取前核验完整身份、规范 envelope、有效期和 typed codec；没有可信绑定不返回值。 */
export function readLocalMemoryEntry<T>(identity:LocalMemoryIdentity,fieldKey:string,field:MemoryField<T>,
  entry:unknown,expected:MemoryRef,now:number,p:DurableStoreLimits):DurableReply<T> {
  const view=inspectLocalMemoryEntry(identity,fieldKey,field,entry,expected,p);
  if (view.kind!=='accepted') return view;
  if (!currentLocalMemory(view.value,now)||view.value.status==='derived') return rejected('SCOPE_DENIED');
  const stored=entry as LocalMemoryEntry;
  return revalidateMemoryValue(field,view.value,stored.origin,stored.valueJson,[],now,p);
}

/** 查询仅接受冻结合同的四个字段；游标不授权任何后续读取。 */
export function snapshotLocalMemoryQuery(request:MemoryQuery,runId:string,p:DurableStoreLimits):DurableReply<MemoryQuery> {
  const q=record(request,['scope','limit','maxExamined'],['cursor']);
  if (!q) return rejected('INVALID_DEFINITION');
  const scope=record(q.scope,['kind','id']);
  if (!scope||scope.kind!=='workflow'||scope.id!==runId) return rejected('SCOPE_DENIED');
  if (!time(q.limit)||!time(q.maxExamined)||q.limit<1||q.maxExamined<q.limit||
      q.limit>p.maxReturnItems||q.maxExamined>p.maxExaminedItems) return rejected('BOUND_EXCEEDED');
  if (Object.hasOwn(q,'cursor')&&!key(q.cursor,p)) return rejected('SCOPE_DENIED');
  return accepted(Object.freeze({scope:Object.freeze({kind:'workflow',id:runId}),limit:q.limit,maxExamined:q.maxExamined,
    ...(typeof q.cursor==='string'?{cursor:q.cursor}:{})}));
}

/** 共享查询只接收已注册字段允许的直接共享作用域；授权仍由存储层验证。 */
export function snapshotSharedMemoryQuery(request:MemoryQuery,p:DurableStoreLimits):DurableReply<MemoryQuery> {
  const q=record(request,['scope','limit','maxExamined'],['cursor']);
  if (!q) return rejected('INVALID_DEFINITION');
  const scope=record(q.scope,['kind','id']);
  if (!scope||!key(scope.id,p)||(scope.kind!=='app'&&scope.kind!=='user'&&scope.kind!=='session'&&scope.kind!=='task')) return rejected('SCOPE_DENIED');
  if (!time(q.limit)||!time(q.maxExamined)||q.limit<1||q.maxExamined<q.limit||
      q.limit>p.maxReturnItems||q.maxExamined>p.maxExaminedItems) return rejected('BOUND_EXCEEDED');
  if (Object.hasOwn(q,'cursor')&&!key(q.cursor,p)) return rejected('SCOPE_DENIED');
  return accepted(Object.freeze({scope:Object.freeze({kind:scope.kind,id:scope.id}),limit:q.limit,maxExamined:q.maxExamined,
    ...(typeof q.cursor==='string'?{cursor:q.cursor}:{})}));
}

/** 共享逻辑 owner 包括 task/app/user/session；task 成员资格由当前受信 Host 策略核验，不把 task ID 当作 Run ID。 */
export function sharedMemoryRef<M extends object,K extends keyof M & string>(namespace:string,domain:MemoryDomain<M>,
  fieldKey:K,scope:MemoryScope,id:string,revision:number,p:DurableStoreLimits):DurableReply<MemoryRef> {
  const s=record(scope,['kind','id']);
  if (!s||!key(s.id,p)||(s.kind!=='app'&&s.kind!=='user'&&s.kind!=='session'&&s.kind!=='task')||
      s.kind==='app'&&s.id!==namespace||!Object.hasOwn(domain.fields,fieldKey)) return rejected('SCOPE_DENIED');
  const field=domain.fields[fieldKey];
  if (![namespace,domain.id,domain.pin,fieldKey,field.codec.id,id].every(v=>key(v,p))||
      !time(revision)||!time(field.codec.version)||field.codec.version===0||!field.scopes.includes(s.kind)) return rejected('PIN_MISMATCH');
  return accepted(Object.freeze({id,revision,scope:Object.freeze({kind:s.kind,id:s.id}),fieldKey,
    domainId:domain.id,domainPin:domain.pin,codecId:field.codec.id,codecVersion:field.codec.version,location:Object.freeze({kind:'shared' as const})}));
}
export function sharedMemoryLocator(namespace:string,ref:MemoryRef,p:DurableStoreLimits):DurableReply<string> {
  const tuple={namespace,securityScope:namespace,scope:ref.scope,domainId:ref.domainId,domainPin:ref.domainPin,
    fieldKey:ref.fieldKey,codecId:ref.codecId,codecVersion:ref.codecVersion,id:ref.id,location:ref.location};
  const encoded=canonicalDurableJson(tuple,p,p.maxRecordBytes);
  return encoded.kind==='accepted'?accepted(createHash('sha256').update('dh-memory-locator-v1\0').update(encoded.value).digest('hex')):encoded;
}

/** 接纳有限唯一来源引用；实际领域、权限与图闭包在存储事务中核验。 */
export function derivedMemorySources<T>(candidate:MemoryCandidate<T>,p:DurableStoreLimits):DurableReply<readonly MemoryRef[]> {
  const c=record(candidate,['value','origin','sources','provenance'],['validUntil']);
  if (!c) return rejected('CODEC_INVALID');
  if (c.origin!=='derived') return accepted(Object.freeze([]));
  const sources=canonicalDurableJson(c.sources,p,p.maxRecordBytes);
  if (sources.kind!=='accepted') return sources;
  const parsed:unknown=JSON.parse(sources.value);
  if (!Array.isArray(parsed)||parsed.length<1||parsed.length>Math.min(p.maxDependencyEdges,p.maxDependencyVertices-1)) return rejected('BOUND_EXCEEDED');
  const refs:MemoryRef[]=[],ids=new Set<string>();
  for (const item of parsed as unknown[]) {
    const ref=record(item,['id','revision','scope','fieldKey','domainId','domainPin','codecId','codecVersion','location']);
    if (!ref||!key(ref.id,p)||!time(ref.revision)||ids.has(ref.id)) return rejected('SCOPE_DENIED');
    ids.add(ref.id);refs.push(item as MemoryRef);
  }
  return accepted(Object.freeze(refs));
}

/** 当前业务值使用必须再次经过受信字段确认；只核验、不续期、不替换已存储值。 */
export function revalidateMemoryValue<T>(field:MemoryField<T>,view:MemoryMetadata,origin:MemoryCandidate<T>['origin'],
  valueJson:string,sources:readonly MemoryRef[],now:number,p:DurableStoreLimits):DurableReply<T> {
  if (!currentLocalMemory(view,now)) return rejected('SCOPE_DENIED');
  const typed=decodeDurableValue(field.codec,valueJson,p,p.maxRecordBytes);
  if (typed.kind!=='accepted') return typed;
  try {
    const result=field.confirm(Object.freeze({value:typed.value,origin,sources:Object.freeze([...sources]),provenance:view.provenance,
      ...(view.validUntil===undefined?{}:{validUntil:view.validUntil})}));
    if (types.isPromise(result)) {void Promise.prototype.then.call(result,undefined,()=>undefined);return rejected('INVALID_DEFINITION');}
    const uncertain=record(result,['kind','code']);
    if (uncertain?.kind==='unknown') return {kind:'unknown',code:'PROVIDER_UNKNOWN'};
    const reply=record(result,['kind','value']);
    if (!reply||reply.kind!=='accepted') return rejected('SCOPE_DENIED');
    const confirmed=record(reply.value,['value','confirmation']);
    const c=record(confirmed?.confirmation,['status','source'],['confirmedAt']);
    if (!confirmed||!c||c.status!==view.status||Object.hasOwn(c,'confirmedAt')&&(!time(c.confirmedAt)||c.confirmedAt>now)) return rejected('SCOPE_DENIED');
    const evidence=source(c.source,view.provenance[0]?.scope,p);
    if (!evidence||JSON.stringify(evidence)!==JSON.stringify(view.provenance[0])) return rejected('SCOPE_DENIED');
    const encoded=encodeDurableValue(field.codec,confirmed.value as T,p,p.maxRecordBytes);
    if (encoded.kind!=='accepted'||encoded.value!==valueJson) return rejected('CODEC_INVALID');
    // 回调可持有已解码对象；最终重新解码防止返回被回调原地修改的对象。
    return decodeDurableValue(field.codec,valueJson,p,p.maxRecordBytes);
  } catch {return rejected('CODEC_INVALID');}
}
