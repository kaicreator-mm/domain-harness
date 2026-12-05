# DomainHarness 0.11.10 — Task DAG R4（正式执行）
STATUS=ACTIVE_R4
BASE=ec80754f5797a48e163a5ab48b9b63f00b176ff7
PR=#1855 · #1847
R4 独立增量验收 #1847/7441866777 ACCEPT；按 Owner 当前继续推进指令激活已验收 exact candidate 23128a7699e2bf6ad377d8113323a7c94c507e31 / daaffef20722a1392d1f4a7528bf7370693f1cd9。保留 v3 历史与候选记录，不改变 .11/.12、参考与无发布原则。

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
- 出口：现有业务节点、确定性 comparator、任务/状态/知识/候选/工具绑定/结果/预算/ASK STOP；若现有案例不足选真实其他领域或标明模拟；不能以明确选择或算术充数；登记原 Catalog/Workshop 真实业务 witness 与现有十项 shadow 参考/96条独立测试的契约对应关系、适用证据与受影响后继；若换领域或改变原必须交付范围，明确 Owner 决策。按 scopeId 注册是否需要 mixed 输入、是否需要新增路由，初始未判定不得当作 NOT_APPLICABLE
- 复用：M01-B0,M01-B1; R11; B0/B5; existing Workflow/typed contracts
- 资源：CPU/PREP

### M01-L2
- 出口：固定内容正确性/可验证结果、动态节点及语言需求，明确规则可处理部分；候选按任务选择，数B主力、<10B研究；现有语义分类仅为控制；必须选至少一个常用真实动态任务，其中领域知识/流程及工具结果对实际内容或决策有必要贡献；固定 eligible tools、typed 参数与绑定、前置条件、native authority/预算/ASK、真实结果消费及验证目标。可与原动态内容 witness 合并；原 Catalog/Workshop 及十项 shadow/96条独立测试按契约核对适用性，变更原交付范围须 Owner 决策；按 scopeId 声明 mixed/route 需求
- 复用：M01-L2,M01-L; candidate matrix, S0, D0–D4
- 资源：CPU/PREP

### M02-B
- 出口：真实/模拟来源区分，决策前状态和后续工具结果分离；按家族/来源分割 train/cal/dev/test，含知识改变及多步轨迹；独立参考/效用/门槛预先固定；不得去掉旧文本后复制标签；保留原 seal；记录 witness→contract→reference crosswalk，仅对实际新语义独立封存受影响参考，旧文本标签不复制为结构化标签；按 scopeId 锁定评价适用范围
- 复用：M02-B,M02-L; compile-domain split/pin mechanisms, R3/R9 seal patterns
- 资源：CPU/PREP

### M02-L2
- 出口：独立内容/任务正确性、语言和领域来源、约束/拒答、实际可验证结果；训练/校准/开发/独立测试分割；教师仅候选，不把生成结果当真值；工具任务独立参考必须涵盖决策时可见状态、eligible tool、类型参数/绑定及允许多解、工具执行后实际结果/下一状态或生成内容的验证；结果不得泄漏到调用前输入，教师不作唯一 gold。登记旧 witness/reference 与后继参考的对应，不重做未受影响面板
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
- 出口：实际训练及 reload；同任务原始基模/直接微调/必要知识或流程训练对照；Few-B主力研究而非只测小头，资源不足记录并选择可行方案；先在开发集筛选，不读取独立测试；记录可复用训练计划；针对所选工具任务训练需要学习的知识/工具提议、typed 绑定或结果消费行为，复用既有 SDK/Ext/formal-tools 与适用 DM1 接口；保留实际调用前后分离，不新增执行框架或强制本可确定化的工具调用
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
- 出口：基模和适配候选实际生成/结构化输出；内容正确性、知识/流程理解、任务完成/验证、幻觉及拒答、成本；不将 R3 等分类正确数代替；固定 dev 选择可用候选或记录失败；至少一项真实常用工具任务实证：DM2 模型提议→原生 eligibility/typed binding/validation/budget guard→现有工具实际调用→实际结果被 DM2 消费用于可验证内容/下一决策；native/base/tuned 以同任务/可比资源对照，记录非法提议、ASK、工具成本和实际业务收益、零未授权效果。仅 JSON/工具名生成、模拟工具返回或 DM1 的工具调用不能代替 DM2 witness
- 复用：M04-L2,M04-L; S4; reusable calibration/assessment
- 资源：V100_CPU_GPU_GUARDED

### M03-LA
- 出口：复用 M03-L2 直接适配对照仅当同语料/任务/源版本/预算适用；否则最小必要匹配控制；实际原词表语言 CPT vs 条件词表扩展及任务适配，保持原语言/领域，测量新语言增长；不要求全候选；训练和开发评价同节点
- 复用：M03-LA,M04-L; A0–A6; R14 tokenizer; M03-L2 actual comparator
- 资源：V100_GPU_GUARDED

### M04-C
- 出口：仅实际需要时同信息 typed/serialized/mixed 对照；无需求给 scoped NOT_APPLICABLE 依据，不强制混合模型；单独语言/结构化能力不冒充混合资格；按 scopeId 产出适用性/必要性、选定 projection/schema/adapter digest、精确 candidate/model+tokenizer/encoder digest 与开发证据，或明确 scoped NOT_APPLICABLE；影响已选/已采用资产时回到受影响角色 M05→M04-Q→M06，重新固定候选并独立核定变化范围，不扩大其他角色的硬依赖。未决不得启用该 mixed scope
- 复用：M03-C,M04-C; B3/D2
- 资源：V100_CPU_GPU_GUARDED

### M04-X
- 出口：确定性优先/DM1结构化/DM2动态，合法必要时 DM3；记录外部调用率/成本、实际结果、外部失败时安全停止/降级（故障注入只证明路径）；教师/灰度可在数据准备期经允许使用，独立参考；不强制调用，不证明未实际调用的 provider 能力；按 scopeId、candidate identity、projection/schema/adapter、route manifest（含 eligible tools/guard/authority/fallback）及实际结果绑定 shadow 证据；仅开启已独立合格并授权路由；新增/改变跨角色路由、工具契约或 fallback 导致资格范围变化时按 affected-role M05/Q/M06 loop 核定后启用，原已合格且未变化 scope 继续运行
- 复用：M04-X; role architecture; .9 existing provider/Workflow
- 资源：V100_CPU

### M04-T
- 出口：从实际两类训练抽取通用/专业差异；复用配置、编译、训练、评价、资产接口；原两个真实业务模型 train/eval/deploy/consume 仍由最终链兑现；第三不同契约配置可执行且不改通用编译器（不强制第三 GPU 训练）；以独立任务参考测量复用，不把配置测试冒充业务采用；准备阶段以当前可执行模板和适用 adapter 做第三不同契约配置扩展（不改通用编译器）；旧 fixture 仅在契约不变且适用时复用，不能代替新方法验证；待各角色采用后以实际部署/反馈/rollback 收据在 M07 完成方法收束
- 复用：M04-T,M01t–M07t; DOMAIN_TRAINING_TEMPLATE; existing third-contract fixture
- 资源：CPU/PREP

### M05-B
- 出口：绑定精确 checkpoint/typed schema/encoder/calibration/lineage/limits；实际 CPU/目标平台导出重载/性能，必要 Q8/Q4 另资格；未达 dev 不选作部署候选，明确阻塞；逐 scope 执行 gatePolicy.scopeArtifactDependencies：冻结候选与 runtime representation、projection/schema/adapter、route manifest、contract/reference/threshold pins。必要 mixed scope 须有匹配 M04-C receipt，新增/变化且需跨角色路由证据的 scope 须有匹配 M04-X receipt；不适用需有依据，不得按未知/待定放行。Standalone 不依赖其他角色研究，仅冻结自身已验证范围
- 复用：M05; prior asset/reload/quant tooling; R14 export
- 资源：V100_CPU

### M05-L
- 出口：语言与领域证据联合选择目标候选（非强制采用词表改造）；精确 base/adapter/tokenizer/plan/receipt/quality，实际目标运行资源/重载/必要量化；DM1资产无需等此节点；可在 L 研究前准备非采用资产工具；逐 scope 执行 gatePolicy.scopeArtifactDependencies：冻结候选与 runtime representation、projection/schema/adapter、route manifest、contract/reference/threshold pins。必要 mixed scope 须有匹配 M04-C receipt，新增/变化且需跨角色路由证据的 scope 须有匹配 M04-X receipt；不适用需有依据，不得按未知/待定放行。Standalone 不依赖其他角色研究，仅冻结自身已验证范围
- 复用：M05; prior asset/reload/quant tooling; R14 source/decision export
- 资源：V100_CPU_GPU_GUARDED

### M04-QB
- 出口：冻结开发候选、运行表示及已封存任务门槛后，由独立参考/资格方执行新独立 test、真实业务 shadow、原生 guard 与该角色路由；未通过不得采用。模型-only/assisted 分开；拒答与效用/成本。量化另证；不读 test 调参。独立失败明确阻塞该角色。；独立裁决绑定 scopeId 与 M05 全部 exact identity、适用 C/X 收据及实际原生路由；任何不匹配、资格不覆盖的投影/适配器/运行形态/路由拒绝该范围，变化部分须按新候选重新独立核定（不调旧 test）
- 复用：M04a/b/t,M06b; verify-product-qualification; original seal boundaries
- 资源：V100_CPU_GPU_GUARDED

### M04-QL
- 出口：冻结开发候选、运行表示及已封存任务门槛后，由独立参考/资格方执行新独立 test、真实动态内容与残余意图 shadow、实际业务验证与该角色原生路由；保留新语言/旧语言证据要求，量化另证；未通过不得采用，不调同一 test。；独立裁决绑定 scopeId 与 M05 全部 exact identity、适用 C/X 收据及实际原生路由；任何不匹配、资格不覆盖的投影/适配器/运行形态/路由拒绝该范围，变化部分须按新候选重新独立核定（不调旧 test）；必须在正式独立工具任务 witness 中实际执行 DM2 模型提议→原生验证绑定→真实既有工具调用→DM2 消费实际结果→独立验证内容/决策；对照 native/base/tuned 的适用证据，记录非法提议/ASK/零未授权效果。仅 DM1 工具证据不能满足
- 复用：M04a/b/t,M06b; verify-product-qualification; original seal boundaries
- 资源：V100_CPU_GPU_GUARDED

### M06-B
- 出口：仅认证匹配实际独立资格、root compatibility、native authorization 之后采用；拒绝候选记录 NOT_QUALIFIED 并保持 known-good，不能释放实际采用依赖；不得以 DM2 质量阻断已合格 DM1 的 scoped 采用。；启用的 scopeId/asset/projection/route 必须与该范围独立资格严格相等且授权有效，拒绝扩权；若 C/X 之后发现需变更，不扩大旧采用范围，执行 affected-role loop；成功采用即时释放本角色实际 future-task 与 rollback 收据采集子步骤（无需等待 M07 或另一角色），失败不释放
- 复用：M06a/b/t; .9 candidate lifecycle
- 资源：V100_CPU

### M06-L
- 出口：同 DM1 资格/授权原则；按 DM2 实际模型、数据、领域/语言、运行形态和 root 绑定，保持 fallback；不因 DM1 未完成阻断已合格 DM2 的 scoped 采用。；启用的 scopeId/asset/projection/route 必须与该范围独立资格严格相等且授权有效，拒绝扩权；若 C/X 之后发现需变更，不扩大旧采用范围，执行 affected-role loop；成功采用即时释放本角色实际 future-task 与 rollback 收据采集子步骤（无需等待 M07 或另一角色），失败不释放
- 复用：M06a/b/t; .9 candidate lifecycle
- 资源：V100_CPU

### M07
- 出口：实际合格资产在两真实业务见证中的后续任务消费（各角色授权后可独立采集，累计验收时完整）；实际路由/反馈/rollback、跨契约模板与语言建设方法复用、受影响累计回归、exact Woodpecker CI、独立最终验收。角色独立失败/拒绝不能释放采用成功依赖；未完成明确阻塞，Owner 决定范围调整而非伪造完成；不发布；逐实际业务 witness 校验 contract/reference/candidate/representation/projection/route/qualification/adoption/consumed result 全链 crosswalk（原 Catalog/Workshop、十项 shadow/96条测试适用性或经 Owner 明确批准的后继范围）；核实 DM2 独立工具 witness 及实际合格消费；C/X 所需范围与实际采用资产和结果严格匹配，不能以两个不同资产的证据拼接，未覆盖的变化需重新核定。汇总本角色采用后即采集的 future-task、feedback/rollback 实际收据并更新可执行模板和经验/限制/下一次复用步骤，不能只引用采用前 M04-T。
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
- R4 已由 #7441866777 独立定向验收，Owner 当前指令继续推进，成为唯一正式 DAG；实际训练和采用仍须各节点合同。

## 6. 独立审核 R4-P1/P2 最小增量（#1847/7441528583）
独立裁决 REVISE_REQUIRED（P0=0/P1=2/P2=2）；本次仅整改四项，不新增任务节点或全局边，不将 builder 自检视为独立接受。
- P1-01: M01-L2/M02-L2/M03-L2/M04-L2/M04-QL/M07 明确实际 DM2 工具提议→原生验证与绑定→真实工具调用→DM2 消费真实结果→独立验证的同一常用任务 witness，native/base/tuned 对照，记录非法提议/ASK/成本/效用/零未授权效果。不得使用 DM1 或单纯生成 JSON 代替；无需新运行时或额外全矩阵。
- P1-02: scope 条件依赖由 JSON gatePolicy.scopeArtifactDependencies 正式定义（不是额外静态全局边）。M01 按 scopeId 声明 REQUIRED / NOT_APPLICABLE（证据）/ UNRESOLVED；未决阻塞受影响范围。必需 mixed 由 C 产生匹配 scope/candidate/projection/adapter 和实际 dev 收据，必需新增或变化路由由 X 产生匹配 scope/candidate/projection/route 的 shadow 收据；先满足受影响 M05，Q 核定确切身份与适用收据，M06 仅启用匹配独立资格和授权的范围。身份包括 scopeId、role、contract、candidate、runtime representation、projection/schema/adapter、route、reference seal、threshold policy 的 digest。无需求的 standalone 可独立走原链；其自身原生路由/guard 仍必验。后发现 mixed/route 或身份变化时冻结新/变更 scope，重新进入相应 M05→Q→M06，适用的开发证据及独立受影响参考先就绪，旧合格且不变 scope 不受影响；不调旧独立测试。M07 逐业务结果核对实际采用/资格/适用 C/X identity，不允许拼接不一致资产。C/X 并非全局阻塞。
- P2-01: 原 Catalog/Workshop、10 shadow refs、96 test rows、第三契约配置交付逐 witness crosswalk。原 seal 不动；语义变化仅独立封存受影响部分，原交付范围变化须 Owner 批准；旧配置 fixture 按适用性复用，当前模板需用合适 adapter 完成第三配置验证，不强制第三 GPU 训练。
- P2-02: M06-B/L 各自授权采用后立刻释放本角色 future-task/feedback/rollback receipt 子步骤；不等另一角色或累计 M07；M07 基于真实部署/消费/反馈更新实际可执行模板与方法经验，不以采用前 M04-T 替代。失败不释放采用成功条件。
本次 25 节点/36 静态边与原26/26映射不变。设计谓词合成反例及结构自检通过 18/18（非实际调度实现或模型资格），后继 #7441866777 四项关闭、28/28 独立检查通过；R4 已激活，非模型资格。

## 7. M01 首批执行结果
M01-R COMPLETE_SCOPED: exact source reuse/gap register and thin construction profile/node receipt templates. M01-B0 COMPLETE_SCOPED_SIMULATOR_CONTRACT: known Workshop scheduling is DM0; missing repair duration evidence policy is explicitly simulated research, not production evidence. M01-L2 COMPLETE_SCOPED_CONTRACT: Catalog grounded budget advisory uses actual quote/guard/result continuation, requires new actual DM2 witness. See `examples/evolution/decision-model/r4-m01-reuse-register.json` and `r4-m01-task-scopes.json`. Original 10/96 references retained; new tasks additive. Ready M02-B/M02-L2, M03-B0/M03-LP and bounded M02-LA. Formal training waits for independent references and actual baseline/feasibility; no qualification/release.

## 8. M03 first execution receipts
M03-B0 COMPLETE_SCOPED_TECHNICAL_BASELINE: actual V100 CPU native solve, structured masked scorer, 880 updates/reload, two real runs; guarded version corrects uncertainty eligibility and native bypass, 12/12 order/mask probes; deterministic empirical and 15-param linear tie on technical fixture. This is not independent utility evidence and does not authorize 100K–1M expansion; M02-B independently seals new task semantics and objective. M03-LP IN_PROGRESS: exact local 275M Olmicro causal generation, one 640-param norm update and strict reload (max error 0), GPU peak allocation 1141144064 bytes, new generation mechanism only; few-B candidate actual feasibility remains pending. See `examples/evolution/decision-model/r4-first-implementation-receipt.json`. No formal training or independent test. M02-B/M02-L2 independent data, M02-LA language data, M03-LP representative actual feasibility remain ready/in progress.

## 9. R4 M02 seal and development comparator
M02-B/M02-L2 SEALED_SCOPED, #1847/7442611448; oracle head e070670ffb19f4e25d17eeb7b49d1df002054c30, tree 7155bf885dffe571f208a31c6996f8166e6542ac. Exact manifest and train/policy pins in JSON. Original references untouched; do not consume independent-test inputs or expected outcomes. B: V100 CPU development-only replay, native solver + finite belief optimizer constructed from visible historical unique support and explicit failure sensitivity, selected on calibration. Validation 23/28 complete (reference achievable 23), 23/23 within tolerance, zero effects; read-first 15/28, empirical 17/28. 25 hypothetical solver computations separate from bounded business tool calls. Current simulator has no demonstrated learning advantage; defer size expansion, retain mandatory model-construction witness and identify real residual utility/resource benefit. No independent-test inference/qualification. M03-LP exact 2.7B acquisition started, load/gradient/reload remain unverified. M02-LA remains ready. No release.

## 10. Owner clarification: DM1 structured only; DM2 staged train preparation
DM1 accepts structured decision-time state, typed numeric/categorical/relational knowledge and eligible candidate/tool/binding descriptors only; natural-language parsing/generation, tokenizers, vocabulary/CPT and language adaptation/retention are outside DM1. Text labels/IDs are opaque binding identifiers, not linguistic features; use structured projection before DM1 when originating in language. DM2 owns application natural-language/language expansion; DM3 may assist subject to policy. Historical text-intent evidence retained in its original scope, not DM1 qualification; preserve original required witnesses and references, no silent reassignment or cancellation.
DM1 model construction still required for genuine residual structured tasks; do not import old language intent metrics as DM1 requirements. M02-LA/M03-LA are DM2 only. No DAG dependency, original witness, reference, or gate changes. M03-L2 staged train preparation: exact sealed 64 rows/32 families, 64 PROPOSE + 56 ADVISE rows; train-only, no future tool data in proposal, post-call facts recomputed from recorded actual results and checked against reference; 7 tests passed. Native guard owns bindings/amounts/authority; no model inference/training/live invocation. M03-LP download timed out; V100 tunnel unavailable; no claim of completed download or training.

## 11. Small structured model and measured compute benefit
M03-B1 actual scoped small training completed: 65 sealed residual rows (24 families contributing residual states), 28 numerical/typed relational features, 28-param linear and 961-param MLP, 6500 updates each, exact reload. Calibration selects linear before validation. Validation 23/28 complete, 23/23 within tolerance, 16/16 accepted actions and order parity, cost27/error9, zero effects; same aggregate as strongest DM0. Paired calibration replay 40 repeats/10 warmups, 26 scenarios per repetition, alternating order, fresh chooser, full episode result parity; median DM0 39.306 ms vs DM1 7.199 ms (5.46x), 102 hypothetical solver calls vs 0. Not production performance, no independent-test access or qualification. No size expansion now. M04-B1 remains in progress for scoped ablation/native distinction. M03-LP transport restored; original 2.7B download alive, partial 5263851520 bytes; duplicate retry rejected by lock; exact completion and feasibility pending. See r4-small-dm1 receipts.

## 12. M03-LP actual Few-B technical feasibility
Original download completed, six pinned files verified. V100 GPU job_01M93QKBYJ00W1551V53VP3EVV EXIT0. Exact Olmicro-2.7B revision 7a7826f1f95306b8e8f11da69a4ae6905dceab89, 2688613632 parameters; FP32 frozen body, final norm 1536 trainable parameters, one actual update; shifted causal loss 5.302413 to 5.293454, strict reload max error 0, generation parity true, peak allocated 10801166336 bytes; pure torch fallback. M03-LP scoped feasibility complete, M03-L2 ready for bounded actual domain adaptation. This is not full/LoRA memory feasibility or model quality; independent test untouched.

## 13. DM1 structured development ablation and DM2 actual domain adaptation
M04-B1 scoped: full 16/16 accepted, candidate-order and opaque ID parity 16/16; 28 native states. Without eligibility mask 13/16 legal/accepted (3 invalid proposals not executed). Removing history-feature or relation-feature blocks gives same 23/28 outcomes, all 23 within tolerance, cost27/error9 with native guard intact. No evidence for added model complexity; 15 changed read-return pairs change forecast or status. M03-L2 scoped: frozen FP32 body/head plus rank16 final-hidden residual adapter, 49152 trainable params; 22-row control then all 120 sealed stages, 894 updates, base/tuned train target loss 1.698073/0.174492, token accuracy 72.15/95.55%, exact reload, peak allocated10894284288 bytes, 85.59s. Not full backbone LoRA, no business quality inference from train fit. M04-L2 real native tool dev screen started; complete semantic/reference and baseline comparison remains. No independent test/adoption/release.

## 14. DM1 actual SDK workflow integration
M03-B2 scoped actual StandardWorkflowSession run completed on V100 CPU, Node22.12.0: 28/28 validation scenario parity with prior developer replay, 23 COMPLETE, 5 ASK, 37 model calls, 37 native evidence calls, 23 native solver calls, 0 effects. Injected invalid model proposal REJECT before any native evidence/solver call. Runtime imports no train/test labels; pinned 28-param artifact, extracted unchanged typed features, existing native solver and SDK. Measurement source remains simulated. M04-B2 continues scoped candidate/development consolidation; no independent qualification.

## 15. DM2 actual development negative result and targeted rework
Full developer real-tool screen receipt recovered from V100 after gateway job lookup not_found; GPU returned idle. Raw receipt and corrected diagnostic pinned. Base/tuned: JSON 6/16 vs16/16, valid correct call set0/16 vs8/16, focus0/16 vs4/16, actual native calls0 vs18, post JSON0 vs8, required ASK0/2 both, necessary gate0/16 both. Tuned all16 proposals focus feasibility; missing calls, unnecessary read-only calls on ASK cases and unsupported amounts observed. Native binding guard does not prove semantic correctness; generated text not adopted. Corrected scorer requires valid expected action and host status before awarding call/fact match, avoiding empty-set false credit. M04-L2 stays in progress for targeted semantic/native-boundary correction, not qualification. Preserve original scope/reference and heldout separation.
