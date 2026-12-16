---
name: dh-core-invalidate-evidence
description: "按变化及显式依赖失效证据；invalidateEvidence，@kaicreator/domain-harness 0.11.11。"
---

# invalidateEvidence

## 选择与边界
按变化及显式依赖失效证据。
不自动推断依赖或修改数据源。
相近替代：`resolveEvidence`（@kaicreator/domain-harness）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { invalidateEvidence } from "@kaicreator/domain-harness";
```
从包根导入并直接调用，不构造类。
提供 keys/changed/declarations/limits；重新获取失效证据；未声明依赖保守失效。

## 实际声明与成员
安装包声明位置：`dist/standard-evidence.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<K extends string>(keys: readonly K[], changed: readonly K[], declarations: readonly EvidenceDependency<K>[], limits: Readonly<{ maxItems: number; maxDependencies: number; }>): EvidenceInvalidation<K>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不自动推断依赖或修改数据源。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/domain-harness/tests/core/language-native-clarification.test.ts#L266)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[完整签名及合同类型](../../capabilities.md#invalidateevidence) · [场景指南](../../capabilities/semantic-interaction.md)
