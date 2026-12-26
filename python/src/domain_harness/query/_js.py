"""B03 内部 JS 标量/对象语义辅助（不依赖 dh_oracle，可在无 Node 环境运行）。"""
from __future__ import annotations

import asyncio
import inspect
import math
from contextlib import suppress
from typing import Any, NoReturn

from domain_harness.base import UNDEFINED, is_finite, is_safe_integer
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_hole, is_undefined
from domain_harness.base._utf import utf16_units

from ._errors import QueryError

__all__ = [
    "UNDEFINED",
    "array_at",
    "dispose_unawaited",
    "get_prop",
    "invalid",
    "is_async_function",
    "is_budget",
    "is_finite",
    "is_object_like",
    "is_safe_integer",
    "is_type_instance",
    "is_undefined",
    "js_truthy",
    "utf16_units",
]


def invalid(suffix: str) -> NoReturn:
    """对应 TS ``throw new TypeError('DH_STD_QUERY_' + suffix)``。"""
    raise QueryError("DH_STD_QUERY_" + suffix)


def js_truthy(value: Any) -> bool:
    """ECMAScript ``ToBoolean``（注意 Python ``bool({})``/``bool([])`` 与 JS 对象真值性不同）。"""
    if value is None or is_undefined(value):
        return False
    if is_type_instance(value, bool):
        return value
    if is_type_instance(value, float):
        return value != 0.0 and not math.isnan(value)
    if isinstance(value, int):
        return value != 0
    if is_type_instance(value, str):
        return len(value) > 0
    return True


def is_object_like(value: Any) -> bool:
    """JS ``value !== null && typeof value === 'object'``（不含函数、原始标量、None、undefined）。

    普通对象、dict、数组（JS 中 ``typeof [] === 'object'``）与自定义实例均视为 object-like。
    """
    if value is None or is_undefined(value):
        return False
    return not (is_type_instance(value, (bool, int, float, str, bytes, bytearray, memoryview)) or callable(value))


def get_prop(obj: Any, key: str) -> Any:
    """读取一次 JS 风格属性（缺失/undefined 返回 ``base.UNDEFINED``，getter/``__getitem__`` 异常原样传播）。"""
    if isinstance(obj, dict):
        try:
            return obj[key]
        except KeyError:
            return UNDEFINED
    return getattr(obj, key, UNDEFINED)


def array_at(arr: list[Any], index: int) -> Any:
    """JS ``arr[index]``：越界或数组空洞（hole）返回 ``UNDEFINED``（区别于显式 ``null``）。"""
    try:
        value = arr[index]
    except IndexError:
        return UNDEFINED
    return UNDEFINED if is_hole(value) else value


def is_async_function(fn: Any) -> bool:
    """对应 Node ``util.types.isAsyncFunction``（Python ``async def`` 协程函数）。"""
    return inspect.iscoroutinefunction(fn)


def dispose_unawaited(value: Any) -> None:
    """对应 TS 对非 boolean 返回值的 Promise 处理：只观察拒绝/不等待，且绝不读取任意 thenable 的 ``then``。

    Python 协程若直接丢弃会在 GC 时发出 ``coroutine was never awaited`` 警告；关闭尚未启动的协程
    不会执行其业务体（与 TS 不等待业务 Promise 结果一致），同时保证宿主无未处理协程噪音。
    对已完成且非取消的 ``asyncio.Future`` 读取一次 ``exception()`` 标记拒绝已被观察。
    """
    if inspect.iscoroutine(value):
        with suppress(Exception):
            value.close()
    elif isinstance(value, asyncio.Future) and value.done() and not value.cancelled():
        with suppress(Exception):
            value.exception()


def is_budget(value: Any) -> bool:
    """``Number.isSafeInteger(value) && value >= 0``。"""
    return is_safe_integer(value) and value >= 0
