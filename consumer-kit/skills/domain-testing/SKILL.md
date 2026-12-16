---
name: domain-testing
description: "任何新组件、Workflow、模型或接入路径要验证。"
---

# 领域评价与诊断

## 适用条件
任何新组件、Workflow、模型或接入路径要验证。

## 输入
固定案例和场景族、强基线、独立业务 guard、实际输出和成本、明确环境。

## 交付物
可执行测试、结果/证据清单、固定分母、失败分类、修复建议及尝试经验。

## 实施步骤
1. 预先定义合法性、效用、覆盖和成本；技术 fixture 与实际业务案例分开，固定分母。
2. 执行强确定性基线与候选，记录每项状态、实际调用/时延及声明 work，不能把声明 work 当实测速率。
3. 测试 malformed、拒绝、过期、缺失包、UNKNOWN、预算和回滚（仅相关场景）；独立守卫核对真实结果。
4. 保留失败、跳过及未验证原因，修复后精确重跑受影响范围；不降低门槛或覆盖原 HOLD。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `classificationMetrics` | `@kaicreator/dh-ext-evaluation` | `dh-ext-evaluation-classification-metrics` |
| `splitDataset` | `@kaicreator/dh-ext-evaluation` | `dh-ext-evaluation-split-dataset` |
| `routeWorkflowOutcome` | `@kaicreator/domain-harness` | `dh-core-route-workflow-outcome` |
| `SourceEvidenceElement` | `@kaicreator/dh-ext-evidence` | `dh-ext-evidence-source-evidence-element` |
| `solveResourceSchedule` | `@kaicreator/dh-ext-solver` | `dh-ext-solver-solve-resource-schedule` |

## 验证与停止条件
可复现输入、实际输出、身份、对照、失败与证据；CI 精确 SHA 及退出状态，注明未运行。

## 反例与恢复
不只测试成功路径，不漏掉失败/弃权分母；历史报告不算重新验证，确定性 Skill lookup 不是 LLM 效果。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/verify.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [domain-evolution](../domain-evolution/SKILL.md)
- [legacy-integration](../legacy-integration/SKILL.md)
