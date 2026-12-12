# DomainHarness 0.11.10 Task DAG R5 — review candidate
STATUS=CANDIDATE_P1_DELTA_BUILDER_CHECKED_NOT_ACTIVE
OWNER_DIRECTION=#1847 / 815c765865400153149657a70165986d751cf46d
ACTIVE_R4_HEAD=815c765865400153149657a70165986d751cf46d
R4_ACTIVE_DAG_UNCHANGED=YES
REVIEW_REQUIRED=INDEPENDENT_DELTA_AND_OWNER_CONFIRMATION

## Scope and execution
Unified method, independent role flows. Evaluate applicability boundaries, not one global winner. 49 nodes / 74 static edges, original 25/25 nodes, 36/36 edges, 26/26 historical mappings, 11 scoped completed nodes retained. Added 24 distinct task nodes: DM1 7, DM2 7, DM3 10. No new runtime or SDK ML dependency; native first. R5 candidate only. R4 remains the active execution baseline until admission. Existing exact independent reference, original Catalog/Workshop, 10 shadow/96 test, third distinct config, real DM2 tool witness, language/retention and R4 gates unchanged. No unqualified adoption/release. New external invocation remains subject to explicit authorization, data minimization and budget.

## Role flows
```mermaid
graph TD
 R[M01-R inherited] --> BR01 --> BR02
 BR02 --> BR03D --> BR04A --> BR05
 BR02 --> BR03I --> BR04A
 BR03D --> BR04B --> BR05
 BR03I --> BR04B
 R --> LR01 --> LR02
 LR02 --> LR03D --> LR04A --> LR04B --> LR05
 LR02 --> LR03I --> LR04A
 R --> ER01 --> ER02
 ER02 --> ER03D
 ER02 --> ER03I
 ER03D --> ER04T --> ER05
 ER03I --> ER04T
 ER03D --> ER04D --> ER05
 ER03I --> ER04D
 ER03D --> ER04F --> ER05
 ER03I --> ER04F
 ER05 --> ER06Q --> ER06V
 BR05 --> M07
 LR05 --> M07
 ER06V --> M07
 R4[R4 actual witnesses and qualification/adoption chain] --> M07
```
Diagram summarizes new task flows only; exact dependencies in candidate JSON, including inherited M01-B0/M01-L2. Conditional consumed-asset gates are not global static edges. Old R4 candidate/adoption chain still independently progresses per unchanged scope; new/changed portfolio scope requires exact applicable artifact before qualification. C is mixed input, not DM3; X is actual cross-role consumption, not E research.

## Added tasks
| ID | Role | Dependencies | Deliverable | Exit evidence | Resource |
|---|---|---|---|---|---|
| BR01 | DM1 | M01-R | 结构化技术选项、实现和适用假设 | 复用28/961参数与DM0；按实际能力检索论文、库、许可证/版本/依赖/资源，记录统计/树/MLP/集合/图/优化/序贯可执行候选；先低成本筛选，复杂选项按证据追加。形成每个场景待检验假设及最小实验矩阵，不以论文结论代本领域结果。 | ChatGPT/CPU |
| BR02 | DM1 | BR01, M01-B0 | 代表性多场景任务与评价合同 | 复用Workshop，覆盖状态识别/预测、库存/资源选择、关系/知识、排程、工具选择、取证；可合并互补场景为3–6个可执行合同但须说明能力覆盖、不可替代的差异和未覆盖；优先真实高频残余，native充分的任务不强制学习。固定可见状态、合法候选、效用/硬约束、泛化、资源及可证伪假设；新 scope 与原 witness crosswalk、独立封存要求。 | ChatGPT/CPU |
| BR03D | DM1 | BR02 | 模拟器、可核定结构化数据及独立参考 | 复用formal-tools/现有SDK/SQLite/Graph/solver，先最小可执行生成器；分离可见状态/真值/实际工具反馈/Oracle；按场景族、实体、关系、seed隔离 train/cal/dev/test；独立作者预先封存新增范围和门槛。首档约千级独立情境按能力/成本调整，避免随机变体泄漏；原M02-B不改；未封存不得正式训练。 | CPU; independent reference author |
| BR03I | DM1 | BR02 | 基础与结构化候选实现/训练推理适配 | 实际可运行DM0、统计/线性、树、MLP及候选评分；对关系/集合/序贯/优化真实需求准备最小实现；专用ML依赖留在Ext/研究实现，SDK不新增专用runtime。仅技术fixture允许在新参考封存前运行。版本、许可、可重载及CPU资源测量。 | CPU; specialist optional |
| BR04A | DM1 | BR03D, BR03I | 表格/基础预测与排序多方案对比 | 实际训练/开发执行，按同一scope/数据/预算比较native、统计/树/MLP等；指标含业务效用/约束、校准、覆盖、泛化、时间/内存；使用cal选型、dev验证，不读独立test；不同训练量作有界学习曲线，保存正负证据和模型产物。 | CPU first |
| BR04B | DM1 | BR03D, BR03I | 集合/关系/优化/序贯策略及组合对比 | 实际选用与合同匹配的多路线：共享候选评分/集合、关系特征/GNN、预测+solver、模仿/有界序贯；与可比原生与简单方案同条件执行，改变工具结果/关系/候选规模并测真实业务影响；native guard权威，分开model-only/assisted。仅证据驱动增加复杂度，记录不适用/负结果，不要求全排列。 | CPU first; V100 only if justified |
| BR05 | DM1 | BR04A, BR04B | 结构化方案库、选择规则、可执行自主训练/部署模板 | 聚合 scope-bound 方案profile，保留多个有差异化收益的候选、负结果及边界；专用/共享/组合按证据对比；至少实际多种技术及代表性任务实验，未达门槛不进入合格资产。形成普通Workflow参考实现和可执行模板；新增范围进入M05-B/QB/M06-B适用资格链，原scope可独立走原链。 | ChatGPT/CPU |
| LR01 | DM2 | M01-R | 基模/知识/适配/部署技术选项 | 复用R14元数据/tokenizer、R01–R15.2、Olmicro技术与负结果；检索可训练Few-B候选、base/instruct、语言与结构化能力、许可/算子/资源；先元数据和廉价筛选，至少两个有差异化依据的候选路线（不同基模或适配组合），不强制下载/微调每个。 | ChatGPT/CPU |
| LR02 | DM2 | LR01, M01-L2 | 领域能力及多方案评价合同 | 保留Catalog真实工具任务和原业务合同，按领域知识/流程/残余意图/动态内容/ASK/实际工具反馈划分必要范围；固定相同合法工具、预算、native/base/tuned对照、事实/算术/语言/保持及独立参考，区分可确定性绑定与残余语义。新语义需受影响独立封存，不以新任务代替原必需witness。 | ChatGPT/CPU |
| LR03D | DM2 | LR02 | 领域、流程、知识、工具轨迹与新范围独立参考 | 优先原M02-L2封存和train-only staged资产；新增语义/紧凑投影需明确scope变化，独立作者核定受影响参考/门槛；新旧语义/语言保持和split隔离，模型提议与实际工具结果分阶段。缅语由既有M02-LA/M03-LA单列，教师数据仅已授权且核定产物；不改原test。 | CPU; independent reference author |
| LR03I | DM2 | LR02 | 候选基模及必要知识/训练/工具适配实现 | 复用已有Few-B权重与运行证据；实际代表基模/适配器可行性（load/finite gradient/actual update/reload/generation），原生知识检索、精确绑定和权威计算、grounded结果校验；技术fixture与正式业务训练明确区分；不强制全部模型下载或内部层适配。 | V100 lease or CPU for prep |
| LR04A | DM2 | LR03D, LR03I | 多路线同任务低成本实际基线及失败归因 | 用实际生成、原生guard与真实工具执行，比较native-only、至少两个适用基模/上下文/适配路线；复用rank16 0/16必要门槛负证据，不重跑原失败配方。分意图、完整调用、结果消费、事实/语言与资源；开发选择有因果依据的下一适配，不看独立test。 | CPU/V100 coordinated |
| LR04B | DM2 | LR04A | 针对性训练、知识/流程/语言及实际业务对比 | 按实际缺口选择紧凑语义SFT、LoRA/内部层适配、检索、CPT、蒸馏或组合；实际更新/重载并与低成本基线同scope对比；保留原M04-L2必须的真实DM2提议→原生绑定→实际工具→DM2消费→可验证内容，零未授权效果。新语言/保持仍由M03-LA与对应独立参考证明；无法达标记阻塞，不能以loss/JSON代替业务质量。 | V100 lease; CPU prep |
| LR05 | DM2 | LR04B | Few-B多方案适用边界、可执行建设/部署模板 | 记录多个基模/适配/知识工具组合的适用条件、质量、语言、资源、失败与回退；保留差异化候选或证据支持的未达标结论，不强制一个checkpoint或每路线达标；语言scope需匹配M03-LA，不阻塞其他开发。新增范围经M05-L/QL/M06-L精确资格链；原scope仍须通过原门槛。 | ChatGPT/CPU |
| ER01 | DM3 | M01-R | 教师/诊断/灰度/兜底技术与服务选项 | 复用E01–E07等已适用证据，检索公开能力/接口/版本/许可/数据政策/费用、可验证性，按用途建候选矩阵；不指定唯一供应商，不自动接入或调用。公开文献及已获准历史证据仅按原scope引用。 | ChatGPT/public metadata; no provider invocation |
| ER02 | DM3 | ER01 | 四类用途独立任务合同和授权边界 | 教师、进化诊断、灰度、必要兜底分别定义真实剩余任务、native comparator、评价与预算、输入投影/数据权限/服务版本、何时不需要。独立研究不依赖DM1/DM2全完成；对实际反馈只绑定明确scope。禁止用多模型一致代独立真值。 | ChatGPT/CPU |
| ER03D | DM3 | ER02 | 专项数据与独立评价参考 | 对实际拟验证用途构建合规输入/可验证参考、事实/归因/内容标准，训练候选与独立测试隔离；教师输出仅候选，独立核定与许可绑定后才能发布给学生任务；无外部授权则使用本地/公开/已有证据准备，不虚构真实服务成绩。 | CPU; independent reference author |
| ER03I | DM3 | ER02 | 可选服务调用及评估适配、预算/guard | 复用普通Element/Function/已批准调用工具；最小投影、版本、授权、预算、超时/错误、真实执行证据；先本地fixture验证安全路径，不冒充provider quality；外部调用仅明确合法/必要/已授权时。 | CPU; conditional authorized provider |
| ER04T | DM3 | ER03D, ER03I | 教师与数据候选研究/可用数据产物 | 按用途实测候选生成质量、覆盖、独立核定成本；已授权实际调用或复用精确适用历史证据，否则标记未验证；经独立数据核定的具体训练产物可提前释放给B/L消费，不等ER05/ER06。学生训练收益由后续独立消费receipt回流，不作本节点前置。 | Conditional authorized provider; CPU verification |
| ER04D | DM3 | ER03D, ER03I | 进化分析与问题归因专项比较 | 从已存在的实际执行/失败轨迹或明确标注的模拟证据出发，比较问题归因和有界修改建议的独立验证结果；覆盖知识、规则、上下文、提示词、工具、模型、父子Workflow，实际改进消费另按授权。只在必要/授权时调用；无调用记录未验证，非provider合格。 | Conditional authorized provider; CPU verification |
| ER04F | DM3 | ER03D, ER03I | 灰度与必要兜底专项比较 | 分别测独立语义/事实正确性、剩余问题解决率、成本、延迟、失败安全及验证成本；优先ASK/native/合格DM1/DM2，确需时才调用已授权服务；真实服务成绩与故障注入分开。可记明条件性未调用/不适用，不能算实际provider通过。 | Conditional authorized provider; CPU verification |
| ER05 | DM3 | ER04T, ER04D, ER04F | 专项强模型来源选型资产及可执行评价/调用模板 | 按用途记录可比较真实证据、历史适用性、未验证/不可用、费用和替换条件；不以统一冠军或服务调用率为目标。实际差异化方案必须有可追溯证据；明确未获授权用途为NOT_VALIDATED，不伪造合格。教师实际学生收益可在获得消费receipt后补充，非先前产物释放条件。 | ChatGPT/CPU |
| ER06Q | DM3 | ER05 | 按实际用途的精确独立能力与权限核定 | 只有拟消费且有实际足够证据的具体外部服务/版本/投影/任务/预算/guard按scope独立核定；未获授权或不必要保留有依据的NOT_APPLICABLE或BLOCKED_NOT_VALIDATED，非成功资格。新增必需范围无法验证须Owner裁决，不改变原R4条件性外部调用原则。 | Independent reviewer; conditional provider |
| ER06V | DM3 | ER06Q | 实际授权消费或条件性未消费处置 | 仅匹配精确独立资格、现有授权和预算的用途可消费，保留实际结果/反馈/安全失败/版本；教师数据可以先经独立数据seal和权限进入指定学生任务，不等待本研究流最终完成（不等同外部服务生产采用）。无必要/无授权给条件性处置，未验证不得宣称provider合格；若原必要业务scope依赖DM3且缺资格则该scope阻塞。 | Conditional authorized provider/CPU |

## Existing task preservation
All original R4 nodes and static edges remain. M03-B1 minimum parameter hypothesis clarified (not forced); M05-B/L receives conditional new portfolio-scope artifact requirement; M04-X clarifies actual E consumption; M07 adds portfolio and E conditional disposition evidence. Original gates remain unchanged as objects; added gatePolicy.r5Portfolio describes exact identities and conditions. No old qualification or completion upgraded. Original completed=M01-R, M01-B0, M01-L2, M03-B0, M02-B, M02-L2, M03-B1, M03-LP, M04-B1, M03-L2, M03-B2. Actual existing ready=M04-B2, M04-L2, M02-LA. Candidate ready after admission=M02-LA, M04-B2, M04-L2, BR01, LR01, ER01. No R5 execution ready before admission.

## Adversarial review summary
Builder structural and synthetic policy predicates 47/47 pass; see record. Independent review of the changed graph/contract remains necessary, not a repeat of accepted R4. Initial primary-source references in `r5-initial-option-sources.md`, not completed node research. All actual experiments/independent tests/calls remain unperformed in R5.

## DM3 conditional task resolution (adversarial refinement)
ER04T/D/F, ER05, ER06Q/V can resolve actual applicable work plus explicit optional or not-needed dispositions. `DONE_DISPOSITION_SCOPED` is task disposition only; `NOT_VALIDATED` capability stays nonqualified and cannot authorize provider/teacher consumption. Unknown or required scope missing qualification/authority/evidence is blocked; M07 cannot pass a missing required scope. This prevents an optional service restriction from becoming an accidental global barrier without relaxing hard quality or data authority. See `gatePolicy.r5Portfolio.dm3ConditionalDispositions.taskCompletionContract`.

## R5-P1 delta — exact scope substeps and teacher benefit closure
Independent review #1847/7444278735 returned REVISE_REQUIRED (P0=0, P1=2, P2=0). Preserve 49 nodes/74 static edges and R4 obligations. Static edges govern aggregate closure; per-scope execution uses registered applicable predecessor receipts, verified exact contract/reference/candidate/stage artifact, with explicit nonapplicability reason and fail-closed unknown. BR05 can emit a basic-scope receipt before unrelated BR04B; ER05→ER06Q→ER06V can progress for an applicable purpose while other required purposes are blocked. New B/L scope M05 requires its portfolio and equivalent actual development evidence; old M04-B2/M04-L2/M03-LA remain hard obligations for original scopes and M07. Affected original witness successor requires Owner approval and independently sealed affected reference. Applicable language/retention evidence remains required. Dev/shadow inputs never count as adopted consumption. Development receipt has no fabricated runtime representation; pin actual representation before Q; change requires affected evidence and requalification. Aggregate M07 cannot close if any required original/new scope is blocked.
Teacher ER04T releases only independently sealed authorized train-only data, never waits for student outcomes. Actual consuming B/L records exact asset, approval, split, recipe, candidate, training receipt and predeclared matched no-teacher/native-data comparator; actual outcome and independently reviewed attributable benefit/cost/data efficiency required to claim teacher usefulness. Negative/unmeasured remains non-benefit; required missing benefit blocks M07 absent explicit Owner scope decision; unconsumed data needs no experiment. ER05/M07 reconcile every consumed asset, no backward dependency. See JSON gatePolicy.r5Portfolio.scopedReadiness and teacherBenefitClosure. 51/51 new builder design predicates pass; not actual scheduler/provider/model evidence. R5 remains inactive pending targeted independent delta and Owner confirmation.

Stage receipt refinement: Q requires actual pinned deployment/service representation and typed predecessor receipt; dev-only is not Q, optional no-use can propagate only its own nonqualification disposition. Six additional design predicates cover these cases.
