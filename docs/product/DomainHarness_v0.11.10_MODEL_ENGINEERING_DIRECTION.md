# R5.7 current research precedence

R5.7 affected research freeze: [accepted design](DomainHarness_v0.11.10_TASK_DAG_R5_7_DM2_REVIEW.md), [freeze](DomainHarness_v0.11.10_R5_7_DM2_FREEZE.md). DM2 builds models for runtime semantic/typed processing, not open-ended generation or new runtime construction. DM3 owns generation within separate authority. Actual representative simulation PASS counts research; negative comparative deliverables can close without quality promotion. Existing production qualification, adoption, release, permissions and historical holds unchanged. Historical material follows.

---

# DomainHarness 0.11.10 — 领域模型建设方向（Owner 确认）

STATUS=OWNER_DIRECTION_FROZEN_R5_DAG_DESIGN_PENDING
DATE=2026-12-06
VERSION_MASTER=#1847
PR=#1855
R4_EVIDENCE_HEAD=804d5b54999f146c774a615e6f89925d0900256a
ACTIVE_DAG=R4_UNCHANGED_UNTIL_R5_ADMISSION

## 1. 统一原则

版本交付的是具备实际证据的领域模型建设能力，不是一个通用冠军。DM1、DM2、DM3 采用同一研究思想：从具体领域任务和业务结果出发，复用既有研究和正负结果，检索模型/论文/算法/工具/可执行实现，先确定任务与评价，再以多种适用方案实际对比验证，形成有明确适用边界、代价、失败和替换条件的方案资产，最后验证真实 Workflow 消费并固化经验。质量、权限、事实与原生约束为硬条件；在满足条件的方案之间评价实际业务收益、资源、数据效率、泛化、进化及维护成本。保留有差异化价值的多方案，而非只选全局冠军；不是要求每种技术、每种场景全排列。简单确定性方案优先，学习仅负责残余不确定性或有可证实经济收益的部分。

## 2. 共享的是方法，不是执行流程

三角色必须拆分成不同 task、不同角色流程和独立交付，分别建立任务合同、研究选项、数据与独立参考、实现、实验、评价和适用边界。不得以一个跨角色大 task 统一完成所有研究，不得因共享方法强制每个阶段同步或互相等待。每个角色独立管理任务状态、资源、候选、失败和可用范围。共享已有工具、来源登记、证据/方案 profile、训练经验/方法账本和普通 SDK/Ext 能力；共享规范不意味着统一数据格式、模型结构、训练或评价指标。角色内可按实际技术选项、场景/用途及资源拆成并行 task，聚合时只要求本角色必要交付。

以下为 R5 拆分设计输入（逻辑 task 包及职责，非已激活节点 ID/依赖/准入；R5 正式 DAG 需映射 R4 既有合同和验证门槛后生成）。

| 共同阶段 | DM1 独立流程 B | DM2 独立流程 L | DM3 独立流程 E |
|---|---|---|---|
| R 复用/技术选项 | B-R：算法/架构/库、部署成本和历史结构化实验 | L-R：基模、语言/适配技术、推理与工具实现，复用 R14 等 | E-R：按教师/诊断/灰度/兜底检索能力来源、服务、版本、授权与成本 |
| S 任务/评价合同 | B-S：结构化能力与代表性模拟场景、DM0 baseline、效用与约束 | L-S：领域知识/流程/残余意图/动态内容/真实工具任务、语言/保持合同 | E-S：独立用途合同、事实与来源边界、输入投影、验证方法与成本预算 |
| D 数据/独立参考 | B-D：可执行 Domain Simulator、家族隔离、真值/可见状态、oracle | L-D：领域任务/知识/工具轨迹/语料及独立参考，DM2 专属语言支线 | E-D：用途专项案例与独立评价参考，合规数据、独立核定教师候选 |
| I 实现/技术可行性 | B-I：原生/统计/树/MLP/集合/图/优化/序贯实现与运行封装 | L-I：代表性基模及适配器、实际 load/train/reload、知识和工具接口 | E-I：批准的服务封装、投影/预算/版本/错误路径，必要时实际可行性调用 |
| X 实际对比 | B-X：分阶段训练、同条件多场景对比、学习曲线/组合/消融 | L-X：base/native/tuned、针对性 SFT/LoRA/CPT/蒸馏、实际业务消费与保持 | E-X：专项实际调用、教师数据核定/学生收益、归因/灰度/兜底质量及成本 |
| P 适用边界 | B-P：多套结构化方案、负结果、可执行自主训练/推理/部署模板 | L-P：不同基模+适配+工具组合及可执行建设模板、资源与语言边界 | E-P：多用途能力来源选择矩阵、版本/授权/成本/失败降级及可复用评价/调用模板 |
| Q/V 实际资格及消费 | B-Q/V：候选按 scope 锁定、独立资格、授权采用和后续业务/回滚 | L-Q/V：候选按 scope 锁定、独立资格、授权采用和后续业务/回滚 | E-Q/V：按实际用途独立核定、授权及实际消费/可追溯验证；未获授权/未实际调用如实标注，不声明 provider 合格 |

角色内最小依赖：R→S，S→D 和 S→I 可并行，D+I→X→P→Q/V；新增参考或合同变化只影响相应 scope。原 R4 独立数据先于正式训练、候选冻结先于独立测试、精确资格与授权先于采用的要求不变，不能把 Q/V 粗粒度节点替代正式 gates。R5 设计应按角色内真正可独立执行的交付拆分节点（如 DM1 多场景生成/实验、DM2 基模/语言/任务适配、DM3 教师/诊断/灰度/兜底），不是强制每类场景或技术各建全套平台。

## 3. 独立角色边界

### DM1 — 结构化多技术方案

纯结构化输入输出；ID 仅绑定实体关系，不作自然语言特征。优先 DM0、线性/统计、树/GBDT、MLP、共享评分及集合、关系特征/GNN、预测加原生求解器、模仿/有界序贯决策；时序/注意力/基础表格模型/RL 按真实缺口增量。研究多类任务：状态识别与预测、库存采购、知识/关系应用、复用 Workshop 排程、动态工具选择、不完整信息取证。复用 formal-tools/SQLite/Graph/现有 SDK 与业务工具，按可见状态/隐藏真值/工具实际结果/独立 oracle 分离；按场景族、实体、关系与种子隔离。约千级情境为可调整起点，规模由学习曲线而非目标参数数决定。小模型优先，<=100M 是既定研究尺度而非最低参数目标；无强制100K–1M实验。不同任务可选不同模型、共享/组合模型，评价真实收益、业务效用、约束、覆盖/ASK、泛化、训练与部署成本；CPU优先。

### DM2 — 领域动态内容主力多建设路线

以 Few-B 已有基模适配为主，允许多基模、上下文/检索/知识工具、SFT、LoRA、必要 CPT、蒸馏或组合；不同任务/语言/设备可用不同模型，不要求统一 checkpoint。评估领域知识与 Workflow 理解、残余自然语言意图、语义生成、真实工具提议及实际结果消费、事实与算术、ASK、保持、资源。比较 native/base/tuned，区分模型与系统收益，原生拥有绑定/权威计算/权限与校验。DM2 独有缅语专项和旧语言保持；不将语言研究放入 DM1。先用历史低成本选型和实际错误作选择，专业训练按 V100 资源可用性。

### DM3 — 独立的强模型能力来源研究

教师/蒸馏、知识与流程候选、进化诊断、灰度及必要兜底分别建立任务和评价；比较专项能力、实际收益、服务可用性、版本、成本、上下文与必要模态、验证成本和数据许可。教师数据价值需由独立核定及实际学生收益证明；诊断从真实执行轨迹归因、给有界改进；灰度与兜底测实际结果、风险、成本和安全失败。外部模型不是唯一 oracle，不能因一致意见当真值。既有批准来源优先，新调用须授权、数据最小化及预算；无授权或不必要可明确未验证，不强制全供应商接入，不自动传输私有数据、不自动采用生成资产。DM3 不成为常规在线主力，普通 Workflow 可在批准且确有必要时消费其能力。

## 4. 跨流程依赖规则

- 无全局角色阶段屏障；B/L/E 的独立研究、数据、开发、资格/采用不得因无关角色未完成而阻塞。
- DM3 教师→DM1/DM2：只有具体训练方案确需并获准使用时，才依赖已核定且 provenance/split/permission 绑定的教师数据产物；其余原生数据与训练继续。学生训练收益通过具体消费收据回流给 DM3 教师评价，不构造“DM3 全部完成→训练→DM3 全部完成”的循环。
- DM1→DM2：只有具体 Workflow 方案确实消费结构化模型才依赖对应 scope 的精确候选/资格与实际消费证据，不要求 DM1 全部技术选项完成。开发实验可用明确标注的候选，不当成已授权采用。
- DM1/DM2→DM3：实际残余失败/轨迹按需供诊断或兜底研究，DM3 独立选项/案例/教师研究可先推进。只有实际采用的跨角色路由才需要匹配 scope、模型、投影、guard、route、reference 和资格/授权。
- C mixed representation 不是 DM3；保留 R4 M04-C 对受影响 DM1/DM2 scope 的条件性证据。M04-X 跨角色协同是消费验证而非三个角色的统一研究节点，不要求所有任务都调用 DM3。独立合格的 standalone scope 不等待其他角色；未知的必要依赖 fail-closed。
- 版本累计交付汇总原必要业务 witness、实际采用/未来任务、rollback、反馈及模板，不要求所有研究候选合格；原必需范围不能以负结果或未授权伪造完成。不得以模拟代生产、以训练损失代质量、以教师候选代独立参考、以方案文档代实际实现。原 R4 10 shadow/96 test、第三不同配置 witness、Catalog/Workshop 及实际 DM2 tool-loop 等合同保留；变更需明确 Owner 决策。
- 技术选型、模型组合和必要运行时备选由 Domain App / 普通 Workflow 实现；Ext 提供可选专业工具，SDK 保持通用 Element/Function、预算、执行、证据、资产；不引入新的智能运行时/SDK 专业依赖。

## 5. 实施与证据继承

R4 当前 11/25 scoped complete；保持原 DAG、独立 oracle、质量门槛及既有 exact scope receipts，不因 R5 方向重置。DM1 28-param、961-param、DM0 和 28/28 实际 SDK 开发重放作为原范围基线；消融没有额外收益不是全域结论。DM2 Olmicro 2.7B/rank16 120阶段训练 894 updates，训练 token 95.55% 但开发必要门槛0/16；保留原始与修正诊断，针对性语义/native grounding 改进，不降质量门槛。DM3 未有新实际外部调用资格，本设计不授权调用。R4 M01-R/M01-B0/M02-B/M03-B0/M03-B1/M04-B1/M03-B2/M04-B2/M05-B/M04-QB/M06-B 映射 DM1；M01-L2/M02-L2/M02-LA/M03-LP/M03-L2/M04-L2/M03-LA/M05-L/M04-QL/M06-L 映射 DM2；M01-R 共享基础，C/X/T/M07 按真实消费/模板/汇总映射；DM3 专项任务在 R5 单列，不将 C 当 DM3 或复用 M04-X 冒充完整 DM3 研究。R5 DAG 未生成、未独立核定、未激活。无新实验、独立测试、模型采用或发布；不改变 .11/.12 路线。

每个 task 执行前登记 direct/adapt/reference/gap，保留正负证据，更新现有 training-experience.json（实际观察）和 FOUNDATION_RESEARCH_METHOD.md（区分原则/假设/实证）。R5 task 生成必须依据本方向进行实际检索、合理范围划分、最小必要依赖、R4 全量映射和对抗/独立审核；不追加泛化审批或重复已完成研究。


## Owner 已确认的 R5.3 MiniCPM5 优先增量（M151-FREEZE，2026-12-07）
Owner #1847/7482919085；独审 #1860/7482559917 ACCEPT_SCOPED；精确受审设计 46587ed09abd8ca1ec4f1e03344f3582971f43b3 / 952624ae2f2b6fc742be6d183f313e209cc53562，ADS 4.18.0 @ 2c395c55569fe2edf3f4135f12d3d069e526d0b7。**本节仅对新DM2研究范围优先于历史 few-B / <10B / 原Q8偏好等尺寸与目标形态表述；旧范围、receipt、角色职责和原质量/工具/授权/语言/独立Q全部保留。** 总参数严格<30B仅研究筛选，MiniCPM5-15B-A2.5B优先而非预定采用；最终Q4单张16GB完整GPU推理，实际代表负载、峰值+余量、重载、无强制CPU/SSD权重卸载/多卡/Q3规避；训练硬件可不同。MC02真实领域合同14字段、实际SDK/Workflow证据、强D0残余和有限资源预算先于成本型MC01；低成本只读预检可并行。MC03实际工具链和领域评价，MC04按因果缺口条件训练，MC05明确正负/无需模型边界，原M05-L→M04-QL→M06-L及M04-T/M07不豁免。#1859全暂停。Product/L2/Task DAG受影响范围由Owner明确冻结；不代表模型或实现已合格。正式DAG仍68节点/114静态边+2条件边/44完成。见 [冻结记录](https://github.com/kaicreator-mm/domain-harness/blob/implementation/v0.11.10-decision-model/docs/product/DomainHarness_v0.11.10_R5_3_MINICPM5_FREEZE.md) 与不可变已审核候选。
