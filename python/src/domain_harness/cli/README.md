# `domain_harness.cli` — 前台命令（B06）

移植 `packages/domain-harness/src/standard-cli.ts`（TS 基线 `7775242a`）。按 L2 合同从根包 `domain_harness` 不反向导出；调用方使用 `from domain_harness.cli import CliElement, CliRunOptions`。

## 公开声明（API.tsv `B06` 共 2 项）

| TS | Python | 形态 | 说明 |
|---|---|---|---|
| `CliElement` | `CliElement` | `class` | `__init__(self, timeout_ms: int = 10_000, max_output_bytes: int = 65_536)`；`run(self, file: str, args: Sequence[str], options: CliRunOptions \| None \| Undefined = base.UNDEFINED) -> Awaitable[str]`（`async def` 协程） |
| `CliRunOptions` | `CliRunOptions` | `TypedDict(total=False)` | 字段（键名与 TS 一致）：`stdin: str`、`signal: CliAbortSignal`、`maxInputBytes: int`，三者均可选 |

本模块另外导出错误类型 `CliError` 与窄信号协议 `CliAbortSignal`（并支持直接传 `asyncio.Event` 作 `signal`）。模块导入无文件、网络或子进程副作用。

## 构造与参数校验

- `timeout_ms` / `max_output_bytes`：必须是安全整数（`Number.isSafeInteger` 口径：原生 `int` 或整数值 `float`，排除 `bool`）且 `1 <= x <= 2_147_483_647`。非法时构造同步抛 `CliError('CLI_INVALID_LIMIT')`。显式传 `base.UNDEFINED`（或 oracle `UNDEFINED`）等价于缺省；传 `None`（对应 JS `null`）**不**套用默认值，而是 `CLI_INVALID_LIMIT`（与 JS 默认参数只对 `undefined` 生效一致）。
- `run` 预检（在任何子进程启动之前，顺序固定，先中先生效，均以 await 时的异常抛出）：
  1. `maxInputBytes`（`None` 或 `UNDEFINED` 时取默认 `65_536`）：非法 → `CLI_INVALID_LIMIT`；
  2. 信号已取消（`signal.aborted` 为真或 `asyncio.Event.is_set()`）→ `CLI_CANCELLED`；
  3. `stdin` 非 `UNDEFINED` 且不是 `str`（`None`、`0`、`False`、bytes 等）→ `CLI_INVALID_INPUT`；
  4. `stdin` 的 UTF-8 字节数（孤立代理项按 U+FFFD 计 3 字节）**严格大于** `maxInputBytes` → `CLI_INPUT_LIMIT`；恰好等于上限允许。

## 执行与返回语义

- 使用 `asyncio.create_subprocess_exec(file, *args, shell=False, ...)`，不经 shell；参数元素原样传递（含空格、中文、空字符串原样保留）。
- `stdin` 缺省（或为 `UNDEFINED`）时子进程 `stdin` 为 `DEVNULL`；`stdin` 为字符串（含空串 `""`）时使用 `PIPE`，写入 UTF-8 字节后关闭输入（孤立代理项按 U+FFFD 编码）。
- stdout 与 stderr 由独立 asyncio 任务**并行排空**，避免大输出管道缓冲写满导致子进程死锁。字节上限按 stdout 与 stderr **合计字节数**累计；stderr 只计字节，不进入返回字符串。
- 成功（退出码 0 且流读取至 EOF）返回全部 stdout 字节拼接后按 WHATWG UTF-8 非严格替换规则解码的字符串（非法序列替换为 U+FFFD，**不剥离**开头 UTF-8 BOM，与 `Buffer.toString('utf8')` 一致；跨 chunk 切分的多字节序列在拼接后统一解码）。
- 裁决幂等（`finish` 幂等，第一个 stop 码胜出）：
  - 超时触发 `CLI_TIMEOUT`；取消触发 `CLI_CANCELLED`；输出超限触发 `CLI_OUTPUT_LIMIT`；stdin 写入失败触发 `CLI_STDIN`；stdout/stderr 流错误触发 `CLI_STREAM`。
  - 非零退出码触发 `CLI_EXIT_<code>`；POSIX 信号终止（Python `returncode < 0`，对应 Node `exit` 事件 `code === null`）为 `CLI_EXIT_SIGNAL`。
  - 启动失败（不存在可执行、空 `file`、NUL 字符、非字符串元素、不可迭代 `args` 等）→ `CLI_SPAWN`。
  - 终止失败 → `CLI_CLEANUP_FAILED`；终止后 250 ms 内仍未观察到进程退出 → `CLI_REAP_TIMEOUT`。

## 错误类型与脱敏

所有错误均为 `CliError`（`Exception` 子类），对应 TS `new Error(code)`：

- `exc.name == 'Error'`（类属性）、`str(exc) == exc.code == '<错误码>'`；
- `code` 存于 `__slots__`，实例 `__dict__` 为空，TV `err` 编码恰为 `{"t":"err","v":{"name":"Error","message":code,"fields":[]}}`；
- message **只含错误码**，不含 stderr 文本、文件路径、PID 或底层 OS 错误信息。

## 取消信号接口（本模块定义，W01/W02 可复用）

`CliAbortSignal` 是窄 `Protocol`（不从其它能力模块导入）：

- 属性 `aborted: bool`（`True` 表示已取消）；
- 方法 `add_callback(callback, once=True)`：注册无参回调 `Callable[[], None]`，`once` 默认 `True`；
- 方法 `remove_callback(callback)`：移除同一回调对象。

`run` 在订阅前检查 `aborted`，订阅后复查 `aborted`（覆盖订阅期间同步发生取消的竞态），并在结算/清理时调用 `remove_callback` 移除监听（多次调用后监听器不残留）。若 `signal` 是 `asyncio.Event`，则 `is_set()` 视为已取消，内部等待任务在结算时取消并回收。`signal` 也支持 `asyncio.Event` 与协议对象之外的自定义实现。

## 平台与进程回收边界（与 TS 合同一致）

- **Linux**：`start_new_session=True` 启动新进程组（pgid = 子进程 pid）；终止用 `os.killpg(pid, SIGKILL)`，仅 `errno.ESRCH` 视为组已消失的成功，其他错误（如 `EPERM`）算清理失败；直接子进程退出后立即按状态清组，成功时继续排空两条管道。Linux 每 5 ms 检查 asyncio 子进程监视器写入的 returncode 缓存，不调用 waitpid，也不等待后代继承的管道 EOF；实际调度延迟取决于事件循环。外层取消仍由幂等清组兜底。
- **非 Linux（含 Windows、macOS）**：只负责直接子进程（`proc.kill()`），退出码 0 时不额外杀同组后代；合同明确「不保证清理逃离进程组的后代」。Windows 附加 `creationflags=subprocess.CREATE_NO_WINDOW`（对应 TS `windowsHide: true`）。
- 正常返回、错误抛出或外层 `asyncio` 任务被取消（`CancelledError`）时，`run` 的 `finally` 都会取消定时器与取消信号订阅、关闭 stdin/stdout/stderr 管道、回收全部子任务并在退出前确认子进程已终止回收（`finally` 有界等待兜底 + subprocess transport 关闭），因此不会在返回后遗留孤儿直接子进程或 `ResourceWarning`。

## 与 TS / 任务书说明的已解释差异

1. **非字符串 `args` 元素的处理**：任务书 §9 与 L2 类型 `args: Sequence[str]` 要求 Python 侧每个参数元素必须是字符串，故 Python 对非 `str` 元素抛 `CLI_SPAWN`。实测本机 Node v22.23.3 的 `spawn` 对数字、布尔、`null`、对象（乃至 `undefined`/`Symbol`）会按 `String()` 字符串化后传递（例如 `[123]` 变成 `'123'` 传给 node 导致脚本文件找不到而退出 1，即 `CLI_EXIT_1` 而非 `CLI_SPAWN`），而非任务书括注所写的「非字符串参数由 spawn 抛错」。非可迭代 `args`、含 NUL 的参数/路径在 TS 与 Python 中均一致产生 `CLI_SPAWN`。因此参照场景不收录非字符串元素的跨语言期望，该规则由 Python 直接测试按任务书合同验证。
2. **错误对象载体**：TS 抛原生 `Error`，Python 以 `CliError`（`name='Error'`、无额外可枚举字段）承载同一错误码，`dh_oracle` TV `err` 编码与 TS 逐字段一致；`CliError` 额外提供 `.code` 便于 Python 调用方判别（不影响 `__dict__` 与 `fields`）。
3. **取消信号方法名**：Python 按任务书 §9 使用窄协议 `add_callback`/`remove_callback`/`aborted`（并兼容 `asyncio.Event`），对应 TS 的 DOM `addEventListener('abort', cb, {once: true})`/`removeEventListener`/`aborted`。
4. **POSIX 信号死亡表示**：Node `exit` 回调 `code === null` 对应 Python `returncode < 0`（负数绝对值为信号号），统一映射为 `CLI_EXIT_SIGNAL`。Windows 无 POSIX 信号退出状态，两端均报告数值退出码（具体数值取决于终止方式：Node `SIGTERM` 用退出码 1，CPython `os.kill` 用信号值），均走 `CLI_EXIT_<n>`。
5. **250 ms 回收宽限检查**：Python 协程唤醒比 Node 原生 `'exit'` 回调多若干事件循环 `call_soon` 排队环节（Proactor 下 `proc.wait()` 还等管道断开）。为避免进程已退出但 wakeup 尚未调度时被误判 `CLI_REAP_TIMEOUT`，宽限到期回调先读 `proc.returncode` 并用底层 `Popen.poll()` 复核；确认未退出才真正报 `CLI_REAP_TIMEOUT`。该差异只消除假阳性，不改变真实未回收进程在 250 ms 后报 `CLI_REAP_TIMEOUT` 的合同（已由故障注入测试验证）。
6. **asyncio 私有属性依赖**（RV-B06-4）：管道强制关闭与宽限复核读取 asyncio 的私有属性——`_element.py:273-282` 经 `proc._transport.get_pipe_transport(fd)` 关闭 stdout/stderr 管道，`_element.py:307-315` 经 `proc._transport._proc` / `proc._proc` 拿到底层 `Popen` 做 `poll()` 复核。两处均用 `getattr` 探测并以 `try/except Exception` 兜底，属性缺失或抛错时退化为宽松路径（管道只走 `stdin.close()` 与任务取消、复核退回 `proc.returncode`），不影响合同终态码；但 CPython 大版本升级若改动这些私有结构，需回归复核本模块的关闭与宽限路径。

## TS 行为观察与疑点（保留记录，未修改 TS 参照）

- **非零退出立即结算 vs 输出上限**：`standard-cli.ts:117-118` 在 `'exit'` 且退出码非 0 时立即 `stop` 并 `finish`（不等 `'close'`），而管道 `'data'` 事件可能先于或后于 `'exit'` 到达。因此「子进程瞬间写超量输出并立刻非零退出」时，`CLI_OUTPUT_LIMIT` 与 `CLI_EXIT_<code>` 取决于数据块到达顺序。Python 端口保留同一裁决顺序；确定性参照场景中的超限用例让子进程写后驻留、非零退出用例 stderr 输出远低于上限，消除该竞态。
- **非 Linux 终止失败但进程仍未退出的终态**：`standard-cli.ts:90` 在 `terminate()` 失败时把 `stopping` 改成 `'CLI_CLEANUP_FAILED'`，但 `:94-96` 在子进程尚未退出时仍启动 250 ms grace 定时器，到期执行 `finish('CLI_REAP_TIMEOUT')`。因此在非 group 平台上「kill 失败且进程熬过宽限期」的最终拒绝码是 `CLI_REAP_TIMEOUT`（不是 `CLI_CLEANUP_FAILED`），只有宽限期内观察到退出（或 Linux 退出码 0 时的组清理失败且未继续走超时路径）才以 `CLI_CLEANUP_FAILED` 结算。Python 完整复现了这一顺序，两种结果分别由故障注入测试覆盖。
- **Python 3.13 Proactor `wait()` 语义**：`asyncio` 的 `Process.wait()` 在 Windows 上等 `_SubprocessTransport` 全部管道断开后才唤醒 `wait` 等待者（偏 `'close'` 而非纯 `'exit'`）；配合上面的宽限复核与本模块的流回收，不影响合同终态码。

## 验证与参照记录

- 测试入口：`python -B -m pytest -q -p no:cacheprovider python/tests/cli/`。
- 参照回放与行为测试对回收竞态的两层收口：`stop(code)` 是所有终止路径的唯一入口，五个码调用它时子进程仍存活并挂同一个 250 ms 回收宽限——`CLI_STREAM`、`CLI_OUTPUT_LIMIT`、`CLI_STDIN`、`CLI_CANCELLED`、`CLI_TIMEOUT`；整机高负载下宽限可被超过，「进程已终止但退出未在宽限内被观察到」时按合同落 `CLI_REAP_TIMEOUT`，TS 参照在同一环境竞态下同样如此，候选并无缺陷。**第一层（参照回放，`python/tests/cli/test_reference.py` 的 `drive()`）**保持合同配置 250 ms：仅当差异恰为一处 `/actual/value/v/message`、实际恰为 `CLI_REAP_TIMEOUT`、期望为上述五个码之一时，对同一用例就地重跑，至多重试 3 次（含首次最多 4 次执行），每次重试间隔约 0.2 秒并在触发时向标准输出打印用例名、执行序号与实际码留痕；任一次与 TS 期望一致即通过，任何其他差异（含 `CLI_EXIT_*` 与成功退出后的 `CLI_CLEANUP_FAILED`——它们出现时进程已退出、不挂宽限）立即失败；4 次均为 `CLI_REAP_TIMEOUT` 时按原断言失败（断言信息注明已重试 3 次仍为该码）。**第二层（行为测试，`python/tests/cli/test_cli_behavior.py`）**验证的是「哪条路径给出哪个终止码」而非宽限时长：模块级 autouse fixture 把 `_REAP_SECONDS` 放宽到 5.0 秒，使终止路径码断言不受环境负载影响；两个专项宽限用例（`test_non_group_cleanup_failed_when_kill_raises_then_process_exits_in_grace`、`test_reap_timeout_when_kill_does_not_reap_and_then_real_cleanup`）在用例内显式钉住 250 ms 合同值（用例内 setattr 晚于 autouse 生效、覆盖之），宽限时长本身由参照回放与这两个专项用例覆盖。该 fixture 只作用于行为测试模块、不进 conftest.py，参照回放因此保持合同配置。
- TS 参照录制（Node 22，`ts_sha=7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5`）：
  `node python/tests/cli/ts/record.mjs --sdk <固定 TS 构建目录> --out python/tests/cli/reference --label a`（`--label b` 同理；`--sdk` 必填或取环境变量 `DH_TS_SDK`，两者都缺时录制器打印 usage 并非零退出），两次独立进程输出 `ts-record-a.jsonl` 与 `ts-record-b.jsonl` 逐字节一致。
- **TS 参照中无用例的五个错误码（RV-B06-3）**：`CLI_STDIN`、`CLI_STREAM`、`CLI_CLEANUP_FAILED`、`CLI_REAP_TIMEOUT`、`CLI_EXIT_SIGNAL` 在 TS 参照记录里没有用例——win32 录制端无法确定性产生这些故障（stdin 写失败、流读取错误、kill 失败、宽限超时、POSIX 信号死亡），按 PROTOCOL §4 允许不收录；其行为覆盖来自 Python 侧按 TS 源码（`standard-cli.ts` 对应分支）的故障注入测试：`test_stdin_write_failure_maps_to_cli_stdin`、`test_stream_fault_maps_to_cli_stream_and_reaps_child`、`test_non_group_cleanup_failed_when_kill_raises_then_process_exits_in_grace`（连同 `test_group_exit0_cleanup_and_esrch_only_tolerance` 覆盖 `EPERM`/`EIO` 变体）、`test_reap_timeout_when_kill_does_not_reap_and_then_real_cleanup`、`test_signal_exit_code_vs_exit_code_platform_semantics`（均在 `python/tests/cli/test_cli_behavior.py`）。
- 手工期望：`python/tests/cli/manual/expectations.json` 共 81 条（先于参照提交，逐条 `note` 标注 `standard-cli.ts` 行号或 Node/Unicode 规则）。首录后 2 条因人工 hex/UTF-8 推导笔误不符（`utf8-bom-preserved` 输入 hex 少写一个 nibble 导致只含 BOM；`utf8-split-multibyte` 中 `F0 9F 98 80` 实为 U+1F600 `😀`），初录 `expected` 与 `input` 原样保留在 git 历史 `fd4a61ab` 中，随后在独立修正提交 `42f13bfd` 仅修正人工期望并追加 `CORRECTION:` 说明（TS `expected` 与输入零改动）。最终 `manual_total = 81`、`manual_mismatch = 0`、`equal = true`。活文件并非只被读取一次就冻结：`test_reference.py::test_live_manual_file_equals_embedded_reference_manual` 每次把它与 `ts-record-a.jsonl` 内嵌 `manual` 重新交叉核对（同 `case` 条目结构完全相等、`manual` 为 `null` 的记录在活文件中无对应键、活文件键集合与参照带 `manual` 的 case 集合不多不少、条数等于 `manifest.json` 的 `manual_total`、`dh_oracle.diff_manual` 重算不符清单等于 `manifest.json` 的 `manual_mismatch`），任何一侧的事后改动都会被发现。
- 参照目录 `.gitattributes` 以 `reference/*.jsonl -text`、`reference/*.json -text` 保证 LF 精确字节不被 `autocrlf` 改写；`ts/doubles.json` 为白名单格式文件（全部场景 `doubles` 为空，不需新替身）。
