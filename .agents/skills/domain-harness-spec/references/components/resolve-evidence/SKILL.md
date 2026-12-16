---
name: dh-core-resolve-evidence
description: "组织当前证据的已确定/冲突/缺失；resolveEvidence，@kaicreator/domain-harness 0.11.11。"
---

# resolveEvidence

## 选择与边界
组织当前证据的已确定/冲突/缺失。
遍历 complete 不等于事实全部确定；不会取数。
相近替代：`invalidateEvidence`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { resolveEvidence } from "@kaicreator/domain-harness";
```
从包根导入并直接调用，不构造类。
提供 requirements、真实 observations、context 和 equality/rank；检查每个 requirement。

## 实际声明与成员
安装包声明位置：`dist/standard-evidence.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<K extends string, V>(requirements: readonly EvidenceRequirement<K>[], observations: readonly EvidenceObservation<K, V>[], context: EvidenceContext, policy: Readonly<{ equal: (key: K, left: V, right: V) => boolean; rank?: (observation: EvidenceObservation<K, V>) => number; }>, maxItems: number): EvidenceResolution<K, V>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
遍历 complete 不等于事实全部确定；不会取数。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际示例源](../../examples/bound-clarification.mts)，第 4 行。既有示例，非本轮重复执行。
[完整签名及合同类型](../../capabilities.md#resolveevidence) · [场景指南](../../capabilities/semantic-interaction.md)
