# 0.11.9 · 实施 Task DAG（控制者对抗审核后固化）
STATUS=CONTROLLER_REVIEWED_EXECUTION_DAG
MASTER=#1619
PROJECT=#1563
PR=#1844
AUDIT_BASE=db26085605921cb572b8b71cee111991cda363b4
AUDIT_TREE=ea197bf09a2fff5c6292f7df79a842e220607567
OWNER_EXT=#1563/7413219245
ADMISSION=#1619/7409843096
ORACLE=#1845/7410442065
RELEASE=NO

## 1. 约束与对抗审核
依据现行 [采用合同](./DomainHarness_v0.11.9_FINAL_SDK_ADMITTED_CONTRACT.md)、[唯一版本索引](./DomainHarness_v0.11.x_VERSION_ROADMAP.md) 及最新实际实施收据 #1619/7413600175。此文件仅冻结任务分工/依赖/交付映射，不改变产品范围、已准入 API 或 Oracle，不冒称独立设计/最终验收。原 T01、T02 K1/S1 保留；Owner 后续 Ext E1–E5 必交付；原 V6 actual training 转 .10 #1847，.9 仅 readiness。.11 #1848/.12 #1849 不回流。无新的总体设计审核或重复封存；新增/受影响包装组合谓词在实际交付时集中独立验证。

对抗检查及处理：
- P1 DAG 未涵盖 Owner Ext 增量：加入 T02b/E1、T04b/c/d E2、T05 E3、T06b E4、T07b E5。首期真实 Model/ML/Solver 与有用轻量组件，不以包数或长期分类数量验收。T02a 已确认不重开。
- P1 T03b/c 与 T04/T06 重复：HTTP + Model 已实际同候选，合并 T03b，不另建 T03c。T04 实施能力/适配，T06 实际业务资格；同一 exact 行为结果复用，独立验证不重复全量测试。
- P1 最终 pack 形成远端验证循环：T06c 使用阶段性实际 pack，T07a 是最终整树冻结而非所有开发前置；集成协调从现在开始。实际两宿主访问/模型适用资格为资源条件，缺失仅阻塞对应实际资格，不能 mock PASS。
- P1 公共文件写冲突：唯一集成者合成 root index/catalog/Skill/exports/workspace/lock/scripts，Catalog/Workshop 共用业务文件按符号/patch 顺序合成；禁止多个分支强推主 PR。按真实候选的文件清单审查变更，重新生成目录；旧候选基线与最新规划差异需正常合成、检查，保留源码及收据。
- P2 过多 Issue/假串行：五个子 Issue，T02b 与 T04 同入口；T06d 可先行，V4/V5 并行；T05b 不等待 typed model 新结果，V6 readiness 实际证明在 T06b 联合收口。T07b/c 共享最终包，参考准备和环境可提前，不要求等层级完成。没有独立审核子任务的额外前置门。

## 2. 唯一任务表
依赖为**交付完成所需直接依赖**，不是所有准备工作的启动门；已可独立实现的模块现在可开始，实际调用依其具体 transport，资源缺失如实 BLOCKED。READY_PREP 表示可准备/并行实现，完成须满足依赖。候选/CI 通过不等于独立接受。下表状态为本轮 exact snapshot，后续实际进度由各子 Issue 最新收据更新。

| Task | Issue | 直接依赖 | 当前状态 | 交付 |
| --- | --- | --- | --- | --- |
| T01 | #1619 | — | SEALED | 原合同与独立 Oracle；不重新封存 |
| T02a | #1619 | T01 | REUSE_CONFIRMED | K1/S1 原 Kernel/Element/Function 复用 |
| T02b | #1851 | T01 | READY | 现有公共能力及实例/依赖的归属、可复用提取、裁剪清单 E1 |
| T03a | #1850 | T01 | IMPLEMENTED_CI_PASS | CLI stdin/取消/输入限制，原已提交 |
| T03b | #1850 | T01 | CANDIDATE_VERIFIED_PENDING_INTEGRATION | HttpElement + ModelElement 共享传输；S2、T03剩余谓词 |
| T04a | #1851 | T01 | READY | TypedDecisionElement 与实际受控调用合同 |
| T04b | #1851 | T04a, T03a | READY_PREP | 真实 Ext Model/ML 适配及同合同模型替换实现；HTTP路径另依T03b |
| T04c | #1851 | T03a | PARTIAL_CANDIDATE | 真实 Ext Solver/工具实现与同合同绑定；第二求解实现实证待补 |
| T04d | #1851 | T02b | READY_AFTER_DEP | 提取已有高复用轻量组件，实际用途/可执行测试；E2 |
| T05a | #1852 | T01 | READY | 两域真实来源/值 lineage 与 Ext 执行证据 E3 |
| T05b | #1852 | T05a | READY_PREP | 复用 .8 Memory/反馈及资产引用，授权独立消费；提供决策记录消费接缝 |
| T06a | #1853 | T03a, T03b, T05a, T05b | READY_PREP | V1 两域普通任务/公共能力及反馈实际消费 |
| T06b | #1853 | T04b, T04c, T04d, T05a, T05b | READY_PREP | V2/E4 实际模型工具替换及专业 ML/Ext 组合；实际决策证据 V6 readiness |
| T06c | #1853 | T03b | READY_PREP | V3 阶段性 pack 的两真实宿主远程子 Workflow；实际第二宿主条件单独确认 |
| T06d | #1853 | T01 | READY | 共用 Business 候选验证/授权/版本交付/回退；依现有合同构建，不另造SDK |
| T06e | #1853 | T06d, T05a, T05b, T03b | READY_PREP | V4 新动态成果真实固化、新事实未来消费、拒绝/回退 |
| T06f | #1853 | T06d, T05a, T05b, T03b | READY_PREP | V5 真实 E06 缺陷双任务归因、LLM+确定性检查、有界修复及反馈 |
| T07a | #1854 | T02a, T02b, T06a, T06b, T06c, T06e, T06f | PENDING | 最终组合树冻结；集成管理现在开始而非前置门 |
| T07b | #1854 | T07a | PENDING | 最终 exact CI、历史 Demo、affected tests、核心/Ext clean pack、Win/Linux Node22.12、E5 |
| T07c | #1854 | T07b | PENDING | O70-15 两真实领域安装初始/维护及 V1–V7/E1–E5 最终独立累计裁决 |
| T07d | #1854 | T07c | PENDING | 最终归档/版本元数据/发布准备；发布仍需原授权 |

结构检查：21 唯一节点，40 直接依赖边，所有引用存在、无自环、拓扑遍历全部完成。拓扑批次仅为静态证明，不是串行调度：T01 → T02a/T02b/T03a/T03b/T04a/T05a/T06d → T04b/T04c/T04d/T05b/T06c → T06a/T06b/T06e/T06f → T07a → T07b → T07c → T07d。T03a 历史完成、T03b/T04c 已有实际候选不能重做。T04b/c 若选 HTTP，在实际 adapter 消费前取得 T03b；无 HTTP 不强制依赖。T06b 复用实际 T04 替换与 T05 evidence；T06c 的阶段性 pack/实际远端证据须在最终树做受影响核对。T06a/b/e/f 与 T06c 不互为前置。T07c 的 O70-15 可早准备或并行执行于最终 artifact，但独立最终裁决在 T07b 结果齐备后收口。

## 3. 真实候选与写集管理
- T03a 主 PR 已包含 0f8362dd56c3e7793660c8098213e3081c538b08，CLI 11/11，CI #3444 SUCCESS。
- T03b implementation/v0.11.9-t03b-http cfb7752f4dc1c533e727fbe77bd4e5ab204658d0 / 3b9057445c0e3cfb3a0781f5d97f3055b95d2fce。实际 compare 涉及 standard-http.ts、model.ts、src/index.ts、HTTP/facade tests、能力目录/Skill/catalog scripts。最新专项 lint 与 HTTP/Model 16/16；原 28/28、catalog 7/7，未最终整树集成。保留已测能力，不重复实现。
- T04c implementation/v0.11.9-ext-solver 2ce7c538dbc7421eb3a91449d22247dc16b086e7 / fb7fc3335129cd34b8ad1bbb76cd0452d55f5090。实际文件 packages/ext-solver/*、Workshop plan.ts/verify-ext-solver.ts、root package/lock、source-quality script。native solver 真实 optimum 7/10 与历史独立参考一致，局部 pack/测试通过；SciPy 第二实现本轮未运行，非 clean-installed final qualification。
- T04a 单独 typed decision module/test；T04b/d 独立实际 packages/ext-* 文件及自己的测试/适配；T02b 实际清单为提取依据，现有已知必要 Model/ML/Solver 不等待全盘点。T05a/b 优先独立 shared evidence helper、catalog-diagnostic-manifest.ts/catalog-experience.ts，Workshop source helper；T06 独立 remote/evolution runners/fixtures。涉及 catalog-reasoning.ts、Workshop plan.ts/verify.ts 的共用修改先按符号/patch 明确所有权，不能分支整文件覆盖。
- 集成者 #1854 持续管理 root package.json/package-lock.json、SDK src/index.ts、catalog expectations/generator/生成目录/Skill、facade 公共测试、root scripts 与 shared App 文件。源分支可携带必要局部 root changes 用于测试，最终按实际 delta 合成而非任选一份覆盖；合成后重新生成、构建、受影响测试及 CI。新增 Ext 必须实际包根导出、依赖闭包明确无环、SDK 无反向依赖、用途/资源限制/文档/Skill/真实用例。Node22.12 最终资格保留；现有根开发环境版本不冒充目标平台资格。

## 4. 执行与资格收口
立即实施/集成 T03b、T02b、T04a、T04b/c 的可用部分、T05a、T06d；准备真实宿主/模型/专业工具/独立业务输入，不把预期答案送进模型或实现。T04d/T05b 与 T06 依真实结果推进。五子 Issue #1850–1854 汇报 exact SHA/tree、实际命令/结果/限制、继承证据；主 #1619 记录唯一状态，单一集成者汇总。已有 CI #3444/#3446/#3447 SUCCESS；CI3439 durable 提前退出根因未知，后继成功不是根因修复，若重现定向诊断。保留 V1–V5、V6 readiness、V7、E1–E5、O70-15；不得以一次局部测试、历史 CI、候选分支或 Oracle self-check 冒充最终资格。最终实际整树批量独立验收，只核实际新增和受影响谓词，复用历史合格证据；实际 main/tag/release/npm publish 不自动执行。

## CURRENT · Owner additional mandatory delivery gates (0.11.9)
Owner decision [#1619/7431698570](https://github.com/kaicreator-mm/domain-harness/issues/1619#issuecomment-7431698570), implemented scope [Workflow and SDK composition](./DomainHarness_v0.11.9_WORKFLOW_COMPOSITION.md). This supplement supersedes earlier statements that actual SDK trimming/combination is deferred, and retains the existing accepted original DAG and independent historical qualifications. Mandatory successor gates: W1 existing native in-process child; W2 actual independent-process IPC Workflow; W3 actual remote Workflow on distinct hosts using reusable external call contract; S1 actual dependency-closed selected SDK package; S2 actual private SDK + Ext + Business composition, strict typecheck and installed runtime. P1-NET-01 scoped fix inherited review. W/S may run in parallel, then integrated CI, successor archive and one affected independent delta before release authorization. No new Kernel/Runtime, no training or .10-.12 scope change.

## CURRENT · Owner Workflow boundary correction
The common external Workflow contract (identity, correlation, child run/scope, currentness and result verification), endpoint/client elements and HTTP adapter are SDK Standard capabilities. The optional IPC JSON transport remains in Ext Network, structurally compatible without a SDK dependency. The unpublished Ext Workflow package is removed. Existing Kernel and native Runtime remain unchanged. Build-time profiles must demonstrate SDK-only remote HTTP, SDK+Ext IPC/professional composition, and a lightweight SDK without Workflow. Prior receipts remain historical exact-scope evidence; do not claim old archives are current.

## CURRENT · 最终开发交付收口（2026-12-05）
**DELIVERY=COMPLETED_SCOPED; RELEASE=NOT_AUTHORIZED.** 原 T01–T06、T07a/b/c 继承 [独立裁决 #1854/7420942303](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7420942303)，T07d、Network P1-NET-01、W1–W3/S1–S2 以 [最终独立裁决 #1854/7432639615](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7432639615) 为准。P0/P1/P2=0/0/0。受审产品 HEAD `4caf08ac99cb22d79f4063510aa250bca7fe356b` / TREE `ca7b269917411e6b949a268db485ed22ad4994dd`，[CI3481](https://ci.kaicreator.com/repos/18/pipeline/3481/1) SUCCESS。13 个完整候选包、3 个私有 SDK 裁剪变体实际归档 [67b60f1da3d3a941672e83405bc722f5cd1ec7af](https://github.com/kaicreator-mm/domain-harness/tree/67b60f1da3d3a941672e83405bc722f5cd1ec7af/artifacts/v0.11.9)。此段覆盖前文历史实施状态与待验收描述，不改写历史收据、不改变任务依赖或后续版本范围。详见 [最终交付索引](./DomainHarness_v0.11.9_DELIVERY.md)。本收口只更新 docs/product 文档，受审产品与工件字节不变；不把 CI3481 冒称为文档后继提交的 CI。不执行 main/train 合并、Tag、Release 或 npm 发布，仍需原独立发布授权。
