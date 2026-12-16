---
name: dh-core-clarification-element
description: "准备一次不可变澄清；ClarificationElement，@kaicreator/domain-harness 0.11.11。"
---

# ClarificationElement

## 选择与边界
准备一次不可变澄清。
factory-only；不 new，不自行发布或维持生命周期。
相近替代：`InteractionElement`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { ClarificationElement } from "@kaicreator/domain-harness";
```
仅通过真实 factory 或拥有者获得，不直接 new。
使用静态 prepare，根据可信字段和候选构造准备；交给真实 InteractionElement 绑定和响应。

## 实际声明与成员
安装包声明位置：`dist/standard-clarification.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
无公开构造调用签名。
- `static prepare` — `<K extends string, E extends string, V>(evidence: EvidenceResolution<E, V>, selection: DecisionSelection<K>, template: Omit<InteractionPromptSpec, "fields">, fields: readonly ClarificationField<E, V>[]) => ClarificationPreparation<E>`；调用：`<K extends string, E extends string, V>(evidence: EvidenceResolution<E, V>, selection: DecisionSelection<K>, template: Omit<InteractionPromptSpec, "fields">, fields: readonly ClarificationField<E, V>[]): ClarificationPreparation<E>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
factory-only；不 new，不自行发布或维持生命周期。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/bound-clarification.mts)，第 6 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#clarificationelement) · [场景指南](../../capabilities/semantic-interaction.md)
