"""Durable connection request markers and control registry (internal seam for B05 and D tasks).

本模块是 B05 在 ``python/src/domain_harness/database/_durable.py`` 内提供的**非根导出内部机制**，
对应 TS ``durable-contract.ts:556-593`` 中围绕 ``SQLiteDatabaseElement`` 的连接内部合同。后续 D 任务
（durable-store / durable-storage-budget 等）按下列名称与语义对接，不要把它们加入包根导出 ``__all__``：

1. 常量 ``DURABLE_APPLICATION_ID = 0x44484c31``（十进制 ``1145588785``；对应 TS ``durableApplicationId``）。
2. ``durable_connection_options(mode: str, busy_timeout_ms: int) -> dict``（TS ``durableConnectionOptions``）：
   - ``mode`` 取值 ``'create-new'`` 或 ``'open-known'``；本工厂本身不校验数值范围（与 TS 一致），
     数值合法性由 ``SQLiteDatabaseElement`` 构造器按 durable 规则（安全整数 ``0 <= v <= 0x7fffffff``）校验。
   - 返回冻结的 dict 子类实例 ``{'busyTimeoutMs': busy_timeout_ms}``（任何修改抛 ``TypeError``；``Object.isFrozen``
     等价于 Python 映射不可变）。模式标记存入私有身份 WeakMap 等价物（``id(options)`` + ``weakref`` 自动回收），
     因此 ``{...opts}`` / ``dict(opts)`` 克隆不会携带标记。
3. ``take_durable_connection_mode(options) -> str | None``（TS ``takeDurableConnectionMode``）：
   从标记表**一次性**弹出并消费 ``options`` 对应标记，返回 ``'create-new'`` / ``'open-known'``，无标记返回 ``None``。
   无论构造成功或后续校验失败，标记都已被消费；复用同一 ``options`` 对象第二次打开时按普通连接处理。
4. ``SQLiteDatabaseElement`` 构造器消费 durable 标记时（``standard-sqlite.ts:86-107, 192-228``）：
   - ``create-new``：要求 ``application_id == 0`` 且 ``sqlite_schema`` 为空（否则 ``AUTH``/``open``）；写入
     ``application_id = DURABLE_APPLICATION_ID``，非 ``:memory:`` 时设 ``journal_mode=WAL``。
   - ``open-known``：要求 ``application_id == DURABLE_APPLICATION_ID``（否则 ``AUTH``/``open``）。
   - 两者随后统一设 ``synchronous=FULL``、``temp_store=MEMORY``，复核 ``application_id / foreign_keys(=1) /
     synchronous(=2) / temp_store(=2)``（不符 ``SQL``/``open``），并要求 ``journal_mode`` 为 ``memory``
     （``:memory:``）或 ``wal``（文件库），否则 ``AUTH``/``open``。普通打开遇到 magic ``application_id`` 拒绝 ``AUTH``/``open``。
   - durable 打开成功后在 ``_CONNECTIONS`` 登记表注册内部 ``control`` 对象；``close()`` 成功关闭时注销。
5. 登记/查询接口（对应 TS ``registerDurableConnection`` / ``forgetDurableConnection`` /
   ``durableSQLiteLength`` / ``setDurableBusyTimeout`` / ``durableSQLiteGeometry``）：
   - ``register_durable_connection(db, control)``：``control`` 可为带 ``length``/``busy``/``geometry`` 方法的对象，
     或含这三个可调用键的映射；同一 ``db`` 重复登记抛普通 ``Exception("DH_DURABLE_CONNECTION")``（对应 JS ``Error``）。
   - ``forget_durable_connection(db)``：移除 ``db`` 的控制对象登记（幂等）。
   - ``durable_sqlite_length(db) -> int``（TS ``durableSQLiteLength``）：未登记抛
     ``Exception("DH_DURABLE_CONNECTION")``；否则调用 ``control.length()``——SDK 实现要求空闲（``_assert_idle``），
     非 ``open`` 状态抛 ``CLOSED``/``connection``，事务或语句进行中（``busy``）抛 ``REENTRANT``/``connection``，
     成功返回驱动 ``SQLITE_LIMIT_LENGTH`` 默认值 ``1_000_000_000``。
   - ``set_durable_busy_timeout(db, ms: int) -> None``（TS ``setDurableBusyTimeout``）：未登记、``ms`` 非安全整数、
     ``ms < 1`` 或 ``ms > 0x7fffffff`` 均抛 ``Exception("DH_DURABLE_CONNECTION")``；合法时执行 ``PRAGMA busy_timeout``
     并复核（不符抛 ``SQL``/``connection``）；``busy`` 期间或关闭后按 ``_assert_idle`` 抛 ``REENTRANT``/``connection``
     或 ``CLOSED``/``connection``。注意 ``db.close()`` 后登记已删除，故关闭后调用抛 ``DH_DURABLE_CONNECTION``。
   - ``durable_sqlite_geometry(db) -> dict``（TS ``durableSQLiteGeometry``）：未登记抛
     ``Exception("DH_DURABLE_CONNECTION")``；返回 ``{'pageSize': ..., 'pageCount': ...}``（字段名保持驼峰）。
     几何量读取要求 ``state == 'open'``、``busy == True``（处于 ``transaction`` 内）、``mode == 'idle'`` 且连接处于事务中，
     否则抛 ``INACTIVE_TX``/``connection``；读取期间临时切 ``mode='control'`` 并在 ``finally`` 恢复 ``'idle'``。
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any
import weakref

from ._util import is_safe_integer

DURABLE_APPLICATION_ID = 0x44484c31


class _FrozenOptions(dict):
    """Small dict subclass that refuses mutation (supports ``weakref`` and identity semantics)."""

    __dh_frozen_mapping__ = True  # HYG5 C (with B): explicit opt-in marker

    def __init__(self, data: dict[str, Any]) -> None:
        dict.__init__(self, data)

    @staticmethod
    def _immutable(*_args: Any, **_kwargs: Any) -> Any:
        raise TypeError("durable connection options are frozen")

    __setitem__ = _immutable
    __delitem__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable

    def __ior__(self, _other: Any) -> Any:
        raise TypeError("durable connection options are frozen")

    def copy(self) -> dict[str, Any]:
        return dict(self)


# id(options) -> (weakref to options, mode); entries self-clean on GC so `id` cannot be recycled alive.
_REQUESTS: dict[int, tuple[Any, str]] = {}
# id(db) -> (weakref to db, control); `control` must not strongly reference `db` (weakref inside control).
_CONNECTIONS: dict[int, tuple[Any, Any]] = {}


def durable_connection_options(mode: str, busy_timeout_ms: int) -> dict[str, Any]:
    """Create a frozen options dict carrying a one-shot internal durable connection marker."""
    options = _FrozenOptions({"busyTimeoutMs": busy_timeout_ms})
    key = id(options)

    def _drop(_ref: Any, k: int = key) -> None:
        _REQUESTS.pop(k, None)

    _REQUESTS[key] = (weakref.ref(options, _drop), mode)
    return options


def take_durable_connection_mode(options: Any) -> str | None:
    """Consume and remove the durable mode marker on ``options`` once; ``None`` when absent."""
    entry = _REQUESTS.pop(id(options), None)
    if entry is None or entry[0]() is not options:
        return None
    return entry[1]


def register_durable_connection(db: Any, control: Any) -> None:
    """Register a durable connection control object; duplicate live registration raises plain Error."""
    key = id(db)
    existing = _CONNECTIONS.get(key)
    if existing is not None and existing[0]() is db:
        raise Exception("DH_DURABLE_CONNECTION")

    def _drop(_ref: Any, k: int = key) -> None:
        _CONNECTIONS.pop(k, None)

    _CONNECTIONS[key] = (weakref.ref(db, _drop), control)


def forget_durable_connection(db: Any) -> None:
    """Remove a durable connection control registration if present (idempotent)."""
    key = id(db)
    existing = _CONNECTIONS.get(key)
    if existing is not None and existing[0]() is db:
        _CONNECTIONS.pop(key, None)


_UNSET = object()


def _get_control(db: Any, *, check_busy_ms: Any = _UNSET) -> Any:
    entry = _CONNECTIONS.get(id(db))
    control = entry[1] if entry is not None and entry[0]() is db else None
    if control is None:
        raise Exception("DH_DURABLE_CONNECTION")
    if check_busy_ms is not _UNSET:
        if not is_safe_integer(check_busy_ms) or check_busy_ms < 1 or check_busy_ms > 0x7FFFFFFF:
            raise Exception("DH_DURABLE_CONNECTION")
    return control


def _call_control(control: Any, name: str, *args: Any) -> Any:
    member = control[name] if isinstance(control, Mapping) else getattr(control, name)
    return member(*args)


def durable_sqlite_length(db: Any) -> int:
    """TS ``durableSQLiteLength``: require registered durable connection, delegate to ``length()``."""
    control = _get_control(db)
    return _call_control(control, "length")


def set_durable_busy_timeout(db: Any, ms: int) -> None:
    """TS ``setDurableBusyTimeout``: validate ``1 <= ms <= 0x7fffffff`` safe int and apply busy timeout."""
    control = _get_control(db, check_busy_ms=ms)
    _call_control(control, "busy", ms)


def durable_sqlite_geometry(db: Any) -> dict[str, int]:
    """TS ``durableSQLiteGeometry``: return ``{'pageSize', 'pageCount'}`` inside an active durable tx."""
    control = _get_control(db)
    return _call_control(control, "geometry")


__all__ = [
    "DURABLE_APPLICATION_ID",
    "durable_connection_options",
    "take_durable_connection_mode",
    "register_durable_connection",
    "forget_durable_connection",
    "durable_sqlite_length",
    "set_durable_busy_timeout",
    "durable_sqlite_geometry",
]
