# DomainHarness Python v0.1.0 · 核心规划

[Product](Product.md) → [L2](L2.md) → [Task DAG](TASK_DAG.md) → [L3](L3.md) · [206 项映射](API.tsv) · [R6 隔离验收](R6.md)

状态为 **PLANNING_ONLY**。当前交付为可审查设计。没有产品冻结、独立评审、任务派发、源码实现或发布结论。没有修改 xModel-Ext。规划采用 Version Branch Mode，规划分支 planning/python-v0.1.0-core 仅承载文档和静态检查。

## 固定依据

- [TS 0.11.11 公开入口](https://github.com/kaicreator-mm/domain-harness/blob/7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5/packages/domain-harness/src/index.ts)，核心清单按此提交统计。不是 main 的旧版 API。
- [项目固定 ADS 4.18.0](https://github.com/kaicreator-mm/ai-development-standard/tree/2c395c55569fe2edf3f4135f12d3d069e526d0b7)，采用 DEVELOPMENT_WORKFLOW、TASK_DECOMPOSITION_STANDARD 和 TASK_DAG_GOVERNANCE_STANDARD。R6 自身的 ADS 版本不改变本项目的 pin。
- [架构边界](../../../specs/domain-harness/architecture.md)。TS Profile 的特定语言约束通过 [Python 合同](L2.md) 显式适配，未改写现行规范。

## 复核顺序

1. 对本目录精确提交做独立 Product Review，核实无 Ext、无 R6 开发依赖及平台范围。Product authority 记录明确冻结后再将下游草案作为正式设计处理。
2. 复核 L2 风险、语言映射、持久化与外部效果，未决重大架构假设须先取得证据。独立审核图及 25 张实施卡的一致性，依次记录 L2 与 Task DAG 冻结。L3 随适用任务绑定已审版本。
3. 冻结后才实例化原生依赖，核对无差异并按授权启用任务领取。候选阶段不创建执行 Issue。变更受影响上游后，重新核对下游版本和审查。
4. 本目录执行 `python3 check.py`。在完整仓库还会比对根导出及声明定位。静态校验不授予冻结权，也不代表 Python 实现已通过。

## 交付判定

入口从 A01 开始。V01、V02 共享同一候选 wheel。V03 核对安装、差异、独立验证和回退记录。任何未核实能力不得宣称等价。Ext 另行规划，无预留空包。
