# DomainHarness 0.11.10 — Task DAG R5.3 定向候选
STATUS=R5_3_DOMAIN_FIRST_CANDIDATE_PENDING_OWNER_ACTIVATION
SOURCE_HEAD=90cbcdfa9b1eef65af5906de0ff122ceaf15ba36
68 nodes / 116 static edges / 44 scoped completions. 原正式 R5.2 尚未切换。

## 目标
建立面向真实领域问题和Workflow的可重复模型生成/知识注入/评价/部署/消费/进化方法，确定多种机制适用边界；不是寻找通用最强模型。

## 职责边界
- **DM0**：现有确定性规则、状态机、知识查询、计算和工具绑定优先
- **InteractionIntent**：复用实际结构化意图、参数、上下文；只有无法可靠结构化的残余才交给DM2；语言转换属于相应交互/语言能力组件
- **DM1**：结构化残余决策；原合同不变
- **DM2**：领域知识理解、动态问题分析、Workflow上下文及真实工具结果消费、动态领域内容生成；不重复上游处理
- **DM3**：获授权的进化/教师/灰度/复杂诊断和最后兜底；原合同不变

## 非目标
- 通用多语言能力、原始用户文本解析作为默认任务
- 为指定模型找用途、以训练loss/JSON/tokenizer效率代替业务价值
- 把已有确定性Workflow/工具/绑定改为模型生成
- 无新机制证据的重复训练、盲目扩模型、稀有语言适配

## 实验准入与执行原则
Before new data, model download, training or evaluation, record these fields in the scope contract and verify actual SDK/Workflow sources; implementation self-check, not a new independent approval node. If no residual, use native route and record no-model boundary. Existing completed scope remains historical; changed original scope requires owner approval and independent affected reference under existing policy.
必要字段：domainProblem, actualWorkflowPath, existingHarnessCapabilityEvidence, structuredInputContract, residualNotDeterministicReason, expectedBusinessArtifact, nativeStrongControl, candidateMechanismAndHypothesis, matchedMetricsAndBudget, trainCalDevFamilySplit, originalWitnessCrosswalk, languageRequirementAndReason, stopCondition, reuseAndMethodRef
语言：
- NOT_APPLICABLE with evidence: already structured or available adapter, no direct native-language claim
- REQUIRED: named domain artifact cannot be adequately delivered via existing interaction/adapter; evidence and bounded cost needed
- UNRESOLVED blocks only affected scope; no implicit bypass

## 实验对照
| Route | Actual route | Purpose |
|---|---|---|
| D0 | actual Harness deterministic Workflow/knowledge/tools | strong native baseline, residual and utility |
| D1 | same structured input + pretrained base without domain adaptation | base residual ability |
| D2 | same structured input + actual knowledge/context/Workflow/observed results | incremental knowledge and workflow consumption |
| D3 | D2 + selected SFT/LoRA/CPT/distillation/other justified mechanism | incremental actual business utility; only if gap warrants |
| D4 | same task raw-text legacy baseline | reuse exact historical comparator if compatible; no obligatory rerun, distinguish input contract change |

## 领域研究范围（候选，不是已登记scope）
- K：领域知识密集：知识检索、关联、依据解释；实际来源证据
- W：流程密集：已结构化目标、状态/约束、异常分析或下一步方案；不重复固定流程
- T：工具结果密集：保留原Catalog真实DM2工具链，验证实际结果消费、事实与合法边界
- G：生成密集：按结构化需求与领域规范生成可核定计划/报告/产物
Families are proposed research coverage, not registered scope or claimed execution. Choose representative common workflows with actual source crosswalk, reuse original evidence; cover material distinct residual classes, combine where valid; no forced Cartesian model x scope x method matrix. At least two genuinely different feasible model/knowledge/adaptation solutions across the portfolio, with actual evidence or recorded bounded negative disposition.

## 实际评价维度
- actual business task and artifact correctness
- residual value over strong deterministic baseline
- knowledge and workflow constraint fidelity
- actual tool result use, typed guard, ASK/abstention when required
- unsupported claims, invalid bindings, unauthorized effects
- latency, memory, model/training cost
- reuse/transfer with executable template; language/retention only when required by scope

## 停止与防偏移机制
Stop a recipe family on frozen necessary-gate failure without incremental utility unless distinct causal mechanism supported by actual stage evidence. Do not add epochs or generic language probes by default. If problem is upstream structured extraction or deterministic binding, repair/reuse correct component rather than train DM2 to duplicate it. If requirement or utility unclear, return to scope contract; do not silently expand scope.
Each implementation receipt includes scope id, residual reason, actual business metric, stronger native baseline, candidate mechanism, evidence and next stop/continue decision. If unrelated to residual domain utility or merely generic language expansion, do not execute; explicit scoped justification needed. No routine separate author/reviewer; cumulative independent final remains.

## 实施顺序
- LR02/M01-L2: actual Harness capability audit and scope crosswalk, freeze residual contract and native comparator
- LR03D/LR03I: affected scope train/cal/dev reference and actual SDK/native implementation; preserve prior completed scope
- LR04A: actual matched D0/D1/D2 baseline or exact reuse
- LR04B: targeted domain mechanism with matched actual evaluation; fit only if needed
- M04-L2: real original common tool witness, dynamic domain task; native/base/tuned and zero effects
- LR05: multi-solution boundary catalog, repeatable executable domain generation template
- M05-L -> M04-QL -> M06-L: exact deployment, independent Q, adoption if qualified; M04-T/M07 retain original cumulative gate

## 受影响节点
| Node | R5.3 执行条款 |
|---|---|
| M01-L2 | 先核对Interaction/Intent、Workflow实际结构化接口与可确定化边界，登记真实领域残余。 |
| LR02 | 按R5.3 scopeAdmission注册实际残余合同、强native对照、业务产物及语言适用性；既有完成范围不重审。 |
| LR03D | 新/受影响范围用真实结构化输入及领域状态、知识、工具结果构建split；避免原始语言文本任务替代领域问题。 |
| LR03I | 优先现有SDK/Ext/formal-tools实际接口及确定性绑定，不新增专用执行框架。 |
| LR04A | 优先D0/D1/D2同任务同输入真实对照；历史直接文本路线只在可比时复用。 |
| LR04B | 围绕业务残余缺口进行有界机制干预，先结构化输入/知识/流程消费对照，再按收益需要训练；不得用oracle代替DM2实际工具witness。 |
| M04-L2 | 实际领域产物与工具结果消费是质量中心；原工具witness和native/base/tuned对照严格保留。 |
| M03-LA | 语言扩展仅按注册实际必要范围实施；现有A0-A3负结果封存，停止同配方族；原版本必需语言义务未解决，不自动豁免。 |
| LR05 | 输出多基模/知识注入/训练机制及范围级可执行领域模型生成、评价和部署模板；记录不需要模型的范围及负面边界。 |

## M138 状态与原门槛
M138 actual A0-A3 negative semantic evidence; stop current recipe family. Historical original language obligation still blocked; no blanket native-language requirement for other newly registered scope.
M138 historical Qwen stage diagnosis: 12/24 context vs 9/24 fit; first audit actual upstream structured contract, not immediately train PROPOSE natural-language parsing.
https://github.com/kaicreator-mm/domain-harness/issues/1856#issuecomment-7477851855
PENDING; raw actual output on durable V100, issue receipt available; not falsely claim Git archival
All 68 nodes/116 static edges, original mandatory witness and language aggregate obligations, gatePolicy, frozen references, 44 scoped completions unchanged. New scope may proceed according to existing scopedReadiness. Original M03-LA dependency of M05-L/M04-T and M07 remains; changing mandatory version language scope needs explicit owner disposition and affected independent reference where required. No test tuning, no adoption/release, no claim of quality.

## 完整机器节点映射
| Node | Role | Depends | Historical status |
|---|---|---|---|
| M01-R | SHARED |  | COMPLETE_SCOPED |
| M01-B0 | DM1 | M01-R | COMPLETE_SCOPED_SIMULATOR_CONTRACT |
| M01-L2 | DM2 | M01-R | COMPLETE_SCOPED_CONTRACT |
| M02-B | DM1 | M01-B0 | COMPLETE_SCOPED_REFERENCE_SEAL |
| M02-L2 | DM2 | M01-L2 | COMPLETE_SCOPED_REFERENCE_SEAL |
| M02-LA | DM2 | M01-L2 | COMPLETE_SCOPED_OWNER_AUTHORIZED_FROZEN_RESEARCH_REFERENCE |
| M03-B0 | DM1 | M01-B0 | COMPLETE_SCOPED_TECHNICAL_AND_DEVELOPMENT_BASELINE |
| M03-LP | DM2 | M01-L2 | COMPLETE_SCOPED_FEW_B_CAUSAL_FEASIBILITY |
| M03-B1 | DM1 | M02-B, M03-B0 | COMPLETE_SCOPED_SMALL_STRUCTURED_TRAIN |
| M03-L2 | DM2 | M02-L2, M03-LP | COMPLETE_SCOPED_FROZEN_BODY_DOMAIN_ADAPTATION |
| M04-B1 | DM1 | M03-B1 | COMPLETE_SCOPED_DEVELOPMENT_ABLATION |
| M03-B2 | DM1 | M04-B1 | COMPLETE_SCOPED_ACTUAL_SDK_WORKFLOW_SIMULATOR |
| M04-B2 | DM1 | M03-B2 | COMPLETE_SCOPED_MATCHED_DEVELOPMENT_AND_RESOURCE_EVIDENCE |
| M04-L2 | DM2 | M03-L2 | IN_PROGRESS_NEGATIVE_DEVELOPMENT_RESULT_TARGETED_REWORK |
| M03-LA | DM2 | M02-LA, M03-L2 | IN_PROGRESS_A3_ACTUAL_FULL_FIT_RELOAD_PASS_DEV_RUNNING |
| M04-C | INTEGRATION | M04-B2, M04-L2 | PENDING_DEPENDENCIES |
| M04-X | INTEGRATION | M04-B2, M04-L2 | PENDING_DEPENDENCIES |
| M04-T | INTEGRATION | M04-B2, M04-L2, M03-LA | PENDING_DEPENDENCIES |
| M05-B | DM1 | M04-B2 | IN_PROGRESS_ORIGINAL_SCOPE_TARGET_PINNED_RELATION_EXACT_CAL_DEV_BRIDGE_PASS_PRODUCT_Q_PENDING |
| M05-L | DM2 | M04-L2, M03-LA | PENDING_DEPENDENCIES |
| M04-QB | DM1 | M05-B | IN_PROGRESS_ORIGINAL_SIMULATOR_PASS_ACTUAL_BUSINESS_WITNESS_BLOCKED |
| M04-QL | DM2 | M05-L | PENDING_DEPENDENCIES |
| M06-B | DM1 | M04-QB | PENDING_DEPENDENCIES |
| M06-L | DM2 | M04-QL | PENDING_DEPENDENCIES |
| M07 | INTEGRATION | M06-B, M06-L, M04-X, M04-C, M04-T, BR05, LR05, ER06V, D1-12 | PENDING_DEPENDENCIES |
| BR01 | DM1 | M01-R | COMPLETE_SCOPED_TECHNOLOGY_OPTIONS |
| BR02 | DM1 | BR01, M01-B0 | COMPLETE_SCOPED_CONTRACTS_REGISTERED_REFERENCE_PENDING |
| BR03D | DM1 | BR02 | COMPLETE_SCOPED_INDEPENDENT_REFERENCE |
| BR03I | DM1 | BR02 | COMPLETE_SCOPED_CPU_MODEL_IMPLEMENTATIONS_AND_TECHNICAL_FIXTURE |
| BR04A | DM1 | BR03D, BR03I | COMPLETE_SCOPED_DEVELOPMENT_AND_BOUNDED_CURVE |
| BR04B | DM1 | BR03D, BR03I | COMPLETE_SCOPED_MEDIATED_DEVELOPMENT_EVIDENCE |
| BR05 | DM1 | BR04A, BR04B | COMPLETE_SCOPED_PORTFOLIO_AND_EXECUTABLE_WORKFLOW_TEMPLATE |
| LR01 | DM2 | M01-R | COMPLETE_SCOPED_PINNED_OPTION_MATRIX |
| LR02 | DM2 | LR01, M01-L2 | COMPLETE_SCOPED_CONTRACT_REGISTERED_REFERENCE_AND_IMPLEMENTATION_PENDING |
| LR03D | DM2 | LR02 | COMPLETE_SCOPED_OWNER_AUTHORIZED_FROZEN_RESEARCH_REFERENCE |
| LR03I | DM2 | LR02 | COMPLETE_SCOPED_TECHNICAL_IMPLEMENTATION_FORMAL_REFERENCE_PENDING |
| LR04A | DM2 | LR03D, LR03I | COMPLETE_SCOPED_ACTUAL_MATCHED_DEV_NEGATIVE_QUALITY_CAUSAL_RECIPE_READY |
| LR04B | DM2 | LR04A | IN_PROGRESS_ACTUAL_QWEN_INTERNAL_LORA_NEGATIVE_INCREMENTAL_QUALITY |
| LR05 | DM2 | LR04B | PENDING_DEPENDENCIES |
| ER01 | DM3 | M01-R | IN_PROGRESS_PUBLIC_VERSION_PRICE_METADATA |
| ER02 | DM3 | ER01 | PENDING_DEPENDENCIES |
| ER03D | DM3 | ER02 | PENDING_DEPENDENCIES |
| ER03I | DM3 | ER02 | PENDING_DEPENDENCIES |
| ER04T | DM3 | ER03D, ER03I | PENDING_DEPENDENCIES |
| ER04D | DM3 | ER03D, ER03I | PENDING_DEPENDENCIES |
| ER04F | DM3 | ER03D, ER03I | PENDING_DEPENDENCIES |
| ER05 | DM3 | ER04T, ER04D, ER04F | PENDING_DEPENDENCIES |
| ER06Q | DM3 | ER05 | PENDING_DEPENDENCIES |
| ER06V | DM3 | ER06Q | PENDING_DEPENDENCIES |
| D1-01 | DM1 | BR01, BR02, M01-B0 | COMPLETE_SCOPED_PATTERN_AND_ASSET_MAP |
| D1-02 | DM1 | BR01 | COMPLETE_SCOPED_TECHNOLOGY_REGISTER |
| D1-03 | DM1 | D1-01, D1-02 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-04 | DM1 | D1-03, BR03I | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-05 | DM1 | D1-03, BR03D | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F01 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F02 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F03 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F04 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F05 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F06 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F07 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-F08 | DM1 | D1-04, D1-05 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-07 | DM1 | D1-F01, D1-F02, D1-F03, D1-F04, D1-F05, D1-F06, D1-F07, D1-F08 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-08 | DM1 | D1-07 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-09 | DM1 | D1-07 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-10 | DM1 | D1-07, D1-08, D1-09 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-11 | DM1 | D1-10 | COMPLETE_SCOPED_RESEARCH_OWNER_APPROVED_COMPATIBILITY |
| D1-12 | DM1 | D1-11 | COMPLETE_SCOPED_INDEPENDENT_RESEARCH_ACCEPTANCE |

## 实际静态核对
16/16 PASS. Scope/quality/训练未新增；设计验证不代表独立验收。
