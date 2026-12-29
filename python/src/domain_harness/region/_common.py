"""槽位与动态区域的共享内部件（TS ``workflow-slots.ts`` 头部的值协议）。

TS ``Object.freeze`` 的不可变性在 Python 以 ``_Frozen``（拒绝写入的 ``dict`` 子类，
支持 ``weakref`` 与身份哈希）表达；冻结数组以 ``tuple`` 表达。这两条都是仓库既有先例
（``domain_harness.database._durable`` 的 ``_FrozenOptions``、``decision._evidence`` 的
全新 dict 副本），W03 里大量 ``WeakSet``/``WeakMap``/``Set`` 按对象身份登记，
``MappingProxyType`` 既不可弱引用也不可哈希，故选 dict 子类。
"""
from __future__ import annotations

import math
from typing import Any

from domain_harness.base._utf import utf8_byte_length

#: ECMAScript ``String.prototype.trim`` 的空白集合（≠ Python ``str.strip()``）。
_JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)

MAX_SAFE_INTEGER = 2**53 - 1


def js_trim(value: str) -> str:
    """ECMAScript ``trim()``：按 JS 空白集合裁剪两端（先例 database/_util.py）。"""
    return value.strip(_JS_TRIM_CHARS)


def byte_length(value: str) -> int:
    """TS ``Buffer.byteLength(s)``（UTF-8 字节数）。"""
    return utf8_byte_length(value)


class _Frozen(dict):
    """拒绝写入的 ``dict`` 子类（TS ``Object.freeze`` 的浅冻结表达）。

    ``__hash__`` 按对象身份（JS 对象按身份进 ``Set``/``WeakMap``）；支持 ``weakref``，
    使 ``WeakSet``/``WeakKeyDictionary`` 的条目随对象存活期自动清理。
    """

    __dh_frozen_mapping__ = True  # HYG5 C（配合 codec HYG5 B）：显式 opt-in 标记

    @staticmethod
    def _immutable(*_args: Any, **_kwargs: Any) -> Any:
        raise TypeError("frozen region record")

    __setitem__ = _immutable
    __delitem__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable

    def __ior__(self, _other: Any) -> Any:
        raise TypeError("frozen region record")

    def __hash__(self) -> int:
        return id(self)

    def copy(self) -> dict[str, Any]:
        return dict(self)


def freeze(data: Any) -> Any:
    """TS ``Object.freeze``：对象 → ``_Frozen``（浅）；数组 → ``tuple``（天然不可变）。"""
    if isinstance(data, list):
        return tuple(data)
    if isinstance(data, dict) and not isinstance(data, _Frozen):
        return _Frozen(data)
    return data


def is_frozen(value: Any) -> bool:
    """TS ``Object.isFrozen``：``_Frozen`` 记录或 ``tuple``（冻结数组）为真。"""
    return isinstance(value, _Frozen) or isinstance(value, tuple)


def is_plain_object(value: Any) -> bool:
    """TS 普通对象判定（原型为 ``Object.prototype``/``null``，非 Proxy、非数组）。

    Python 等价（W02 已落地的普通对象规则）：精确 ``dict``、其冻结子类 ``_Frozen``
    与 ``MappingProxyType`` 均为普通对象；``list``/标量/任意类实例都不是。
    """
    if isinstance(value, _Frozen):
        return True
    from domain_harness.model._contract import _FrozenObject
    if type(value) is _FrozenObject:
        return True
    if type(value) is dict:
        return True
    return type(value).__name__ == "mappingproxy"


def _is_js_bigint(value: Any) -> bool:
    """JS ``typeof value === 'bigint'``（``JsBigInt`` 是 int 子类；database/_util 同款结构判定）。"""
    if not isinstance(value, int) or isinstance(value, bool):
        return False
    return any(getattr(c, "__name__", None) == "JsBigInt" for c in type(value).__mro__)


def same_value(left: Any, right: Any) -> bool:
    """JS ``Object.is``：NaN 相等、0 与 -0 不等、其余 SameValue（对象按身份）。"""
    if left is right:
        return True
    if _is_js_bigint(left) != _is_js_bigint(right):
        return False
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        fa, fb = float(left), float(right)
        if math.isnan(fa) and math.isnan(fb):
            return True
        if fa == 0.0 and fb == 0.0:
            return math.copysign(1.0, fa) == math.copysign(1.0, fb)
        return repr(fa) == repr(fb)
    if isinstance(left, str) and isinstance(right, str):
        return left == right
    return False


def is_error(value: BaseException) -> bool:
    """TS ``error instanceof Error`` 判定在本模块只用于异常传播路径，不直接观察。"""
    return isinstance(value, Exception)


def undefined_if_absent(value: Any) -> Any:
    """TS 侧缺省实参：Python 缺键读取约定返回 ``UNDEFINED`` 哨兵。"""
    return UNDEFINED if is_undefined(value) else value
