# Python 核心 SDK 0.1.0 内部验收

本记录覆盖 AC09 至 AC11。合并裁定和独立复核见 [V03](https://github.com/kaicreator-mm/domain-harness/issues/1981)。未授权发布。应用接入、真实训练、Ext、UI 和 Evolution 均在范围外。

## 工件与证据

G01 集成源码为 `e2b6a1d4171a4ca49e4b30f99a1eb840ee3122ed`。交付包以两个原始文件的 SHA256 为准。

| 文件 | SHA256 |
|---|---|
| domain_harness-0.1.0-py3-none-any.whl | `9332518d7a36b6826f3f48f0ab29284051c213096a491a2784a25c7fd7394b28` |
| domain_harness-0.1.0.tar.gz | `88cf2ff8c33382c00c24031040c6dfd15444c741fe3aff63c863be8602aa1870` |

[前置任务表](tasks.tsv) 列出 24 个已合入任务的 PR、受审提交、集成提交和两种独立证据。事件号对应 PR 下的 issuecomment，汇录时两项同号。末项 V03 自身提交、复核和集成结果在上述 Issue 及 [版本记录](https://github.com/kaicreator-mm/domain-harness/issues/1956) 回填。[原生依赖双向复核](https://github.com/kaicreator-mm/domain-harness/actions/runs/52665940231/job/162985432422) 共 25 个节点、37 条边，全部匹配。

| 对照 | 结果与边界 |
|---|---|
| [V01](https://github.com/kaicreator-mm/domain-harness/pull/2021) | 6,268 个唯一记录全部对照，其中 563 个校准 JS 与替身。102 个公开操作覆盖项包含通过 XState 子类验证的抽象 run。157 对类型用例、5 类篡改和额外限额授权对照通过。 |
| TS 0.11.11 | database/literal/int-keys-order 和 region-model/model-json-single-consumption 存在普通对象键次序差异，A01 按键集合比较。序列仍要求顺序一致。未解释差异为零。 |
| [V02](https://github.com/kaicreator-mm/domain-harness/pull/2020) | R01 至 R08 的领域结果、SDK 结果与副作用一致。仅验证隔离消费者，不表示 R6 已接入。 |
| Linux x86_64 | 3.12.16 和 3.13.5 均完成四阶段。源码包重建 wheel 与原件摘要一致。 |
| [Windows AMD64](https://github.com/kaicreator-mm/domain-harness/actions/runs/52666784700) | 3.12.10 和 3.13.17 均完成四阶段。跨机传输前从 G01 恢复两份字节一致的输入并核对 SHA256。Windows 独立重建的 wheel 摘要为 82092c3ce61bf98b4e595f2b62ca308d87acd23fa4e0a05c7e3087c837afcd74。未断定二进制差异成因，重建件不用于交付。 |

四份同目录 JSON 保存实测结果。*observations.tsv* 按 [#1986](https://github.com/kaicreator-mm/domain-harness/issues/1986) 登记表顺序逐条索引 275 行。已复核表示有对应复审或后续检查，过程记录保留历次失败和勘误，并非新增缺陷。仍开放的 29 行含重复观察，主要涉及额外参考样本、非法输入、非弱引用容器、计时波动和文档。RV-M01-12 已由 [HYG6](https://github.com/kaicreator-mm/domain-harness/pull/2014) 处理。保留原登记，未将非阻断项视作已修。新增观察为 R04 可补 C50 与 D2 状态相反的场景。

## 复验与回退

1. 用 LF 检出受审版本。准备含 pip 的 Python 3.12 或 3.13 及 pytest。将离线交付包解压到独立目录，设置 DH_QUALIFICATION_KIT 指向包含两个原件、依赖 wheels、parity/、studio.json 和四份平台 JSON 的目录。保持原始证据只读。
2. 仓库根目录执行 `python -m pytest -q python/validation/qualification/`。入口核验封存报告、四平台回执和脚本摘要，并在当前平台全新复验。错包、缺文件、缺步骤、跳过或替换平台记录均阻断。使用 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 可隔离无关插件。
3. 独立重跑平台使用 `python -I python/validation/qualification/platform_check.py KIT`，将 KIT 换成上述路径。可在末尾指定另一个本机 CPython 解释器路径。比较输出 V03_RESULT，勿覆盖封存回执。联网仅在备齐依赖时使用，实际消费子进程采用环境白名单、空工具路径和 pip 离线安装。只有 SDK 与 PyYAML 进入运行环境。
4. 四阶段依次从原包、移位后的原包、源码独立重建包、备份原包创建不同环境，运行 YAML、JSON、会话，再卸载 SDK 并确认导入和包元数据均消失。首版回退演练使用隔离的原始工件备份及宿主数据哨兵，不声称已迁移真实应用或旧数据库。
5. 若任一检查失败，保留回执与错误，停止派发，关闭候选存储。按 [手册](../../README.md) 卸载并确认无法导入，移除首次安装环境，恢复原应用路径与配套备份。核对授权及外部效果后才恢复派发。勿把候选库写回原应用或跨语言复制私有表。
