# Task DAG R4 — 自我对抗审核与对立视角复核
Base ec80754f5797a48e163a5ab48b9b63f00b176ff7. 两轮均由本会话执行；第二轮采用反方验收视角和独立于设计文字的结构检查，不是另一会话或独立人员的正式资格裁决。Owner 最终审核尚未完成。

## Round A 自我对抗审核（攻击 v3 及初稿）
| ID | 问题 | 级别 | R4 整改 |
|---|---|---|---|
| A1 | 模型实验成为交付主体，方法/模板只在最后总结，可能得到新模型却无可执行建设方法 | P0 | M01-R 从复用 Profile/收据开始，每节点同步方法，M04-T 明确实际模板与跨契约见证，M07 消费与可复用交付 |
| A2 | M03-L1/LA/L2 平行重复选择和训练，旧 Olmicro 研究被强制重新跑 | P1 | M03-LP 以实际 DM2 任务筛选并继承历史；M03-LA 复用适配对照（仅适用时），不设旧模型 sweep 先决条件 |
| A3 | DM1 未经真实剩余决策核实便构造标签；模型学会重复已确定规则 | P0 | M01-B0 合并任务和最小契约，先 native comparator；M02-B 独立数据/工具结果/家族切分，M03-B1 双前置 |
| A4 | M04-T 后才统一 M05，导致小模型等大模型或无价值混合实验；量化前后资格混淆 | P1 | M05-B/L 分离，目标运行形态先验证后独立资格；M04-C 条件解析，不强制模型 |
| A5 | M04-L2/X 的开发/业务演示可能被误作独立质量/正式采用；M06 可拒绝但 M07 假完成 | P0 | 独立 M04-QB/QL 冻结 exact candidate/表示/参考、实际 shadow；M06-B/L 认证采用/拒绝，M07 真正后续业务消费；失败阻塞而不是自动完成 |
| A6 | 语言扩展被取消或把已有缅语支持当作选型限制；DM3 沦为普通在线主力 | P1 | M02-LA/M03-LA 实际语言扩展并保持原能力；DM3 条件教师/灰度/兜底及无服务路径，非日常依赖 |
| A7 | 新计划覆盖旧研究和封存、丢失原第三契约配置见证 | P0 | 26/26 v3 映射、历史 scope 原样、M04-T 保持原第三配置 witness 和两实际业务；不强制第三 GPU 训练 |

## Round B 对立审核（从验收与资源反方审查整改后设计）
1. 反例：先训练后找业务任务/参考。M01-B0/L2 前置契约，M02-B/L2 与实际基线/可行性同时满足才正式训练；M02-LA 亦前置。通过设计检查。
2. 反例：把旧 text label 改为 typed data，或靠同一 teacher 自证。M02 独立参考/来源家族、决策时事实和后续结果分隔；现有 seal 仅匹配旧任务。通过设计检查，实际数据独立性仍待实施。
3. 反例：两个分支有不必要的交叉硬依赖，强迫全模型网格。B 和 L 的训练链只共享复用准备；M05-B 不等待 L；LA 不阻塞首个 DM2 训练；M04-C 明确条件；源权重/配方适用才复用。通过设计检查。
4. 反例：训练完成即宣称模型可用、未调用线上服务却宣称兜底质量。M04-QB/QL、M06-B/L、M07 分离，模型失败为阻塞；外部不可用路径只验证策略，provider 实际能力不能推断。通过设计检查。
5. 反例：原两个实际业务见证变成新测试 fixture，第三领域强制重训练。M04-T/M07 保持原模板合同、第三配置可执行、真实业务消费两见证；不另强制第三 GPU 训练。通过设计检查。
6. 反例：高层研究无限延长或低概率能力泛化。复用优先、常用任务、真实差距决定增量；核心语言适配/工具/多步必须有证据，无法实现按 Owner 裁决，不暗中放宽，不强行到期关闭。通过设计检查。
7. 反例：在 DAG 等待期间偷偷开始训练。R4 状态 OWNER_REVIEW_PENDING_NOT_ACTIVE，当前仅候选，Owner 批准后提升。通过设计检查。

## Remaining Owner decisions / real blockers
- 批准 R4 任务依赖及 DM1/DM2 主研究对象；是否接受 M01-R 作为首次轻量复用登记（非新增审核门）；首次真实业务节点/数据/评价由 M01-B0/L2 和 M02 确定，不在此伪造。
- DM1 是否有真正剩余决策、DM2 基模训练/语言语料/外部许可、实际质量和计算资源均未验证；任一真实阻塞不能以文档完成替代。若需调整两业务或语言 witness，Owner 显式决定。
- 结构检查仅计划质量，不是独立模型资格、CI、数据或产品审核；两轮同一会话，不是另一独立 reviewer。无新增训练或外部调用。

### Round B 追加反例及实际整改
**B8 (P1):** 初稿将 M04-Q 和 M06 写成共同硬依赖，却在文字中允许 per-role scoped qualification；机器 DAG 不可直接执行这种例外。已拆为 M04-QB/QL 和 M06-B/L，独立链无交叉等待。M07 才要求两角色、跨角色 witness、条件 C、方法复用全部真实证据；各角色授权后即可采集本角色新任务。M04-T 收束须包含语言扩展方法实证（准备可提前）。无默示豁免。
结构校验在整改后 JSON 实际执行：
- unique: PASS
- acyclic: PASS
- mapped: PASS
- dm1TrainGate: PASS
- dm2TrainGate: PASS
- languageGate: PASS
- dm1Independent: PASS
- dm2Independent: PASS
- languageNotBlocksFirstDM2: PASS
- finalCoverage: PASS
- ownerGate: PASS
以上为计划结构自审证据，不是第三方独立模型资格。

## 正式独立审核及本轮整改增量
独立审核原文：https://github.com/kaicreator-mm/domain-harness/issues/1847#issuecomment-7441528583 。原裁决针对 a6140a06490544f8ec8c04559fbfe84e79d42c08 / 79542a4e6b27bc25da3f19851a1f907ae86e0027: REVISE_REQUIRED，P0=0/P1=2/P2=2。保留其接受范围，不重做历史审核。
- R4-P1-01：明确 DM2 实际工具链及结果消费，涉及 L2 契约/参考/训练/dev/独立资格/最终消费，单个常用真实任务即可。JSON gatePolicy.dm2ToolWitness 为交付约束。
- R4-P1-02：JSON gatePolicy.scopeArtifactDependencies 按需绑定 C/X 产物与受影响角色的 M05/Q/M06/M07；unknown/missing/mismatch fail-closed；scope 不变独立链保持。后发现变化回 affected-role loop，而不是让已采用 standalone 自动继承混合/跨角色资格。
- R4-P2-01：原业务 witness/reference crosswalk 与第三契约当前模板配置义务，在现有节点完成。
- R4-P2-02：各角色授权即释放后续实际消费/rollback receipt，M07 以真实部署及反馈收束模板方法。
### Builder 增量结构/谓词检查
- graphUnchanged: PASS
- all25Nodes: PASS
- all36Edges: PASS
- all26Mappings: PASS
- dm1NoCrossRoleHardWait: PASS
- dm2NoCrossRoleHardWait: PASS
- standaloneCanPassWithoutCOrX: PASS
- requiredMixedMissingBlocked: PASS
- requiredRouteMissingBlocked: PASS
- unknownRequirementBlocked: PASS
- mismatchedProjectionBlocked: PASS
- mismatchedCandidateBlocked: PASS
- mismatchedRouteBlocked: PASS
- changedQualificationIdentityBlocked: PASS
- matchingRequiredArtifactsPass: PASS
- dm2ToolChainExplicit: PASS
- postAdoptionReleaseScoped: PASS
- ownerPaused: PASS
合成谓词仅验证设计条件的反例，不是运行时调度器、真实工具调用、训练、独立质量或正式复审。四项整改待独立 delta 裁决；Owner 最终批准仍待。原25节点36边与全部映射不变；无新任务或审核门，无任何实验。