"""DomainHarness SQLite 数据库事务与受限查询（B05 · Issue #1963）。

本包对应 TS ``packages/domain-harness/src/standard-sqlite.ts``，只导出以下 9 项根表面（写入包根
``domain_harness`` 由 G01 负责，本模块不修改根包导出）：

- 运行值 2 项：``SQLiteDatabaseElement(path, options=UNDEFINED)``、``SQLiteDatabaseError(code, stage, details=UNDEFINED, options=UNDEFINED)``。
- 类型 7 项：``SQLiteScalar``、``SQLiteNonThenable``、``SQLiteTransaction``、``SQLiteDatabaseOptions``、
  ``SQLiteErrorCode``、``SQLiteFailureOrigin``、``SQLiteTerminalFailureDetails``。

内部持久连接请求与控制接口（非本包 ``__all__`` 导出，亦不进包根）位于
``domain_harness.database._durable``，供后续 D 任务对接。其名称、参数与语义的完整说明见该模块
docstring（同名 TS 函数对应关系）：

- 常量 ``DURABLE_APPLICATION_ID = 0x44484c31``（对应 TS ``durableApplicationId``）。
- ``durable_connection_options(mode, busy_timeout_ms) -> dict``（TS ``durableConnectionOptions``）：
  返回冻结的 ``{'busyTimeoutMs': ...}`` 映射，携带 WeakMap 等价身份标记；``take_durable_connection_mode(options)``
  （TS ``takeDurableConnectionMode``）在 ``SQLiteDatabaseElement`` 构造时一次性消费该标记（成功失败均消费，
  第二次复用同一 options 对象退化为普通连接；克隆 dict 不携带标记）。
- 登记/注销与访问（TS ``registerDurableConnection`` / ``forgetDurableConnection`` /
  ``durableSQLiteLength`` / ``setDurableBusyTimeout`` / ``durableSQLiteGeometry``）：
  ``register_durable_connection(db, control)``（重复登记抛普通 ``Exception("DH_DURABLE_CONNECTION")``）、
  ``forget_durable_connection(db)``、``durable_sqlite_length(db)``、``set_durable_busy_timeout(db, ms)``、
  ``durable_sqlite_geometry(db) -> {'pageSize': ..., 'pageCount': ...}``。未登记访问与非法 busy 参数抛
  ``Exception("DH_DURABLE_CONNECTION")``；``length``/``busy`` 在非空闲/关闭连接上分别抛
  ``REENTRANT``/``connection``、``CLOSED``/``connection``（关闭后已注销故抛 ``DH_DURABLE_CONNECTION``）；
  ``geometry`` 仅在 ``state == 'open'``、``busy``、``mode == 'idle'`` 且处于事务中时返回页几何量，
  否则抛 ``INACTIVE_TX``/``connection``。

错误可信来源说明：模块私有 ``_errors._TRUSTED`` 以对象身份登记 SDK 内部工厂创建的错误快照；公开构造器
创建或外部改写了属性的实例不因此可信。终态复合故障（``ROLLBACK_FAILED`` / ``COMMIT_UNKNOWN``）只按快照
重建 ``primaryCode`` 与脱敏 ``cause``，业务错误在未发生回滚失败/提交结果不明时原样重抛。
"""
from __future__ import annotations

from typing import TypeAlias

from ._errors import SQLiteDatabaseError
from ._types import (
    SQLiteDatabaseOptions,
    SQLiteErrorCode,
    SQLiteFailureOrigin,
    SQLiteNonThenable,
    SQLiteScalar,
    SQLiteTerminalFailureDetails,
    SQLiteTransaction,
)
from ._element import SQLiteDatabaseElement

# Explicit module-level type-alias annotations so `__annotations__` on `domain_harness.database`
# also records every exported type alias (TypeAliasType entries like SQLiteNonThenable are not added
# by bare `import` alone).
SQLiteScalar: TypeAlias
SQLiteErrorCode: TypeAlias
SQLiteFailureOrigin: TypeAlias
SQLiteNonThenable: TypeAlias

__all__ = [
    "SQLiteDatabaseElement",
    "SQLiteDatabaseError",
    "SQLiteDatabaseOptions",
    "SQLiteErrorCode",
    "SQLiteFailureOrigin",
    "SQLiteNonThenable",
    "SQLiteScalar",
    "SQLiteTerminalFailureDetails",
    "SQLiteTransaction",
]
