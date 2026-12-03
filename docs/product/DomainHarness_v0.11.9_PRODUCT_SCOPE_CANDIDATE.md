# 0.11.9 最终 SDK 产品需求候选（L1 澄清输入）
STATUS=CONTROLLER_CANDIDATE_NOT_L1_OR_L2_FROZEN
Owner #1563/7392828569; route review #1563/7392465399; .8 close #1618/7392873918.
BASE_HEAD=b3549658983d9b8473a85043856532fd4a7c0233
BASE_TREE=437f948f0ec2e59a2aa4e63b2cdca618e1a5f720
继承 #1619/7379527331、#1841/7374687261、#1619/7388492977；仅设计与需求，未新增运行证据。
SDK 嵌入 Domain App；Backend 独立产品，目前仅 SDK 必要辅助 consumer。0.11.9 是 SDK 最终阶段，非生产 Backend 版本。

## 产品原则
从真实业务结果出发，沿执行轨迹追踪决策、知识、规则、上下文、提示词、模型及 Workflow 的依赖关系；通过可验证证据定位问题，并对真正存在问题的领域资产提出有界改进。两类进化分别从新生成成果与已有资产出发，共用验证和交付机制。首先用合适的算法/学习/逻辑符号工具，必要人工。三类工具非互斥，三种模型角色非模型架构或规模分类。以确定性充分时零模型为常态，不固定 LLM 中央控制或强制逐级 fallback。
SDK 公共机制以实际跨域 Consumer 缺口为准，不新增 Runtime/DB/注册平台/强制专业依赖，不预定 Element 数量。优先已有 Element/Function，跨域稳定公共能力符合 Standard 资格才提取。业务规则、适用性、独立参考和授权仍由 App/Package/Host。Node22.12、现有 SQLite、ESM、公开 root import 保持。

## W1 证据/经验
R01 采集已执行的 Model/Tool/Function 与实际业务 outcome/必要 inputs outputs 的来源关联，而非仅候选或 digest。复用 session.executionFlow/dispositions、recordDecision、WorkflowObservation、Memory；Catalog sidecar 与 Workshop 真实求解输入输出作共同子集，拒绝无来源伪证据，缺失 UNKNOWN。必要 prompt/context 实际提交内容或可解析引用、required/selected/omitted/used（只能证明实际可观察项）、provider 内部未知。简单脱敏，授权才交换；不新增强制上传。
R02 可信经验基于 .8 现有 Memory/SQLite，明确 exact validated result vs similar reference vs unverified candidate；业务当前验证、失效/权限、不能重放 Effect。提取公共 Function 或 Element 仅在第二实际经验 consumer 有需要时，不强制 Workshop 重复 Catalog LLM 冷启动。保持 .8 接受的 2→0 和反馈语义，不新造 Memory。
R03 最小 producer/consumer 合同，能从真实 run/evidenceRef 关联问题与业务结果、区分 pre-decision、验证及后续反馈，Backend 可本地消费文件/Memory，不预设 HTTP/队列。实际接收错误/缺失来源不进入学习标签。在线当前任务恢复以现有 retry/fallback/clarification/workflow 为主，深度分析不阻塞当前任务。

## W2 多智能工具与模型
R04 普通算法（通用/领域）、学习型（LLM及其它ML）、逻辑符号（推理/约束/规划）；同一 Function/Capability/Workflow 受控调用，不需要三个 Runtime。Function binding 已有 id/description/input/output/node/model schema，补共同可观察能力描述和实际结果语义，仅实际需要的字段。formal-tools 适用时使用已验证 typed native adapter，SAT/UNSAT 限于输入约束，不能证明现实事实。
R05 模型三角色：Typed Decision 处理有限语义选择/评分，specialist 独立专业任务（可含 LLM，优先 typed Function），general 处理开放理解/生成/复杂问题（现有 ModelElement）。由 App Strategy 选用；规则充分则无需模型；经验仅在适用范围内复用；拒答/低可靠可 ASK/UNKNOWN 或显式 fallback；不把模型输出当授权。模型实际身份/revision、角色、合同、候选ID/顺序、观察 usage 或 unavailable、结果/失败和选择依据可关联，不强制全部模型使用 token 预算或 chat messages。
R06 Typed Decision 最小支持有限候选 choice/score（按实际需求决定是否同时必需），输入为决策目标、当时可见的事实和合法候选（稳定 ID、版本/适用性），输出候选ID/可选分数/拒答；不把排序位置当 ID、不把 score 当校准概率或授权。复用 selectNextDecision/prepareCandidates、invokeOutcome/node/signal/现有 budget/current Guard；真实非 chat 模型/adapter 实证，检查响应类型、候选外结果、超时/拒答、实际运行观测，禁止假 mock 实证。可先以现有 Laya 原始 CPU/Q8 或其它可真实运行模型作为技术 witness，不等于语义质量通过；实际生产决策须独立业务质量合格，未通过使用既有合格确定性/LLM baseline。专业模型只选实际用例，不要求所有模型/工具同一 workflow。
R07 E08 另线：现有 R2 39/48 探索性、顺序及高置信误判，不能采用。新独立来源及业务标签，pre-decision 数据，family/source split，冻结 heldout 与阈值；同 checkpoint 实际 CPU float/Q8 及目标硬件质量，移动可选Q4。未合格记录 NOT_QUALIFIED，既不阻断 .9 也不冒称已交付。仅 SDK consumption 与训练数据来源合同；不建训练平台。

## W3/W4 共用最小进化生命周期
R08 候选包含 origin（新成果/已有资产变更）、来源及实际 evidence refs、资产类型及旧 pin（若有）、有界修改/适用条件、预期业务结果、独立对照/验证、授权与新 pin、未来实际消费/结果及回退。复用 native Package 文件/现有 artifact refs/Memory/Workflow；不建审批平台/新版本注册中心/自修改 Runtime。生成内容/代码/模型分别走实际适用的 build/安装/验证边界，禁止运行中热改正在执行的 pin。验证失败或未授权不采用，UNKNOWN/NO_CHANGE 允许。真实独立参考与业务结果优先，LLM 评判非独立真相。
R09 W3 动态成果固化：真实 LLM/其它工具生成，经实际执行及独立验证，提取一个新可消费资产。限定一次成果可按精确适用条件固化；跨任务通用规则需独立不同场景证据；普通经验命中不等价新资产。优先 Catalog 已有动态 region 生成的受约束只读 plan 作为 Workflow/Content 资产候选，使用实际已选能力、独立业务参考及适用条件，新的任务加载该资产而非重新生成；若实际证据显示更适合 Knowledge/Rule 则选真实可证伪路径，禁止凭空添加业务规则。至少一个已验证/授权的新资产真实消费及节省生成或业务改善；一个失败候选拒绝。正式通用 Function/Model 固化按实际需求扩展，不要求所有资产组合。
R10 W4 已有资产诊断：实际业务结果/独立 oracle，分析最早可证实数据边界偏差及传播/发现点；单次和跨任务同根因；覆盖 Knowledge/Rule/Strategy/Context/Prompt/Model/Profile/Function/Tool/current/child/parent Workflow 的合理候选，不凭错误码、LLM 自述或 ancestry 证明因果。选择最小足够检查，实际 LLM 多假设、独立算法/必要形式化检查与综合，人工仅确实必要；证据不足 UNKNOWN，正确拒绝/外部变动不误标。继承 E02/E03/E04 已接受的证据，新增完整实际产品 path 而非仅重放。
R11 W4 改进：优先已有 E06 Catalog 知识价格缺陷实际受控场景，独立价格参考及 matched cases 验证修复，保留正确拒绝和无副作用；通过明确授权（隔离 App scope，非生产）形成新 immutable pin，由未来任务实际选用，保留旧 pin、回退实证，反馈业务差异。复用 R08，和 W3 并行，不等待 E08。知识/规则及 Workflow 归因代表性用例；不强制把每类资产都改一遍。Forge/Simulator 如有真实资格才调用，未具备时以现有 App 文件及验证路径限定实现，不冒称其产品交付。
R12 Backend 仅作为必要 evidence consumer/diagnosis/候选验证协调的 App 使用 SDK，可手动执行，复用 Host 调度；不在 .9 建独立集中训练、生产服务、完整跨租户部署、自动发布平台。SDK 公共合同与 App-side workflow 实际消费为验收焦点。

## 建议业务场景与验收映射（待实际 L2/Oracle 确认）
- V1 Catalog + Workshop：同一公共 evidence subset 实际来源/lineage/结果，正常与来源不足。保留旧经验见证，不强求两域都做全经验/模型链。
- V2 Catalog 有限 route 真实非 chat adapter（可选真实本地原始模型作为技术实证），合法候选、拒答、当前 Guard，规则充分零模型；合格 baseline 实际业务对照。专业模型根据实际业务需要，非全角色矩阵。Workshop 真实专业算法/约束工具消费与 Catalog LLM/决策语义互补。
- V3 动态成果来源：实际生成→独立验证→新资产 pin→后续实际任务直接消费；不通过的候选不采用。相同条件的任务级缓存本身不足。
- V4 已有资产来源：真实受控问题→多个假设→独立证据/检查→有界修复→旧/新业务对照→授权 pin→未来任务/回退；重复问题聚合及 Workflow parent/child/current 归因、prompt/context 对照，使用既有可执行研究证据作为基线不是新产品 PASS。
- V5 当前树及历史 Demo、SDK clean pack/真实公开入口、受影响 Windows/Linux Node22.12、exact head CI，最终 O70-15 两领域安装 SDK 初始/维护、组合资格与最终 archive/metadata；继承未变化的旧证据，当前树必须实际验证。不默认 npm publish。未完成的生产 Backend/E08/外部专业系统不增门槛。

## 实施切片建议（非冻结 DAG）
T01 公共证据消费+真实 tool/model 缺口 prototype（W1/W2 独立子线），具体 API 需最小 L2。T02 共享候选验证/采用、真实动态成果及已有资产修复两个并行子线（优先复用 .8/.9 现有能力，不以模型训练为前置）。T03 实际双起点整合与 SDK 公共复用资格，必要 Standard catalog/skill 更新。T04 当前版本和历史 Demo 及最终 SDK 组合资格（O70-15 与发布前检查分开）。E08 并行独立质量线，未收到新合格数据时不重复训练。
先确定 Product/L1 必需实际交付与边界，再以真实消费者选择最小 L2/写集和独立 oracle。已有路线独审不重复；具体 L1/L2 的必要准入可一次合并审核，不新增行政层。本文不构成实施、L1/L2 或 Release 授权。
