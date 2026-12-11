# R5.6 — 单领域纵向闭环与跨领域数据流水线

STATUS=CANDIDATE_INDEPENDENT_REVIEW_REQUIRED_NOT_ACTIVE
Parent #1847 · DM2 #1857 · Existing PR #1855 · ADS 4.18.0

## Product 增量
从多领域横向积累改为单领域实际模型生产闭环、并行准备下一领域数据。目标是可重复生成、训练、验证、部署准备与进化方法，不是强制十二个模型或选择全局冠军。每领域 3000 Train / 500 Cal / 1000 Dev / 500 后置独立评价；12 域 60000 案例、30000 族。沿用 R5.5 模拟研究语义及源/族/语言隔离，优先复用既有数据与证据，不补数量、不重复负面实验。原真实业务见证、96/10 shadow、独立资格、消费、采用、CI、回滚和发布门槛不降。DM1/DM3 独立线不改。

## L2 增量
沿用唯一控制器、现有 SDK/Workflow、D0/DM1/DM2 职责、原生 typed binding/guard。一个 GPU focus、一个下一领域 CPU preparation slot，实际 GPU 使用结束立即释放。准备可与当前领域训练、评价并行；不提前冻结依赖上域经验的最终 recipe，不访问下一域独立 test。首选 MiniCPM5-2B，只有实际可训练缺口及有限预算才做实际内部参数更新/导出/重载；Gemma 4 12B 与 MiniCPM5-15B-A2.5B 用于预注册代表域和证据驱动升级；保留 R5.5 代表域对照，不做笛卡尔积。真实模型/工具执行与模拟输入明确区分。

## Task DAG 增量
不新增正式节点或边，不复制 scheduler。68 nodes / 114 static + 2 conditional / 44 complete，DM2 10/17，45/81 overlay 不变。优先队列 Catalog → Inventory → Repair → Workshop → 其余8域（JSON 精确 ID）；优先级非静态依赖。复用 D01/D02/D03/A09/B02/X01–X03/LR04B/LR05/L01/L02 及原资格节点，以 scope receipt 投影。单域闭环可正向、D0足够、负结果；BLOCKED/BUDGET_INCOMPLETE 不冒充完成。模型验证以完整声明 tier 配对、真实业务产物/工具消费、成本、硬安全、保留能力为准；不是 loss 或 JSON 通过。后置独立评价只在原合同适用且候选、阈值冻结后执行；独立结果不调参。64/256/1000 嵌套、原累计预算与失败成本保留，精确复用 64+192+744，重跑1320，身份变更重新匹配，不重置。

## 首轮实施与阻塞
Catalog 从已有合格 train-only 资产/技术收据出发，核定真正未消耗的独立研究缺口和冻结实验合同，不重复 ADAPT10 或原拒绝操作。Inventory 仅并行准备已有候选与数据谱系、缺口核定；禁止提前读取独立评价。ADAPT10 原校准 HOLD，E67 BLOCKED_NOT_RUN 不改变；若当前域阻塞，下一域仅 CPU 准备，必须有明确授权的独立范围/不绕过处置方可轮换 GPU focus，保留返回条件、成本与原阻塞。不得重命名受阻操作或改变评价面板以绕过。ER01 #1869 仍独立待审；DM1 业务见证不以模拟替代。

## 可复用方法及激活
每域固化 source/lineage、native residual、训练和重载身份、实际配对与成本、负结果、独立处置、生成/训练/评价/运行工具和下一域适用边界。下一域实验前绑定方法收据或明确不适用理由。纯设计决策表仅验证逻辑，不认证收据、不调度实际任务。独立增量审核通过后，按 ADS 4.18.0 Product → L2 → Task DAG 受影响冻结与精确回读激活。Owner 当前升级指令授权候选设计，不代替后续 exact freeze 或实验预算。无新数据、评分、模型运行、GPU、资格或发布。
