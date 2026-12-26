"""``domain_harness.cli`` 类型样例（标准库 ``typing.assert_type``，mypy/pyright 可直接检查）。

文件本身也由 ``test_typing.py`` 实际执行：在真实受控子进程上验证 ``run`` 返回 ``str``、
``CliRunOptions`` 各字段组合以及 ``CliAbortSignal`` 结构实现。
"""
from collections.abc import Callable
from typing import assert_type

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.cli import CliAbortSignal, CliElement, CliRunOptions


class _SampleSignal:
    """Structural implementation of ``CliAbortSignal`` (checked statically and at runtime)."""

    def __init__(self) -> None:
        self.aborted = False
        self._callbacks: list[Callable[[], None]] = []

    def add_callback(self, callback: Callable[[], None], once: bool = True) -> None:
        self._callbacks.append(callback)

    def remove_callback(self, callback: Callable[[], None]) -> None:
        self._callbacks = [cb for cb in self._callbacks if cb is not callback]


def check_sync_types() -> None:
    """Synchronous constructor / type alias / sentinel assertions."""
    cli = CliElement()
    assert_type(cli, CliElement)
    assert_type(CliElement(1_500, 8_192), CliElement)

    empty_opts: CliRunOptions = {}
    assert_type(empty_opts, CliRunOptions)
    full_opts: CliRunOptions = {"stdin": "abc", "signal": _SampleSignal(), "maxInputBytes": 128}
    assert_type(full_opts, CliRunOptions)

    assert isinstance(empty_opts, dict) and isinstance(full_opts, dict)
    assert_type(full_opts["stdin"], str)
    assert_type(full_opts["maxInputBytes"], int)

    signal_impl = _SampleSignal()
    sig: CliAbortSignal = signal_impl
    assert_type(sig, CliAbortSignal)
    assert_type(sig.aborted, bool)

    assert_type(UNDEFINED, Undefined)


async def check_async_types(executable: str, args: list[str]) -> str:
    """Awaitable ``run`` result assertion, executed for real against a controlled child."""
    cli = CliElement(5_000, 65_536)
    plain: str = await cli.run(executable, args)
    assert_type(plain, str)

    with_opts = await cli.run(executable, args, {"stdin": "typed-input", "maxInputBytes": 64})
    assert_type(with_opts, str)

    default_opts = await cli.run(executable, args, UNDEFINED)
    assert_type(default_opts, str)
    return with_opts
