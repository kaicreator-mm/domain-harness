# 0.11.x 系列收官入口 — R4 Z01

**R4 ACTIVE，Z01 限定交付清单。** 继承 R1–R3 20/20；最终 CI #1923 暂缓。原 0.11.12 已移交，不另建版本。

当前唯一实施分支：\`implementation/v0.11.11-evolution-ready-sdk\`。Z06 验收后才按实际祖先关系和 expected SHA 快进 \`version/v0.11.x\`，不提前合 main 或发布。

[机器可读系列/包/资产清单](./series-inventory.json)（精确基线 89ce371effd4bbff5d85c764004ed32507c18239）。[现行规范](../../../../specs/domain-harness/README.md)、SDK 根声明、Ext 公共目录、[组件 Skill 基线](../component-skill-baseline.json) 优先；历史 Element/BUILD/Boot 目录仅作追溯。

13 个 package manifest 均为 0.11.11、单一根导出；49 SDK +66 Ext =115 runtime values，12 个 Ext 当前 pack allowlist 尚无新 leaf skills，Z02 负责新增验证。Core 沿用现有 Skill 源及 pack 机制。不是新运行时 API。

| 版本 | 主 Issue | 限定工程事实 | Issue 状态快照 |
| --- | --- | --- | --- |
| 0.11.0 | [#1564](https://github.com/kaicreator-mm/domain-harness/issues/1564) | [COMPLETED_SCOPED_FOUNDATION](https://github.com/kaicreator-mm/domain-harness/issues/1564) | open |
| 0.11.1 | [#1605](https://github.com/kaicreator-mm/domain-harness/issues/1605) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/pull/1663) | closed |
| 0.11.2 | [#1612](https://github.com/kaicreator-mm/domain-harness/issues/1612) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/issues/1718#issuecomment-7141467905) | closed |
| 0.11.3 | [#1613](https://github.com/kaicreator-mm/domain-harness/issues/1613) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/issues/1757#issuecomment-7187812722) | closed |
| 0.11.4 | [#1614](https://github.com/kaicreator-mm/domain-harness/issues/1614) | [TRANSFERRED_TO_0.11.2](https://github.com/kaicreator-mm/domain-harness/issues/1614) | closed |
| 0.11.5 | [#1615](https://github.com/kaicreator-mm/domain-harness/issues/1615) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/issues/1615#issuecomment-7240604721) | closed |
| 0.11.6 | [#1616](https://github.com/kaicreator-mm/domain-harness/issues/1616) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/issues/1839#issuecomment-7335884733) | closed |
| 0.11.7 | [#1617](https://github.com/kaicreator-mm/domain-harness/issues/1617) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/issues/1617#issuecomment-7380989531) | closed |
| 0.11.8 | [#1618](https://github.com/kaicreator-mm/domain-harness/issues/1618) | [COMPLETED_SCOPED](https://github.com/kaicreator-mm/domain-harness/issues/1618#issuecomment-7392873918) | closed |
| 0.11.9 | [#1619](https://github.com/kaicreator-mm/domain-harness/issues/1619) | [COMPLETED_SCOPED_DEVELOPMENT](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7432639615) | open |
| 0.11.10 | [#1847](https://github.com/kaicreator-mm/domain-harness/issues/1847) | [COMPLETED_SCOPED_RESEARCH_ENGINEERING](https://github.com/kaicreator-mm/domain-harness/issues/1847#issuecomment-7709026089) | closed |
| 0.11.11 | [#1848](https://github.com/kaicreator-mm/domain-harness/issues/1848) | [R1_R2_R3_20_OF_20_SCOPED_R4_ACTIVE](https://github.com/kaicreator-mm/domain-harness/issues/1848#issuecomment-7756503801) | open |
| original 0.11.12 | [#1849](https://github.com/kaicreator-mm/domain-harness/issues/1849) | [SCOPE_TRANSFERRED_TO_0.11.11](https://github.com/kaicreator-mm/domain-harness/issues/1849) | closed |

阶段主 Issue #1564/#1619 仍 open，不推翻已接受限定工程；Z06 根据实际收据统一状态。#1848/#1563 留待收尾；#1849 已移交。历史 CI 只绑定原 tested HEAD。#1876、#1887、#1499 义务保留，#1923 是发布前待验义务，不阻塞工程收尾。

Z02: 115 个独立叶 Skill（含公开方法和正确获取方式）；Z03: 58+2 模型、两原身份 HOLD、数据/工具/配方索引；Z05: 尝试账本和方法论。三者并行，Z04 组合消费者，Z06 最终收尾。历史 60000 数据目标未证实全部完成，不以目标当交付。无新训练或 V100 需求。全量 CI 暂缓。
