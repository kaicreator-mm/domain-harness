import { createHash } from 'node:crypto';
import { constants } from 'node:buffer';
import { types } from 'node:util';
import { slotDeclarations } from './workflow-slots.js';
import { capabilityData } from './workflow-capabilities.js';
import type { WorkflowSlot } from './workflow-slots.js';
import type { WorkflowCapability, WorkflowRegionDefinition } from './workflow-region-contract.js';
import type { StandardJsonValue } from './standard-files.js';
import { accepted, rejected, snapshotDefinitionPin, definitionPinDigest, resolveDurableLimits, defaultDurableStoreLimits } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, DurableValueCodec, DefinitionPin, PersistentSlot, DurableDeclarationRegistry, DurableWorkflowDefinition, MemoryDomain, WaitSource } from './durable-contract.js';

type Bounds = Pick<DurableStoreLimits, 'maxDepth' | 'maxJsonItems' | 'maxKeyBytes'>;
type Work = { readonly kind: 'value'; readonly value: unknown; readonly depth: number } |
  { readonly kind: 'text'; readonly text: string } | { readonly kind: 'exit'; readonly value: object };
const forbidden = new Set(['__proto__', 'prototype', 'constructor']);

/** 规范 JSON 采用显式工作栈；拒绝隐式类型转换、访问器、循环以及无界展开。 */
export function canonicalDurableJson(value: unknown, bounds: Bounds, maxBytes: number): DurableReply<string> {
  if (maxBytes > constants.MAX_LENGTH || ![bounds.maxDepth, bounds.maxJsonItems, bounds.maxKeyBytes, maxBytes].every(n => Number.isSafeInteger(n) && n > 0)) {
    return rejected('BOUND_EXCEEDED');
  }
  const pending: Work[] = [{ kind: 'value', value, depth: 0 }];
  const ancestors = new Set<object>();
  const parts: string[] = [];
  let bytes = 0;
  let visited = 0;
  let scheduled = 1;
  const append = (s: string): boolean => {
    const n = Buffer.byteLength(s);
    if (n > maxBytes - bytes) return false;
    bytes += n;
    if (bytes > constants.MAX_STRING_LENGTH) return false;
    parts.push(s);
    return true;
  };
  while (pending.length) {
    const work = pending.pop();
    if (!work) return rejected('CODEC_INVALID');
    if (work.kind === 'exit') { ancestors.delete(work.value); continue; }
    if (work.kind === 'text') {
      if (!append(work.text)) return rejected('BOUND_EXCEEDED');
      continue;
    }
    if (++visited > bounds.maxJsonItems || work.depth > bounds.maxDepth) return rejected('BOUND_EXCEEDED');
    const v = work.value;
    if (v === null || typeof v === 'boolean' || typeof v === 'number' || typeof v === 'string') {
      if (typeof v === 'number' && (!Number.isFinite(v) || Object.is(v, -0))) return rejected('CODEC_INVALID');
      if (typeof v === 'string' && Buffer.byteLength(v) > maxBytes - bytes) return rejected('BOUND_EXCEEDED');
      if (!append(JSON.stringify(v))) return rejected('BOUND_EXCEEDED');
      continue;
    }
    if (typeof v !== 'object' || v === null || types.isProxy(v) || ancestors.has(v)) return rejected('CODEC_INVALID');
    const array = Array.isArray(v);
    const proto: unknown = Object.getPrototypeOf(v);
    if (array ? proto !== Array.prototype : proto !== Object.prototype && proto !== null) return rejected('CODEC_INVALID');
    const all = Reflect.ownKeys(v);
    if (all.length > bounds.maxJsonItems - visited + (array ? 1 : 0)) return rejected('BOUND_EXCEEDED');
    if (all.some(k => typeof k !== 'string')) return rejected('CODEC_INVALID');
    if (array && (v as unknown[]).length > bounds.maxJsonItems - visited) return rejected('BOUND_EXCEEDED');
    const names = array ? Array.from({ length: (v as unknown[]).length }, (_, i) => String(i)) : (all as string[]).sort();
    if (array && (all.length !== names.length + 1 || names.length > bounds.maxJsonItems - visited)) return rejected('CODEC_INVALID');
    if (names.length > bounds.maxJsonItems - scheduled) return rejected('BOUND_EXCEEDED');
    scheduled += names.length;
    if (!append(array ? '[' : '{')) return rejected('BOUND_EXCEEDED');
    ancestors.add(v);
    pending.push({ kind: 'exit', value: v }, { kind: 'text', text: array ? ']' : '}' });
    for (let i = names.length - 1; i >= 0; i--) {
      const key = names[i];
      if (key === undefined || forbidden.has(key)) return rejected('CODEC_INVALID');
      if (Buffer.byteLength(key) > bounds.maxKeyBytes) return rejected('BOUND_EXCEEDED');
      const d = Object.getOwnPropertyDescriptor(v, key);
      if (!d || !('value' in d) || !d.enumerable) return rejected('CODEC_INVALID');
      pending.push({ kind: 'value', value: d.value, depth: work.depth + 1 });
      if (!array) pending.push({ kind: 'text', text: JSON.stringify(key) + ':' });
      if (i > 0) pending.push({ kind: 'text', text: ',' });
    }
  }
  return accepted(parts.join(''));
}

export function encodeDurableValue<T>(codec: DurableValueCodec<T>, value: T, bounds: Bounds, maxBytes: number): DurableReply<string> {
  try { return canonicalDurableJson(codec.encode(value), bounds, maxBytes); }
  catch { return rejected('CODEC_INVALID'); }
}

export function decodeDurableValue<T>(codec: DurableValueCodec<T>, text: string, bounds: Bounds, maxBytes: number): DurableReply<T> {
  if (typeof text !== 'string' || Buffer.byteLength(text) > maxBytes) return rejected('BOUND_EXCEEDED');
  try {
    const parsed: unknown = JSON.parse(text);
    const canonical = canonicalDurableJson(parsed, bounds, maxBytes);
    if (canonical.kind !== 'accepted' || canonical.value !== text) return rejected('CODEC_INVALID');
    const result = codec.decode(parsed as StandardJsonValue);
    if (result.kind !== 'accepted') return rejected('CODEC_INVALID');
    const encoded = encodeDurableValue(codec, result.value, bounds, maxBytes);
    return encoded.kind === 'accepted' && encoded.value === text ? result : rejected('CODEC_INVALID');
  } catch { return rejected('CODEC_INVALID'); }
}

export function durableDigest(text: string): string {
  return createHash('sha256').update(text).digest('hex');
}

type DeclarationKind = 'child' | 'actor' | 'region' | 'slot' | 'wait' | 'memory' | 'operation';

interface ManifestEntry {
  readonly kind: DeclarationKind;
  readonly key: string;
  readonly original: object;
  readonly childDefinition?: object;
  readonly descriptor: StandardJsonValue;
  readonly unchanged: () => boolean;
}
interface ManifestSnapshot {
  readonly entries: readonly ManifestEntry[];
  readonly digest: string;
}
const issuedManifests = new WeakMap<DurableRebindManifest, ManifestSnapshot>();
const issueManifest = Symbol('durable-manifest');
const declarationBounds = Object.freeze({maxDepth:0x7fffffff,maxJsonItems:0x7fffffff,maxKeyBytes:0x7fffffff});
const invalidManifest = (): never => { throw Error('DH_DURABLE_INVALID_DEFINITION'); };

/** 读取受信声明自身的普通数据属性；身份和数据快照分别保留。 */
function ownRecord(value: unknown): Readonly<Record<string, unknown>> {
  if (!value || typeof value !== 'object' || types.isProxy(value)) return invalidManifest();
  const proto: unknown = Object.getPrototypeOf(value);
  if (proto !== Object.prototype && proto !== null) return invalidManifest();
  const out: Record<string, unknown> = Object.create(null) as Record<string, unknown>;
  for (const key of Reflect.ownKeys(value)) {
    if (typeof key !== 'string' || forbidden.has(key)) return invalidManifest();
    const d = Object.getOwnPropertyDescriptor(value, key);
    if (!d || !('value' in d) || !d.enumerable) return invalidManifest();
    out[key] = d.value;
  }
  return Object.freeze(out);
}
function nonempty(value: unknown): string {
  if (typeof value !== 'string' || !value.trim() || value.includes('\0')) return invalidManifest();
  return value;
}
function positive(value: unknown): number {
  if (typeof value !== 'number' || !Number.isSafeInteger(value) || value <= 0 || value > 0x7fffffff) return invalidManifest();
  return value;
}
function syncCallback(value: unknown): void {
  if (typeof value !== 'function' || types.isAsyncFunction(value) || types.isProxy(value)) invalidManifest();
}
function callback(value: unknown): void {
  if (typeof value !== 'function' || types.isProxy(value)) invalidManifest();
}
function snapshotOwn(value: object, checks: (() => boolean)[]): Readonly<Record<string, unknown>> {
  const before = ownRecord(value);
  const keys = Object.keys(before).sort();
  checks.push(() => {
    const after = ownRecord(value);
    return Object.keys(after).length === keys.length && keys.every(k => Object.hasOwn(after,k) && Object.is(before[k],after[k]));
  });
  return before;
}
function snapshotArray(value: unknown, checks: (() => boolean)[]): readonly unknown[] {
  if (!Array.isArray(value) || types.isProxy(value) || Object.getPrototypeOf(value) !== Array.prototype) return invalidManifest();
  const out: unknown[] = [];
  if (Reflect.ownKeys(value).length !== value.length + 1) return invalidManifest();
  for (let i=0;i<value.length;i++) {
    const d=Object.getOwnPropertyDescriptor(value,String(i));
    if (!d || !('value' in d) || !d.enumerable) return invalidManifest();
    out.push(d.value);
  }
  checks.push(() => {
    if (value.length!==out.length || Reflect.ownKeys(value).length!==out.length+1) return false;
    return out.every((v,i)=>{
      const d=Object.getOwnPropertyDescriptor(value,String(i));
      return !!d && 'value' in d && d.enumerable===true && Object.is(v,d.value);
    });
  });
  return Object.freeze(out);
}
function codecDescriptor(value: unknown, checks: (() => boolean)[]): StandardJsonValue {
  if (!value || typeof value!=='object') return invalidManifest();
  const c=snapshotOwn(value,checks);
  syncCallback(c.encode);syncCallback(c.decode);
  return Object.freeze({id:nonempty(c.id),version:positive(c.version)});
}
function pinDescriptor(value: unknown, checks: (() => boolean)[]): StandardJsonValue {
  if (!value || typeof value!=='object') return invalidManifest();
  snapshotOwn(value,checks);
  const p=snapshotDefinitionPin(value as DefinitionPin,0x7fffffff);
  if (p.kind!=='accepted') return invalidManifest();
  return Object.freeze({...p.value});
}
function declarationJson(value: unknown, checks: (() => boolean)[]): StandardJsonValue {
  const encoded=canonicalDurableJson(value,declarationBounds,constants.MAX_STRING_LENGTH);
  if (encoded.kind!=='accepted') return invalidManifest();
  checks.push(()=>{
    const current=canonicalDurableJson(value,declarationBounds,constants.MAX_STRING_LENGTH);
    return current.kind==='accepted' && current.value===encoded.value;
  });
  return JSON.parse(encoded.value) as StandardJsonValue;
}
function recordDescriptor(value: unknown, checks: (() => boolean)[]): StandardJsonValue {
  if (!value || typeof value!=='object') return invalidManifest();
  const fields=snapshotOwn(value,checks);
  return Object.freeze(Object.keys(fields).sort().map(key=>{
    const field=fields[key];
    if (!field || typeof field!=='object') return invalidManifest();
    const f=snapshotOwn(field,checks);
    syncCallback(f.confirm);
    const scopes=snapshotArray(f.scopes,checks).map(nonempty);
    if (scopes.length===0 || new Set(scopes).size!==scopes.length ||
      scopes.some(s=>!['step','workflow','task','session','user','app'].includes(s))) return invalidManifest();
    return Object.freeze({key:nonempty(key),codec:codecDescriptor(f.codec,checks),
      scopes:Object.freeze([...scopes].sort()),maxEntries:positive(f.maxEntries),retentionMs:positive(f.retentionMs)});
  }));
}

function manifestEntry(kind: DeclarationKind, original: object, childDefinition?: object): ManifestEntry {
  const checks: (() => boolean)[]=[];
  const v=snapshotOwn(original,checks);
  let key:string;
  let descriptor:StandardJsonValue;
  if (kind==='memory') {
    key=nonempty(v.id);
    descriptor={id:key,pin:nonempty(v.pin),fields:recordDescriptor(v.fields,checks)};
  } else if (kind==='wait') {
    key=nonempty(v.id);callback(v.verify);
    descriptor={id:key,pin:nonempty(v.pin),codec:codecDescriptor(v.codec,checks)};
  } else if (kind==='operation') {
    const provider=nonempty(v.providerId);
    const adapter=nonempty(v.adapterId);
    key=JSON.stringify([provider,adapter]);
    for (const name of ['resourceNamespace','makeReadback','resourceKey','classify']) syncCallback(v[name]);
    callback(v.dispatch);callback(v.readback);
    if (v.replay!=='never' && v.replay!=='verified-not-committed-same-id') return invalidManifest();
    descriptor={providerId:provider,adapterId:adapter,adapterPin:nonempty(v.adapterPin),
      input:codecDescriptor(v.input,checks),descriptor:codecDescriptor(v.descriptor,checks),
      output:codecDescriptor(v.output,checks),replay:v.replay};
  } else {
    key=nonempty(v.key);
    if (kind==='slot') {
      const slot=v.slot;
      if (!slot || typeof slot!=='object') return invalidManifest();
      const own=snapshotOwn(slot,checks);
      const slotId=nonempty(own.id);
      syncCallback(own.accepts);
      // 复用现有私有签发身份；不能用结构相同的普通对象替代原生 Slot。
      slotDeclarations({value:slot as WorkflowSlot<unknown>},1);
      descriptor={key,slotId,codec:codecDescriptor(v.codec,checks)};
    } else {
      const common={key,pin:pinDescriptor(v.pin,checks),
        input:codecDescriptor(v.input,checks),output:codecDescriptor(v.output,checks)};
      if (kind==='child') {
        if (!childDefinition) return invalidManifest();
        const child=snapshotOwn(childDefinition,checks);
        const pin=pinDescriptor(child.pin,checks);
        if (JSON.stringify(pin)!==JSON.stringify(common.pin) || child.input!==v.input || child.output!==v.output) return invalidManifest();
        descriptor={...common,childManifest:nonempty((child.pin as DefinitionPin).codecManifestDigest)};
      } else if (kind==='actor') {
        const stages=snapshotArray(v.stages,checks).map(nonempty);
        if (!stages.length || new Set(stages).size!==stages.length) return invalidManifest();
        syncCallback(v.validateStage);callback(v.runStage);
        descriptor={...common,stages:Object.freeze([...stages].sort())};
      } else {
        if (!v.definition || typeof v.definition!=='object') return invalidManifest();
        const region=snapshotOwn(v.definition,checks);
        if (region.replay!=='never' && region.replay!=='pure-read-only') return invalidManifest();
        for (const name of ['refresh','plan','admit','canSkip','canRebind','complete']) callback(region[name]);
        syncCallback(region.current);
        if (region.clarify!==undefined) callback(region.clarify);
        if (!region.knowledge || typeof region.knowledge!=='object') return invalidManifest();
        const knowledge=snapshotOwn(region.knowledge,checks);
        syncCallback(knowledge.current);syncCallback(knowledge.equal);
        if (knowledge.rank!==undefined) syncCallback(knowledge.rank);
        const maxItems=knowledge.maxItems;
        if (typeof maxItems!=='number'||!Number.isSafeInteger(maxItems)||maxItems<0||maxItems>4096) return invalidManifest();
        const caps=snapshotArray(region.capabilities,checks).map(cap=>{
          if (!cap || typeof cap!=='object') return invalidManifest();
          if (!capabilityData(cap as WorkflowCapability)) return invalidManifest();
          const c=snapshotOwn(cap,checks);
          if (c.kind!=='function' && c.kind!=='region') return invalidManifest();
          return {id:nonempty(c.id),kind:c.kind};
        });
        if (new Set(caps.map(c=>c.id)).size!==caps.length) return invalidManifest();
        if (!region.contextSlots || typeof region.contextSlots!=='object') return invalidManifest();
        const slots=snapshotOwn(region.contextSlots,checks);
        const slotIds=Object.keys(slots).sort().map(name=>{
          const slot=slots[name];
          if (!slot || typeof slot!=='object') return invalidManifest();
          slotDeclarations({value:slot as WorkflowSlot<unknown>},1);
          return {name,id:nonempty(snapshotOwn(slot,checks).id)};
        });
        descriptor={...common,regionId:nonempty(region.id),goal:nonempty(region.goal),replay:region.replay,knowledgeMaxItems:maxItems,hasClarify:region.clarify!==undefined,
          constraints:declarationJson(region.constraints,checks),limits:declarationJson(region.limits,checks),
          layout:declarationJson(region.layout,checks),required:declarationJson(region.requiredKnowledge,checks),
          optional:declarationJson(region.optionalKnowledge,checks),
          capabilities:caps.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0),slots:slotIds};
      }
    }
  }
  return Object.freeze({kind,key,original,...(childDefinition?{childDefinition}:{}),descriptor,unchanged:()=>checks.every(check=>check())});
}

/** 只由同步受信声明工厂产生清单；注册器在声明回调退出后立即失效。
 * @dhKind execution-support
 * @dhCapability workflow
 */
export class DurableRebindManifest {
  private constructor(token: symbol) {
    if (token!==issueManifest) invalidManifest();
  }
  /** 生成期计算定义摘要；只描述当前声明，不签发运行权限。 */
  static definitionDigest<I,M extends object,S,O,C extends string>(definition:DurableWorkflowDefinition<I,M,S,O,C>,
    limits:DurableStoreLimits=defaultDurableStoreLimits()):DurableReply<string> {
    return definitionManifestDigest(definition,limits);
  }

  static declare(build: (registry: DurableDeclarationRegistry) => void): DurableRebindManifest {
    syncCallback(build);
    const entries: ManifestEntry[]=[];
    const seen=new Set<string>();
    let active=true;
    let failed=false;
    const add=(kind:DeclarationKind,original:object,definition?:object):void=>{
      if (!active) invalidManifest();
      try {
        const e=manifestEntry(kind,original,definition);
        const key=JSON.stringify([kind,e.key]);
        if (seen.has(key)) invalidManifest();
        seen.add(key);entries.push(e);
      } catch { failed=true;invalidManifest(); }
    };
    const registry:DurableDeclarationRegistry=Object.freeze({
      child: (slot:object,definition:object)=>add('child',slot,definition),
      actor:(actor:object)=>add('actor',actor),
      region:(region:object)=>add('region',region),
      slot:(slot:object)=>add('slot',slot),
      wait:(source:object)=>add('wait',source),
      memory:(domain:object)=>add('memory',domain),
      operation:(adapter:object)=>add('operation',adapter),
    });
    try {
      const result:unknown=build(registry);
      if (types.isPromise(result)) {
        void Promise.prototype.then.call(result,undefined,()=>undefined);
        invalidManifest();
      }
      if (result!==undefined || failed) invalidManifest();
    } finally {active=false;}
    entries.sort((a,b)=>{
      const ak=JSON.stringify([a.kind,a.key]),bk=JSON.stringify([b.kind,b.key]);
      return ak<bk?-1:ak>bk?1:0;
    });
    const data=entries.map(e=>({kind:e.kind,key:e.key,descriptor:e.descriptor}));
    const encoded=canonicalDurableJson(data,declarationBounds,constants.MAX_STRING_LENGTH);
    if (encoded.kind!=='accepted') return invalidManifest();
    const digest=createHash('sha256').update('dh-rebind-manifest-v1\0').update(encoded.value).digest('hex');
    const manifest=new DurableRebindManifest(issueManifest);
    issuedManifests.set(manifest,Object.freeze({entries:Object.freeze(entries),digest}));
    return Object.freeze(manifest);
  }
}

/** 内部绑定必须重验清单身份、声明未变和配置界限；返回的摘要不构成运行权限。 */
export function inspectRebindManifest(manifest: DurableRebindManifest, limits: DurableStoreLimits): DurableReply<string> {
  try {
    const snapshot=issuedManifests.get(manifest);
    if (!snapshot || snapshot.entries.length>limits.maxStageSubjects) return rejected('INVALID_DEFINITION');
    if (!snapshot.entries.every(e=>e.unchanged() && Buffer.byteLength(e.key)<=limits.maxKeyBytes)) return rejected('PIN_MISMATCH');
    const encoded=canonicalDurableJson(snapshot.entries.map(e=>({kind:e.kind,key:e.key,descriptor:e.descriptor})),
      limits,limits.maxCheckpointBytes);
    if (encoded.kind!=='accepted') return rejected('BOUND_EXCEEDED');
    const actual=createHash('sha256').update('dh-rebind-manifest-v1\0').update(encoded.value).digest('hex');
    return actual===snapshot.digest?accepted(snapshot.digest):rejected('PIN_MISMATCH');
  } catch {return rejected('INVALID_DEFINITION');}
}

/** 普通确定性根没有登记外部效果、等待或可重入子实例；只需在业务边界保存普通调用累计量。 */
export function memoryOnlyManifest(manifest:DurableRebindManifest):boolean {
  return issuedManifests.get(manifest)?.entries.every(e=>e.kind==='memory')===true;
}

/** T02 共享 Memory 只能绑定真实注册对象，不能用相同 id/pin 的新对象替代。 */
export function registeredMemoryDomain<M extends object>(manifest:DurableRebindManifest,domain:MemoryDomain<M>,
  limits:DurableStoreLimits):DurableReply<MemoryDomain<M>> {
  const checked=inspectRebindManifest(manifest,limits);
  if (checked.kind!=='accepted') return checked;
  const snapshot=issuedManifests.get(manifest);
  const entry=snapshot?.entries.find(e=>e.kind==='memory'&&e.original===domain);
  return entry?accepted(domain):rejected('PIN_MISMATCH');
}

/** 依赖解析只从当前真实签发的清单获取源领域；引用字符串本身不签发权限。 */
export function lookupRegisteredMemoryDomain(manifest:DurableRebindManifest,id:string,pin:string,
  limits:DurableStoreLimits):DurableReply<MemoryDomain<Record<string,unknown>>> {
  const checked=inspectRebindManifest(manifest,limits);
  if (checked.kind!=='accepted') return checked;
  const entry=issuedManifests.get(manifest)?.entries.find(e=>e.kind==='memory'&&e.key===id);
  if (!entry) return rejected('PIN_MISMATCH');
  const domain=entry.original as MemoryDomain<Record<string,unknown>>;
  return domain.pin===pin?accepted(domain):rejected('PIN_MISMATCH');
}

/** 观察专用入口只从当前受信清单解析原始 Provider/Adapter/pin。 */
export function lookupOperationAdapter(manifest:DurableRebindManifest,provider:string,id:string,pin:string,p:DurableStoreLimits):DurableReply<import('./durable-contract.js').OperationAdapter<unknown,unknown,unknown>> {
  const checked=inspectRebindManifest(manifest,p);if(checked.kind!=='accepted')return checked;
  const entry=issuedManifests.get(manifest)?.entries.find(e=>e.kind==='operation'&&e.key===JSON.stringify([provider,id]));
  const adapter=entry?.original as import('./durable-contract.js').OperationAdapter<unknown,unknown,unknown>|undefined;
  return adapter&&adapter.adapterPin===pin?accepted(adapter):rejected('PIN_MISMATCH');
}
/** 只解析真实注册的原始 Adapter，而不是同名替代对象。 */
export function registeredOperationAdapter<I,D,O>(manifest:DurableRebindManifest,adapter:import('./durable-contract.js').OperationAdapter<I,D,O>,p:DurableStoreLimits):boolean {
  const checked=inspectRebindManifest(manifest,p);
  return checked.kind==='accepted'&&issuedManifests.get(manifest)?.entries.some(e=>e.kind==='operation'&&e.original===adapter)===true;
}

/** 等待源只能绑定真实注册对象；同 id/pin 的新对象不能替代验证权限。 */
export function registeredWaitSource<P>(manifest:DurableRebindManifest,source:WaitSource<P>,limits:DurableStoreLimits):boolean {
  const checked=inspectRebindManifest(manifest,limits);
  return checked.kind==='accepted'&&issuedManifests.get(manifest)?.entries.some(e=>e.kind==='wait'&&e.original===source)===true;
}

/** 持久等待行只携带来源 id；解析验证权限必须回到当前真实签发的清单。 */
export function lookupWaitSource(manifest:DurableRebindManifest,id:string,limits:DurableStoreLimits):DurableReply<WaitSource<unknown>> {
  const checked=inspectRebindManifest(manifest,limits);
  if (checked.kind!=='accepted') return checked;
  const entry=issuedManifests.get(manifest)?.entries.find(e=>e.kind==='wait'&&e.key===id);
  return entry?accepted(entry.original as WaitSource<unknown>):rejected('PIN_MISMATCH');
}

/** 同名 Slot 不等于真实签发的类型能力；只从实际清单解析 Codec 和 token。 */
export function lookupPersistentSlot(manifest:DurableRebindManifest,key:string,limits:DurableStoreLimits):DurableReply<PersistentSlot<unknown>> {
  const checked=inspectRebindManifest(manifest,limits);
  if (checked.kind!=='accepted') return checked;
  const entry=issuedManifests.get(manifest)?.entries.find(e=>e.kind==='slot'&&e.key===key);
  return entry?accepted(entry.original as PersistentSlot<unknown>):rejected('PIN_MISMATCH');
}

/** 按真实 token 选择唯一持久 Slot 声明，不按显示名称猜测 Codec。 */
export function lookupSlotByToken(manifest:DurableRebindManifest,slot:object,limits:DurableStoreLimits):DurableReply<PersistentSlot<unknown>> {
  const checked=inspectRebindManifest(manifest,limits);if(checked.kind!=='accepted')return checked;
  const entries=issuedManifests.get(manifest)?.entries.filter(e=>e.kind==='slot'&&(e.original as PersistentSlot<unknown>).slot===slot);
  return entries?.length===1?accepted(entries[0]!.original as PersistentSlot<unknown>):rejected('PIN_MISMATCH');
}

/** 内部恢复只能解析已签发清单中的实际声明，不能用字符串创建声明权限。 */
export type OccurrenceDeclarationKind='child'|'actor'|'region';
export interface OccurrenceDeclaration {
  readonly original:object;
  readonly pin:DefinitionPin;
  readonly input:DurableValueCodec<unknown>;
  readonly output:DurableValueCodec<unknown>;
  readonly childManifest?:DurableRebindManifest;
  readonly childDefinition?:object;
  readonly regionDefinition?:WorkflowRegionDefinition<unknown,unknown>;
  readonly stages?:readonly string[];
  readonly validateStage?:(stage:string,input:unknown)=>DurableReply<void>;
}
export function lookupOccurrenceDeclaration(manifest:DurableRebindManifest,kind:OccurrenceDeclarationKind,key:string,
  limits:DurableStoreLimits):DurableReply<OccurrenceDeclaration> {
  const checked=inspectRebindManifest(manifest,limits);
  if (checked.kind!=='accepted') return checked;
  const entry=issuedManifests.get(manifest)?.entries.find(e=>e.kind===kind&&e.key===key);
  if (!entry) return rejected('PIN_MISMATCH');
  const d=entry.original as {pin:DefinitionPin;input:DurableValueCodec<unknown>;output:DurableValueCodec<unknown>;
    stages?:readonly string[];validateStage?:(stage:string,input:unknown)=>DurableReply<void>;definition?:WorkflowRegionDefinition<unknown,unknown>};
  const child=entry.childDefinition as {manifest:DurableRebindManifest}|undefined;
  return accepted(Object.freeze({original:entry.original,pin:d.pin,input:d.input,output:d.output,
    ...(child?{childManifest:child.manifest,childDefinition:child}:{}),...(kind==='region'&&d.definition?{regionDefinition:d.definition}:{}),...(kind==='actor'&&d.stages&&d.validateStage?{stages:d.stages,validateStage:d.validateStage}:{})}));
}

interface DefinitionDescription {
  readonly pin: DefinitionPin;
  readonly digest: string;
  readonly manifest: DurableRebindManifest;
  readonly effective: Readonly<DurableStoreLimits>;
  readonly unchanged: () => boolean;
}

/** 生成期可复现的定义摘要不包含自身摘要字段，也不包含应用部署的可变配置。 */
function describeDefinition(value: object, limits: DurableStoreLimits): DurableReply<DefinitionDescription> {
  try {
    const checks: (() => boolean)[]=[];
    const d=snapshotOwn(value,checks);
    const pin=pinDescriptor(d.pin,checks) as unknown as DefinitionPin;
    if (pin.schemaVersion!==1) return rejected('PIN_MISMATCH');
    const exactPin=snapshotDefinitionPin(pin,limits.maxKeyBytes);
    if (exactPin.kind!=='accepted') return exactPin;
    const input=codecDescriptor(d.input,checks);
    const state=codecDescriptor(d.state,checks);
    const output=codecDescriptor(d.output,checks);
    const stateCodec=d.state as DurableValueCodec<unknown>;
    if (stateCodec.id!==pin.codecId || stateCodec.version!==pin.codecVersion) return rejected('PIN_MISMATCH');
    const manifest=d.manifest as DurableRebindManifest;
    const declared=inspectRebindManifest(manifest,limits);
    if (declared.kind!=='accepted') return declared;
    const memory=recordDescriptor(d.memory,checks);
    if (!d.continuations || typeof d.continuations!=='object') return rejected('INVALID_DEFINITION');
    const steps=snapshotOwn(d.continuations,checks);
    const names=Object.keys(steps).sort();
    if (!names.length || names.length>limits.maxOccurrencesPerRun) return rejected('BOUND_EXCEEDED');
    for (const name of names) {
      if (!name.trim() || name.includes('\0') || Buffer.byteLength(name)>limits.maxKeyBytes) return rejected('INVALID_DEFINITION');
      callback(steps[name]);
    }
    syncCallback(d.initialize);syncCallback(d.control);
    if (!d.completion || typeof d.completion!=='object' || !d.limits || typeof d.limits!=='object') return rejected('INVALID_DEFINITION');
    const completion=snapshotOwn(d.completion,checks);
    callback(completion.validate);
    if (completion.observe!==undefined) callback(completion.observe);
    const native=snapshotOwn(d.limits,checks);
    const validNative=(v:unknown):v is number=>typeof v==='number' && Number.isSafeInteger(v) && v>=0 && v<=0x7fffffff;
    if (Object.keys(native).length!==3 || !validNative(native.maxCalls) || !validNative(native.maxSteps) ||
        !validNative(native.maxDepth)) return rejected('BOUND_EXCEEDED');
    const overrides=d.durableLimits as Partial<DurableStoreLimits>|undefined;
    const effective=resolveDurableLimits(overrides,limits,'workflow');
    if (effective.kind!=='accepted') return effective;
    if (native.maxDepth>effective.value.maxDepth) return rejected('BOUND_EXCEEDED');
    if (overrides!==undefined) snapshotOwn(overrides,checks);
    if (!validNative(completion.terminalReads)) return rejected('INVALID_DEFINITION');
    let operationRecovery:Record<string,{slot:string;resume:string}>|undefined;
    if(d.operationRecovery!==undefined){
      if(!d.operationRecovery||typeof d.operationRecovery!=='object')return rejected('INVALID_DEFINITION');
      const entries=snapshotOwn(d.operationRecovery,checks);
      operationRecovery=Object.create(null) as Record<string,{slot:string;resume:string}>;
      for(const [name,entry] of Object.entries(entries)){
        if(!names.includes(name)||!entry||typeof entry!=='object')return rejected('INVALID_DEFINITION');
        const item=snapshotOwn(entry,checks);
        if(Object.keys(item).length!==2||typeof item.slot!=='string'||!item.slot.trim()||item.slot.includes('\0')||Buffer.byteLength(item.slot)>limits.maxKeyBytes||
          typeof item.resume!=='string'||!names.includes(item.resume)||item.resume===name||Object.hasOwn(entries,item.resume))return rejected('INVALID_DEFINITION');
        operationRecovery[name]={slot:item.slot,resume:item.resume};
      }
      if(!Object.keys(operationRecovery).length)return rejected('INVALID_DEFINITION');
    }
    const descriptor={
      definitionId:pin.definitionId,version:pin.version,packageId:pin.packageId,packageDigest:pin.packageDigest,
      schemaVersion:pin.schemaVersion,codecId:pin.codecId,codecVersion:pin.codecVersion,
      manifest:declared.value,input,state,output,memory,continuations:names,...(operationRecovery?{operationRecovery}:{}),
      limits:native,durableLimits:overrides??{},
      completion:{goal:nonempty(completion.goal),required:declarationJson(completion.requiredKnowledge,checks),
        terminalReads:completion.terminalReads,hasObserver:completion.observe!==undefined},
    };
    const encoded=canonicalDurableJson(descriptor,effective.value,effective.value.maxCheckpointBytes);
    if (encoded.kind!=='accepted') return encoded;
    return accepted(Object.freeze({pin:exactPin.value,manifest,effective:effective.value,
      digest:createHash('sha256').update('dh-definition-codec-manifest-v1\0').update(encoded.value).digest('hex'),
      unchanged:()=>checks.every(check=>check())}));
  } catch { return rejected('INVALID_DEFINITION'); }
}

export function definitionManifestDigest(
  definition: object, limits: DurableStoreLimits,
): DurableReply<string> {
  const description=describeDefinition(definition,limits);
  return description.kind==='accepted'?accepted(description.value.digest):description;
}

export interface BoundDefinition<I,M extends object,S,O,C extends string> {
  readonly definition: DurableWorkflowDefinition<I,M,S,O,C>;
  readonly pin: DefinitionPin;
  readonly key: string;
  readonly limits: Readonly<DurableStoreLimits>;
  readonly current: () => boolean;
}

/** 逐个校验可达定义和受信注册对象；相同摘要不能替代本进程中的真实声明身份。 */
export function bindDurableDefinition<I,M extends object,S,O,C extends string>(
  definition:DurableWorkflowDefinition<I,M,S,O,C>, registry:DurableRebindManifest, limits:DurableStoreLimits,
):DurableReply<BoundDefinition<I,M,S,O,C>> {
  const trusted=inspectRebindManifest(registry,limits);
  if (trusted.kind!=='accepted') return trusted;
  const registrations=issuedManifests.get(registry);
  if (!registrations) return rejected('INVALID_DEFINITION');
  const entries=new Map(registrations.entries.map(e=>[JSON.stringify([e.kind,e.key]),e]));
  const queue: {value:object;depth:number;ancestors:readonly object[]}[]=[{value:definition,depth:0,ancestors:[]}];
  const verified=new Map<object,DefinitionDescription>();
  const pins=new Map<string,object>();
  let examined=0;
  while (queue.length) {
    const next=queue.pop();
    if (!next || ++examined>limits.maxStageSubjects || next.depth>limits.maxDepth || next.ancestors.includes(next.value)) {
      return rejected('BOUND_EXCEEDED');
    }
    const cached=verified.get(next.value);
    const description=cached?accepted(cached):describeDefinition(next.value,limits);
    if (description.kind!=='accepted') return description;
    const d=description.value;
    if (d.pin.codecManifestDigest!==d.digest) return rejected('PIN_MISMATCH');
    const identity=definitionPinDigest(d.pin,limits.maxKeyBytes);
    if (identity.kind!=='accepted') return identity;
    const prior=pins.get(identity.value);
    if (prior && prior!==next.value) return rejected('PIN_MISMATCH');
    pins.set(identity.value,next.value);
    verified.set(next.value,d);
    const manifest=issuedManifests.get(d.manifest);
    if (!manifest) return rejected('INVALID_DEFINITION');
    for (const e of manifest.entries) {
      const registered=entries.get(JSON.stringify([e.kind,e.key]));
      if (!registered || registered.original!==e.original || registered.childDefinition!==e.childDefinition ||
          JSON.stringify(registered.descriptor)!==JSON.stringify(e.descriptor)) return rejected('PIN_MISMATCH');
      if (e.childDefinition) {
        if (queue.length+examined>=limits.maxStageSubjects) return rejected('BOUND_EXCEEDED');
        queue.push({value:e.childDefinition,depth:next.depth+1,ancestors:[...next.ancestors,next.value]});
      }
    }
  }
  const root=verified.get(definition);
  if (!root) return rejected('INVALID_DEFINITION');
  const key=definitionPinDigest(root.pin,limits.maxKeyBytes);
  if (key.kind!=='accepted') return key;
  return accepted(Object.freeze({definition,pin:root.pin,key:key.value,limits:root.effective,
    current:()=>{
      try {
        const r=inspectRebindManifest(registry,limits);
        return r.kind==='accepted' && r.value===trusted.value && [...verified.values()].every(v=>{
          const m=inspectRebindManifest(v.manifest,limits);
          return m.kind==='accepted' && v.unchanged();
        });
      } catch { return false; }
    }}));
}
