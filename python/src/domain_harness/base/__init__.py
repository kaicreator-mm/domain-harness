"""DomainHarness 内部基础值协议（A02）。

移植 ``packages/domain-harness/src/model-json.ts`` 及所需 JS/UTF-8 标量语义。
本模块是内部接缝（类似 TS 的 ``model-json.ts``），不写入根包 ``domain_harness`` 导出。
"""
from __future__ import annotations

from ._checks import array, object, schema, str_value
from ._errors import JsonSyntaxError, ModelJsonError, Utf8DecodeError, invalid
from ._json import parse_json, snapshot_json
from ._numbers import JsonValue, is_finite, is_integer, is_safe_integer, valid_number
from ._sentinel import UNDEFINED, Undefined
from ._utf import decode_utf8, to_well_formed, utf16_length, utf8_byte_length
from .clock import Clock, FakeClock, SystemClock

__all__ = [
    "Clock",
    "FakeClock",
    "JsonSyntaxError",
    "JsonValue",
    "ModelJsonError",
    "SystemClock",
    "UNDEFINED",
    "Undefined",
    "Utf8DecodeError",
    "array",
    "decode_utf8",
    "invalid",
    "is_finite",
    "is_integer",
    "is_safe_integer",
    "object",
    "parse_json",
    "schema",
    "snapshot_json",
    "str_value",
    "to_well_formed",
    "utf16_length",
    "utf8_byte_length",
    "valid_number",
]
