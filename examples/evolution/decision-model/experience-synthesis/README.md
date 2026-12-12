# Domain-Harness 0.11.10：R4–R5.5 跨版本经验与方法论

事实基线：`07e3e75a82e8190801afb3181b7390a8b036f4be`（tree `9f5083997a9c357e73b2f8cc586fe356c1a2368e`）。本资产记录研究方法、执行经验与失败，不改变现行 R5.5 产品/L2/Task DAG、资格、预算或授权。

## 使用入口与完整性边界

- [source-index.json](source-index.json)：7 个版本、73 份文档、713 个小节、659 个 DAG 字段记录、582 个证据资产。逐项精确索引，不代表逐项独立复核或均已完成。原始文档及收据仍是事实来源。
- [methodology-catalog.json](methodology-catalog.json)：30 条综合经验，57 处证据绑定。覆盖各版本关键步骤及已知正/负/阻塞路径；不是每个索引项都已经独立提炼成一张经验卡。
- [query.py](query.py)：按关键词/版本查询、按 JSON pointer 读取历史步骤原值、生成仅供参考的下一步；[validation.json](validation.json) 仅记录哈希、结构及来源一致性。
- 继续沿用 [R5.4 Experience contract](../model-processing/experience-contract.mjs)、[原注册表](../model-processing/experience-registry.json)、[E68 扩展](../model-processing/experience-registry-e68.json)。本综合目录不是第二份活动注册表。需把具体可执行模型配方登记到原合同并通过范围、依赖与许可核对，才可被执行器消费。
- 已有更早的 R1–R15 模型实验及历史文档通过继承索引查阅；无法取得的聊天记录、外部日志或未入库材料并未声称全面恢复。正式 Test/heldout 不在本次研究范围。

## 推荐复用流程（非新增门槛、非自动调度）

1. 读取任务 scope、实际业务目标、权威状态和可见信息；先查历史经验和资产、运行强 D0，只有真实残余才使用 DM1/DM2。
2. 根据失败所在层（数据/契约/语义/表示/适配/运行时/工具/反馈）选择最小实验，明确可证伪假设、对照、预算及停止条件。
3. 先冻结训练来源与评价合同，明确作者、执行、参考、评分权限；记录精确/掩码/typed/家族与机制谱系。已评分评价不得回流训练或用于阈值选择。
4. 先做模型/量化/tokenizer/运行时/设备指纹、接口、原生非零扰动和重载验证，再进行有限参数实验或非参数替代。现有合适配方优先复用。
5. 按原生、语义、完整业务、独立资格四条证据层级分别裁决；报每类召回、混淆、完整组、跨机制、真实成本、拒答、保留和资源，不用总体命中率或技术 PASS 替代业务。
6. 记录正向、负向、局部、阻塞、恢复和不适用；定位根因未证实时注明假设，不做全模型否定。任何身份、范围、后端或合同变化均按现有 R5.4 依赖合同定向重验。
7. 仅经现有独立资格与采纳程序才可注册、消费、回退或发布；研究证据只指导下一次方案选择。实际业务结果经绑定后进入反馈闭环，未观察不推断。

## 按版本与步骤整理的经验卡

### R4-01｜R4｜设计审核与历史继承

- **触发条件：** 新 DAG 可能让模型实验成为交付主体或取消既有资格
- **实际证据：** R4 自我对抗发现 A1/A3/A5/A7 P0；先登记复用、真实残余、独立参考与实际后续消费；R4 历史25节点36边及原门槛继承。
- **经验／方法：** 设计审查、执行、独立资格和发布分离；逐任务记录方法而非结束后补写。
- **适用条件：** 架构和 Task DAG 调整
- **反例／限制：** 同一会话对抗审核不是独立人员验收；旧技术 fixture 不是独立资格
- **复用行动：** 保留 prior mapping、原证据及受影响门，禁止为了满足参数目标训练
- **精确证据：** [`/r4Inheritance/head`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r4Inheritance/originalGates`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`DomainHarness_v0.11.10_TASK_DAG_R4_REVIEW_RECORD.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG_R4_REVIEW_RECORD.md)；[`R4_B0_TECHNICAL_BASELINE.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R4_B0_TECHNICAL_BASELINE.md)

### R5-01｜R5｜角色与目标

- **触发条件：** 模型需求尚未证明
- **实际证据：** R5 把 DM0 确定性能力、DM1 结构化剩余判断、DM2 领域语义和 DM3 辅助分开；DM1 不做语言适配。
- **经验／方法：** 先证明残余决策，按角色分派，而非按模型大小分派。
- **适用条件：** 领域能力缺口明确
- **反例／限制：** 不能以合成模型能力替代原生授权或把语言职责塞进 DM1
- **复用行动：** 登记 scope、原生强基线、成本/覆盖及拒答边界
- **精确证据：** [`/rolePolicy/DM1`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/rolePolicy/DM2`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/rolePolicy/deterministic`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R5-02｜R5｜结构化模型组合

- **触发条件：** 存在多个可行机制
- **实际证据：** BR05 历史组合保留线性/统计/学习路线，原 Workshop 单独；不强制选胜者。
- **经验／方法：** 形成适用边界组合，不做全局冠军排序。
- **适用条件：** 同任务、同可见信息、同成本口径
- **反例／限制：** 不同 scope 或任务复杂度不能横向排名
- **复用行动：** 先用最强原生/统计路线，有限预算比较学习路线
- **精确证据：** [`R5_DM1_TRAIN_DEPLOY_TEMPLATE.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R5_DM1_TRAIN_DEPLOY_TEMPLATE.md)

### R51-01｜R5.1｜复用与范围

- **触发条件：** 历史模型/评价可能复用
- **实际证据：** 原 scope、配方、运行时、消费和指标身份均需保持；新研究不能继承旧产品 Q。
- **经验／方法：** 按组件与证据身份复用；变更只重验受影响部分。
- **适用条件：** 精确依赖匹配且范围兼容
- **反例／限制：** 不可将重放语义等同原始收据字节或产品认证
- **复用行动：** 先查既有模型和执行证据，再决定是否重训
- **精确证据：** [`/r5_1DM1/scopePolicy`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`R5_1_DM1_REUSE_AND_TRANSFER_METHOD.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R5_1_DM1_REUSE_AND_TRANSFER_METHOD.md)

### R51-02｜R5.1｜参考数据覆盖

- **触发条件：** 满足数量却缺乏区分力
- **实际证据：** P02 最初正购买最优仅2/80、6/80、1/80，重构后32/80、16/80、40/80；P06 参考可能返回不等于模型实际到达。
- **经验／方法：** 先验证任务机制覆盖和可判别性，再封存参考；固定样本数不是充分条件。
- **适用条件：** 受控决策/模拟参考设计
- **反例／限制：** 不可把定向分布当真实频率，把可能结果当观测反馈
- **复用行动：** 覆盖正例、零行动、拒答、预算对照及真实到达路径
- **精确证据：** [`R5_1_DM1_REUSE_AND_TRANSFER_METHOD.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R5_1_DM1_REUSE_AND_TRANSFER_METHOD.md)

### R51-03｜R5.1｜模型家族与资源

- **触发条件：** 结构化输入机制不同
- **实际证据：** R5.1 登记多种模型家族，方法文档记录32资产、96候选和144控制独立面板；资源分别测量。
- **经验／方法：** 以结构类型和决策机制选候选，保留强控制；模型体积、加载、暖推理、全 Workflow 分开计量。
- **适用条件：** 结构化模型的同形状可比任务
- **反例／限制：** 不可用稀疏图推断任意图；不能把共享进程 RSS 当模型占用
- **复用行动：** 先固定候选/控制、输入形状和目标预算再执行
- **精确证据：** [`/r5_1DM1/familyPlan`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`R5_1_DM1_REUSE_AND_TRANSFER_METHOD.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R5_1_DM1_REUSE_AND_TRANSFER_METHOD.md)

### R52-01｜R5.2｜证据兼容与独立性

- **触发条件：** 旧原始收据无法取得
- **实际证据：** 4700历史轨迹、8620语义步重现；原始收据字节未核对。Owner 仅接受研究基线兼容。
- **经验／方法：** 分别记载原始证据、重放语义、当前授权；禁止静默替代。
- **适用条件：** 已有历史执行与精确候选
- **反例／限制：** 重放不能冒充原始收据或扩大正式资格
- **复用行动：** 记录缺口并采用已授权的限定研究兼容或新参考
- **精确证据：** [`/r5_2Execution/p02p06ResearchSuccessor`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R52-02｜R5.2｜共享生成与迁移

- **触发条件：** 同一训练核心能运行但收益未知
- **实际证据：** 两域迁移1040 SDK调用、6个队列对照均无正效用；旧资产和消费保持一致。
- **经验／方法：** 共享核心技术通过不代表新领域效用；先验证新任务机制。
- **适用条件：** 复用训练/运行核心与独立领域适配
- **反例／限制：** 不得从可执行或局部预测推断业务收益
- **复用行动：** 保留原路线和新领域强控制，按实际成本裁决
- **精确证据：** [`/r5_2Execution/scopedDomainTransfer`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R52-03｜R5.2｜工具消费与语义权威

- **触发条件：** JSON正确但语义或工具使用失败
- **实际证据：** 紧凑 PROPOSE/ADVISE 技术训练出口120条，88原生工具收据；教师强制回放不证明自主提议能力。
- **经验／方法：** 把权限、计算、工具绑定留给宿主；提议与真实结果后的解释分阶段评价。
- **适用条件：** 领域动态内容、工具辅助任务
- **反例／限制：** 模型不得自报权威金额、授权或副作用
- **复用行动：** 以实际调用、绑定结果、解释一致性和拒答分别评分
- **精确证据：** [`R5_2_DM2_REUSE_AND_ADAPTATION_METHOD.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R5_2_DM2_REUSE_AND_ADAPTATION_METHOD.md)

### R52-04｜R5.2｜反馈驱动进化

- **触发条件：** 已收集模型实际执行反馈，拟增加更新
- **实际证据：** P07实际收集240，47有观察、193排除、25贡献家族；更新后480次评价，shiftPositiveUtility=false，原规律保持未建立。
- **经验／方法：** 区分观察、未观察和反事实；反馈选择偏差先处理，比较冻结基线与等预算旧数据回放；保留真正负收益。
- **适用条件：** 可追溯授权行为和真实反馈
- **反例／限制：** 未观察不得补造标签；代理 retention 不能替代原规律保留，不允许自主在线更新
- **复用行动：** 反馈先经合法绑定与谱系审计，冻结新评价并按业务效用裁决
- **精确证据：** [`/r5_2Execution/p07ScopedFeedback`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R53-01｜R5.3｜领域优先选型

- **触发条件：** 候选模型数量增长
- **实际证据：** 三模型研究组合为 MiniCPM5-2B、Gemma 4 12B、MiniCPM5-15B-A2.5B；目标不是通用最强模型。
- **经验／方法：** 以领域机制、资源约束和可复用证据决定候选；避免模型×领域×方法笛卡尔穷举。
- **适用条件：** 明确的研究 scope 和资源预算
- **反例／限制：** 元数据准入不等于下载、原生执行、业务资格
- **复用行动：** 先最小适合候选、再有依据扩展容量/架构
- **精确证据：** [`/r5_3DomainFirst/objective`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_3DomainFirst/scopeFamilyRule`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_3DomainFirst/threeModelPortfolio`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R53-02｜R5.3｜量化与原生等价

- **触发条件：** 离线梯度正确但原生扰动不一致
- **实际证据：** M174 未模拟激活量化的绝对和非零扰动验证失败；M175 针对小输出位置复现特定量化路径后通过。
- **经验／方法：** 量化内核与 batch/输出位置决定计算合同；有限差分正确不代表原生参数更新正确。
- **适用条件：** 精确架构、内核和运行时指纹
- **反例／限制：** 不得外推到其他 GPU、量化格式、MMQ 或批形状
- **复用行动：** 执行 scale=0、非零扰动、实际重载与资源验证
- **精确证据：** [`MODEL_PROCESSING_EXPERIENCE.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/MODEL_PROCESSING_EXPERIENCE.md)

### R54-01｜R5.4｜技术准入与调度

- **触发条件：** 领域数据阻塞而模型技术可验证
- **实际证据：** R5.4 分离技术准入和领域实验许可；保留 E67 阻塞与原产品门槛。
- **经验／方法：** 让互不依赖的技术任务并行，真实业务/训练仍需各自前驱与预算。
- **适用条件：** 精确模型身份、原生资源和当前许可
- **反例／限制：** 技术 fixture 不可提升为业务证据
- **复用行动：** 查已登记模型、原生 recipe、预算与失败停止条件
- **精确证据：** [`/r5_4DM2/policyDelta`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`R54_DM2_FIRST_JOINT_EVOLUTION_PRIORITY.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/R54_DM2_FIRST_JOINT_EVOLUTION_PRIORITY.md)

### R54-02｜R5.4｜经验合同

- **触发条件：** 重复下载、编译或验证
- **实际证据：** R5.4 已建立19字段模型处理合同和 E68 扩展；已有加载器、消费者、迁移规则。
- **经验／方法：** 复用现有 Experience registry/contract；精确依赖变更只触发受影响回归。
- **适用条件：** 已有配方与已核验精确证据
- **反例／限制：** 不能用 fixture、未知依赖或失效证据自动放行
- **复用行动：** 记录问题、假设、方案、实际结果、失败恢复、适用范围、失效规则
- **精确证据：** [`/r5_4DM2/experience`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`experience-registry.json`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/model-processing/experience-registry.json)；[`experience-registry-e68.json`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/model-processing/experience-registry-e68.json)

### R55-01｜R5.5｜模拟域研究

- **触发条件：** 真实业务来源 E67 阻塞
- **实际证据：** Owner 冻结12域、60000样本目标；模拟研究允许，但实际执行、原资格与发布边界不变。
- **经验／方法：** 模拟数据验证方法与受限领域机制；保留真实数据合同，不静默豁免。
- **适用条件：** SYNTHETIC_DOMAIN_RESEARCH
- **反例／限制：** 生成数不能冒充封存/实际执行；不声称真实客户收益
- **复用行动：** 明确 Train/Cal/Dev/Test、场景族及单域准入
- **精确证据：** [`/r5_5DM2/policy`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`DomainHarness_v0.11.10_R5_5_DM2_FREEZE.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_R5_5_DM2_FREEZE.md)

### R55-02｜R5.5｜外部生成与原生验证

- **触发条件：** Gemini 数据不完整或来源阻塞
- **实际证据：** B001–B006 分批接收、修复、谱系筛查及原生回放；B006实际2400/2400，累计生成37800，仍非语义封存。
- **经验／方法：** 来源不可访问先提供 source-only 包；数据作者与原生验证分工；保留批次不可变身份与拒绝原因。
- **适用条件：** 外部生成的合成候选
- **反例／限制：** 原生数值相符不等于语义标签正确；不可自动准入
- **复用行动：** 按不可变文件ID/hash接收、校验/隔离、回放，独立核定语义
- **精确证据：** [`/r5_5DM2/executionEvidence/geminiB001/b006NativeCompletion`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/geminiB001/b002B003NativeCompletion`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`EXPERIENCE.md`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/r55-domain-pipeline/EXPERIENCE.md)

### R55-03｜R5.5｜领域多机制与原生控制

- **触发条件：** 确定性基线可能足够
- **实际证据：** 12域各有不同 typed workflow 和原生控制；Catalog pilot64 CPM2 接口负结果，不建立业务见证。
- **经验／方法：** 同信息强 D0、基模和有限替代；先解决具体接口与语义缺陷。
- **适用条件：** 当前 scope、同一输入合同和预算
- **反例／限制：** 不得以 native facts、金标焦点或 grammar 成功冒充语义成功
- **复用行动：** 阶段化编译、拒绝/失败计数、真实工具与结果绑定
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/pilot64CPM2Actual`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/portfolioE2E`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-04｜R5.5｜候选对照与失败保留

- **触发条件：** 工程选择结果看似有优势
- **实际证据：** 三模型工程选择及端到端对照均未取得正式资格；Gemma 独立接受的是负证据，未证实因果参数缺口。
- **经验／方法：** 评价分离选项能力、接口、完整业务、参考和资格；不因单项胜率推断应该微调。
- **适用条件：** 同一 scope、评价信息与任务机制
- **反例／限制：** ACCEPT_SCOPED 负证据不等于模型通过
- **复用行动：** 保留全部基线与负结果，只有明确可训练缺口才进入适配
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/portfolioSelection`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/gemmaPilot64IndependentSemanticReview`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-05｜R5.5｜语义监督与谱系

- **触发条件：** 标签/模板跨批次污染
- **实际证据：** 独立 source-only 极性标注仅限来源核定；角色冲突、可见标签及近重复需要隔离；Residual-01 重建参考仍限定诊断。
- **经验／方法：** 先验证语义、完整家族与声明身份；来源作者、评价参考、执行及打分权限分别记录。
- **适用条件：** 多批次多语言语义候选
- **反例／限制：** exact hash 不证明语义正确；不能凭不完整标签启动正式 fit
- **复用行动：** 检查精确/掩码/结构化和机制谱系，保留 quarantine
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/polaritySourceIndependentAnnotation`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01IndependentConsumption`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/trainRoleConflictQuarantine`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-06｜R5.5｜ADAPT04 内部适配

- **触发条件：** 训练损失改善但新评价退化
- **实际证据：** Gemma FFN rank4技术更新及原生重载通过，48个新表达的实测支持位与完整组未获益，Adapter 不合格。
- **经验／方法：** 技术适配可行与语义迁移分离。
- **适用条件：** 同基模、同冻结配对评价
- **反例／限制：** 不因此否定所有 Gemma/LoRA；不在评分面板上重训
- **复用行动：** 检查监督分布与目标，再为新假设冻结新评价
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt04ActualFitAndNativeReload`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt04MatchedFreshEvaluation`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-07｜R5.5｜ADAPT05 原子目标

- **触发条件：** 联合生成难以归因
- **实际证据：** 四标签原生 token/EOG 校验、原生捕获和输出头配对技术更新通过；原子目标帮助分辨每证据错误。
- **经验／方法：** 在因果正确的粒度上监督并验证原生 token 契约、有限差分、scale0与非零重载。
- **适用条件：** 模型原子证据判断
- **反例／限制：** 技术通过不等于完整声明/业务通过
- **复用行动：** 先做独立接口/捕获回归，再比较原子与联合输出
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt05AtomicObjectiveEntry`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt05ActualMatchedAtomicFit`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-08｜R5.5｜ADAPT05 盲态与坍缩

- **触发条件：** 参考盲态 HOLD 或高总体命中
- **实际证据：** 经 Owner 授权非严格盲研究，1850位中 I=1712；普通 Adapter 1718/1850，反对/不确定0；加权没有实质净收益。
- **经验／方法：** 盲态降级需明确授权；报告多数类、分层召回及完整组，不以总体命中晋级。
- **适用条件：** 限定研究诊断
- **反例／限制：** 评分后面板不再是 prospective；不能声称严格独立或正式 test
- **复用行动：** 修订新的监督，保留失败；停止盲目 rank/步数扩张
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt05NonStrictBlindResearchEvaluationActivation`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt05NonStrictBlindResearchEvaluationActual`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-09｜R5.5｜ADAPT06 输入合同

- **触发条件：** 训练和评价请求声明结构不同
- **实际证据：** 240历史训练使用 id/kind/meaning、1850评价使用 claimKey/claim；128配对坐标在512次实际判断中显示格式敏感；统一 compiler 6/6 测试。
- **经验／方法：** 训练/评价/消费由同一语义合同编译，身份和语义漂移 fail-closed。
- **适用条件：** 已登记声明与同一业务含义
- **反例／限制：** 格式差异不能认定历史失败唯一根因；不重算旧成绩
- **复用行动：** 先修合同、做单变量配对、再冻结新数据
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt06SemanticContrastAndCanonicalClaimContract`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-10｜R5.5｜ADAPT06 四类风险目标

- **触发条件：** 缺失 U、类别偏斜及误判成本
- **实际证据：** 新96样本四类均衡，普通和成本目标各12次更新；新128评价66/66/70，实际合成代价0.6875/0.8125/0.7578，全部完整组0/16。
- **经验／方法：** 训练收益必须在新评价上检查跨声明和误判代价；合成矩阵仅作研究假设。
- **适用条件：** 可训练的四类机制
- **反例／限制：** 不能将训练损失下降、同类改善或假设成本称为业务收益
- **复用行动：** 分组、跨机制评价，保留两个负结果
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt06ActualBalancedRiskObjectiveFit`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt06ProspectiveCanonicalSemanticTransfer`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-11｜R5.5｜ADAPT07 内部表示

- **触发条件：** 输出头多次适配收益低
- **实际证据：** 96训练坐标七层捕获；Block29 group-out80/96、claim-out76/96，原生45/96。首次 token 轴断言停止，修正后最终捕获逐字节一致。
- **经验／方法：** 先用训练池分组探针诊断表示；检查 native graph token 轴，优先更轻适配。
- **适用条件：** 精确模型层与捕获合同
- **反例／限制：** 探针可分性不等于因果理解或独立泛化；不得用评分面板选择层
- **复用行动：** 冻结候选特征与头，在全新反例检验
- **精确证据：** [`probe-result.json`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/r55-domain-pipeline/adapt07-layer-actual/probe-result.json)；[`receipt.json`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/examples/evolution/decision-model/r55-domain-pipeline/adapt07-layer-actual/success/receipt.json)

### R55-12｜R5.5｜ADAPT07 轻量头与反词汇捷径

- **触发条件：** 分组探针有较高准确率
- **实际证据：** 两个10,240参数类中心头用96训练特征冻结；新64反例词袋19、原生26、Block29 31、最终24；Block29同时正确9/16极性配对，I→O13/16，U→O8/16。
- **经验／方法：** 通过同词汇、互换权威关系的反例检验语义迁移；分解相关性、时效、极性、确定性作为下一假设。
- **适用条件：** 当前 Catalog 研究 scope
- **反例／限制：** 不能以配对能力或中层可分性提升为四类完整能力；分解方案尚未实施
- **复用行动：** 保留冻结头，新的训练监督和 prospective 面板；不继续调已评分反例
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07LightweightReadoutAndContextControlEntry`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07ActualContextHeadComparison`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-13｜R5.5｜后端适用边界

- **触发条件：** GPU 占用或换后端
- **实际证据：** CPU8历史坐标：Block29 8/8一致，final6/8，原生5/8；即使特征 cosine 高也不能保证分类一致。
- **经验／方法：** 后端是模型身份的一部分；CPU 可以推进技术诊断，不自动替代 GPU 评价。
- **适用条件：** 相同权重但执行后端改变
- **反例／限制：** 不能抢占实际GPU任务；小样本不代表广泛后端等价
- **复用行动：** 固定输入、模型、头和阈值做后端配对；分后端维护证据
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07CpuBackendParityPilot`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-14｜R5.5｜静态前缀裁剪

- **触发条件：** 任务只使用早期表示
- **实际证据：** 42→30层保留273/381张量逐字节一致，8历史CPU样本 Block29 exact；1.561→1.216GB。
- **经验／方法：** 先验证消费的表示边界，能复用精确前缀就不重训。
- **适用条件：** 同一 GGUF 结构与静态特征头
- **反例／限制：** 不是自适应退出，不能泛化到 GPU 或尚未通过的业务任务
- **复用行动：** 验证逐张量哈希、模型加载、同后端特征及性能
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07Prefix30CpuTechnicalPilot`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-15｜R5.5｜分类专用计算图

- **触发条件：** 不需要词表生成
- **实际证据：** LAST池化跳过词表投影，8条特征 exact、词表节点0、logits buffer null；单次CPU耗时31.82→24.39→19.89s。
- **经验／方法：** 优先复用原生已有能力，减少不消费的计算；性能与质量分别验证。
- **适用条件：** 同后端、静态前缀、分类任务
- **反例／限制：** 原词表权重仍存储加载；非同时重复基准，不声称GPU收益或业务准入
- **复用行动：** 实际图节点、缓冲区、完整端到端对照；语义先于性能
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07PrefixPoolCpuTechnicalPilot`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

### R55-16｜R5.5｜失败恢复与可复现

- **触发条件：** SSH/资源/解析/归档错误
- **实际证据：** ADAPT05 transport/lock、ADAPT07 axis stop、池化评分 regex 与 tee 掩盖退出、Git 忽略日志均有记录。
- **经验／方法：** 区分未启动、执行失败、评分失败和归档失败；只重做失败阶段，保留负面记录。
- **适用条件：** 实际实验多阶段执行
- **反例／限制：** 不得把 job 成功或代码编译当语义通过；不可绕过资源/授权
- **复用行动：** fail-closed、pipefail、逐阶段证据、原始日志Drive回读和Git哈希
- **精确证据：** [`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt05NonStrictBlindResearchEvaluationActivation`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07PrefixPoolCpuTechnicalPilot`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)；[`/r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07ActualContextHeadComparison`](https://github.com/kaicreator-mm/domain-harness/blob/07e3e75a82e8190801afb3181b7390a8b036f4be/docs/product/DomainHarness_v0.11.10_TASK_DAG.json)

## 后续经验化要求

每个新研究步骤结束时，先写事实收据与证据哈希，再更新适用边界和失效条件，并将可执行配方接入原 Experience 合同。跨版本索引通过精确提交重建，不覆盖旧快照。

当前最优先的新研究假设：分解 relevance、authority、polarity、uncertainty 的语义能力，使用新训练监督和新前瞻组验证。此前 ADAPT04–07 失败的模型和分类头继续保持 NOT_QUALIFIED；CPU prefix/pooling 技术收益不可替代语义质量。R5.6 尚未冻结或激活。

### 查询示例

```bash
python3 query.py search 输入合同 --version R5.5
python3 query.py recommend R55-09
python3 query.py step /r5_5DM2/executionEvidence/domains/catalog/residual01Adapt07ActualContextHeadComparison
python3 query.py verify
```

## 增量经验：ADAPT08

[ADAPT08 增量经验目录](deltas/adapt08.json) 新增 R55-17（分解提示词及错误传播诊断）与 R55-18（条件监督、共享表示及宏召回边界）。保留30条历史基线及57处原始绑定，增加2条、4处精确来源绑定；共32条、61处。原始索引快照未覆盖，查询工具在读取增量时逐条回读原始版本并验证哈希。该增量不授权执行或提升模型资格。

`python3 query.py search 条件监督 --version R5.5`；`python3 query.py recommend R55-18`。

### ADAPT08 角色交换增量

[R55-19](deltas/adapt08-role.json)：同证据交换声明的相关性控制、配对与绝对分类的区别，以及增加数据未带来额外收益的限定证据。累计33条经验、63处证据绑定；保持原始索引及先前增量不变。查询：`python3 query.py recommend R55-19`。

### ADAPT08 多匹配与未决目标前瞻增量

[R55-20](deltas/adapt08-frozen.json)：冻结分类头后实际验证多匹配、无匹配及目标未明确的机制，记录排序与绝对决策的区别、条件头迁移失败及三态相关性研究方向。累计34条经验、66处精确证据绑定；历史快照与先前增量保持不变。查询：`python3 query.py recommend R55-20`。

### ADAPT09 本地监督训练交接增量

[R55-21](deltas/adapt09-handoff.json)：合成可信事实的确定性分流、低成本本地训练执行与独立验收分工；累计35条经验、69处精确证据绑定。任务包已准备，模型训练尚未执行。

### ADAPT09 CPU 前缀诊断与收据恢复

[R55-22](deltas/adapt09-cpu.json)：固定小规模三态训练池、CPU/GPU及前缀/完整模型证据隔离、双视图成本、评分收据最小修复与回放。累计36条经验、72处精确绑定；完整GPU任务仍未执行。

### ADAPT09 词汇捷径对照

[R55-23](deltas/adapt09-lexical.json)：同折词汇基线、单匹配配对上限及训练池模板捷径，累计37条经验、75处证据绑定。GPU任务保持原协议待执行。

### ADAPT09 声明证据交互对照

[R55-24](deltas/adapt09-interaction.json)：固定核岭与显式角色交互基线、训练池模板边界及强非LLM对照。累计38条经验、78处精确绑定。

### ADAPT09 冻结轻量模型前瞻边界

[R55-25](deltas/adapt09-interaction-prospective.json)：别名、指代、命题及上下文输入合同，保留冻结轻量模型负结果。累计39条经验、81处精确绑定。

### ADAPT09 显式上下文绑定技术增量

[R55-26](deltas/adapt09-context.json)：限定映射语法、可信事实边界、谱系失败停止；13项技术fixture通过，前瞻评价未完成。累计40条经验、84处精确绑定。

### ADAPT09 置信度与拒答风险覆盖

[R55-27](deltas/adapt09-selective.json)：冻结分组训练池、分数差与风险覆盖、拒答和语义未决分离。累计41条经验、87处绑定；未选择部署阈值。

### ADAPT09 高置信迁移失败

[R55-28](deltas/adapt09-selective-transfer.json)：冻结分数重放、分布变化下高置信误判及适用性门控先于置信度门控。累计42条经验、90处绑定；未选择阈值。

### ADAPT09 系统依赖漂移

[R55-29](deltas/adapt09-linkage.json)：系统库漂移失败停止、只读依赖核对及显式重新准入。累计43条经验、93处绑定；原GPU训练未执行。

### ADAPT09 运行时历史见证

[R55-30](deltas/adapt09-linkage-witness.json)：192个历史输入逐字节重放成功，限定运行时依赖漂移证据；累计44条经验、96处绑定，原ADAPT09训练未执行。

### ADAPT09 完整模型三态监督

[R55-31](deltas/adapt09-tristate-full.json)：216次完整GPU捕获、6头训练、轻量基线对照与视图成本。累计45条经验、99处精确绑定，未建立独立资格。

### ADAPT09 显式上下文迁移

[R55-32](deltas/adapt09-context-transfer.json)：固定轻量模型的上下文规范化收益及错误命题边界，累计46条经验、102处精确绑定。完整GPU前瞻对照待执行。

### ADAPT09 冻结完整模型前瞻迁移

[R55-33](deltas/adapt09-transfer-full.json)：同坐标轻量/完整模型边界、绑定与命题互补假设、评分序列化恢复。累计47条经验、105处绑定，未建立独立资格。

### ADAPT10 命题与绑定条件监督

[R55-34](deltas/adapt10-factor.json)：新训练池实际216次捕获、6头冻结、类别不均衡下条件组合负结果。累计48条经验、108处精确绑定，未建立独立资格。

### ADAPT10 类别均衡与跨家族命题失效

[R55-35](deltas/adapt10-balanced.json)：12头固定均衡监督、上下文轻量对照与命题跨家族失效，累计49条经验、111处绑定。停止同池调参，独立校准待建设。

### ADAPT10 独立源标注隔离与无标签Cal捕获

[R55-36](deltas/adapt10-independent-cal.json)：两个隔离源包、Cal真实216捕获、独立标签及校准未完成。累计50条经验、114处绑定。

## R5.6 累计模型建设增量

- [DM2 Model Engineering Methodology](R5_6_MODEL_ENGINEERING.md)：从任务语义机制选择训练、适配、压缩及评价方法，区分研究模拟通过与生产采纳。
- [R5.6 方法卡增量](deltas/r56-model-engineering.json)：通过现有 query.py 按 R5.6 /关键词检索。保留成功、失败、技术重放、资源边界及停止条件。
- [R5.6 来源索引](r56-evidence/source-index.json)：截至 590dd11 的实际仓库来源、45条选定历史 Issue 收据快照；保留原始快照并指向精确Git证据。不覆盖全部聊天或远端未入库张量。
- 本段增量遵循 R5.6 Owner 新目标：限定模拟实测过门可计对应研究任务，不新增真实业务或独立人员前置要求；历史章节的旧版本资格说明仍是历史记录。新目录不改变原注册表、DAG、生产授权。
