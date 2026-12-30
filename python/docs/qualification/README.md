# Python 核心 SDK 0.1.0 内部验收

本记录覆盖 AC09 至 AC11。修订版独立审核及验收见 [PR 2023](https://github.com/kaicreator-mm/domain-harness/pull/2023)。未授权发布。应用接入、真实训练、Ext、UI 和 Evolution 均在范围外。

## 工件与证据

本轮重新封存的源码提交为 `683efa95c36df90d4da753157153dbb5861e3b78`。交付包以两个原始文件的 SHA256 为准。

| 文件 | SHA256 |
|---|---|
| domain_harness-0.1.0-py3-none-any.whl | `18bcb111ba0c0dff86e7cf597ffbeb331c6505f4cd90e9c53e02a66cba0cf8e5` |
| domain_harness-0.1.0.tar.gz | `30386905ea283d48e854b661ebd3314d26949e4e3310fa4b5b4c98ba79349565` |

[前置任务表](tasks.tsv) 列出 24 个已合入任务的 PR、受审提交、集成提交和两种独立证据。事件号对应 PR 下的 issuecomment，汇录时两项同号。末项 V03 自身提交、复核和集成结果在上述 Issue 及 [版本记录](https://github.com/kaicreator-mm/domain-harness/issues/1956) 回填。[原生依赖双向复核](https://github.com/kaicreator-mm/domain-harness/actions/runs/52665940231/job/162985432422) 共 25 个节点、37 条边，全部匹配。

| 对照 | 结果与边界 |
|---|---|
| V01 复验 | 6,268 个唯一记录全部对照，其中 563 个校准 JS 与替身。102 个公开操作覆盖项包含通过 XState 子类验证的抽象 run。157 对类型用例、5 类篡改和额外限额授权对照通过。 |
| TS 0.11.11 | database/literal/int-keys-order 和 region-model/model-json-single-consumption 存在普通对象键次序差异，A01 按键集合比较。序列仍要求顺序一致。未解释差异为零。 |
| V02 复验 | R01 至 R08 的领域结果、SDK 结果与副作用一致。仅验证隔离消费者，不表示 R6 已接入。 |
| Linux x86_64 | 3.12.16 和 3.13.5 均完成四阶段。源码包重建 wheel 与原件摘要一致。 |
| [Windows AMD64](https://github.com/kaicreator-mm/domain-harness/actions/runs/52713164324) | 3.12.10 和 3.13.17 均完成四阶段。跨机传输前从本轮源码恢复两份字节一致的输入并核对 SHA256。Windows 独立重建的 wheel 摘要为 4187227fd0a061f335970c6dbb1034a883dd3e66ba506cfde135eb0fe877291f。未断定二进制差异成因，重建件不用于交付。 |

四份同目录 JSON 保存本轮实测结果。[第 1986 号登记复核](review-1986.md) 将原 29 行归为 25 项，9 项在基线已处理，15 项在 R29 修复或补验。剩余 R19 的两项回收竞态已修复，[批量调度实测](cli-r19.md) 说明有界验收通过和无限流过载的区别。同期审核、安装报告和回放结果均针对修订版。历史任务表与原 PR 保留首次交付记录。

[复验脚本](https://github.com/kaicreator-mm/domain-harness/tree/36707c92fc6d5cf804483ccd74d8daca251bac40/python/validation) 使用本轮工件。历史 V01 和 V02 的 TS 参考文件未变。Windows 复验使用 90928e68 中相同的平台脚本。修订版本号保持 0.1.0，务必以摘要区分离线包，建议装入全新环境。

## 复验与回退

1. 用 LF 检出受审版本。准备含 pip 的 Python 3.12 或 3.13 及 pytest。将离线交付包解压到独立目录，设置 DH_QUALIFICATION_KIT 指向包含两个原件、依赖 wheels、parity/、studio.json 和四份平台 JSON 的目录。保持原始证据只读。
2. 仓库根目录执行 `python -m pytest -q python/validation/qualification/`。入口核验封存报告、四平台回执和脚本摘要，并在当前平台全新复验。错包、缺文件、缺步骤、跳过或替换平台记录均阻断。使用 `PYTEST_DISABLE_PLUGIN_AUTOLOAD=1` 可隔离无关插件。
3. 独立重跑平台使用 `python -I python/validation/qualification/platform_check.py KIT`，将 KIT 换成上述路径。可在末尾指定另一个本机 CPython 解释器路径。比较输出 V03_RESULT，勿覆盖封存回执。联网仅在备齐依赖时使用，实际消费子进程采用环境白名单、空工具路径和 pip 离线安装。只有 SDK 与 PyYAML 进入运行环境。
4. 四阶段依次从原包、移位后的原包、源码独立重建包、备份原包创建不同环境，运行 YAML、JSON、会话，再卸载 SDK 并确认导入和包元数据均消失。首版回退演练使用隔离的原始工件备份及宿主数据哨兵，不声称已迁移真实应用或旧数据库。
5. 若任一检查失败，保留回执与错误，停止派发，关闭候选存储。按 [手册](../../README.md) 卸载并确认无法导入，移除首次安装环境，恢复原应用路径与配套备份。核对授权及外部效果后才恢复派发。勿把候选库写回原应用或跨语言复制私有表。
