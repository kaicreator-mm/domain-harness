# 模型处理经验与可复用方法（Domain Harness 0.11.10）
 
状态：研究证据驱动的工程方法，非产品资格结论。适用于 DM2 及后续领域模型处理；DM1 结构化模型不强制使用 LLM 流程。版本/收据由 Git 精确绑定。引用 [M175](r53-modern-dm2/m175-terminal.json)、[M174](r53-modern-dm2/m174-terminal.json)、[M173B](r53-modern-dm2/m173b-terminal.json) 与 [累计方法](R5_2_DM2_REUSE_AND_ADAPTATION_METHOD.md)。

## E01 先定义领域能力，再选择模型与参数改造路线
- 先证明确定性 workflow/state machine/SDK 无法覆盖的剩余决策是什么；候选模型以适用边界、效果、成本、设备约束衡量，不以参数量或单一榜单排序。
- 先做原生基模真实业务回放，抽取实际失败的关系、条件、动作与保留能力；把可由可信原生数据决定的状态、授权和范围留给宿主，模型不得自报可信授权。对照同一新面板的 head/内部适配，不以旧 head 或不同面板证明训练方式优劣。
- 证据：M171 head SGD 192 次、训练 CE 1.849316→.162982，但严格完整产物仍 3/12；M173B base/旧head/内部栈 joint 8/7/7 of12。训练损失下降不等于业务收益。

## E02 模型结构与运行时指纹是一份工程合同
- 记录原始模型 SHA256、GGUF 张量类型/形状、层数、tokenizer/chat template、MoE gate/专家选择/归一化、runtime commit、构建/链接、硬件 compute capability、KV 与 batch/ubatch、输出 token 数、精度与实际 kernel 路径。
- 对 MiniCPM5 15B-A2.5B：28 层，末层 160 选 16 专家+共享专家，2048 hidden，4096 注意力投影输入，130560 vocab。GGUF output.weight Q6_K、若干 FFN Q4_K/Q6_K，动态 sigmoid 路由；以固定原生源码和真实张量验证，不从模型名称猜测。
- 当前 V100 16GB 可完整 Q4 GPU 推理；CPU PyTorch 不是 CUDA PyTorch。冻结前缀+末层 CPU 计算是可复用混合处理方案，不能标作 GPU backward/全量微调。
- 资源方法：GPU 共享 lease、真实空闲检查、显存 headroom、超时、过程日志、清洁卸载；持久产物在实际工作节点/Git，跳板 /tmp 只作传输。

## E03 不要把反量化权重当成原生计算
- 原生 CUDA quantize_q8_1 对激活按 32 个元素 max(abs)/127 动态缩放，round-away，FP16 scale；MMVQ 对 Q4_K/Q6_K 的整数点积/scale 恢复可近似为反量化权重乘 Q8_1 反量化激活。不同 batch/架构可改走 MMQ/cuBLAS；MMQ 的 scale/min/sum 累加布局不能直接套用 MMVQ 近似。
- M174 未模拟激活量化：absolute 0/2、anchored nonzero 0/4，梯度有限差分通过不意味着原生预测准确。M175 在两个新技术序列中将单独 LM Head RMS 从 .024576/.030914 降至 8.78e-7/9.46e-7，完整 suffix RMS 从 .033281/.031537 降至 8.78e-7/.000462768，absolute 2/2，非零扰动 4/4；同一面板 FP32 0/4。
- 结论限定：此批小输出位置 native 路径。不能推断其他模型、量化格式、GPU 或多目标 token batch。源代码是候选假设，实际边界和非零扰动才是证据。正式训练应覆盖实际 batch/ubatch 形态，必要时分块输出或单独实现 MMQ。
- 可复用实现：[m175_q8_ste.py](r53-modern-dm2/m175_q8_ste.py)，[m175-capture.cpp](r53-modern-dm2/m175-capture.cpp)。STE 是近似梯度，不是离散量化函数的真导数；对 STE 不声称有限差分相等。

## E04 分层定位与训练准入
1. 原生无适配器重复独立加载，确认 logits、FFN、norm、路由是否稳定；M175 20/20 原始张量 SHA 相同。
2. 截取真实 frozen prefix/目标投影输入/残差/专家路由/FFN/最终 norm/logits。检查 token 索引、张量 stride、输出 mask、量化类型、维度与词表。
3. 以实际中间边界单独替换验证 head、norm、FFN，先定位误差，再改实现；边界替换是诊断，不算可部署预测。
4. 同输入、相同正负非零扰动，比较完整词表变化 RMS/relative error/cosine、CE 变化及 expert set。零扰动或锚定基线相等不足以准入。阈值执行前冻结；若失败保留原始收据，修复另做增量验证，不事后改门槛。
5. 通过上述技术门后，才进入 fresh business train/cal/dev 和实际更新；每轮有限步、native train CE 对照，拒绝不符合门槛的更新；cal 只选/门控，不用 dev 选参数。保留未适配、同面板 head、内部适配三条线路。
6. 技术验证与训练、部署与业务资格分别记录。当前 M175 未更新业务参数、未训练业务模型，不允许发布采用。

## E05 适配器表示及部署
- 冻结基模；分别记录训练 A/B、scale/alpha、dtype、目标 tensor、adapter 文件 SHA、加载配置。实际重新加载后检查无适配器、零 scale、非零效果、完整 logits/CE、一致的 tokenization 与业务生成。
- M173 merged rank16 train 最大 logit error .142434 > .1，不可被平均 CE 相近掩盖；M173B unmerged stack 独立重新加载通过，且实际业务没有提升。表示变换必须独立核验，不修改失败记录。
- 对 quantized adapter runtime 验证 FP32/FP16 与量化装载差别；不要仅凭数学上的等价认定浮点实现等价。

## E06 数据与真实业务效果
- 用实际 native tool/SDK 收据生成可信事实；来源、时间、任务、可用候选、权限与状态分别记录。成功执行不等于标签正确。新族 train/cal/dev/test 隔离；同 family/world 共享收据不是独立样本；合成数据与独立真实参考分开。
- 在同一原生事实、提示、schema、token budget、随机种子和部署路线下比较原始/同数据输出头/内部适配，并评价状态、动作、joint、完整业务产物、拒答/回退、保留能力与资源。决策收益不足时保留基模，不以训练 loss 或技术门替代收益。
- 不重复用失败 dev 调参。先分辨错误来自数据、关系表达、目标函数、可学习参数空间还是宿主合同；选择最小有实际收益的改变，定向验证。

## E07 失败恢复、证据和可迁移边界
- M175 原生 base/repeat/plus/minus 完成后，CPU 评分全局变量名覆盖触发 TypeError。只修改 scorer 命名，核对 80/80 原生证据哈希后重跑评分；不重复 GPU、不改变阈值、不删除原失败。保留首次 exit1 和修复 exit0。
- 每个实验记录 scope/freeze SHA、实际执行/退出、资源、数据来源、输出、失败、收据、方法抽取及下一步；区分未执行/部分成功/技术通过/业务通过。可复用代码和方法独立维护，原始数据、运行收据、模型 adapter 与资格结果关联。
- M175 仅 2 条技术序列、4 个 target token、4 个正负扰动；seq0 生成方向，seq1 不同但非独立作者；不是统计泛化或真实业务质量。记录模型适用条件而不是“成功/失败”二元冠军。
 
## 后续直接可执行工作
M176：新业务族/实际 native 收据、相同 train/cal 的 head 与 internal STE；先验证真实监督 token 形态下的 kernel/输出 mask/前向一致性，再进行有限步 actual gradient update/native loss 检查、独立重载、真实自回归业务比较。原正式质量门、#1859 pause 及 44/68 保持。


## E08 训练输出几何与低资源实际梯度适配（M176）
- **输出几何与序列长度分离**：模型的上下文可长，但最后一层被监督的输出 token 数决定后缀计算形态。先整段 prompt 只请求末位输出，再保留 KV，每次 teacher-forced 1–2 个输出位置，避免直接转入未验证的大批 MMQ 路径。只训练 assistant JSON/EOG，不给 prompt token 监督；核定 token prefix、EOG、目标位置、每步 output count 及真实边界，避免漏首 token 或重复。M176 从 4 技术 token 扩展到 288 业务监督 token，18/18 原生一致性通过，max .04597；这是已验证的小输出几何，不是所有 batch/硬件的证明。
- **冻结前缀复用**：原生 V100 采集 gated attention、残差、route、FFN、norm 和全词表 logits；CPU 对实际选中专家分组重放，缓存解量化权重，STE 反传至适配器；输出头直接使用同样的原生 norm/logit 作为固定基线。分别验证基线和独立加载，不把代理 loss 当真实 loss。M176 原生采集峰9677MiB；重载峰10191MiB；无须重新下载基模。
- **比较口径**：相同训练/校准和 rank、同一次 B 归一化更新（norm .2），head 522240 和 internal 8192 参数梯度，真实 train/cal 都改善；但一阶等参数范数不代表等函数变化，容量和训练步数不同，不宣称 head 或 internal 最优。初始 B=0 时 A 梯度为零，本次固定 A 非完整多步 LoRA。后续单独记录 A/B 更新、函数空间变化、资源及原生门控。
- **重载及评价**：两路线真实 train/cal 18/18 parity，内部最大logit误差 .06733；实际 matched 30 generation，原始/输出头/内部的 joint 均3/6，pair 0/3，retention4/4，决策完全相同。损失下降却不跨越决策边界，因此下阶段优先可判别状态/动作 token、候选 margin 或条件目标，而非继续用整段JSON平均CE作为唯一优化目标。新家族训练、校准只门控，不用现有dev调整；独立复载并补 zero-scale 检查。宿主确定性验证与模型收益分开。
- **证据粒度**：大体积 frozen tensors 持久化在实际工作节点，438份native文件SHA核验；Git保存模型指纹、张量hash manifests、编译样本、adapter及factors、实际输出和评分。不能把仅保存哈希描述为完整原始张量已上传。资源受限时保持可重复生成与验证路径，证据归档不影响业务安全门。
- 证据：[M176 terminal](r53-modern-dm2/m176-terminal.json)。仍是同作者、单 dev 家族6条、4个窄保留控制；本轮不作正式产品资格或模型采用。


## E09 候选判别训练、函数空间步长及原生回滚（M177）
- **监督目标与任务边界**：将可明确列举的状态、行动拆成候选判别，原生tokenizer确认 A-D为单token（54–57），只在实际首输出位置对候选集合做softmax CE；保留EOG用于真实模板/采集核验，不给格式词元梯度。由宿主映射语义，原生模型选候选，不把宿主确定性规则算作模型增益。候选CE是相对概率优化，不等同显式最大化margin，需同时测正确vs最强错误候选的分数差、准确率、联合及反事实配对。
- **原生逐步门控与回滚**：同一train面板、rank4、A/B初始A随机B零、归一化步长.04/.3；每次写独立GGUF后真实加载，比较代理和原生全词表、候选分数、路由，以及原生train CE下降，拒绝更新保留最后接受适配器。M177 head第1步1.727005→1.151762，第2步3.311007过冲被拒；internal三步1.535617/1.067013/.957265均接受，后两步A/B均实际更新。A初始零梯度属LoRA结构结果；head非零A梯度不等于A更新已接受。保存拒绝候选及其真实收据，不能仅保留最佳结果。
- **函数空间比参数空间更重要**：相同rank与归一化A/B步长不代表相同模型变化；head与内部梯度、激活和输出敏感度不同。后续应在train-only原生候选分数/输出分布变化量上设置route-specific信赖域与有限回溯，预定预算及停止条件，不能在dev上选步长。独立零scale重载两路线全logit精确相等，说明基模可恢复，而非产品回滚合同已完成。
- **损失门不等于业务门**：内部cal CE1.042478→.987823但准确8/12→7/12、margin1.326608→.249740；原预定cal loss门通过，必须原样记录，不能事后改门。后续新实验预设校准正确率、反事实paired与loss非退化/置信度门。实际新dev三路线joint2/4/5 of12，internal paired2/6但mean margin仅.158165 vs base.505322，属于限定候选判别收益，不是完整产品质量。
- **可迁移评估合同**：固定字母映射可能学习位置偏置；下一新面板按样本轮换映射并验证真实token、语义与反事实一致性，独立家族和释义对照。首位置restricted argmax不是完整自回归，必须单独做结构化输出、异常/拒答、真实保留能力与独立参考。M177与M176任务形式不同，不能把准确率直接跨实验比较。5家族同作者合成标签+实际只读SDK收据；72实际评分、2222原生文件SHA、28 Git证据，完整原始大张量保留V100；不宣称正式资格或部署采用。
- [M177 terminal](r53-modern-dm2/m177-terminal.json)；[训练实现](r53-modern-dm2/m177_fit.py)；[候选评估实现](r53-modern-dm2/m177_eval.py)。


## E10 函数空间有界回溯与决策协议迁移（M178）
- **函数空间先于参数空间**：对每个训练输入，仅在允许候选集合内比较更新前后logit，减去该行共同偏移，衡量中心化变化的RMS与最大绝对值，避免不影响相对概率的常数偏移主导信赖域。M178冻结RMS≤.75/max≤2，A/B归一化提议.04/.3、回溯因子1/.5/.25/.125，先代理预筛，再原生运行。共享函数半径、各路线独立回溯，不宣称半径已最优。输出头第2步全步长与半步长预筛拒绝，1/4实际损失下降但正确/稳定计数退化而拒绝，1/8实际接受；第3步1/2接受。与M177固定步长过冲相比，能继续有效更新且保留失败证据。
- **多指标门控**：train候选CE严格下降且correct、授权反事实paired、双编码语义stable计数不降，校准仅最终一次核验loss/accuracy/paired/stability与原生parity、zero scale，不在cal/dev反复选步。实际12提议/4接受/4预筛拒绝/4原生拒绝；head三步通过、internal仅首步，后者第二步即使loss下降也拒绝全部提议。这说明优化方向与业务约束可能冲突，继续缩步长并非必然有解。计数不退化不是逐行不退化，paired基线0→0也不是改善；下一实验必要时预冻结最小实际收益/逐类或反事实门，不事后修改原门。
- **候选协议鲁棒性**：按行轮换候选字母映射，双释义下解码回同一语义，记录正确、两变体均正确、semantic agreement及both authorization pairs，禁止把字母相同误当语义相同。M178 head两变体均正确1/12 vs base/internal0/12，stable6/24 vs3/24，paired均0/6。当前编码与措辞协变，顺序可能与label相关；后续使用独立平衡映射、相同措辞换码与相同编码换措辞的正交设计，才可归因位置偏置。避免在不解决业务瓶颈时过度投入全排列。
- **训练协议与部署协议分开评价**：144原生first-token候选评分，另实际48 schema约束自回归（每route12业务+4新保留控制）；base/head/internal full joint均8/12、paired2/6、retention4/4。候选head收益未迁移完整输出；不能将判别式适配认定为通用生成能力提升。下一阶段优先实际JSON语义值分支及多token条件对比，用相同原生提示/结构合同验证，确定性动作一致性在宿主边界独立计量，不给模型虚假信用。
- **实验资产和边界**：同作者合成标签、实际只读SDK收据，5家族、两dev家族；原生训练/评价文件5585份SHA验证，38 Git证据含拒绝适配器、接受适配器、实际评分与输出、哈希清单；完整大张量在V100。两路线零Scale原生logit精确恢复；无生产采用、独立资格、heldout读取。参见[M178 terminal](r53-modern-dm2/m178-terminal.json)、[实际训练实现](r53-modern-dm2/m178_fit.py)、[结构化验证](r53-modern-dm2/m178_structured_eval.py)。


## E11 真实生成语义分支训练及目标适用边界（M179）
- **实际输出协议对齐**：先检查原生生成字段顺序和tokenizer，复用真实prompt、canonical JSON及chat template，分别固定另一gold字段、变更行动或状态，构建6个唯一分支。基于native token target的公共前后缀确定差异范围，加一共享边界token防止前缀歧义；保存原始token序列、选取span及其索引映射，避免把格式字符当语义边界。M179 108个teacher-forced分支、648个计算位置，原生几何1–2输出、冻结前缀复用。分支分数为该span内全词表logprob和，按同一字段分支softmax CE；保留长度偏置，另一gold字段条件化，不等于grammar mask下生成概率或joint推断。完整自回归是最终判据。
- **训练目标与适配位置正交对照**：同数据/同rank4，分别做输出头完整JSON CE、输出头条件branch CE、内部STE branch CE。三路线均接受2次原生更新，第二次A/B均更新。原生train branch CE .363255→.339383/.196495/.212271；gold CE .309186→.096573/.291316/.290016。不同目标确有不同损失作用，但最终同一真实新dev业务联合9/12→10/12（三条相同），反事实3/6→4/6，四保留控制均4/4。不能因分支loss更低断言branch更好，低成本普通CE仍是有效对照；内部adapter约96KiB具有部署研究价值，不由此宣称整体更优。限定1条修正、无统计泛化或正式资格。
- **原生有界训练复用**：以centered branch score变化定义trust-region、先代理筛选后真实模型；M179 7提议6接受1预筛拒绝，head branch第二步.5接受，internal实际最大logit误差.083857/branch score.005562，三路线最终cal count、branch与gold CE、parity、zero-scale精确通过。不要只保证目标损失下降而破坏其他协议；总计数不代表逐行保留。独立重载和实际64次schema约束生成验证，无生产授权或副作用。
- **停止规则与下一投入**：连续M176–M179同一任务模板出现多次loss下降、完整输出无增益或仅小样本+1，说明需要新的独立证据、不同workflow/语义关系与更有区分力的测试，而不是无限调整步长或增加同类合成样本。冻结可复用的量化感知、branch/CE、trust-region、native reload recipe，评估领域适用边界、成本和保留能力；确定性host约束独立计量。M180优先独立参考与跨workflow实际验证，不用旧dev选参数。完整大张量V100保留，6062 SHA核验、35 Git资产保存span/adapter/factors/receipts/actual outputs。参见[M179 terminal](r53-modern-dm2/m179-terminal.json)、[分支训练](r53-modern-dm2/m179_fit.py)、[生成评价](r53-modern-dm2/m179_eval.py)。


## E12 可复用模型训练 Recipe、领域准入与原生优先（M180 partial）
- **提取通用机制而非复制实验**：将 enum-valued semantic branch 枚举、实际token差异span、索引重映射、条件CE、centered trust-region及train/cal非退化提取至独立模块；Workflow adapter拥有业务消息、schema、pair、来源收据与参考标签。recipe_prepare/runner由配置驱动，但当前后缀计算、adapter及capture仍绑定MiniCPM5 Q4/runtime/最后层几何，不宣称跨架构通用训练器。完整runner本轮未端到端执行。
- **逐级验证复用**：先单元测试分支/边界/梯度/门控；再用已封存真实token序列验证兼容；再用原生全词表logit与真实训练、重载及部署评价。实际本轮8/8单元测试和三个源码blob精确一致，6个不同历史布局（36 branches/216 positions）本地重算，独立检查原archive108/648全匹配；原始logit重放未执行。不能把机械复用证明当模型跨Workflow效果。
- **原生优先和停止规则**：已结构化的维修报价规则、AQI整数分级、水质SQL/Expression/Vector/Graph具有原生确定性路径，先实际D0 audit（当前代码已实现但未执行），没有残余就不训练。真实残余若来自未结构化技师/分析记录的证据化报告，应先证明必要性和强native rendering，再独立参考，分离正确业务状态与生成文本，不让模型替代权限或固定规则。保留普通CE低复杂度基线、语义branch与轻量内部候选，不用旧dev选参数。机械scope字段检查不等于授权或独立reference seal。
- **环境与失败记录**：V100两次SSH握手超时，未在该节点执行；临时构建机由accepted product source重建SDK99/99，Node24 strip-only不支持现有TS参数属性，审计在执行前停止。重新执行被平台安全检查拦截，不绕过。应在可用且授权的正常兼容环境恢复，不把构建成功、旧源码/测试或未执行代码写成新workflow PASS；不要求再做无必要独立设计审核。参见[M180 partial receipt](r53-modern-dm2/m180-partial.json)、[recipe catalog](r53-modern-dm2/MODEL_RECIPE_CATALOG.json)、[reference preparation](r53-modern-dm2/m180-reference-preparation.json)。


### E12 增量：用真实原生资产完成可复用实现验收（M180）
- **分层复现而非重新训练**：正常V100连接恢复后，使用原有Node22.12.0和99/99 SDK；8/8核心测试与实际5组原生logit资产完全复现，216 branches/1296 selected positions、branch score max error0。进一步从冻结train/cal重新生成126个字节精确的prompt/full序列，使用原始模型权重、捕获前缀及存量rank4 A/B参数通过通用runner重建原生校准结果，三条路线指标精确且原生parity通过（head-ce 1.90735e-6/head 9.53674e-7/internal .0314946最大logit误差；branch error≤.000214875）。1733份相关原生文件SHA重核。该路径不重复更新参数，不新增GPU前向推断，能发现提取造成的协议或计算漂移；不是新scope训练端到端或跨架构证明。
- **契约固化**：配置约束模式、有限步数/回溯/更新范数与分支预算，明确train/cal family/pair，检查exact input digest、id/pair/prompt重叠、目标枚举、meta、capture以及原生base receipt/hash；replay-only不得进入fit。11/11契约测试通过（合法配置1及多种负例）。机械准入不是授权，sourceReceipt摘要须由实际来源及外部资格链支持；精确prompt隔离不等于语义近重复隔离。不要无边界泛化固定模型后缀实现。
- **先验证不需要模型的业务**：实际原生33/33（维修11、AQI14、水质8），包括COMPLETE以及预期ASK/WAIT/UNKNOWN/REJECT/FAILED；0模型调用/0业务副作用。原生规则、时效、预算、来源、向量和图路径可确定任务不新增模型；维修交接与水网络报告仅是残余假设，须实际强native rendering和真实非结构化证据证明额外价值，独立参考后才训练。现有fixture并非生产或独立reference，不将原生成功算作模型增益。保留失败环境收据，不绕过此前安全拦截。参见[M180 terminal](r53-modern-dm2/m180-terminal.json)、[实际重放](r53-modern-dm2/m180-raw-logit-replay.json)、[参数复现](r53-modern-dm2/m180-engine-reproduction.json)、[scope disposition](r53-modern-dm2/m180-scope-disposition.json)。


## E13 证据边界、强原生对照及研究停止机制（M181）
- **先建设可执行强原生对照**：不是只对比弱检索或固定提示，而是把确定性原生结果、请求字段、状态、规则、来源和待核实事项直接组装为报告。evidence_report.mjs对19份实际M180 SDK收据重放生成报告，verified facts绑定精确receipt digest与field path；REQUEST和UNVERIFIED分开；维修报价批准不等于施工许可，水质分类/相似/可达不等于因果或饮用安全。6份合成note及8项负例/幂等测试，33/33实际通过。摘要hash必须从可信登记获取，不等于身份认证或权限；原生收据源自合成业务fixture，非生产数据。
- **将证据消费和业务授权从模型分离**：未核实note不能覆盖已验证原生状态或变成事实；模型需要的是真正有价值的残余语义关系，不是重复数字、状态或生成固定格式。报告基线可执行但没有真实独立技师/分析师记录证明残余价值，两个新scope保持UNPROVEN，不进行微调或制造标签。不把原生控制成功当模型增益。
- **原始业务witness与局部指标不可互换**：重新聚合M145、M158、M179真实历史开发行并核对exact blobs，M145两模型call set/facts8/8但full0/8和1/8，M158提议/事实均6/8但完整0/8和1/8；M179结构化联合9→10/12不含原始model→tool→consume完整witness。既有同作者评分不做独立裁决、不合并跨panel准确率。下一投入应围绕ASK、真正语义关系、来源与权限闭环，保留强原生事实组装，模型选择/消费必须真实执行，不用宿主oracle冒充模型效果。原M04-L2/LR04B及独立资格保持开放；LR05已有可复用证据但不标聚合完成。参见[M181 terminal](r53-modern-dm2/m181-terminal.json)、[native renderer](r53-modern-dm2/evidence_report.mjs)、[frontier crosswalk](r53-modern-dm2/m181-original-frontier-crosswalk.json)。


## E14 多架构候选组合与共享方法边界（选型与元数据实证）
- Owner确定MiniCPM5-2B、Gemma 4 12B、MiniCPM5-15B-A2.5B作为DM2主线，分别代表轻量Dense、容量Dense、稀疏MoE。不要求一个冠军或每条路线都训练。先复用原模型证据，再做相同真实业务配对；模型名称与激活参数不能替代完整权重参数和目标运行资源。
- 实际读取6个官方HF repo元数据，冻结revision、license、LFS文件字节和预期SHA256；MiniCPM5-2B实为约2.52B，Gemma完整checkpoint约11.96B（文本GGUF约11.91B张量参数），Q4文件分别1.56GB、6.98GB，MoE已验证9.12GB。文件体积只用于预筛，实际驻留、KV、上下文、reload和训练峰值单独实测。官方QAT GGUF不等同可训练checkpoint，V100 FP16/SM70支持必须实际核验。
- 共享领域数据/语义目标/证据链/评价/生命周期，不复用架构特有Token ID、template、attention、norm、tensor shape、MoE路由或GGUF adapter写法。Gemma滑动/全局注意力及softcap、tied embedding独立验证；2B先作低成本移植，12B作容量与业务质量对照；没有实际新权重下载、训练或评价。本次只选型/固定元数据，不改变MC02 scope-first和原始资格门。参见[三模型组合](r53-modern-dm2/THREE_MODEL_PORTFOLIO.json)。


### E14 增量：跨架构共享业务协议及架构预检（TM01）
- 分离模型语义接口与架构后端：tm01_bridge.mjs复用原生typed bind/observe；不替换模型提议，不扩大eligible IDs，ASK零调用；按实际回执校验数量、run ID、请求/结果digest和零副作用；模型的claim必须绑定真实evidenceId及字段和值，拒绝不存在/拒绝预览的数值或越权行动。39/39真实技术测试，24条旧轨迹/20个旧native回执+15技术边界用例；不是新模型效果，输出全部draft-only，哈希不是身份认证，语义仍需独立验证。
- 真实读取固定官方config并检查已编译SM70运行时源码与server哈希。MiniCPM5-2B 42层、2048维、16Q/2KV、128 head、130560 vocab、untied；Gemma4Unified 48层、3840维、16Q/8KV、40 SWA1024+8 global、256/512 head、262144 vocab、tied、logit softcap30、K=V配置及不同RoPE。Gemma转换器明确注册Unified；源码支持并不证明Q4 load、真实GPU residency、train/export parity。不得把MoE后缀计算硬套Dense。权重未下载，静态检查不计TECH_PASS。
- 先以真实残余与强D0证明必要性，再冻结有限per-model budget，按MC02→MC01原流程执行；本轮只冻结历史技术复用合同，不把历史质量失败等同新增残余已准入。复用MoE资产；下一条2B低成本技术路径、随后Gemma；不扩大原资格或改动旧门槛。参见[TM01实施收据](r53-modern-dm2/tm01-progress.json)、[架构证据](r53-modern-dm2/tm01-architecture-evidence.json)。


### E15：确定性结构化对照与语义残余分离（TM01）
- 实际在 Node24.21.0 复用8条历史base轨迹及10条真实native回执，46/46检查通过；明确可信criterion后，剩余预算比较、可行性、无可用预览可确定性处理，缺失/不支持/数量不匹配criterion明确ASK；仍继承原生绑定、回执校验、零副作用和draft-only。新模块仅研究对照，不改变生产调用路径。
- 历史proposal只作为技术测试的结构化输入，不是独立标注、不代表D0理解自由文本或新业务成功。平局分支已实现但本面板未覆盖；increment/budgetBoundary未覆盖，不能宣称完整D0。真正模型增益应来自明确可证的语义残余，而非让模型重复算数或读取价格。技术回放与真实配对评价、scope admission、MC02成本授权分离。未访问V100/heldout、未下载模型、未训练、未修改DAG或资格。参见[实际收据](r53-modern-dm2/tm01-native-control-receipt.json)。


### E16：按架构预估资源、区分历史实测与新范围必要性（TM01 / LR05）
- 基于已冻结官方config与GGUF字节，对MiniCPM5-2B及Gemma4 12B的1K/4K/8K/16K FP16 KV payload进行实际ECMAScript计算；14/14检查通过。Gemma分别列窗口受限及全长分配两种场景，不对K=V/共享KV做未经实测的节省承诺。模型文件体积不是GPU权重分配，KV payload不含scratch、padding、allocator、driver等；不得宣称适配成功或授权下载。MoE M158实测9541MiB peak/6604MiB headroom独立保存，不能外推Dense。
- 复查历史公开业务维护需求#1785和实际工程反例#1759：前者是固定约束和目标的历史任务，后者为SDK callback错误；均不构成新鲜原M04-L2领域残余，不访问其隐藏参考、不制造新标签。LR05仅释放可复用资源估算工具及源边界记录；MC02 scope admission和有限授权仍待实际源证据。参见[资源规划源码](r53-modern-dm2/tm01_resource_estimate.mjs)及[实际计算收据](r53-modern-dm2/tm01-resource-planning.json)。

## E17–E19：两类 Dense 适配、获取与证据合同（R5.3 实际进展）
- MiniCPM5-2B 42层 Llama，2048 hidden、130560 vocab、untied head；与 MoE head 维度相同仅说明可复用算法，不能复用 adapter bytes/token IDs/内部层号。18/18 静态核查：[收据](r53-modern-dm2/tm02-2b-parity-preparation.json)。
- Gemma 4 12B 40 SWA+8 global、tied embedding、softcap30、两类 head dimension/RoPE；QAT GGUF 与训练源分离。27/27 静态及数学检查，仅 generic softcap derivative，不代表实际 native parity：[收据](r53-modern-dm2/tm02-gemma4-12b-parity-preparation.json)。
- 获取单锁、精确 revision/bytes/SHA、有限累计预算、持久化和可恢复前缀；60/60 Node CPU 收据字段检查不替代实际文件 rehash 或 native trace：[获取收据](r53-modern-dm2/tm02-dense-acquisition-progress.json)。同一 job 已实际完成 2B 全文件 SHA256 校验，Gemma 在下载中；无新 GPU/fit。保留 acquisition-only Owner #1847/7495230756 权限边界。

## E20：经验作为模型处理工程资产（R5.4 候选，待激活）
- 经验不能仅是自然语言总结。每个模型处理阶段登记版本化 profile、算子与精度/量化、问题与触发条件、决策、可复用算法/配方、实现与测试、真实结果/成本、失败签名/恢复、适用/不适用边界、依赖指纹与迁移回归。正面、负面、部分、阻塞和不适用均留证；证据等级不混用。
- 新模型添加或替换，先查已有能力及经验，做 profile/兼容差异比对，仅复验受影响资产，保留仍匹配的旧证据；架构未知不能假定兼容。通用接口与架构专属适配分离。经验交付既可独立完成也不替代原业务资格；不为凑齐配方强制重复实验。
- [候选合同](../../../docs/product/DomainHarness_v0.11.10_TASK_DAG_R5_4_DM2_REVIEW.json) 与 [经验验证/迁移计划探针](model-processing/experience-contract.mjs)。Node24.21.0 job_01M993W8P700BCRR4B29PS5GND EXIT0，42/42 fixture 合同测试；实际第四模型 adapter、全量迁移回归与实际业务仍待实施。候选不激活、不授予新执行权限。

## E21：可恢复获取与终态驱动的跨模型调度（R5.4 两P1整改）
- 传输连接中断不等同模型失败。实际旧job EXIT255；671088640字节前缀重哈希通过，25165824字节未封存尾部单独存证；保守扣除整个可能首响应与旧job 841秒，再按原有限预算range续传。2B完整文件重哈希通过；Gemma第二次下载非终态。无需重复下载已验证权重。获取恢复job_01M99ZZGQH00545FDZ5AV8B9M5。
- 前驱A01/A02/适用C02确证NO_GO可直接形成技术终态，禁止空跑GPU；暂时中断或UNKNOWN保持BLOCKED。原终态不自动重新派发，变更仅针对受影响模型/资产另立授权和证据。
- 单模型技术负结果可提前入经验库，但不是多模型比较完成；精确scope与候选集至少一条真实业务基线或全体确证技术NO_GO才达对应比较终态。产品资格仍须该候选实际原见证与实测门。实际Node合同63/63 fixture通过，非独立验收或真实模型质量。

## E22：传输输出隔离与当前证据冲突（R5.4候选）
- 第二次实际下载中断原因记录为BrokenPipeError，文件及累计预算终态仍保留；第三次授权内续传通过完整前缀重哈希，实际模型主机持久日志与SSH输出解耦。仅启动成功不能视为获取完成；必须读取进程终态、全文件SHA及预算；失败保留部分权重，不越过三次上限。
- 同scope/model 当前技术状态与当前业务终态矛盾时必须BLOCKED_CONFLICT，避免旧业务证据在新模型/运行时失效后仍触发比较、训练或资格。未受影响模型的有效证据可独立复用；先做精确指纹和适用范围核查。实际Node70/70 fixtures，新增7项冲突回归，非实际GPU/业务结果或独立审核。

## R4–R5.5 跨版本经验索引与综合方法论

[跨版本经验与方法论](experience-synthesis/README.md) 汇总历史版本、实际步骤、负面结果、技术与业务边界，并提供精确来源索引和只读查询工具。它补充现有 R5.4 Experience 合同及注册表，不替代活动资格/调度权限，不激活 R5.6。具体可执行配方仍须按现有合同审核并按精确 scope 复用。

## R5.6：运行时模型建设累计经验

[R5.6 DM2 模型建设方法论](experience-synthesis/R5_6_MODEL_ENGINEERING.md) 将近期实际模型训练、失败恢复、语义表示、领域与能力边界、量化和交付经验沉淀到现有跨版本目录。使用 [R5.6 方法卡](experience-synthesis/deltas/r56-model-engineering.json) 与原有只读 query.py；原始实验收据和 Issue 证据保留为事实来源。模拟研究过门、技术重放与生产资格分别记录；不新增活动注册表或更改 DAG。
