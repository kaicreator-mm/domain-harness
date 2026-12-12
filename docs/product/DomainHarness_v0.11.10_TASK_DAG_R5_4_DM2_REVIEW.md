# DomainHarness v0.11.10 — R5.4 DM2 限定增量候选
STATUS=CANDIDATE_TARGETED_REVIEW_REQUIRED_NOT_ACTIVE

Owner：更新，同时要求模型的处理必须经验化，为后续替换或者添加新的模型做准备。

本次修订不是重新设计 SDK 或重新评估所有历史结果。保留主 DAG 68 节点、114 静态边、2 条语言条件边、44 个 scoped completion，以及 DM1/DM3、原 M04-L2/M05-L/M04-QL/M06-L/M04-T/M07、独立参考、实际消费、Q4 单 16GB 目标、#1859 暂停。正式 R5.3 不被本候选自动替换。

## 1. 变更及 authority

- Technical admission：精确权重/源码/后端、技术问题及中性 fixtures、有限预算与当前 dispatch；下载、编译、实际推理、有限技术训练可独立于领域残余执行（激活后）。GPU 前共享租约。绝不据技术 PASS 授权领域训练或产品采用。
- Business admission：保留 MC02 原14字段、实际 SDK/Workflow、强 D0、数据划分、真实工具链和质量门。领域基线必须有 RESIDUAL_ADMITTED、TECH_PASS、当前 dispatch；业务 fit 必须另有因果缺口和 train-only 合同。
- 历史 #1847/7495230756 只允许已启动的两个精确 Q4 下载，不授权 GPU 或 fit；本候选不扩大现有权限。原任务 #1857 不新增 native Issue 边，未来新增物化 Task 按 ADS native write/readback。
- ADS 4.18.0（2c395c5）materiality PRESENT：技术调度依赖与经验交付合同发生变化。受影响 Product/L2 风险与 Task DAG 必须一次精确独立增量 review 后由 Owner/Controller freeze；不重审历史；不以自审代替独审。

## 2. 七个执行分支（45 个研究子步骤，81 条静态边）
COMMON、CPM2、G12、CPM15、DOMAIN、COMPARE、DEPLOY。三个模型各 A01–A10 与独立条件 B02（业务训练）。CPU/I/O 可并行，GPU 共享单租约；2B→Gemma→必要 MoE 补齐，无跨模型硬等待。X02 按 scope/model 消费实际匹配证据，不等所有 A10；X03 仅聚合边界，L02 原资格交接不等 X03。D0_SUFFICIENT 和 TECH_NO_GO 使用显式 skip，不构成质量 PASS；BLOCKED/UNKNOWN 不冒充终态。中性技术经验可先交付，业务分支仍未完成。

| 节点 | 交付 |
| --- | --- |
| A01 | 精确权重、哈希、获取收据 |
| A02 | 静态架构与算子 profile |
| A03 | 实际 Tensor/量化清单、原生运行与全驻留 |
| A04 | 实际模板/资源/性能 |
| A05 | 数据编译、tokenizer/EOG/mask |
| A06 | 有界真实技术参数训练与重载 |
| A07 | 有证据的技术机制选择 |
| A08 | adapter/量化桥/原生重载 |
| A09 | 原真实业务 D0/D1/D2 基线与工具链 |
| B02 | 有因果依据的领域训练 D3；条件式 |
| A10 | 可复用模型处理资产、边界与经验登记 |

## 3. 经验化的强制交付
每个处理任务结束、负面结果、阻塞或部分完成都登记版本化的经验：模型、架构、算子、权重量化/精度、runtime/硬件、问题、假设、算法/配方、实现、实际证据、资源、失败签名/恢复、适用/不适用范围、依赖与失效、迁移配方和回归 fixtures。记录缺项不可无理由标完成。经验必须有可执行方法或明确有证据的不可执行/不适用理由；不要求为凑经验重复实验。
- 统一接口与模型专属插件分开；未知能力 fail closed。
- 新模型：登记 profile、compatibility diff、只验证受影响接口，原有已验证记录不无故失效；实际架构和部署效果仍须实证。
- 不同证据层级 STATIC、FIXTURE_TEST、NATIVE_TECH_ACTUAL、BUSINESS_ACTUAL、INDEPENDENT_QUALIFIED 不可互换。
- L03 以合成第四后端先验证增加/替换通路；不称实际第四模型验证。
- 原模型 M158/M165/M172/M175/M179/M180 作为历史可复用证据，不能直接转移模型参数、token ID 或业务资格。
- [机器合同](DomainHarness_v0.11.10_TASK_DAG_R5_4_DM2_REVIEW.json) candidate blob 6549926ff8496857ec2bdd929d262a1bdbe5d0cd。
- [经验校验与迁移/调度探针](../../examples/evolution/decision-model/model-processing/experience-contract.mjs) blob 44501ff23c8ecee377e26f5196446a65a0fbfa2f，Node24.21.0 job_01M9A00R8X002V2HR8EZ2EDW9Z EXIT0，63/63 合成结构/边界检查；不是 production scheduler、真实第四模型、模型训练或权限。

## 4. 当前实际状态
2B 完整权重 SHA256 已实际校验（1561318368 bytes），Gemma 原 job job_01M9938BJ600NE57V3D7QHMK71 FAILED EXIT255；已核实新 job job_01M99ZZGQH00545FDZ5AV8B9M5 恢复下载，805306368/6975879296 bytes 快照。不重复下载。模型 GPU 与训练尚未执行。本候选静态检查 28/28，独立 review 未运行；主 DAG、原资格及 44/68 不变。

## 5. #1861 两个P1定向整改（当前候选，未激活）
- 审核 #1861/7506065075 REVISE_REQUIRED，P0=0/P1=2/P2=0；独立执行因平台阻塞未完成，不能据此激活。
- P1-01：A01/A02/适用C02 显式 PASS/VERIFIED、BLOCKED/UNKNOWN、exact NO_GO。预算耗尽/明确不兼容凭精确证据路由 A03 TECH_NO_GO_TERMINAL，无需GPU；下游 scoped SKIPPED_TECH_NO_GO/A10可形成边界，不替代原业务见证。中断且预算仍可用保持 BLOCKED，不自动重派；先验证已封存前缀、累计预算与锁，再按已有权威恢复。
- P1-02：X02 仅接受精确 scope/注册模型集真实 BASELINE_TERMINAL 或全体 exact TECH_NO_GO；单个或部分 no-go 为 PARTIAL_TECH_NEGATIVE_ONLY，不是比较完成。当前 pending+授权+正向前驱才可启动技术实验；终态不重复派发；漂移需另建精确当前记录。L02 仍只接受该候选真实业务基线及原见证、实测设备门，未采用。
- 实际 Node24.21.0 63/63 fixture tests (EXIT0)，28/28 累计结构检查（历史及新定向条件）；Builder证据非独立验收。
- 已真实恢复既有获取作业：2B完整文件重哈希通过；Gemma已封存前缀671088640字节校验，25165824字节未封存尾部单独保留，保守按第一次完整可能响应6975879296字节、整个旧job841秒记账；剩余预算内第二次range下载，最新805306368/6975879296字节，未完整验证。无新GPU或训练。

## 6. P1-02 current receipt conflict 补充整改（未激活）
- #1861 尚无新 ACCEPT_SCOPED。当前技术状态与同 scope/model 精确终态冲突（例如当前 TECH_NO_GO 但旧业务基线仍被声明为 current；当前 PASS 与 NO_GO 收据矛盾）一律 BLOCKED_CONFLICT：不得比较、fit、重新派发或进入原资格交接。不同模型的有效证据仍按其自身 scope 独立使用。历史/变化身份收据须按依赖重新验证。
- Node24.21.0 job_01M9A0ZQ6W00HZ5XS4PF1WBE57 EXIT0，70/70 fixture；新增7项冲突测试；31/31累计结构检查。候选 blob 72a654cd6b05098031c7225219abeed53b0b6dc1，helper blob f30705e347f530f9a1dd3ec7500bd53d6e11e5ef。Builder 非独立验收。
- Gemma第二次传输断线，实际文件终态收据1140850688字节，SHA前缀4134cee0cf411cd2bef252c394c7cd23453adfb601d685d3b262c50fe7bcbdfe，累计网络7445641344字节/970.664秒。第三次且最后一次在原有预算内启动（预计累计13280689952字节 <15GB），job_01M9A0Y6AW00KFXSTH44E09011 EXIT0 仅为启动回执，PID53214，实际主机持久日志 acquire-03.log 独立于SSH输出；前缀重哈希后实际开始range续传。无第四次、无新GPU/fit。保留正式R5.3。
