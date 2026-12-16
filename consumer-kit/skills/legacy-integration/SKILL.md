---
name: legacy-integration
description: "已有真实项目，要消费 SDK 而不大规模重构。"
---

# 已有项目渐进接入

## 适用条件
已有真实项目，要消费 SDK 而不大规模重构。

## 输入
现有仓库精确 SHA、实际入口、依赖及构建方式、现有对照、授权的变更范围。

## 交付物
接入计划、独立 pilot 或 adapter、实际等价性证据、依赖锁、回退步骤。

## 实施步骤
1. 读取实际代码入口和测试；选择一个高频、可验证、不改变默认行为的闭环，先跑原基线。
2. 使用 A01 分发在独立消费者安装必要包；在 pilot 中复用实际算法/知识/工具，通过领域 adapter 接入真实 Workflow。
3. 以相同输入对比原路径和新路径，检查输出、错误、成本、外部效果边界；原项目默认分支和配置不改。
4. 验证并记录 exact source、依赖锁、实际测试和回退方式；如没有源码/权限或必要环境，明确 HOLD，不用虚构 fixture 冒充真实接入。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `WorkflowElement` | `@kaicreator/domain-harness` | `dh-core-workflow-element` |
| `StandardWorkflowSession` | `@kaicreator/domain-harness` | `dh-core-standard-workflow-session` |
| `ExternalWorkflowElement` | `@kaicreator/domain-harness` | `dh-core-external-workflow-element` |
| `CliElement` | `@kaicreator/domain-harness` | `dh-core-cli-element` |
| `SourceEvidenceElement` | `@kaicreator/dh-ext-evidence` | `dh-ext-evidence-source-evidence-element` |
| `CandidateAssetElement` | `@kaicreator/dh-ext-asset` | `dh-ext-asset-candidate-asset-element` |

## 验证与停止条件
真实项目入口、原基线与 SDK 实际调用三者齐备；独立 pilot 可回退；无法验证的内容明确保留。

## 反例与恢复
不强行迁移全仓、不覆盖已有 lockfile、不要改变其他项目默认行为或凭模板证明接入成功。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/README.md)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [domain-architecture](../domain-architecture/SKILL.md)
- [domain-testing](../domain-testing/SKILL.md)
