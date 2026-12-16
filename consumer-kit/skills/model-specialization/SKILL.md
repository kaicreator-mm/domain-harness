---
name: model-specialization
description: "DM0 对实际任务存在已测量质量、能力或成本缺口，需选择专项模型。"
---

# 领域模型特化

## 适用条件
DM0 对实际任务存在已测量质量、能力或成本缺口，需选择专项模型。

## 输入
确定性强对照、实际差距、用途与数据权限、固定场景族划分、资产目录和预算。

## 交付物
模型候选/配方选择记录、精确身份与投影、外置训练请求（确有必要时）、评价与采用条件。

## 实施步骤
1. 先固定同人口 DM0 对照、硬守卫、指标及 train/cal/dev/future 隔离；已有适用资产优先。
2. DM1 用专项预测、状态、策略、模拟或评价角色，选择现有9类架构资产；校验 artifact/runtime/schema/recipe 和特征语义。DM2 用结构化语义/分类适配，DM3 只做生成/辅助，不让 DM2 负责生成。
3. 按现有已验证 adaptive 示例加载真实模型，在原生 root 中独立验证预测及合法性；比较直接与组合的收益、成本及弃权。
4. 仅在实测缺口和数据许可满足时通过明确外部 trainer 配方训练；训练不在 SDK，先检查内容键缓存和实际重载，不读取保留评价集。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `createLinearModelElement` | `@kaicreator/dh-ext-model` | `dh-ext-model-create-linear-model-element` |
| `SpecializedModelElement` | `@kaicreator/dh-ext-model` | `dh-ext-model-specialized-model-element` |
| `createPolicyRole` | `@kaicreator/dh-ext-model` | `dh-ext-model-create-policy-role` |
| `TypedDecisionElement` | `@kaicreator/domain-harness` | `dh-core-typed-decision-element` |
| `ModelElement` | `@kaicreator/domain-harness` | `dh-core-model-element` |
| `splitDataset` | `@kaicreator/dh-ext-evaluation` | `dh-ext-evaluation-split-dataset` |
| `classificationMetrics` | `@kaicreator/dh-ext-evaluation` | `dh-ext-evaluation-classification-metrics` |

## 验证与停止条件
精确资产身份、特征顺序、角色、actual calls、强对照、合法性、预算和 split；没有净收益则保留 DM0/弃权。

## 反例与恢复
不按参数量猜质量，不为演示重训，不把权重可加载、格式合规或模型评分当生产资格。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/adaptive.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [domain-testing](../domain-testing/SKILL.md)
- [domain-evolution](../domain-evolution/SKILL.md)
