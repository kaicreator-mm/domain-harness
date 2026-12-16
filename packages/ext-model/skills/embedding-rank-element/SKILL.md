---
name: dh-ext-model-embedding-rank-element
description: "用真实向量对文本候选排序；EmbeddingRankElement，@kaicreator/dh-ext-model 0.11.11。"
---

# EmbeddingRankElement

## 选择与边界
用真实向量对文本候选排序。
不是 cross encoder、概率或事实；批次有限。
相近替代：`rankVectors`（@kaicreator/dh-ext-model）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { EmbeddingRankElement } from "@kaicreator/dh-ext-model";
```
公开构造器，按下列签名传参。
传 EmbeddingElement，rank(query,candidates,limit,signal)，保留 actual provider identity。

## 实际声明与成员
安装包声明位置：`dist/ranking.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(embedding: EmbeddingElement): EmbeddingRankElement`
- `rank` — `(query: string, candidates: readonly TextCandidate[], limit: number, signal?: AbortSignal) => Promise<TextRankingResult>`；调用：`(query: string, candidates: readonly TextCandidate[], limit: number, signal?: AbortSignal): Promise<TextRankingResult>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不是 cross encoder、概率或事实；批次有限。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/scripts/tests/ext-composition.test.mjs#L43)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
