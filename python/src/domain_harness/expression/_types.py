"""``standard-expression.ts`` 的公开类型表达（``ExpressionScalar`` / ``ExpressionLimits``）。

本模块包含 ``TypedDict``，按约定不使用 ``from __future__ import annotations``，
保证运行时 ``__annotations__``、``__required_keys__`` 与 ``typing.get_type_hints`` 直接可用。
"""
from typing import TypeAlias, TypedDict

#: TS ``type ExpressionScalar = string | number | boolean | null``（JS ``number`` 对应 Python ``int | float``）。
ExpressionScalar: TypeAlias = str | int | float | bool | None


class ExpressionLimits(TypedDict):
    """TS ``interface ExpressionLimits``：六个必需整数限额（字段名保持原样）。"""

    maxAstNodes: int
    maxAstDepth: int
    maxInputBytes: int
    maxOperations: int
    maxPathSegments: int
    maxStringBytes: int


class PartialExpressionLimits(TypedDict, total=False):
    """``evaluate`` 的 ``options?: Partial<ExpressionLimits>``：六个键均可选。"""

    maxAstNodes: int
    maxAstDepth: int
    maxInputBytes: int
    maxOperations: int
    maxPathSegments: int
    maxStringBytes: int
