# M148 — MiniCPM5 优先路线对抗审核

ROLE=DESIGNER_SELF_ADVERSARIAL_REVIEW_NOT_INDEPENDENT
SOURCE_HEAD=fee8a865dc4132d9525dcdde54eedebb86e89ddd

初始攻击假设：仅因模型新和Q4文件小就确定最终模型、立即下载/训练、替换历史业务门。逐项尝试找出可造成错误准入、执行、资源消耗或虚假成功的路径。

| ID | 严重度 | 发现 | 已写入候选的整改 |
|---|---|---|---|
| AR-P1-01 | P1 | 优先模型被误当唯一/已合格模型；丢失R5.3多方案目标 | 首选研究，不预定采用；保留异构后备与强native、历史可比负证据，候选仅按实际领域效果晋级。 |
| AR-P1-02 | P1 | 8.49GiB文件或2.5B激活参数被误当16GB部署证明 | 按完整15B权重、实测GPU驻留、运行时/KV及真实上下文预算，单卡、无强制CPU/SSD权重卸载；4K技术探针后按scope代表负载验证。 |
| AR-P1-03 | P1 | 新架构/SM70/训练量化支持被官方指南或静态mapping替代；GGUF推理权重直接当可训练checkpoint | 分推理和训练环境，固定源码、工具链、权重和dtype，真实CUDA前向/加载、独立trainable checkpoint/梯度/更新/重载/量化桥；BF16/FP8不假定V100支持；训练硬件可不同。 |
| AR-P1-04 | P1 | 四阶段checkpoint全量下载或全部训练、混淆已有后训练和新领域收益 | Final Q4先实际基线；Base/Midtrain/SFT只选有因果依据的一个训练起点，Final/同起点未适配/适配匹配对照；训练只在明确缺口时；最多一个新增训练机制每波。 |
| AR-P1-05 | P1 | 模型工具调用XML、格式合法或host自动绑定被当模型正确选择/真实结果消费；错误请求可能执行 | 保持M04-L2真实模型提议、原生eligibility/typed binding/budget guard、实际工具、模型消费及可验证业务结果；模型无法直接授权执行；非法/错目标/ASK/拒绝语义分开计；先复用已有Host，必要XML解析仅边界适配，严格限制与测试，不新建SDK运行体系。 |
| AR-P1-06 | P1 | 重复使用已见dev选配方导致泄漏，或原有独立Q被研究评价替换 | 原参考保留并明确历史dev；新语义按14字段scopeAdmission、族隔离train/cal/dev并冻结指标；不把dev/heldout用于训练/教师；独立heldout只候选冻结后访问，原M04-L2/M05-L/M04-QL/M06-L保持。 |
| AR-P1-07 | P1 | 现有Granite下载未终态/共享GPU冲突，MiniCPM优先变成并发资源抢占或无界重试 | 实际job timed_out exit143、1,983,353,951字节部分文件、锁空闲、GPU空闲观察；不算成功，不自动续传；优先路线待审核/Owner激活，后续单下载、分块持久化、共享锁与有限预算，必要时有界后备。 |
| AR-P1-08 | P1 | 本次设计优先调整被错误视为模型质量、版本激活或ADS新审批体系 | 独立候选文件和review-only #1860；active R5.3 原文/节点/门/状态不动；本轮自审非独审；按项目绑定ADS 4.18.0处理受影响Product/L2/Task DAG增量，独立review精确SHA、Owner/Controller冻结与dispatch授权，未获批准不激活；#1859全暂停。 |
| AR-P2-01 | P2 | 官方工具parser、思考模式、DSpark可能形成额外变量或不必要工程 | 同模型同scope固定template、thinking/采样/预算；先直接受控结构化提议，不默认DSpark或非官方parser；只有实际需要且pin后才对照。 |
| AR-P2-02 | P2 | 无性能收益时继续训练/枚举所有模型 | 先资源、实际业务和强native边界，允许无模型或负结果；仅明确因果及新增机制可再实验，LR05汇总方法及边界而非强制冠军。 |

静态自核 15/15；P1 8、P2 2均已在候选文本处理，非独立关闭裁决。实际模型、训练、部署、原资格均未验证。本轮未修改正式DAG。

独立Reviewer：依据#1860合约，从GitHub exact SHA重建事实，核实整改实质、原门保持、可执行性及ADS适用性；独立裁决未执行。
