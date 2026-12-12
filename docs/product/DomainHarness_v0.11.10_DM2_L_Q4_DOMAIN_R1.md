# DM2-L / Q4-Domain R1 — 大模型领域特化与压缩专项 Task DAG

状态：PAUSED_OWNER_WAIT_MT_PRUNING_PRACTICAL_COMPLETION · #1859 · 父 R5.3 #1847 · PR #1855

从能力足够的较大基础模型出发，按真实领域需求、模型机制和资源约束，建立可重复的领域模型特化与压缩体系；首个验证对象Qwen4-35B-A3B，Q4优先，非模型冠军或强制剪枝。

**不是新运行体系。** 不改变原68节点、114静态边、2条件语言边及44已完成。Q4优先；旧部署设想由下方Owner调整覆盖。专项可负结果闭环；只有被选用的候选进入原资格链。

## 实施节点（18节点 / 29依赖边）

| ID | 优先级 | 依赖 | 任务 | 条件与实际退出证据 | 资源 |
|---|---|---|---|---|---|
| A01 | P0 | — | 模型整体理解与资产身份 | always；固定官方源、revision、license、GGUF各分片SHA、运行库commit；从实际GGUF张量表核定层/专家/top-k/共享专家/PLE/GDN/QSA、router、量化类型、真实字节及加载方式。形成组件能力与压缩风险表、可用磁盘/RAM/显存预算。区分可独立卸载与可裁剪；不预设256/128专家、字节比例或SM70支持。 | CPU |
| A02 | P0 | — | 领域合同与业务参考 | always；复用LR02/M04-L2/M125及M141–145有效证据，审计实际Interaction/Intent/Workflow，选择Catalog、Maintenance等代表性真实残余；按领域任务族冻结train/cal/dev及保护类别、强D0、原合同crosswalk、明确语言适用性。独立heldout在候选冻结后；参考输入无答案、未来结果或gold工具标签。预声明质量、保持、资源门和有限实验预算。 | CPU |
| A03 | P0 | — | 历史证据与跨项目资产审计 | always；从MT-Pruning #30 R35、R34 NO_GO、R27/R32等实际证据筛选追踪、专家贡献、容量、物理裁剪/导出、局部误差定位、蒸馏工具；逐文件pin、测试、许可证/架构差异和可迁移范围。借用方法而非Hy-MT3权重、mask、语言指标；不得复跑已知失败配方。 | CPU |
| B01 | P0 | A01 | Q4完整模型运行预检 | A01 asset and resource admissible；优先已有官方/可核定Q4_K_M；固定模型、运行库、PLE和量化策略。先CPU/SM70兼容检查，再实际load/prefill/decode/重启、4K及代表领域上下文；CPU/RAM/SSD卸载与GPU分配实测，记录冷/热、峰值、PP/TG、故障。Q3非主线；Q4不可运行时先有界定位或可用后端，不用模拟输出替代。 | V100 lease + CPU |
| B02 | P0 | A02, B01 | 未剪枝Q4业务基线 | B01 real execution pass；同领域同工具同合同实际比较强native、历史适用模型、完整Q4；真实model proposal→native guard→actual tool→model result consumption，明确ASK、无非法绑定/未授权效果。按冻结dev和原适用门评价，区分Q4质量不足与运行故障；强模型也不达标则禁止盲剪。 | V100 lease + CPU |
| B03 | P1 | B02 | 领域知识注入与必要初始适配 | B02 shows actionable knowledge/interface gap and bounded new mechanism；优先结构化领域知识、检索、实际Workflow状态、证据投影；和同Q4基线匹配。只有真实缺口且冻结train/预算时，允许一次有界SFT/LoRA或离线教师蒸馏；量化训练桥及梯度/更新/reload真实验证，禁止dev训练。输出完整未剪枝可用anchor或负结果。 | CPU + V100 lease |
| B04 | P0 | B02, B03 | 冻结可压缩领域基线 | B02 and applicable B03 terminal；选择同scope已通过预声明业务及安全门的完整Q4 anchor（B02或B03），冻结模型、adapter、runtime、PLE、prompt、task及质量资源。无anchor则NO_GO，后续压缩分支SKIP；研究性局部诊断可记录但不得晋级。 | CPU |
| C01 | P0 | A01, A03, B01 | 追踪器与物理裁剪技术桥 | B01 actual compatible runtime；在现有工具上最小适配，真实capture on/off parity，token/层/专家ID对齐，router归一/权重、selected expert输出、聚合/共享贡献、必要logits及状态；prefill/decode分离，分块持久化。验证物理裁剪映射与runtime支持限制，不建设第二套执行引擎。 | CPU + small V100 probe |
| C02 | P0 | B04, C01 | 实际领域校准轨迹与功能定位 | B04 qualified dev anchor and C01 actual probe pass；独立cal按知识、工具前后、领域推理、ASK、保护任务分层，先50–100条有界实际轨迹（按token/资源修订并冻结）。同前缀比较，原始专家ID按层，贡献/覆盖/重建及跨层敏感性；用少量同状态干预辨别因果，禁止用dev/heldout挑mask。 | V100 lease + CPU |
| C03 | P0 | C02 | 多种专家选择及容量方案 | C02 sufficient actual trace；同一实际校准比较频率弱对照、REAP路由加权输出范数、逐层敏感性/保护组约束；先匹配容量比较，按真实tensor bytes选首个保守容量（例如192若原256核实）。最多两个首轮mask，原top-k、共享专家、PLE、attention、tokenizer保持；非均匀仅runtime明确支持且收益可证。 | CPU |
| C04 | P0 | C03, B01 | 物理导出与等价验证 | at least one evidence-backed mask and supported physical export；实际裁剪router及专家轴，修正metadata、原ID映射、量化块及分片；保留未剪枝Q4，尽量按原量化块直接copy；不可避免的重编码单独量化桥。对同mask masked-reference验证logits/生成及载入，先小探针，再全模型真实执行；报告实际tensor bytes，不能以掩码代理冒充物理缩小。 | CPU + V100 lease |
| D01 | P0 | C04 | 有界容量梯度真实对比 | C04 exact lineage and actual parity pass；同anchor、Q4量化/runtime/PLE/输入/解码做完整业务dev与保护、显存/RAM/SSD、PP/TG、端到端p50/p95。先保守容量，达质量且仍有明确资源收益才推进160/128等，不强制固定专家数。每波最多2个候选，若不可行或失败记录并停止；12–13 GiB主模型为规划目标，最终以实际运行峰值和业务SLO判断。 | V100 lease + CPU |
| D02 | P0 | D01 | 质量损失归因 | D01 terminal actual comparison；配对同输入/同前缀，区分量化误差、路由替换、同输入局部MoE损失、上游传播、知识/目标、实际部署开销；选最小受影响组件。局部贡献、KL、loss及proxy不等价业务质量，记录真实失败及保留原始anchor。 | CPU + bounded V100 probe |
| D03 | P1 | D02, A02 | 有界恢复训练与领域增强 | D02 identifies causal recoverable deficit with feasible training；固定同mask和split比较无训练/CE或LoRA与必要时top-k+tail logits KD、局部router/专家重建；一次预声明预算先验证梯度/实际更新/reload/导出再真实评价。教师和学生串行、离线teacher cache，不强制两模型驻留；保护集不退化，不重复无收益训练。Loop/PLE改造/专家合并不在默认R1范围，只有新证据才提后继。 | CPU + V100 lease |
| E01 | P0 | B04, D01, D02, D03 | 候选收敛与真实质量成本边界 | all applicable experiments terminal; qualified candidates only；每个候选绑定实际质量、资源、量化、mask、adapter及语义证据；允许未剪枝Q4为最终成本合适候选，允许零剪枝候选/NO_GO；比较完整与压缩及恢复，记录失败和未覆盖范围，不以单项成功晋级。向LR05输出阶段性能力边界及可消费候选，不改变旧研究状态。 | CPU |
| E02 | P0 | E01 | 实际部署与Workflow消费 | E01 contains eligible candidate selected for deployment evaluation；目标专用后端运行，统一SDK Element/Function通信、实际冷热启动/重载、代表并发及业务端到端，内存/IO/上下文/失败恢复、回滚；实测峰值不超可用资源及预先声明SLO。完整DM2真实工具链与零未授权效果保留；服务不可用/不可部署不准入。 | V100 lease + CPU |
| E03 | P0 | E02 | 候选冻结与原资格链移交 | E02 candidate selected for promotion；经M05-L冻结exact model/mask/quant/runtime/adapter/schema/threshold/reference，适用原scope gate与独立M04-QL heldout、M06-L采用及真实消费；独立Q不由专项实施者替代，不新增重复独立关卡。未选择采用则DEFERRED，不声称资格。 | existing independent Q path |
| F01 | P0 | A03, B04, E01, E02, E03 | 可重复领域模型生成方法交付 | all applicable branches terminal, negative/skip permitted；交付可执行配置、数据/追踪/剪枝/导出/评价模板、实际收据和复用说明；对另一不同领域契约至少实际验证配置/数据投影/评价或技术桥，不强制第二个35B训练。失败也输出明确适用/不适用边界及可复用资产，不虚构成功；并入LR05/M04-T方法链，独立产品资格由原链承担。 | CPU |

## 门槛与停止条件

- **dependencyMeaning**: depends means upstream terminal disposition, not automatic authorization. activation must also hold; false predicate => SKIPPED_CONDITION with explicit reason and evidence; unknown/unresolved => BLOCKED. No-go at B04 terminal-skips C02 through D03; E01 records NO_GO; E02/E03 skip; F01 can still close method evidence. Runtime failure blocks affected actual route, not evidence of model quality failure. Candidate qualification never inferred from SKIPPED or negative.
- **required**: Original M04-L2 witness and applicable quality/scope/retention/authority, M05-L exact asset, M04-QL independent Q, M06-L adoption and M07 final gates unchanged. No mandatory new original edges. Q4 candidate promotion uses original chain only. Additional language expansion conditional per R5.3.
- **comparability**: Same actual structured task, legal tools, source state, template and decode/budget; freeze model and scope pins. Distinguish full-weight vs quantization, mask vs physical export, optional knowledge vs capacity, training vs inference. Compare strongest relevant native, full Q4 and pruned; historical small models only if compatible. Q3 optional secondary comparison; no default run.
- **quality**: A02 seals per-scope absolute task/semantic/retention and resource thresholds before actual scoring; original required thresholds not relaxed (overall ≥90%, applicable each language ≥85%, focus ≥75%, clarification and boundary controls 100%, zero unauthorized effects/invalid executed bindings/unverified or unsupported claims/false acceptance); compression must also meet predeclared allowable paired loss and protection constraints. If no absolute eligible anchor, do not optimize compression for adoption.
- **resource**: V100 16GB shared lease/no preemption; CPU work parallel when occupied. Measure actual RAM/SSD/free GPU/context and runtime; 12–13 GiB main weight budget and 3–4 GiB headroom are hypotheses, not facts. No mandatory full residency; Q4 hybrid acceptable if quality and SLO. Store durable artifacts off aliyun-sg /tmp; exact allowlist cleanup only after dependencies verified.
- **stop**: At most two candidates per wave, one targeted recovery mechanism per diagnosed deficit; no blind grid or repeated failed prompts. Stop on no actionable benefit, no compatible runtime, or no qualified anchor; preserve negative. Loop, N-gram/PLE alteration, expert merging and broader structural compression require new evidence-driven successor, not default R1.

## 主DAG接口

- LR04B: parallel large-model experiment route; retains previous status and historical evidence
- LR05: consume candidate catalog and method results by exact scope; negative is research only
- M04-L2: actual proposal/native guard/tool/model consumption under original contract; no substitution
- M05-L: only same-scope qualified candidate/runtime frozen
- M04-QL: existing independent heldout path
- M06-L: actual adoption and consumption only after existing qualification
- M04-T: method transfer and reusable factory assets
- M07: existing cumulative gate remains; subdag not blanket mandatory; candidate-specific dependency only if chosen

## 复用来源

- https://huggingface.co/ggml-org/Qwen4-35B-A3B-GGUF — official runtime-format source; A01 pins exact files and verified metadata
- https://arxiv.org/abs/2510.13999 — REAP method comparator, no Qwen4 result implied
- https://github.com/kaicreator-mm/mt-pruning-platform/issues/30 — A03 audits exact source and transfer; no claim of validated Qwen4 port.

MT-Pruning当前R35，R34限定NO_GO，历史负结果保留；准确的逐文件适配及资格是A03交付，不宣称已复用成功。Qwen4实际SM70兼容、权重、专家数量、量化及PLE卸载以A01/B01实证为准。

## 资产与执行

examples/evolution/decision-model/q4-domain-r1/：manifests, reference, trace, masks, runtime, recipes, evaluation, receipts, method；GitHub code/manifest/receipt; large weights and trace shards durable storage with hashes, not Git blobs。

历史首批 READY A01/A02/A03（现均暂停）；无新推理/训练/候选资格。静态设计检查 15/15 通过，非独立审核或业务实测。机器合同 [JSON](DomainHarness_v0.11.10_DM2_L_Q4_DOMAIN_R1.json)。


## Owner 调整 — Q4-Domain R1 暂停、DM2 单卡16GB目标（2026-12-07）

**本节优先于此前较大模型、混合卸载及专项 READY 文字。** #1859 全部18节点暂停，READY=0，未执行/下载/训练。等待 MT-Pruning #30 当前及后继主线实际实践完成的证据，并由 Owner 明确恢复后再推进；不自动调度，不阻塞 R5.3。

DM2 当前目标：Q4 量化后单张16GB GPU完整实际推理可运行。显存包括模型权重、KV/状态缓存、计算缓冲及运行时；以预先声明的真实领域上下文及并发实际峰值为准，不把依赖CPU/SSD权重卸载或多卡算作满足目标。正常CPU辅助不受限。训练/研究参考的精度与部署规格分离；不为适配显存默认降到Q3。7–14B Dense仅候选筛选估算，实际字节/架构/运行时决定准入，不保证适配。较大Qwen4源模型只保留为未来专项研究方向，当前不执行。所有原业务质量、实际工具链、独立资格及采用要求不变。主DAG68节点/44完成，专项18节点29边/0完成。

机器DAG pauseChecks 9/9 通过。原任务内容作为未来研究设计保留，任何执行必须先解除全局暂停。
