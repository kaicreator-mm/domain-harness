## 0.11.11 R1 · Owner 范围调整与技术候选（2026-12-15）
本轮将原 .11 动态成果固化与 .12 已有资产优化合并至 #1848，保留两起点全部义务；原 #1849 为历史追踪，.12+ 未规划。SDK/Ext 只补真实消费者必需的通用缺口并正式工程交付，Evolution Business 参考实现验证双起点实际闭环；专业能力暂存不等于 SDK 归属。DM3=Prompt/Context，DM2=领域微调，DM1=专项训练，DM0=规则化；formal-tools 是 DM1/2/3 独立使用的专业工具库而非 DM0。Simulator #264 继承 .10 模型工程、模拟评价与研究资产；Forge 构建候选；Backend 按需服务。App/Host 保留根合同及采用权限，SDK 不反向依赖；无新引擎。详细候选、所有权、验收见 [R1](../product/DomainHarness_v0.11.11_R1_EVOLUTION_READY_SDK.md)，尚待 ADS 接受/冻结；以下历史设计保持原文，旧版本编号仅供追溯。

# DomainHarness Evolution · 独立领域能力进化架构
STATUS=OWNER_DIRECTION_RECORDED_DESIGN_BASELINE
PARENT=CORE-01A_CORE-01B_ARCH-12
PROJECT_ARCH_HEAD=dafdbc43a1cd153e1c8b4bcdf252dbca9b765ebb
IMPLEMENTATION=NOT_CLAIMED
MODEL_QUALITY=NOT_QUALIFIED

本文件是长期 Evolution 专项设计，非 SDK 第二套执行规范、非 .9 全部交付要求。遵守 [核心规范](../specs/domain-harness/core.md) 与 [架构](../specs/domain-harness/architecture.md)。继承 [E01–E07 独立研究裁决 #1841/7374687261](https://github.com/kaicreator-mm/domain-harness/issues/1841#issuecomment-7374687261) 和 [历史统一设计](https://github.com/kaicreator-mm/domain-harness/blob/e3cd03ff72cf79fa09643072bfb9801d7c92390b/docs/research/evolution/UNIFIED_EVOLUTION_DESIGN.md)，原材料不重新研究、不将其冒称生产资格。历史 E08 交接 NOT_RUN 由后续真实 scoped 实验更新，正式模型质量仍不合格。

## EV-01 目标与业务边界
核心原则：**从真实业务结果出发，沿执行轨迹追踪决策、知识、规则、上下文、提示词、模型及 Workflow 的依赖关系；通过可验证证据定位问题，并对真正存在问题的领域资产提出有界改进。**

Evolution 是与 Domain App 逻辑隔离的独立 Business Workflow（可多个实例/子 Workflow），共用统一 SDK/Kernel。可以同进程、同机、跨设备，也可由 Backend 提供复用业务能力；没有强制 Client/Server 拓扑。拥有独立目标、预算、任务生命周期和结果，正常任务不等待长期训练或跨任务分析。Domain App 拥有领域根合同、任务执行、当前事实/权限及选择采用的能力。Evolution 读取经授权证据和根合同/资产，输出候选及实际验证依据，不拥有业务效果或正式资产的擅自修改权。不是强制安全沙箱、单独存储、全局调度或长驻根。Domain Root Workflow 是逻辑领域组织及合同根，不等于每个 run 的 execution root。

## EV-02 两层多级与两种起点
第一层是当前任务适应和经验形成，属于 Task Workflow：语义计算、类型决策、Function/Element、局部 Child Workflow、完整任务。按当前规则及预算执行、必要重试/fallback、动态局部计划、结果验证、合格纯经验使用、真实证据采集。可在同一任务中改变获准的局部执行计划，不能将暂时解法擅自晋升为正式领域资产。无需为每一级新建 SDK 类型或强制使用模型。
第二层是独立 Evolution Workflow 的跨任务/资产建设：Experience、Knowledge、Rule/Strategy、Element/Function、Workflow、Model，以及跨资产协调。按真实问题和证据直接选择作用对象，不是串行 M1–M7 流程或固定模块。原两层多级研究继续有效；层级名称为说明性分类。
两个起点：A 有意义的动态成果/新能力固化，B 已有资产真实缺陷/改进机会。两者共享结果目标、来源、候选、验证、授权、交付和反馈生命周期。模型微调/蒸馏是两种起点均可选的实现手段，不是第三套 Runtime 或每次必经步骤。优先充分的确定性方法，必要时采用模型。

## EV-03 证据与因果诊断（保留 E01–E07）
- 来源必须可解析至实际可信 producer/run/occurrence/attempt/selected revision/输入输出/实际结果；摘要不是来源真实性、授权或业务真值。区分 proposed/entered/returned/validated/effect/feedback。早期 ASK/REJECT/FAILED/UNKNOWN 也可有可信证据。只有真实观测才声称 required/selected/omitted/passed/used；未知 provider 内部保持 UNKNOWN。适度脱敏、内容按授权读取，无默认全量日志上传。
- 根据实际依赖值而非仅 scope ancestry 定位最早可证明偏差，比较独立事实/参考与实际传入、子任务计算/返回、父任务消费及当前验证。父/子/当前 Workflow、知识、规则、Prompt、Context、模型、Function/Tool、外部事实/权限、验证器均可能是问题源。检测点不等于根因；正确拒绝、Memory MISS/DENIED、不可用外部权威不自动是缺陷。
- 先使用 LLM 给有限竞争假设（证据、反证、缺失信息、可区分检查和预测），结合简单确定性代码、合适的算法/形式化工具（例如按需 formal-tools）、匹配干预及实际业务 Oracle；不足再人工。形式化只证明已表达假设下的命题，不证明现实事实。模型输出与置信不能作权威。证据真值类型沿用 FACT/MODEL_CLAIM/HYPOTHESIS/FORMAL_RESULT/EMPIRICAL_RESULT/DOMAIN_VALIDATION/HUMAN_DECISION。
- Prompt/Context/Model 因果判断需控制其余条件，明确实际送入信息是否充分/适当、规则版本和候选是否正确、实际模型调用是否使用；无法区分时 UNKNOWN。对重复任务按已证明的共同来源/资产/适用域聚类，不按相似错误文本直接修复。
- 合格精确经验与候选、任务状态、外部效果分开；现行权限/事实/范围/版本/有效期/独立业务验证仍需满足；相似经验只作参考，当前 Guard 不跳过；旧效果或权威不可重放。既有 SQLite Memory 优先，归纳策略属于 Business。必要时 NO_CHANGE/NEEDS_EVIDENCE/UNKNOWN/REJECTED 正常结束。

## EV-04 根合同约束、候选与版本交付
根合同由 Business 已有领域目标、任务类型、能力依赖、输入输出、Knowledge/Rule、权限及验证条件共同表达，不新增强制元资产格式。进化直接产物可为 Task Workflow 或其依赖（Knowledge/Rule/Content/Element/Function/Model/Experience 等）；最终应改善根合同内实际 Task Workflow 的业务结果、能力、质量或成本。允许单次合格方案限定固化，泛化必须另有依据；缓存历史结果不等于新方案固化。
共享最小生命周期：明确目标和证据 → 候选（新增/改进、旧引用若有、实际新内容/摘要、适用条件、风险、可证伪预测）→ 独立业务验证（参考不得只来自待修错误源或模型自己的答案）→ App/Host 授权选择精确已验证版本 → 可信交付 → 后续任务实际使用当前事实和 Guard → 独立结果反馈 → 必要回退。验证和授权是不同事实。使用既有文件/Memory/原生包依赖及业务资产引用，不建立第二 DB/审批服务。单个成功不自动晋升；失败或不兼容不采用。
合同兼容时更新资产/Package 版本，不要求改变根合同；超出根合同（新任务语义、权限、强制规则/能力边界等）必须拒绝或进入显式 Domain App 根合同版本变更，重新确认受影响业务和验证。代码/模型权重经可信构建/安装或明确业务配置交付，不运行时热改，不恢复旧 runtime App Lock/Boot Pin/Loader。当前执行选择保持稳定；后续实例可选择新版本，回退选择旧资产而非撤销已发生外部效果。动态成果固化剥离旧运行 ID、权限证明、收据和旧事实值；实际新输入应重新求值验证。

## EV-05 领域模型训练及微调管理
Evolution 负责模型需求、数据准备与验证、训练/蒸馏/微调、评估、量化、资产输出、适用范围和交付；实际训练算法由专业 Element/Function/CLI/远程工具执行，不内置 SDK。模型是领域资产，作为 Task Workflow 的能力依赖被 Model Element 消费；同合同合格模型可替换，无须根合同变化。可共同服务多个任务，不把权重嵌入 Workflow 定义。
类型决策模型学习稳定的意图、知识/规则相关性、候选选择、Workflow/Function/Tool/Context/恢复等领域决策模式；当前事实、有效规则、权限、候选和状态运行期条件化，权重不替代权威。先验证少量真实高频决策合同，再扩展，不要求一次训练全部类型或单模型覆盖全部。
训练输入只来自决策时实际可见的领域知识、规则、Workflow、上下文、候选及已授权信息。定义 ID/版本、来源、场景族、split、经过独立验证的目标/依据与后验结果分离，目标不泄漏到输入；教师、Simulator、工具和真实轨迹产生的候选须按领域独立参考验证，不能把业务 COMPLETE、合法拒绝、缓存 miss 当模型标签。场景族/来源划分 train/cal/test，候选顺序/翻译/改写同族，独立 heldout 与风险/coverage/abstain 标准先冻结；与确定性 baseline、未训练模型、条件化模型及微调比较。实际领域决策、顺序稳定、拒答和真实业务 Guard 比单一准确率更重要。未合格模型不可授权使用。
E08：既有 Laya 322M / Julia 144M scoped 可行性与 129/32/48 作者 pilot 14/48→39/48 仅探索性；64 次真实 native conditioned 推理来自 8 作者语义示例、重复条件/顺序，未显示稳定提升，原始 conditioned 7/16、R2 8/16，顺序 flip 5/8、6/8，拒答不足（#1619/7393792612）。不能把 12 作者例/32投影/64输出当独立训练或质量数据。后续必须补独立新数据、真实 Workflow 消费；不重复同组调参。桌面/移动端小模型 <500M（优先约300M）及 Q8、按需 Q4 是 Evolution 部署目标，非 SDK 固定参数；同一合格 checkpoint 量化对照与目标平台独立资格，Android/iOS 尚未合格。原研究不被撤销，不预先声称模型采用成功。真实训练编排与模型质量门分别报告。

## EV-06 产品归属
SDK 提供通用 Element/Function/Workflow/Invocation/Communication、执行证据/Memory、资产引用与受控结果验证机制；Business 负责领域协议、实际业务结果和权限；Evolution（Domain App 的独立业务或复用 Backend）实现实际归因、经验归纳、候选生产、训练、验证协调；Forge 负责领域资产生成和构建、Simulator 负责场景/对照与验证，按实际资格调用，均不强制依赖。Kernel 仅平台/生命周期基础支持。Evolution 与其他 Business 均使用同一执行机制，不专建智能引擎。
当前版本编号以 [唯一剩余版本索引](../product/DomainHarness_v0.11.x_VERSION_ROADMAP.md) 为准：0.11.9 [#1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) SDK 架构优化/进化准备，实际模型工具替换、V4/V5 最小真实双起点进化及可信决策证据/反馈；原 V6 实际训练管理与模型微调/评估/采用转入0.11.10 [#1847](https://github.com/kaicreator-mm/domain-harness/issues/1847)；0.11.11 [#1848](https://github.com/kaicreator-mm/domain-harness/issues/1848) 动态智能成果固化；0.11.12 [#1849](https://github.com/kaicreator-mm/domain-harness/issues/1849) 已有领域资产进化。两类进化共用候选、独立验证、授权、交付、反馈及回退，可按真实依赖并行，不单设 Shadow/Promotion 版本。0.11.13+ 未规划。完整跨任务采集/分析、经验归纳、领域资产生产、训练/评估/交付与持续反馈均为 Business；Backend、Forge、Simulator 独立产品发行编号未分配。后续阶段仅范围登记，不是实施资格。具体 .9 退出门见正式采用合同；.9 不要求新模型训练或特定模型质量。

## EV-07 研究继承索引
E01 可信来源；E02 Prompt/Context/Rule/Knowledge 干预（实际六次 provider）；E03 父子当前四种实证；E04 真实 LLM + Z3/确定性工具；E05 持久化经验复用（另 .8 实际跨进程消费）；E06 独立参考价格修复 1/5→5/5 且保留拒绝；E07 统一证据/归因/候选生命周期；E08 训练与量化探索。原始精确研究及独立裁决保留，非生产验证；[.8 closeout](https://github.com/kaicreator-mm/domain-harness/issues/1618#issuecomment-7392873918)、[.9 条件化实证](https://github.com/kaicreator-mm/domain-harness/issues/1619#issuecomment-7393792612)、[原 scoped 设计独审](https://github.com/kaicreator-mm/domain-harness/issues/1619#issuecomment-7393939038)。本文件只改变职责与长期归属，不重复或扩大历史实证，不声明新增模型质量或 SDK 实施已验收。
