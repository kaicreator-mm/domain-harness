---
name: dh-core-native-workflow-context
description: "在实际根中组合子调用并共享预算；NativeWorkflowContext，@kaicreator/domain-harness 0.11.11。"
---

# NativeWorkflowContext

## 选择与边界
在实际根中组合子调用并共享预算。
不能自行 new 或跨 root 重用；不要假造决策记录。
相近替代：`StandardWorkflowSession`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { NativeWorkflowContext } from "@kaicreator/domain-harness";
```
仅从真实 Workflow 回调借用，不能自行 new。
只使用 Session 回调借出的 root；remaining 检查额度，child/invoke/invokeOutcome/leaf/node/work 组合实际调用，recordDecision/recordModelDecision 留真实证据；使用 signal/runId/scopeId/depth。

## 实际声明与成员
安装包声明位置：`dist/native-workflow-composition.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
无公开构造调用签名。
- `child` — `<T>(maxDescendantDepth: number, action: WorkflowHandler<T>) => Promise<Result<T>>`；调用：`<T>(maxDescendantDepth: number, action: WorkflowHandler<T>): Promise<Result<T>>`
- `depth` — `number`
- `invoke` — `<T>(action: () => T | Promise<T>) => Promise<Result<T>>`；调用：`<T>(action: () => T | Promise<T>): Promise<Result<T>>`
- `invokeOutcome` — `<T>(action: () => Result<T> | Promise<Result<T>>) => Promise<Result<T>>`；调用：`<T>(action: () => Result<T> | Promise<Result<T>>): Promise<Result<T>>`
- `leaf` — `<T>(options: { readonly start?: () => void | Promise<void>; readonly run: () => Result<T> | Promise<Result<T>>; readonly end?: () => void | Promise<void>; }) => Promise<Result<T>>`；调用：`<T>(options: { readonly start?: () => void | Promise<void>; readonly run: () => Result<T> | Promise<Result<T>>; readonly end?: () => void | Promise<void>; }): Promise<Result<T>>`
- `node` — `<I, O>(definition: WorkflowNode<I, O>, input: I, options: WorkflowNodeOptions) => Promise<Result<O>>`；调用：`<I, O>(definition: WorkflowNode<I, O>, input: I, options: WorkflowNodeOptions): Promise<Result<O>>`
- `recordDecision` — `(input: Readonly<{ rule: string; version: string; applicability: string; selected: string; reason: string; domain?: string; package?: string; strategy?: string; verification?: "authority-readback" | "app-assertion" | "model-assessment" | "unknown"; feedback?: string; domainVersion?: string; packageVersion?: string; strategyVersion?: string; workflowRef?: string; factsRef?: string; resultRef?: string; guardRef?: string; validityRef?: string; phase?: "selected" | "tool-proposed" | "tool-actual" | "verification" | "feedback"; occurrenceRef?: string; requestRef?: string; decisionRef?: string; outcomeStatus?: string; planRevision?: number; hostCostRef?: string; }>) => Result<number | undefined>`；调用：`(input: Readonly<{ rule: string; version: string; applicability: string; selected: string; reason: string; domain?: string; package?: string; strategy?: string; verification?: "authority-readback" | "app-assertion" | "model-assessment" | "unknown"; feedback?: string; domainVersion?: string; packageVersion?: string; strategyVersion?: string; workflowRef?: string; factsRef?: string; resultRef?: string; guardRef?: string; validityRef?: string; phase?: "selected" | "tool-proposed" | "tool-actual" | "verification" | "feedback"; occurrenceRef?: string; requestRef?: string; decisionRef?: string; outcomeStatus?: string; planRevision?: number; hostCostRef?: string; }>): Result<number | undefined>`
- `recordModelDecision` — `(reason: string, action: "not-needed" | "unavailable") => Result<void>`；调用：`(reason: string, action: "not-needed" | "unavailable"): Result<void>`
- `remaining` — `() => Readonly<{ calls: number; steps: number; maxDescendantDepth: number; }>`；调用：`(): Readonly<{ calls: number; steps: number; maxDescendantDepth: number; }>`
- `runId` — `string`
- `scopeId` — `string`
- `signal` — `AbortSignal`
- `work` — `<T>(units: number, action: () => Result<T> | Promise<Result<T>>) => Promise<Result<T>>`；调用：`<T>(units: number, action: () => Result<T> | Promise<Result<T>>): Promise<Result<T>>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不能自行 new 或跨 root 重用；不要假造决策记录。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/managed-region.mts)，第 34 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#nativeworkflowcontext) · [场景指南](../../capabilities/workflow.md)
