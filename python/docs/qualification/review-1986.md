# Python SDK 0.1.0 · 第 1986 号登记复核

以版本提交 0e30e310 的 [原登记表](https://github.com/kaicreator-mm/domain-harness/issues/1986) 为基线。按问题及其验证方式去重，同一 D02 根对象问题合并四行，stdin 墙钟失败合并两行。第 255 行还包含独立的 PID 时序问题，单独保留。原始编号见 [observations.tsv](observations.tsv)。

| 组 | 原表行号 | 状态 | 审核与处置 |
|---|---|---|---|
| R01 | 13 | 基线已处理 | 字节码开关已按 AST 常量检查，单双引号等价。本次另修 V01、V02 的子进程启动参数。 |
| R02 | 28 | 本次修复 | 新增稀疏向量 TS 录制与 Python HOLE 用例。两端拒绝并报告 DH_STD_QUERY_VECTOR_VALUE。 |
| R03 | 30 | 本次修复 | 数组快照按对象参与投影和身份去重，无 status 时继续等待。见 actor/test_workflow.py。 |
| R04 | 52 | 本次修复 | 补录空 AST 和输入根 -0，分别为 EXPRESSION_INVALID 和 EXPRESSION_INPUT。 |
| R05 | 54 | 基线已处理 | database/README.md 第 9 项已披露返回全新 list/dict 的语言差异。保留冻结的 Python 返回类型。 |
| R06 | 55 | 本次修复 | 新 TS 探针仅替换测试进程内的驱动构造器，实测关闭失败、毒化阻断、重试关闭、重复关闭，Python 故障代理核对四步。 |
| R07 | 56 | 本次修复 | 基线已去除对 CPython 报错措辞的依赖。复核发现 ?3 后续参数的上界偏低，现按顺序累计。混合匿名、编号、命名三列与 TS 均返回 NULL。 |
| R08 | 62 | 基线已处理 | HTTP 和模型共用 _host.py 的主机规范化，已替换旧 IDNA 路径。范围仍以冻结输入域为准，不宣称实现全部 WHATWG URL。 |
| R09 | 66 | 本次修复 | 非可迭代 keys 与空 limits 抛错对照。独立初审发现类数组对象的优先级错误，已补 length=0、超限、稀疏、稠密四个 TS 对照。非法值的任意 JS 隐式转换不作保证。 |
| R10 | 80 | 本次修复 | 正常关闭分支已说明非零退出路径。为回收竞态容差增加精确五码、CLI_SPAWN 等反例及多差异拒绝测试。 |
| R11 | 88 | 基线已处理 | oracle/README.md 中原工作站固定路径已清理。 |
| R12 | 89 | 基线已处理 | expression/helpers.py 在未指定 DH_B04_TMP_DIR 时使用系统临时目录。 |
| R13 | 122 | 基线已处理 | 适配器缺失属性已使用 UNDEFINED 和短路检查，缺 limits 时保留 TS 异常，见 typed 构造器测试。 |
| R14 | 127 | 本次修复 | 续接 stamp 包含修订键和值，同一键改变修订值后拒绝旧轮次。排序仍按码点，不等同不同宿主的 ICU 顺序。 |
| R15 | 128 | 本次修复 | contextBytes 计算转义后的 JSON 字节。safeDetail 同时校验遍历预留和最终字节，覆盖布尔、数字、UTF-16 键长和数组循环。 |
| R16 | 137 | 基线已处理 | 数据库重复列已有 test_duplicate_column_names_last_column_wins 与 TS 记录，select 和事务读取均以后列为准。 |
| R17 | 163 | 基线已处理 | 已复核数组 model 的属性判断，以及 HTTP 头显式 undefined 的字符串转换。 |
| R18 | 198 | 本次修复 | 拒绝条件改用解析规范化地址时的同一份组件。补测特殊斜杠写法，不保留被拒凭据。私有 href 不承诺还原被拒地址。 |
| R19 | 210 | 已修复竞态，过载继续观察 | [专项复验](cli-r19.md) 修复两条回收竞态，保留原 250 ms 宽限。宿主按组调度通过，Windows 高并发无约束对照仍可能超时。 |
| R20 | 218 | 基线已处理 | ToNumber 已使用 Cannot convert a BigInt value to a number，区别于混合算术。已有独立文案测试。 |
| R21 | 234,242,261,272 | 本次修复 | 同一挂钩登记根因。内置 dict/list 按身份保留，调用方须在 finally 中释放。可弱引用对象沿用弱引用。旧 detach 按 TS 删除同一根的当前登记。 |
| R22 | 255 | 本次修复 | 据 PR #2011，除 stdin 外还涉及进程组 PID 文件。改为从真实 spawn 返回值取 PID，保留 400 ms、SIGKILL 和已退出断言。stdin 见第 262 行。 |
| R23 | 262,273 | 本次修复 | 同一 stdin 墙钟用例。减少重复转换，常规 UTF-8 单次编码，代理项仍按 JS 修复。保持原 5 秒断言。 |
| R24 | 264 | 本次修复 | HTTP 文档区分两次请求和不同断开阶段，删除无证据的因果推断。 |
| R25 | 265 | 本次修复 | 在 codec/README.md 勘误 resolveDurableLimits 与 decodePolicy 源行号。未修改 321 条冻结手工期望。 |

## 复现

在 Node 24 下将构建好的固定 TS 0.11.11 目录作为唯一参数传给 python/validation/observations/probe.mjs，将两次标准输出与同目录 reference.json 逐字节核对。此处只补录遗漏，不覆盖原 6,268 条参考记录。安装封存 wheel 后，从仓库根执行 `python -I python/validation/observations/check.py`。稀疏数组的 HOLE 表示需要测试工具，在 python/tests/query/test_semantics.py 单独验证。

对 CLI 运行三项原有检查共五轮，覆盖 concurrent、stdin_write_failure_maps_to_cli_stdin 和 group_terminate_uses_killpg_on_child_pid_sigkill。失败时保留原始差异，不放宽回收时限。并发用例是嵌套结果数组，既有重试仅适用于单个顶层终态错误。没有原始差异时，不能判定该次失败命中过重试条件。完整复验见本目录 README.md。
