import { canonicalDurableJson, encodeDurableValue } from './durable-codec.js';
import { accepted, rejected } from './durable-contract.js';
import type { NativeWorkflowContext } from './native-workflow-composition.js';
import type { WorkflowMemoryElement } from './durable-workflow.js';
import type { WorkflowContextView } from './workflow-managed-contract.js';
import type { DurableReply, DurableStoreLimits, MemoryFields, MemoryRecord, MemoryRef, WorkflowMemoryAccess } from './durable-contract.js';

/** 内部确定性投影核心：领域声明必需引用和有序候选；本函数不签发执行或模型权限。 */
export interface MemorySelection {
  readonly required: readonly MemoryRef[];
  readonly optional: readonly MemoryRef[];
}

export interface MemoryFacts {
  readonly memory: readonly MemoryRef[];
  readonly required: readonly MemoryRef[];
  readonly text: string;
  readonly complete: boolean;
}

/** 复用当前受权读取与注册 Codec；必需项先读且不可因压缩被删除。外层还须绑定原生当前作用域。 */
export function projectMemoryFacts<M extends object>(
  memory: Pick<WorkflowMemoryAccess<M>, 'read'>, fields: MemoryFields<M>,
  selection: MemorySelection, maxItems: number, maxBytes: number, limits: Readonly<DurableStoreLimits>,
): DurableReply<MemoryFacts> {
  return projectMemoryRecords(ref => {
    if (typeof ref.fieldKey !== 'string' || !Object.hasOwn(fields, ref.fieldKey)) return rejected('SCOPE_DENIED');
    const key = ref.fieldKey as keyof M & string;
    const current = memory.read(key, ref);
    if (current.kind !== 'accepted') return current;
    const encoded = encodeDurableValue(fields[key].codec, current.value.value, limits, limits.maxRecordBytes);
    return encoded.kind === 'accepted' ? accepted({ record: current.value, encoded: encoded.value }) : encoded;
  }, selection, maxItems, maxBytes, limits);
}

/** 每条引用选择自己的注册 Codec；同名字段不意味着同一领域。 */
export function projectMemoryRecords(
  read: (ref: MemoryRef) => DurableReply<Readonly<{ record: MemoryRecord<unknown>; encoded: string }>>,
  selection: MemorySelection, maxItems: number, maxBytes: number, limits: Readonly<DurableStoreLimits>,
): DurableReply<MemoryFacts> {
  if (!Number.isSafeInteger(maxItems) || maxItems < 1 || maxItems > limits.maxReturnItems ||
      !Number.isSafeInteger(maxBytes) || maxBytes < 2 || maxBytes > limits.maxLocalMemoryBytes) return rejected('BOUND_EXCEEDED');
  const snapshot = canonicalDurableJson(selection, limits, limits.maxLocalMemoryBytes);
  if (snapshot.kind !== 'accepted') return snapshot;
  try {
    const chosen = JSON.parse(snapshot.value) as MemorySelection;
    if (!chosen || Object.keys(chosen).length !== 2 ||
        !Array.isArray(chosen.required) || !Array.isArray(chosen.optional)) return rejected('INVALID_DEFINITION');
    if (chosen.required.length > maxItems || chosen.required.length + chosen.optional.length > limits.maxExaminedItems)
      return rejected('BOUND_EXCEEDED');
    const selected: MemoryRef[] = [], required: MemoryRef[] = [], parts: string[] = [];
    const seen = new Set<string>();
    let bytes = 2, complete = true;
    const groups: readonly (readonly [boolean, readonly MemoryRef[]])[] = [[true, chosen.required as readonly MemoryRef[]], [false, chosen.optional as readonly MemoryRef[]]];
    for (const [mandatory, refs] of groups) {
      for (const ref of refs) {
        if (selected.length >= maxItems && !mandatory) { complete = false; break; }
        if (!ref || typeof ref.fieldKey !== 'string') {
          if (mandatory) return rejected('SCOPE_DENIED');
          complete = false; continue;
        }
        const identity = canonicalDurableJson(ref, limits, limits.maxRecordBytes);
        if (identity.kind !== 'accepted') {
          if (mandatory) return identity;
          complete = false; continue;
        }
        if (seen.has(identity.value)) continue;
        seen.add(identity.value);
        const current = read(ref);
        if (current.kind !== 'accepted') {
          if (mandatory) return current;
          complete = false; continue;
        }
        const fact = current.value.record;
        const actual = canonicalDurableJson(fact.ref, limits, limits.maxRecordBytes);
        if (actual.kind !== 'accepted' || actual.value !== identity.value || fact.status === 'inferred') {
          if (mandatory) return rejected('SCOPE_DENIED');
          complete = false; continue;
        }
        const part = canonicalDurableJson({
          ref: fact.ref, value: JSON.parse(current.value.encoded) as unknown, status: fact.status, sources: fact.sources,
          provenance: fact.provenance, ...(fact.validUntil === undefined ? {} : { validUntil: fact.validUntil }),
        }, limits, maxBytes);
        if (part.kind !== 'accepted') {
          if (mandatory) return part;
          complete = false; continue;
        }
        const cost = Buffer.byteLength(part.value) + Number(parts.length > 0);
        if (cost > maxBytes - bytes) {
          if (mandatory) return rejected('BOUND_EXCEEDED');
          complete = false; continue;
        }
        bytes += cost;
        parts.push(part.value);
        selected.push(fact.ref);
        if (mandatory) required.push(fact.ref);
      }
    }
    return accepted(Object.freeze({ memory: Object.freeze(selected), required: Object.freeze(required),
      text: '[' + parts.join(',') + ']', complete }));
  } catch {
    return rejected('INVALID_DEFINITION');
  }
}

/** 当前原生作用域的观察快照；不作为执行权限或模型证明。 */
export interface ContextProjection extends MemoryFacts {
  readonly current: WorkflowContextView;
  readonly projectionRevision: number;
  readonly sharedRevision: number;
}

type ContextReader = (selection: MemorySelection, maxItems: number, maxBytes: number) => DurableReply<ContextProjection>;
type ContextBinding = Readonly<{ memory: object; read: ContextReader; token: object }>;
const contextReaders = new WeakMap<NativeWorkflowContext, ContextBinding>();
const issuedProjections = new WeakMap<ContextProjection, object>();

/** 仅实际持久 continuation 签发；管理 Memory 句柄不能替代本作用域。 */
export function attachMemoryContext<M extends object>(root: NativeWorkflowContext, memory: WorkflowMemoryElement<M>,
  read: ContextReader): () => void {
  if (contextReaders.has(root)) throw Error('DH_CONTEXT_SCOPE');
  contextReaders.set(root, Object.freeze({ memory, read, token: Object.freeze({}) }));
  return () => { contextReaders.delete(root); };
}

/** 显式必需引用及候选顺序来自可信域代码，不自动推断义务。当前内部候选接口，尚未从 SDK 根发布。 */
export function selectMemoryContext<M extends object>(root: NativeWorkflowContext, memory: WorkflowMemoryElement<M>,
  maxItems: number, maxBytes: number, selection: MemorySelection): DurableReply<ContextProjection> {
  const binding = contextReaders.get(root);
  if (!binding || binding.memory !== memory) return rejected('SCOPE_DENIED');
  const result = binding.read(selection, maxItems, maxBytes);
  if (result.kind === 'accepted') issuedProjections.set(result.value, binding.token);
  return result;
}

/** 压缩只从同一实际作用域签发的引用重新读取；不会把调用者提供的旧文本当成当前事实。 */
export function compactMemoryContext<M extends object>(root: NativeWorkflowContext, memory: WorkflowMemoryElement<M>,
  projection: ContextProjection, maxBytes: number): DurableReply<ContextProjection> {
  const binding = contextReaders.get(root);
  if (!binding || binding.memory !== memory || issuedProjections.get(projection) !== binding.token) return rejected('SCOPE_DENIED');
  const required = new Set(projection.required);
  const result = binding.read({ required: projection.required, optional: projection.memory.filter(ref => !required.has(ref)) },
    Math.max(1, projection.memory.length), maxBytes);
  if (result.kind !== 'accepted') return result;
  const rebuilt = projection.complete ? result.value : Object.freeze({ ...result.value, complete: false });
  issuedProjections.set(rebuilt, binding.token);
  return accepted(rebuilt);
}
