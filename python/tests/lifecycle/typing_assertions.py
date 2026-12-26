"""``domain_harness.lifecycle`` 公开接口的类型样例（``typing.assert_type`` + Protocol 结构赋值）。

与 A02 相同，不引入额外静态类型检查器依赖：本模块的合法调用可在运行时直接执行，
并由 ``test_typing_assertions.py`` 用 AST 核对公开名与 ``assert_type`` 覆盖。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, Literal, assert_type, cast

from domain_harness.lifecycle import (
    CorePackageMetadata,
    DomainAppContext,
    KernelLifecycle,
    LifecycleInitContext,
    LifecycleLogRecord,
    LifecycleLogger,
    PackageInitElement,
    StaticCorePackage,
)


class SampleLogger:
    def error(self, record: LifecycleLogRecord) -> None:
        assert_type(record["message"], str)


class SyncStartElem:
    def start(self, ctx: LifecycleInitContext) -> None:
        assert_type(ctx["appId"], str)
        assert_type(ctx["enter"], Callable[..., Awaitable[None]])


class AsyncElemWithClose:
    async def start(self, ctx: LifecycleInitContext) -> None:
        await ctx["enter"](SyncStartElem())

    async def aclose(self) -> None:
        return None


def make_sample_cores() -> list[StaticCorePackage]:
    meta: CorePackageMetadata = {"id": "kdp", "role": "core", "order": 0}
    return [
        {"packageMeta": meta, "Init": SyncStartElem},
        {"packageMeta": {"id": "extra", "role": "core", "order": 1}, "Init": lambda: AsyncElemWithClose()},
    ]


def check_surface_types() -> None:
    meta: CorePackageMetadata = {"id": "kdp", "role": "core", "order": 0}
    assert_type(meta["id"], str)
    assert_type(meta["role"], Literal["core"])
    assert_type(meta["order"], int | float)

    app_ctx: DomainAppContext = {"appId": "sample"}
    assert_type(app_ctx["appId"], str)

    log_record: LifecycleLogRecord = {
        "event": "DH_KDP_UNHANDLED",
        "stage": "init",
        "message": "fixed",
    }
    assert_type(log_record["event"], Literal["DH_KDP_UNHANDLED", "DH_KDP_EXIT_FAILED"])
    assert_type(log_record["stage"], Literal["init", "business", "exit"])
    assert_type(log_record["message"], str)

    logger: LifecycleLogger = SampleLogger()
    assert_type(logger.error(log_record), Any)

    sync_el = cast(PackageInitElement, SyncStartElem())
    async_el = cast(PackageInitElement, AsyncElemWithClose())
    assert_type(sync_el, PackageInitElement)
    assert_type(async_el, PackageInitElement)

    pkg: StaticCorePackage = {"packageMeta": meta, "Init": SyncStartElem}
    assert_type(pkg["packageMeta"], CorePackageMetadata)

    async def run_methods() -> None:
        cores = make_sample_cores()
        k: KernelLifecycle[DomainAppContext] = KernelLifecycle(cores, logger)
        assert_type(k, KernelLifecycle[DomainAppContext])
        s = k.start(app_ctx)
        assert_type(s, Awaitable[None])
        await s
        e = k.execute(lambda: 7)
        assert_type(e, Awaitable[Any])
        assert_type(await e, Any)
        c = k.aclose()
        assert_type(c, Awaitable[None])
        await c
        k2 = KernelLifecycle(cores, logger)
        r = k2.run(app_ctx, lambda: "ok")
        assert_type(r, Awaitable[Any])
        assert_type(await r, str)
        async with k2 as cm:
            assert_type(cm, KernelLifecycle[DomainAppContext])

    asyncio.run(run_methods())
