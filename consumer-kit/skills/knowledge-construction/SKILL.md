---
name: knowledge-construction
description: "任务依赖领域事实、检索、实体关系或规则。"
---

# 领域知识与规则建设

## 适用条件
任务依赖领域事实、检索、实体关系或规则。

## 输入
授权来源、对象 schema、实体 ID、关系类型、规则版本、时间/来源、可见性。

## 交付物
领域知识合同、来源映射、规则/查询数据、证据完整性检查及小规模验收样例。

## 实施步骤
1. 先盘点现有知识及规则；区分真实事实、领域假设、模型推断与缺失项，记录 source/revision/scope。
2. 用结构化解析和 validateRecord 校验输入，域侧建立唯一键、关系方向、时间及冲突规则；不将任意文本直接当事实。
3. 按需用 GraphQueryElement、LexicalSearchElement 或决策表查找候选；由领域规则独立决定有效性，resolveEvidence 归纳缺失及冲突。
4. 记录 source→observation→验证证据；依据明确依赖失效过期事实，保留来源，只有实际缺口才新增数据。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `validateRecord` | `@kaicreator/dh-ext-data` | `dh-ext-data-validate-record` |
| `GraphQueryElement` | `@kaicreator/domain-harness` | `dh-core-graph-query-element` |
| `LexicalSearchElement` | `@kaicreator/dh-ext-knowledge` | `dh-ext-knowledge-lexical-search-element` |
| `matchDecisionRows` | `@kaicreator/dh-ext-rule` | `dh-ext-rule-match-decision-rows` |
| `resolveEvidence` | `@kaicreator/domain-harness` | `dh-core-resolve-evidence` |
| `invalidateEvidence` | `@kaicreator/domain-harness` | `dh-core-invalidate-evidence` |
| `SourceEvidenceElement` | `@kaicreator/dh-ext-evidence` | `dh-ext-evidence-source-evidence-element` |

## 验证与停止条件
真实来源、版本、作用域，明确冲突/缺失及截断；负例证明不错误采用过期/无权事实。

## 反例与恢复
不默认使用向量或图数据库，不自动合并冲突，不把检索相似度当真实性；受限数据不因目录存在而可读。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/.agents/skills/domain-harness-spec/references/examples/structured-data.mts)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [workflow-development](../workflow-development/SKILL.md)
- [domain-testing](../domain-testing/SKILL.md)
