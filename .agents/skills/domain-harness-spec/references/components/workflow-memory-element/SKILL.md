---
name: dh-core-workflow-memory-element
description: "作用域内类型化记忆；WorkflowMemoryElement，@kaicreator/domain-harness 0.11.11。"
---

# WorkflowMemoryElement

## 选择与边界
作用域内类型化记忆。
factory-only；不可把旧文本当当前事实或跨 scope 泄露。
相近替代：`selectMemoryContext`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { WorkflowMemoryElement } from "@kaicreator/domain-harness";
```
仅通过真实 factory 或拥有者获得，不直接 new。
从 store.memory 获取；read/query/metadata/queryMetadata；capture/correct/revoke/remove/handoff 按当前授权和来源。

## 实际声明与成员
安装包声明位置：`dist/durable-workflow.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
无公开构造调用签名。
- `capture` — `<K extends keyof M & string>(key: K, scope: MemoryScope, candidate: MemoryCandidate<M[K]>) => DurableReply<MemoryRef>`；调用：`<K extends keyof M & string>(key: K, scope: MemoryScope, candidate: MemoryCandidate<M[K]>): DurableReply<MemoryRef>`
- `correct` — `<K extends keyof M & string>(key: K, ref: MemoryRef, candidate: MemoryCandidate<M[K]>) => DurableReply<MemoryRef>`；调用：`<K extends keyof M & string>(key: K, ref: MemoryRef, candidate: MemoryCandidate<M[K]>): DurableReply<MemoryRef>`
- `handoff` — `(ref: MemoryRef, target: MemoryScope) => DurableReply<MemoryRef>`；调用：`(ref: MemoryRef, target: MemoryScope): DurableReply<MemoryRef>`
- `metadata` — `(ref: MemoryRef) => DurableReply<MemoryMetadata>`；调用：`(ref: MemoryRef): DurableReply<MemoryMetadata>`
- `query` — `<K extends keyof M & string>(key: K, request: MemoryQuery) => DurableReply<MemoryPage<M[K]>>`；调用：`<K extends keyof M & string>(key: K, request: MemoryQuery): DurableReply<MemoryPage<M[K]>>`
- `queryMetadata` — `(key: keyof M & string, request: MemoryQuery) => DurableReply<Readonly<{ records: readonly MemoryMetadata[]; examined: number; complete: boolean; nextCursor?: string; }>>`；调用：`(key: keyof M & string, request: MemoryQuery): DurableReply<Readonly<{ records: readonly MemoryMetadata[]; examined: number; complete: boolean; nextCursor?: string; }>>`
- `read` — `<K extends keyof M & string>(key: K, ref: MemoryRef) => DurableReply<MemoryRecord<M[K]>>`；调用：`<K extends keyof M & string>(key: K, ref: MemoryRef): DurableReply<MemoryRecord<M[K]>>`
- `remove` — `(ref: MemoryRef) => DurableReply<void>`；调用：`(ref: MemoryRef): DurableReply<void>`
- `revoke` — `(ref: MemoryRef) => DurableReply<void>`；调用：`(ref: MemoryRef): DurableReply<void>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
factory-only；不可把旧文本当当前事实或跨 scope 泄露。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/durable-context.mts)，第 71 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#workflowmemoryelement) · [场景指南](../../capabilities/workflow.md)
