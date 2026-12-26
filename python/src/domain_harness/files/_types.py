"""B02 公开类型别名：``StandardJsonValue`` 与 ``StandardFileOutcome``（standard-files.ts:7-19）。"""
from __future__ import annotations

from typing import Generic, Literal, TypeAlias, TypedDict, TypeVar, Union

T = TypeVar("T")

#: 标准 JSON 值（standard-files.ts:7-10）。``int`` 与 ``float`` 都表示 JS ``number``（binary64），
#: ``None`` 表示 ``null``，``bool`` 表示布尔；数组为 ``list``，普通对象为键为 ``str`` 的 ``dict``。
#: JS ``readonly`` 在 Python 返回值中体现为每次新分配的可变副本（与 A02 README 差异说明一致）。
StandardJsonValue: TypeAlias = Union[
    None,
    bool,
    int,
    float,
    str,
    list["StandardJsonValue"],
    dict[str, "StandardJsonValue"],
]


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


#: 三态判别联合（standard-files.ts:16-19）：成功携带 ``value``、未知携带 ``unknownReason``、失败携带 ``failure``。
#: 运行时为普通 ``dict``，字段名 ``kind`` / ``value`` / ``unknownReason`` / ``failure`` / ``code`` / ``message`` 与 TS 一致。
StandardFileOutcome: TypeAlias = Union[
    _SucceededOutcome[T],
    _UnknownOutcome,
    _FailedOutcome,
]

__all__ = ["StandardFileOutcome", "StandardJsonValue"]
