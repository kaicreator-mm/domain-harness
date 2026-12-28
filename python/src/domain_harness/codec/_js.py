"""JS 语义小件（durable 三文件的共用底层）：ECMAScript ``trim``、UTF-16 排序、
``JSON.stringify`` 文本化、``Math.min``/``ToNumber``、普通对象/容器判定与冻结表达。

全部为模块私有（先例 ``database/_util.py``、``decision/_js.py``）；不跨模块导入其它模块的
私有件，运行依赖只有 ``domain_harness.base`` 与标准库。
"""
from __future__ import annotations

import hashlib
import math
import re
from types import MappingProxyType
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

#: TS ``buffer.constants.MAX_STRING_LENGTH``（Node v22.23.3 实测 ``require('buffer').constants``
#: → 536870888，即 2^29 − 24；``MAX_LENGTH`` 为 2^53 − 1）。冻结合同常量。
MAX_STRING_LENGTH = 2**29 - 24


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

    __dh_frozen_mapping__ = True  # HYG5 B：显式 opt-in 标记（is_plain_mapping）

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
    **精确** ``dict``、**精确** ``types.MappingProxyType``（按类型同一性判定，不按
    ``__name__``），以及**自有类属性**（不沿 MRO 继承）标记
    ``__dh_frozen_mapping__ is True`` 的 dict 子类（SDK 内部四个冻结记录类：本模块
    ``_Frozen``、``database._durable._FrozenOptions``、``region._common._Frozen``、
    ``region._capabilities._HybridBinding``——TS ``Object.freeze`` 后普通对象的仓库表达）。
    这四类的任何用户子类（继承标记或 opt-out ``= False``）、伪造 ``__module__`` 前缀的、
    以 ``mappingproxy`` 命名冒名的调用方 dict 子类一律拒绝，见 README 已解释差异。"""
    cls = type(value)
    if cls is dict or cls is MappingProxyType:
        return True
    return cls.__dict__.get("__dh_frozen_mapping__") is True


def is_plain_array(value: Any) -> bool:
    """TS 真数组（``Array.isArray`` 且原型 ``Array.prototype``）：精确 ``list`` 与 ``tuple``。"""
    return type(value) is list or type(value) is tuple


def is_js_number(value: Any) -> bool:
    """JS ``typeof value === 'number'``：``float`` 或非 ``bool`` 的原生 ``int``（bigint 不是）。"""
    return is_type_instance(value, float) or type(value) is int


def same_value(left: Any, right: Any) -> bool:
    """JS ``Object.is``：**原始值按值、对象按身份**——NaN 相等、+0 与 -0 不等、str 与
    ``JsBigInt`` 按值比较（运行时拼出的等值新串/相等 BigInt 与 TS 一致判等）、跨类型恒
    false（BigInt vs number、str vs 非 str）、其余对象按身份。"""
    if left is right:
        return True
    if is_js_bigint(left) and is_js_bigint(right):
        return int(left) == int(right)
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
    if is_type_instance(left, str) and is_type_instance(right, str):
        return left == right
    return False


_DECIMAL_LITERAL = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")
_HEX_LITERAL = re.compile(r"0[xX][0-9a-fA-F]+")
_OCTAL_LITERAL = re.compile(r"0[oO][0-7]+")
_BINARY_LITERAL = re.compile(r"0[bB][01]+")
_INFINITY_LITERAL = re.compile(r"[+-]?Infinity")


def _number_of(text: str) -> Any:
    """ECMAScript ``StringNumericLiteral`` 文法（TS ``+text`` / ``ToNumber(string)``）。

    首尾 ``JS_TRIM_CHARS`` 全集裁剪；空串 → 0；``Infinity``（带符号）→ ±inf；
    ``0x`` / ``0o`` / ``0b`` 整数字面量（无符号）；十进制字面量（符号 / 小数 / 指数，
    **只认 ASCII 数字**——Python ``re`` 的 ``\\d`` 会接受 Unicode 数字而 TS 不接受）；
    其余（``1_0``、``inf``、``nan``、``1e``、``-0x10`` 等）→ NaN。指数溢出按 IEEE754
    得 ±Infinity（与 ``ToNumber("1e999") === Infinity`` 一致）。
    """
    trimmed = js_trim(text)
    if trimmed == "":
        return 0
    if _INFINITY_LITERAL.fullmatch(trimmed):
        return math.inf if not trimmed.startswith("-") else -math.inf
    if _HEX_LITERAL.fullmatch(trimmed):
        return int(trimmed, 16)
    if _OCTAL_LITERAL.fullmatch(trimmed):
        return int(trimmed, 8)
    if _BINARY_LITERAL.fullmatch(trimmed):
        return int(trimmed, 2)
    if _DECIMAL_LITERAL.fullmatch(trimmed):
        num = float(trimmed)
        if math.isinf(num) or math.isnan(num):
            return num
        if num.is_integer() and num != 0:
            return int(num)
        return num  # 保留 -0.0 与小数
    return math.nan


def _array_to_string(value: Any) -> str:
    """``Array.prototype.toString``：元素 ``null``/``undefined`` → 空串、嵌套数组递归、
    其余 ``ToString(element)``，逗号连接。"""
    parts = []
    for item in value:
        if is_undefined(item) or isinstance(item, Undefined):
            parts.append("")
        elif item is None:
            parts.append("")
        elif is_type_instance(item, bool):
            parts.append("true" if item else "false")
        elif is_js_number(item):
            parts.append(js_number_text(item))
        elif is_type_instance(item, str):
            parts.append(item)
        elif is_js_bigint(item):
            parts.append(str(int(item)))
        elif is_plain_array(item):
            parts.append(_array_to_string(item))
        else:
            parts.append(_to_string_text(_to_primitive_string(item)))
    return ",".join(parts)


def _to_string_text(primitive: Any) -> str:
    """JS ``ToString``（原始值）：``null`` → ``"null"``、``undefined`` → ``"undefined"``、
    其余 ``str()``（数字最短往返、布尔字面量）。"""
    if primitive is None:
        return "null"
    if is_undefined(primitive) or isinstance(primitive, Undefined):
        return "undefined"
    return str(primitive)


_MEMBER_ABSENT = object()


def _member_of(value: Any, name: str) -> Any:
    """TS 属性访问镜像：先对象属性，普通映射再查同名**键**（TS 夹具 ``{valueOf(){…}}`` 的
    Python 镜像是 ``{"valueOf": fn}`` 普通字典）；缺席返回 ``_MEMBER_ABSENT``——
    「成员存在但不可调用」与「成员缺席」是两种不同形态（``OrdinaryToPrimitive`` 对前者
    跳过、对 toString 步的最后缺席回退不同）。"""
    if hasattr(value, name):
        return getattr(value, name)
    if is_plain_mapping(value) and name in value:
        return value[name]
    return _MEMBER_ABSENT


def _to_primitive_string(value: Any) -> Any:
    """``OrdinaryToPrimitive`` 的 **toString 步**（hint number 收尾）：``toString`` 成员
    缺席 → ``str(value)``（镜像继承的 ``Object.prototype.toString`` → 字符串文法）；成员
    **存在但不可调用**、或调用结果不是原始值（None/UNDEFINED/str/bool/int/float）→ 抛
    ``TypeError("Cannot convert object to primitive value")``（V8 文案，Node 实测）。返回
    原始值（可含 ``null`` / undefined，由 ``ToNumber`` / ``ToString`` 继续处理）。"""
    to_str = _member_of(value, "toString")
    if to_str is _MEMBER_ABSENT:
        return str(value)
    if not callable(to_str):
        raise TypeError("Cannot convert object to primitive value")
    result = to_str()
    if not (
        result is None or is_undefined(result) or isinstance(result, Undefined)
        or is_type_instance(result, (str, bool, int, float))
    ):
        raise TypeError("Cannot convert object to primitive value")
    return result


def to_primitive(value: Any) -> Any:
    """``ToPrimitive`` hint number：原始值原样（str/bool/int/float/``JsBigInt``/null/
    undefined）；数组 → ``Array.prototype.toString`` 文本；其它对象 → ``valueOf()`` 返回
    原始值则用之（含映射键形态；成员存在但不可调用则**跳过**），否则走 toString 步
    （见 :func:`_to_primitive_string` 的 TypeError 规则）。用户回调抛出的异常**原样穿出**
    （JS 语义）。"""
    if (
        value is None or is_undefined(value) or isinstance(value, Undefined)
        or is_type_instance(value, (str, bool, int, float))
    ):
        return value
    if is_plain_array(value):
        return _array_to_string(value)
    value_of = _member_of(value, "valueOf")
    if callable(value_of):
        primitive = value_of()
        if (
            primitive is None or is_undefined(primitive) or isinstance(primitive, Undefined)
            or is_type_instance(primitive, (str, bool, int, float))
        ):
            return primitive
    return _to_primitive_string(value)


def _to_number_primitive(primitive: Any) -> Any:
    """原始值的 ``ToNumber``：``undefined`` → NaN、``null`` → 0、布尔 → 0/1、数字原样、
    ``JsBigInt`` → 抛 V8 文案的 ``TypeError``（``Math.min`` 的语义）、字符串 → 文法。"""
    if is_undefined(primitive) or isinstance(primitive, Undefined):
        return math.nan
    if primitive is None:
        return 0
    if is_type_instance(primitive, bool):
        return 1 if primitive else 0
    if is_js_number(primitive):
        return primitive
    if is_js_bigint(primitive):
        raise TypeError("Cannot convert a BigInt value to a number")
    if is_type_instance(primitive, str):
        return _number_of(primitive)
    return math.nan


def to_number(value: Any) -> Any:
    """ECMAScript ``ToNumber``（``Math.min`` / ``intersect_durable_limits`` 用）。

    ``undefined``/缺失 → NaN；``null`` → 0；布尔 → 0/1；数字原样；``JsBigInt`` → 抛
    ``TypeError``（V8 文案，``Math.min`` 混 BigInt 的同步 TypeError）；数组 →
    ``Array.prototype.toString`` → 字符串文法；其它对象 → ``ToPrimitive`` hint number。
    """
    return _to_number_primitive(to_primitive(value))


def _as_float(value: Any) -> float:
    try:
        return float(value)
    except OverflowError:
        return math.inf if value > 0 else -math.inf


def js_min(left: Any, right: Any) -> Any:
    """JS ``Math.min(a, b)``：恒返回**数字**（任一侧转出 NaN 即 NaN；BigInt 抛 TypeError；
    ``+0``/``-0`` 平局取 ``-0``，与规范一致）。"""
    a = to_number(left)
    b = to_number(right)
    if (isinstance(a, float) and math.isnan(a)) or (isinstance(b, float) and math.isnan(b)):
        return math.nan
    fa, fb = _as_float(a), _as_float(b)
    if fa < fb:
        return a
    if fb < fa:
        return b
    if fa == 0.0 and fb == 0.0 and (math.copysign(1.0, fa) < 0 or math.copysign(1.0, fb) < 0):
        return -0.0
    return a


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
