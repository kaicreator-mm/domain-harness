---
name: domain-analysis
description: "新领域、接入目标尚未明确；需要从需求提取可验证任务。"
---

# 领域分析与最小闭环

## 适用条件
新领域、接入目标尚未明确；需要从需求提取可验证任务。

## 输入
真实业务目标、领域对象与状态、现有入口和样例、已知规则、事实来源与权限、可接受的失败。

## 交付物
domain-brief.md：对象/状态、任务输入输出、合法性、事实来源、基线、UNKNOWN/ASK 边界、固定验收案例和不做事项。

## 实施步骤
1. 选择一个高频且有实际入口的任务，列出真实输入、输出及外部效果；仅把业务语义留在领域侧。
2. 区分观测事实、推断、待澄清和授权；找出现有确定性规则/算法，优先构建 DM0 基线。
3. 写出至少一个合法案例、非法案例和信息不足案例；定义可独立判定的结果与成本，不以模型分数替代事实。
4. 以最小报价示例为参照：领域持有价格和数量规则，文件解析与 Workflow 由 SDK 提供；在实际项目中用授权目录而非示例常量。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `readJson` | `@kaicreator/domain-harness` | `dh-core-read-json` |
| `resolveEvidence` | `@kaicreator/domain-harness` | `dh-core-resolve-evidence` |
| `InteractionElement` | `@kaicreator/domain-harness` | `dh-core-interaction-element` |
| `StandardWorkflowSession` | `@kaicreator/domain-harness` | `dh-core-standard-workflow-session` |

## 验证与停止条件
明确输入来源、业务合法性、真实入口及固定验收；没有足够规则或事实则 ASK/UNKNOWN，缺少权限则停止。

## 反例与恢复
不要先选模型或设计全领域图谱；无真实业务来源时只能标为技术 fixture，不称实际领域验证。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/sdk-only.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [domain-architecture](../domain-architecture/SKILL.md)
- [domain-testing](../domain-testing/SKILL.md)
