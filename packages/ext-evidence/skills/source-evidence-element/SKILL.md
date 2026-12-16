---
name: dh-ext-evidence-source-evidence-element
description: "记录真实 source→plan→verify 观察；SourceEvidenceElement，@kaicreator/dh-ext-evidence 0.11.11。"
---

# SourceEvidenceElement

## 选择与边界
记录真实 source→plan→verify 观察。
哈希非真实性/权限；不存储或自动诊断。
相近替代：`CandidateAssetElement`（@kaicreator/dh-ext-asset）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { SourceEvidenceElement } from "@kaicreator/dh-ext-evidence";
```
公开构造器，按下列签名传参。
每个 run 一个 recorder；observe 真实输入/输出与关联，finish 实际 outcome；验证 lineage。

## 实际声明与成员
安装包声明位置：`dist/index.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<D extends string = string>(domain: D, assetRevision: string): SourceEvidenceElement<D>`
- `finish` — `(outcome: StandardWorkflowOutcome<unknown>, runRef?: string) => { schema: string; domain: D; assetRevision: string; runRef: string | null; terminal: { outputDigest: string; status: "REJECT" | "ASK" | "WAIT" | "UNKNOWN" | "FAILED" | "COMPLETE"; } | { reason: string; status: "REJECT" | "ASK" | "WAIT" | "UNKNOWN" | "FAILED" | "COMPLETE"; }; validation: string; rows: { readonly ref: string; readonly runId: string; readonly scopeId: string; readonly stage: ObservedValue["stage"]; readonly implementation: string; readonly revision: string; readonly inputDigest: string; readonly input: unknown; readonly outputDigest?: string; readonly output?: unknown; readonly status: string; readonly reason?: string; }[]; lineage: { fromRef: string; toRef: string; valueDigest: string; relation: "passed_as_input"; }[]; }`；调用：`(outcome: StandardWorkflowOutcome<unknown>, runRef?: string): { schema: string; domain: D; assetRevision: string; runRef: string; terminal: { outputDigest: string; status: "REJECT" | "ASK" | "WAIT" | "UNKNOWN" | "FAILED" | "COMPLETE"; } | { reason: string; status: "REJECT" | "ASK" | "WAIT" | "UNKNOWN" | "FAILED" | "COMPLETE"; }; validation: string; rows: { readonly ref: string; readonly runId: string; readonly scopeId: string; readonly stage: "source" | "plan" | "verify"; readonly implementation: string; readonly revision: string; readonly inputDigest: string; readonly input: unknown; readonly outputDigest?: string; readonly output?: unknown; readonly status: string; readonly reason?: string; }[]; lineage: { fromRef: string; toRef: string; valueDigest: string; relation: "passed_as_input"; }[]; }`
- `observe` — `(v: ObservedValue) => void`；调用：`(v: ObservedValue): void`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
哈希非真实性/权限；不存储或自动诊断。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/scripts/tests/ext-expansion.test.mjs#L89)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
