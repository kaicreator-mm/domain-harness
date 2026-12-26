"""I01 内部 JS 标量/对象语义辅助（与 ``query._js`` 同源；不依赖 dh_oracle，可在无 Node 环境运行）。

四个公开函数（``resolve_evidence`` / ``invalidate_evidence`` / ``select_next_decision`` /
``prepare_candidates``）都是同步纯计算，对域级非法值返回失败对象而不抛异常；只有 TS 引擎在
结构性误用（读取 ``undefined``/``null`` 的属性、调用非函数等）时会抛 ``TypeError``，这里复刻
该通道与 V8 错误文案，供参照 throw 场景逐字段比对。
"""
import asyncio
import inspect
from contextlib import suppress
from typing import Any, NoReturn

from domain_harness.base import UNDEFINED
from domain_harness.base._numbers import is_js_number
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_hole, is_undefined

__all__ = [
    "UNDEFINED",
    "dispose_unawaited",
    "distinct",
    "get_prop",
    "has_own",
    "has_own_index",
    "is_async_function",
    "js_length",
    "js_nonempty",
    "js_number_gt",
    "js_truthy",
    "js_trim",
    "length_gt",
    "map_get",
    "map_size",
    "read_prop",
    "set_has",
    "set_size",
    "strict_eq",
    "synchronous",
]

#: ECMAScript WhiteSpace（TAB/VT/FF/SP/NBSP/ZWNBSP + Zs 类）与 LineTerminator（LF/CR/LS/PS）全集。
_JS_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def js_trim(value: str) -> str:
    """ECMAScript ``String.prototype.trim()``（集合与 Python ``str.strip()`` 缺省集合不同，须显式给出）。"""
    return value.strip(_JS_TRIM_CHARS)


def js_nonempty(value: Any) -> bool:
    """TS ``nonempty``（standard-evidence.ts:65）：``typeof s === 'string' && s.trim().length > 0``。"""
    return is_type_instance(value, str) and len(js_trim(value)) > 0


def get_prop(obj: Any, key: str) -> Any:
    """读取一次 JS 风格属性（缺失/undefined 返回 ``base.UNDEFINED``，getter/``__getitem__`` 异常原样传播）。"""
    if isinstance(obj, dict):
        try:
            return obj[key]
        except KeyError:
            return UNDEFINED
    return getattr(obj, key, UNDEFINED)


def read_prop(obj: Any, key: str) -> Any:
    """JS ``obj.key``：对 ``undefined``/``null`` 读取抛 V8 同文案 ``TypeError``；其余缺失返回 ``UNDEFINED``。"""
    if is_undefined(obj):
        raise TypeError(f"Cannot read properties of undefined (reading '{key}')")
    if obj is None:
        raise TypeError(f"Cannot read properties of null (reading '{key}')")
    return get_prop(obj, key)


def js_length(value: Any) -> Any:
    """JS ``value.length``：nullish 抛 V8 ``TypeError``；list/str 返回长度；其余值返回 ``UNDEFINED``。"""
    if is_undefined(value):
        raise TypeError("Cannot read properties of undefined (reading 'length')")
    if value is None:
        raise TypeError("Cannot read properties of null (reading 'length')")
    if is_type_instance(value, (list, str)):
        return len(value)
    return UNDEFINED


def length_gt(value: Any, cap: Any) -> bool:
    """``value.length > cap``：length 为 undefined（普通对象等）时按 NaN 比较处理，恒为假。"""
    length = js_length(value)
    return js_number_gt(length, cap)


def js_number_gt(left: Any, right: Any) -> bool:
    """JS 数值 ``left > right``；任一操作数不是 JS number（含 undefined/NaN）时比较为假。"""
    if is_js_number(left) and is_js_number(right):
        return left > right  # type: ignore[operator]
    return False


def map_size(revisions: Any) -> Any:
    """TS ``ReadonlyMap.size``：nullish 抛 V8 ``TypeError``；dict 按条目数计；无 ``size`` 属性的值返回 ``UNDEFINED``。"""
    if is_undefined(revisions):
        raise TypeError("Cannot read properties of undefined (reading 'size')")
    if revisions is None:
        raise TypeError("Cannot read properties of null (reading 'size')")
    if isinstance(revisions, dict):
        return len(revisions)
    return get_prop(revisions, "size")


def map_get(mapping: Any, key: Any) -> Any:
    """JS ``Map.get``：任意键（含不可哈希对象）无匹配返回 ``UNDEFINED``，绝不抛异常。

    Python ``dict.get`` 缺失返回 ``None``，这里统一映射为 ``UNDEFINED``（JS Map 不存取 null 哨兵；
    对下游 strict_eq 判定两者等价）。
    """
    try:
        value = mapping.get(key)
    except TypeError:
        return UNDEFINED
    return UNDEFINED if value is None else value


def set_has(target: Any, value: Any) -> bool:
    """JS ``Set.has``/``Map.has``：不可哈希值按引用比较语义无法命中，返回 False。"""
    try:
        return value in target
    except TypeError:
        return False


def set_size(value: Any) -> int:
    """JS ``new Set(value).size``：字符串按字符迭代；不可迭代值（数字等）得到空集，size 为 0。"""
    try:
        return len(set(value))
    except TypeError:
        return 0


def has_own(obj: Any, key: str) -> bool:
    """JS ``Object.hasOwn(obj, key)``：仅自有可枚举属性；dict 用键存在性，其余对象用属性存在性。"""
    if isinstance(obj, dict):
        return key in obj
    try:
        return hasattr(obj, key)
    except Exception:
        return False


def has_own_index(seq: Any, index: int) -> bool:
    """JS ``Object.hasOwn(array, i)``：越界或空洞（oracle 线码还原的 ``HOLE``）均为 False。"""
    if not isinstance(seq, list):
        return has_own(seq, str(index))
    if not 0 <= index < len(seq):
        return False
    return not is_hole(seq[index])


def distinct(xs: Any) -> bool:
    """TS ``distinct``（standard-evidence.ts:66）：``new Set(xs).size === xs.length``。

    JS Set 按 SameValueZero 去重；Python 集合对不可哈希元素退化为恒等比较（JS 对象按引用去重）。
    """
    try:
        return len(set(xs)) == len(xs)
    except TypeError:
        seen: list[Any] = []
        for item in xs:
            if any(item is other for other in seen):
                return False
            seen.append(item)
        return True


def strict_eq(left: Any, right: Any) -> bool:
    """JS ``===``（严格相等）：布尔不与数字相等、``undefined``/``null`` 各自独立、NaN 不等自身。"""
    if is_type_instance(left, bool) or is_type_instance(right, bool):
        return is_type_instance(left, bool) and is_type_instance(right, bool) and left is right
    if is_undefined(left) or is_undefined(right):
        return is_undefined(left) and is_undefined(right)
    if left is None or right is None:
        return left is None and right is None
    if is_js_number(left) and is_js_number(right):
        return left == right
    if is_type_instance(left, str) and is_type_instance(right, str):
        return left == right
    return left is right


def js_truthy(value: Any) -> bool:
    """ECMAScript ``ToBoolean``（注意 Python ``bool({})``/``bool([])`` 与 JS 对象真值性不同）。"""
    if value is None or is_undefined(value):
        return False
    if is_type_instance(value, bool):
        return value
    if is_type_instance(value, float):
        return value != 0.0 and value == value  # NaN 为假
    if isinstance(value, int):
        return value != 0
    if is_type_instance(value, str):
        return len(value) > 0
    return True


def is_async_function(fn: Any) -> bool:
    """对应 Node ``util.types.isAsyncFunction``（Python ``async def`` 协程函数）。"""
    return inspect.iscoroutinefunction(fn)


def synchronous(value: Any) -> bool:
    """TS ``synchronous``（standard-evidence.ts:68）：真实 Promise（Python 协程对象）只观察拒绝并判非同步。

    非 Promise 值一律视为同步；thenable 等伪 Promise 不被识别（与 ``util.types.isPromise`` 一致），
    其合法性由调用方后续的有限数/布尔检查兜底。
    """
    if inspect.iscoroutine(value):
        dispose_unawaited(value)
        return False
    return True


def dispose_unawaited(value: Any) -> None:
    """丢弃尚未消费的协程/Future：关闭未启动协程（不执行业务体），观察已完成 Future 的异常。"""
    if inspect.iscoroutine(value):
        with suppress(Exception):
            value.close()
    elif isinstance(value, asyncio.Future) and value.done() and not value.cancelled():
        with suppress(Exception):
            value.exception()


def policy_failure(reason: str) -> NoReturn:
    """TS ``throw new Error('EVIDENCE_POLICY_RESULT')`` 的内部等价物（总被上层捕获为 ``POLICY_FAILED``）。"""
    raise ValueError(reason)
