"""HYG2（CTRL-OBS-10）lifecycle 字段级语义测试——参照之外的直构断言。

``Init: null`` 与 ``logger: null`` 的端到端形态已由参照记录锁定
（``lifecycle/init-null-start-rejects-typeerror`` / ``lifecycle/logger-null-silent``，含键
缺失对照 ``lifecycle/order-skip-reverse-exit`` 等）；此处直测 ``new core.Init()`` 失败
形态的其余原始值与 null 记录器的静默性（kernel-lifecycle.ts:142-143/:110，Node
v22.23.3 实测 L1/L4-L6）。
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.lifecycle import KernelLifecycle


def _core(init: Any) -> dict:
    return {"packageMeta": {"id": "p1", "role": "core", "order": 1}, "Init": init}


@pytest.mark.parametrize("primitive", [None, 5, "x", True])
def test_start_rejects_non_constructor_init_with_v8_message(primitive: Any) -> None:
    # TS `new core.Init()`（kernel-lifecycle.ts:143）：null/原始值一律
    # TypeError: core.Init is not a constructor → start 整体 reject（Node 实测 L1）。
    kernel = KernelLifecycle([_core(primitive)])

    async def scenario() -> None:
        await kernel.start({"appId": "hyg2"})

    with pytest.raises(TypeError) as excinfo:
        asyncio.run(scenario())
    assert str(excinfo.value) == "core.Init is not a constructor"


def test_missing_init_still_skips_and_resolves() -> None:
    # 键缺失对照组：`core.Init === undefined`（:142）→ continue → start resolve。
    kernel = KernelLifecycle([{"packageMeta": {"id": "p1", "role": "core", "order": 1}}])

    async def scenario() -> None:
        await kernel.start({"appId": "hyg2"})
        await kernel.aclose()

    asyncio.run(scenario())


def test_null_logger_is_silent_not_console() -> None:
    # kernel-lifecycle.ts:110 参数默认值只替换 undefined：显式 null 保留 → log() 里的
    # 属性失败被 :285-290 try/catch 吞掉；init 失败后 aclose 的 EXIT_FAILED 同样静默，
    # 原始错误照常重抛（Node 实测 L4-L6）。
    class _Failing:
        def start(self, context: Any) -> None:
            raise RuntimeError("init boom")

        def aclose(self) -> None:
            raise RuntimeError("exit boom")

    kernel = KernelLifecycle([_core(_Failing)], None)

    async def scenario() -> None:
        with pytest.raises(RuntimeError) as excinfo:
            await kernel.start({"appId": "hyg2"})
        assert str(excinfo.value) == "init boom"
        await kernel.aclose()

    asyncio.run(scenario())


def test_null_logger_is_kept_not_replaced_by_console() -> None:
    # kernel-lifecycle.ts:110 `= console` 是参数默认值：显式 null 必须原样保留（HYG2），
    # 仅缺失/undefined 选择 console。记录器写出对 oracle 不可见（stderr），故对保留性做
    # 白盒断言；静默行为由参照 lifecycle/logger-null-silent 端到端锁定。
    from domain_harness.base import UNDEFINED
    from domain_harness.lifecycle._kernel import _ConsoleLogger

    assert KernelLifecycle([], None)._logger is None
    assert isinstance(KernelLifecycle([])._logger, _ConsoleLogger)
    assert isinstance(KernelLifecycle([], UNDEFINED)._logger, _ConsoleLogger)


def test_default_logger_still_used_when_logger_omitted() -> None:
    # 键缺失对照组：不传 logger → console 等价物照常记录（TS `= console`）。
    console_calls: list[Any] = []

    class _Spy:
        def error(self, record: Any) -> None:
            console_calls.append(record)

    class _Failing:
        def start(self, context: Any) -> None:
            raise RuntimeError("init boom")

    kernel = KernelLifecycle([_core(_Failing)], _Spy())

    async def scenario() -> None:
        with pytest.raises(RuntimeError):
            await kernel.start({"appId": "hyg2"})
        await kernel.aclose()

    asyncio.run(scenario())
    assert any(record["event"] == "DH_KDP_UNHANDLED" for record in console_calls)
