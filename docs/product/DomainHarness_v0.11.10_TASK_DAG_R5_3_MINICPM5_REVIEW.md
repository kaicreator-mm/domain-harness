# Domain-Harness 0.11.10 R5.3 — MiniCPM5 优先研究增量整改候选

STATUS=R5_3_MINICPM5_PRIORITY_CANDIDATE_NOT_ACTIVE
PREDECESSOR=6f4481544e1dd7ce4078840bf3520dc123a41b60
独立裁决 #1860/7482107430：REVISE_REQUIRED，P0=0/P1=2/P2=0。仅整改两项；当前正式R5.3未切换。

## P1-01 有效模型准入

新DM2总参数严格<30B仅研究筛选，MiniCPM5-15B-A2.5B优先研究而非预定采用。旧<10B仅保留原历史合同/证据。候选机器 rolePolicy.DM2 与 M01-L2 尺度词、dm2TargetDeployment.screen 已一致，实际目标保持Q4单16GB完整GPU推理。实际峰值+预封存余量≤可用显存且≤16GiB，实际代表上下文/并发，无CPU/SSD权重卸载/多卡/Q3规避，重载、业务质量及独立资格另验。估算不能放行目标资格。正式投影仅ADS及Owner授权后切换。

## P1-02 准入与终态

低成本只读元数据/源/runtime静态检查可与MC02并行；不下载权重/新数据/GPU/评价。MC02先封存全部14字段、真实SDK/Workflow源及有限预算，再按需实际D0验证，只有真实残余且RESIDUAL_ADMITTED才能进入成本型MC01。D0足够→native-only，MC01/03/04显式跳过→MC05；MC01技术不兼容或预算耗尽→TECH_NO_GO，MC03/04显式跳过→MC05记录技术边界；临时阻断/UNKNOWN不算终态。MC04条件false显式SKIP，unknown仅阻塞范围，不作为质量通过。有限下载字节/尝试/墙钟、修复次数、GPU/数据/评价行数、上下文并发、显存余量、停止与持久收据在scope准入时冻结；共享lease后实际GPU，累计预算跨续传不重置，训练另行冻结。原M04-L2及独立Q不可被跳过替代。

## 实施批次

| 批次 | 依赖 | 准入与退出 |
|---|---|---|
| MC01 已准入范围的Q4实际技术验证 | MC02 | MC02=RESIDUAL_ADMITTED; scope contract 14 fields and actual SDK/Workflow verification sealed, actual residual evidence and finite resource/download/repair budget approved in scope, current dispatch authorized; exact metadata/size precheck pass; lease before GPU.；MC01的低成本只读元数据/官方源码/现有runtime静态检查允许在MC02准备期间并行（不含新数据、权重下载、GPU执行或模型评价，不计MC01完成）。仅满足when后下载并验证Final Q4完整SHA、独立环境固定源码/工具链，实际SM70 CUDA 4K加载、生成、reload、全权重GPU驻留及峰值；技术通过记TECH_PASS。已用尽预封存预算或实证不兼容记TECH_NO_GO，保存真实终态与部分资产；网络/环境原因不等同模型质量失败。临时阻塞且预算仍有余额记BLOCKED（不自动重试）。 |
| MC02 领域合同、真实残余与有限预算准入 | — | Owner/ADS activated current scoped dispatch; initially reuse existing data/source and evidence only.；先核对实际SDK/Workflow/Interaction源与既有强D0证据，封存scopeAdmission全部14字段及source pins、原witness crosswalk、任务语言、family split和强D0；不得在封存前新建数据、下载权重、训练或执行评价。若旧证据足够证明D0充分，记D0_SUFFICIENT，选择native，无模型。若需新增真实D0评价/数据，先封存完整14字段及评估设计/独立划分、有限资源和停止合同，再按授权执行D0，保留实际结果；只有D0仍不足且真实残余证据、scope、Q4预检与有限预算已核定才记RESIDUAL_ADMITTED。未核实、矛盾或预算未冻结记BLOCKED/UNKNOWN，不能派发MC01。 |
| MC03 Final Q4真实领域基线 | MC01, MC02 | MC02=RESIDUAL_ADMITTED and MC01=TECH_PASS; exact scope/model/runtime and current dispatch match; no technical failure/skip substitution.；D0强native / D1 Final无新增领域适配 / D2 Final+实际领域知识与状态/工具结果；同scope、模板和预算；原M04-L2实际模型提议→guard→工具→模型消费；错误提议/ASK/事实/动态内容/实际业务收益、零未授权效果；Q4实测显存和延迟；绝对门未达则诊断，不预定成功。D1是released Final不等同pretraining Base，其他阶段另有匹配对照。 真实基线终态BASELINE_TERMINAL（含PASS或实际负结果），明确是否存在可训练缺口；技术/环境未完成不是负质量终态。 |
| MC04 有界领域微调及量化桥（条件式） | MC03 | MC03=BASELINE_TERMINAL; 真实业务有可归因且可训练残余缺口，强D0/D2不能解决，训练导出可行且单独train/预算已封存。明确false→SKIPPED_NO_FIT；未知→BLOCKED，仅影响此范围。；选择Base/Midtrain/SFT/Final中有依据的一个原始训练checkpoint及同起点未领域适配对照，冻结train-only数据、方法、预算和门；先小真实梯度/update/reload及量化桥，训练与推理硬件分离；按需SFT/LoRA/蒸馏/CPT，不全组合；同一Q4最终部署形态对比实际业务和保持、零未授权效果，报告精度桥及资源。不得在历史dev/独立heldout训练。 |
| MC05 适用边界与原资格移交 | MC02, MC01, MC03, MC04 | 按terminalRouting: MC02 D0_SUFFICIENT + MC01/03/04 explicit SKIPPED; OR MC02 RESIDUAL_ADMITTED + MC01 TECH_NO_GO + MC03/04 explicit SKIPPED; OR MC02 RESIDUAL_ADMITTED + MC01 TECH_PASS + MC03 BASELINE_TERMINAL + MC04 FIT_TERMINAL/SKIPPED_NO_FIT. BLOCKED/UNKNOWN not terminal, cannot close. No skip is quality PASS.；LR05登记真实模型、训练起点/方法、知识注入、实际资源、领域效用及不可用范围；如果有符合门槛的候选，按原M05-L exact候选冻结→M04-QL独立评价→M06-L实际采用；M04-T/M07原合同保留；无正向则负证据封存并选择有证据的异构后备，不强制训练或模型采用。 对前两条早停路径只登记native/no-model或技术/资源负面边界和必要后备，不声称实际模型业务评价或资格。 |

## 实际静态核定

14/14 结构检查，26/26 决策表样例通过。仅设计静态模拟，不证明真实运行、性能、训练或质量。保留原68节点/114静态边/2条件语言边/44完成、原资格及历史证据；#1859 全暂停。Granite部分文件与超时历史保留，不续传。本轮未下载、GPU执行或训练。原候选自对抗8P1/2P2及独立裁决作为历史保留。下一步仅一次 exact-successor 两P1独立定向复核，再按 pinned ADS 4.18.0 受影响流程和 Owner 最终确认；未授权不激活。
