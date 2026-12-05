# DomainHarness 0.11.10 — Task DAG v3 (#1847)
STATUS=OWNER_DIRECTED_RESEARCH_SCOPE_DAG_REVISED
PR=#1855
PREDECESSOR=#1619
MODEL_QUALITY=NOT_QUALIFIED
NEXT=P0_M01-B0
RELEASE=DEFERRED

## 版本最高目标与实施原则（Owner 重申，2026-12-05）
**0.11.10 的目标不是选择一个最强的通用模型，也不是只交付一个微调后的模型，而是研究并验证如何为具体领域生成最适合、能力尽可能强的领域模型，最终形成可复用、可执行、可迁移的模型建设方法、模板、工具和经验。** “生成模型”包括从零训练、选择已有基模、语言扩展、领域知识与流程训练、结构改造、工具使用、蒸馏、评价、优化、部署及实际业务消费；根据领域需求和资源选择其中必要的环节，不要求所有模型使用同一套训练配方。DM1 从小型自主训练开始，DM2 以合适的已有基模进行专项训练为主，DM3 为经过验证的教师/进化/灰度/兜底能力来源而非在线主力。最强以实际领域任务质量、可靠性、泛化和成本为准，不以通用排行榜或单个 checkpoint 为准。实际可用模型及业务消费仍是方法有效性的验证，不得以文档或训练技术成功替代模型质量。
**实施原则：优先复用之前的研究及有效成果，不重复研究。** 每个 DAG 节点实施前先盘点已有研究、论文/工具、代码、数据与独立参考、实验配置、模型资产、正负结果和经验方法；明确直接复用、适配复用、仅参考或确有缺口需新增研究的范围及依据。继承 .9/E08、V6 技术封存及 R01–R15.2 等可适用证据，并继续查阅项目内其他已有相关研究；保持精确版本/数据/任务语义/环境/评价边界。可直接复用的结果不重跑，可复用的工具不重写；仅对新目标、变化的前提、真实能力瓶颈或证据缺口执行最小必要增量研究。负结果也复用，不能无依据重复旧实验；不能将文本意图研究直接视为结构化决策或动态内容能力合格，不得复用不匹配标签或污染独立测试。若已有确定性 Workflow/规则/求解器足够，不新增模型。将复用来源、适用性、实际增量、结果与方法论写入节点交付证据、training-experience.json（实际观察）、FOUNDATION_RESEARCH_METHOD.md（方法/提案分明）及 #1847；不增设泛化的审核流程或重复审批。保留 DAG v3 的依赖、优先级、独立参考与质量门槛、下一步 M01-B0 / 并行 M01-L2；不因原则补充重置进度，不强行关闭研究，不改变 .11/.12 或发布安排。


## 1. Continuity and governing scope
Preserve accepted .9 product 4caf08ac99cb22d79f4063510aa250bca7fe356b / CI3481 and demo/base bc63e7c3af5ddb78e3e88da24963a96751a51e42, #1854/7432639615, #1619/7433029523. Preserve original [DAG v1 and all original M01–M07 work](https://github.com/kaicreator-mm/domain-harness/blob/49a16dfad33c159fc315f5bd3072dc26d2591618/docs/product/DomainHarness_v0.11.10_TASK_DAG.md), original V6 technical seal, #1847/7433727787 independent product reference and successor train-only seals #1847/7435156231,7437216992. No scope weakening, no repeat of accepted evidence. Original .11/.12 successor stages unchanged, no release until .11.x Owner authorization. This is implementation planning, not independent admission/acceptance. Earlier initial-only Laya/<500M and two-language candidate restrictions are historical; superseded by owner research expansion below. The existing model task/quality contracts remain unchanged for those witnesses.

Core outcome: reusable evidence-driven methods, templates and actual executable workflows for selecting a foundation (or training from scratch), adapting languages/domain semantics and constructing the strongest practical domain model under explicit task and resource constraints. Not a universal winning checkpoint, not a deadline-driven model adoption. Research recent trainable bases below 10B for language/semantic tasks, ability to learn new languages rather than native Burmese filter; prioritize typed decision conversion. Domain App already receives structured intents from UI/Recognizer/Validator where available. Model roles: DM1 small structured residual decision model (B, first priority), DM2 few-B domain workhorse (L; optional mixed input C), DM3 exceptional approved external strong LLM for teacher/evolution/gray/fallback. A/B/C is input representation, not runtime role. Deterministic Workflow/state machine/rules/solver remain default where sufficient. See DOMAIN_MODEL_ROLE_ARCHITECTURE.md. DM2 dynamic content and residual intent require actual task/quality witnesses distinct from earlier semantic classification. DM3 is not ordinary online workhorse; provider calls conditional, no new SDK runtime or successor evolution scope. A 100K–1M from-scratch candidate is the first learned B witness, not a minimum; deterministic and smaller baselines first. Knowledge relevance/use, typed tool selection and result-dependent multi-step decisions are mandatory research questions for the first B witness where genuine task exists. No learned duplicate of known selection, arithmetic or fully sufficient rule/solver. If no actual task in existing two witnesses, choose a justified other domain or explicitly scoped simulator and document why; do not invent unnecessary calls.

## 2. Original lifecycle retained
| Original stage | Current implementation relationship |
|---|---|
| M01 decision contract/profile | M01-L; M01-B0/B1; M01-L2; actual task and eligible semantics first |
| M02 evidence/labels/split | M02-L, M02-B, M02-LA, M02-L2; independent sources, immutable data/reference |
| M03 actual training/workflow | M03-L0/L1/LA, M03-B0/B1/B2, M03-C, M03-L2; actual run, reload, resource receipt |
| M04 evaluation/quality | M04-B1/B2/L/C/L2/X/T; original quality gates for L unchanged; new B reference and metrics independently fixed before formal evaluation |
| M05 model asset and deployment | M05; previous asset/Q8 tools retained; quantization if target needs, actual same-checkpoint comparison |
| M06 adoption lifecycle | M06; baseline/reject/fallback and authorization, no unqualified model adoption |
| M07 actual use and reusable methods | M07; actual business result, transfer, feedback, cumulative regression and independent acceptance |

Prior subnodes M01a/M01t, M02a/b/t, M03a/b/t, M04a/b/t, M05a/b/t, M06a/b/t, M07a/b/c/t retain their deliverables and evidence. They are grouped into successor nodes above rather than independently reopened. Existing compiler/runner/assessment/lifecycle code remains reusable; actual adoption/quality remains incomplete. Methodology identifiers M01–M07 in FOUNDATION_RESEARCH_METHOD.md are separate from task DAG identifiers.

## 3. Authoritative dependency table
| Node | Depends | State | Priority | Deliverable |
|---|---|---|---|---|
| M01-L | accepted .9 | OBSERVED_SCOPED | P0 | 原语义决策契约、两业务及训练工具基线；复用原 M01a/M01t |
| M02-L | M01-L | SEALED_SCOPED | P0 | 原 EN/ZH 训练、校准、验证及独立参考；保留 R3/R9 后继 train-only 封存 |
| M03-L0 | M01-L, M02-L | OBSERVED_SCOPED | P0 | R01–R15.2 实际训练、评估、基模预检、Olmicro D1/D2 及部分微调证据；不重复 |
| M01-B0 | accepted .9 | READY | P0 | DM1 真实 Domain App 决策节点清单、无法充分预固化的结构化剩余任务、确定性基线及真实效用；B0/B5.0 |
| M01-B1 | M01-B0 | PENDING | P0 | 固定结构化决策契约：知识/工具输入输出、候选与绑定、预算、ASK/STOP、状态与真实业务效用；B1/B5.1 |
| M02-B | M01-B1 | PENDING | P0 | 结构化轨迹生成/采集、独立参考封存、train/cal/dev/test 家族与来源分割；不复用删除语义字段后的旧标签 |
| M03-B0 | M01-B1 | PENDING | P0 | 确定性规则/求解器、线性/MLP 小基线、特征与掩码、训练/reload 机制；可与 M02-B 并行，未封存数据不得训练正式候选 |
| M03-B1 | M02-B, M03-B0 | PENDING | P0 | DM1 首个 100K–1M 自主训练共享候选评分模型；知识/工具描述编码、参数绑定；实际训练和模型导出；更小基线、按证据扩大至百M以内 |
| M04-B1 | M03-B1 | PENDING | P0 | 知识消融与反事实、工具选择/绑定、模型-only 与 assisted、顺序/掩码、ASK；固定开发集比较效用/成本和确定性基线 |
| M03-B2 | M04-B1 | PENDING | P0 | 实际普通 Workflow 中的有界多步读工具执行、结果驱动下一步、STOP/ASK；现有模型足够则不新增架构 |
| M04-B2 | M03-B2 | PENDING | P0 | 同起点不同知识/工具结果的闭环反事实、无效调用/多余调用、终止预算、真实结果及原生守卫；有需要才扩大参数 |
| M03-L1 | M03-L0 | READY_BOUNDED | P1 | 延续 Olmicro 表示/优化诊断、合理宽范围适配；Qwen3.5-0.8B typed preflight、D1/D2/prefix-cache；按证据选择，不全网格 |
| M02-LA | M01-L | READY_PARALLEL | P1 | 许可可追踪的新语言训练语料和独立原生参考，首个缅语适配、EN/ZH retention；后续语言按需；A0–A6 |
| M03-LA | M02-LA, M03-L0 | PENDING | P1 | 直接任务适配 vs language CPT，按证据词表扩展/中间 checkpoint；实际训练、语言保持与类型决策评价 |
| M04-L | M03-L1, M03-LA | PENDING | P1 | DM2 基模选型/语言扩展/类型改造方法证据；保留 R 系列，非动态内容能力验收 |
| M03-C | M04-B2, M03-L0 | CONDITIONAL | P1 | 真实 mixed-input 需求成立才做结构化+语义混合，同信息 typed/serialized/mixed 对照；若无需要记录不适用 |
| M04-C | M03-C | CONDITIONAL | P1 | 混合模型收益/成本/边界，或记录不适用；不以无实际价值的实验阻塞主线 |
| M01-L2 | M01-L | READY_PARALLEL | P0 | DM2 实际动态内容及残余语言任务清单/契约，确定性边界、知识/流程上下文、验证及真实业务价值 |
| M02-L2 | M01-L2 | PENDING | P0 | DM2 独立参考、动态内容及残余意图训练数据与来源/家族分割，教师输出仅候选 |
| M03-L2 | M02-L2, M03-L0 | PENDING | P0 | 选择合适已有基模，实际领域训练/微调、模型重载、结构化输出与动态内容处理；复用 L/LA 证据，不强制全候选 |
| M04-L2 | M03-L2 | PENDING | P0 | DM2 独立评价：动态内容正确性、知识/流程理解、残余意图、验证/拒答、成本及实际业务消费；不以原语义分类代替 |
| M04-X | M04-B2, M04-L2 | PENDING | P0 | 实际 scoped 多角色协作与分流验证；DM3 按需/许可教师、灰度与兜底，服务不可用安全降级；分别记录实际和未验证外部能力，不强制外部调用 |
| M04-T | M04-B2, M04-L, M04-C, M04-X | PENDING | P0 | 跨领域复用见证、相同选型/训练模板可在新契约使用，独立评价与候选资格，收束条件由实际证据和 Owner 决定 |
| M05 | M04-T | PENDING | P0 | 按目标平台模型资产、原模型/适配器/独立决策资产 lineage，实际导出和必要量化/部署比较；复用原 M05a/b/t |
| M06 | M05 | PENDING | P0 | 独立 Evolution Workflow 管理模型，授权采用或明确拒绝；未合格模型不得部署；复用原 M06a/b/t |
| M07 | M06 | PENDING | P0 | 实际业务消费/反馈、模板经验迁移、受影响累计回归、exact CI 和独立最终验收；复用原 M07a/b/c/t，暂不发布 |

Dependency table and machine-readable DomainHarness_v0.11.10_TASK_DAG.json share same nodes; checked unique IDs, all edges resolve and acyclic topological order. OBSERVED_SCOPED/SEALED_SCOPED permit reuse of exact evidence only; do not imply whole M-stage or model quality complete. CONDITIONAL must explicitly resolve with actual evidence or scoped NOT_APPLICABLE, never silently omit. For M04-L, satisfy bounded language research objectives by actual evidence and record which optional experiments are not justified; not all proposed models/parameter bands are mandatory. M04-T/M05/M06/M07 final closure is not the next work and cannot be forced by arbitrary deadline. If no model qualified, record NOT_QUALIFIED and precise unmet condition, preserve baseline; do not claim M07 actual adopted consumption completed.

## 4. Execution policy and quality
- Start M01-B0 first: inspect actual Catalog/Workshop/other candidate decision nodes and tools; derive task from remaining uncertain or expensive decision, quantify deterministic comparator and measurable business utility. Select first real B task and record scope/provenance. Then M01-B1. No formal B candidate training before M02-B independent reference and M03-B0 actual baseline/feasibility. Independent reference author must not be implementation author. No new mandatory independent architecture review before every experiment; use targeted independent data/reference and eventual quality/acceptance at real gates.
- M01-L2 actual workhorse task inventory (P0 parallel), M02-LA data/corpus preparation and M03-L1 cheap diagnostic work may proceed in parallel if independent of B task and actual resources permit. Do not replace P0 B with opportunistic L model sweep. S0–S7, A0–A6, D0–D4/T0–T4, B0–B5 and R14–R19 are subordinate research plans within the nodes, not competing task DAGs. R01–R15.2 historical evidence retained, R15.2 negative quality result not re-run; R15.3/4/R15-C/R16–R19 pending or conditional under L/C as relevant.
- DM2 role: M01-L2 selects real dynamic-content and residual-intent task, M02-L2 fixes reference and data, M03-L2 actual pretrained-base adaptation, M04-L2 actual quality and business witness. Do not mistake R01–R15.2 semantic classification for content generation. Retain all original seals. DM3 cross-role witness M04-X: actual task routing, low external dependence, conditional permitted external calls, native guard and safe unavailable behavior. No forced API call, no unapproved data transfer, no unverified teacher labels, no effect authority or full .11/.12 evolution implementation. Record actual scope and gaps.
- B data: decision-time typed state, actually visible knowledge and eligible tool descriptors, no target/hidden result/future facts as inputs, tool results only next state. Group by family/source; sealed references and metrics before evaluation; cal/dev for development, independent test held out from implementation. Deterministic comparator, utility/regret, coverage/accepted error, abstention, candidate order, knowledge sensitivity, actual invocation/binding, result-dependent next step, cost/termination and guard behavior. Compare raw model vs assisted pipeline; no model authority to execute effects. If reference utility admits multiple valid plans, measure utility not exact trace imitation. New structured quality thresholds must be independently fixed for actual task, not retrospectively tuned. Existing EN/ZH reference and thresholds unchanged.
- First B model budget 100K–1M total including encoders/heads, compare tiny/simple baseline even below range, only expand after diagnosis (not fixed sequence of size sweeps). Single-step before multi-step, no invented tool authority or custom execution runtime; existing Element/Function and Workflow validate/bind/invoke and own state, budget, effects, confirmation. Use native rules/solver whenever sufficient.
- Actual specialist execution V100 persistent workspace, aliyun-sg SSH transport only per #1847/7434245400; check current GPU occupancy, do not interrupt other workloads. CPU on V100 for small models when appropriate. No new SDK/Ext unless demonstrated generic gap; Business owns model semantics and features; professional backend external. No independent test leakage, no release.
- Every execution round starts by reading this DAG and latest #1847 receipts. Choose ready node by dependencies and P0/P1; before implementation check common/core utility and avoid marginal cases. Execute actual implementation/experiment, record exact source/data/weight/receipts, test, measure, analyze failure or applicability. Update node status and evidence pointer in this DAG and JSON for material transitions, update training-experience.json (actual observations only) and FOUNDATION_RESEARCH_METHOD.md (tested methods versus proposals), post succinct version issue receipt. When new analysis changes scope/dependency, revise DAG first and preserve old valid evidence. No repeated reviews instead of implementation; no automatic closure without actual quality.
 
## 5. Current frontier
- M01-B0 READY/P0 — next implementation task, not model training yet.
- M01-L2 READY_PARALLEL/P0 — identify actual domain workhorse dynamic-content and residual-intent contract; no new training until referenced data.
- M02-LA READY_PARALLEL/P1 — prepare native language train/reference corpus without accessing original independent-test labels.
- M03-L1 READY_BOUNDED/P1 — diagnose existing semantic model, only motivated experiments after resource check.
- No B task admitted, no structured dataset sealed, no 100K–1M model trained. M04–M07 not qualified or complete. CI for current plan unverified.

## 6. Role refinement history
Previous [DAG v2](https://github.com/kaicreator-mm/domain-harness/blob/2674e161f749e2ee7c2f522e0dafbfe24881a066/docs/product/DomainHarness_v0.11.10_TASK_DAG.md) retained. Three model responsibilities refine, not replace, the existing DAG. Current M01-B0 remains next. All five new nodes are planning only; no actual DM1/DM2/DM3 qualification or new provider admission. Role names DM1/DM2/DM3 avoid confusion with earlier QA L1/L2.
