"""内部时钟协议与系统/测试时钟实现。"""
from __future__ import annotations

import time
from collections.abc import Iterable
from typing import Protocol, runtime_checkable

from ._pytypes import is_type_instance


@runtime_checkable
class Clock(Protocol):
    """内部时钟协议：``now()`` 返回 Unix 纪元毫秒整数（对应 JS ``Date.now()``）。"""

    def now(self) -> int: ...


class SystemClock:
    """系统墙钟实现（毫秒精度整数，只依赖标准库 ``time``）。"""

    __slots__ = ()

    def now(self) -> int:
        return time.time_ns() // 1_000_000


class FakeClock:
    """确定性测试时钟：按脚本消费滴答，耗尽后重复最后一个滴答（与 oracle ``fake-clock`` 约定一致）。

    ``ticks`` 不能为空（``now() -> int`` 不返回 ``undefined``）。每次消费记录到 ``consumed``。
    """

    __slots__ = ("_ticks", "consumed")

    def __init__(self, ticks: Iterable[int]) -> None:
        self._ticks = list(ticks)
        if not self._ticks:
            raise ValueError("FakeClock requires at least one tick")
        for tick in self._ticks:
            if not is_type_instance(tick, int) or is_type_instance(tick, bool):
                raise TypeError("FakeClock ticks must be int milliseconds")
        self.consumed: list[int] = []

    def now(self) -> int:
        index = len(self.consumed)
        tick = self._ticks[index] if index < len(self._ticks) else self._ticks[-1]
        self.consumed.append(tick)
        return tick
