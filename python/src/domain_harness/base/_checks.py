"""逐行移植 TS ``model-json.ts`` 的 ``object``/``array``/``str``/``schema`` 校验器。"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from ._errors import invalid
from ._numbers import JsonValue, is_finite, is_safe_integer
from ._pytypes import is_type_instance
from ._sentinel import UNDEFINED, is_undefined
from ._utf import utf16_length, utf8_byte_length


def object(v: object) -> dict[str, Any]:
    """移植 ``model-json.ts:5`` ``object``（JS 普通对象对应 ``dict``，非 dict/list/null 拒绝）。"""
    if not is_type_instance(v, dict):
        invalid()
    return cast(dict[str, Any], v)


def array(v: object) -> list[Any]:
    """移植 ``model-json.ts:9`` ``array``（非 ``list`` 抛 ``MODEL_INVALID_JSON``）。"""
    if not is_type_instance(v, list):
        invalid()
    return cast(list[Any], v)


def str_value(v: object, max: int = 1048576) -> str:
    """移植 ``model-json.ts:13`` ``str``（避免遮蔽 Python 内置名 ``str``）。"""
    if not is_type_instance(v, str):
        return invalid()
    if utf16_length(v) > max or utf8_byte_length(v) > max:
        return invalid()
    return v


def _scalar(v: object, t: str) -> bool:
    """移植 ``model-json.ts:102`` ``scalar``（注意 ``bool`` 不是 ``number``/``integer``）。"""
    if t == "null":
        return v is None
    if t == "integer":
        return is_safe_integer(v)
    if t == "number":
        return is_finite(v)
    if t == "string":
        return is_type_instance(v, str)
    if t == "boolean":
        return is_type_instance(v, bool)
    return False


def _same_value_zero(a: Any, b: Any) -> bool:
    """JS ``Set.has`` 的 SameValueZero 语义（``-0`` 与 ``+0`` 相等，类型须一致）。"""
    if is_type_instance(a, bool) or is_type_instance(b, bool):
        return is_type_instance(a, bool) and is_type_instance(b, bool) and a is b
    if is_type_instance(a, str) and is_type_instance(b, str):
        return a == b
    if is_type_instance(a, (int, float)) and is_type_instance(b, (int, float)):
        return a == b
    return a is None and b is None


def schema(raw: JsonValue, strict: bool, root: bool = True) -> Callable[[JsonValue], bool]:
    """移植 ``model-json.ts:104`` ``schema``：把受限 JSON Schema 编译成谓词函数。

    构造期抛错分类与 TS 完全一致：``object``/``array``/``str`` 入参形态错误抛 ``MODEL_INVALID_JSON``；
    schema 结构或受支持子集限制不符抛 ``MODEL_SCHEMA_UNSUPPORTED``。返回的谓词对值返回 ``bool``。
    """
    s = object(raw)
    t = str_value(dict.get(s, "type", UNDEFINED), 16)
    if root and t != "object":
        invalid("MODEL_SCHEMA_UNSUPPORTED")

    extra_keys = ["properties", "required", "additionalProperties"] if t == "object" else (
        ["items"] if t == "array" else ["enum"]
    )
    allowed = {"type", "description", *extra_keys}
    desc = dict.get(s, "description", UNDEFINED)
    if any(k not in allowed for k in dict.keys(s)) or (not is_undefined(desc) and not is_type_instance(desc, str)):
        invalid("MODEL_SCHEMA_UNSUPPORTED")

    if t == "object":
        if dict.get(s, "additionalProperties", UNDEFINED) is not False:
            invalid("MODEL_SCHEMA_UNSUPPORTED")
        p = object(dict.get(s, "properties", UNDEFINED))
        req = [str_value(k, 1024) for k in array(dict.get(s, "required", UNDEFINED))]
        keys = list(dict.keys(p))
        if (
            len(set(req)) != len(req)
            or any(not dict.__contains__(p, k) for k in req)
            or (strict and len(req) != len(keys))
        ):
            invalid("MODEL_SCHEMA_UNSUPPORTED")
        checks: dict[str, Callable[[JsonValue], bool]] = {
            k: schema(dict.__getitem__(p, k), strict, False) for k in keys
        }

        def check_object(v: JsonValue) -> bool:
            if not is_type_instance(v, dict):
                return False
            o = cast(dict[str, Any], v)
            if not all(dict.__contains__(o, k) for k in req):
                return False
            # TS: Object.keys(o).every(k => checks.get(k)?.(o[k]) === true)
            # 即使 strict=False，未在 properties 声明的额外键也不允许通过（additionalProperties 必须为 false）。
            return all(
                k in checks and checks[k](dict.__getitem__(o, k)) is True for k in dict.keys(o)
            )

        return check_object

    if t == "array":
        items_raw = dict.get(s, "items", UNDEFINED)
        if is_undefined(items_raw):
            invalid("MODEL_SCHEMA_UNSUPPORTED")
        check_item = schema(items_raw, strict, False)
        return lambda v: is_type_instance(v, list) and all(check_item(item) for item in v)

    if t not in ("string", "number", "integer", "boolean", "null"):
        invalid("MODEL_SCHEMA_UNSUPPORTED")
    enum_raw = dict.get(s, "enum", UNDEFINED)
    values = None if is_undefined(enum_raw) else array(enum_raw)
    if values is not None and (len(values) == 0 or any(not _scalar(v, t) for v in values)):
        invalid("MODEL_SCHEMA_UNSUPPORTED")
    return lambda v: _scalar(v, t) and (values is None or any(_same_value_zero(v, item) for item in values))
