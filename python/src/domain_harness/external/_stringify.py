"""紧凑 JS ``JSON.stringify``（TS ``standard-workflow-http.ts:10`` 的 body 口径）。

数字用 ``js_number_to_string``（A01 参照校准的最短往返口径）、字符串用 ``json_quote``
（ES2019 well-formed）、键序用 ``js_object_keys``（类数组索引升序在前、其余插入序），
非有限数一律 ``null``——与 ``domain_harness.files`` 的 A01 校准投影同源。
"""
import math
from typing import Any

from domain_harness.base._json import js_object_keys
from domain_harness.base._numbers import js_number_to_string
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._utf import json_quote


def json_stringify(value: Any) -> str:
    """紧凑 ``JSON.stringify``：输入域为 JSON 值（snapshot 产物）；不可表示值按 TS 变 ``null``。"""
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if is_type_instance(value, str):
        return json_quote(value)
    if is_type_instance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            # TS JSON.stringify：NaN 与 ±Infinity 一律为 null（含嵌套位置）。
            return "null"
        return js_number_to_string(value)
    if is_type_instance(value, list):
        return "[" + ",".join(json_stringify(item) for item in value) + "]"
    if is_type_instance(value, dict):
        keys = js_object_keys([k for k in value.keys() if isinstance(k, str)])
        return "{" + ",".join(json_quote(k) + ":" + json_stringify(value[k]) for k in keys) + "}"
    return "null"
