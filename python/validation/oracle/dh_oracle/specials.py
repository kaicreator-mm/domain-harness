"""Closed whitelist of non-wire constructions mirroring ``SPECIALS`` in ``ts/scenarios.mjs``.

Each factory returns a fresh Python value approximating its JS counterpart. Factories are callables
(with a one-line docstring documenting equivalence and non-equivalence) because several constructions
(cycles, proxies, symbols, promises/coroutines) must not be shared across calls. ``build(name)`` fails
closed with ``ProtocolError`` for any name outside this closed set.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any, Callable

from .tagged import ProtocolError


class _JsError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.name = "Error"


class JsMap:
    """Non-dict Map stand-in so both ``tagged.encode`` and plain-object checks fail closed like JS Map."""

    def __init__(self, entries: dict[str, Any]) -> None:
        self.entries = dict(entries)

    def get(self, key: str, default: Any = None) -> Any:
        return self.entries.get(key, default)

    def items(self):
        return self.entries.items()

    def __len__(self) -> int:
        return len(self.entries)

    def __contains__(self, key: object) -> bool:
        return key in self.entries


class _Widget:
    def __init__(self) -> None:
        self.a = 1


class _BoxedNumber:
    """Object(1) stand-in (NOT an ``int`` subclass, so TV encoders reject it as boxed)."""

    def __init__(self, value: float) -> None:
        self.value = value


class _GetterObject:
    @property
    def op(self) -> Any:
        raise _JsError("getter")


class _GetterLimits:
    """Options object whose ``maxOperations`` is an accessor that throws when read."""

    @property
    def maxOperations(self) -> Any:  # noqa: N802 - mirrors the TS option name
        raise _JsError("getter")


class ProxyObject:
    """Proxy stand-in: attribute reads raise ``Error('get')`` and directory/key listing raises ``Error('keys')``."""

    def __getattr__(self, name: str) -> Any:
        if name.startswith("_"):
            raise AttributeError(name)
        raise _JsError("get")

    def __dir__(self) -> list[str]:
        raise _JsError("keys")

    def keys(self) -> list[str]:
        raise _JsError("keys")


class FrozenDict(dict):
    """Read-only dict subclass that still passes ``isinstance(x, dict)`` like JS frozen plain objects."""

    def _immutable(self, *_args: Any, **_kwargs: Any) -> None:
        raise TypeError("frozen object is not mutable")

    __setitem__ = _immutable
    __delitem__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable


def is_proxy(value: Any) -> bool:
    """Python analog of Node ``util.types.isProxy`` for the objects built by ``SPECIALS['proxy']``."""
    return isinstance(value, ProxyObject)


def _function() -> Any:
    """等价：零参 callable 调用返回 True；不等价：Python 函数对象与 JS Function 原型/``instanceof`` 机制不同。"""
    return lambda: True


def _promise() -> Any:
    """等价：返回 awaitable 协程，await 后得到 True；不等价：Python 协程只能 await 一次而 JS Promise 可重复 await。"""
    async def _resolved() -> bool:
        return True
    return _resolved()


def _date() -> Any:
    """等价：UTC 纪元 0 毫秒的带时区 datetime，TV 编码为 ``date``/``"0"``；不等价：无 JS Date 方法集。"""
    return datetime(1970, 1, 1, tzinfo=timezone.utc)


def _map() -> Any:
    """等价：含条目 ``"a" -> 1`` 的非 dict ``JsMap``，使 TV 编码与普通对象检查像 JS Map 一样失败闭合；不等价：非原生 dict/JS Map API。"""
    return JsMap({"a": 1})


def _set() -> Any:
    """等价：Python ``set`` ``{1, 2}``，成员与 JS ``Set([1,2])`` 相同且 TV 编码拒绝；不等价：Python set 无序而 JS Set 保持插入序。"""
    return {1, 2}


def _class_instance() -> Any:
    """等价：自定义类 ``_Widget`` 实例、自有属性 ``a=1``，TV 编码拒绝；不等价：类名与原型链与 JS ``class Widget`` 不同。"""
    return _Widget()


def _boxed_number() -> Any:
    """等价：包装数值 1 的非 int 子类对象，TV 编码与普通数值检查均拒绝（同 ``Object(1)``）；不等价：无 JS ``valueOf``/拆箱语义。"""
    return _BoxedNumber(1)


def _regexp() -> Any:
    """等价：编译后的正则对象 ``re.compile('a')``，TV 编码以 ``UNSUPPORTED_VALUE`` 拒绝；不等价：Python re 语法/flags 与 JS ``/a/u`` 细节不同。"""
    return re.compile("a")


def _cyclic_object() -> Any:
    """等价：自引用 dict ``o['self'] = o``，快照遍历遇环失败、TV 编码因超深拒绝；不等价：环检测路径/报错深度与 JS 递归不完全一致。"""
    o: dict[str, Any] = {}
    o["self"] = o
    return o


def _getter_object() -> Any:
    """等价：读取属性 ``op`` 时抛出 ``Error('getter')`` 的访问器；不等价：Python ``@property`` 不等同于 JS 普通对象的可枚举 getter 描述符。"""
    return _GetterObject()


def _proxy() -> Any:
    """等价：属性读取抛 ``Error('get')``、键列举抛 ``Error('keys')`` 且可用 ``is_proxy`` 识别；不等价：Python 无 JS 透明 Proxy 拦截所有操作符的能力。"""
    return ProxyObject()


def _frozen_object() -> Any:
    """等价：冻结的 ``{'a': 1}`` 映射且仍是 dict 子类，TV 编码与快照都像 JS 冻结普通对象一样通过；不等价：深冻结与原型属性描述符不可表达。"""
    return FrozenDict({"a": 1})


def _non_enumerable() -> Any:
    """等价：可枚举投影 ``{'a': 1}``，与 JS ``Object.keys``/``for...in`` 跳过非枚举 ``hidden:2`` 的结果一致；不等价：Python dict 不保存不可枚举自有键 ``hidden``。"""
    return {"a": 1}


def _symbol_key() -> Any:
    """等价：每次新建唯一 ``object()`` 作额外键（同 ``Symbol('s')`` 每次唯一）并附 ``'a': 2``，按 ``isinstance(k, str)`` 过滤后的字符串键投影与 JS ``Object.keys`` 一致；不等价：TV 编码按协议对非字符串键抛 ``NON_STRING_KEY``。"""
    return {object(): 1, "a": 2}


def _arguments_object() -> Any:
    """等价：映射 ``{'0': 1, '1': 2}``，与严格模式 JS ``arguments`` 的可枚举字符串键及 ``tagged``/快照结果一致；不等价：Python dict 没有 arguments 的 ``length``/非枚举 ``callee`` 特殊属性。"""
    return {"0": 1, "1": 2}


def _getter_limits() -> Any:
    """等价：带 ``maxOperations`` 访问器（property，读取即抛 ``Error('getter')``）的限额对象，供受限表达式 ``limits_of`` 走访问器描述符拒绝分支；不等价：Python property 由类持有而非实例自有描述符。"""
    return _GetterLimits()


SPECIALS: dict[str, Callable[[], Any]] = {
    "function": _function,
    "promise": _promise,
    "date": _date,
    "map": _map,
    "set": _set,
    "class-instance": _class_instance,
    "boxed-number": _boxed_number,
    "regexp": _regexp,
    "cyclic-object": _cyclic_object,
    "getter-object": _getter_object,
    "getter-limits": _getter_limits,
    "proxy": _proxy,
    "frozen-object": _frozen_object,
    "non-enumerable": _non_enumerable,
    "symbol-key": _symbol_key,
    "arguments-object": _arguments_object,
}


def build(name: str) -> Any:
    """Construct a fresh instance of special ``name`` from the closed whitelist."""
    if not isinstance(name, str) or name not in SPECIALS:
        raise ProtocolError("UNKNOWN_SPECIAL", "/specials", repr(name))
    return SPECIALS[name]()
