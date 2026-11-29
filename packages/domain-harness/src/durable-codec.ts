import { createHash } from 'node:crypto';
import { constants } from 'node:buffer';
import { types } from 'node:util';
import { slotDeclarations } from './workflow-slots.js';
import { capabilityData } from './workflow-capabilities.js';
import type { WorkflowSlot } from './workflow-slots.js';
import type { WorkflowCapability } from './workflow-region-contract.js';
import type { StandardJsonValue } from './standard-files.js';
import { accepted, rejected, snapshotDefinitionPin } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, DurableValueCodec, DefinitionPin, DurableDeclarationRegistry } from './durable-contract.js';

type Bounds = Pick<DurableStoreLimits, 'maxDepth' | 'maxJsonItems' | 'maxKeyBytes'>;
type Work = { readonly kind: 'value'; readonly value: unknown; readonly depth: number } |
  { readonly kind: 'text'; readonly text: string } | { readonly kind: 'exit'; readonly value: object };
const forbidden = new Set(['__proto__', 'prototype', 'constructor']);

/** 规范 JSON 采用显式工作栈；拒绝隐式类型转换、访问器、循环以及无界展开。 */
export function canonicalDurableJson(value: unknown, bounds: Bounds, maxBytes: number): DurableReply<string> {
  if (![bounds.maxDepth, bounds.maxJsonItems, bounds.maxKeyBytes, maxBytes].every(n => Number.isSafeInteger(n) && n > 0)) {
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
        descriptor={...common,regionId:nonempty(region.id),goal:nonempty(region.goal),
          constraints:declarationJson(region.constraints,checks),limits:declarationJson(region.limits,checks),
          layout:declarationJson(region.layout,checks),required:declarationJson(region.requiredKnowledge,checks),
          optional:declarationJson(region.optionalKnowledge,checks),
          capabilities:caps.sort((a,b)=>a.id<b.id?-1:a.id>b.id?1:0),slots:slotIds};
      }
    }
  }
  return Object.freeze({kind,key,original,...(childDefinition?{childDefinition}:{}),descriptor,unchanged:()=>checks.every(check=>check())});
}

/** 只由同步受信声明工厂产生清单；注册器在声明回调退出后立即失效。 */
export class DurableRebindManifest {
  private constructor(token: symbol) {
    if (token!==issueManifest) invalidManifest();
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
