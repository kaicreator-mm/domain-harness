"""B02 公开类型别名：``StandardJsonValue`` 与 ``StandardFileOutcome``（standard-files.ts:7-19）。

使用 Python 3.12+ PEP 695 ``type`` 语句：`StandardJsonValue` 原生支持无引号惰性递归自引用，
`StandardFileOutcome[T]` 为泛型类型别名；运行时函数返回普通 ``dict`` 三态结果。
"""
from __future__ import annotations

from typing import Generic, Literal, TypedDict, TypeVar

T = TypeVar("T")


class _Reason(TypedDict):
    """``unknownReason`` / ``failure`` 的字段结构（字段名保持原样）。"""

    code: str
    message: str


class _SucceededOutcome(TypedDict, Generic[T]):
    kind: Literal["SUCCEEDED"]
    value: T


class _UnknownOutcome(TypedDict):
    kind: Literal["UNKNOWN"]
    unknownReason: _Reason


class _FailedOutcome(TypedDict):
    kind: Literal["FAILED"]
    failure: _Reason


# 标准 JSON 值（standard-files.ts:7-10）。``int`` 与 ``float`` 都表示 JS ``number``（binary64），
# ``None`` 表示 ``null``，``bool`` 表示布尔；数组为 ``list``，普通对象为键为 ``str`` 的 ``dict``。
type StandardJsonValue = (
    None | bool | int | float | str | list[StandardJsonValue] | dict[str, StandardJsonValue]
)

# 三态判别联合（standard-files.ts:16-19）：成功携带 ``value``、未知携带 ``unknownReason``、失败携带 ``failure``。
# 运行时为普通 ``dict``，字段名 ``kind`` / ``value`` / ``unknownReason`` / ``failure`` / ``code`` / ``message`` 与 TS 一致。
type StandardFileOutcome[T] = _SucceededOutcome[T] | _UnknownOutcome | _FailedOutcome

__all__ = ["StandardFileOutcome", "StandardJsonValue"]
