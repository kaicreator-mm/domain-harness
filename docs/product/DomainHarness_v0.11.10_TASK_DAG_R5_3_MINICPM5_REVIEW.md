# Domain-Harness 0.11.10 R5.3 — MiniCPM5 优先研究增量候选

STATUS=R5_3_MINICPM5_PRIORITY_CANDIDATE_NOT_ACTIVE
SOURCE_HEAD=fee8a865dc4132d9525dcdde54eedebb86e89ddd
Review Issue #1860 · Parent #1847 · DM2 #1857 · Draft PR #1855

## Product / L1 与 L2 增量

目标仍为针对真实领域生成适合的DM2模型并确定多方案边界；MiniCPM5-15B-A2.5B（总参数15.0B，约2.5B激活，Q4文件8.49GiB）是第一优先研究对象，不是预定采用者。现有SDK Element/Function、Interaction/Intent、native guard、Workflow职责不变。采用官方Final Q4先验证，再判断是否有必要用Base/Midtrain/SFT/Final做有界领域训练。其他已筛选模型保留作为对照/后备，不同时全部下载。最终部署为Q4单卡16GB完整GPU推理，含真实上下文、并发、运行时峰值与业务SLO；不靠CPU/SSD模型权重卸载、多GPU或Q3规避。训练环境可不同。Q4-Domain #1859全暂停，等待MT-Pruning实际完成后Owner明确恢复。

## 现有证据及限制

官方公开支持与精确资产见M147，当前本机Transformers未识别架构，SM70支持待实测；llama.cpp PR32644/b12847+为发现的上游支持，不是实际运行通过。TRL/PEFT训练路径另行核验。Granite下载job job_01M986F7VG00047GR0F87Q2VVS 已超时退出143，保留1,983,353,951/5,347,917,952字节部分文件；锁空闲，未推理、未完整校验，非模型失败。停止自动续传，MiniCPM优先路线待激活。

## 执行批次（不新增正式DAG节点）

| 批次 | 依赖 | 条件/退出证据 |
|---|---|---|
| MC01 pin与运行时兼容 | — | 基于已固定Final/Q4、官方 upstream llama.cpp PR32644/b12847+ 源码及支持minicpm5_moe的Transformers精确版本；分离环境，不改共享MT-Pruning构建。验证SM70 CUDA设备、真实Q4权重完整SHA、4K加载/生成/reload、全层/实际模型权重驻留和GPU峰值；失败分类/有界修复，未通过不开展该路线正式GPU业务评价。 |
| MC02 业务合同与数据准备 | — | 复用M125/M145/M04-L2实际业务，强D0、scopeAdmission 14字段、原生权限与证据、真实任务及原有质量阈值；兼容历史dev可作历史对照，不训练；受影响新族隔离train/cal/dev，原独立heldout不读。冻结业务、context/并发、生成参数、质量/资源及停止门。 |
| MC03 Final Q4真实领域基线 | MC01, MC02 | D0强native / D1 Final无新增领域适配 / D2 Final+实际领域知识与状态/工具结果；同scope、模板和预算；原M04-L2实际模型提议→guard→工具→模型消费；错误提议/ASK/事实/动态内容/实际业务收益、零未授权效果；Q4实测显存和延迟；绝对门未达则诊断，不预定成功。D1是released Final不等同pretraining Base，其他阶段另有匹配对照。 |
| MC04 有界领域微调及量化桥（条件式） | MC03 | 真实业务仍有可归因、可训练的残余缺口；强native与D2不能解决；训练/导出可行；选择Base/Midtrain/SFT/Final中有依据的一个原始训练checkpoint及同起点未领域适配对照，冻结train-only数据、方法、预算和门；先小真实梯度/update/reload及量化桥，训练与推理硬件分离；按需SFT/LoRA/蒸馏/CPT，不全组合；同一Q4最终部署形态对比实际业务和保持、零未授权效果，报告精度桥及资源。不得在历史dev/独立heldout训练。 |
| MC05 适用边界与原资格移交 | MC03, MC04 | MC03和适用MC04终态；允许负结果/条件跳过；LR05登记真实模型、训练起点/方法、知识注入、实际资源、领域效用及不可用范围；如果有符合门槛的候选，按原M05-L exact候选冻结→M04-QL独立评价→M06-L实际采用；M04-T/M07原合同保留；无正向则负证据封存并选择有证据的异构后备，不强制训练或模型采用。 |

## 对抗审核与整改

- **AR-P1-01** 优先模型被误当唯一/已合格模型；丢失R5.3多方案目标 → 首选研究，不预定采用；保留异构后备与强native、历史可比负证据，候选仅按实际领域效果晋级。
- **AR-P1-02** 8.49GiB文件或2.5B激活参数被误当16GB部署证明 → 按完整15B权重、实测GPU驻留、运行时/KV及真实上下文预算，单卡、无强制CPU/SSD权重卸载；4K技术探针后按scope代表负载验证。
- **AR-P1-03** 新架构/SM70/训练量化支持被官方指南或静态mapping替代；GGUF推理权重直接当可训练checkpoint → 分推理和训练环境，固定源码、工具链、权重和dtype，真实CUDA前向/加载、独立trainable checkpoint/梯度/更新/重载/量化桥；BF16/FP8不假定V100支持；训练硬件可不同。
- **AR-P1-04** 四阶段checkpoint全量下载或全部训练、混淆已有后训练和新领域收益 → Final Q4先实际基线；Base/Midtrain/SFT只选有因果依据的一个训练起点，Final/同起点未适配/适配匹配对照；训练只在明确缺口时；最多一个新增训练机制每波。
- **AR-P1-05** 模型工具调用XML、格式合法或host自动绑定被当模型正确选择/真实结果消费；错误请求可能执行 → 保持M04-L2真实模型提议、原生eligibility/typed binding/budget guard、实际工具、模型消费及可验证业务结果；模型无法直接授权执行；非法/错目标/ASK/拒绝语义分开计；先复用已有Host，必要XML解析仅边界适配，严格限制与测试，不新建SDK运行体系。
- **AR-P1-06** 重复使用已见dev选配方导致泄漏，或原有独立Q被研究评价替换 → 原参考保留并明确历史dev；新语义按14字段scopeAdmission、族隔离train/cal/dev并冻结指标；不把dev/heldout用于训练/教师；独立heldout只候选冻结后访问，原M04-L2/M05-L/M04-QL/M06-L保持。
- **AR-P1-07** 现有Granite下载未终态/共享GPU冲突，MiniCPM优先变成并发资源抢占或无界重试 → 实际job timed_out exit143、1,983,353,951字节部分文件、锁空闲、GPU空闲观察；不算成功，不自动续传；优先路线待审核/Owner激活，后续单下载、分块持久化、共享锁与有限预算，必要时有界后备。
- **AR-P1-08** 本次设计优先调整被错误视为模型质量、版本激活或ADS新审批体系 → 独立候选文件和review-only #1860；active R5.3 原文/节点/门/状态不动；本轮自审非独审；按项目绑定ADS 4.18.0处理受影响Product/L2/Task DAG增量，独立review精确SHA、Owner/Controller冻结与dispatch授权，未获批准不激活；#1859全暂停。
- **AR-P2-01** 官方工具parser、思考模式、DSpark可能形成额外变量或不必要工程 → 同模型同scope固定template、thinking/采样/预算；先直接受控结构化提议，不默认DSpark或非官方parser；只有实际需要且pin后才对照。
- **AR-P2-02** 无性能收益时继续训练/枚举所有模型 → 先资源、实际业务和强native边界，允许无模型或负结果；仅明确因果及新增机制可再实验，LR05汇总方法及边界而非强制冠军。

15/15 静态检查通过（当前设计者）；原68节点、114静态边、2条件语言边、44完成、原资格门全部保持。未进行MiniCPM下载、训练、推理或采用。

## 后继独立审核、ADS、最终确认

1. Self-adversarial candidate and bounded fixes (current Builder).
2. Fresh independent design review of exact candidate, same transport allowed distinct logical operator/session; P0/P1 unresolved -> bounded repair and re-review exact successor.
3. Apply pinned ADS materiality/intake and affected Product/L1 and L2 evidence/freeze as applicable, without replaying unaffected historical stages. The independent design review may be reused only if its exact reviewed subject and coverage match the applicable ADS review; otherwise affected review only.
4. Owner final confirmation/authorized Controller records actual affected freezes and exact Task DAG amendment; retain current materialized native topology unless actual mutation required. Issue/Task Pack and exact dispatch, validation, selected independent implementation review, closure per ADS. No merge/tag/publish from design review.

项目绑定ADS 4.18.0 @ 2c395c55569fe2edf3f4135f12d3d069e526d0b7，不自动升级。真正独立审核由另一逻辑上下文执行，写回#1860；当前设计者不得自授独立PASS。无需重新审核整个R5.3或为研究新建运行系统。原正式R5.3与其资格链未切换。机器候选 [JSON](DomainHarness_v0.11.10_TASK_DAG_R5_3_MINICPM5_REVIEW.json)。
