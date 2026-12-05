# Domain-Harness 0.11.10 — Task DAG R5.1 DM1 redesign (candidate)

STATUS=DESIGN_CANDIDATE_NOT_ACTIVE
BASE=5a355f9ea61c9029c94d89eb4f5c44d55614d2bf
PR=#1855 · Master #1847 · DM1 #1856

## Goal
DM1 is a structured-only engineering capability system for generating domain models, not a competition for one best model. DM0 deterministic workflow/state machine/rule/query/solver first. Research completion is not product qualification. Preserve all 49 existing nodes and 74 edges; preserve the 14/17 DM1 and 20/49 version scoped completions, reference seals and all gates. Add 19 nodes and one additional M07 join. DM2/DM3 untouched. Keep original qualification in parallel per scope, not dependent on the expanded research portfolio.

## Execution tasks
| Node | Priority | Deliverable | Static dependencies |
|---|---|---|---|
| D1-01 | P0 | 决策模式与历史资产映射 | BR01, BR02, M01-B0 |
| D1-02 | P0 | 模型/训练技术选项及实现版本登记 | BR01 |
| D1-03 | P0 | 按决策模式×模型×训练配方预注册实验矩阵 | D1-01, D1-02 |
| D1-04 | P0 | 共用训练、评估及普通Workflow执行框架 | D1-03, BR03I |
| D1-05 | P0 | 按scope补齐模拟器、训练数据及独立参考 | D1-03, BR03D |
| D1-F01 | P0 | Linear/Logistic 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F02 | P0 | Decision Tree 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F03 | P0 | Random Forest 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F04 | P0 | GBDT 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F05 | P0 | MLP 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F06 | P0 | Deep Sets 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F07 | P0 | GRU/TCN 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-F08 | P0 | GNN 独立模型研究与实际训练/执行 | D1-04, D1-05 |
| D1-07 | P0 | 跨模型数据效率、泛化与资源适用边界 | D1-F01, D1-F02, D1-F03, D1-F04, D1-F05, D1-F06, D1-F07, D1-F08 |
| D1-08 | P1 | 缺口驱动P1有界扩展 | D1-07 |
| D1-09 | P1 | 反馈、模仿与增量训练能力验证 | D1-07 |
| D1-10 | P0 | 模型能力目录、适用矩阵和可执行方案库 | D1-07, D1-08, D1-09 |
| D1-11 | P0 | 新领域从零到模型的可复用生成验证 | D1-10 |
| D1-12 | P0 | DM1研究交付与累计能力验收 | D1-11 |

## First model batch — separate train and evaluate receipts per concrete route
| Node | Architecture | Decision patterns | Training recipes | Hypothesis / boundary | Control |
|---|---|---|---|---|---|
| D1-F01 | Linear/Logistic | 分类、连续预测、候选线性评分 | 监督、成本敏感 | 加性关系与特征交互对照；复用28参数、logistic、cost-linear；检查预测误差与业务成本不一致的情况 | 强统计/线性规则 |
| D1-F02 | Decision Tree | 分类、状态阈值、可解释规则 | 监督、成本敏感 | 非线性阈值与交互、规则提取、未见实体；独立树而非仅boost内部树 | 规则、Linear |
| D1-F03 | Random Forest | 表格分类/预测、噪声及特征交互 | 监督、成本敏感或加权样本 | 袋装树实际训练、样本效率、模型体积及不确定性校准；不把集成与单树混同 | 单树、统计、Linear |
| D1-F04 | GBDT | 表格预测、风险、排序/资源分配 | 监督、成本敏感、排序（适用时） | 复用cost-boost；核定是否真正属于所声明实现；高价值类别特征仅在真实机制有需要时比较CatBoost；预测+solver下游效用 | 统计、树、RF、native solver |
| D1-F05 | MLP | 多变量预测、候选评分与短策略 | 监督、成本敏感、模仿（适用时） | 复用961参数及BR04 A/B MLP；区分监督标签与成本目标；实际多变量交互、候选掩码、分布变化 | Linear、GBDT、native |
| D1-F06 | Deep Sets | 变长无序候选集合、集合间交互 | 共享评分、排序/成本敏感 | 复用pooled MLP；在集合整体上下文会改变正确行动的任务中比较独立评分与置换不变聚合，测大小变化与反序；旧局部属性负结果不得外推 | 逐项评分、MLP、native |
| D1-F07 | GRU/TCN | 时序状态、趋势、状态历史依赖 | 序列监督、预测+确定性行动 | 首选一条GRU及一条小TCN技术路线；另一条可在有界预筛后显式Owner调整研究范围，不以接口冒烟替代实际训练；对比历史窗口与无时序特征；按轨迹/时间切分 | 持久预测、滑窗Linear/GBDT |
| D1-F08 | GNN | 多实体关系、依赖图、拓扑变化 | 节点/边/图评分监督或排序 | 最小message passing；必须有多跳关系/拓扑影响决策的场景，与显式聚合/图查询对照；按图家族隔离，测试新拓扑；不在三属性局部relation重复刷分 | Graph查询、关系聚合、MLP |

## Execution contract
### D1-01 — 决策模式与历史资产映射
DP01分类、DP02预测、DP03排序、DP04资源分配、DP05时序、DP06关系图、DP07多步、DP08不确定性、DP09取证、DP10组合优化；按数据结构、决策时可见信息、约束、反馈和资源登记。逐一映射既有4新增scope及原Workshop、24路线、历史参考；标明缺口/证据级别、DM0优先。原witness不替换。；按modeCoverage登记DP01–10与实际证据/必要缺口，不外推整个模式。

### D1-02 — 模型/训练技术选项及实现版本登记
第一批8系列（GRU/TCN双路线），P1 Transformer、Bayesian、Policy/Value、Bandit、Neural+Solver/Search按缺口筛选；复用已核定资料，补充官方/论文来源、适用假设、版本/许可、CPU/内存、训练/导出/推理支持；不把文献或API smoke视为领域证据。

### D1-03 — 按决策模式×模型×训练配方预注册实验矩阵
每个P0系列至少一项实际训练及真实Workflow能力实验；每条GRU/TCN路线有独立收据。TM01监督、TM02成本敏感、TM03排序、TM04模仿、TM05模拟数据生成、TM06反馈、TM07离线RL、TM08蒸馏、TM09增量、TM10组合；区分优化目标、数据来源、学习范式及生命周期，允许组合不强做全积。先注册同scope强DM0、简单学习对照、必要/可选scope、原witness crosswalk、预算、收益/失败阈值、数据量档位、分布变化和停止规则；仅预注册合理组合。教师按原gate且不默认调用。；按r5_1ScopeOverlay注册新增不可变scope；modeCoverage预注册DP/TM覆盖行、数据来源/目标/更新方式/生命周期、对照和处置；必要锚点与8系列9路线均须实际证据或exact crosswalk，不做全排列。

### D1-04 — 共用训练、评估及普通Workflow执行框架
复用现有脚本/SDK；独立模型模块、recipe、typed dataset、seed、权重更新/导出/重载、校准、评价、资源测量与结果收据；训练器专业依赖在Ext或研究，Node22普通Workflow+native guard；对照相同起点、观测、预算、原生执行。技术fixture可先于正式数据seal；fixture不算能力。；逐scope/路线出具D1_IMPLEMENTATION，建设可复用训练导出评价入口、recipe registry/config schema及领域adapter。

### D1-05 — 按scope补齐模拟器、训练数据及独立参考
仅对新/变化能力缺口生成代表性结构化场景，优先非线性交互、序列历史依赖、全局集合交互、多跳图、目标/成本变化；复用旧sealed范围的exact crosswalk，不改旧seal。独立作者封存按场景/实体/图/时间族分隔train/cal/dev和独立研究测试；与产品Q holdout分离，不将真值/未来观测输入模型。逐scope释放封存收据，不等待其他scope；旧产品test不读、不调参。；独立D1_REFERENCE_SEAL绑定train/researchTest/threshold身份，原Q/旧seal不改。

### D1-F01 — Linear/Logistic 独立模型研究与实际训练/执行
目标：分类、连续预测、候选线性评分；训练配方：监督、成本敏感；验证：加性关系与特征交互对照；复用28参数、logistic、cost-linear；检查预测误差与业务成本不一致的情况；匹配对照：强统计/线性规则。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F02 — Decision Tree 独立模型研究与实际训练/执行
目标：分类、状态阈值、可解释规则；训练配方：监督、成本敏感；验证：非线性阈值与交互、规则提取、未见实体；独立树而非仅boost内部树；匹配对照：规则、Linear。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F03 — Random Forest 独立模型研究与实际训练/执行
目标：表格分类/预测、噪声及特征交互；训练配方：监督、成本敏感或加权样本；验证：袋装树实际训练、样本效率、模型体积及不确定性校准；不把集成与单树混同；匹配对照：单树、统计、Linear。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F04 — GBDT 独立模型研究与实际训练/执行
目标：表格预测、风险、排序/资源分配；训练配方：监督、成本敏感、排序（适用时）；验证：复用cost-boost；核定是否真正属于所声明实现；高价值类别特征仅在真实机制有需要时比较CatBoost；预测+solver下游效用；匹配对照：统计、树、RF、native solver。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F05 — MLP 独立模型研究与实际训练/执行
目标：多变量预测、候选评分与短策略；训练配方：监督、成本敏感、模仿（适用时）；验证：复用961参数及BR04 A/B MLP；区分监督标签与成本目标；实际多变量交互、候选掩码、分布变化；匹配对照：Linear、GBDT、native。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F06 — Deep Sets 独立模型研究与实际训练/执行
目标：变长无序候选集合、集合间交互；训练配方：共享评分、排序/成本敏感；验证：复用pooled MLP；在集合整体上下文会改变正确行动的任务中比较独立评分与置换不变聚合，测大小变化与反序；旧局部属性负结果不得外推；匹配对照：逐项评分、MLP、native。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F07 — GRU/TCN 独立模型研究与实际训练/执行
目标：时序状态、趋势、状态历史依赖；训练配方：序列监督、预测+确定性行动；验证：首选一条GRU及一条小TCN技术路线；另一条可在有界预筛后显式Owner调整研究范围，不以接口冒烟替代实际训练；对比历史窗口与无时序特征；按轨迹/时间切分；匹配对照：持久预测、滑窗Linear/GBDT。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-F08 — GNN 独立模型研究与实际训练/执行
目标：多实体关系、依赖图、拓扑变化；训练配方：节点/边/图评分监督或排序；验证：最小message passing；必须有多跳关系/拓扑影响决策的场景，与显式聚合/图查询对照；按图家族隔离，测试新拓扑；不在三属性局部relation重复刷分；匹配对照：Graph查询、关系聚合、MLP。按scope依次完成实现版本pin→独立数据seal/配方→实际fit/权重更新→产物导出重载→cal校准→dev普通Workflow实际执行和强对照→冻结后独立研究测试（不替代产品Q）→资源及数据量/泛化证据。既有完全匹配实际证据逐项复用，缺项补齐；模型-only与assisted分开；记录无效/不适用边界，不能因无正收益淘汰整个系列或用技术smoke充数。研究测试失败保留，不同新候选须新参考。不得未经Owner调整跳过该P0系列。；按r5_1ScopeOverlay及modeCoverage绑定实验行、DP/TM/配方、实际训练、Workflow及独立研究收据，未验证模式不计支持。

### D1-07 — 跨模型数据效率、泛化与资源适用边界
复用家族实验，不重跑全量；每系列有匹配数据量至少两档（历史半量可匹配复用）、至少一项代表性分布变化；报告样本/独立家族数、实际训练开销、模型大小、目标CPU p50/p95及隔离内存（不可测如实标记并阻塞相应资源声明）、业务损失、覆盖/ASK、硬约束、校准、泛化/工具反馈。分层不做跨scope总冠军排名。负结果、测量不确定性与未覆盖范围均保留。；核对DP/TM注册与实际收据，区分数据量诊断、运行反馈及反馈训练。

### D1-08 — 缺口驱动P1有界扩展
Transformer、Bayesian、Policy/Value、Bandit、Neural+Solver/Search逐项登记适用假设/已覆盖证据/是否必要；预测+solver已有结果可复用；必要的未覆盖能力执行实际训练及Workflow评估，按D1-03/04/05追加不可变scope并独立seal，不读旧test。可选无需实验须具体理由、NOT_VALIDATED，不宣称模型有效；不得无上限循环或用P1失败掩盖P0。；必要新增实验按overlay/modeCoverage封存、实际训练、普通Workflow及冻结独立研究测试；可选仅处置。

### D1-09 — 反馈、模仿与增量训练能力验证
选择真实存在反馈价值的代表性结构化任务，至少一组实际有/无反馈或增量对照，记录反馈来源/授权/数据版本/训练更新/旧能力保持及后续Workflow收益，负结果可完成研究；不强制在线RL或线上自学习。无反馈来源需Owner明确范围调整。教师资产按原gate实际消费闭环。；TM06/TM09必须实际消费授权反馈更新模型，保存更新/无反馈对照/旧能力保持/后续Workflow及独立研究；静态加行、运行时读取不可替代。

### D1-10 — 模型能力目录、适用矩阵和可执行方案库
每P0及实际P1路线交付实现/recipe/模型或可重训资产/数据与评估收据、正负边界、适用/不适用条件、资源区间、选择/组合建议。分开技术可运行、开发能力、独立研究能力、产品Q、采用；不要求每个研究模型有收益或产品Q。新选用scope须由BR05追加scope验证步骤按原producer/schema输出不可变portfolio receipt及exact identity，不覆盖原BR05记录；只在原M05-B/QB/M06-B通过后声称采用。；modeCoverage对账20个ID及必要实际行；交付generationTransfer实际可执行共用入口、registry/schema/flow及复现说明；BR05按overlay逐scope释放。

### D1-11 — 新领域从零到模型的可复用生成验证
至少两个具有不同决策特征的领域/Workflow配置实际走完模式识别→模型/recipe选择→数据生成/独立参考→训练→导出→普通Workflow验证→评价；至少一个非既有配置，清楚标真实业务数据/模拟；可选择DM0作为对照或业务方案，不强制两者都有learned正收益，但两次实际训练链和模型执行须存在。新领域研究不得替代原Catalog/Workshop/第三配置等硬witness；生产采用另走原资格链。；新scope训练前必须执行D1-03/04/05逐scope合同、实现与独立参考封存，不能以目录完成代替数据门。；按generationTransfer两不同决策特征领域消费同一冻结可执行核心/入口/registry/schema/flow，至少一新领域通过合同/配置/数据/recipe/adapter扩展；实际训练导出重载、普通Workflow结果消费、强对照及独立研究收据；通用修复后固定同一身份，两套手工脚本不可替代。

### D1-12 — DM1研究交付与累计能力验收
检查8系列/9具体路线及实际证据、必要P1与反馈实验、选型矩阵、复用代码与训练工具、新领域可重复执行、限制与方法论；核对历史14项限定完成和原17节点/所有原资格义务未降级。仅研究完成，不授权产品采用。M07需同时满足原所有依赖及本节点。；对账全部必要DP/TM实际行和负面/可选处置，核验两个精确域收据、共用可执行生成入口、真实消费及独立研究结果、复现说明及迁移经验更新模板。


## Scope and qualification
- **registration**: D1-03 immutable scopes including all original R5 gatePolicy.r5Portfolio.scopeRegistration fields; new scopes are additive and crosswalked, old scope identity unchanged
- **release**: D1-04 implementation and D1-05 independently sealed data exact receipts release corresponding family substeps; aggregates wait all required rows. Existing R5 M05-B/QB/M06-B scoped frontier does not wait D1 tasks.
- **evaluation**: Independent research test distinct from product qualification test; freeze recipe/runtime/metrics on cal/dev, independent controller executes locked new research set, only aggregate results shared. No iterative tuning on same test; negative outcomes are valid research, never qualify.
- **qualification**: If a new D1 scope is selected, D1-10 (or a completed per-family scope substep under the same validation contract) supplies evidence to a BR05 supplemental per-scope validation step. BR05 is the registered portfolio receipt producer under the unchanged R5 gate; emit a new immutable PORTFOLIO_DEVELOPMENT receipt with producer=BR05 only after validating exact applicable family experiment, independently sealed scope, strong comparator and all existing development identity fields. Historical BR05 receipts and original aggregate completion remain historical, not proof for new scopes. Register applicable predecessors and matching exact seals, apply existing M05-B/QB/M06-B and all R5 scoped gatePolicy; no replacement of original BR05 artifact or old witness, and no reuse of research test as product Q. For D1-11 novel scopes repeat the D1-03/04/05 scoped contract, implementation and independent data seal before actual training. No global D1-10 wait for a validated scope and no adoption prerequisite for research.
- **teacher**: All new family/feedback training using teacher assets inherits original teacherBenefitClosure; no additional external call authorization.
- **requiredResearch**: All eight P0 family tracks (nine concrete routes) require actual applicable train/run/eval or exact compatible reuse; only explicit Owner scope adjustment can remove mandatory route. P1 scope disposition allowed only if nonrequired with rationale; NOT_VALIDATED remains.
- **releaseSemantics**: D1-12 research completion only; original M07 aggregate still requires product adoption and actual witnesses; no release.

## Prior evidence migration (no rerun unless incompatible)
- BR01 technology sources, BR02 four scope contracts, BR03D exact independent reference, BR03I actual CPU routes. Existing sealed data and technical fixtures only count at the corresponding evidence level.
- BR04A nine trained candidates, four controls and 1,300 development trajectories; bounded half/full device and inventory curves. BR04B seven candidates, four controls and 4,600 development trajectories plus 400 curve trajectories. See #1856/7445577571 and #1856/7445993526; relation two MLPs positive expected loss only, not actual sampled success gain. Do not add historical 400 twice.
- BR05 four scopes / 24 route profiles and 66 ordinary Workflow fixture runs; original Workshop matched historical evidence and M05-B exact preparation per #1856/7446346203. Existing M05-B relation bridge and original Workshop Q remain separate. No new Q, adoption or release claims.
- Initial priority: D1-01/D1-02 in parallel, then D1-03; per-scope D1-04/05 and family work, preserve original scoped qualification without global waits. CPU first. No language work, no special SDK runtime, no forced large model or cartesian sweep.

## Builder structural checks
- unique: PASS
- allDependencies: PASS
- acyclic: PASS
- oldNodesExceptM07Exact: PASS
- allOriginalEdges: PASS
- oldGatePolicyExact: PASS
- oldFrontierExact: PASS
- oldMappingExact: PASS
- familyCount: PASS
- familyDataAndImplementation: PASS
- noNewDm2Dm3Deps: PASS
- m07NewJoin: PASS
- noNewDone: PASS
- originalProductChainExact: PASS
- oldRolePolicyExact: PASS

These checks verify graph structure and preservation only; no independent design verdict, no new model experiments. R5 active remains byte-identical until targeted delta admission; synchronize role register and active Markdown/JSON only on activation. Existing R5 evidence/independent test protections remain.


## Targeted builder delta
1. Candidate role projection must include existing SHARED M01-R; first actual check failed, no source mutation. Fixed by preserving all five original groups. Active role register remains unchanged.
2. Independent research holdout vs product Q separated with distinct split, frozen metrics, data authority and one-shot evaluation contract.
3. Mandatory family receipts bind concrete route, candidate, train, reference, runtime, Workflow and independent research evidence; negative actual research counts, missing evidence does not. GRU and TCN each required.
4. P1 scheduling does not waive necessary evidence: D1-08 dispositions explicit; D1-09 actual feedback study remains required absent Owner scope change.
5. Code inspection distinguishes standalone tree from internal boosting tree, fixed pooling from full learned Deep Sets; 24 profiles =16 learned +8 controls. Mapped exact scope/route/digest/receipt and 10 decision patterns.

38/38 checks PASS; see [review record](./DomainHarness_v0.11.10_TASK_DAG_R5_1_DM1_REVIEW_RECORD.md), [candidate role projection](./DomainHarness_v0.11.10_R5_1_ROLE_EXECUTION_REVIEW.json), [preparation catalog](../../examples/evolution/decision-model/r5_1-dm1-preparation-catalog.json). Not independent acceptance.


## Three-P1 remediation — builder; independent delta pending
Source #1856/7446925882. Existing 68 nodes / 116 edges, active R5, role projection, original gatePolicy and historical completion unchanged.

1. **P1-01 — additive scope machine overlay.** `r5_1DM1.scopePolicy.r5_1ScopeOverlay` explicitly authorizes D1-03 registration only for R5_1_ADDITIVE new DM1 scopes, D1-04/05 exact implementation/reference receipts, and applicable D1 actual experiment as alternate BR05 predecessor. BR05 remains the portfolio producer; no fabricated BR04A/B, no aggregate-only release. Old scopes/gates remain unchanged. Exact original development and deployment identity arrays, actual target bridge, product Q, authorization, C/X, teacher release and benefit reconciliation retained. Negative actual research is not qualification.
2. **P1-02 — actual training-mode and decision-pattern coverage.** `modeCoverage` covers every DP01–10 and TM01–10 with mandatory representative actual/exact reuse anchors or conditional reasoned NOT_VALIDATED. Actual supervised outcome prediction, cost-sensitive learning, ranking objective/comparison, simulation consumption, feedback-derived incremental update and learned/native combination required; imitation, offline RL and distillation conditional. No factorial sweep. D1-09 requires actual consumed authorized feedback, changed fitted candidate, matched no-feedback control, prior capability retention, actual post-update Workflow and new frozen independent research result. Runtime read or static subsampling not training feedback. D1-10/12 reconcile exact registered row/recipe/mode/actual evidence and limitations.
3. **P1-03 — executable generation transfer.** `generationTransfer` requires executable common entry, recipe registry, config schema, training/export/evaluation flow and reproducible instructions. Two actual different domains, at least one novel config, consume same pinned verified core/entry/registry/schema/flow via declared contract/config/data/recipe/adapter. Actual training, export/reload, ordinary Workflow result consumption, matched comparator and distinct independent research evaluation required; negative actual outcomes allowed. Reject two bespoke scripts, missing consumption or changed core. D1-12 updates method/template from actual transfer; no new universal runtime or product-Q substitute.

Builder 71/71 checks PASS. Previous review retained. Pending independent delta, no activation, no actual training or new scope completion.
