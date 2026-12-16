---
name: dh-core-client-workflow-store-element
description: "打开本地受信持久 Workflow store；ClientWorkflowStoreElement，@kaicreator/domain-harness 0.11.11。"
---

# ClientWorkflowStoreElement

## 选择与边界
打开本地受信持久 Workflow store。
factory-only，不 new；不是通用数据库或全局调度器。
相近替代：`DurableWorkflowElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { ClientWorkflowStoreElement } from "@kaicreator/domain-harness";
```
仅通过真实 factory 或拥有者获得，不直接 new。
静态 open，inspectIdentity/inspectLimits/configureLimits；bind 已声明定义，memory 获取作用域句柄；inspect/list/listDue/control/observeOperation 按真实权威读回；finally close。

## 实际声明与成员
安装包声明位置：`dist/durable-workflow.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
无公开构造调用签名。
- `bind` — `<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>) => DurableReply<DurableWorkflowElement<I, M, S, O, C>>`；调用：`<I, M extends object, S, O, C extends string>(definition: DurableWorkflowDefinition<I, M, S, O, C>): DurableReply<DurableWorkflowElement<I, M, S, O, C>>`
- `close` — `() => DurableReply<void>`；调用：`(): DurableReply<void>`
- `configureLimits` — `(expectedRevision: number, limits: Readonly<Partial<DurableStoreLimits>>) => DurableReply<EffectiveStorePolicy>`；调用：`(expectedRevision: number, limits: Readonly<Partial<DurableStoreLimits>>): DurableReply<EffectiveStorePolicy>`
- `control` — `(runId: string, expectedControlRevision: number, action: ControlAction) => DurableReply<RunView>`；调用：`(runId: string, expectedControlRevision: number, action: ControlAction): DurableReply<RunView>`
- `inspect` — `(runId: string) => DurableReply<RunView>`；调用：`(runId: string): DurableReply<RunView>`
- `inspectIdentity` — `() => DurableReply<KnownStoreIdentity>`；调用：`(): DurableReply<KnownStoreIdentity>`
- `inspectLimits` — `() => DurableReply<EffectiveStorePolicy>`；调用：`(): DurableReply<EffectiveStorePolicy>`
- `list` — `(limit: number, cursor?: string) => DurableReply<RunPage>`；调用：`(limit: number, cursor?: string): DurableReply<RunPage>`
- `listDue` — `(limit: number, cursor?: string) => DurableReply<DueWaitPage>`；调用：`(limit: number, cursor?: string): DurableReply<DueWaitPage>`
- `memory` — `<M extends object>(domain: MemoryDomain<M>) => DurableReply<WorkflowMemoryElement<M>>`；调用：`<M extends object>(domain: MemoryDomain<M>): DurableReply<WorkflowMemoryElement<M>>`
- `observeOperation` — `(operationId: string) => Promise<DurableReply<OperationObservation>>`；调用：`(operationId: string): Promise<DurableReply<OperationObservation>>`
- `static open` — `(options: StoreOptions, mode: "create-new" | "open-known") => DurableReply<ClientWorkflowStoreElement>`；调用：`(options: StoreOptions, mode: "create-new" | "open-known"): DurableReply<ClientWorkflowStoreElement>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
factory-only，不 new；不是通用数据库或全局调度器。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/durable-context.mts)，第 67 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#clientworkflowstoreelement) · [场景指南](../../capabilities/workflow.md)
