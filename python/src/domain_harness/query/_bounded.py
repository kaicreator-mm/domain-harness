"""移植 ``standard-query.ts``：有界同步过滤 ``BoundedQueryElement`` 及其类型声明。"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, Generic, Literal, NotRequired, TypeAlias, TypedDict, TypeVar

from ._js import (
    array_at,
    dispose_unawaited,
    get_prop,
    invalid,
    is_async_function,
    is_budget,
    is_object_like,
    is_type_instance,
)

T = TypeVar("T")

BoundedQueryTruncationReason: TypeAlias = Literal["VISIT_LIMIT", "RESULT_LIMIT"]


class BoundedQueryLimits(TypedDict):
    """对应 TS ``BoundedQueryLimits``（字段名保持原样）。"""

    maxVisited: int
    maxReturned: int


class BoundedQueryResult(TypedDict, Generic[T]):
    """对应 TS ``BoundedQueryResult``；``truncationReason`` 仅在截断时出现（缺失不等于 None）。"""

    items: list[T]
    visited: int
    complete: bool
    truncated: bool
    truncationReason: NotRequired[BoundedQueryTruncationReason]


def _result(
    items: list[T], visited: int, complete: bool, reason: BoundedQueryTruncationReason | None = None,
) -> BoundedQueryResult[T]:
    out: BoundedQueryResult[T] = {
        "items": items, "visited": visited, "complete": complete, "truncated": reason is not None,
    }
    if reason is not None:
        out["truncationReason"] = reason
    return out


class BoundedQueryElement:
    """同步、无副作用的有界查询；保留源顺序，预算一次性快照，截断记录明确原因。"""

    def select(
        self,
        source: list[T],
        predicate: Callable[[T], bool],
        limits: BoundedQueryLimits,
    ) -> BoundedQueryResult[T]:
        if not is_type_instance(source, list) or not callable(predicate) or not is_object_like(limits):
            invalid("INVALID_INPUT")

        # 只读取一次调用方预算（在 isAsyncFunction 检查之前完成解构）。
        max_visited = get_prop(limits, "maxVisited")
        max_returned = get_prop(limits, "maxReturned")
        if not is_budget(max_visited) or not is_budget(max_returned):
            invalid("INVALID_INPUT")
        if is_async_function(predicate):
            invalid("INVALID_PREDICATE_RESULT")

        items: list[T] = []
        length = len(source)
        if length == 0:
            return _result(items, 0, True)
        if max_returned == 0:
            return _result(items, 0, False, "RESULT_LIMIT")
        if max_visited == 0:
            return _result(items, 0, False, "VISIT_LIMIT")

        visited = 0
        for index in range(length):
            if visited >= max_visited:
                return _result(items, visited, False, "VISIT_LIMIT")
            item: Any = array_at(source, index)
            selected: Any = predicate(item)
            if not is_type_instance(selected, bool):
                dispose_unawaited(selected)
                invalid("INVALID_PREDICATE_RESULT")
            visited += 1
            if selected:
                items.append(item)
                # 已达结果上限，但绝不超出源限额去窥视余项；末元素恰好填满仍 complete。
                if len(items) >= max_returned and index < length - 1:
                    return _result(items, visited, False, "RESULT_LIMIT")
        return _result(items, visited, True)
