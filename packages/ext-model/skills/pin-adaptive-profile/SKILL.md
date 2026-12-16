---
name: dh-ext-model-pin-adaptive-profile
description: "固定领域自适应合同；pinAdaptiveProfile，@kaicreator/dh-ext-model 0.11.11。"
---

# pinAdaptiveProfile

## 选择与边界
固定领域自适应合同。
不是业务规则推断或自动模型登记。
相近替代：`pinAdaptiveManifest`（@kaicreator/dh-ext-model）；按任务选择，不要仅按名称猜测 API。

## 获取与调用
版本：0.11.11；Node >=22.12.0；公共包根导入。
```ts
import { pinAdaptiveProfile } from "@kaicreator/dh-ext-model";
```
从包根导入并直接调用，不构造类。
传 domain/schema/role/assessment/projection/authority/guard/budget 的明确配置；保留返回 pin。

## 实际声明与成员
安装包声明位置：`dist/adaptive/contracts/index.d.ts`。相关参数/返回类型以该包根的公开 d.ts 为准；不深导入内部实现。
- `(raw: AdaptiveDomainProfile): AdaptivePin<AdaptiveDomainProfile>`
无独立实例成员；使用上述调用合同。

## 验证与组合
按真实签名准备业务数据，执行后根据实际返回类型检查状态/错误/结果。StandardWorkflowOutcome 使用 status，只有 COMPLETE 才可消费 value；StandardFileOutcome 使用 kind，只有 SUCCEEDED 才可消费 value；DurableReply 仅 kind=accepted 可消费 value，unknown/rejected 保留。对其他结果类型、纯值或 throw API 按实际声明，不虚构 Outcome 包装。
不是业务规则推断或自动模型登记。
组合时显式复用相近组件或真实 root；来源、权限、结果及外部效果由宿主负责。模型预测不授予执行权。

## 示例与参考
[实际消费者/测试源](https://github.com/kaicreator-mm/domain-harness/blob/d3f4c152a33d0cc3f6a97a3466d2427e96b2683c/examples/evolution/v01111/dm1/adaptive/composition/verify.mjs#L72)。沿该用例查看后续实际调用及断言；此为历史源码见证，不代表本次重跑。
[包级说明及示例](../../README.md) · [包级导航](../../SKILL.md)
