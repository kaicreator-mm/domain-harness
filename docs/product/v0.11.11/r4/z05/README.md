# 0.11.x — experience and methodology entry

## Evidence index

Read [experience-index.json](./experience-index.json) for immutable source locators, exact scoped receipt attempt pointers, historical evidence tiers, stage lineage and residual gaps. [issue-receipt-backfill.json](./issue-receipt-backfill.json) supplements R1–R3 CI experience from actual GitHub issue receipts; these are not new executions. [method-cards.json](./method-cards.json) provides reusable decisions.

**Coverage:** 781 unique source locators (including 217 named experience/attempt/ledger/methodology files), 46 scoped receipt locators and 194 explicit attempt references in .11 receipts. Eight CI records consolidated from eleven exact issue comments; some overlap earlier ledgers. Counts overlap and are not a total of distinct jobs. The older R5.8/R5.9 reference denominator is 1,202 known contexts, with 110 direct status or context and 1,092 source-reported only; zero reference-only within that denominator. Not all direct context is complete raw logging. Existing cross-version synthesis indexes 73 documents, 659 steps and 582 assets. Preserve prior 30 methods, 43 training records and 11 model-processing records rather than regenerate them.

## Reusable method cards

### 01. M01-NATIVE-FIRST

**触发：** 领域规则充分且可解释时
**方法：** 先建立确定性 DM0 和强对照；学习模型仅处理确有剩余价值的任务。
**避免：** 不要用弱规则基线制造模型收益，也不要以预测替代硬约束。
**验证：** 比较同一场景的合法性、效用、成本；保留全路由 DM0 优胜证据。
证据：[ac04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac04/acceptance.json) · [me04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r2/me04/acceptance.json)

### 02. M02-SPLIT-AND-REUSE

**触发：** 已有模拟数据或计划扩充训练时
**方法：** 以场景族隔离 train/cal/dev/future；先索引真实已有数据、用途和准入，只有实际缺口才补。
**避免：** 目标数量不等于交付；候选、训练槽、重放计数不得相加；已暴露数据不称盲测。
**验证：** 核对源、族、split、用途收据和固定分母；保留未准入状态。
证据：[r59-final-convergence/existing-data-first-reuse-batch.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r59-final-convergence/existing-data-first-reuse-batch.json) · [z03/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z03/acceptance.json)

### 03. M03-FEATURE-CONTRACT

**触发：** 领域派生或加载已训练资产时
**方法：** 固定完整投影及特征顺序、模型/schema/recipe/runtime SHA；使用简单且机制相关的特征优先验证。
**避免：** 宽度相同不意味着语义相同；不能把兼容替代当原权重恢复。
**验证：** 核对实际 artifact 和 runtime digest、精确投影、cal/dev 及独立合法性守卫。
证据：[ac02/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac02/acceptance.json) · [z03/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z03/acceptance.json)

### 04. M04-BOUNDED-FIT

**触发：** 确有新能力、质量或成本缺口时
**方法：** 冻结数据、配方、资源限额和评价；外部有限训练；按内容键复用已成功 fit 并验证 reload。
**避免：** 避免无证据的全模型重训、大规模笛卡尔搜索、先消费 future 再修模型。
**验证：** 验证实际更新、权重摘要、重载、真实原生消费和独立对照；失败与预算停止保留。
证据：[ac02/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac02/acceptance.json) · [r58-design/l01-recipe-and-production-handoff.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r58-design/l01-recipe-and-production-handoff.json)

### 05. M05-COMPARABLE-ROUTES

**触发：** 直接模型、组合、确定性方案竞争时
**方法：** 按完整路线身份、同人口同评价校准、覆盖、预算和成本比较；同质时优先低成本。
**避免：** 不可将单组件分数授权给完整组合；不因更多模型推断提升。
**验证：** 真实模型调用计数、实际弃权、非法路线拒绝、强 DM0 与组合对照。
证据：[ac01/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac01/acceptance.json) · [ac04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac04/acceptance.json)

### 06. M06-AUTHORITY-OUTCOMES

**触发：** 工作流对外部效果或不完整信息作决策时
**方法：** 授权/当前性/业务硬守卫由宿主独立验证；区分文件 kind SUCCEEDED、Workflow status COMPLETE、Durable kind accepted。
**避免：** 拒绝或 UNKNOWN 不等于成功，不把模型输出或摘要当授权；不盲重试效果。
**验证：** 实际 denied/stale/unavailable/guard/预算负向；终态校验需要 managed control。
证据：[z02/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z02/acceptance.json) · [z04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z04/acceptance.json) · [integration/receipt.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/m02/integration/receipt.json)

### 07. M07-FEEDBACK-LIFECYCLE

**触发：** 真实反馈提示修复或增长时
**方法：** 观察真实 outcome，绑定 run/plan/facts/input/profile/manifest；验证去重后提出 KEEP/SWITCH/DERIVE 等，采用和回滚独立授权。
**避免：** 不允许伪造反馈、全局 active 指针覆盖在途调用或结构 pin 代替事实。
**验证：** 旧任务保持旧资产，后续才切换；保留回滚及冲突/未观察负例。
证据：[ac03/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac03/acceptance.json) · [z04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z04/acceptance.json)

### 08. M08-NEGATIVE-RESULT

**触发：** 回归、持平、成本增长或首次 HOLD 时
**方法：** 保留原冻结、结果及适用条件，明确失败原因证据等级；仅有限预冻结补充验证，不覆盖原负结果。
**避免：** 不将 graph/set mixed 或 queue 负结果写成胜利；避免挑选样本或虚报训练收益。
**验证：** 检查初始 HOLD 与后续独立组结果并存，比较实际效用与声明工作量而非虚称速度。
证据：[ac04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac04/acceptance.json) · [me04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r2/me04/acceptance.json) · [r58-design/experience-recovery-negative-causal-refinement-01.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r58-design/experience-recovery-negative-causal-refinement-01.json)

### 09. M09-DM2-DM3-BOUNDARY

**触发：** 语义理解、报告生成或教师协助时
**方法：** DM2 结构语义/分类，DM3 生成；逐用途绑定 exact model/scope/contract，优先复用既有 recipe 和证据。
**避免：** 不把技术 fit 或生成格式正确等同真实质量；不外推到全领域或重启未准入训练。
**验证：** 使用对应原始负结果、scope 资格、实际模型比较和当前用途限制。
证据：[r58-design/l01-recipe-and-production-handoff.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r58-design/l01-recipe-and-production-handoff.json) · [r59-final-convergence/delivery-ledger.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r59-final-convergence/delivery-ledger.json)

### 10. M10-SKILL-PROGRESSIVE

**触发：** LLM 或 Coding Agent 要使用 SDK/Ext 时
**方法：** 按安装包版本和任务读取具体 Skill；真实根导出、成员签名、构造/借用/factory 边界及运行例。
**避免：** 不加载全部115叶、不猜深导入或构造器；确定性路由测试不是 LLM 评测。
**验证：** 仓外包安装、摘要、实际根、引用解析、缺失包/错误符号/歧义负例及最小消费者。
证据：[z02/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z02/acceptance.json) · [z04/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z04/acceptance.json)

### 11. M11-EXACT-CI-RECOVERY

**触发：** 构建、网络、稀疏检出或 Agent 失败时
**方法：** 分离基础设施、编译、测试、实际安装阶段；精确 SHA 重试，最小显式输入镜像，真实日志验证。
**避免：** 不通过降门槛、盲重复、启动跳板机重负载或修改共享队列掩盖问题。
**验证：** 使用 M05/ME05 历史 exact CI 和 AC05 暂缓收据；未运行不得报 PASS。
证据：[m05/delivery-ledger.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/m05/delivery-ledger.json) · [me05/pool-preflight.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r2/me05/pool-preflight.json) · [ac05/preflight.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r3/ac05/preflight.json)

### 12. M12-EXPERIENCE-EVIDENCE

**触发：** 每次尝试和历史补录时
**方法：** 保存实际任务、身份、观测、结果、原因/不确定性、经验及证据；按直接证据与来源报告分级，去重并保留缺口。
**避免：** 不能把历史报告写为新日志核验；不虚构未知尝试数或因果，不重复历史实验。
**验证：** 检查已知分母、直接与来源报告分区、明确源定位与原负结果。
证据：[r59-final-convergence/experience-overlay-reconciliation-01.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r59-final-convergence/experience-overlay-reconciliation-01.json) · [r58-design/experience-recovery-batch-39-final-verification.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/examples/evolution/decision-model/r58-design/experience-recovery-batch-39-final-verification.json) · [z03/acceptance.json](https://github.com/kaicreator-mm/domain-harness/blob/17327bd48708e7a0a48c44eed3d5a0242c1b07e8/docs/product/v0.11.11/r4/z03/acceptance.json)

## Gaps and continuing rules

1. The 1,092 source-reported contexts have existing lessons but no new raw verification. Unknown, expired, unreferenced and local-agent-only attempts remain outside the denominator; do not fabricate missing history or causes. When actual evidence becomes available, append an immutable correction with its source identity.
2. Distinguish exact technical verification, independent qualification, adoption and release. #1923 exact CI deferred; #1876, #1887 and #1499 retained. No new model experiment, protected data, archive or high-load job was needed for consolidation.
3. For subsequent tasks record each actual attempt (including setup failure, negative, blocked, abort, retry and success) using task and attempt identity, exact source/asset ref, scope, hypothesis, actual observation, status, correction or unknown cause, actionable lesson and evidence. Keep old receipts unchanged, do not replace negative outcomes.

Rebuild verification from the repository root: `python3 docs/product/v0.11.11/r4/z05/build-experience-index.py --check`. The script reads exact-base named locators as Git tree metadata and explicit JSON receipt attempt contexts, never historical raw logs or protected data. Historical issue-source hashes were checked against the actual observed bodies in this task. No repeated historical model runs.
