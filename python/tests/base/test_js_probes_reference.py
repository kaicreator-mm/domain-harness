"""从 978 条 ``value/js-probe`` 记录中挑出与 base 能力对应的探针逐条对照。

选取原则与未选探针归属见 ``python/src/domain_harness/base/README.md``：
- 完整驱动全部记录的探针类（16 个）：
  ``utf16-length``、``utf8-bytes``、``to-well-formed``、``bytes-length``、``bytes-to-base64``、
  ``bytes-to-hex``、``text-decode-utf8``、``text-decode-utf8-fatal``、``number-is-finite``、
  ``number-is-integer``、``number-is-safe-integer``、``typeof``、``object-keys``、``array-holes``
  （共 14 个基础探针名）以及 ``bigint-as-int-n-64``、``bigint-as-uint-n-64``，合计 16 个探针类全量驱动。
- ``string`` / ``json-stringify`` 属于通用 JS 值强制转换探针，这里只驱动属于 A02 JSON 值域（及
  ``string`` 的数组/对象连接语义、``json-stringify`` 的 bigint 抛错）的子集；``bytes-*``（Uint8Array）、
  ``date-*``（含主机时区的 Date.toString / Date#toJSON）、``err-*``（Error 原型/自有属性序列化）不硬凑。
"""
from __future__ import annotations

import base64
import collections
import math
from pathlib import Path
from typing import Any, Callable

import pytest

from conftest import DOUBLES_PATH, PYTHON_DIR, REFERENCE_PATH, run_reference
from dh_oracle import JsBigInt, UNDEFINED as ORACLE_UNDEFINED, load_records, records
from domain_harness.base import (
    UNDEFINED,
    Undefined,
    decode_utf8,
    is_finite,
    is_integer,
    is_safe_integer,
    to_well_formed,
    utf16_length,
    utf8_byte_length,
)
from domain_harness.base._json import js_object_keys
from domain_harness.base._numbers import bigint_as_int_n, bigint_as_uint_n, js_number_to_string
from domain_harness.base._sentinel import is_hole, is_undefined
from domain_harness.base._utf import json_quote, utf8_bytes

README_PATH = PYTHON_DIR / "src" / "domain_harness" / "base" / "README.md"
MIN_PER_PROBE_CLASS = 8


class _JsBigIntSerializationError(TypeError):
    """JS ``JSON.stringify(bigint)`` 抛出的 TypeError：name='TypeError'、无自有可枚举字段。"""

    __slots__ = ()
    name = "TypeError"


def js_typeof(x: Any) -> str:
    """JS ``typeof`` 对 oracle 线码还原值的映射。"""
    if is_undefined(x):
        return "undefined"
    if x is None:
        return "object"
    if isinstance(x, bool):
        return "boolean"
    if isinstance(x, JsBigInt):
        return "bigint"
    if isinstance(x, (int, float)):
        return "number"
    if isinstance(x, str):
        return "string"
    if callable(x):
        return "function"
    return "object"


def js_string(x: Any) -> str:
    """JS ``String(x)`` 对标量、bigint、数组与 JSON 对象的语义（非本域输入不在选取范围）。"""
    if is_undefined(x):
        return "undefined"
    if x is None:
        return "null"
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, JsBigInt):
        return str(int(x))
    if isinstance(x, (int, float)):
        return js_number_to_string(x)
    if isinstance(x, str):
        return x
    if isinstance(x, list):
        parts = []
        for item in x:
            if is_hole(item) or is_undefined(item) or item is None:
                parts.append("")
            else:
                parts.append(js_string(item))
        return ",".join(parts)
    if isinstance(x, dict):
        return "[object Object]"
    raise AssertionError(f"js_string adapter received out-of-domain value {type(x).__name__}")


def _json_stringify_value(x: Any, *, in_array: bool = False, at_root: bool = False) -> str | Undefined:
    if is_undefined(x) or is_hole(x):
        if in_array:
            return "null"
        if at_root:
            return ORACLE_UNDEFINED
        return ORACLE_UNDEFINED  # 调用方对 dict 字段会跳过 ORACLE_UNDEFINED 哨兵结果
    if x is None:
        return "null"
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, JsBigInt):
        raise _JsBigIntSerializationError("Do not know how to serialize a BigInt")
    if isinstance(x, (int, float)):
        return "null" if not math.isfinite(x) else js_number_to_string(x)
    if isinstance(x, str):
        return json_quote(x)
    if isinstance(x, list):
        parts = []
        for item in x:
            ser = _json_stringify_value(item, in_array=True)
            parts.append("null" if ser is ORACLE_UNDEFINED else ser)
        return "[" + ",".join(parts) + "]"
    if isinstance(x, dict):
        pieces = []
        for key in js_object_keys(k for k in x.keys() if isinstance(k, str)):
            ser = _json_stringify_value(x[key])
            if ser is ORACLE_UNDEFINED:
                continue
            pieces.append(json_quote(key) + ":" + ser)
        return "{" + ",".join(pieces) + "}"
    raise AssertionError(f"json-stringify adapter received out-of-domain value {type(x).__name__}")


def js_json_stringify(x: Any) -> Any:
    return _json_stringify_value(x, at_root=True)


# ---------------------------------------------------------------- probe 适配器（base 能力直接驱动）
PROBE_ADAPTERS: dict[str, Callable[[Any], Any]] = {
    "utf16-length": utf16_length,
    "utf8-bytes": utf8_bytes,
    "to-well-formed": to_well_formed,
    "bytes-length": lambda x: len(x),
    "bytes-to-base64": lambda x: base64.b64encode(x).decode("ascii"),
    "bytes-to-hex": lambda x: x.hex(),
    "text-decode-utf8": lambda x: decode_utf8(x, fatal=False),
    "text-decode-utf8-fatal": lambda x: decode_utf8(x, fatal=True),
    "number-is-finite": is_finite,
    "number-is-integer": is_integer,
    "number-is-safe-integer": is_safe_integer,
    "typeof": js_typeof,
    "string": js_string,
    "json-stringify": js_json_stringify,
    "object-keys": lambda x: js_object_keys(k for k in x.keys() if isinstance(k, str)),
    "array-holes": lambda x: [i for i, item in enumerate(x) if is_hole(item)],
    "bigint-as-int-n-64": lambda x: JsBigInt(bigint_as_int_n(64, x)),
    "bigint-as-uint-n-64": lambda x: JsBigInt(bigint_as_uint_n(64, x)),
}

#: 通用强制转换探针 ``string`` / ``json-stringify`` 中明确不属 base JSON 值域的输入值族前缀。
_COERCION_EXCLUDED_INPUT_PREFIXES = ("bytes-", "date-", "err-")


def _probe_name(record) -> str:
    assert record.input[0]["t"] == "str"
    full = record.input[0]["v"]
    assert full.startswith("js/")
    return full[3:]


def _is_selected_probe_record(record) -> bool:
    probe = _probe_name(record)
    if probe not in PROBE_ADAPTERS:
        return False
    value_label = record.case.rsplit("/", 1)[-1]
    if probe in ("string", "json-stringify"):
        return not value_label.startswith(_COERCION_EXCLUDED_INPUT_PREFIXES)
    return True


ALL_PROBE_RECORDS = [
    r for r in load_records(
        REFERENCE_PATH,
        whitelist=records.load_doubles_whitelist(DOUBLES_PATH),
    )
    if r.scenario == "value/js-probe"
]
SELECTED_PROBE_RECORDS = [r for r in ALL_PROBE_RECORDS if _is_selected_probe_record(r)]
SELECTED_COUNTS = collections.Counter(_probe_name(r) for r in SELECTED_PROBE_RECORDS)
THROW_COUNTS = collections.Counter(
    _probe_name(r) for r in SELECTED_PROBE_RECORDS if r.expected.kind == "throw"
)


@pytest.mark.parametrize("record", SELECTED_PROBE_RECORDS, ids=lambda r: r.case)
def test_js_probe_reference(record) -> None:
    probe = _probe_name(record)
    adapter = PROBE_ADAPTERS[probe]

    def run(_ctx, args):
        assert args[0] == f"js/{probe}"
        return adapter(args[1])

    run_reference(record, run)


def test_probe_selection_counts_and_boundaries() -> None:
    # 全部 978 条探针记录恰好划分为「已驱动」与「未选（已说明归属）」两集，无遗漏、无重复。
    assert len(ALL_PROBE_RECORDS) == 978
    selected_ids = {r.case for r in SELECTED_PROBE_RECORDS}
    assert len(selected_ids) == len(SELECTED_PROBE_RECORDS)
    assert len(selected_ids) < 978

    # 每个选入探针类至少 8 条（brief 要求）
    assert set(SELECTED_COUNTS) == set(PROBE_ADAPTERS)
    for probe, count in SELECTED_COUNTS.items():
        assert count >= MIN_PER_PROBE_CLASS, f"{probe} has only {count} selected records"

    # 含边界与抛错记录：text-decode-utf8-fatal 与 json-stringify 均有 throw 记录
    assert THROW_COUNTS["text-decode-utf8-fatal"] >= 4
    assert THROW_COUNTS["json-stringify"] == 8
    # 关键边界探针覆盖非 BMP、孤立代理项、-0、超安全整数等
    utf16_cases = {r.case.rsplit("/", 1)[-1] for r in SELECTED_PROBE_RECORDS if _probe_name(r) == "utf16-length"}
    assert {"str-non-bmp", "str-emoji-zwj", "str-lone-high-surrogate", "str-empty"} <= utf16_cases


def test_utf8_byte_length_matches_reference_utf8_bytes_probe() -> None:
    utf8_records = [r for r in ALL_PROBE_RECORDS if _probe_name(r) == "utf8-bytes"]
    assert len(utf8_records) >= MIN_PER_PROBE_CLASS
    for record in utf8_records:
        _, text_tv = record.input
        text = text_tv["v"]
        assert record.expected.kind == "return"
        assert record.expected.value["t"] == "bytes"
        expected_bytes = base64.b64decode(record.expected.value["v"])
        assert utf8_byte_length(text) == len(expected_bytes), record.case


def test_unselected_probes_listed_with_owner_in_readme() -> None:
    all_probes = {_probe_name(r) for r in ALL_PROBE_RECORDS}
    unselected_probes = sorted(all_probes - set(PROBE_ADAPTERS))
    assert unselected_probes, "expected non-base probes to be documented as unimplemented"
    readme = README_PATH.read_text(encoding="utf-8")
    assert "js-probe 未覆盖探针" in readme
    for probe in unselected_probes:
        assert f"`{probe}`" in readme, f"unselected probe {probe} missing from README coverage section"
    # 部分覆盖探针的被排除值域也须登记原因
    assert "`string` / `json-stringify` 部分覆盖" in readme
