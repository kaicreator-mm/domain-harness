# 0.11.9 T02b/E1 · 实际组件归属与裁剪输入

STATUS=IMPLEMENTER_SOURCE_INVENTORY
SOURCE_HEAD=4b086dc48b4d3081bdcd2e633ece58dfb6a9c2ee
TASK=#1851 · PARENT=#1619 · PR=#1844

依据当前源码、package.json、根能力目录和示例实际调用点；此清单不是新架构准入，也不授权删除已有公开合同。核心 SDK 做减法、Ext 做加法、Business 做组合。保留根入口和现有平台 floor，未来按实际静态依赖闭包裁剪；本版不建设裁剪器。

## 核心 SDK 归属（公开能力与直接实现）

| 能力 | 当前模块 | 保留理由 / 未来裁剪粒度 |
|---|---|---|
| KDP | kernel-lifecycle | 最小 Core 生命周期，基础 |
| Workflow | native-workflow-composition, standard-workflow, workflow-managed-contract, workflow-managed-node, workflow-managed-runtime, workflow-resource-control | 共同执行/预算/当前性/Outcome；保留同一 Runtime |
| 组合 | workflow-capabilities, workflow-slots, workflow-region, workflow-region-contract, workflow-region-proposal | 领域组合共用；未来按实际引用闭包选择，非独立 Runtime |
| 持久与记忆 | durable-admission, durable-artifact, durable-checkpoint, durable-codec, durable-contract, durable-operation, durable-run, durable-schema, durable-storage-budget, durable-store, durable-wait, durable-workflow, workflow-memory, workflow-memory-context | 已合格根合同与持久生命周期；SQLite 相关模块保留，未来按闭包裁剪 |
| 通用 I/O | standard-files, standard-cli, standard-http | 数据/可信工具/HTTP，核心通用传输，不含领域协议 |
| 通用查询 | standard-query, standard-sqlite, standard-vector-graph, standard-expression | 有界数据及查询原语；不加入向量生成、专业 ML、求解器、领域公式库 |
| 交互/证据/决策 | interaction-protocol, standard-interaction, standard-interactive-recognition, standard-evidence, standard-decision, standard-candidates, standard-clarification, semantic-data | 通用事实、候选、依赖及交互语义；领域知识和策略不进入 SDK |
| 模型 | model, model-contract, model-json, model-wire, standard-typed-decision | 现有通用对话/结构化调用及非 chat 决策合同；实际模型/分类器/专业适配归 Ext |
| 根入口 | index | 保持单一公开入口 |

实际依赖：SDK `@photostructure/sqlite`, `xstate`（已固定 bundled fork）, `yaml`。Node 内置 crypto/fs/path/util/buffer/child_process 等不是 npm 专业依赖。SDK 不依赖 Ext；根开发依赖 TypeScript/tsx/ESLint 不算运行时依赖。现有 SDK 公共合同不按当前示例使用频率武断删减。

## Ext 首期与 Business 归属

| 实际源码/消费 | 归属 | 交付判断 |
|---|---|---|
| packages/ext-solver/src/index.ts、Workshop plan.ts 的 solver seam | Ext Solver + Business | 已实现原生有界资源求解，Workshop 保留任务领域约束、工况、独立校验；专业 solver.py/SciPy 仅宿主按需引入 |
| Catalog ModelElement 使用、既有 .8 实际模型及研究适配 | Ext Model / SDK seam | T04b 实际非 chat 两实现，模型身份/运行环境由 Ext/宿主负责；业务 preview intent、提示词、候选解释保留 Business |
| 真实专业 ML 适配 | Ext ML | T04b 选实际相关任务和独立输出验证；不能用已有 MILP 充当 ML；不预装专业依赖 |
| catalog-experience.ts stable/digest 与 catalog-diagnostic-manifest.ts canonical/digest（相同排序序列化逻辑） | Ext Data 候选 | 优先提取受信 JSON 内容指纹，必须保持历史摘要兼容；摘要不是来源证明或脱敏。原 SDK-only consumer 保持可独立安装，Ext 组合另行实证；不要直接改其依赖使原验收失效 |
| media-archive/media.ts FixityElement（文件摘要）、ImageElement/VideoElement | Ext Data/Media 候选 | 可复用文件 fixity、受限媒体适配；sharp、ffmpeg/ffprobe 保持可选专业环境，已有领域媒体策略与权限仍 Business；本版不要求完整媒体迁移 |
| catalog-diagnostic-manifest.ts、catalog-experience.ts | Business + T05 共用投影 | 实际来源、授权反馈、Catalog 字段与政策保留业务；只有已证明共同语义的投影适合轻量复用，不把摘要当权威 |
| book-catalog.ts、catalog-reasoning.ts、catalog-reservation.ts、action/*、intent/*、maintenance/*、water-hardness.ts | Business | 领域目标、规则、资产、效果、验证和授权；不提升为 SDK 通用接口 |
| procurement-witness/procurement.ts / offers.ts | Business | 包数、供货、价格、交期和约束；复用 SDK 候选/证据原语 |
| media-archive/archive.ts/catalog.ts/host.ts/client.ts/interactive.ts、Workshop plan.ts/interactive.ts | Business | 领域状态、协议、权限、结果与计划验证；复用 Ext 专业工具 |
| native-domain-app/packages/*、示例入口和 verify* | Business / 工程验证 | KDP/Workflow 实际组合及执行器；测试工具不成为生产能力 |

## 静态依赖闭包

当前：Business → SDK；Workshop → Ext Solver → SDK（公开 Outcome 类型）；专业求解器由 Business 宿主显式 CLI 绑定 → Python/SciPy。SDK → SQLite/XState/YAML，无反向边。未来实际新增 Ext 按 `package.json` 显式登记并验证无环、包根导出与 clean install；不允许直接引用 SDK 私有源码或深层路径。T04d 优先实际复用的 Data/证据组件，不为凑数量构造空包。T04b/T04d 的实际包名、依赖、实例和最终裁剪清单随交付补充。

## 未完成

E1 当前源码归属已盘点；T04b/T04d 实际实现、T05 source-bound 投影、T06 业务组合、T07 clean installation/目标平台及最终独立验收仍须真实完成。未证明第二宿主或实际模型资格，不将计划候选登记为已交付。

### T04d 实施增量

实际建立 `packages/ext-data`：仅包根导出稳定内容 SHA256 与有界文件 SHA256，无额外 npm 运行时依赖。源自 Catalog 原排序指纹与媒体文件完整性实现；保持受信普通值的历史摘要格式。Catalog/Workshop 的独立 SDK-only 路径保留；可选的两域 source-evidence Business witness 实际消费 Ext Data 与 Ext Solver。摘要只用于值绑定、文件完整性；不赋予来源信任。后续真实模型、ML 及进一步复用组件继续按实际用途实现。

### T04b 专业模型与 ML 实施增量

Ext Model 包实际提供 CLI 决策模型、HTTPS 向量决策适配及可选 sklearn KNN 回归。Laya R2 与智谱 embedding-3 已在同一 Catalog 决策分支分别取得实际正向结果；模型版本与配置身份按来源分别记录。Workshop 的 KNN 预测经独立合成测量参考验证后由原求解器实际消费。专业 ML 放在 cohesive Ext Model 而非另建空 Ext ML 包；Python/sklearn 由宿主提供，SDK 依赖闭包不变。MiniLM 下载超时，未运行候选不纳入交付树。最终独立验收及 clean pack 待 T07。
