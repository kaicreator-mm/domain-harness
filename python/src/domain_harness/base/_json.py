"""逐行移植 TS ``model-json.ts`` 的 ``parseJson`` 与 ``snapshotJson``（Python 原生值）。"""
from __future__ import annotations

import json
import math
import re
from collections.abc import Iterable

from ._checks import str_value
from ._errors import JsonSyntaxError, invalid
from ._numbers import JsonValue, is_finite, is_js_number, js_number_to_string
from ._pytypes import is_type_instance
from ._sentinel import is_hole
from ._utf import json_quote, utf16_length, utf8_byte_length

#: TS ``model-json.ts:16`` unsafe 键集合。
_UNSAFE_KEYS = frozenset({"__proto__", "constructor", "prototype"})
_NUMBER_TOKEN_RE = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_SIMPLE_ESCAPES = frozenset('"\\/bfnrt')
_WHITESPACE = frozenset(" \t\r\n")
_NUM_CHARS = frozenset("0123456789eE+.-")


def unsafe_key(key: str) -> bool:
    """TS ``model-json.ts:16`` ``unsafe``。"""
    return key in _UNSAFE_KEYS


def array_index_value(key: str) -> int | None:
    """JS 数组索引属性名判定（``ToUint32`` 往返且不等于 ``2**32 - 1``）。"""
    if not key or not key.isascii() or not key.isdigit():
        return None
    if len(key) > 1 and key[0] == "0":
        return None
    if len(key) > 10:
        return None
    val = int(key)
    if 0 <= val <= 0xFFFFFFFE and str(val) == key:
        return val
    return None


def js_object_keys(keys: Iterable[str]) -> list[str]:
    """JS ``Object.keys`` 的键序：规范数组索引键按数值升序在前，其余字符串键按插入序在后。"""
    indexed: list[tuple[int, str]] = []
    rest: list[str] = []
    for key in keys:
        idx = array_index_value(key)
        if idx is None:
            rest.append(key)
        else:
            indexed.append((idx, key))
    indexed.sort(key=lambda pair: pair[0])
    return [k for _, k in indexed] + rest


def _parse_string_literal(slice_text: str) -> str:
    """模拟 TS ``JSON.parse(text.slice(start, i))``（``model-json.ts:28``）对字符串字面量的解析。

    扫描器已保证切片首尾是配对的未转义引号；这里校验字符串内部文法，抛出与 V8 相同的
    ``SyntaxError`` 消息（位置按 UTF-16 码元计），再交给 ``json.loads`` 还原字符串值。
    """
    i = 1
    end = len(slice_text) - 1
    u16 = 1  # 当前字符 ``slice_text[i]`` 在切片中的 UTF-16 码元下标（跳过 index 0 的起始引号）
    while i < end:
        ch = slice_text[i]
        width = 2 if ord(ch) > 0xFFFF else 1
        if ord(ch) < 0x20:
            raise JsonSyntaxError(
                "Bad control character in string literal in JSON at position "
                f"{u16} (line 1 column {u16 + 1})"
            )
        if ch == "\\":
            next_i = i + 1
            next_u16 = u16 + 1
            if next_i >= end:
                raise JsonSyntaxError(
                    f"Bad escaped character in JSON at position {next_u16} (line 1 column {next_u16 + 1})"
                )
            nch = slice_text[next_i]
            if nch == "u":
                j = next_i + 1
                pos_u16 = next_u16 + 1
                for _ in range(4):
                    if j >= len(slice_text) or slice_text[j] not in _HEX_DIGITS:
                        raise JsonSyntaxError(
                            f"Bad Unicode escape in JSON at position {pos_u16} (line 1 column {pos_u16 + 1})"
                        )
                    j += 1
                    pos_u16 += 1
                i = j
                u16 += 6  # '\\' + 'u' + 4 个十六进制字符均为 ASCII
                continue
            if nch not in _SIMPLE_ESCAPES:
                raise JsonSyntaxError(
                    f"Bad escaped character in JSON at position {next_u16} (line 1 column {next_u16 + 1})"
                )
            u16 += 1 + (2 if ord(nch) > 0xFFFF else 1)
            i += 2
            continue
        u16 += width
        i += 1
    return json.loads(slice_text)


def parse_json(text: str, max: int) -> JsonValue:
    """移植 ``model-json.ts:18`` ``parseJson``（字节上限、8192 项、深度 32、重复/unsafe 键、数字文法）。"""
    if not is_type_instance(text, str):
        raise TypeError("parse_json text must be str")
    if utf8_byte_length(text) > max:
        invalid("MODEL_BYTE_LIMIT")

    n = len(text)
    i = 0
    items = 0

    def ws() -> None:
        nonlocal i
        while i < n and text[i] in _WHITESPACE:
            i += 1

    def ch_at(idx: int) -> str:
        return text[idx] if idx < n else ""

    def read_string() -> str:
        nonlocal i
        start = i
        i += 1
        while i < n:
            ch = text[i]
            if ch == "\\":
                i += 2
                continue
            if ch == '"':
                i += 1
                value = _parse_string_literal(text[start:i])
                return str_value(value, max)
            i += 1
        invalid()

    def read(depth: int) -> JsonValue:
        nonlocal i, items
        items += 1
        if items > 8192 or depth > 32:
            invalid("MODEL_STRUCTURE_LIMIT")
        ws()
        ch = ch_at(i)
        if ch == '"':
            return read_string()
        if ch == "{":
            i += 1
            ws()
            out: dict[str, JsonValue] = {}
            if ch_at(i) == "}":
                i += 1
                return {k: out[k] for k in js_object_keys(out.keys())}
            while True:
                ws()
                if ch_at(i) != '"':
                    invalid()
                key = read_string()
                if unsafe_key(key) or key in out:
                    invalid()
                ws()
                colon = ch_at(i)
                i += 1
                if colon != ":":
                    invalid()
                out[key] = read(depth + 1)
                ws()
                end = ch_at(i)
                i += 1
                if end == "}":
                    return {k: out[k] for k in js_object_keys(out.keys())}
                if end != ",":
                    invalid()
        if ch == "[":
            i += 1
            ws()
            arr: list[JsonValue] = []
            if ch_at(i) == "]":
                i += 1
                return arr
            while True:
                arr.append(read(depth + 1))
                ws()
                end = ch_at(i)
                i += 1
                if end == "]":
                    return arr
                if end != ",":
                    invalid()
        for literal, value in (("true", True), ("false", False), ("null", None)):
            if text.startswith(literal, i):
                i += len(literal)
                return value
        start_num = i
        while i < n and text[i] in _NUM_CHARS:
            i += 1
        if i == start_num:
            invalid()
        token = text[start_num:i]
        if _NUMBER_TOKEN_RE.fullmatch(token) is None:
            invalid()
        num = float(token)
        return num if math.isfinite(num) else invalid()

    result = read(0)
    ws()
    if i != n:
        invalid()
    return result


def snapshot_json(value: object, max: int) -> JsonValue:
    """移植 ``model-json.ts:70`` ``snapshotJson``：安全捕获普通 JSON 数据为全新副本。

    拒绝非有限数、bigint（``JsBigInt``）、``undefined``/空洞、非 JSON 类型（Map/Set/Date/类实例等）、
    Proxy 等价物（不触碰其属性读取/迭代钩子）、getter 对象、循环引用与 unsafe 键，并复刻字节记账口径。
    返回的 dict/list 每次都是新分配对象，与输入及上一次返回值互不别名（TS 返回冻结对象，见 README 差异说明）。
    """
    items = 0
    bytes_used = 0
    seen: set[int] = set()

    def debit(count: int) -> None:
        nonlocal bytes_used
        bytes_used += count
        if bytes_used > max:
            invalid("MODEL_BYTE_LIMIT")

    def copy(x: object, depth: int) -> JsonValue:
        nonlocal items
        items += 1
        if items > 8192 or depth > 32:
            invalid("MODEL_STRUCTURE_LIMIT")
        if x is None or is_type_instance(x, bool):
            # JSON.stringify(null)='null'(4)、'true'(4)、'false'(5)
            debit(5 if x is True else 4)
            return x
        if is_js_number(x):
            if not is_finite(x):
                invalid()
            debit(len(js_number_to_string(x).encode("ascii")))  # type: ignore[arg-type]
            return x  # type: ignore[return-value]
        if is_type_instance(x, str):
            if utf16_length(x) > max:
                invalid()
            debit(len(json_quote(x).encode("utf-8")))
            return x  # type: ignore[return-value]
        # Python 中普通 JSON 对象/数组对应 dict/list；其余对象（含 ProxyObject、getter 类实例、
        # Map、Set、Date、boxed、function、promise、undefined 哨兵、bytes）一律拒绝，且不读取其属性。
        if not is_type_instance(x, (list, dict)):
            invalid()
        oid = id(x)
        if oid in seen:
            invalid()
        seen.add(oid)
        try:
            if is_type_instance(x, list):
                length = list.__len__(x)  # type: ignore[arg-type]
                if length > 8192 - items:
                    invalid()
                debit(2 + length)
                arr: list[JsonValue] = []
                for idx in range(length):
                    item = list.__getitem__(x, idx)  # type: ignore[arg-type]
                    if is_hole(item):
                        invalid()
                    arr.append(copy(item, depth + 1))
                return arr
            # dict（含 FrozenDict 等普通映射副本）对应原型为 Object.prototype/null 的普通对象。
            out_obj: dict[str, JsonValue] = {}
            debit(2)
            keys = [k for k in dict.keys(x) if is_type_instance(k, str)]  # type: ignore[arg-type]
            for key in js_object_keys(keys):
                if unsafe_key(key) or utf16_length(key) > max:
                    invalid()
                raw_val = dict.__getitem__(x, key)
                debit(len(json_quote(key).encode("utf-8")) + 2)
                out_obj[key] = copy(raw_val, depth + 1)
            return out_obj
        finally:
            seen.discard(oid)

    return copy(value, 0)
