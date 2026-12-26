"""内部时钟协议与实现测试。"""
from __future__ import annotations

import time

import pytest

from domain_harness.base import Clock, FakeClock, SystemClock


def test_system_clock_returns_epoch_milliseconds() -> None:
    clock = SystemClock()
    assert isinstance(clock, Clock)
    before = time.time()
    now_ms = clock.now()
    after = time.time()
    assert isinstance(now_ms, int) and not isinstance(now_ms, bool)
    assert int(before * 1000) - 2 <= now_ms <= int(after * 1000) + 2


def test_fake_clock_script_repeats_last_and_records_consumption() -> None:
    clock = FakeClock([10, 25, 40])
    assert isinstance(clock, Clock)
    ticks = [clock.now() for _ in range(5)]
    assert ticks == [10, 25, 40, 40, 40]
    assert clock.consumed == ticks
    assert clock.now() == 40


def test_fake_clock_single_tick_and_empty_rejected() -> None:
    single = FakeClock([0])
    assert [single.now(), single.now()] == [0, 0]
    with pytest.raises(ValueError):
        FakeClock([])
