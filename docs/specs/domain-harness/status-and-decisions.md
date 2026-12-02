# DomainHarness · 设计现状与迁移清单

## 0.11.6 · R175 产品定位与减法审查（当前）

Owner 2026-12-01 明确所有版本以嵌入式 Domain App 基础 SDK 定位为最高原则；[CORE-01A](./core.md) / [QA-10](./engineering-quality.md) 是当前权威产品与工程约束。[R175 审查](https://github.com/kaicreator-mm/domain-harness/blob/2e75b387f896d38c2d2b3a0f20f95f1f7dadac69/docs/engineering/DOMAIN_HARNESS_V0116_EMBEDDED_SDK_SCOPE_REDUCTION.md) 记录 T01–T07 保留/简化/移出范围、有限实施和再资格。T01–T04 已接受原树；T05 R174 候选未接受，T06/T07 未准入；文档不宣布源码减法重构、CI 或独立验收完成。以下 0.11.5 及更早状态均为历史快照。

## 0.11.5 · R68 B3 源码合入（当前）
- 冻结 [L1](https://github.com/kaicreator-mm/domain-harness/blob/d289b3fc4b86456f319e6e16a37483b66644b12e/docs/product/DomainHarness_v0.11.5_R10_PRODUCT_L1.md)、[L2](https://github.com/kaicreator-mm/domain-harness/blob/0f71d8a34ce057ffc87967eb58f8eebec0a9e498/docs/architecture/DomainHarness_v0.11.5_R16_WORKFLOW_REASONING_L2_CONTRACT.md) 与 R40 scope correction 保持；B1/B2/B3 已限定接受。[R66](https://github.com/kaicreator-mm/domain-harness/issues/1776#issuecomment-7214521543) 独立 87 核心 + 40 领域 + 6 skip probes，P0/P1/P2=0，合入 `0077fb5a19d81926b9e5051e51b4859270f4ed46`，树 `97a2f4a2af59dd521c462674fff965dac2355356`。
- 32 个根运行时值、93 个公开类型（仅根），受控 Workflow、类型化区域、同根 Interaction/XState、Model 两协议、有限真实观察。D-A 采购、D-B 排程、D-C 实际 Host/SQLite；真实 DeepSeek 受控 writer 见证，不承诺所有模型提案合法、商业计费或持久恢复。
- [G01-W](https://github.com/kaicreator-mm/domain-harness/issues/1770#issuecomment-7215118138) Windows x64 Node22.12.0 旧工件可行性已准入；T09 新工件、T10 独立生成/维护、T11 完整产品资格以 [#1615](https://github.com/kaicreator-mm/domain-harness/issues/1615) / [#1778](https://github.com/kaicreator-mm/domain-harness/issues/1778) 最新实际收据为准。本文不是新工件验证收据，ALL_COMPLETE_PRODUCT_ORACLES=NOT_RUN；不发 main/tag/npm。

> [权威目录](./README.md) · Owner 现行新架构决议 [#1685](https://github.com/kaicreator-mm/domain-harness/issues/1685)。本文件同时保留 R151 初审 REWORK 与后续 R160 通过的时间顺序；历史状态不得覆盖新收据。

## 0.11.3 · R94 产品与见证合入（历史）

- [R93 独立验收](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7187295917)、[R94 CI 准入](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7187545899)：13/13 Oracle 限定接受，P0/P1=0，两项非阻断 P2 有处置；[Woodpecker #3212](https://ci.kaicreator.com/repos/18/pipeline/3212/1) 在受审产品 HEAD `fd2629c3d214a3190f613202636508e70867d61a` 上 SUCCESS。
- 产品 [#1764](https://github.com/kaicreator-mm/domain-harness/pull/1764) 与独立采购见证 [#1758](https://github.com/kaicreator-mm/domain-harness/pull/1758) 按原 HEAD 合入；版本列车组合提交 `99bfa7c4551cd3025c55c14f34035873e7f4e4da`，实际 Tree `446babfc73974b3a06dadfd515059420900bc269`，与预计算组合 Tree 一致。合入后 fresh build/pack 与 R93 受审工件 SHA256 `30423cac561a5da52717885443cc3d19dff854a2feabd4d14810435c017aaee4` 字节相同；该工件为内部阶段版本 0.11.2，非 0.11.3 npm 发布。
- 当时根公开面 27 值/61 类型，Skill 32 文件/9 示例；四领域实际复用；R90/R88 的旧工件执行证据保留原身份，R91/R92 用实际 manifest-only 差异与安装证据证明受影响路径等价。OBS-R90-01 已限定关闭。P2-R89-01 仅收窄根 symlink 声明，未实施额外 hardening；本次仅同步当前状态导航，不能把新文档包当作旧受审工件。
- I08 原始负面资格保留：Q5A 35/36、Q5B 33/36、6/6 原始 strict 编译失败及 Q6B 额外 adapter 负例；Q6 92/92 runtime 通过与 R89 整改限定接受，不等于原实验追溯 PASS、盲测或 LLM 效率证明。收尾状态以 [#1757](https://github.com/kaicreator-mm/domain-harness/issues/1757) 与 [#1613](https://github.com/kaicreator-mm/domain-harness/issues/1613) 最新实际收据为准；不启动后续版本、不打 tag、不发布。

## 0.11.3 · R70 后 QA-09A 有限整改（历史候选状态）

- [#1613](https://github.com/kaicreator-mm/domain-harness/issues/1613) T30–T34 已限定验收合入：R49 #1751、R51 #1748、R53 #1752、R59 #1755；#1754 R62 #1756 已收口。集成基线 `a9355631735dda9da48c3477c93528df10f9f4ef`。
- [T35 #1757 R64](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7166610731) 原工件实际 Linux Node22.12.0 全新消费者、两专业域和累计 Reference 已验证；R65 #1758 独立生成/维护，R66 数值复核；R67 Windows 原工件验证与 [R66B](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7167658767) 并行。
- [#1759](https://github.com/kaicreator-mm/domain-harness/issues/1759) Evidence 同步策略、Reference/采购通知包装的实际反例及有限修正已按 [R70](https://github.com/kaicreator-mm/domain-harness/issues/1759#issuecomment-7168893663) 限定接受，P0/P1=0，剩余 P2 为指南状态文案；本次仅修正文案，最终工件/受影响 Windows 复测及 P2 最终复核待完成。原工件证据只绑定原字节，历史 R65 原始提交不改写。13 产品 Oracle 仍 NOT_FINAL_ACCEPTED；未发布。

## R48 · SDK 组件封装与同一取消信号候选（历史）

- [R42](https://github.com/kaicreator-mm/domain-harness/issues/1744#issuecomment-7161393465) T31F #1744 正式关闭，R41 0/0/0、CI3204 受审HEAD成功，train 7a339d4c1329f7dbfc2814dc94cbaea3452720f7。T30/A–F 已限定合入，不等于产品验收。
- [R47](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7162543245) 整体需求分析：T32 #1746/T33 #1747 两独审 REWORK，新增媒体取消实际反例。#1750 R48 真实消费驱动有限SDK封装与取消接线候选（LIFE-19A/QA-09A）；T32/T33 整改待独审，T34 HOLD，13产品Oracle尚未最终通过。保留冻结L1/L2，未发布。

## R39 · T31E 已接受、T31F 候选（历史）

- [R39](https://github.com/kaicreator-mm/domain-harness/issues/1742#issuecomment-7160964099) T31E #1742 已关闭，R38 0/0/0、CI3203受审HEAD成功，#1743 合入 7910381e671bbc93b915481a49ed1fa9d8833574。T31F #1744 同根识别/处理源码候选（LIFE-19）待独立审核及完整适用验证；32–35依赖待准入；13产品Oracle NOT_RUN。未发布。

## R36 · T31D 已接受、T31E 候选（历史）

- [R36](https://github.com/kaicreator-mm/domain-harness/issues/1740#issuecomment-7160154210) T31D #1740 已关闭，R35 0/0/0、CI3202受审HEAD成功，#1741 合入 4f749db1df52e2d27854645f6c541fc4186c543a。T31E #1742 Clarification 源码候选（LIFE-18）待独立审核及完整适用验证；F/32–35依赖待准入；13产品Oracle NOT_RUN。未发布。

## R33 · T31C 已接受、T31D 候选（历史）

- [R33](https://github.com/kaicreator-mm/domain-harness/issues/1738#issuecomment-7159680340) T31C #1738 已关闭，R32 0/0/0、CI3201受审HEAD成功，#1739 合入 9f7bc5af899f9f24a44a1b9cc4c245d028585452。T31D #1740 Candidates 源码候选（LIFE-17）待独立审核及完整适用验证；E–F/32–35依赖待准入；13产品Oracle NOT_RUN。未发布。

## R30 · T31B 已接受、T31C 候选（历史）

- [R30](https://github.com/kaicreator-mm/domain-harness/issues/1736#issuecomment-7159360100) T31B #1736 已关闭，R29 0/0/0、CI3200受审HEAD成功，#1737 合入 2a8159c0eff5bdf8a7fd57008526bc1e716b618c。T31C #1738 Decision 源码候选（LIFE-16）待独立审核及完整适用验证；D共享写集顺序集成，E–F/32–35依赖待准入；13产品Oracle NOT_RUN。未发布。

## R22/R25 · 修订 L2 冻结、T31A 已接受、T31B 候选（历史）

- [R22](https://github.com/kaicreator-mm/domain-harness/issues/1733#issuecomment-7157152801) 原执行层 T31A ACCEPT_SCOPED，R21 0/0/0、CI3197 受审HEAD成功，#1734 合入 2fa88be890d458b0ca8586fd1f0874a03ef1ffb0。只授予执行层范围，不是完整 .3。
- [R25](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7157466207) 修订 L2 FROZEN_SCOPE，#1735 合入 801d128ba541249f75024bb427b151ea1116346e；原L1 12需求/13 Oracle不变，A–F SDK Standard 与真实域/客户端任务按修订 DAG。T31B #1736 Evidence 源码候选（LIFE-15），待独立审核和适用完整验证；C–F/32–35 依赖未准入，13 产品 Oracle NOT_RUN。未发布。

## R14/R17 · 0.11.3 L2 正式冻结、T30 完成及 T31 候选（历史）

- [#1724 R20](https://github.com/kaicreator-mm/domain-harness/issues/1724#issuecomment-7155041545) 前置专项完成；[R14](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7156092250) L2 FROZEN_SCOPE，#1730 合入 6086b5f2ddbb6e87998e8b06edbffda4d11524cc。
- [T30 R17](https://github.com/kaicreator-mm/domain-harness/issues/1731#issuecomment-7156304129) 完成限定验收并合入 280924fa29b2548cf2028cc47110d834646585d6，R16 0/0/0、CI3191受审HEAD成功。T31 #1733 源码候选（LIFE-14）待独立审核和适用完整验证；T32–35 尚未通过，13 产品 Oracle NOT_RUN。未发布，不扩大旧资格。

## R9 · 0.11.3 Product/L1 冻结及前置 SDK 专项（历史状态）

- [R8 独立文档审核](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7145818088)：#1722 ACCEPT_SCOPED 0/0/0；#1723 ACCEPT_SCOPED 0/0/2（非阻断）。[R9 正式冻结](https://github.com/kaicreator-mm/domain-harness/issues/1613#issuecomment-7145891451)，train 合并 `162b77e08db2937792f1b163624b3b7502897f06`；实际五个文件 blob 与各自受审版本相同。
- CORE-13 标准实现优先、CORE-14 Agent First, Human Compatible、QA-09 已生效。0.11.3 PRD/L1 的12需求/13 Oracle 正式冻结，R8 两项 P2 作为验收细化载于 R9；原受审 PRD 的“候选/待审”措辞是历史快照。
- [#1724](https://github.com/kaicreator-mm/domain-harness/issues/1724) 负责 .0–.2 有限专项；.3 L2=ON_HOLD_FOUNDATION_OPTIMIZATION，实施未启动。文档合并不构成新源码、CI 或平台验收；R65 实际范围不变。

## R65 · 0.11.2 内部阶段完成（2026-11-25）

- **COMPLETED_SCOPED / MERGED**：[#1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) T01–T07 全部合入；[R64 最终独立审核](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7141467905) ACCEPT_SCOPED，DI-L1-01–12 全部 PASS，P0/P1/P2=0。
- 受审 HEAD `566cd3129a6ef51bfc40e7d4a018530cabd965a8`，[Woodpecker #3184](https://ci.kaicreator.com/repos/18/pipeline/3184/1) SUCCESS；127/127 core、16/16 generation、8/8 regression。 [PR #1719](https://github.com/kaicreator-mm/domain-harness/pull/1719) expected-head 合并至 `version/v0.11.x@18384259e36ba56d937416ed5262bac1de6689ae`，审核树与合并树均为 `a45f8cd6337b929e5e4fac887e665dbb5f86d39d`（完全相同）。
- SDK 0.11.2 单一公开根入口；生成期不可变知识、BoundedQuery、SQLite/SQL、Vector/Graph、Expression、双角色 Workflow、真实 Host 授权/CAS/attempt/receipt/readback/UNKNOWN 均在 R25 冻结范围内接受。原 #1614 的全部范围已由 DI-L1-08–10 交付，保留历史编号，不再次实现。
- [R62 独立领域生成](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7138623305) 与 [R63 实际外部消费者](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7140817171) 通过；Windows x64 / Linux x64 glibc 2.36 实际 Node22.12.0/npm10.9.0；CI Node24.21.0。三处 SDK tarball SHA256 相同 `a3cd22d2a514fb2f6321218b1dba27b9bd5b17b6fac7bbe2daf00b02cc25a5ff`，20/20 安装成员匹配；[原始证据](https://drive.google.com/drive/folders/1Z7sdh4fNC2kxgActEtaeT4e00tTNvUIX)。Windows 初次 LOCK 的 IPv6 缓存连接失败经单次基础设施修正通过，保留失败历史。
- 资格仅为已审范围、已实际见证平台；不声称全平台、强盲生成、生产级任意外部动作 exactly-once 或完整 DIS 合规。R64 核验实际关键字节与日志，未独立重跑 CI/平台或逐一核验 268 项索引文件。
- 本归档仅更新文档状态，无产品源码、依赖、测试或包内容变更；不重新运行 CI，不将历史 CI 绑定到文档提交。**按 Owner 指令在 0.11.2 结束，不启动 0.11.3，不合并 main，不创建 Tag/Release，不发布 npm。** 下列旧状态均为历史快照，不覆盖本段。

## R161 · v0.11.1 语言原生 SDK 源码交付已完成（不是正式 Release）

- 新架构 Canonical R140、KDP/XState R143、Reader/App R145、Workflow R154 和作者侧生成 R158 均已分批审核合并。R140 与 R145 原审各有 1 项 P2，历史数字保留并分别有后续处置，**不得追改旧审查结果**。
- R151 对完整 180 路径（151 删除）的旧运行栈物理替换在 `aaf6c930f9541768119991500c7bc7811898e18d` 提出 **REWORK P0=0/P1=2/P2=5**。两项 P1 是根 Workflow 预算快照 TOCTOU 和仓外 App 四次 Reader 根预算漏计；五项 P2 涉及 Windows npm CLI、README/历史状态、Node 下限、Writer 行为回归、SDK 类型/值导出文档。
- [R160 独立复审](https://github.com/kaicreator-mm/domain-harness/pull/1694#pullrequestreview-6025797181) 针对 R151 后 2 个提交/15 文件结论 **ACCEPT_SCOPED P0=0/P1=0/P2=0**；受审 HEAD `0477edf9070c05ec3c89c46fb1aaa43cf2f850a3`，对应 [Woodpecker #3151](https://ci.kaicreator.com/repos/18/pipeline/3151/1) **SUCCESS**。保留 `WINDOWS_REAL_E2E=NOT_RUN` 与 `EXACT_NODE_22_12_RUNTIME=NOT_VERIFIED`。
- [PR #1694](https://github.com/kaicreator-mm/domain-harness/pull/1694) 已 **MERGED** 到 `version/v0.11.x@452e2212fb8a25168ee62d4e793897d77416cb92`，新旧 SHA 比较 **0 个文件差异**。旧 Contracts/Microkernel/Boot/BUILD/FunctionRef/Target/Pin/Lock/PackageSystem 的运行实现不再在此列车；单 SDK Workspace、原生 KDP、Standard Workflow/Reader、真实外部 SDK-only npm 安装消费者已提交并接受。
- **阶段边界**：v0.11.1 源码任务 #1682、Foundation #1668 可按 R161 完成；不创建 v0.11.1 单独 Tag/npm 发布/GitHub Release，也不合并 main。0.11.0–0.11.9 属于一次完全重写，待整个系列完成最终组合验收后统一发布。R161 文档提交本身不代表新增源码测试通过。

## 新架构状态

| 切面 | 状态 | 当前验收边界 |
|---|---|---|
| Package=静态 ESM 插件、Element=Class、Function=普通函数/方法 | **SOURCE_ACCEPTED / MERGED** | 旧执行层已物理删除；生成期正确性由作者负责 |
| Standard=SDK 内置应用级复用、Business 优先使用 Standard | **SOURCE_ACCEPTED / MERGED** | 原生 Workflow/Reader 与已安装 App 正反例已验收 |
| KDP/SDK/App 全都使用同一模型 | **SOURCE_ACCEPTED / MERGED** | 最小 KDP 和单一 SDK 已受审合入 |
| Metadata 是框架读取的可执行代码，Skill+TSDoc 面向 Agent | **SOURCE_ACCEPTED / MERGED** | 代码元数据与 TS Profile 已实施 |
| Order 唯一、KDP=0、可选 Init/Exit | **SOURCE_ACCEPTED / MERGED** | 生成期 Order NEG、KDP 退出回归已通过 |
| 静态可信，无自建 Runtime Lock/Pin/权限证明 | **SOURCE_ACCEPTED / MERGED** | 旧自建运行时路径已删除 |
| Workflow/Reader/UNKNOWN/Hook/退出语义 | **SOURCE_ACCEPTED / MERGED（限定验收）** | Reader/Workflow/Hook/预算保留回归已验收 |
| Node >=22.12.0、v0.11.x 完全重写 | **SOURCE_ACCEPTED / MERGED** | SDK 消费者 >=22.12；开发工具链 >=22.13；不保留 v0.10.x ABI |

## 旧架构替换（R161 已执行；不是并行维护两套实现）

| HISTORICAL / 已删除的旧执行机制 | 新版 |
|---|---|
| K/S/B 固定 Package 技术体系 | Kernel/SDK/App 是不同业务角色，Package/Element 技术统一 |
| JSON ElementDefinition 作为运行时可执行对象 | TS Class + 必需 Code Metadata |
| FunctionRef → ImplementationBinding → Target | 原生 TS 模块/类函数调用 |
| PackageSystem Loader/Extension Registry | 静态 import/export、普通 Class 组合和直接 npm 依赖 |
| boot(pin, context) / kdp-host-init/1 动态受选 Host | 静态入口、最小 KDP 顺序和退出 |
| 自建 App Lock/Boot Pin/InstalledRecord/Runtime Digest | 标准 npm 锁和可信交付过程 |
| 每包强制 Init/独立 Exit Element | 可选 Init.start()/Symbol.asyncDispose |
| KDP 独占 XState/Workflow 与业务转发 | SDK Standard Workflow，可供任何业务直接使用 |
| 给 Agent 的元数据与框架元数据两份 | Metadata 属于代码；Skill+TSDoc 是 Agent 指导 |

## 历史 CORE 条款编号对照（R135 P2-01）

> **禁止无版本地复用 CORE-11/CORE-12 引用。** 旧 R118/R119 与 R134 采用了相同编号但不同内容；旧 Issue/L2/Review 原句仅保留历史含义，不得按新条款解释。

| 旧历史引用及含义 | 现行唯一权威 | 说明 |
|---|---|---|
| `CORE-11@R118`：Package/Element 正确性由生成者负责，SDK 仅兜底 | [GEN-02](./composition-trust.md)、[CORE-07](./core.md)、[QA-01](./engineering-quality.md) | **不是**现行 CORE-11；旧链涉及 Pin/Lock 的 runtime fallback 已废止 |
| `CORE-12@R119`：区分生成、生成期验证、App 组合/封存、编译与运行等阶段 | [core.md 三阶段](./core.md)、[GEN-02..05](./composition-trust.md) | **不是**现行 CORE-12；旧独立 Lock/Pin 封存被静态 npm 组合取代 |
| `CORE-11@R134+`：单 Package/App 同一语言与 Runtime | [CORE-11](./core.md) | 新编号，只适用于新规范 |
| `CORE-12@R134+`：Exact-SHA 测试与审查证据 | [CORE-12](./core.md)、[QA-03](./engineering-quality.md) | 新编号，只适用于新规范 |

## 迁移次序与验收

1. **#1685** 冻结 Canonical Spec + TS Profile + Agent Skill，经独立文档审查。
2. **#1668 / #1682** 停止“旧 PackageSystem 全量搬进 KDP”路线。实现原生 Package 插件 + Standard Workflow/Reader + 业务 Element + 最小 KDP；同步修订版本 L2。
3. 重建旧 Contracts/SDK/Composition/Boot/Reference App/npm Consumer，明确新公开 API、Order/Init/Exit、静态依赖、功能行为；直接删除无价值旧执行层，不做兼容桥。
4. 生成期负例、真实业务正反/UNKNOWN/ASK/WAIT、退出、Node22/独立 npm 消费者、必要同 SHA CI/独立 Review。
5. 在 **v0.11.1** 完成受影响 Foundation 修正，不拖到 0.11.2；任何未完成必须标记 BLOCKED 而非宣称完成。

## 历史与证据

- 旧 #1681 R129 Review Exact `c87b45e4d30bbd28dd0ea06395fecdfb06f557c8`、Woodpecker #3090 SUCCESS；旧 #1684 R131 Review Exact `1fc0c0820b1633d824672816fb91ec50bbb87eed`、Woodpecker #3091 SUCCESS；R131 旧机器修复合入 `a159f17fecf0431cf4cf41c4c8e892b574f1afc8`。它们都是**历史限定证据**，不是新执行模型已验证。
- [#1563](https://github.com/kaicreator-mm/domain-harness/issues/1563)、[#1605](https://github.com/kaicreator-mm/domain-harness/issues/1605)、[#1668](https://github.com/kaicreator-mm/domain-harness/issues/1668)、[#1682](https://github.com/kaicreator-mm/domain-harness/issues/1682) 保留各自历史任务及完成收据；旧文档/PRD/L2 只记录历史，不可对抗新规范。

## R139 · 全体系独立审查后整改状态

[#1689](https://github.com/kaicreator-mm/domain-harness/issues/1689) 初始 SHA `80f5af907c07a9930aeb05aa24280dbe542ef3aa` 的 R139 `REWORK P1=5/P2=4` 已由 R140 [PR #1690](https://github.com/kaicreator-mm/domain-harness/pull/1690) 独立审查 **ACCEPT_SCOPED P1=0/P2=1** 并合入，唯一 GEN-08 导航 P2 随 R145 [PR #1691](https://github.com/kaicreator-mm/domain-harness/pull/1691) 合入。R138 源码 4 项 P1、4 项 P2 由 R143 独立复审 **ACCEPT_SCOPED P0/P1/P2=0**，随后合并 [PR #1688](https://github.com/kaicreator-mm/domain-harness/pull/1688)。以上限定事实并不代表 #1682 完整旧执行层删除、外部 SDK 消费者与版本发布已通过。
