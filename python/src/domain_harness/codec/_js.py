"""JS 语义小件（durable 三文件的共用底层）：ECMAScript ``trim``、UTF-16 排序、
``JSON.stringify`` 文本化、``Math.min``/``ToNumber``、普通对象/容器判定与冻结表达。

全部为模块私有（先例 ``database/_util.py``、``decision/_js.py``）；不跨模块导入其它模块的
私有件，运行依赖只有 ``domain_harness.base`` 与标准库。
"""
from __future__ import annotations

import hashlib
import math
from typing import Any

from domain_harness.base import Undefined, is_safe_integer, utf8_byte_length
from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._json import js_object_keys
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import json_quote, utf16_units, utf8_bytes

#: ECMAScript ``String.prototype.trim`` 的空白集合（≠ Python ``str.strip()``：
#: 含 U+FEFF、U+00A0、U+2000–U+200A、U+2028/2029、U+202F、U+205F、U+3000，
#: **不含** U+0085 与 U+001C–U+001F）。模块私有，不跨模块导入。
JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)

#: TS ``buffer.constants.MAX_LENGTH``（本 Node 构建为 2^53-1）；冻结合同常量（README 说明）。
MAX_LENGTH = 2**53 - 1

#: TS ``buffer.constants.MAX_STRING_LENGTH``（V8 字符串长度上限，64 位构建为 2^30-9）。
MAX_STRING_LENGTH = 2**30 - 9


def js_trim(value: str) -> str:
    """ECMAScript ``trim()``：按 JS 空白集合裁剪两端。"""
    return value.strip(JS_TRIM_CHARS)


def utf16_sort_key(text: str) -> tuple[int, ...]:
    """JS 默认 ``Array.prototype.sort``/``<`` 的字符串次序：UTF-16 码元逐位比较。

    astral 字符（代理对 0xD800..0xDFFF）排在 U+E000..U+FFFF 之前——Python 按码点排序
    会把 astral 放到最后，必须用码元元组作排序键。
    """
    return tuple(utf16_units(text))


def is_js_bigint(value: Any) -> bool:
    """JS ``typeof value === 'bigint'``（``JsBigInt`` 是 ``int`` 子类，按结构识别，
    与 ``region/_common.py`` 同款；不导入 ``dh_oracle``）。"""
    if not isinstance(value, int) or isinstance(value, bool):
        return False
    return any(getattr(c, "__name__", None) == "JsBigInt" for c in type(value).__mro__)


class _Frozen(dict):
    """拒绝写入的 ``dict`` 子类（TS ``Object.freeze`` 的浅冻结表达，region 先例）。

    ``__hash__`` 按对象身份；支持 ``weakref``（清单以身份登记进 ``WeakKeyDictionary``）。
    """

    @staticmethod
    def _immutable(*_args: Any, **_kwargs: Any) -> Any:
        raise TypeError("frozen codec record")

    __setitem__ = _immutable
    __delitem__ = _immutable
    clear = _immutable
    pop = _immutable
    popitem = _immutable
    setdefault = _immutable
    update = _immutable

    def __ior__(self, _other: Any) -> Any:
        raise TypeError("frozen codec record")

    def __hash__(self) -> int:
        return id(self)

    def copy(self) -> dict[str, Any]:
        return dict(self)


def freeze(data: Any) -> Any:
    """TS ``Object.freeze``：对象 → ``_Frozen``（浅）；数组 → ``tuple``。"""
    if isinstance(data, list):
        return tuple(data)
    if isinstance(data, dict) and not isinstance(data, _Frozen):
        return _Frozen(data)
    return data


def is_frozen(value: Any) -> bool:
    """TS ``Object.isFrozen``：``_Frozen`` 或 ``tuple`` 为真。"""
    return isinstance(value, _Frozen) or isinstance(value, tuple)


def is_plain_mapping(value: Any) -> bool:
    """TS 普通对象（原型 ``Object.prototype``/``null``，非 Proxy、非数组）的 Python 等价：
    精确 ``dict``、``MappingProxyType``，以及 SDK 内部模块定义的冻结记录类
    （``domain_harness.*`` 的 dict 子类是 TS ``Object.freeze`` 后普通对象的仓库先例表达，
    见 region ``_Frozen``；调用方自定义 dict 子类仍拒绝，见 README 已解释差异）。"""
    if isinstance(value, _Frozen):
        return True
    if type(value) is dict:
        return True
    if type(value).__name__ == "mappingproxy":
        return True
    return isinstance(value, dict) and getattr(type(value), "__module__", "").startswith("domain_harness.")


def is_plain_array(value: Any) -> bool:
    """TS 真数组（``Array.isArray`` 且原型 ``Array.prototype``）：精确 ``list`` 与 ``tuple``。"""
    return type(value) is list or type(value) is tuple


def is_js_number(value: Any) -> bool:
    """JS ``typeof value === 'number'``：``float`` 或非 ``bool`` 的原生 ``int``（bigint 不是）。"""
    return is_type_instance(value, float) or type(value) is int


def same_value(left: Any, right: Any) -> bool:
    """JS ``Object.is``：NaN 相等、+0 与 -0 不等、对象按身份。"""
    if left is right:
        return True
    if is_js_bigint(left) != is_js_bigint(right):
        return False
    if is_type_instance(left, bool) or is_type_instance(right, bool):
        return left is right
    if is_js_number(left) and is_js_number(right):
        fa, fb = float(left), float(right)  # type: ignore[arg-type]
        if math.isnan(fa) and math.isnan(fb):
            return True
        if fa == 0.0 and fb == 0.0:
            return fa == fb and math.copysign(1.0, fa) == math.copysign(1.0, fb)
        return fa == fb
    return False


def to_number(value: Any) -> Any:
    """JS ``ToNumber`` 的本模块值域子集（``Math.min`` 用）；不可转换为 ``NaN``。

    ``undefined``/缺失 → NaN；``null`` → 0；布尔 → 0/1；数字原样；纯数字字符串 → 数值；
    其余（含 bigint——``Math.min(1n,2)`` 在 JS 抛 TypeError，此处按不可转 NaN 保守处理）
    → NaN。
    """
    if is_undefined(value) or isinstance(value, Undefined):
        return math.nan
    if value is None:
        return 0
    if is_type_instance(value, bool):
        return 1 if value else 0
    if is_js_number(value):
        return value
    if isinstance(value, str):
        text = value.strip(" \t\n\v\f\r ﻿")
        if text == "":
            return 0
        try:
            num = float(text)
        except ValueError:
            return math.nan
        return num
    return math.nan


def js_min(left: Any, right: Any) -> Any:
    """JS ``Math.min(a, b)``：任一侧不可转数字即 NaN，否则取较小原值。"""
    fa, fb = to_number(left), to_number(right)
    if (isinstance(fa, float) and math.isnan(fa)) or (isinstance(fb, float) and math.isnan(fb)):
        return math.nan
    return left if fa <= fb else right


def stringify(value: Any) -> str:
    """JS ``JSON.stringify`` 对本模块值域的精确文本（键按插入序、数字最短往返、
    非 ASCII 不转义、孤立代理项小写转义）。

    ``undefined`` 哨兵值作为对象成员时按 JS 语义**整键省略**；根值为 undefined 时返回
    ``undefined`` 字面（本模块调用方都不会走到这一支）。bigint 按抛 ``TypeError``。
    """
    return _stringify(value, is_root=True)


def _stringify(value: Any, is_root: bool) -> str:
    if is_undefined(value) or isinstance(value, Undefined):
        if is_root:
            return "undefined"
        raise TypeError("undefined member must be omitted by the caller")
    if value is None:
        return "null"
    if is_type_instance(value, bool):
        return "true" if value else "false"
    if is_js_bigint(value):
        raise TypeError("Do not know how to serialize a BigInt")
    if is_js_number(value):
        return js_number_to_string(value)  # type: ignore[arg-type]
    if is_type_instance(value, str):
        return json_quote(value)
    if is_plain_array(value):
        return "[" + ",".join(_member_text(item) for item in value) + "]"
    if is_plain_mapping(value):
        members = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError("object keys must be strings")
            if is_undefined(item) or isinstance(item, Undefined):
                continue  # JS JSON.stringify: undefined-valued members are omitted
            members.append(json_quote(key) + ":" + _stringify(item, is_root=False))
        return "{" + ",".join(members) + "}"
    raise TypeError("Converting unexpected structure to JSON")


def _member_text(item: Any) -> str:
    """数组成员：``undefined``/空洞位序列化为 ``null``（JS JSON.stringify 数组语义）。"""
    if is_undefined(item) or isinstance(item, Undefined):
        return "null"
    return _stringify(item, is_root=False)


def sha256_hex_text(text: str) -> str:
    """``createHash('sha256').update(text).digest('hex')``：对 UTF-8 字节（孤立代理项按
    U+FFFD 替换，与 Node ``Buffer`` 一致）求摘要，小写十六进制。"""
    return hashlib.sha256(utf8_bytes(text)).hexdigest()


def safe_integer(value: Any) -> bool:
    """``Number.isSafeInteger``（布尔不是数字）。"""
    if is_type_instance(value, bool) or is_js_bigint(value) or not is_js_number(value):
        return False
    return is_safe_integer(value)  # type: ignore[arg-type]


def js_number_text(value: Any) -> str:
    """``JSON.stringify(number)`` 的十进制文本（最短往返、``1e+21`` 科学计数法）。"""
    return js_number_to_string(value)  # type: ignore[arg-type]


def js_number_is_neg_zero(value: Any) -> bool:
    """``Object.is(v, -0)``。"""
    return is_type_instance(value, float) and value == 0.0 \
        and math.copysign(1.0, value) < 0.0  # type: ignore[arg-type]


def own_keys(value: Any) -> list[Any]:
    """普通对象/数组的自有键：``dict`` 即键列表（数组按 TS ``Reflect.ownKeys`` 语义为
    下标 + ``length``，由调用方按数组分支直接计算，不经过这里）。"""
    return list(value.keys())


def array_names(length: int) -> list[str]:
    """稠密数组的输出键序（``Array.from({length}, (_, i) => String(i))``）。"""
    return [str(i) for i in range(length)]


def utf8_len(value: str) -> int:
    """``Buffer.byteLength(s)``（UTF-8 字节，孤立代理项按 3 字节）。"""
    return utf8_byte_length(value)


def key_order(keys: Any) -> list[str]:
    """``base`` 的 JS ``Object.keys`` 键序（数组索引键升序在前，其余插入序）。"""
    return js_object_keys(keys)


__all__ = [
    "MAX_LENGTH",
    "MAX_STRING_LENGTH",
    "JS_TRIM_CHARS",
    "freeze",
    "is_frozen",
    "is_js_bigint",
    "is_js_number",
    "is_plain_array",
    "is_plain_mapping",
    "js_min",
    "js_number_is_neg_zero",
    "js_number_text",
    "js_trim",
    "safe_integer",
    "same_value",
    "sha256_hex_text",
    "stringify",
    "to_number",
    "utf16_sort_key",
]
