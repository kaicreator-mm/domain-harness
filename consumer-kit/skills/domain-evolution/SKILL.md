---
name: domain-evolution
description: "已有实际运行及验证反馈，确实需要改进候选、修复或增长。"
---

# 反馈驱动领域进化

## 适用条件
已有实际运行及验证反馈，确实需要改进候选、修复或增长。

## 输入
真实 run/plan/profile/manifest/facts/input 与独立 observation、现有资产、合法性与预算、授权采用策略。

## 交付物
已验证反馈、候选决策、外部派生请求或 KEEP/ABSTAIN、下一次运行的选择和可回退证据。

## 实施步骤
1. 绑定真实运行身份并独立评价；去重反馈，拒绝冲突或未观察记录。用 pinAdaptiveFeedback 保存实际计数和结果。
2. 按已验证的 profile/manifest/plan 选择路线；当现有 DM0 足够或同质量更低成本时 KEEP；候选缺失或证据不足时弃权。
3. 只有真实缺口才 pinAdaptiveDerivation 并交外部训练/派生；保留数据 split、recipe、budget、原资产身份，不直接执行训练。
4. 采用前验证精确候选与授权、当前性、守卫；未来运行才切换，保留已在途旧模型 pin，失败可回滚。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `pinAdaptiveProfile` | `@kaicreator/dh-ext-model` | `dh-ext-model-pin-adaptive-profile` |
| `pinAdaptiveManifest` | `@kaicreator/dh-ext-model` | `dh-ext-model-pin-adaptive-manifest` |
| `selectAdaptivePlan` | `@kaicreator/dh-ext-model` | `dh-ext-model-select-adaptive-plan` |
| `executeAdaptivePlan` | `@kaicreator/dh-ext-model` | `dh-ext-model-execute-adaptive-plan` |
| `pinAdaptiveFeedback` | `@kaicreator/dh-ext-model` | `dh-ext-model-pin-adaptive-feedback` |
| `pinAdaptiveDerivation` | `@kaicreator/dh-ext-model` | `dh-ext-model-pin-adaptive-derivation` |
| `CandidateAssetElement` | `@kaicreator/dh-ext-asset` | `dh-ext-asset-candidate-asset-element` |

## 验证与停止条件
实际 run 与 feedback 精确关联，负向 stale/denied/错误反馈/guard 被拒；下一次运行及回滚证据独立。

## 反例与恢复
不将候选目录当全局 active pointer，不自动采用未验证模型，不伪造反馈或将训练成功当业务效果。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/evolution/v01111/dm1/adaptive/evolution/verify.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [domain-testing](../domain-testing/SKILL.md)
- [model-specialization](../model-specialization/SKILL.md)
