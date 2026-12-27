"""``domain_harness.cli``：可信前台命令执行（B06，移植 TS ``standard-cli.ts``）。

公开声明（API.tsv ``B06`` 共 2 项）：
- ``CliElement(timeout_ms=10_000, max_output_bytes=65_536)``：构造参数须为 ``[1, 2_147_483_647]`` 内的
  安全整数（``Number.isSafeInteger`` 口径，布尔不算数值），否则同步抛 ``CliError('CLI_INVALID_LIMIT')``。
  ``run(file, args, options=base.UNDEFINED) -> Awaitable[str]`` 不经 shell 执行受信可执行文件与参数向量，
  成功返回按 WHATWG UTF-8 非严格解码（不剥离 BOM）的 stdout 字符串。
- ``CliRunOptions``：``TypedDict(total=False)``，字段 ``stdin: str``、``signal: CliAbortSignal``、
  ``maxInputBytes: int``（默认 ``65_536``），键名与 TS 字段名保持一致。

错误口径（全部为 ``CliError``，对应普通 ``Error``：``name == 'Error'``、``str(exc) == exc.code``、实例无自有可枚举额外字段）：
- 调用前：``maxInputBytes`` 非法 ``CLI_INVALID_LIMIT``；已取消 ``CLI_CANCELLED``；``stdin`` 非字符串
  ``CLI_INVALID_INPUT``；``stdin`` UTF-8 字节数超上限 ``CLI_INPUT_LIMIT``（依次判定，先中先生效）。
- 启动与流：可执行不存在或参数含 NUL/类型非法等启动失败 ``CLI_SPAWN``；stdin 写入失败 ``CLI_STDIN``；
  stdout/stderr 读取流错误 ``CLI_STREAM``。
- 终止：超时 ``CLI_TIMEOUT``；取消 ``CLI_CANCELLED``；stdout+stderr **合计**字节超 ``max_output_bytes``
  ``CLI_OUTPUT_LIMIT``；退出码非 0 为 ``CLI_EXIT_<code>``（POSIX 信号死亡为 ``CLI_EXIT_SIGNAL``）；
  终止失败 ``CLI_CLEANUP_FAILED``；终止后 250 ms 内未观察到退出 ``CLI_REAP_TIMEOUT``。
- 裁决幂等，第一个 stop 码胜出；非零退出码优先触发对应 ``CLI_EXIT_<code>`` 并回收；错误 message 不含 stderr、路径或内部异常文本。

取消信号接口（本模块定义，不从其它能力模块导入；W01/W02 可复用同一口径）：
- ``CliAbortSignal`` Protocol：属性 ``aborted: bool``、方法 ``add_callback(callback, once=True)``（无参回调，
  ``once`` 默认 ``True``）与 ``remove_callback(callback)``。
- ``run`` 同时直接接受 ``asyncio.Event``（``is_set()`` 为已置位/已取消）。

进程与平台边界：使用 ``asyncio.create_subprocess_exec(..., shell=False)``；Linux 上
``start_new_session=True`` 并以 ``os.killpg(pid, SIGKILL)`` 终止进程组（仅 ``ESRCH`` 视为组已消失），
其它平台终止直接子进程（``proc.kill()``）；Windows 附加 ``subprocess.CREATE_NO_WINDOW``。
不 stdin 输入时子进程 stdin 为 ``DEVNULL``；stdout/stderr 由并行任务排空。无论成功、失败还是外层
任务取消，返回或抛出前均完成子进程回收与管道清理。
"""
from ._element import CliElement
from ._errors import CliError
from ._types import CliAbortSignal, CliRunOptions

__all__ = ["CliAbortSignal", "CliElement", "CliError", "CliRunOptions"]
