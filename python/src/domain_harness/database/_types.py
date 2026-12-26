"""Type-level exports of ``domain_harness.database`` (B05 / Issue #1963).

TS ``standard-sqlite.ts`` lines 9-52:
- ``SQLiteScalar = string | number | bigint | Uint8Array | null``: Python ``str | float | int | bytes | None``
  (JS ``number`` maps to ``float`` or plain ``int`` excluding ``bool``; JS ``bigint`` maps to ``JsBigInt``
  instances, recognized at runtime without importing ``dh_oracle``).
- ``SQLiteNonThenable<T>``: TS conditional type ``T extends PromiseLike<unknown> ? never : T``. Python has
  no conditional type operator; the synchronous transaction callback enforces non-awaitability at runtime
  and the alias is represented as the identity generic alias ``T`` (callers' sync return type).
- Interfaces ``SQLiteTransaction``, ``SQLiteDatabaseOptions``, ``SQLiteTerminalFailureDetails`` keep their
  TS field names verbatim (``active``/``run``/``get``, ``readOnly``/``busyTimeoutMs``, ``primaryCode``/``rollbackCode``).
"""
from typing import Any, Literal, NotRequired, Protocol, TypeAlias, TypedDict

SQLiteScalar: TypeAlias = str | float | int | bytes | None

type SQLiteNonThenable[T] = T

SQLiteErrorCode: TypeAlias = Literal[
    "INVALID_INPUT",
    "CLOSED",
    "BUSY",
    "LOCKED",
    "READONLY",
    "CONSTRAINT",
    "IO",
    "OPEN",
    "AUTH",
    "SQL",
    "REENTRANT",
    "INACTIVE_TX",
    "ASYNC_TX",
    "LIMIT",
    "COMMIT_UNKNOWN",
    "ROLLBACK_FAILED",
]

SQLiteFailureOrigin: TypeAlias = Literal[
    "INVALID_INPUT",
    "CLOSED",
    "BUSY",
    "LOCKED",
    "READONLY",
    "CONSTRAINT",
    "IO",
    "OPEN",
    "AUTH",
    "SQL",
    "REENTRANT",
    "INACTIVE_TX",
    "ASYNC_TX",
    "LIMIT",
    "COMMIT_UNKNOWN",
    "ROLLBACK_FAILED",
    "BUSINESS",
]


class SQLiteDatabaseOptions(TypedDict):
    readOnly: NotRequired[bool]
    busyTimeoutMs: NotRequired[int]


class SQLiteTerminalFailureDetails(TypedDict):
    primaryCode: NotRequired[SQLiteFailureOrigin]
    rollbackCode: NotRequired[SQLiteErrorCode]


class SQLiteTransaction(Protocol):
    """Borrowed synchronous transaction interface (``active`` is read-only on instances)."""

    active: bool

    def run(self, sql: str, parameters: list[SQLiteScalar]) -> dict[str, int]:
        ...

    def get(self, sql: str, parameters: list[SQLiteScalar]) -> Any:
        ...


__all__ = [
    "SQLiteDatabaseOptions",
    "SQLiteErrorCode",
    "SQLiteFailureOrigin",
    "SQLiteNonThenable",
    "SQLiteScalar",
    "SQLiteTerminalFailureDetails",
    "SQLiteTransaction",
]
