---
name: domain-harness-construction
description: "从实际领域需求建设、接入、验证和进化 Domain Harness 0.11.11。"
---

# Domain Harness 建设级导航

先明确需求和已有真实入口。先用一个可验证的任务闭环，再按缺口选择工具/模型。构建 Skill 只指导工程过程，不增加 SDK API，不授予运行外部效果的权限。

| 阶段 | 读取 |
| --- | --- |
| 领域分析与最小闭环 | [domain-analysis](domain-analysis/SKILL.md) |
| 领域 Harness 架构 | [domain-architecture](domain-architecture/SKILL.md) |
| 组件选择与组合 | [component-selection](component-selection/SKILL.md) |
| 封装领域专项 Element | [element-development](element-development/SKILL.md) |
| 领域 Workflow 实施 | [workflow-development](workflow-development/SKILL.md) |
| 领域知识与规则建设 | [knowledge-construction](knowledge-construction/SKILL.md) |
| 领域模型特化 | [model-specialization](model-specialization/SKILL.md) |
| 反馈驱动领域进化 | [domain-evolution](domain-evolution/SKILL.md) |
| 领域评价与诊断 | [domain-testing](domain-testing/SKILL.md) |
| 已有项目渐进接入 | [legacy-integration](legacy-integration/SKILL.md) |

## 选择和验证
新项目从 domain-analysis 开始；已有项目从 legacy-integration 开始。然后按 domain-architecture、component-selection 选择最小结构。根据实际任务选择 element/workflow/knowledge/model，最后 domain-testing；只有实际反馈缺口才 domain-evolution。不要将十份建设指南或115份叶 Skill 一次加载。

使用 A01 安装指南（../distribution/README.md）。例如，在已安装项目执行：
`node /path/to/consumer-kit/skills/resolve.mjs /path/to/app workflow-development --component StandardWorkflowSession --read`
查询实际安装的单个叶 Skill。无 --component 时只列推荐组件状态，不输出叶正文。未安装包返回 PACKAGE_UNAVAILABLE，不自动安装；版本、文件摘要或路径不一致停止。

现有 SDK 文件返回 kind SUCCEEDED、Workflow status COMPLETE、Durable kind accepted；保留独立结果合同。R4 实际示例见 index.json 精确 source refs。不要猜测 API，不深导入，不改变 SDK 包版本，不把演示当生产验证。
