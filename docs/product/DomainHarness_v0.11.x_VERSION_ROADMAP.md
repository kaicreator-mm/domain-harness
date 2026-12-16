<!-- DH_V011X_R4_FINAL_CONSOLIDATION -->
# CURRENT · 0.11.x Final Consolidation（0.11.11 R4）
STATUS=SCOPED_ENGINEERING_ACCEPTED_PENDING_EXACT_CONTROLLER_PROMOTION
MASTER=#1563; VERSION=#1848; R4=#1924; FINAL_TASK=#1930
[最终工程交付入口](./v0.11.11/r4/z06/README.md) · [最终验证收据](./v0.11.11/r4/z06/acceptance.json)
R1/R2/R3 20项继承；R4 六项限定交付，Z06 实际核验完成。最终 26/26 关闭及 version/v0.11.x 精确快进以 #1930/#1563 最终控制器回读为准。115 组件 Skills、13 包、126 成员、60 现有模型、实际开发模板和经验方法论均已交付。#1923 最终全量 CI 暂缓，#1876/#1887/#1499 义务保留。无生产采用、main 合并、Tag 或正式发布。原 .12 已移交，不再追加 .11.x 功能。下方历史状态仅供追溯。
<!-- /DH_V011X_R4_FINAL_CONSOLIDATION -->

<!-- DH_V011X_R4_CANONICAL_CURRENT_INDEX -->
# CURRENT · 0.11.x R4 最终收官（2026-12-16）
STATUS=R4_ACTIVE_SCOPED_ENGINEERING; R1_R2_R3=20/20; R4=Z01_SCOPED_INVENTORY
MASTER=#1563; VERSION=#1848; R4=#1924; ADS=4.18.0
[当前唯一系列交付索引](./v0.11.11/r4/z01/README.md) · [实际清单](./v0.11.11/r4/z01/series-inventory.json) · [R4 设计](./DomainHarness_v0.11.11_R4_FINAL_CONSOLIDATION.md) · [DAG](./DomainHarness_v0.11.11_R4_FINAL_CONSOLIDATION_TASK_DAG.json)
0.11.0–0.11.10 限定成果及 .11/.12 合并义务均继承；R3 已按 Owner 暂缓最终 CI 工程收尾。R4 统一交付、115 组件 Skills、60 模型资产、实用消费和经验化，不新增版本/引擎或模型训练。#1923 暂缓且保留发布要求，#1876/#1887/#1499 保留各自义务。仅 Z06 最终接受后同步 version/v0.11.x。不发布。以下历史 CURRENT/候选状态保留追溯，由本索引及主 Issue 最新收据解释，不重开旧范围。
<!-- /DH_V011X_R4_CANONICAL_CURRENT_INDEX -->

<!-- DH_V011X_CANONICAL_REMAINING_VERSION_INDEX -->
# CURRENT · 0.11.x 唯一剩余版本索引（2026-12-15）
PROJECT_MASTER=#1563
OWNER_DIRECTION=MERGE_0.11.11_AND_0.11.12_SDK_FIRST
DESIGN_STATUS=PRODUCT_L1_CANDIDATE_PENDING_ADS_ACCEPTANCE
本次按 Owner 对话确认的范围推进，详细设计尚未冻结，旧权威段保留历史。本候选分支不改变 .10 精确交付，不授权实现或发布。
| 版本 | 主 Issue | 内容 | 状态 |
| --- | --- | --- | --- |
| 0.11.9 | #1619 | SDK 架构优化、Ext 与进化准备 | COMPLETED_SCOPED / RELEASE_NOT_AUTHORIZED |
| 0.11.10 | #1847 | DM0–DM3 模型工程研究及限定工程交付 | COMPLETED_SCOPED_ENGINEERING / MODEL_NOT_QUALIFIED / RELEASE_NO |
| 0.11.11 | #1848 | Evolution-Ready SDK & Reference Evolution Loop；新增能力固化 + 已有能力优化 | PRODUCT_L1_CANDIDATE |
| 原 0.11.12 | #1849 | 全部有效义务移入 #1848，保留历史索引 | SCOPE_TRANSFERRED_NOT_IMPLEMENTED |
| 0.11.12+ | — | 未规划 | UNASSIGNED |
- .10 [最终收据](https://github.com/kaicreator-mm/domain-harness/issues/1847#issuecomment-7709026089)；PR1855 exact 2c183f5c41436f9d66708796cab246e54585647c，CI3487 SUCCESS，未合并/发布；原剩余20义务 #1876，按实际需要拉取，不降低门槛。
- .11 [R1 Product/L1 & L2 候选](./DomainHarness_v0.11.11_R1_EVOLUTION_READY_SDK.md)；[DAG 候选](./DomainHarness_v0.11.11_R1_TASK_DAG_CANDIDATE.json)。正式交付 SDK/Ext 的必要通用缺口、实际双起点进化闭环和迁移清单；外部研究与产品正式交付非阻塞。0.11.x 收官候选，不代表独立发布授权。
- 继承 .9 完整历史验收及原始发布义务；两起点共用候选、独立验证、采用、后续消费、反馈和回退。旧编号及历史结论不改写。
<!-- /DH_V011X_CANONICAL_REMAINING_VERSION_INDEX -->

## 历史 2026-12-04 索引（原文保留，已被上述 Owner 范围候选取代）
<!-- DH_V011X_CANONICAL_REMAINING_VERSION_INDEX -->
# CURRENT · 0.11.x 唯一剩余版本索引（2026-12-04）
PROJECT_MASTER=#1563
SOURCE_DECISIONS=#1563/7392322105,#1563/7392562594,#1563/7392828569,#1563/7411701382,#1563/7412120122,#1563/7413219245
此索引为当前版本编号、内容及主 Issue 的唯一规划入口；项目级架构以 CORE-01B/ARCH 为准，Evolution 长期设计以 #1846 为准，各版本实际实施与资格以对应主 Issue 最新合同/精确裁决为准。以下所有其他路线图、CURRENT 段和历史候选仅用于追溯，不得用于重新推断或覆盖当前版本编号。改变本表必须有明确 Owner 决定，同步 #1563、受影响版本主 Issue、本表及 Evolution 专项；历史裁决保留，不默默改号。

| 版本 | 唯一主 Issue | 正式规划内容 | 当前状态 |
| --- | --- | --- | --- |
| 0.11.9 | [#1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) | SDK 架构优化、Ext 可复用组件库首期交付与进化准备；最终 SDK rewrite qualification | COMPLETED_SCOPED / RELEASE_NOT_AUTHORIZED |
| 0.11.10 | [#1847](https://github.com/kaicreator-mm/domain-harness/issues/1847) | 类型决策模型微调与进化 | PLANNED_SCOPE_ONLY |
| 0.11.11 | [#1848](https://github.com/kaicreator-mm/domain-harness/issues/1848) | 动态智能成果固化（原 .10 顺延） | PLANNED_SCOPE_ONLY |
| 0.11.12 | [#1849](https://github.com/kaicreator-mm/domain-harness/issues/1849) | 已有领域资产进化（原 .11 顺延） | PLANNED_SCOPE_ONLY |
| 0.11.13+ | — | 未规划 | UNASSIGNED |

- .9 [正式采用合同](./DomainHarness_v0.11.9_FINAL_SDK_ADMITTED_CONTRACT.md)：T01 合同与 #1845 Oracle 已封存，T02 复用，T03–T05 及 T06 V1–V5 按实际依赖实施，V6 仅可信决策证据/经验及反馈准备。实际模型/工具调用及替换、跨设备子 Workflow、V4/V5 两类最小真实进化闭环、V7/O70-15、packed SDK、当前历史 Demo、Windows/Linux Node22.12、exact CI 及最终组合资格均保留。原 V6 实际训练/微调/权重更新/checkpoint 评估与采用完整移交 .10，不是 .9 退出门。
- .9 同步完成 Ext 首期真实可复用组件库：T02 组件归属/依赖/裁剪清单与提取，T04 实际 Model/ML/Solver 及已有高复用轻量组件，T05 统一证据，T06 真实组合替换，T07 核心独立安装与 Ext 独立安装/组合消费、能力索引。长期持续丰富，不以空包或全部分类为退出门；不改变 .10–.12 编号。详见正式采用合同及 [Owner 决定 #1563/7413219245](https://github.com/kaicreator-mm/domain-harness/issues/1563#issuecomment-7413219245)。
- .10 [专项](./DomainHarness_v0.11.10_DECISION_MODEL_EVOLUTION_SCOPE.md)：真实决策时领域条件化输入及独立数据、实际微调/训练管理、独立评估、合格模型资产及 Task Workflow 实际消费；量化按实际部署需要。继承 E08 和 #1845/7410442065 原训练技术封存，不假称已有模型合格；实际技术管理和模型质量均独立报告，.10 模型交付需合格。
- .11：将真实有效动态结果转化为可验证、可复用的领域 Knowledge/Rule/Content/Function/Workflow 等资产；未来实际任务使用新输入验证业务收益，不把缓存、旧事实、预制答案当新能力。扩展 .9 V4，不重复已通过实证。
- .12：从真实业务结果及 lineage 归因已有 Knowledge/Rule/Context/Prompt/Model/Function/父子当前 Workflow 等问题，LLM 与确定性/形式化工具协作、证据不足 UNKNOWN；有界修复、独立前后对照、未来真实消费/反馈。扩展 .9 V5，不重复历史 E01–E07。
- .11/.12 共用候选→独立验证→授权→兼容根合同版本交付→真实消费/反馈及回退；不相容则拒绝或显式 Domain App 版本变更。Shadow Qualification 和 Governed Promotion 是共同生命周期，不是单独顺延版本。11月21日 R6 #7050409997 仅历史；正确来源为12月3日两起点产品范围及纠错收据。按实际依赖并行，不强制 .10 特定模型质量阻塞全部 .11/.12，也不强制 .11 全部完成后才修复现有资产。
- .9 是原 0.11.0–.9 SDK train 最终重构/资格；.10–.12 为项目 Evolution 建设阶段，主要 Business/Extension，不是强制 SDK 再重构或独立 Backend/Forge/Simulator 发布编号。后续各阶段当前只登记范围，不是实施准入或已发布。无需重复历史审核；仅实际变化受影响验证。
- .9 最终开发交付已完成（2026-12-05）：[当前交付索引](./DomainHarness_v0.11.9_DELIVERY.md)，[独立最终裁决](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7432639615)，exact CI3481 SUCCESS，P0/P1/P2=0/0/0。SDK49/157、12 Ext/36、实际 W1–W3/S1–S2 与 16 个实际工件通过。独立发布授权仍待 Owner；.10–.12 保持原规划状态。本条仅更新实际交付状态，不改变编号、范围或发布授权。
<!-- /DH_V011X_CANONICAL_REMAINING_VERSION_INDEX -->


<!-- DH_V011X_PROJECT_ARCHITECTURE_SCOPE_RECONCILIATION -->
## 【CURRENT · 项目架构与最终 SDK 范围修订】
项目级架构以 [CORE-01B](../specs/domain-harness/core.md) 和 [ARCH-01/10–12](../specs/domain-harness/architecture.md) 为准（#1563/7409397336）；[Evolution 专项](../architecture/DomainHarness_EVOLUTION_ARCHITECTURE.md) 归 #1846；0.11.9 [最终 SDK 最小范围](./DomainHarness_v0.11.9_FINAL_SDK_SCOPE.md) 归 #1619。三者按此顺序解释。项目长期架构不等于本版所有平台实现。当前 Node/TS SDK 补齐 Element/Function、通用调用通信、模型工具合同与替换、可信证据/经验及真实跨设备和独立 Evolution 实证；模型训练管理实证与特定模型质量分离。实际进化/训练业务在 Business，Backend 独立，不增加 .10/.11 或生产平台 gate。原 .8 合格树、原 R01–R12 业务验收意图、独立历史裁决、O70-15、累计 Demo/packed SDK/Windows/Linux Node22.12 和最终发布门保留。旧 App-first 写集和 W1–W4 排程不再是当前实施授权；新公共接口与受影响验证待一次限定增量准入，#1845 原 Oracle 暂缓并随后仅修订受影响切片。未改 SDK 源码、不宣称新资格、不提前合并发布。下列历史记录按此解释。
<!-- /DH_V011X_PROJECT_ARCHITECTURE_SCOPE_RECONCILIATION -->

<!-- DH_V011X_OWNER_SCOPE_A_20261204 -->
## 【CURRENT · Owner 正式范围】0.11.9 完成 SDK 重构；Backend 独立
- [Owner 决定 #1563/7392828569](https://github.com/kaicreator-mm/domain-harness/issues/1563#issuecomment-7392828569)、[独立路线审核 #7392465399](https://github.com/kaicreator-mm/domain-harness/issues/1563#issuecomment-7392465399)、[0.11.8 正式收尾 #1618/7392873918](https://github.com/kaicreator-mm/domain-harness/issues/1618#issuecomment-7392873918)。
- SDK 是嵌入到 Domain App 中的领域智能工程库，不限定领域或部署环境。Backend 是独立产品，当前只辅助 SDK 的实际消费与验收，不分配 SDK 后续编号、不强制 SDK 依赖 Backend。
- 0.11.8 原 A1–A6 已接受并合并，train HEAD b3549658983d9b8473a85043856532fd4a7c0233 / TREE 437f948f0ec2e59a2aa4e63b2cdca618e1a5f720 与接受树一致。共同证据及经验能力只按 .9 实际消费者需求补充，不重开 .8。
- 0.11.9 四工作线：证据与经验最小公共增量；三类智能工具和三种模型角色（实际非 chat Typed Decision）；动态智能成果固化；已有领域资产进化。两类进化共用验证、授权采用、immutable pin/回退与后续真实业务反馈。按实际依赖并行，E08 独立质量线，未合格模型不得采用、不阻塞 SDK 主线。具体 Product/L1/L2 另行澄清。
- SDK train 仍为 0.11.0–0.11.9，保留原 O70-15、当前版本与历史 Demo、Node22.12 Windows/Linux、packed SDK 与最终组合资格及 main/tag/release 门。Backend 独立产品、外部未合格专业服务和 E08 特定模型不新增 release gate。无 SDK .10/.11 分期。
- 下文旧 Client/Server 分期、SDK-only 的旧能力表述及历史状态只作追溯；本段与新阶段表优先。具体应用业务、专业工具/模型及 Forge/Simulator 的职责不移入 SDK。坚持原 CORE-01A、QA-10、Standard Element 复用及实际交付原则。
<!-- /DH_V011X_OWNER_SCOPE_A_20261204 -->

> **当前 R9：** [0.11.3 Product/L1 正式冻结及 P2 验收补充](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7145891451)；全局 CORE-13/14、QA-09 已接受合并。[#1724 R20](https://github.com/kaicreator-mm/domain-harness/issues/1724#issuecomment-7155041545) 已完成前置专项，[R14](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7156092250) 已冻结原 L2，T30 与 [R22 原 T31 执行层](https://github.com/kaicreator-mm/domain-harness/issues/1733#issuecomment-7157152801) 已验收合入。按 Owner 要求 [R23 增补 SDK 功能分解](./DomainHarness_v0.11.3_R23_L2_STANDARD_CAPABILITY_AMENDMENT.md) 及 [L2/DAG 修订](./DomainHarness_v0.11.3_R10_L2_SEMANTIC_INTERACTION.md) 待独审，原 T31 映射 A、补 B–F，T32–35 依赖待准入；产品 Oracle NOT_RUN。R7 原受审 PRD 内待审措辞以及下方早期状态均为历史快照；不表示 .3 源码已实现或 R65 资格扩大。

## R65 · 0.11.2 内部阶段完成（2026-11-25）

- **COMPLETED_SCOPED / MERGED**：[#1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) T01–T07 全部合入；[R64 最终独立审核](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7141467905) ACCEPT_SCOPED，DI-L1-01–12 全部 PASS，P0/P1/P2=0。
- 受审 HEAD `566cd3129a6ef51bfc40e7d4a018530cabd965a8`，[Woodpecker #3184](https://ci.kaicreator.com/repos/18/pipeline/3184/1) SUCCESS；127/127 core、16/16 generation、8/8 regression。 [PR #1719](https://github.com/kaicreator-mm/domain-harness/pull/1719) expected-head 合并至 `version/v0.11.x@18384259e36ba56d937416ed5262bac1de6689ae`，审核树与合并树均为 `a45f8cd6337b929e5e4fac887e665dbb5f86d39d`（完全相同）。
- SDK 0.11.2 单一公开根入口；生成期不可变知识、BoundedQuery、SQLite/SQL、Vector/Graph、Expression、双角色 Workflow、真实 Host 授权/CAS/attempt/receipt/readback/UNKNOWN 均在 R25 冻结范围内接受。原 #1614 的全部范围已由 DI-L1-08–10 交付，保留历史编号，不再次实现。
- [R62 独立领域生成](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7138623305) 与 [R63 实际外部消费者](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7140817171) 通过；Windows x64 / Linux x64 glibc 2.36 实际 Node22.12.0/npm10.9.0；CI Node24.21.0。三处 SDK tarball SHA256 相同 `a3cd22d2a514fb2f6321218b1dba27b9bd5b17b6fac7bbe2daf00b02cc25a5ff`，20/20 安装成员匹配；[原始证据](https://drive.google.com/drive/folders/1Z7sdh4fNC2kxgActEtaeT4e00tTNvUIX)。Windows 初次 LOCK 的 IPv6 缓存连接失败经单次基础设施修正通过，保留失败历史。
- 资格仅为已审范围、已实际见证平台；不声称全平台、强盲生成、生产级任意外部动作 exactly-once 或完整 DIS 合规。R64 核验实际关键字节与日志，未独立重跑 CI/平台或逐一核验 268 项索引文件。
- 本归档仅更新文档状态，无产品源码、依赖、测试或包内容变更；不重新运行 CI，不将历史 CI 绑定到文档提交。**按 Owner 指令在 0.11.2 结束，不启动 0.11.3，不合并 main，不创建 Tag/Release，不发布 npm。** 下列旧状态均为历史快照，不覆盖本段。

<!-- DH_V0111_R161_SOURCE_CLOSEOUT_ROADMAP_CURRENT_STATUS -->

> **CURRENT · R25 FROZEN PRODUCT SCOPE（2026-11-24）**：[R25 0.11.2 正式 Product/L1 范围冻结](./DomainHarness_v0.11.2_R25_PRODUCT_L1_SCOPE_FREEZE.md) 采纳 [R22](https://github.com/kaicreator-mm/domain-harness/issues/1612#issuecomment-7116194117) 与 [R24](https://github.com/kaicreator-mm/domain-harness/issues/1612#issuecomment-7116430682) 已接受的设计范围，固定 **通用有界 Query + SQLite + SQL/Vector/Graph + 有界 Expression + 原 #1614 Authorized Action 全量并入 #1612**。原 .4 编号/Issue 保留为历史迁移索引，.3 多轮交互、.5 LLM、.6 durable 按原编号；不新建 KDP Tool/Permit Runtime。**这是 Product/L1 scope 决策，并非 L2、实现、CI、PR 合并或发布**；本路线图所在 PR #1702 合并前，train 分支仍是旧文件快照。后面的 R23 proposal 文句仅历史沿革。

> **ARCHIVED DESIGN HISTORY — superseded for v0.11.1 implementation.** 下文 R29/R37/R74/R82/R84 的 CURRENT 均是各自旧 SHA 历史快照；旧 Reference App、Boot/Lock/Target/BUILD、四 Workspace 与动态 FunctionRef 不是现行架构。当前规范：[Canonical](../specs/domain-harness/README.md)，源码交付：[PR #1694](https://github.com/kaicreator-mm/domain-harness/pull/1694)，任务：[Issue #1682](https://github.com/kaicreator-mm/domain-harness/issues/1682)。
>
> **R161 v0.11.1 内部阶段交付**：R151 原评审 REWORK 2 P1/5 P2，R160 对 2 P1/5 P2 限定独审 `ACCEPT_SCOPED P0/P1/P2=0`；受审 PR Head `0477edf9070c05ec3c89c46fb1aaa43cf2f850a3`、Woodpecker [#3151](https://ci.kaicreator.com/repos/18/pipeline/3151/1) SUCCESS。#1694 合入 `version/v0.11.x@452e2212fb8a25168ee62d4e793897d77416cb92`，合并树文件差异为零。**Windows 真机 E2E、精确 Node22.12 消费者尚未单独证明**；内部阶段不单独 Tag/Release，待 0.11.0–0.11.9 整体验收后才统一 main/正式发布。历史 Stage Ledger 原文固定在 [旧 SHA](https://github.com/kaicreator-mm/domain-harness/blob/62885289f4236051fa9d3d0f67b968004c5259b2/examples/reference-domain-app/stages.json)。
<!-- /DH_V0111_R161_SOURCE_CLOSEOUT_ROADMAP_CURRENT_STATUS -->

<!-- DH_V011X_R84_REFERENCE_APP_RECEIPT_ARCHIVED -->
> **【CURRENT · R84 · v0.11.1 Reference Domain App 正式收尾】**：R83 从 Woodpecker #2981 单工作流 verify step 36220 原始日志第 440 行取得 `DH_R77_REFERENCE_DOMAIN_APP_PASS` 回执，CI 源码 SHA 与 R81 受审 `b4d9c5a9a095cfcb01af7118bd79a4add8f0b210` 完全一致；真实 `packageDigest=sha256:18d47da3a087e30a5e098ade5eba45756c272221a51cfd6b0d8c5467c646c8ea`、`lockDigest=sha256:f64e5658a9d8e66f0aece567b86c6df338aa8a4cfc89d861fdc8c4b9aa9e7942`、真实 Node24.21 CI 执行、1 Workflow、4 Packages、Boot/Exit、权限与 SRI 负例已逐项归档到 [Reference Stage Ledger](https://github.com/kaicreator-mm/domain-harness/blob/62885289f4236051fa9d3d0f67b968004c5259b2/examples/reference-domain-app/stages.json)。[Issue #1664 R83 原始日志来源](https://github.com/kaicreator-mm/domain-harness/issues/1664#issuecomment-7080935568)；[PR #1665 R81 独审 ACCEPT_SCOPED](https://github.com/kaicreator-mm/domain-harness/pull/1665#pullrequestreview-6012849208)、同 SHA [CI #2981 SUCCESS](https://ci.kaicreator.com/repos/18/pipeline/2981/1)，源码合入 `version/v0.11.x@62885289f4236051fa9d3d0f67b968004c5259b2`。**v0.11.1 基线验收完成**；之后 0.11.2–0.11.9 必须在 [同一 Reference Domain App](https://github.com/kaicreator-mm/domain-harness/blob/62885289f4236051fa9d3d0f67b968004c5259b2/examples/reference-domain-app/README.md) 真实累计验收，每次在历史配对 smoke/受影响路径上补新证据。R81 非阻塞 P2 阈值双源到 0.11.2 Rule/Knowledge 迭代时修复。此记录不声称 npm SDK 完整归档、main/Tag/正式 Release、0.11.2 已实现，也不把 Node24 误写成 Node22 的最低要求。
<!-- /DH_V011X_R84_REFERENCE_APP_RECEIPT_ARCHIVED -->

<!-- DH_V011X_R82_REFERENCE_APP_MERGED_HISTORICAL -->
> **【CURRENT · R82 · v0.11.1 首个真实 Reference Domain App 已受审合并】**：独立单 SDK Reference App [#1664 / PR #1665](https://github.com/kaicreator-mm/domain-harness/pull/1665) 在 `b4d9c5a9a095cfcb01af7118bd79a4add8f0b210` 经 [R81 非 Writer ACCEPT_SCOPED P0=0/P1=0/P2=1](https://github.com/kaicreator-mm/domain-harness/pull/1665#pullrequestreview-6012849208)、[CI #2981 SUCCESS](https://ci.kaicreator.com/repos/18/pipeline/2981/1) 后合并 `version/v0.11.x@62885289f4236051fa9d3d0f67b968004c5259b2`，实际使用真实手写普通多文件 Package、选定 JSON/YAML/Workflow、KDP Boot、Init/Exit。**历史 SDK+Package+App 的逐阶段累积验收正式作为 0.11.2–0.11.9 完成门禁**，沿用 [同一 Reference App](https://github.com/kaicreator-mm/domain-harness/blob/62885289f4236051fa9d3d0f67b968004c5259b2/examples/reference-domain-app/README.md)。当前源/Package/审核证据已入 [Stage Index](https://github.com/kaicreator-mm/domain-harness/blob/62885289f4236051fa9d3d0f67b968004c5259b2/examples/reference-domain-app/stages.json)；#2981 的原始 AppPackage/Lock Digest 收据尚待归档（null，禁止虚构），不将本轮已完成的 CI 误写到文档提交上。0.11.x main/Release 均未执行；下文 R74/R29/R4 历史叙述不覆盖本段状态。

<!-- /DH_V011X_R82_REFERENCE_APP_MERGED -->

<!-- DH_V0111_R60_CURRENT_REMAINING_OPTIMIZATIONS_OWNER -->
> **【CURRENT · R74 · v0.11.1 W01–W08 受审合入】**：[Task #1656](https://github.com/kaicreator-mm/domain-harness/issues/1656) 全部 W01–W08 实码已由 [PR #1663](https://github.com/kaicreator-mm/domain-harness/pull/1663) 在被审 HEAD `030032416c684d066daa1f8c5a2e50d60c41c779` 经 [R72 ACCEPT_SCOPED P0=0/P1=0/P2=1](https://github.com/kaicreator-mm/domain-harness/pull/1663#pullrequestreview-6012506153)、[Woodpecker #2979 SUCCESS](https://ci.kaicreator.com/repos/18/pipeline/2979/1) 后合并到 `version/v0.11.x@9f53c6e17d7a854fb57b2e1232702af15e6defe8`。普通 `dh.std.file.json/yaml@1.0.0` 已在 [Standard Catalog](../architecture/DomainHarness_v0.11.x_STANDARD_ELEMENT_CATALOG.md) 为 Node22 ESM Profile 的 `STANDARD_ACCEPTED`，两个真实领域 Consumer、Workflow、SRI/Lock/FunctionRef/权限负例在本版完成。DIS #156 已独审并合入；来源 #1653/#1657–1662 已由集成 PR 取代并关闭，不重复合入。0.11.2 #1612 只消费本版已有标准资产，不承担 Reader/Writer 生产。R72 唯一非阻塞 P2 为超大对象 `Object.entries` 先于预算检查的瞬时分配，不应宣称绝对内存/CPU 预分配边界。**下列 R29/R60/R4 状态为历史快照，只有本段是目前权威版本状态**；内部 Train 已合并 ≠ main/正式 Release。

<!-- DH_V0110_SOURCE_QUALITY_R15_CLOSED_20261121 -->

> **Foundation B0 增量覆盖历史资格（#1624 / Draft #1625，2026-11-21）**：此前 0.11.0 Scoped 证据只针对旧入口合同。当前 Element-First 修订要求 Package.Init → 已选 Function 真调用；旧 READY 后直接 Function ingress、技术/业务双初始化、裸 EntryRef 全部退出公共模型。0.11.1 仅负责 Workflow 编排，不得为 0.11.0 的身份或执行漏洞建立兼容层。本增量须按最终 Exact HEAD 独审并合入 `version/v0.11.x` 才能晋升已修复，不得提前标注通过。
> **0.11.0 源码质量最新状态（覆盖历史 REWORK）：** 先前的 REWORK 为真实历史，但已在 [Issue #1602](https://github.com/kaicreator-mm/domain-harness/issues/1602) / [PR #1603](https://github.com/kaicreator-mm/domain-harness/pull/1603) 通过 R12→R15 复审完成四模块重构，R15 `ACCEPT_SCOPED`（P0=0/P1=0、保留五项非阻断 P2），Woodpecker #2787 同 SHA SUCCESS，已合入 `version/v0.11.x`；后续 [PR #1606](https://github.com/kaicreator-mm/domain-harness/pull/1606) 补齐中文注释和调用流程文档并经 #2788 成功合入。**仅 0.11.0 Foundation/Stage-0 工程资格合格；main、统一 Release、0.11.1+ 和 Full Conformance 均不能据此晋升。**
>
> 后续开发默认遵循 [0.11.x 防回归工程手册](../engineering/DOMAIN_HARNESS_V011X_DELIVERY_QUALITY_PLAYBOOK.md)：先分析新增信任/权限/生命周期边界，再做必要正反例，提交前检验类型和测试，按 Exact SHA 独立增量审核，禁止重复无效 CI 和往返拆分本地 Agent 任务。
<!-- /DH_V0110_SOURCE_QUALITY_R15_CLOSED_20261121 -->

# DomainHarness 0.11.x — 完整重写与 Domain-Bounded Harness 版本路线图（R4 Owner 基线 + R29 当前状态）

> **【HISTORICAL · R29 当时进度快照，顶部 R74 优先】**：0.11.0 #1564 与 0.11.1 #1605/#1608 已完成限定资格，0.11.1 T11–T14 功能与最终 Product/L1/L2 R27 已受审、实现及两份文档均合入 `version/v0.11.x@3145104258a4da5f8cc940482ff77322b97d6cf6`。0.11.2 #1612 只开始领域语义设计；标准 Element 提取归属 0.11.1 R60 #1656，0.11.2–0.11.9 尚未交付。下方早期 R4/R1 的状态快照仅用来说明路线图决策的历史来源，不可覆盖本段当前状态；完整源真相见 #1563 R28 记录。

<!-- DH_V011X_R33_SDK_FORGE_OWNER_CORRECTION_20261122 -->
## 【最新 Owner R36】0.11.x 独立完成 DomainHarness SDK，Package 由真实文件直接构成

**Domain** = 有界领域事实/知识/业务规则；**Harness** = Domain 内的任务/Workflow/授权/受限执行/反馈；**SDK** = 公开可复用的 Boot + Domain Packages + 实际验证/执行 API。0.11.0–0.11.9 的统一完整目标只有 **DomainHarness SDK**。

**R36 的关键修正：Domain Package 是符合 DIS 适用 Package 规范和 0.11.x 当前 Element-First/Package Contract 的真实多文件集合**。由 ChatGPT/开发者直接编写 Manifest、Element、内容/资源、Function 实现与对应 Target 即可；使用自动生成器不是准入条件，也不改变 Package 身份。**不开发 Seed Builder；#1647 仅直接编写 DH 基础 Package 文件**。此前 R34/R35 “必须先生产 Seed Package 再另行 Assembly”的工具化流程已撤销。

**应用的选择/运行 ≠ Package 的生产**：已有 Packages 根据声明确定真正使用的依赖、接口和 Target，必要时校验直接 Extension、Core.Order、资源摘要、Function 导出、可信 Boot/Pin，即可形成 SDK App 或普通 Domain App。无需独立 Assembly 产品/服务/生产阶段；现有 `buildApp` 属于历史代码实现，按实际安全目标复用，**不把它视为创建 Domain Package 的必要工具**，也不能因为取消工具就放弃已有安全拒绝。

**Forge 当前暂停，不阻塞 DH**：唯一状态 [Forge #218](https://github.com/kaicreator-mm/domain-forge/issues/218)；未合并 [Forge PR #217](https://github.com/kaicreator-mm/domain-forge/pull/217) 已关闭。不为 Forge 创建 SDK Release 依赖/测试/CI，未来 Forge 即使生产 Package，也遵循相同规范，不享有特殊资格。

**DH 自身基于 Domain Package 构成**：直接编写当前基础 Packages → 按实际合同验证与 Boot → 交付可安装/可复用 SDK；后续直接编写更新 Package 文件，以同一 SDK 能力构成新版 SDK 和真实 Consumer。不需要“编译器生成编译器”的工具自举，也不要求 Forge 或生成平台参与。真实 SDK/Consumer/权限/版本/资源与必要独审仍必须验证。

**【R37 实践驱动的规范完善】**：当前 DIS/Domain Package 与 DomainHarness SDK 的细节**尚未完全明确**，不强求 0.11.x 启动前先冻结全部规范。每个版本以**实际 Package 多文件实例 + 真实 SDK Consumer + 正/反例**推进，识别规范 `CONFIRMED / PROPOSED / UNKNOWN / NOT_APPLICABLE` 范围，把必要、可复用的合同写回版本 Product/L2/Contracts/测试，再按实际改动进行独立增量审核。已明确且当前适用的安全/身份/权限/Target/Boot 义务保持执行；不把缺失的全域 DIS 形式资格当作本版已通过，也不因不影响当前任务的未知项停工。

**【R37 验证工具与生成方式正交】**：Package 可以由我/人/Agent 直接编写，**允许额外按需实现轻量验证工具**，检查 Manifest/Element/Function/依赖/Target/资源摘要及实际安全负例。验证器检查文件是否满足**当前明确适用**的规范，不创造 Package、不决定谁可写 Package。可以将来复用于 Forge，但 Forge 仍 DEFERRED，**不要求现在写 Forge 或新增独立 Build/Assembly 平台，也不以验证工具存在为 Package 创建前置**。该工具的静态 PASS 不能替代真实 SDK Consumer、DIS Full Conformance 或新增独立权限证明。主要实施准则：[R37 活规范与直接 Package 文件](../specs/DomainHarness_v0.11.x_DOMAIN_HARNESS_SDK_PACKAGE_FILES.md)。

**最新权威候选**：[R36 Package 文件/SDK 规范](../specs/DomainHarness_v0.11.x_SDK_FORGE_ECOSYSTEM_BOOTSTRAP.md) / [R36 三名称与直接文件](../specs/DomainHarness_v0.11.x_DOMAIN_HARNESS_SDK_PACKAGE_FILES.md) / [历史 BUILD 源码职责审计](../architecture/DomainHarness_v0.11.x_LEGACY_BUILD_OWNERSHIP_AUDIT.md)。以下 R4/R29 中“完整 BUILD 必须生成 Package”“自举只可选”等为历史讨论，不得覆盖 R36。0.11.0/0.11.1 原已受审且未变的安全源码结论继续限定复用，0.11.2–0.11.9 的 Product/L1/L2/Task/PR 均必须遵循新边界。
<!-- /DH_V011X_R33_SDK_FORGE_OWNER_CORRECTION_20261122 -->

<!-- DH_V011X_OWNER_CONFIRMED_FULL_REWRITE_STAGE_ROADMAP_20261121 -->

```ini
OUTPUT_LABEL=DH_V011X_OWNER_FULL_REWRITE_ROADMAP_R4
REPO=kaicreator-mm/domain-harness
MASTER=kaicreator-mm/domain-harness#1563
SOURCE_BRANCH=version/v0.11.x
VERSION_RANGE=0.11.0_TO_0.11.9
VERSION_PLAN=OWNER_CONFIRMED
REWRITE_MODE=FULL_011X_REDESIGN_AND_REIMPLEMENTATION
V010_COMPATIBILITY=NONE
V010_FEATURE_PARITY=NOT_REQUIRED
V010_SOURCE_MIGRATION=NOT_REQUIRED
LEGACY_PUBLIC_ABI=NOT_EXPORTED_BY_NEW_011X
CURRENT_STAGE=R4_HISTORICAL_SNAPSHOT_0.11.0_INTERNAL_ACCEPTED
FUTURE_STAGES=R4_HISTORICAL_SNAPSHOT_0.11.1_TO_0.11.9_PLANNED_NOT_IMPLEMENTED
DEVELOPMENT_TRAIN=version/v0.11.x
MAIN_MERGE=ONLY_AFTER_WHOLE_011X_ACCEPTANCE
RELEASE=ONLY_ONCE_AFTER_WHOLE_011X_ACCEPTANCE
NODE_MINIMUM=22.12.0
```

## 1. 首要决议：0.11.x 是完全重写，不是旧版迁移

**DomainHarness 0.11.x 是以领域有界 Harness/Agent 为中心、基于统一 Element-First / Function / Package / KDP 架构的全新产品实现。**

- **重写范围**：Domain App 描述与运行入口、领域模型语义、SDK 对外 API/ABI、Package/K-S-B 组合、BUILD/AOT/Lock、Boot/KDP 装载与执行，以及后续所有 Harness/Agent/Experience/Meta 能力，都只以新 0.11.x 合同为权威设计与实施。
- **绝不强制兼容**：不承诺 v0.10.x App/SDK ABI、旧版本 Package Manifest、旧 Runtime 层、旧业务功能或新旧行为一对一映射；不建立兼容适配层、迁移桥、历史功能 parity gate 或旧版依赖作为新版完成前置。
- **不依赖旧实现**：旧代码/原型/历史文档可作为原始思想与参考证据，**但不能直接等同新版代码或合格实现**。是否借鉴一个算法/依赖由新版架构和实际需求决定，不为了“复用旧代码”污染统一新模型。
- **不要重复造轮子**：完整重写指新版产品架构/功能实现的权威替换，不要求删除无关历史 Git 记录、文档或所有通用第三方工具；Node、测试框架、成熟 UI 组件等可按新版本需求正常使用。旧实现不得作为新版 public package 的隐含可执行 ABI。
- **同一个 Git monorepo**：统一 DomainHarness 公共 SDK、同一 BUILD/Lock/Boot/KDP 主路径；Workflow、State Machine、Rule、Tool、LLM、Meta/Feedback 是选择性 Domain Element/Function/Package 能力，不创建第二 Kernel、Workflow Runtime 或 Agent Runtime。
- **领域优先、编译优先**：DomainForge 负责领域知识生产及编译；DomainHarness 负责选择、激活、执行、观察、反馈。真正未解决的领域任务才进入选定的有界 LLM；LLM proposal 不拥有 State/Effect/Host 操作授权。
- **当前阶段语义**：0.11.0 是已内部验收的架构基线，其当前真实源码不因“完全重写”字样而被重做。0.11.1…0.11.9 是已确定的**版本规划/范围边界**，并非已实施或已逐项 Product/L2 冻结。

**本 R4 取代旧 R1/R2 的按功能横向分类、旧 R3“后续不分配版本号”以及未合并 Draft PR #1599 中过度细分 R6 的未来阶段安排。** 保留历史证据，不修改已合格 0.11.0 Product/L2/Task DAG。

## 2. 单一 0.11.x 开发列车与验收

- ``version/v0.11.0`：已验收的 Stage-0 历史基线。
- **`version/v0.11.x`：唯一后续阶段集成分支**；每个阶段沿最新已验收 HEAD 开发、做最小 Product/L2 增量与必要 Task DAG、实际源码和 scoped validation，受控合入并记录阶段快照。
- **`0.11.0…0.11.9` 是内部渐进阶段，不分别对外发行。** 每阶段验收可独立复现，前阶段已合格且未变化的证明只复用，不重复跑全套 CI 或做完整 Release Qualification。
- **只有 0.11.0–0.11.9 全部必需能力通过一次最终组合验收**，才创建唯一正式 `main` PR、受控合并并形成正式 Tag/GitHub Release；不预先把版本阶段号等同正式 SemVer Tag。npm Publish 不是默认必需动作。
- **【R4 当时的计划性约束，非当前进度】** 此段最初只固定版本阶段和目标，不因规划确认就自动启动实施；现在 0.11.1 已完成限定交付，后续阶段继续在实际开工时明确具体 PRD/AC 和验收责任，避免无限扩张。

## 2.1 标准 Element 体系：所有阶段复用优先，逐步积累（R29 新增规范）

**强制设计原则：** `0.11.1–0.11.9` 期间发现跨领域、语义稳定、可通过普通 Element/Function/Content 合同封装的公共能力时，优先提取为 **Standard Element**，后续版本以 BUILD 显式选定、直接 Extension/Import 复用为默认路径；不能每次编写新的通用 Reader、状态机规则、Guard/Validator/Selector。不是“所有功能都 Element 化”：Node 标准库/纯基础安全机制和 KDP/BUILD/Lock/Boot 权限与执行引擎继续留在 Engine 层。

- **三层架构**：Contracts/BUILD/Lock/KDP primitives → **Standard Elements（可选普通 Package）** → **Domain Elements**。Standard 是资产资格，不是新 `ElementDefinition.kind`、额外 Runtime、全局注册中心或对 BUILD 权限的例外。
- **从已接受的 0.11.1 开始提取**：demo `readJson/readYaml` 目前并非独立标准包；真实 JSON/YAML 解析还在 `workflow-execution.ts`。优先归一到同一套真正可重复使用的 Reader Element，并把可信资源/UTF-8/大小/摘要授权保留在现有 BUILD/KDP；**不能保留两套有不同安全语义的解析器**。XState Actor 引擎继续在 KDP，只提取跨领域的声明式状态模型、具名 Transition/Guard 模板为标准 Element/Content，不创造第二 Workflow Runtime。
- **实施责任**：v0.11.1 [#1656](https://github.com/kaicreator-mm/domain-harness/issues/1656) 在收尾时负责真实提取并跨域验证首批 JSON/YAML Readers，v0.11.2 #1612 仅在新领域语义代码中消费，按真实需要提取状态转换模板；后续各版每次先做最小 Catalog/复用检查。保留各版本唯一主 Issue 和原范围，不重开 0.11.1 已接受任务来要求重新全量测试。
- **标准资格**：`CANDIDATE → STANDARD_ACCEPTED → DEPRECATED/REPLACED`，仅在具体版本、Function/Schema/权限、真实跨场景 clean-packed 调用、必要正反例及独立 Exact-SHA 审核后提升。只更新 Catalog 与本阶段必要代码，无人为数量目标、永久任务和行政 Gate。
- **完整且优先适用的技术规范**：[Standard Element 体系与递增复用规范](../architecture/DomainHarness_v0.11.x_STANDARD_ELEMENT_SYSTEM.md)。所有后续版本 L1/L2、Task/PR 必须先复用已存在、语义适用的 Standard Element；若不使用，留下具体技术理由，不自动复制业务无关的解析器和流程组件。

**【HISTORICAL · R29 快照】当时真实状态**：v0.11.1 已按 R27 Product/L1/L2 `ACCEPT_SCOPED`、T11–T14 全部完成并合入；版本列车 `3145104258a4da5f8cc940482ff77322b97d6cf6`。本 R29 只是新增跨版本复用规范，**首批 Standard Element 源码提取仍为 CANDIDATE/NOT_IMPLEMENTED**；不将已接受的 T14 示例 Reader 谎称已发布的标准库。不单独对外发行 v0.11.1，整个 0.11.x 完成后统一 main/Release。

## 3. 版本正式划分：按照 Harness/Agent 纵向闭环逐步完善

| 阶段 | 版本定位 | 本阶段主要交付 | 独立验收结果 |
|---|---|---|---|
| **0.11.0 — Foundation** | 新架构能定义、装配、运行一个 Domain App（**已通过 Scoped 验收**） | Element/Content/Function；K/S/B Package；BUILD/AOT/Lock；Boot→唯一 KDP→App Init；clean public SDK；Selected no-effect Function | 历史四工作区 clean-packed SDK Consumer 能构建、启动（R53/R58 后公开产品仅一个 SDK）、执行实际已选 Knowledge/Rule 改变结果的 Function；AC01–AC10 Scoped PASS |
| **0.11.1 — Task Execution** | 使用 Workflow + State Machine 实现**确定性 Task Execution Loop** | Goal/TaskRun、Workflow Step/Branch、Task/Domain 状态机合同、Guard、Bounded Coordinator/Observation/Outcome；选定 Function 的步骤执行 | 无 LLM/外部 Effect 的多步真实任务，能 COMPLETE、ASK/WAIT、REJECT/UNKNOWN，不能非法转移或无限循环；简单 Function 仍可直接调用 |
| **0.11.2 — Domain Intelligence + Authorized Action（R65 COMPLETED_SCOPED / MERGED）** | 单一 Knowledge + Workflow 语义/行为闭环，真实受控业务动作同版实现 | 生成期不可变 Data Knowledge、原生 Function Knowledge/内聚 Business Element、Intent Recognition/Handling 两类 Workflow 用途；有界 Query、SQLite DB、参数化 SQL、Vector、Graph、Expression 普通 Standard 能力；State/CAS、静态已选 Tool/Host、PREAUTHORIZED/USER_APPROVAL、最小可靠 Effect/Journal/readback/UNKNOWN | 两个真实领域的静态知识改变决策与公共 Query 复用；真实 Host 预授权及需要用户确认两条 Effect 路径、并发条件提交、丢 ACK/UNKNOWN、重复请求安全；不复活 KDP Permit/第二 Runtime |
| **0.11.3 — Semantic Interaction（R9 L1 FROZEN_SCOPE）** | 领域知识驱动的人机协作与持续意图确定 | 关键决策优先、候选方案优先、动态多步表单、最小确认、单意图多轮与多独立意图局部等待；实际可复用 Standard 实现及 Agent-first 消费，复用 .2 双 Workflow 与授权；程序识别，LLM 可仅接口/mock，真实 LLM 归 .5 | [R7 PRD/L1](./DomainHarness_v0.11.3_R7_PRODUCT_L1_SEMANTIC_INTERACTION.md) SI-L1-01–12（含 09A/09B）；真实两域、两种客户端适配、独立生成者；先冻结 L1 再审核优化 .0–.2，之后 L2 |
| **0.11.4 — RESERVED/HISTORICAL（R25 scope）** | 原 Authorized Action 已在 #1612 完成交付并独审通过，本内部阶段编号保留追踪，不再独立实现同一内容 | #1614 保留历史原 AC1–AC3、对应 0.11.2 DI-L1-08–10；如未来需要为 .4 分配其他正式产品能力应由 Owner 单独重新裁决；**不因此自动重排 0.11.5–0.11.9** | 审核确认不存在第二套受权 Tool/Host/Effect 或重复实施工作包；本行表示历史编号保留，不表示本阶段需独立实现或已经发布 |
| **0.11.5 — Bounded Reasoning** | 已选知识与业务 Workflow 不足时调用可选有界 LLM，受控提案而非自授权 | Provider-neutral LLM/Context、选定模型能力、步数/时间/费用预算；复用 0.11.2 已受信的 Tool/Effect 与业务状态，按实际业务消费 0.11.3 交互 | 已知问题零 LLM；未知问题一次真实有界模型提案/已选 Tool 观察；越权、非法 Tool、预算耗尽不得提交 Effect 或虚报 COMPLETE |
| **0.11.6 — Durable Execution** | 持久 TaskRun/checkpoint、暂停恢复与可靠控制 | 复用 0.11.2 由真实资源/Effect provider 维护的 attempt/journal/receipt；实现完整 TaskRun checkpoint、pause/resume/cancel/timeout、跨进程恢复与 callback | 重启恢复不重复 Effect；UNKNOWN 未确认保留；不假设最小化 KDP 负责所有 Journal 或重复构建动作执行器 |
| **0.11.7 — Execution Evidence** | 收集任务执行信息，为两层反馈提供事实 | Task/Workflow/Step/Tool/LLM selected path、Package/Strategy pins、Goal/Outcome/失败原因/耗时/用户反馈，最小授权脱敏记录及 Client/Server 可交换摘要 | 对一次实际任务能确定“做过什么、走了哪条策略、为何调用 LLM、结果是什么”；未经授权数据不上传 |
| **0.11.8 — Trusted Execution Evidence & Task Experience（COMPLETED_SCOPED）** | 可信任务经验及证据消费，独立离线任务亦可受益 | 原 A1–A6：已验证纯语义结果、当前适用性及 Guard、跨进程 SQLite、实际反馈；必要公共封装由 .9 真实消费驱动 | T03 #1618/7389393609 接受；#1843 已合并 exact tree 一致，历史 Demo 与同归档平台资格继承 |
| **0.11.9 — Multi-Intelligence Collaboration & Domain Evolution（SDK Final）** | 三类工具、三种模型、双起点最小实际进化闭环 | 必要 evidence/experience 公共增量、非 chat Typed Decision 受控调用、动态成果固化与已有资产修复共用候选/验证/授权采用/版本/回退/反馈；Backend 仅必要辅助 | 实际两类进化的后续业务结果、真实模型/工具协作、原 E02–E07 必需目标与当前历史 Demo、packed SDK、O70-15 最终资格；E08 模型质量独立非阻塞 |

**R25 冻结后的结构机制与产品价值关系：** 0.11.1 的 Workflow/StateMachine 是 Task Loop 基础；0.11.2 将其语义化并增加完整受权实际行动；0.11.3 负责多轮用户表达/交互；原 0.11.4 功能已确定在 Product/L1 归属 0.11.2（实际实施待 L2 审核），编号保留历史；0.11.5 的有界 LLM 与 0.11.6 的持久 TaskRun 分别使用前述已有能力；0.11.7–0.11.9 用真实反馈改进未来能力。它们是同一 DomainHarness SDK 的按阶段扩展，不是多个并行 Runtime。

## 4. Experience & Evolution：保留原始双层多级反馈，拒绝过度设计

原始依据：
- [冻结 v0.3 PRD ``8,11–13](https://github.com/kaicreator-mm/domain-harness/blob/main/docs/product/DomainHarness_v0.3_PRD_FROZEN.md) — 确定性结果 → 精确语义复用 → 已晋升 Workflow → 有界 LLM，区分 Journal 与 Cache；LLM 求解可发展为经验/Workflow/Rule，但不能自动晋升。
- [#1398](https://github.com/kaicreator-mm/domain-harness/issues/1398)、[#1395](https://github.com/kaicreator-mm/domain-harness/issues/1395)、[#1496](https://github.com/kaicreator-mm/domain-harness/issues/1496) — 当前 Task 轻量反馈、Client 本地经验、Server Meta 汇总与后续经批准的版本更新。
- [#1477](https://github.com/kaicreator-mm/domain-harness/issues/1477)、[#1478](https://github.com/kaicreator-mm/domain-harness/issues/1478) — Domain-bounded Harness 是领域智能消费者，而非通用 Agent 和 Forge 替身。

**只保留用户提出的四个 Concern，并将其落在三个阶段：**

1. **收集任务执行信息（0.11.7）**：采集必要真实事实，不额外建第二日志平台、Memory DB、Meta Runtime；Step/Outcome 等早期版本已有基础日志直接复用。
2. **周期性汇总与流程优化（0.11.9）**：Server 定期或按需分析已授权的执行摘要，提出最小优化建议；如果没有真实外部验证与批准，不冒称已正式发布的领域智能。
3. **Client/Server 各自进化（0.11.8 + 0.11.9）**：Client 在离线/本地优先做确切结果与选定流程的轻量复用；Server 横向聚合任务证据并生成更通用的新版本改进，两端通过有限可检查的摘要/版本接口对接。**不是双 Kernel，也不是两个 Agent 引擎。**
4. **LLM 经验化（0.11.8 + 0.11.9）**：一次未知问题由选定 LLM 解决后，仅记录“是否真正解决、适用范围、验证证据”，相同语义下合格纯决策可精确复用；重复模式可形成 Workflow/Rule 候选。只有独立验证与明确授权的新资产才进入未来 Package，不能热替换现有实例。

**只要能实现这四项并独立验收，就不需要再拆单独的 Shadow/Qualification/Promotion/Memory 平台版本。** 这些是流程中必要的判断和适配，不是 DomainHarness 必须自研的一套平台。Client 本地记录是否同步给 Server 受用户和应用权限控制；Server 的定时任务由用户部署的 Host/调度器配置，不能假定 ChatGPT 或外部 Agent 后台自动运行。

## 5. 分阶段交付与源真相

- **0.11.0 的事实不变**：已完成 Element-First 基线和唯一 Demo `examples/v011-basic-app`，#1597 / PR #1601，Woodpecker #2759；AC01–AC10 是 Scoped PASS，不能凭旧版测试或本规划提升任何 Full Conformance。
- **【HISTORICAL · R29 快照】0.11.1 已完成限定交付；0.11.2–0.11.9 仍处于规划/实施待验收阶段**：后续每阶段明确最小 Product/L1 delta、必要 L2、任务 DAG、真实 Consumer/负例，且只验证实际改动；不得因分配版本号自动获得 L1/L2 资格。
- **【HISTORICAL · R29 当时下一步】** 继承已接受的 0.11.0/0.11.1 基线，在 0.11.1 #1656 下完成真正可复用的标准 Reader Element；#1644 已标历史，0.11.2 仅消费；不得由文档更新触发长期本地 Agent 任务。
- **不纳入本轮默认完成门**：跨平台所有 Target、通用多 Agent 协作、全平台知识图数据库、全面 DIS Full Conformance、Server 专用学习基础设施、所有下游旧业务迁移。实际需要时单独明确为 0.11.x 后续范围，不预设新的必须版本。

<!-- /DH_V011X_OWNER_CONFIRMED_FULL_REWRITE_STAGE_ROADMAP_20261121 -->

<!-- DH_V011X_ONE_ISSUE_PER_VERSION_HISTORICAL_MAPPING_R1_20261121 -->
## 6. 每个阶段一个版本主 Issue（完整索引）

**结构决定：** [总控 #1563](https://github.com/kaicreator-mm/domain-harness/issues/1563) 只负责任务索引和跨阶段进度；每个内部版本**只保留一个版本级入口**，其内部可链接 L1/L2/Task/PR，但不能再建第二版本总控。已存在的 0.11.0 #1564 和 0.11.1 #1605 继续使用；后者的 [L2 #1608](https://github.com/kaicreator-mm/domain-harness/issues/1608) 是附属技术设计，不是独立版本主 Issue。

| 内部版本 | 唯一版本级 Issue | 交付主题 | 当前状态 |
|---|---|---|---|
| **0.11.0** | [#1564](https://github.com/kaicreator-mm/domain-harness/issues/1564) | Foundation | Stage-0 accepted; internal only |
| **0.11.1** | [#1605](https://github.com/kaicreator-mm/domain-harness/issues/1605) | Task Execution | R27 Product/L1/L2 ACCEPT_SCOPED，T11–T14 合入，#1605/#1608 已关闭；内部阶段完成 |
| **0.11.2** | [#1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) | Domain Intelligence + Authorized Action | R25 Product/L1 scope FROZEN，L2 design admitted，源码/CI/功能验收未开始 |
| **0.11.3** | [#1613](https://github.com/kaicreator-mm/domain-harness/issues/1613) | Semantic Interaction | R9 L1 FROZEN_SCOPE；[#1724](https://github.com/kaicreator-mm/domain-harness/issues/1724) COMPLETED_SCOPED；R14 L2 已冻结原范围；T30/T31A 已验收；[R23 SDK 能力与 DAG 修订](./DomainHarness_v0.11.3_R23_L2_STANDARD_CAPABILITY_AMENDMENT.md) CANDIDATE_PENDING_REVIEW，B–F/T32–35 依赖待准入 |
| **0.11.4** | [#1614](https://github.com/kaicreator-mm/domain-harness/issues/1614) | Authorized Action historical transfer index | 全部原内容/AC 已按 R25 Product/L1 归属 #1612，不单独启动独立版本实现；号保留 |
| **0.11.5** | [#1615](https://github.com/kaicreator-mm/domain-harness/issues/1615) | Bounded Reasoning | Scope assigned, Product/L2/implementation pending |
| **0.11.6** | [#1616](https://github.com/kaicreator-mm/domain-harness/issues/1616) | Durable Execution | Scope assigned, Product/L2/implementation pending |
| **0.11.7** | [#1617](https://github.com/kaicreator-mm/domain-harness/issues/1617) | Execution Evidence | Scope assigned, Product/L2/implementation pending |
| **0.11.8** | [#1618](https://github.com/kaicreator-mm/domain-harness/issues/1618) | Trusted Execution Evidence & Task Experience | COMPLETED_SCOPED / MERGED |
| **0.11.9** | [#1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) | Multi-Intelligence Collaboration & Domain Evolution | Owner scope adopted; detailed requirements/L1/L2 pending |

**执行规则**：各版本 Issue 包含目标/需求/独立可证伪 AC/非目标/历史参考、阶段 L1/L2/Native DAG/实现 PR/审核与实际 CI 的增量状态；阶段推进与正式 Release 是不同的资格。0.11.x 是**彻底重写**，不得用历史源码、旧 ABI、旧业务功能全等或旧版 CI 冒充新版能力已实现。0.11.0 成果仅在其已验收范围内复用。

> **R25 历史映射覆盖规则：** 下方 Fxx 和 44 项原本是在 2026-11-21 创建的阶段索引；本次仅改变 **F14 / FR03 / FR04 / FR14 / HF19 / HF23 / HF29 / FR08-P-SD2 / FR08-N-SD2** 的有效交付责任，从 #1614 迁移到 #1612。保留原 #1614 链接用于 provenance，不再由其实施。其它旧 Stage-0/1 已验收事实不变，所有 FRxx 未实施的功能不得因为迁移而宣称合格。

### F01–F19 全局功能盘点的主归属

以下 **Fxx** 特指全局 [#1567](https://github.com/kaicreator-mm/domain-harness/issues/1567) 的历史功能 ID，**不是 0.11.1 #1605 的局部 F01–F10 产品编号**。一项功能可以跨阶段增强；表中仅列首要推进入口，后续必须去当前版本 Issue 检查其实际范围。

| 全局历史功能 | 主要版本入口 | 说明 |
|---|---|---|
| F01–F06 | [0.11.0 #1564](https://github.com/kaicreator-mm/domain-harness/issues/1564) | Element/Package/BUILD/Boot/Function/Consumer 结构子项已纳入 Stage-0；领域语义、真实 Effect、复杂任务等不倒填为已完成 |
| F07 | [0.11.5 #1615](https://github.com/kaicreator-mm/domain-harness/issues/1615) | 全面 Domain Harness/LLM；Task Loop 在 #1605、语义在 #1612，恢复/证据/经验跨 #1616–#1618 |
| F08 | [0.11.2 #1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) | Knowledge Query/Applicability + 通用 SQLite/SQL/Vector/Graph/Expression，静态 Data Knowledge 不热写 DB |
| F09–F10 | [0.11.3 #1613](https://github.com/kaicreator-mm/domain-harness/issues/1613) | 领域 UI/多轮澄清归 #1613；结构化 Intent 识别/处理以及真实 Tool/Effect 归 #1612 |
| F11 | [0.11.5 #1615](https://github.com/kaicreator-mm/domain-harness/issues/1615) | Provider/Harness；旧 Provider HTTP 通过不等于新 Provider/LLM E2E 完成 |
| F12 | [0.11.9 #1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) | 双层多级反馈总体闭环；确定性解析、精确经验、执行采集分别归 #1612/#1618/#1617 |
| F13 | [0.11.2 #1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) | Forge 产物的消费边界；Forge/KG 生产和符号化验证不属本仓库重写 |
| F14 | [0.11.2 #1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) | 原 #1614 归属迁移：真实 Tool/Host/Effect/最小 Attempt/Receipt 与安全边界在 #1612；完整 Durable/高级互操作看 #1616 |
| F15 | [0.11.6 #1616](https://github.com/kaicreator-mm/domain-harness/issues/1616) | 真实必要的 Event、Callback、互操作；通用 Event Bus 非默认必做 |
| F16–F17 | [0.11.0 #1564](https://github.com/kaicreator-mm/domain-harness/issues/1564) | 新 SDK/命名/一个真实消费者完成 Stage-0；后续复用场景，不强制重建旧多业务 App |
| F18 | [0.11.9 #1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) | DomainHarness 自举的小型 Consumer 仅可选；完整自举不能凭本规划自动成为发布门 |
| F19 | [DIS Conformance #1499](https://github.com/kaicreator-mm/domain-harness/issues/1499) | **独立标准/资格线，不属于任一 0.11.n 的默认完整实现承诺**；新 SDK 仅执行其适用必要合同 |

### v0.10 历史 44 项的归属对照（全部已映射，非迁移任务）

来源：[历史 44 项 Crosswalk](https://github.com/kaicreator-mm/domain-harness/blob/main/docs/roadmap/DomainHarness_v0.10_HISTORICAL_CAPABILITY_CROSSWALK.md)。每项**只分配一个用于分析的主 Issue**；同一业务机制可能在新版本多个阶段渐进增强。将它们称作历史设计/反例参考，而不是“新版 44 项必须重做”。历史 ID 映射核对：44/44，重复 0，缺失 0。

| 版本级 Issue | 历史能力 ID（参考索引，绝非完成证明） |
|---|---|
| 0.11.0 / [#1564](https://github.com/kaicreator-mm/domain-harness/issues/1564) | FR06, FR13, HF22, HF25, HF28, HF30, HF31, HF33, HF34, NEW-FUNCTION-01, NEW-FUNCTION-02, NEW-FUNCTION-03, NEW-FUNCTION-04 |
| 0.11.1 / [#1605](https://github.com/kaicreator-mm/domain-harness/issues/1605) | FR01 |
| 0.11.2 / [#1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) | FR02, FR05, FR11, HF24, FR08-P-SD1, NEW-FUNCTION-05; **from historic #1614:** FR03, FR04, FR14, HF19, HF23, HF29, FR08-P-SD2, FR08-N-SD2 |
| 0.11.3 / [#1613](https://github.com/kaicreator-mm/domain-harness/issues/1613) | FR10, FR15 |
| 0.11.4 / [#1614](https://github.com/kaicreator-mm/domain-harness/issues/1614) | **HISTORICAL ONLY**：上述八项已转归 #1612 的实际实施与验收；本行不再另行分配 ID/任务 |
| 0.11.5 / [#1615](https://github.com/kaicreator-mm/domain-harness/issues/1615) | FR07, FR08-N-SD1 |
| 0.11.6 / [#1616](https://github.com/kaicreator-mm/domain-harness/issues/1616) | HF16, HF17, HF18, HF20, HF27, HF32 |
| 0.11.7 / [#1617](https://github.com/kaicreator-mm/domain-harness/issues/1617) | HF26, NEW-FUNCTION-06 |
| 0.11.8 / [#1618](https://github.com/kaicreator-mm/domain-harness/issues/1618) | FR08, FR12 |
| 0.11.9 / [#1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) | FR09, HF21 |

**历史对照的约束**：对某历史条目若新架构没有真实消费价值，版本 Issue 可以明确 OUT / OPTIONAL / REPLACED，不必实施；必须保存不采纳的原因。v0.10 原来提供的 Kernel/Workflow/Model/Provider 的具体 API、存储/Actor 格式、测试与可执行源码不自动成为 0.11.x 公共接口。跨版本进展在主 Issue #1563 统一追踪，阶段内仅维护其版本 Issue。

<!-- /DH_V011X_ONE_ISSUE_PER_VERSION_HISTORICAL_MAPPING_R1_20261121 -->


> **【HISTORICAL · R69 审核前候选，现已 R74 受审合并】**：原仅 Reader 的目标已变更为两个双向格式 Element `dh.std.file.json` / `dh.std.file.yaml`，使用 Node 内置 JSON + pinned `yaml@2.9.1`。Write 是纯序列化输出，实际持久化须单独授权，避免引入越权 Host fs；此为 #1656 同版工作，不转移到 0.11.2。是否合格仍取决于新 Exact-SHA CI 与独立审核。
