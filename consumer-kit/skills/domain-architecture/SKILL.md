---
name: domain-architecture
description: "领域 brief 已明确，需要选择工程结构、运行边界和依赖。"
---

# 领域 Harness 架构

## 适用条件
领域 brief 已明确，需要选择工程结构、运行边界和依赖。

## 输入
domain-brief、现有项目入口、团队/部署约束、SDK 安装清单及可选 Ext。

## 交付物
architecture.md 与最小项目结构：领域合同、Workflow、适配器、测试、资产引用、版本依赖和责任边界。

## 实施步骤
1. 简单场景保留一个 package；多个独立模块才使用 Git monorepo，按领域合同、执行、外部适配与评价划分，避免空模块。
2. 从 A01 精确 tarball 安装开始，只选择必要 Ext；使用公共根入口，不依赖 SDK 源码树。
3. 领域负责业务状态、事实、权限、守卫、反馈；SDK 负责原生运行及结果合同。模型或外部工具通过显式边界，不直连业务效果。
4. 持久任务才使用 store；复杂可调整区域才引入绑定和区域。先实现一条端到端路径，再依据真实需求扩展。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `WorkflowElement` | `@kaicreator/domain-harness` | `dh-core-workflow-element` |
| `StandardWorkflowSession` | `@kaicreator/domain-harness` | `dh-core-standard-workflow-session` |
| `ClientWorkflowStoreElement` | `@kaicreator/domain-harness` | `dh-core-client-workflow-store-element` |
| `ExternalWorkflowElement` | `@kaicreator/domain-harness` | `dh-core-external-workflow-element` |
| `SourceEvidenceElement` | `@kaicreator/dh-ext-evidence` | `dh-ext-evidence-source-evidence-element` |

## 验证与停止条件
外部消费者实际安装、调用、验证；职责归属清楚，缺失 Ext 明确报不可用，SDK-only 不加载可选包。

## 反例与恢复
不创建第二套 Workflow 调度器、通用 Agent 或跨领域全局模型指针；不为简单需求预先引入 DM1–DM3。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/README.md)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [component-selection](../component-selection/SKILL.md)
- [workflow-development](../workflow-development/SKILL.md)
