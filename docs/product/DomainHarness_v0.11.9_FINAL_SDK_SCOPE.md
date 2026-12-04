> **CURRENT · Owner Ext 首期交付增量。** [Owner 决定 #1563/7413219245](https://github.com/kaicreator-mm/domain-harness/issues/1563#issuecomment-7413219245)：本版 SDK 优化与 Ext 可复用组件库同步实际完成，含轻量组件和专业实现；为后续构建期 SDK 裁剪/组合及 Business 复用做准备。具体任务和退出条件以 [正式采用合同](./DomainHarness_v0.11.9_FINAL_SDK_ADMITTED_CONTRACT.md) 新增 Ext 小节为准，原核心/Oracle/版本边界不变。

> **CURRENT Owner scope transfer:** [binding successor](./DomainHarness_v0.11.9_FINAL_SDK_ADMITTED_CONTRACT.md) and [.10 model stage](./DomainHarness_v0.11.10_DECISION_MODEL_EVOLUTION_SCOPE.md) govern. Original V6 actual training management/weight update/checkpoint evaluation and new-model adoption move intact to .10 (sealed #1845/7410442065); .9 readiness only, retain actual trusted decision evidence/source/context/candidates/model identity/validation/feedback usable by independent Evolution. All V1–V5 and V7 unchanged; no new training-specific SDK API, no training or model-quality release gate. T01 binding adopted/Oracle sealed; T02 reuse; applicable T03–T06 begin. Project .10+ numbering updated; independent Backend remains independent. The historical V6/T06 training-required language below is superseded only for .9.

# DomainHarness 0.11.9 · 最小最终 SDK 重构交付范围
STATUS=CONTROLLER_SCOPE_RECONCILED_PENDING_AFFECTED_DELTA_ADMISSION
PROJECT_ARCH=#1563/7409397336
PROJECT_ARCH_HEAD=dafdbc43a1cd153e1c8b4bcdf252dbca9b765ebb
EVOLUTION=#1846
EVOLUTION_HEAD=f5de35971fcb056a765635ce31ebc335eedcba7d
BASE_HEAD=b3549658983d9b8473a85043856532fd4a7c0233
BASE_TREE=437f948f0ec2e59a2aa4e63b2cdca618e1a5f720
PRIOR_ADMISSION=#1619/7393939038
PRIOR_CONTRACT=737ce3c92989caaf57f5225224abf10a551d6626
ORACLE=#1845_HOLD_AFFECTED_SCOPE
SDK_IMPLEMENTATION=NOT_STARTED
RELEASE=NO

## 1. 版本目标与不变量
落实 [CORE-01B](../specs/domain-harness/core.md)、[ARCH-01/10–12](../specs/domain-harness/architecture.md)、[Evolution 专项](../architecture/DomainHarness_EVOLUTION_ARCHITECTURE.md) 的当前 Node/TypeScript 实现。完成 0.11.0–0.11.9 唯一 SDK 重构 train，保持 CORE-01A、CORE-02–14、QA-10、原 O70-15 两实际领域安装/初始与维护资格、历史 Demo/current exact CI、Node22.12 Windows/Linux、packed SDK 与最终 release 门。Backend/Forge/Simulator 独立产品，不分配 .10/.11，不作为核心强依赖。项目级原则已由 Owner 本轮明确；本文件是 Controller 版本范围与最小 L2 方向修订，**不是新增公共 API 已独立准入**。原 R01–R12 A1/A2 B1/B2 C1–C3 D1–D3 V5 的必要业务谓词及 #7393939038 已接受证据继承，原 App-first 写集、仅非chat Function 为首要 SDK 目标及 W1–W4 排程由下述范围取代；只对变化增量独立准入，不重审未变历史。

要交付通用机制和可直接使用的必要 Standard 实现，不能只提交 App helper、Mock、研究脚本或接口壳。SDK 为普通及进化任务同一执行体系提供支持；进化算法、业务根合同、领域消息及训练均是 Business。只完成当前 Node 环境；不建设第二 KDP/Runtime、全平台/语言 Profile、强制物理拆包、设备发现/迁移/分布式事务/全局调度、运行期 Loader、App Lock/Boot Pin、通用权限平台、额外数据库或生产 Backend。基础架构缺陷按 #1564/#1624 原归属处理。

## 2. 现有公共能力盘点与处理清单（基线 exact source）
依据 src/index.ts blob4299c8e9b8745d8365f9b11739e7327d6f182028、scripts/sdk-capability-expectations.mjs blobe920377a9726b3fa1a37a8b8d5814bbbb9ad5cc0（15 Standard Element、21 public classes含 abstract/support/error、23 public functions、144 types 的原受审清单）；直接核查实际 src/kernel-lifecycle.ts blob720e15c3a15a5783ce54e2b3aa4ed3ba0dae9556、standard-workflow.ts blobe3074d6f1b22b60e4570d06006b345e8908ce5da、standard-cli.ts blob5eee52b90528f6b0c11a210865d051bec57992c0、model.ts bloba2fc35bbbdc7ba0a27e04175e44fef95ad086db1、model-contract.ts blobba34575abb06322ef25d7ad4464987ae9016b884、workflow-capabilities.ts blob77796ac6d2291d26c05edb07b30b4e17ce1920d5、workflow-managed-contract.ts blobcf6678c2b42ac31c506d9eaa0a67b36e24678462、durable-contract.ts blob4702e40758e714e4688d9a15877c84bb2821a04a、workflow-resource-control.ts blobf307e5af2f5ce1dff2cdb82d39886f15f888b6d0 等。以下是公共合同全覆盖分类与已读源码的目标切面，不冒称每一内部实现均已审计。

| 现有 Standard (15/15) | 处理 | 具体理由/最小动作 |
| --- | --- | --- |
| XStateWorkflowElement | 保留 | 现有 WorkflowElement 抽象类/继承、run/runIn；不另建引擎 |
| ClientWorkflowStoreElement | 保留 | 现有 SQLite durable/Memory 入口；不新存储 |
| DurableWorkflowElement | 保留 | start/resume/等待/控制；长任务按实际可恢复性选择，不必强制持久化 |
| WorkflowMemoryElement | 保留/受影响优化 | 来源、确认、查询、复用；仅补实际必要公共证据/引用 seam |
| ModelElement | 重点优化 | 当前 ModelProfile 只 openai-chat/anthropic-messages，generate 使用 managedModelCall 内部直接 fetch；抽取公共 HTTP，保留协议语义及现有模型预算，真实 transport/adapter 可替换；不将非 chat 伪装成 chat |
| InteractionElement | 保留 | run/runIn/current/cancel/submit，与业务协议无关 |
| ClarificationElement | 保留 | prepare 与现有确认/候选合同；不变 |
| JsonReader | 保留 | 原生读写 |
| YamlReader | 保留 | 原生读写 |
| BoundedQueryElement | 保留 | 内聚 select，不强制 BaseElement |
| SQLiteDatabaseElement | 保留 | 通用按需存储，不以抽象平台为由删除现有依赖或迁移数据库 |
| VectorQueryElement | 保留 | 现有有界 search；非强制专业运行库 |
| GraphQueryElement | 保留 | 同上，按职责组合 |
| BoundedExpressionElement | 保留 | 安全有界表达式，不执行动态生成代码 |
| CliElement | 重点优化 | 现有 spawn 无 shell、忽略 stdin、时间/输出限制、Linux 进程组/Windows 直接子进程边界；补真实需要的输入与 AbortSignal/结算能力或小公共 Process 实现并保持现有 run 合同，不能虚报远端/后代清理 |

其它 public support：KernelLifecycle（原生静态 Init/Exit，保留唯一 KDP；实际平台差异才抽取）；WorkflowElement（抽象合同保留）；NativeWorkflowContext/StandardWorkflowSession（invokeOutcome、node、child、signal、recordDecision、executionFlow、dispositions，保留单根执行预算与 Outcome）；DurableRebindManifest、SQLiteDatabaseError（保留）。23 public functions 全组保留/按实际缺口优化：
- readJson/readYaml/writeJson/writeYaml；defaultDurableStoreLimits/executeDurableOperation/validateArtifactReference；selectMemoryContext/compactMemoryContext/validateMemoryArtifact/assembleMemoryModelRequest/generateMemoryModel；
- routeWorkflowOutcome/runRecognitionHandling/runInteractiveRecognitionHandling；resolveEvidence/invalidateEvidence/selectNextDecision/prepareCandidates；
- createWorkflowSlot/bindWorkflowFunction/bindWorkflowRegion/runWorkflowRegion。
不把普通函数硬包装成 Class，不为分类强制基类。现有 model-specific managedModelCall 是调用的必要特有用量/协议语义，不另造 Runtime；复用共同受控执行，是否抽取可复用的预算/信号实现由实际 seam 决定。已有核心依赖 @photostructure/sqlite、xstate、yaml 不因第三方身份迁出；SciPy/Z3/PyTorch/具体专业模型/训练环境/特定外部服务保持扩展或 Business。新增能力必须真实可用；确有 SDK 公共缺口的候选为下一节，具体签名/文件写集在 scoped delta 内冻结，不先大改全部源码。

## 3. 最小通用实现增量
| ID | 必要交付 | 最小方案 / 不做 |
| --- | --- | --- |
| K1 | Kernel/SDK/Business 归属 | 当前 Node 原生平台、KDP、生命周期与静态 ESM 保持；检查平台特有代码，不预造平台 HAL/Kernel 子包 |
| S1 | Element/Function 体系 | 原生 Class/接口/组合，保持已合格 Standard；形成共享实现优先规则、公开能力目录/Skill；对真实重复实现提取私有 helper 或内聚 Standard，不建全局 BaseElement、统一无类型 execute、强制包装原生 Function |
| S2 | 通用 Native/Process/HTTP 调用及通信 | Native 复用 invokeOutcome/WorkflowNode/bind；完善 CliElement 或兼容内聚 Process 能力（stdin、输出/错误、取消/超时、结算）；提供可直接使用的公共 HTTP 请求/响应能力并使现有 ModelElement 真实复用，必要通信服务端入口优先原生 Node/Host，只有真实通用重复才加 SDK server helper；本地 Runtime Adapter 为原生类型化实现注入，不内置专业运行库。公共 HTTP 安全/超时/响应上限/错误/实际取消，凭据及 endpoint 权威归 Host/Business；不要求每种能力所有 transport |
| S3 | 通用模型封装与同合同替换 | 现有通用 ModelElement 保持；**新增真实非chat 类型决策 Standard Element**（名称/签名待增量），finite choice/abstain、候选映射、可选分数语义、当前验证、原生适配器与调用边界；真实专业模型通过内聚类型化 Model Element 合同及扩展/Business 实现，必要共同模型身份/调用/证据复用，不预造三基类。不得将专业模型或决策模型伪装为聊天，或将普通模型提议当业务授权。底层同合同两种实际模型/实现替换，业务 Workflow 不改核心逻辑；供应商、权重/配置变化绑定实际版本，只有合格范围采用 |
| S4 | 工具封装 | 复用已有 CLI/Query/Expression/Function 等；具有资源/专业协议/多个内聚操作的工具用 Element 与真实适配；业务工具/算法留扩展，SDK 提供已有通用绑定及调用。真实两种合同兼容工具实现替换，不强制每类专用 ToolElement；确定性工具可为普通 Function。学习、算法、符号角色可组合不强制矩阵 |
| S5 | 证据、经验与资产支持 | 原 A1/A2：实际 Catalog/Workshop 可解析来源、occurrence/实际输入输出/selected rev/验证/终态、父子值 lineage；同一通用可执行投影/消费，证明缺失/不可信 UNKNOWN；通用投影若需公共函数则提供真实 Standard，领域 codec/权威由 App。用现有 Memory 读取 .8 v2 feedback，区分 lookup、候选、验证与真实后果；不新增 Memory/trace DB 或候选平台。业务资产引用复用 ArtifactReference/现有业务版本，不恢复旧 Boot Pin。必要通用执行证据能力以真实 common seam 为准 |
| S6 | 跨设备子 Workflow 与独立实例 | SDK S2 传输通用请求/响应/结果，Business 定义领域协议及数据格式、业务请求关联/授权/版本、根/子部署。实际独立执行闭包的子 Workflow 使用其本地 SDK/KDP/约束；根只消费可验证输出，实际远端未知保留 UNKNOWN，父子来源关联不假设共享内存/预算账本/远程取消。一次真实跨设备请求和业务结果+必要故障，不建 remote Workflow VM/强制协议 |

S2 只选择当前实际运行方式；HTTP 取消不等于远端取消，CLI 退出不等于全部后代/副作用已收敛。Promise.race 不能冒称实际 cleanup。S3 模型选择规则、资产采用和业务验证仍归 Domain App；跨类型同一个通用接口不代表语义可替换。共同调用合同不能把预算全部强制成 tokens 或所有能力都要求相同生命周期。S5 现有业务源权威不转移给 SDK，禁止 digest-only authority。T01 先确定具体写集和新公开签名，必要新 Standard 及原公共行为修改必须经过本次集中 affected delta 准入；其他已证明不需变的接口保持不变。

## 4. 最小代表性真实 Business 实证（SDK 验证，不是内置进化产品）
| ID | 实证 | 最小可证伪退出条件 |
| --- | --- | --- |
| V1 | 普通任务与真实公共能力 | Catalog / Workshop 两域实际 packed SDK consumer，实际模型/算法/逻辑工具调用与 guard，原 A1/A2 真实证据及 .8 Memory 兼容；普通本地 Function、CLI、HTTP 实际运行，必要负例与有界终态 |
| V2 | 模型与工具封装替换 | B1：实际 catalog.preview-intent-v1 在 Workflow 内 typed Element 调用并消费至少一次独立验证正确的只读分支；同一合同两种真实非chat 模型/实现替换，固定业务决策合同及输入，明确独立验证范围；changed-context、native zero-inference、invalid/stale/abstain/no-effect。原 Laya/Julia 实验可作为候选，不假设其业务正确，未合格不采用。保留实际通用 LLM+tool；专业模型选一个实际常用非chat 专业任务（非 MILP 冒充 ML），真实 typed Model Element/adapter 调用和业务验证；优先已有可用模型/领域，不强制每类多模型矩阵。工具用一对真实同合同可替换实现（例如同一有界排程任务的真实 solver 与小型可替代求解实现，独立参考仍独立），实际统一 Function 绑定；原 B2 历史未变证据继承，验证受影响调用。模型与工具替换证明技术和具体业务适用范围，不是全面质量采用 |
| V3 | 跨设备 Workflow / 通信 | 同一业务根调用一个真实远端子 Workflow（两个实际设备/宿主，优先已有环境），远端独立 Node/SDK 闭包，Business 协议和 SDK HTTP 通用调用；实际请求→远端执行→结果/证据→根业务验证；必要拒绝/不可用/未知结算，不造全局调度/分布式引擎。复用同一逻辑本地实现或合同验证，证明部署解耦 |
| V4 | Evolution 成果固化 | C1–C3 保留：独立 Evolution Workflow 消费任务证据，真正有意义的动态新 declarative Content/子 Task Workflow（原 Catalog 比较/报告优先、若无真实未解选择则改实际场景）；不得给完整正确方案或使用旧缓存；候选符合根合同，独立业务结果及 App/Host 授权，未来任务以变化事实实际使用新资产并测节省，拒绝/旧版本回退。Evolution 与 Task 独立运行；合同不兼容拒绝/版本变更而非自动热改 |
| V5 | Evolution 真实缺陷修复 | D1–D3 保留：使用既有 E06 价格缺陷独立参考、至少两实际任务共同源关联、实际 LLM + 简单充分确定性/逻辑 check 区分竞争假设/UNKNOWN，修复真实知识而非放松 Guard；独立验证、授权、新任务消费新资产、合法拒绝保持、回退与后续反馈。与 V4 共享 Business 候选/选择模块，不在 SDK 造专用生命周期 |
| V6 | Evolution 模型微调管理实证 | 独立 Evolution Workflow 用 SDK 组织实际领域条件化数据准备/验证→真实外部训练/微调（已有 Laya 300M级环境优先，有限规模）→实际 checkpoint/评估结果与源/版本引用→Model Element 消费或明确拒绝。需实际训练运行、实际产物、独立评估和授权边界，不能仅历史脚本、mock、无训练数据就宣称通过；允许有界探索性训练并明确未合格，不将同族作者数据作独立质量。优先独立新数据/多合同和匹配对照，E08 质量研发另线；若新 checkpoint 未通过独立质量，展示真实不采用/旧合格或隔离的独立验证基准模型继续消费，不能把不合格权重采用当正例。训练管理技术资格与模型质量资格分别报告，特定模型达到生产准确率、Q8/Q4/移动端多平台资格不是 SDK release gate；实际训练管理/拒绝能力仍须有真实证据，不能静默省略 |
| V7 | 最终 SDK 整体交付 | 继承原 V5/O70-15：当前 exact CI、变更受影响断言、全部必要当前历史 Demo、clean-packed public-root SDK、Windows/Linux Node22.12.0、两个独立真实领域安装初始/维护、最终组合及归档版本元数据、独立最终验收；不默认 npm publish，不自动合 main/tag/release |

V4/V5/V6 是普通 Business Workflow（可同程序部署、逻辑独立）；实际数据生产、训练、专业求解依赖外置。V1–V7 是最小验收意图，不是额外大矩阵。重用此前有效证据，只有受影响断言和新真实 witness 执行。V6 新模型质量不合格不等于训练管理失败；V2 必须有独立验证的实际同合同消费，若实际模型均不合格不能仅靠返回合法 ID 宣称通过。优先一条共享真实业务路径合并 V2/V3/训练消费，不刻意制造重复场景。

## 5. 任务 DAG（替换旧 T01–T04，按真实依赖并行）
- T01：现有 public/内部 seam 盘点；确定最小公开合同/具体文件及共同实现，单次受影响增量准入+独立 Oracle。此文件已完成 public 分类和关键源码缺口判断，详细实现签名/测试写集尚待针对性冻结。原独审保留；不重新研究 E01–E08，不重开 .8。必要明确 S2、S3、S4、S6 的公共 delta 和 V1–V6 受影响谓词。
- T02：Element/Function/Kernel 体系整理（K1/S1），只实际重复/职责问题；T03：调用及通信（S2），两线按文件所有权并行，接口先协调。
- T04：模型/工具封装（S3/S4），复用现有 Function/Workflow，依赖实际 S2 适配切面而非全 T03；T05：证据/经验/资产（S5），可独立并行，保持 .8。
- T06：真实 V1–V6，按依赖并行：普通任务/替换与跨设备（V1–V3）；固化/修复（V4/V5）共享 Business 候选机制；实际训练管理（V6）及 E08 独立新数据准备可同步启动，训练结果质量不阻塞其他线。通过相关公共能力实际验证后合并；App 共用文件由统一集成写入，不多分支互相覆盖。专业模型/工具、训练 runner、远端 Business 协议及独立 Evolution 逻辑放 examples/按需扩展，不放核心。
- T07：V7 最终实际集成、当前累计历史 Demo/packed SDK/Win/Linux/O70-15 与 independent acceptance，保持原 release gate。

## 6. 准入与封存
原 #7393939038 设计通过 0P0/0P1/1P2，P2 原已 Controller reconciliation；不撤销其已接受的 A1/A2、B1 业务 guard、C/D 进化证据及原最终门。但本轮新增 Kernel/SDK/Business 项目级规范与 S2/S3 公共封装、同合同替换、实际远端及 V6 训练管理超出原 App-first 写集。必须一次只审核该受影响增量、必要公开签名与测试写集，不重审原 Product/L1/L2 全部。原 #1845 未封存，已 HOLD，待本增量准入统一修订；原独立 business oracle 意图保留，补 V2/V3/V6 实际谓词，再按切片开始。没有 SDK 源码或实现修改，未运行新测试/CI/模型训练；本文件不宣称独立准入或生产资格。
