---
name: dh-core-run-interactive-recognition-handling
description: "同根识别分析、澄清及处理；runInteractiveRecognitionHandling，@kaicreator/domain-harness 0.11.11。"
---

# runInteractiveRecognitionHandling

## 选择与边界
同根识别分析、澄清及处理。
复杂业务直接使用 InteractionScope；不将 ASK 当已授权。
相近替代：`runRecognitionHandling`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { runInteractiveRecognitionHandling } from "@kaicreator/domain-harness";
```
从包根导入并直接调用，不构造类。
传 interaction/limits/initial，可信 decide 处理实际 event；handle 只消费已确定意图。

## 实际声明与成员
安装包声明位置：`dist/standard-interactive-recognition.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<S, I, O, E extends string = string>(interaction: InteractionElement, limits: WorkflowLimits, initial: S, decide: (state: Readonly<S>, event: InteractionEvent<E>, root: NativeWorkflowContext, signal: AbortSignal) => Maybe<Outcome<InteractionDecision<S, I, E>>>, handle: (intent: I, scope: InteractionScope) => Maybe<Outcome<O>>): Promise<Outcome<O>>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
复杂业务直接使用 InteractionScope；不将 ASK 当已授权。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/bound-clarification.mts)，第 9 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#runinteractiverecognitionhandling) · [场景指南](../../capabilities/semantic-interaction.md)
