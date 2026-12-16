---
name: dh-ext-model-specialized-model-role
description: "将专项预测映射为类型化业务辅助角色；SpecializedModelRole，@kaicreator/dh-ext-model 0.11.11。"
---

# SpecializedModelRole

## 选择与边界
将专项预测映射为类型化业务辅助角色。
角色不授予业务权限，不用 evaluator 代替硬规则。
相近替代：`createPolicyRole`（@kaicreator/dh-ext-model）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { SpecializedModelRole } from "@kaicreator/dh-ext-model";
```
公开构造器，按下列签名传参。
构造 role/model/contract 或专用 factory，run 内独立 interpret/verify；仅消费真实 COMPLETE。

## 实际声明与成员
安装包声明位置：`dist/specialized/roles/index.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `<K extends ModelRoleKind, I, M, O>(role: K, model: SpecializedModelElement<I, M>, contract: ModelRoleContract<M, O>): SpecializedModelRole<K, I, M, O>`
- `model` — `SpecializedModelElement<I, M>`
- `role` — `K`
- `run` — `(root: NativeWorkflowContext, request: SpecializedInferenceRequest<I>, current: () => boolean) => Promise<StandardWorkflowOutcome<ModelRoleResult<K, O>>>`；调用：`(root: NativeWorkflowContext, request: SpecializedInferenceRequest<I>, current: () => boolean): Promise<StandardWorkflowOutcome<ModelRoleResult<K, O>>>`

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
角色不授予业务权限，不用 evaluator 代替硬规则。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[可运行包内示例](../examples/roles.mjs)，第 14 行。本轮实际验证的有限技术示例，不是模型质量或远程授权证据。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
