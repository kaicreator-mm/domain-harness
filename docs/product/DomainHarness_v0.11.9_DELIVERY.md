# DomainHarness 0.11.9 · 最终开发交付索引

**状态：COMPLETED_SCOPED / RELEASE_NOT_AUTHORIZED（2026-12-05）**

本文件是当前唯一交付入口，替代早期四包交付摘要。历史收据、工件、源码及实际资格不删除。0.11.9 SDK 重构与首期 Ext 组件库、Workflow 三种交互、SDK 实际裁剪组合、可信执行证据与进化准备已经完成受审范围。模型训练、实际权重更新及质量资格归 0.11.10。

## 1. 精确身份与累计验收

| 项目 | 最终值 |
| --- | --- |
| 产品受审 HEAD | `4caf08ac99cb22d79f4063510aa250bca7fe356b` |
| 产品受审 TREE | `ca7b269917411e6b949a268db485ed22ad4994dd` |
| PR | [#1844](https://github.com/kaicreator-mm/domain-harness/pull/1844)，未合并 |
| 原主线裁决 | [#1854/7420942303](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7420942303) ACCEPT_SCOPED |
| 四批 Ext 裁决 | [#1854/7431411449](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7431411449)，11 个 Ext 与原资格保留；Network P1 由后继裁决关闭 |
| 最终累计受影响裁决 | [#1854/7432639615](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7432639615) ACCEPT_SCOPED；[主 Issue](https://github.com/kaicreator-mm/domain-harness/issues/1619#issuecomment-7432640108) |
| 最终实际 CI | [#3481](https://ci.kaicreator.com/repos/18/pipeline/3481/1) SUCCESS，绑定上述产品 HEAD |
| 剩余 P0/P1/P2 | 0/0/0 |
| 工件源 HEAD | `1e252435742f0dc662da55759bc3704d2cacd430` |
| 最终工件归档 HEAD / TREE | `67b60f1da3d3a941672e83405bc722f5cd1ec7af` / `3f46341cb980639cc6c9ac20884c9e1d201f6e45` |
| pack-set.json SHA256 | `d8ef0efc6e98a6767d55c8556a859ff9dc29a08b3cdcb70d6154e0f79575a352` |
| 版本开发交付 | T01–T07d COMPLETED_SCOPED；V6 readiness only |
| 正式发布 | NOT_AUTHORIZED |

工件源到产品受审 HEAD 仅改变 `scripts/verify-s05-installed-standard.mjs` 显式接口验收名单；独立裁决已确认不影响工件。收口文档后继仅作状态与索引登记，不能声称继承的 CI 是该文档提交本身的 CI。原 CI3479/3480 失败仍保留历史，最终 CI3481 成功。

## 2. 实际交付

- SDK：单一公开根，49 个 runtime symbols / 157 个 public types，Node >=22.12.0。CLI/HTTP、TypedDecision、外部 Workflow 共用调用合同及 HTTP 适配。Kernel/原生 Workflow Runtime 不重构。SDK 不依赖 Ext、专业 Python/FFmpeg 环境或 Backend。
- Ext：12 个可选包、36 个公开根 runtime symbols：Network、Data、Text、Knowledge、Model、Solver、Rule、Evaluation、Media、Document、Asset、Evidence。独立安装及实际组合，静态能力目录和 Skill。具体算法、专业环境及物理传输按需引入；Business 拥有领域权威。未发布的 Ext Workflow 已移除；IPC 适配在无 SDK 依赖的 Ext Network。
- W1/W2/W3：NativeWorkflowContext.child（同根预算）、实际独立进程 IPC、实际双物理宿主 HTTP；外部独立预算，父/子 run 与 scope、合同/版本/pin/关联、当前性与结果验证；未证实结果 UNKNOWN。无全局分布式账本、自动重试、远端效果取消、exactly-once、分布式恢复承诺。
- S1/S2：构建期基于实际 JS/d.ts 闭包选择公开符号与类型，保守保留模块原子性，删除不需要的依赖，选择 Ext 的真实依赖闭包，生成私有 SDK 安装包。不是仅隐藏导出或完整 DomainForge 自动规划。
- 原真实 Catalog/Workshop、专业模型及 KNN/求解、实际证据与 Memory、V4 动态生成 Content 未来新输入消费、V5 价格 Knowledge 缺陷归因/修复/采用/拒绝/回退、O70-15、36 项采购见证等按原接受范围继承。不得将历史实证扩大为生产模型质量或完整进化平台保证。

## 3. 当前唯一实际工件

[归档目录（13 个完整包 + 3 个私有变体）](https://github.com/kaicreator-mm/domain-harness/tree/67b60f1da3d3a941672e83405bc722f5cd1ec7af/artifacts/v0.11.9) · [完整 SHA256/SHA512/GitBlob manifest](https://github.com/kaicreator-mm/domain-harness/blob/67b60f1da3d3a941672e83405bc722f5cd1ec7af/artifacts/v0.11.9/pack-set.json) · [实际裁剪证明](https://github.com/kaicreator-mm/domain-harness/blob/67b60f1da3d3a941672e83405bc722f5cd1ec7af/artifacts/v0.11.9/composition-actual.json)

完整 SDK SHA256 `0c7f075642505456e0d168c7427c7d3f40fc0e6766cf3de2ceae223916b9534f`；Network SHA256 `c1ec8636d39c66f6a223b44413047feede6468f161b2df6fed633ffb0c8c6536`。其他 11 个 Ext 的 tarball Git blob 与已接受候选完全一致。独立 16/16 SHA256/SHA512/Git blob 与实际模块、依赖/安装验证通过。

| SDK 变体 | JS/d.ts 文件 | dist bytes | SDK tgz bytes | 依赖/组合 |
| --- | ---: | ---: | ---: | --- |
| 完整 | 98 | 1271710 | 1389348 | SQLite、XState、YAML |
| light | 6 | 13859 | 5218 | 无三方依赖/Ext |
| remote-only | 32 | 270672 | 559846 | XState、YAML；无 SQLite、无 Ext |
| workflow | 32 | 270670 | 559867 | XState、YAML；Network/Solver/Asset，自动补 Data；无 SQLite |

变体 `private:true`，同内部版本按内容指纹区分，不是公开 npm 发布物。表中是 SDK 本体而非整个应用安装大小或性能指标。

## 4. 真实资格与限制

- Linux native Node22.12.0：13 包干净安装与完整性、25/25 受影响累计 Ext 测试（包括可选 PDF/媒体工具）、三模式 Workflow、三种私有 SDK 实装/严格 TS/实际执行。
- Windows native Node22.12.0：最终 SDK/Network 受影响回归2/2、三模式和真实 Linux→Windows 跨物理宿主调用（结果3600）、同样三种私有裁剪包实际独立安装与业务运行。其他 11 Ext 继承已接受的 Windows 证据；不是重新运行整个 Windows 历史矩阵。Windows 可选 PDF NOT_RUN，Linux 已实证。严格 TS 在 Linux 实证，不声称 Windows 重复严格编译。
- TCP 正常 FIN 排空后稳定 null EOF、WebSocket 正常关闭先消费已接收文本/二进制再明确关闭，独立新 probe PASS。P1-NET-01 CLOSED。
- 相关 [实际平台收据 #1619/7432463193](https://github.com/kaicreator-mm/domain-harness/issues/1619#issuecomment-7432463193)、[归档/test-only 继承 #1619/7432490075](https://github.com/kaicreator-mm/domain-harness/issues/1619#issuecomment-7432490075)、[最终裁决](https://github.com/kaicreator-mm/domain-harness/issues/1854#issuecomment-7432639615) 是精确资格来源。

## 5. 规范、后续及发布边界

[正式 Task DAG](./DomainHarness_v0.11.9_TASK_DAG.md) · [正式采用合同](./DomainHarness_v0.11.9_FINAL_SDK_ADMITTED_CONTRACT.md) · [Workflow/Composition](./DomainHarness_v0.11.9_WORKFLOW_COMPOSITION.md) · [Ext 能力目录](../engineering/DomainHarness_EXT_CAPABILITIES.json) · [职责边界分析](../engineering/DomainHarness_v0.11.9_BOUNDARY_ADJUSTMENT.md) · [唯一后续版本索引](./DomainHarness_v0.11.x_VERSION_ROADMAP.md)。

0.11.10 #1847 类型决策模型微调/进化；0.11.11 #1848 动态智能成果固化；0.11.12 #1849 已有领域资产进化。范围、编号保持不变，不自动开始下一版。原 SDK train 发布需单独 Owner 授权；开发交付收口不等于合并 train/main、Tag、GitHub Release 或 npm publish。PR 和版本主 Issue 保留发布门，不重复已经通过的技术审核。

## 6. 历史交付索引（非当前 pins）

[原四包交付文档 at 2dff0adf](https://github.com/kaicreator-mm/domain-harness/blob/2dff0adf6b184a445d25af470339757381385c0f/docs/product/DomainHarness_v0.11.9_DELIVERY.md) · [原四包归档](https://github.com/kaicreator-mm/domain-harness/tree/03c63baa73b145addf37c844fc6b40a4a863e982/artifacts/v0.11.9) · [原四包 qualification receipt](../../examples/qualification/installed/evidence/v0119-final.receipt.json) · [四批 Ext 归档](https://github.com/kaicreator-mm/domain-harness/tree/ac581bec3c86aeebda6f8897fba075a25cf293dc/artifacts/v0.11.9) · [职责迁移前归档](https://github.com/kaicreator-mm/domain-harness/tree/40b6a38a1e64cf086e2aaf13b37118da0e33de48/artifacts/v0.11.9)。只作历史追溯，不替代第 3 节当前工件。
