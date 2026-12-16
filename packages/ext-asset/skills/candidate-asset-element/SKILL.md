---
name: dh-ext-asset-candidate-asset-element
description: "不可变候选资产与未来选择；CandidateAssetElement，@kaicreator/dh-ext-asset 0.11.11。"
---

# CandidateAssetElement

## 选择与边界
不可变候选资产与未来选择。
没有全局 active pointer、CAS 或权重存储；宿主持久化。
相近替代：`SourceEvidenceElement`（@kaicreator/dh-ext-evidence）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { CandidateAssetElement } from "@kaicreator/dh-ext-asset";
```
公开构造器，按下列签名传参。
可信目录及 rootContract，store/read 精确 ref；adopt/rollback 独立 verify/authorize/current 后返回 Selection。

## 实际声明与成员
安装包声明位置：`dist/index.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<T extends FingerprintValue>(dir: string, rootContract: string): CandidateAssetElement<T>`
- `adopt` — `(selection: Selection, candidateRef: string, verify: (asset: Asset<T>) => Promise<Outcome<{ validationRef: string; }>>, authorize: (ref: string, validationRef: string) => boolean, current: () => boolean) => Promise<Outcome<Selection>>`；调用：`(selection: Readonly<{ activeRef: string; baselineRef: string; feedbackRef?: string; }>, candidateRef: string, verify: (asset: Readonly<{ id: string; revision: string; rootContract: string; sourceRef: string; content: T; }>) => Promise<Outcome<{ validationRef: string; }>>, authorize: (ref: string, validationRef: string) => boolean, current: () => boolean): Promise<Outcome<Readonly<{ activeRef: string; baselineRef: string; feedbackRef?: string; }>>>`
- `read` — `(ref: string) => Promise<Asset<T>>`；调用：`(ref: string): Promise<Readonly<{ id: string; revision: string; rootContract: string; sourceRef: string; content: T; }>>`
- `rollback` — `(selection: Selection, verify: (asset: Asset<T>) => Promise<Outcome<{ validationRef: string; }>>, authorize: (ref: string, validationRef: string) => boolean, current: () => boolean) => Promise<Outcome<Selection>>`；调用：`(selection: Readonly<{ activeRef: string; baselineRef: string; feedbackRef?: string; }>, verify: (asset: Readonly<{ id: string; revision: string; rootContract: string; sourceRef: string; content: T; }>) => Promise<Outcome<{ validationRef: string; }>>, authorize: (ref: string, validationRef: string) => boolean, current: () => boolean): Promise<Outcome<Readonly<{ activeRef: string; baselineRef: string; feedbackRef?: string; }>>>`
- `store` — `(asset: Asset<T>) => Promise<string>`；调用：`(asset: Readonly<{ id: string; revision: string; rootContract: string; sourceRef: string; content: T; }>): Promise<string>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
没有全局 active pointer、CAS 或权重存储；宿主持久化。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/examples/evolution/v01111/dm1/adaptive/evolution/verify.mjs#L140)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
