# DomainHarness 0.11.10 — Task DAG R4（Owner 终审候选）
STATUS=OWNER_REVIEW_PENDING_NOT_ACTIVE
BASE=ec80754f5797a48e163a5ab48b9b63f00b176ff7
PR=#1855 · #1847
当前 v3 仍为历史有效执行基线；R4 未获 Owner 最终审核前不启动新的实验。R4 不改变 .11/.12、既有独立参考、无发布原则。

## 1. 交付目标和原则
**研究如何生成最适合具体领域且能力尽可能强的模型，形成可执行、可复用、可迁移的选型、自主训练、基模适配、领域知识/流程学习、评价、优化与采用方法。** 不是单模型竞赛，不要求所有模型用同一个配方。实际训练、真实业务使用和独立资格是方法有效性的证据。
**复用之前的研究优先**：每个任务先确认 direct/adapt/reference/gap，记录精确来源、适用条件、负结果和必要增量，不重复已经有证据的实验、工具和审核。既有资料/论文/工具（含 formal-tools）、代码、数据、模型、经验都在实际适用范围内复用；不将不同任务的标签/结果当作新任务资格。无强制模型库扫全、无额外泛化审批。
DM0 Workflow/状态机/规则/求解器确定性优先；DM1 <=100M 结构化剩余决策，100K–1M 自主训练第一 witness；DM2 数B主力模型（研究 <10B，总参数），选择已有可训练基模，动态内容、领域知识与流程、残余自然语言；DM3 外部强模型仅按需教师、灰度/进化候选和兜底，既有外部服务契约和数据批准，不是常规在线主力。模型无执行/效果授权。SDK 不新建智能运行时。

## 2. 交付物驱动的 R4 DAG
M01–M07 生命周期保留，按真实输入/输出依赖重组；历史已完成/封存节点移入不可重置的证据账本，不将旧研究“重新做一遍”。优先 M01-R 轻量复用登记（实际实施，不是新审核门），随后 M01-B0/M01-L2 两个 P0 任务契约并行。数据准备/训练基线并行；B 模型不等待 L，语言扩展不阻断 DM2 第一领域适配；正式采用仍有严格独立资格。
| ID | Depends | Priority | Deliverable |
|---|---|---|---|
| M01-R | Owner 批准 R4 | P0 | 复用与差距清单、统一模型建设 Profile/收据最小骨架 |
| M01-B0 | M01-R | P0 | DM1 真实剩余结构化决策、可度量业务效用与最小契约 |
| M01-L2 | M01-R | P0 | DM2 实际动态内容/残余意图任务及领域知识流程契约、基模要求 |
| M02-B | M01-B0 | P0 | DM1 结构化数据与独立参考封存 |
| M02-L2 | M01-L2 | P0 | DM2 动态内容、领域流程与残余意图数据、独立评价参考 |
| M02-LA | M01-L2 | P1 | 新增语言适配语料与独立语言参考 |
| M03-B0 | M01-B0 | P0 | DM1 确定性/简单模型基线与可执行训练适配 |
| M03-LP | M01-L2 | P0 | DM2 基模选型及实际训练可行性 |
| M03-B1 | M02-B, M03-B0 | P0 | DM1 首个自主训练模型及训练配方 |
| M03-L2 | M02-L2, M03-LP | P0 | DM2 已有基模领域适配与动态任务候选 |
| M04-B1 | M03-B1 | P0 | DM1 单步知识应用和工具决策开发证据 |
| M03-B2 | M04-B1 | P0 | DM1 真实多步工具调用 Workflow 与结果反馈 |
| M04-B2 | M03-B2 | P0 | DM1 多步开发闭环及候选选择 |
| M04-L2 | M03-L2 | P0 | DM2 动态内容和残余意图开发评价 |
| M03-LA | M02-LA, M03-L2 | P1 | DM2 语言扩展与保持方法实证 |
| M04-C | M04-B2, M04-L2 | P1（按需） | 按真实混合输入需求的适配与评价或不适用 |
| M04-X | M04-B2, M04-L2 | P0 | 多角色分流与 DM3 条件协同的真实 shadow 路径 |
| M04-T | M04-B2, M04-L2, M03-LA | P0 | 可执行模型建设方法、模板、跨领域迁移见证 |
| M05-B | M04-B2 | P0 | DM1 候选资产及目标运行形态 |
| M05-L | M04-L2, M03-LA | P0 | DM2 候选资产及目标运行形态 |
| M04-QB | M05-B | P0 | DM1 精确模型/运行形态独立资格 |
| M04-QL | M05-L | P0 | DM2 精确模型/运行形态独立资格 |
| M06-B | M04-QB | P0 | DM1 独立 Evolution Workflow 授权采用/拒绝及回滚 |
| M06-L | M04-QL | P0 | DM2 独立 Evolution Workflow 授权采用/拒绝及回滚 |
| M07 | M06-B, M06-L, M04-X, M04-C, M04-T | P0 | 真实后续业务消费、反馈及版本方法交付验收 |

## 3. 每节点验收出口及复用对象
### M01-R
- 出口：实际检索相关已有研究/代码/工具/数据/负结果；列 direct/adapt/reference/gap 与精确来源、适用边界；只登记首批任务所需，后续节点滚动更新，不全库重审
- 复用：M01-L,M02-L,M03-L0; M09; DOMAIN_TRAINING_TEMPLATE; .9/E08/V6/R01–R15.2
- 资源：CPU/PREP

### M01-B0
- 出口：现有业务节点、确定性 comparator、任务/状态/知识/候选/工具绑定/结果/预算/ASK STOP；若现有案例不足选真实其他领域或标明模拟；不能以明确选择或算术充数
- 复用：M01-B0,M01-B1; R11; B0/B5; existing Workflow/typed contracts
- 资源：CPU/PREP

### M01-L2
- 出口：固定内容正确性/可验证结果、动态节点及语言需求，明确规则可处理部分；候选按任务选择，数B主力、<10B研究；现有语义分类仅为控制
- 复用：M01-L2,M01-L; candidate matrix, S0, D0–D4
- 资源：CPU/PREP

### M02-B
- 出口：真实/模拟来源区分，决策前状态和后续工具结果分离；按家族/来源分割 train/cal/dev/test，含知识改变及多步轨迹；独立参考/效用/门槛预先固定；不得去掉旧文本后复制标签
- 复用：M02-B,M02-L; compile-domain split/pin mechanisms, R3/R9 seal patterns
- 资源：CPU/PREP

### M02-L2
- 出口：独立内容/任务正确性、语言和领域来源、约束/拒答、实际可验证结果；训练/校准/开发/独立测试分割；教师仅候选，不把生成结果当真值
- 复用：M02-L2,M02-L; existing intake/verification; DM3 candidate policy
- 资源：CPU/PREP

### M02-LA
- 出口：缅语为首个新增语言适配 witness，已有语言保持；许可/来源/Unicode/词表训练语料与评估隔离；另一语言按实际需求验证，若需延期由 Owner 明确裁决，不默认为完成
- 复用：M02-LA; LANGUAGE_EXTENSION_RESEARCH A0–A6, R14 tokenizer
- 资源：CPU/PREP

### M03-B0
- 出口：实际 rule/solver baseline 与技术小 fixture（不冒充业务数据）；类型编码、可变候选掩码、导出重载及成本测量；正式数据训练必须等 M02-B
- 复用：M03-B0; existing compiler/host/Workflow adapter; M03/M04/M05 methods
- 资源：V100_CPU

### M03-LP
- 出口：优先复用13元数据/5 tokenizer/R14实际转换，刷新有实质变化才增量；按任务/语言/许可/参数/算子/训练/生成与类型输出筛选代表，实际 load/gradient/reload；不穷举参数段
- 复用：M03-L1,M03-L0; R12–R15.2; matrix v3; S1/S3/T0
- 资源：V100_CPU_GPU_GUARDED

### M03-B1
- 出口：首批100K–1M（可小于此的 baseline）；实际权重更新、严格重载、完整参数统计和资源；选择知识/工具/绑定预测；失败依据训练内诊断再增量，不盲扫规模
- 复用：M03-B1; existing runner/receipt, B2/B5, R13 matching lessons
- 资源：V100_CPU_GPU_GUARDED

### M03-L2
- 出口：实际训练及 reload；同任务原始基模/直接微调/必要知识或流程训练对照；Few-B主力研究而非只测小头，资源不足记录并选择可行方案；先在开发集筛选，不读取独立测试；记录可复用训练计划
- 复用：M03-L2,M03-L1; R1–R15.2; S3/S4/D0–D4
- 资源：V100_GPU_GUARDED

### M04-B1
- 出口：固定开发集对照 rule/simple/learned；知识去除/改变、候选顺序、eligible mask、绑定、ASK；模型-only与assisted分开；质量/效用/成本及误差归因，输出多步候选或明确缺口
- 复用：M04-B1; existing assess/calibrate patterns; R8/R10/R15 order and context
- 资源：V100_CPU

### M03-B2
- 出口：按实际需要复用单步模型/普通 Workflow，执行受约束的读工具/绑定/状态更新/STOP；不新增智能 runtime；必要时根据训练参考增加短轨迹学习；失败不得跳过约束
- 复用：M03-B2; R11, .9 Workflow/Element/Function/Memory, B5
- 资源：V100_CPU_GPU_GUARDED

### M04-B2
- 出口：同起点不同实际结果导致正确后续决策；预算/终止、原生规则/求解器 comparator、真实业务效用/成本/拒答/错误及 guard；只在证据表明不足时扩容/改架构
- 复用：M04-B2; B3/B5; prior native guard
- 资源：V100_CPU

### M04-L2
- 出口：基模和适配候选实际生成/结构化输出；内容正确性、知识/流程理解、任务完成/验证、幻觉及拒答、成本；不将 R3 等分类正确数代替；固定 dev 选择可用候选或记录失败
- 复用：M04-L2,M04-L; S4; reusable calibration/assessment
- 资源：V100_CPU_GPU_GUARDED

### M03-LA
- 出口：复用 M03-L2 直接适配对照仅当同语料/任务/源版本/预算适用；否则最小必要匹配控制；实际原词表语言 CPT vs 条件词表扩展及任务适配，保持原语言/领域，测量新语言增长；不要求全候选；训练和开发评价同节点
- 复用：M03-LA,M04-L; A0–A6; R14 tokenizer; M03-L2 actual comparator
- 资源：V100_GPU_GUARDED

### M04-C
- 出口：仅实际需要时同信息 typed/serialized/mixed 对照；无需求给 scoped NOT_APPLICABLE 依据，不强制混合模型；单独语言/结构化能力不冒充混合资格
- 复用：M03-C,M04-C; B3/D2
- 资源：V100_CPU_GPU_GUARDED

### M04-X
- 出口：确定性优先/DM1结构化/DM2动态，合法必要时 DM3；记录外部调用率/成本、实际结果、外部失败时安全停止/降级（故障注入只证明路径）；教师/灰度可在数据准备期经允许使用，独立参考；不强制调用，不证明未实际调用的 provider 能力
- 复用：M04-X; role architecture; .9 existing provider/Workflow
- 资源：V100_CPU

### M04-T
- 出口：从实际两类训练抽取通用/专业差异；复用配置、编译、训练、评价、资产接口；原两个真实业务模型 train/eval/deploy/consume 仍由最终链兑现；第三不同契约配置可执行且不改通用编译器（不强制第三 GPU 训练）；以独立任务参考测量复用，不把配置测试冒充业务采用
- 复用：M04-T,M01t–M07t; DOMAIN_TRAINING_TEMPLATE; existing third-contract fixture
- 资源：CPU/PREP

### M05-B
- 出口：绑定精确 checkpoint/typed schema/encoder/calibration/lineage/limits；实际 CPU/目标平台导出重载/性能，必要 Q8/Q4 另资格；未达 dev 不选作部署候选，明确阻塞
- 复用：M05; prior asset/reload/quant tooling; R14 export
- 资源：V100_CPU

### M05-L
- 出口：语言与领域证据联合选择目标候选（非强制采用词表改造）；精确 base/adapter/tokenizer/plan/receipt/quality，实际目标运行资源/重载/必要量化；DM1资产无需等此节点；可在 L 研究前准备非采用资产工具
- 复用：M05; prior asset/reload/quant tooling; R14 source/decision export
- 资源：V100_CPU_GPU_GUARDED

### M04-QB
- 出口：冻结开发候选、运行表示及已封存任务门槛后，由独立参考/资格方执行新独立 test、真实业务 shadow、原生 guard 与该角色路由；未通过不得采用。模型-only/assisted 分开；拒答与效用/成本。量化另证；不读 test 调参。独立失败明确阻塞该角色。
- 复用：M04a/b/t,M06b; verify-product-qualification; original seal boundaries
- 资源：V100_CPU_GPU_GUARDED

### M04-QL
- 出口：冻结开发候选、运行表示及已封存任务门槛后，由独立参考/资格方执行新独立 test、真实动态内容与残余意图 shadow、实际业务验证与该角色原生路由；保留新语言/旧语言证据要求，量化另证；未通过不得采用，不调同一 test。
- 复用：M04a/b/t,M06b; verify-product-qualification; original seal boundaries
- 资源：V100_CPU_GPU_GUARDED

### M06-B
- 出口：仅认证匹配实际独立资格、root compatibility、native authorization 之后采用；拒绝候选记录 NOT_QUALIFIED 并保持 known-good，不能释放实际采用依赖；不得以 DM2 质量阻断已合格 DM1 的 scoped 采用。
- 复用：M06a/b/t; .9 candidate lifecycle
- 资源：V100_CPU

### M06-L
- 出口：同 DM1 资格/授权原则；按 DM2 实际模型、数据、领域/语言、运行形态和 root 绑定，保持 fallback；不因 DM1 未完成阻断已合格 DM2 的 scoped 采用。
- 复用：M06a/b/t; .9 candidate lifecycle
- 资源：V100_CPU

### M07
- 出口：实际合格资产在两真实业务见证中的后续任务消费（各角色授权后可独立采集，累计验收时完整）；实际路由/反馈/rollback、跨契约模板与语言建设方法复用、受影响累计回归、exact Woodpecker CI、独立最终验收。角色独立失败/拒绝不能释放采用成功依赖；未完成明确阻塞，Owner 决定范围调整而非伪造完成；不发布
- 复用：M07a/b/c/t; prior demos/CI and evolution principles
- 资源：V100_CPU_GPU_GUARDED

## 4. 既有研究与 v3 全部任务映射
原始 DAG v3: https://github.com/kaicreator-mm/domain-harness/blob/ec80754f5797a48e163a5ab48b9b63f00b176ff7/docs/product/DomainHarness_v0.11.10_TASK_DAG.md
原始 .9 accepted 4caf08ac / CI3481，demo bc63e7c3；E08/V6；独立参考 #1847/7433727787、R3 train-only #7435156231、R9 train-only #7437216992 仍有效且不可重置；R01–R15.2 actual results intact. R11 typed offer mechanism scoped. R14 metadata13/tokenizers5, Olmicro actual conversion/export scoped; R15 frozen & final-block negative results retained. Current NO model quality qualification.
| v3 节点 | R4 继承位置 |
|---|---|
| M01-L（历史证据） | M01-R, M01-L2 |
| M02-L（历史证据） | M01-R, M02-B, M02-L2 |
| M03-L0（历史证据） | M01-R, M03-LP, M03-L2 |
| M01-B0 | M01-B0 |
| M01-B1 | M01-B0 |
| M02-B | M02-B |
| M03-B0 | M03-B0 |
| M03-B1 | M03-B1 |
| M04-B1 | M04-B1 |
| M03-B2 | M03-B2 |
| M04-B2 | M04-B2 |
| M03-L1 | M03-LP, M03-L2 |
| M02-LA | M02-LA |
| M03-LA | M03-LA |
| M04-L | M03-LA, M04-L2, M04-T |
| M03-C | M04-C |
| M04-C | M04-C |
| M01-L2 | M01-L2 |
| M02-L2 | M02-L2 |
| M03-L2 | M03-L2 |
| M04-L2 | M04-L2 |
| M04-X | M04-X |
| M04-T | M04-T |
| M05 | M05-B, M05-L, M04-QB, M04-QL |
| M06 | M06-B, M06-L |
| M07 | M07 |
原 M01a/t–M07c/t 交付物继续继承；现有 DOMAIN_TRAINING_TEMPLATE.md 的两实际业务 train/eval/deploy/consume 和第三契约配置扩展保持，不新增第三 GPU 训练要求。第三配置 fixture 可复用为配置技术证据，不能代替真实业务/跨域模型资格。N-gram/Loop、进一步 Olmicro 微调、Qwen3.5 等候选、词表/中间 checkpoint、剪枝蒸馏只在实际诊断支持时纳入相应节点；不得遗漏语言扩展实际 witness 或擅自降级质量门槛。

## 5. 执行与失败处理
- 每轮选依赖满足的 P0，再并行 P1；节点收据含 priorEvidenceRefs/applicabilityAndReuseDecision/necessaryDeltaAndReason/actualResult/experienceAndMethodRefs。更新正式 DAG、训练经验账本与方法论；不为计划写入 OBSERVED 实验。
- 小模型优先 V100 CPU，专业训练/推理/导出/测试 V100；GPU shared occupancy/lease，忙时做独立准备，aliyun-sg transport only。GitHub source/evidence，V100 durable weights/logs。无后台工作承诺。
- 任务完成、负实验结果、开发候选、独立合格、正式采用、后续业务消费分别记状态。负实验可作为研究收据，不自动满足资格。两分支通过 M05-B/L → M04-QB/QL → M06-B/L 各自形成资产、独立资格及授权结果；实际采用后各自采集新业务消费，累计 M07 才汇合；未合格或任务不适用而影响版本目标时提交 Owner 明确决策，不默认为通过。
- 正式训练只消费独立认可 train 数据；cal/dev 用于筛选；先冻结任务/评价标准，再冻结最终候选和实际部署表示进行独立 test 与业务 shadow；不读取 test expected 或失败后调同一 test。独立参考与最终资格作者区别于实施者，实际授权与后续消费分开。原生 guard 不因模型信心或 DM3 输出绕过。
- M04-C 条件项明确不适用或实际完成；DM3 在 M02/M04-X 合法按需使用，不需要为了测试而传外部数据。未调用 provider 只验证分流/不可用策略，不冒称外部模型资格。语言扩展的首个实际 witness 保留；后续语言按需求，任何必要目标延期须 Owner 裁决。M05-B/L 可按各自任务独立准备；若候选未达到开发条件则明确阻塞而不是假装导出质量合格。M04-X shadow 可用 scoped 候选，不能替代独立资格；M06-B/L 各自采用后才能采集该角色真实新任务，M07 汇总。
- Owner 审核批准后才将 R4 提升为唯一正式 DAG。当前只交付计划和两轮自审记录，不做训练/运行/正式独立质量审核。
