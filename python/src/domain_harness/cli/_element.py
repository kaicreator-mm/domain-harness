"""``CliElement``：无 shell 前台命令执行、超时、stdout/stderr 合计字节上限与取消回收。

语义对应 ``packages/domain-harness/src/standard-cli.ts``（TS 基线 ``7775242a``）：
``finish`` 幂等且第一个 stop 码胜出；非零退出码立即裁决 ``CLI_EXIT_<code>``（POSIX 信号终止为
``CLI_EXIT_SIGNAL``）；Linux 进程组在 ``start_new_session`` 下以 ``os.killpg`` 终止并只在 ``ESRCH``
视为组已消失；终止后 250 ms 未观察到退出裁决 ``CLI_REAP_TIMEOUT``。
"""
import asyncio
import errno
import os
import signal
import subprocess
import sys
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from domain_harness.base import (
    UNDEFINED,
    Undefined,
    is_safe_integer,
    to_well_formed,
)
from domain_harness.base._sentinel import is_undefined

from ._errors import CliError
from ._types import CliRunOptions

_MAX_LIMIT = 2_147_483_647
_DEFAULT_TIMEOUT_MS = 10_000
_DEFAULT_OUTPUT_LIMIT = 65_536
_DEFAULT_INPUT_LIMIT = 65_536
_REAP_SECONDS = 0.25
_READ_CHUNK = 65_536
# POSIX signal.SIGKILL (9); Windows 上无 SIGKILL 属性，非 Linux 实际终止走 proc.kill()，此处仅为跨平台可导入常量。
_SIGKILL = getattr(signal, "SIGKILL", signal.SIGTERM)


def _valid_limit(value: Any) -> bool:
    return is_safe_integer(value) and 1 <= value <= _MAX_LIMIT


def _is_group_platform() -> bool:
    """是否按 POSIX 进程组负责后代清理（对应 TS ``process.platform === 'linux'``）。"""
    return sys.platform == "linux"


def _opt_get(options: Any, key: str, default: Any) -> Any:
    if options is None or is_undefined(options):
        return default
    if isinstance(options, Mapping):
        return options.get(key, default)
    return getattr(options, key, default)


def _signal_aborted(signal_obj: Any) -> bool:
    if signal_obj is None:
        return False
    if isinstance(signal_obj, asyncio.Event):
        return signal_obj.is_set()
    return bool(getattr(signal_obj, "aborted", False))


class _Execution:
    """单次 ``CliElement.run`` 的进程、流、定时器与结算状态（每次调用独立实例）。"""

    def __init__(
        self,
        *,
        file: str,
        args: list[str],
        input_bytes: bytes | None,
        signal_obj: Any,
        timeout_ms: float,
        max_output_bytes: int,
        group: bool,
    ) -> None:
        self.file = file
        self.args = args
        self.input_bytes = input_bytes
        self.signal_obj = signal_obj
        self.timeout_ms = timeout_ms
        self.max_output_bytes = max_output_bytes
        self.group = group

        self.proc: asyncio.subprocess.Process | None = None
        self.chunks: list[bytes] = []
        self.size = 0
        self.settled = False
        self.exited = False
        self.exit_code: int | None = None
        self.signaled = False
        self.cleanup_ok = True
        self.stopping: str | None = None
        self.stdout_done = False
        self.stderr_done = False

        self.loop = asyncio.get_running_loop()
        self.done: asyncio.Future[str] = self.loop.create_future()
        self.timer_handle: asyncio.TimerHandle | None = None
        self.grace_handle: asyncio.TimerHandle | None = None
        self.tasks: list[asyncio.Task[None]] = []
        self.watch_task: asyncio.Task[None] | None = None
        self.unsubscribe: Callable[[], None] | None = None
        self._unsubscribed = False

    async def execute(self) -> str:
        try:
            await self._spawn()
            self._setup()
            return await self.done
        finally:
            await self._cleanup()

    async def _spawn(self) -> None:
        stdin_target = asyncio.subprocess.PIPE if self.input_bytes is not None else asyncio.subprocess.DEVNULL
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        try:
            self.proc = await asyncio.create_subprocess_exec(
                self.file,
                *self.args,
                stdin=stdin_target,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                shell=False,
                start_new_session=self.group,
                creationflags=creationflags,
            )
        except Exception:
            raise CliError("CLI_SPAWN") from None

    def _setup(self) -> None:
        assert self.proc is not None
        proc = self.proc
        if proc.stdout is None or proc.stderr is None:
            self.stop("CLI_STREAM")
            return
        for stream, is_stdout in ((proc.stdout, True), (proc.stderr, False)):
            self.tasks.append(asyncio.create_task(self._pump(stream, is_stdout)))
        self.watch_task = asyncio.create_task(self._watch_exit())
        self.tasks.append(self.watch_task)
        if self.input_bytes is not None:
            self.tasks.append(asyncio.create_task(self._write_stdin(self.input_bytes)))

        # 先安装超时与结算回调，再连接取消信号（对齐 standard-cli.ts:99-125）。
        self.timer_handle = self.loop.call_later(self.timeout_ms / 1000.0, self._on_timeout)
        if isinstance(self.signal_obj, asyncio.Event):
            event = self.signal_obj
            event_task = asyncio.create_task(self._wait_event(event))
            self.tasks.append(event_task)
            self.unsubscribe = lambda: event_task.cancel()
        elif self.signal_obj is not None:
            cb = self._on_abort
            self.signal_obj.add_callback(cb)
            self.unsubscribe = lambda: self.signal_obj.remove_callback(cb)

        # 注册期间可能同步触发取消或先发生取消；复查 aborted（standard-cli.ts:125）。
        if _signal_aborted(self.signal_obj):
            self._on_abort()

    async def _pump(self, stream: asyncio.StreamReader, is_stdout: bool) -> None:
        try:
            while True:
                chunk = await stream.read(_READ_CHUNK)
                if not chunk:
                    break
                if self.settled or self.stopping is not None:
                    continue
                self.size += len(chunk)
                if self.size > self.max_output_bytes:
                    self.stop("CLI_OUTPUT_LIMIT")
                elif is_stdout:
                    self.chunks.append(chunk)
        except asyncio.CancelledError:
            raise
        except Exception:
            self.stop("CLI_STREAM")
        finally:
            if is_stdout:
                self.stdout_done = True
            else:
                self.stderr_done = True
            self._maybe_finish_close()

    async def _write_stdin(self, data: bytes) -> None:
        assert self.proc is not None
        writer = self.proc.stdin
        if writer is None:
            self.stop("CLI_STDIN")
            return
        try:
            writer.write(data)
            await writer.drain()
            writer.close()
        except asyncio.CancelledError:
            raise
        except Exception:
            self.stop("CLI_STDIN")

    async def _watch_exit(self) -> None:
        assert self.proc is not None
        if self.group:
            # asyncio 的 wait() 在退出前挂起时，会等所有管道 EOF 才唤醒。
            # 同组后代若继承 stdout/stderr，就会与退出后清组互相等待。
            # returncode 由 asyncio 自己的子进程监视器在直接子进程退出时更新，
            # 仅读取缓存，不竞争 waitpid，也不延迟到管道关闭才向组发信号。
            while (code := self.proc.returncode) is None:
                await asyncio.sleep(0.005)
        else:
            code = await self.proc.wait()
        self.exited = True
        self.exit_code = code
        if self.settled:
            return
        if self.stopping is not None:
            self.finish(self.stopping)
            return
        if code != 0:
            label = "CLI_EXIT_SIGNAL" if code < 0 else f"CLI_EXIT_{code}"
            self.stop(label)
            return
        # Linux 上前台命令成功退出时也立即清理同组后代；非 Linux 只负责直接子进程。
        if self.group and not self.terminate():
            self.stop("CLI_CLEANUP_FAILED")
            return
        self._maybe_finish_close()

    async def _wait_event(self, event: asyncio.Event) -> None:
        await event.wait()
        self._on_abort()

    def _maybe_finish_close(self) -> None:
        if self.settled or self.stopping is not None or not self.exited:
            return
        # _watch_exit 的非零退出、stopping 及 _on_grace_timeout 已经结算，
        # 此处只处理正常退出并排空两条管道后的成功结果。
        if self.stdout_done and self.stderr_done:
            self.finish(None if self.exit_code == 0 else f"CLI_EXIT_{self.exit_code}")

    def finish(self, error: str | None = None) -> None:
        if self.settled:
            return
        self.settled = True
        self._unsubscribe_signal()
        if self.timer_handle is not None:
            self.timer_handle.cancel()
        if self.grace_handle is not None:
            self.grace_handle.cancel()
        if self.done.done():
            return
        if error is not None:
            self.done.set_exception(CliError(error))
        else:
            self.done.set_result(b"".join(self.chunks).decode("utf-8", "replace"))

    def terminate(self) -> bool:
        assert self.proc is not None
        if self.signaled:
            return self.cleanup_ok
        self.signaled = True
        if self.proc.pid is None:
            return self.cleanup_ok
        try:
            if self.group:
                os.killpg(self.proc.pid, _SIGKILL)
            elif not self.exited and self.proc.returncode is None:
                self.proc.kill()
        except OSError as exc:
            # 只有 ESRCH 被视为「组/进程已不存在」的成功（standard-cli.ts:83）。
            if exc.errno != errno.ESRCH:
                self.cleanup_ok = False
        except Exception:
            self.cleanup_ok = False
        return self.cleanup_ok

    def _close_streams(self) -> None:
        assert self.proc is not None
        if self.proc.stdin is not None:
            try:
                self.proc.stdin.close()
            except Exception:
                pass
        transport = getattr(self.proc, "_transport", None)
        getter = getattr(transport, "get_pipe_transport", None)
        if getter is not None:
            for fd in (1, 2):
                try:
                    pipe = getter(fd)
                    if pipe is not None:
                        pipe.close()
                except Exception:
                    pass

    def stop(self, code: str) -> None:
        if self.settled or self.stopping is not None:
            return
        self.stopping = code
        if not self.terminate():
            self.stopping = "CLI_CLEANUP_FAILED"
        self._close_streams()
        if self.exited or self.proc is None or self.proc.pid is None:
            self.finish(self.stopping)
            return
        self.grace_handle = self.loop.call_later(_REAP_SECONDS, self._on_grace_timeout)

    def _on_abort(self) -> None:
        self.stop("CLI_CANCELLED")

    def _on_timeout(self) -> None:
        self.stop("CLI_TIMEOUT")

    def _on_grace_timeout(self) -> None:
        if self.settled or self.stopping is None:
            return
        # 事件循环可能尚未送达退出通知。只确认退出，不替 asyncio 消费退出状态。
        if self.proc is not None and self._exit_observed(self.proc):
            self.finish(self.stopping)
            return
        self.finish("CLI_REAP_TIMEOUT")

    @staticmethod
    def _exit_observed(proc: asyncio.subprocess.Process) -> bool:
        if proc.returncode is not None:
            return True
        try:
            if sys.platform == "win32":
                # TerminateProcess 可能已写回退出码，但句柄仍未就绪；不用 Popen 缓存。
                import _winapi

                transport = getattr(proc, "_transport", None)
                popen = getattr(transport, "_proc", None) or getattr(proc, "_proc", None)
                return (
                    popen is not None
                    and _winapi.WaitForSingleObject(int(popen._handle), 0) == _winapi.WAIT_OBJECT_0
                )
            # POSIX Popen.poll 会 waitpid，导致 asyncio 随后误报退出码 255。
            info = os.waitid(os.P_PID, proc.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT)
            return info is not None and info.si_pid == proc.pid
        except ChildProcessError:
            # 已创建的直接子进程已被 watcher 回收，returncode 回调可能仍在排队。
            return sys.platform != "win32"
        except (AttributeError, ImportError, OSError, TypeError, ValueError, NotImplementedError):
            return False

    def _unsubscribe_signal(self) -> None:
        fn = self.unsubscribe
        if fn is None or self._unsubscribed:
            return
        self._unsubscribed = True
        try:
            fn()
        except Exception:
            pass

    async def _cleanup(self) -> None:
        # 无论正常结束、拒绝还是外层任务取消，都回收进程与管道、清理全部子任务（无孤儿、无泄漏句柄）。
        self.settled = True
        if self.timer_handle is not None:
            self.timer_handle.cancel()
        if self.grace_handle is not None:
            self.grace_handle.cancel()
        self._unsubscribe_signal()

        proc = self.proc
        if proc is not None:
            self._close_streams()
            try:
                # 外层任务取消可能发生在直接子进程退出与观察任务收敛之间。
                if self.group or proc.returncode is None:
                    self.terminate()
            except Exception:
                pass
            if self.watch_task is not None and not self.watch_task.done():
                try:
                    await asyncio.wait({self.watch_task}, timeout=_REAP_SECONDS)
                except Exception:
                    pass

        for task in self.tasks:
            if not task.done():
                task.cancel()
        if self.tasks:
            try:
                await asyncio.gather(*self.tasks, return_exceptions=True)
            except Exception:
                pass

        if proc is not None:
            transport = getattr(proc, "_transport", None)
            if transport is not None:
                try:
                    transport.close()
                except Exception:
                    pass

        if self.done.done() and not self.done.cancelled():
            try:
                self.done.exception()
            except Exception:
                pass


class CliElement:
    """可信前台 CLI 的通用执行 Element：无 shell、超时、stdout/stderr 合计字节限制和脱敏错误码。

    Linux 负责启动的进程组，其他平台仅负责直接子进程；不保证清理逃离进程组的后代。
    调用方负责选择可信可执行文件、参数、权限、输入输出验证和业务结果；非沙箱或授权器。
    """

    def __init__(self, timeout_ms: int = _DEFAULT_TIMEOUT_MS, max_output_bytes: int = _DEFAULT_OUTPUT_LIMIT) -> None:
        if is_undefined(timeout_ms):
            timeout_ms = _DEFAULT_TIMEOUT_MS
        if is_undefined(max_output_bytes):
            max_output_bytes = _DEFAULT_OUTPUT_LIMIT
        if not _valid_limit(timeout_ms) or not _valid_limit(max_output_bytes):
            raise CliError("CLI_INVALID_LIMIT")
        self._timeout_ms = float(timeout_ms)
        self._max_output_bytes = int(max_output_bytes)

    async def run(
        self,
        file: str,
        args: Sequence[str],
        options: CliRunOptions | None | Undefined = UNDEFINED,
    ) -> str:
        """运行受信前台命令并返回 UTF-8 解码后的 stdout；失败抛出 ``CliError``（``name == 'Error'``，message 为 ``CLI_*`` 码）。"""
        raw_limit = _opt_get(options, "maxInputBytes", UNDEFINED)
        limit = _DEFAULT_INPUT_LIMIT if (raw_limit is None or is_undefined(raw_limit)) else raw_limit
        if not _valid_limit(limit):
            raise CliError("CLI_INVALID_LIMIT")

        raw_signal = _opt_get(options, "signal", UNDEFINED)
        signal_obj = None if (raw_signal is None or is_undefined(raw_signal)) else raw_signal
        if _signal_aborted(signal_obj):
            raise CliError("CLI_CANCELLED")

        input_value = _opt_get(options, "stdin", UNDEFINED)
        has_input = not is_undefined(input_value)
        if has_input and not isinstance(input_value, str):
            raise CliError("CLI_INVALID_INPUT")
        input_bytes = None
        if has_input:
            # 避免对大块输入重复完成代理项修复和 UTF-8 编码。
            if len(input_value) > limit:
                raise CliError("CLI_INPUT_LIMIT")
            try:
                input_bytes = str.encode(input_value, "utf-8")
            except UnicodeEncodeError:
                input_bytes = to_well_formed(input_value).encode("utf-8")
            if len(input_bytes) > limit:
                raise CliError("CLI_INPUT_LIMIT")

        group = _is_group_platform()
        try:
            if not isinstance(file, str) or not file or "\x00" in file:
                raise ValueError("invalid executable")
            extra_args = list(args)
            for item in extra_args:
                if not isinstance(item, str) or "\x00" in item:
                    raise ValueError("invalid argument")
        except Exception:
            raise CliError("CLI_SPAWN") from None

        execution = _Execution(
            file=file,
            args=extra_args,
            input_bytes=input_bytes,
            signal_obj=signal_obj,
            timeout_ms=self._timeout_ms,
            max_output_bytes=self._max_output_bytes,
            group=group,
        )
        return await execution.execute()
