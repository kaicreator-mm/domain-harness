# Ext Solver 能力索引

- Package: @kaicreator/dh-ext-solver；Node >=22.12，静态根导入。
- Function: solveResourceSchedule(input:ResourceScheduleInput, limits:ResourceScheduleLimits): StandardWorkflowOutcome<ResourceSchedule>。
- 适用：小规模离散独占资源、有前序和关闭时段的最短完成时间问题。
- 限制：不是领域规则验证器，不执行效果；预算不足 UNKNOWN。调用者用真实业务验证器检查结果。更大规模按需选择专业 solver。
- 使用及资源限制见 README.md；可运行测试 tests/schedule.test.mjs。

- planDependencies(tasks,maxTasks?,maxEdges?): bounded stable DAG topology/layers, earliest starts and critical path, rejects cycles/foreign edges. Ignores resource contention; combine with solveResourceSchedule when needed.

- solveAssignment(tasks,limits): exact bounded small one-to-one minimum nonnegative integer cost assignment; omitted edges forbidden, no feasible plan REJECT, budget exhausted UNKNOWN. Up to 16 tasks/resources; no general capacity solver.
