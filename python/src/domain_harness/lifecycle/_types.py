"""B01 生命周期的结构类型声明（TypedDict / Protocol，无 future annotations 以保留运行时标记）。"""

from collections.abc import Awaitable, Callable
from typing import Any, Literal, NotRequired, Protocol, TypeVar, TypedDict

from domain_harness.base import Undefined


class CorePackageMetadata(TypedDict):
    """Core 插件执行元数据（``kernel-lifecycle.ts:7``）。"""

    id: str
    role: Literal["core"]
    order: int | float


class DomainAppContext(TypedDict):
    """应用自有上下文的最小 ``appId`` 合同（``kernel-lifecycle.ts:17``）。"""

    appId: str


ContextT = TypeVar("ContextT", bound=DomainAppContext)


class LifecycleInitContext(DomainAppContext):
    """传给 ``PackageInitElement.start`` 的上下文：应用字段加 ``enter`` 回调。"""

    enter: Callable[..., Awaitable[None]]


class PackageInitElement(Protocol):
    """可选 Init / Exit 的 Element 结构合同（``kernel-lifecycle.ts:38``）。

    ``start`` 可为同步函数（返回 ``None``）或异步函数（返回 awaitable）；``aclose`` 对应可选的
    ``[Symbol.asyncDispose]?``，运行时由 ``KernelLifecycle`` 以 ``getattr`` 探测，缺失/None/UNDEFINED 均跳过。
    """

    start: Callable[..., Awaitable[None] | None]
    aclose: Callable[..., Awaitable[None] | None]


class StaticCorePackage(TypedDict):
    """静态 Core 包形状（``kernel-lifecycle.ts:52``）。

    ``Init`` 是无参工厂可调用（``init_factory``），省略、``None`` 或 ``UNDEFINED`` 表示无 Init。
    """

    packageMeta: CorePackageMetadata
    Init: NotRequired[Callable[[], PackageInitElement] | None | Undefined]


class LifecycleLogRecord(TypedDict):
    """脱敏生命周期日志记录（``kernel-lifecycle.ts:61``）；未出现的可选键不带键。"""

    event: Literal["DH_KDP_UNHANDLED", "DH_KDP_EXIT_FAILED"]
    stage: Literal["init", "business", "exit"]
    message: str
    componentId: NotRequired[str]
    entryIndex: NotRequired[int]
    reasonCode: NotRequired[Literal["EXIT_HOOK_FAILED"]]


class LifecycleLogger(Protocol):
    """宿主提供的生命周期日志接收器（``kernel-lifecycle.ts:74``）。"""

    def error(self, record: LifecycleLogRecord) -> Any:
        """接收一条脱敏日志；允许同步返回 None 或返回 awaitable（返回值不被生命周期等待）。"""
        ...


__all__ = [
    "CorePackageMetadata",
    "ContextT",
    "DomainAppContext",
    "LifecycleInitContext",
    "LifecycleLogRecord",
    "LifecycleLogger",
    "PackageInitElement",
    "StaticCorePackage",
]
