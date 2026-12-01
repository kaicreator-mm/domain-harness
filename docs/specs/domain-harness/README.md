# DomainHarness · 唯一规范目录

**最高原则与阅读优先级：先读 [CORE-01A 嵌入式 SDK](./core.md)，再读 [QA-10 减法准入](./engineering-quality.md)，最后读取各版本及技术细则。** 版本技术合同不应凌驾于产品定位；偏离需修订合同、保留必要业务安全并复核受影响证据。

> 当前状态：0.11.5 B1/B2/B3 已限定独立接受并合入版本列车（R66，#1777，`0077fb5a19d81926b9e5051e51b4859270f4ed46`）。T09 安装工件收口、T10 独立陌生消费/维护与 T11 完整资格仍是独立门禁；尚非发布或完整产品 PASS。

> 设计基线：**Language-Native Domain SDK**；Owner 决议 [#1685](https://github.com/kaicreator-mm/domain-harness/issues/1685)。这是唯一多文件规范，人和 Agent 读同一正文。**设计已确认；0.11.2 已按 R65 限定验收并合入版本列车，0.11.3 Product/L1 与修订 L2 已按 R9/R25 冻结；T30/T31A–F 已限定验收合入，R48 #1750 组件封装与取消接线已按 R49 验收；T32–T34 及 #1754 已收口，T35 的 13 项产品 Oracle 已按 R93 限定接受，#3212 受审 HEAD 的 CI 已成功；产品 #1764 与独立见证 #1758 已合入版本列车。** 详见状态索引；新原则 CORE-13/14、QA-09 已按 R8 接受并合入。

R75（#1761）封装及能力发现设计、R81 实施、R89 整改、R92 Windows 打包增量和 [R93 独立验收](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7187295917)、[R94 CI 准入](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7187545899) 已完成对应证据门禁。0.11.3 历史源代码组合已合入 `99bfa7c4551cd3025c55c14f34035873e7f4e4da`；正式状态、工件身份与限制见状态索引。仅限 0.11.3 冻结产品范围，不代表 main、发布或 npm publish。

## 阅读路径

1. 必读 [核心规范](./core.md)，确定 Package 插件、Element 复用、Standard/Business 与静态可信边界。
2. TS 实现读 [TypeScript Profile](./typescript-profile.md)，然后读取实际涉及的主题细则。
3. 读 [迁移状态](./status-and-decisions.md)，区分 `CONFIRMED` 新设计、`SOURCE_ACCEPTED / MERGED` 当前代码、`HISTORICAL` 已取代模型与 `CANDIDATE` 未裁决建议；`MIGRATION_REQUIRED` 仅用于确有尚未迁移的范围。
4. Agent 通过 [domain-harness-spec Skill](../../../.agents/skills/domain-harness-spec/SKILL.md) 导航；Skill 不复制规范、不供运行时执行。

| 权威文件 | 责任 |
|---|---|
| [core.md](./core.md) | CORE-01..14（含 CORE-01A 最高原则）语言中立的职责和产品不变量 |
| [typescript-profile.md](./typescript-profile.md) | TS-01..08 ESM/Module/Class/Function、静态元数据、原生依赖、组合、生命周期 |
| [element-package.md](./element-package.md) | EL-01..15 Package 插件、Element/Function、Standard/Business 与组合 |
| [lifecycle-workflow.md](./lifecycle-workflow.md) | LIFE-01..22（20–22 为 0.11.5 受控推理组合）Order、可选 Init/Exit、关闭并发、Actor done/error/stopped、Workflow/Reader 保留验收、语义交互、证据、决策、候选、动态澄清及同根识别处理组合 |
| [composition-trust.md](./composition-trust.md) | GEN-01..08 生成期正确性、静态组合、npm 交付、模块 Function 与 DIS 领域合同边界 |
| [architecture.md](./architecture.md) | ARCH-01..09 SDK/KDP/Standard/Business 拓扑、禁止重复系统 |
| [identity-naming.md](./identity-naming.md) | ID-01..06 身份、代码元数据、命名 |
| [engineering-quality.md](./engineering-quality.md) | QA-01..10 开发、测试、日志、配置、审核 |
| [status-and-decisions.md](./status-and-decisions.md) | 历史收据、旧机制替换、源码与 L2 迁移状态 |

DIS 保留跨语言领域语义；本规范只确定 DomainHarness SDK 的语言原生映射。0.11.0–0.11.9 是同一次完全重写，不要求兼容 0.10.x；v0.11.1 的基础缺陷在本版本修复，不推给 v0.11.2。

旧 R90、历史 L2/PRD、Exact-SHA CI 与 Release 收据仅作可追溯历史，**不再作为与新决议冲突时可选的当前权威合同**。原生 v0.11.1 源码依 PR #1694 Exact-SHA + Woodpecker #3151 + R160 复审接受；历史旧 ABI 不再在版本列车执行。单独的文档状态更新不构成新的源码 CI/功能验收，也不表示整个 0.11.x 已发布。

## 已验收版本阶段与抽象纪律

0.11.0 / 0.11.1 现行功能通过 [R164 限定独审](https://github.com/kaicreator-mm/domain-harness/pull/1697#pullrequestreview-6026833143) 与 [PR #1697](https://github.com/kaicreator-mm/domain-harness/pull/1697) 源码合并；完整对应见 [回归台账](../../engineering/DomainHarness_v0.11.0_v0.11.1_NATIVE_REGRESSION_CROSSWALK.md)。这并非 main/Release、全部 DIS 资格、Windows E2E 或精确 Node22.12 证书。

工程抽象优先**职责内聚、激活状态归属、标准能力真实复用**：已存在的 KDP 生命周期、Standard Workflow/XState、Standard Reader 与业务 Element 各司其职；未经重复代码和跨领域证据，不增加统一 Element 超类、第二 Workflow 引擎、DI Container/Registry、App Global State 或把所有 npm/Node API 包装成 Element。见 [EL-08](./element-package.md)。
