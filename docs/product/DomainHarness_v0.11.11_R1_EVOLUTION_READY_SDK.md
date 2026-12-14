# Domain-Harness 0.11.11 R1 — Evolution-Ready SDK & Reference Evolution Loop

状态：OWNER_DIRECTION_RECORDED / PRODUCT_L1_CANDIDATE / L2_AND_DAG_PROPOSED_NOT_FROZEN
主 Issue #1848；总控 #1563；Evolution #1846；合并原 #1849 全部有效义务。0.11.12+ 不预分配。ADS 4.18.0@2c395c55569fe2edf3f4135f12d3d069e526d0b7（继承项目 pin，不改变标准）。基线 2c183f5c41436f9d66708796cab246e54585647c（PR #1855 尚未合并，CI #3487 成功；.10 限定工程交付而非模型资格或发布）。证据 #1847/7709026089；#1876 保留 20 项未完成原模型义务；HDKC PRE-01–09 #1846/7709384095、7711770022；Simulator [#264](https://github.com/kaicreator-mm/domain-simulator/issues/264)。

## Product/L1 候选

目标：SDK 进化支持正式工程交付；通过真实执行的统一 Evolution Business Workflow 证明新增领域能力和已有资产优化两种起点的完整循环。外部能力仅完成实际闭环所需的最小实现，按最终产品归属继续独立进化。不是重新训练全套模型、重构 SDK、建第二进化引擎或完成其它产品发行。保留 .9 V4/V5、E01–E08 和 .10 正负结果；不重复已证实能力。未合格模型不得作为生产依赖；不以其合格阻塞充分的规则路径。0.11.11 为 0.11.x 收官候选，不自动授权发布。

HDKC：DM3 提示词/上下文；DM2 基模领域微调；DM1 专项模型训练；DM0 显式规则化/程序化。DM0 到 DM3 按需要求解，反向按证据固化、层内优化或跨层迁移，不强制逐层调用/训练。DM2 语义及类型化决策，不承担开放生成。formal-tools 是 DM1/2/3 可调用的独立专业工具库，不属于 DM0；工具可被资产依赖但不改变归属。AWM/SWO/WML 仅作为研究参考，不增加子系统或验收硬依赖。

### 产品验收（可证伪）
AC01 SDK/Ext 现有公开能力盘点，实际消费者驱动最小增量；纯 SDK 独立安装与调用，不依赖 Ext、外部产品、研究或 Business 实现；适用 Ext 可独立安装。现行公共合同和历史核心回归保留。
AC02 两类独立 Business Workflow 起点共享候选/验证/采用/反馈过程；在执行态记录实际来源、目标、预算与隔离，不能热改当前任务或绕过权限。
AC03 新增能力：从实际有效任务证据得到可执行、非缓存的候选领域资产；剥离旧事实、权限、运行收据。绑定新实际输入、至少一次后续原生 Task Workflow 消费；可测量正向增益并保留正确拒绝/UNKNOWN。
AC04 已有能力：实际缺陷、竞争原因及可区分干预，有界修复；同任务对照、不同场景族验证、后续真实新输入消费，证明改善且无适用的硬回归。不把事实漂移或正确拒绝误诊。
AC05 采用由 App/Host 权威选择，候选与实际证据分离，根合同兼容、明确资产版本、实际选择及消费记录；错误候选拒绝；已采用版本在隔离研究环境下实际反馈触发未来运行回退，验证旧版本重新被消费（不是撤销外部效果，不把拒绝当回退）。
AC06 两类起点使用同一机制，至少两次实际后续消费并有反馈连接；收益按预声明业务 Oracle、执行成本、调用次数等测量。场景族不重叠且验证状态覆盖；历史开发回放不是独立真值。使用模拟领域可接受，但必须实际 SDK/Workflow 执行，不声称真实客户或生产收益。代表性领域一个纵向闭环优先，第二领域仅在实际缺口/复用价值要求时扩展。
AC07 外部能力通过已有公开合同按需本地/CLI/HTTP 消费，可替换；缺少正式服务不阻塞本地最小实现。真实调用与失败/UNKNOWN 如实记录。DM1/2/3 调用适配只在闭环确需时实现，未训练/未调用不冒称完成；模型研究/全路径优化、全部12域、完整外部产品与实际跨仓迁移不是版本退出门。
AC08 组件归属/迁移清单、真实经验（每次尝试、失败/成本/适用边界）、packed SDK/适用 Ext clean consumer、受影响回归与 exact SHA CI；原发布门保留，未授权不 main/tag/npm publish/release。只继承相同输入/范围的历史证据。

## L2 候选：最小架构与所有权
复用现有 native Workflow/Element/Function/Invocation/Communication、Evidence/Memory、Asset/Model/Rule/Knowledge/Evaluation Ext、宿主权限与生命周期。SDK 是嵌入式通用基础；不增设 EvolutionEngine、DM role 类型、第二 Workflow VM/调度器/数据库/全局运行根。通用能力缺口必须以真实调用失败或未满足的稳定语义证明；使用原生业务代码/Ext 足够则不改核心。

| 能力 | 最终所有者 | 当前存放 | 发布/依赖/迁移 |
|---|---|---|---|
| 核心执行、通用合同、证据/Memory、调用、生命周期、通用 guard | SDK | packages/domain-harness | SDK 独立发布；不依赖 Ext/Business/外部 |
| 通用资产、模型、规则、知识、证据、评价等可选组件 | Ext | 现有 packages/ext-* | 独立可选包；Ext→SDK；显式无环 |
| 进化需求、归因、策略、候选/验证协调、反馈 | Evolution Business | examples/evolution 及适用现有业务目录 | 不打包 SDK；同 SDK 运行；App/Host 持有采用权限；可长期参考或 Backend 按需复用 |
| 数据生成、场景、模型训练/微调、上下文优化、规则提取、专业评估 | Simulator | 继承 examples/evolution/decision-model/；新增必要部分隔离于研究/孵化区 | 不随 SDK 发布；迁移到 Simulator #264，条件：实际消费者合同稳定、谱系/失败/数据权责明确 |
| 资产生成/编译/构建 | Forge | 最小外部适配或独立孵化目录 | 公共输入输出、可重建候选、经验证后迁移；无强制实现依赖 |
| 通用数学/统计/优化/求解/形式化工具 | formal-tools | 既有外部工具，必要独立适配 | 不归 DM0；复用优先；新通用算法有真实复用再移交 |
| 远程模型及共享服务 | Backend | 仅实际需要的适配 | 有服务需求才建设，不要求平台迁移 |

代码物理位置不等于所有权，不移动数千历史研究文件。M00 逐个实际组件补 owner/currentLocation/publicContract/runtimeDependency/publishWithSDK/migrationTarget/extractionCondition；不新增管理平台。不改变 SDK 公开资产格式或引入统一无类型 execute。根合同由 Domain App 拥有；同进程/跨设备都可，专业服务按公开接口调用。Domain Simulator #183 v0.0.5 既有范围与 release gates 不变。

### 业务生命周期（不是 SDK 新类型）
证据→机会（增长/修复）→策略（DM0–3 可跳层）→候选（来源、旧版本、适用条件、预期收益、约束、可测试 payload）→实际对照（冻结独立参考，状态覆盖，合法拒绝）→App/Host 选择→新 run 绑定当前事实和版本→观测/反馈→继续/NO_CHANGE/回退。验证不足正常终止 UNKNOWN/NEEDS_EVIDENCE；不强制晋升。参考实现调用现有 SDK，专业逻辑由 Business/可替换适配承担。旧执行效果不可重放，回退只影响后续选择。

### 实施拓扑（ADS 能力优先、Concern、Scaffold-aware）
选用六个能力组，避免按 DM 层或每个资产类型重复建引擎。比较顺序全量建 SDK（容易过度设计）、所有外部产品先实现（阻塞消费）、实际业务 vertical slice 反推最小 SDK 增量（选用）。M01 SDK 缺口与 M02 Business scaffold 可在 M00 后并行，M02 先消费现行 API；若发现实际公共缺口，M01 受影响测试后再集成，不能提前绑定未经冻结接口。M03 两起点按不同资产写集并行，合并生命周期；M04 实际消费及回退；M05 累计交付。逻辑图见 R1_TASK_DAG_CANDIDATE.json；未物化原生依赖，不作为 dispatch 权威。

### 验证策略
预研 Education 500 native rows/250 families，历史开发面板只能辅助选择方向；HDKC-PRE-06 第一轮75/100、二轮105/150，状态覆盖不足导致不晋升；坏候选25错误，拒绝不等于 rollback。M00 选择已有真正新能力/缺陷及验证参考，不强制 Education；优先 Catalog/Education 或 Workshop 中实际可证明收益的范围。复用 R55 12域36,000已填充训练槽位、6,000历史原生执行；60,000 是目标非已证实总量。未访问未来 holdout。不使用新大规模训练；若模型确有必要，按 #1876 精确资格和实际需要拉取，原限制保持。对照保留 baseline 与负结果；禁止事后调同一验证组或把模拟标签等同真实客户事实。

### ADS 准入
本文件记录 Owner 指示推进合并、SDK优先及外部最小闭环；Product/L1、L2、DAG 作为候选，按 ADS 顺序接受/冻结、原生依赖物化和任务准入后实施。可一次集中限定独立设计检查，不重复 .9/.10 审核，不自审冒充独立结论。现有 .10 exact CI 仅历史基线。任何新源码、CI、实际模型调用、生产采用、发布均未由本文证明。