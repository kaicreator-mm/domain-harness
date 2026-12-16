---
name: workflow-development
description: "有明确领域任务和组件，需要组合执行、结果验证、交互或持久化。"
---

# 领域 Workflow 实施

## 适用条件
有明确领域任务和组件，需要组合执行、结果验证、交互或持久化。

## 输入
领域任务、合法性规则、已选组件、可信上下文与预算、终态定义。

## 交付物
可执行原生 Workflow、测试、作用域与资源设置、终态处理和恢复规则。

## 实施步骤
1. 用已验证报价示例实现一条原生路径；WorkflowElement 是抽象合同，StandardWorkflowSession.run 提供真实 root。
2. 有终态校验的 managed Workflow 传显式 current、knowledge、limits 和 executionFlow；按实际 call/step/depth/work 设额度。
3. 通过 root.invokeOutcome 等实际接口组织调用；区分文件 kind SUCCEEDED、Workflow status COMPLETE、Durable kind accepted，穷尽 REJECT/ASK/WAIT/UNKNOWN/FAILED。
4. 复杂交互读 InteractionElement；跨重启确有需求才用 store.bind 持久化及实际 resume，避免重复效果。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `WorkflowElement` | `@kaicreator/domain-harness` | `dh-core-workflow-element` |
| `StandardWorkflowSession` | `@kaicreator/domain-harness` | `dh-core-standard-workflow-session` |
| `NativeWorkflowContext` | `@kaicreator/domain-harness` | `dh-core-native-workflow-context` |
| `routeWorkflowOutcome` | `@kaicreator/domain-harness` | `dh-core-route-workflow-outcome` |
| `InteractionElement` | `@kaicreator/domain-harness` | `dh-core-interaction-element` |
| `DurableWorkflowElement` | `@kaicreator/domain-harness` | `dh-core-durable-workflow-element` |

## 验证与停止条件
成功、非法、过期、预算不足均实际验证；独立 terminal guard，资源释放，真实终态记录。

## 反例与恢复
不伪造 root，不将外部效果执行或 WAIT 自动当成功，不放宽预算掩盖失败。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/solver.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [domain-testing](../domain-testing/SKILL.md)
- [domain-evolution](../domain-evolution/SKILL.md)
