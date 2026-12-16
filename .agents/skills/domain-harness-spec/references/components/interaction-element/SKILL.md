---
name: dh-core-interaction-element
description: "单个逻辑意图的交互状态；InteractionElement，@kaicreator/domain-harness 0.11.11。"
---

# InteractionElement

## 选择与边界
单个逻辑意图的交互状态。
不将用户响应当授权执行；不自行伪造 InteractionEvent。
相近替代：`ClarificationElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { InteractionElement } from "@kaicreator/domain-harness";
```
公开构造器，按下列签名传参。
run/runIn 绑定领域 decide；current/onPrompt 发布真实提示，submit 验证响应，cancel 取消。

## 实际声明与成员
安装包声明位置：`dist/standard-interaction.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(options?: { readonly onPrompt?: (prompt: InteractionPrompt, interaction: InteractionElement) => void; } | undefined): InteractionElement`
- `cancel` — `() => void`；调用：`(): void`
- `current` — `() => InteractionPrompt | undefined`；调用：`(): InteractionPrompt | undefined`
- `run` — `<T>(limits: WorkflowLimits, work: (scope: InteractionScope) => Maybe<Outcome<T>>) => Promise<Outcome<T>>`；调用：`<T>(limits: WorkflowLimits, work: (scope: InteractionScope) => Maybe<Outcome<T>>): Promise<Outcome<T>>`
- `runIn` — `<T>(root: NativeWorkflowContext, work: (scope: InteractionScope) => Maybe<Outcome<T>>) => Promise<Outcome<T>>`；调用：`<T>(root: NativeWorkflowContext, work: (scope: InteractionScope) => Maybe<Outcome<T>>): Promise<Outcome<T>>`
- `submit` — `(input: unknown) => InteractionSubmitResult`；调用：`(input: unknown): InteractionSubmitResult`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不将用户响应当授权执行；不自行伪造 InteractionEvent。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/bound-clarification.mts)，第 8 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#interactionelement) · [场景指南](../../capabilities/semantic-interaction.md)
