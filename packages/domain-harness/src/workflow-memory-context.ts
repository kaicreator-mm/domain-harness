import { canonicalDurableJson, encodeDurableValue } from './durable-codec.js';
import { accepted, rejected } from './durable-contract.js';
import type { DurableReply, DurableStoreLimits, MemoryFields, MemoryRef, WorkflowMemoryAccess } from './durable-contract.js';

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
        if (!ref || typeof ref.fieldKey !== 'string' || !Object.hasOwn(fields, ref.fieldKey)) {
          if (mandatory) return rejected('SCOPE_DENIED');
          complete = false; continue;
        }
        const key = ref.fieldKey as keyof M & string;
        const identity = canonicalDurableJson(ref, limits, limits.maxRecordBytes);
        if (identity.kind !== 'accepted') {
          if (mandatory) return identity;
          complete = false; continue;
        }
        if (seen.has(identity.value)) continue;
        seen.add(identity.value);
        const current = memory.read(key, ref);
        if (current.kind !== 'accepted') {
          if (mandatory) return current;
          complete = false; continue;
        }
        const fact = current.value;
        const actual = canonicalDurableJson(fact.ref, limits, limits.maxRecordBytes);
        if (actual.kind !== 'accepted' || actual.value !== identity.value || fact.status === 'inferred') {
          if (mandatory) return rejected('SCOPE_DENIED');
          complete = false; continue;
        }
        const encoded = encodeDurableValue(fields[key].codec, fact.value, limits, limits.maxRecordBytes);
        if (encoded.kind !== 'accepted') {
          if (mandatory) return encoded;
          complete = false; continue;
        }
        const part = canonicalDurableJson({
          ref: fact.ref, value: JSON.parse(encoded.value) as unknown, status: fact.status, sources: fact.sources,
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
