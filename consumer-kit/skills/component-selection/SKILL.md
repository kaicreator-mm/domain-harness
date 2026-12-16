---
name: component-selection
description: "已确定任务，但不确定哪一个 SDK 或 Ext 组件可以完成。"
---

# 组件选择与组合

## 适用条件
已确定任务，但不确定哪一个 SDK 或 Ext 组件可以完成。

## 输入
具体任务、已安装包版本、输入输出与资源约束、权威事实和效果边界。

## 交付物
component-plan.json（任务、包名、公开 symbol、Skill ID、用途、失败处理、可选替代）。

## 实施步骤
1. 读取已安装 SDK 根 Skill 或对应 Ext 包根 SKILL.md；在实际 index 中用 package+symbol 定位叶文件，不能凭名称猜测。
2. 先判断是否可用 DM0 完成：有限表达式、规则、查询或求解器；需要模型时再读实际角色/模型声明。
3. 用本目录 resolve.mjs 查询选中建设 Skill 的对应叶文件；按场景选择一两项阅读，不必将所有推荐载入上下文。
4. 检查真实获取方式：abstract 继承、factory 获得、borrowed 来自 root，公开构造器按 d.ts。对比输入、输出与边界后才调用。

## 组件选择（按需读取，不是强制依赖）
先使用 `resolve.mjs` 对实际安装项目核验选定叶文件；缺少可选包则选择适当替代或显式安装，不自动补权限。
| 公开组件 | 软件包 | Skill ID |
| --- | --- | --- |
| `BoundedExpressionElement` | `@kaicreator/domain-harness` | `dh-core-bounded-expression-element` |
| `BoundedQueryElement` | `@kaicreator/domain-harness` | `dh-core-bounded-query-element` |
| `solveResourceSchedule` | `@kaicreator/dh-ext-solver` | `dh-ext-solver-solve-resource-schedule` |
| `TypedDecisionElement` | `@kaicreator/domain-harness` | `dh-core-typed-decision-element` |
| `ModelElement` | `@kaicreator/domain-harness` | `dh-core-model-element` |
| `createLinearModelElement` | `@kaicreator/dh-ext-model` | `dh-ext-model-create-linear-model-element` |

## 验证与停止条件
包实际版本0.11.11、叶摘要及路径正确，真实 public root 导入；未知/缺失结果显式处理，最小调用通过。

## 反例与恢复
不猜构造器、深导入、未知 symbol 或将缺失包自动安装；不混淆相似度、业务事实和授权。
若不满足输入合同或权限，停止相关效果并保留真实结果；修复后只重跑受影响范围。

## 实际示例
[精确版本现有示例](https://github.com/kaicreator-mm/domain-harness/blob/5406e32195e79971100d77eb7d1e1fdfdfe8c7d8/examples/domain-app/v01111-final/lookup.mjs)。该链接是历史已验证的代码或指南入口，不表示本建设 Skill 本身已由 LLM 自主执行。使用 A01 安装包，在独立项目中运行对应示例及测试；不能用复制示例代替真实业务输入。

## 后续 Skill
- [element-development](../element-development/SKILL.md)
- [workflow-development](../workflow-development/SKILL.md)
