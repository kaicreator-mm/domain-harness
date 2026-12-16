---
name: element-development
description: "已有算法、规则、数据查询或外部工具，需要形成可复用领域能力。"
---

# 封装领域专项 Element

## 适用条件
已有算法、规则、数据查询或外部工具，需要形成可复用领域能力。

## 输入
现有函数/工具真实签名、输入输出 schema、授权和资源约束、成功/失败基线。

## 交付物
领域组件或函数、显式类型及守卫、对照测试、领域 Skill；保留原实现引用。

## 实施步骤
1. 尽量复用现有纯函数；只有共享状态、生命周期或组合合同确实需要时才新增领域 Element。
2. 明确纯计算与实际外部效果；先封装同步或异步可信函数，输入验证、错误分类和输出验证分开。
3. 需要 Workflow 复用时继承真实 WorkflowElement 并实现 run；可调整区域仅通过可信 bindWorkflowFunction 和实际 root 运行；外部 CLI/HTTP 适配器使用可信 executable/URL、限额和 signal。
4. 编写与旧算法相同输入的结果对照，再增加非法输入/异常；关闭资源、保存真实失败，不吞掉 UNKNOWN。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `WorkflowElement` | `@kaicreator/domain-harness` | `dh-core-workflow-element` |
| `bindWorkflowFunction` | `@kaicreator/domain-harness` | `dh-core-bind-workflow-function` |
| `CliElement` | `@kaicreator/domain-harness` | `dh-core-cli-element` |
| `HttpElement` | `@kaicreator/domain-harness` | `dh-core-http-element` |
| `TypedDecisionElement` | `@kaicreator/domain-harness` | `dh-core-typed-decision-element` |

## 验证与停止条件
真实 public API、领域合同与原算法等价，失败传播；工具参数由宿主验证，效果与授权单独核验。

## 反例与恢复
不要封装任意模型生成 shell 命令、任意代码或虚假成功；不要为每个 DTO 新建 Element。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/sdk-only.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [workflow-development](../workflow-development/SKILL.md)
- [domain-testing](../domain-testing/SKILL.md)
