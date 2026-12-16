---
name: dh-ext-model-http-embedding-decision-adapter
description: "非对话 embedding 候选决策；HttpEmbeddingDecisionAdapter，@kaicreator/dh-ext-model 0.11.11。"
---

# HttpEmbeddingDecisionAdapter

## 选择与边界
非对话 embedding 候选决策。
相似度不是概率；供应商配置版本非权重身份。
相近替代：`CliDecisionAdapter`（@kaicreator/dh-ext-model）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { HttpEmbeddingDecisionAdapter } from "@kaicreator/dh-ext-model";
```
公开构造器，按下列签名传参。
配置 profile/observe，交 TypedDecisionElement；infer 投影，按相似度/弃权合同验证。

## 实际声明与成员
安装包声明位置：`dist/embedding-decision.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(profile: EmbeddingDecisionProfile, observe?: (value: EmbeddingDecisionObservation) => void): HttpEmbeddingDecisionAdapter`
- `id` — `string`
- `infer` — `(projection: TypedDecisionProjection, signal: AbortSignal) => Promise<TypedDecisionResult>`；调用：`(projection: TypedDecisionProjection, signal: AbortSignal): Promise<TypedDecisionResult>`
- `limits` — `Readonly<{ requestBytes: number; responseBytes: number; timeoutMs: number; }>`
- `revision` — `string`
- `scoreSemantics` — `"cosine similarity, not calibrated probability"`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
相似度不是概率；供应商配置版本非权重身份。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/packages/ext-model/tests/professional.test.mjs#L15)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
