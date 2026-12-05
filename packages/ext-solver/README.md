# DomainHarness Ext Solver

可选、小规模精确离散资源调度组件。只使用公开 SDK Outcome 类型；无 Python、SciPy 或额外运行时依赖。宿主显式安装本包，核心 SDK 不依赖本包。

`solveResourceSchedule(input, limits)` 接受任务 ID、独占资源、整数时长、前序依赖、关闭时段和时限。搜索节点/时间有界；COMPLETE 为在该模型内证实最优，REJECT 为不可行，UNKNOWN 为输入不支持或未证实。最多 64 任务、4096 时间格；实际规模应按预算选择，较大问题使用可选专业求解器。同步调用，不承诺活动取消；不可直接用于执行外部效果。业务负责独立验证领域约束和结果。

```ts
import { solveResourceSchedule } from '@kaicreator/dh-ext-solver';
const outcome = solveResourceSchedule({
  tasks: [{id:'job', machine:'station', duration:2, after:[]}],
  horizon: 8, closed: {}
}, {maxNodes:10000, timeoutMs:100});
```

同合同专业实现对照（在 monorepo 根目录）：先构建 SDK 和 Ext，在隔离 Python 环境安装 SciPy，再执行 `DH_PYTHON=/path/to/venv/bin/python npm run test:ext`。同一 Workshop Workflow 以原生搜索及实际 SciPy MILP 分别求解并由业务验证器核验；未设置该变量仅运行原生测试，不声称双实现通过。专业 Python 依赖由宿主按需提供，不进入 SDK/Ext npm 依赖。

- planDependencies(tasks,maxTasks?,maxEdges?): bounded stable DAG topology/layers, earliest starts and critical path, rejects cycles/foreign edges. Ignores resource contention; combine with solveResourceSchedule when needed.

- solveAssignment(tasks,limits): exact bounded small one-to-one minimum nonnegative integer cost assignment; omitted edges forbidden, no feasible plan REJECT, budget exhausted UNKNOWN. Up to 16 tasks/resources; no general capacity solver.
