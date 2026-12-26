"""``standard-files.ts`` 的 JSON 读取/写出（原生 ``JSON.parse`` 与 ``JSON.stringify(safe, null, 2) + "\\n"`` 口径）。"""
from __future__ import annotations

import json
import re

from domain_harness.base._json import js_object_keys
from domain_harness.base._numbers import is_js_number, js_number_to_string
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._sentinel import is_undefined
from domain_harness.base._utf import json_quote, utf8_byte_length

from ._snapshot import LIMIT, LimitExceeded, snapshot

_NUM_RE = re.compile(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?")
_WS = frozenset(" \t\r\n")


def ok_outcome(value):
    return {"kind": "SUCCEEDED", "value": value}


def invalid_outcome(oversized: bool):
    return {
        "kind": "FAILED",
        "failure": {
            "code": "DH_STD_FILE_SIZE" if oversized else "DH_STD_FILE_INVALID",
            "message": "File size or complexity limit reached" if oversized else "Invalid or unsafe file value",
        },
    }


def unknown_outcome():
    return {
        "kind": "UNKNOWN",
        "unknownReason": {"code": "DH_STD_FILE_INPUT", "message": "Invalid file input"},
    }


def _reject_constant(token: str):
    # JS JSON.parse 不接受 NaN / Infinity / -Infinity 字面量（Python json 默认会接受，必须显式拒绝）
    raise ValueError(f"invalid JSON constant: {token}")


def _json_string_token(text: str, start: int) -> tuple[str, int]:
    n = len(text)
    pos = start + 1
    while pos < n:
        ch = text[pos]
        if ch == "\\":
            pos += 2
            continue
        if ch == '"':
            end = pos + 1
            return json.loads(text[start:end], strict=True), end
        pos += 1
    raise ValueError("unterminated JSON string")


def _iterative_json_loads(text: str):
    """非递归严格 JSON 解析器（仅在原生 C ``json.loads`` 因极深嵌套触发 ``RecursionError`` 时使用）。

    文法与 ECMA-404 / ``JSON.parse`` 一致：仅 `` \\t\\r\\n`` 为空白、拒绝前导零与 NaN/Infinity 常量、
    拒绝尾逗号与额外尾随内容；数字统一经 binary64 ``float`` 转换（与 V8 一致，``-0`` 保留负零）。
    """
    n = len(text)
    pos = 0
    root_holder: list = []
    stack: list[list] = []

    def skip_ws() -> None:
        nonlocal pos
        while pos < n and text[pos] in _WS:
            pos += 1

    def deliver(val) -> None:
        if not stack:
            root_holder.append(val)
            return
        frame = stack[-1]
        if frame[0] == "obj":
            frame[1][frame[3]] = val
            frame[3] = None
            frame[2] = "comma_or_end"
        else:
            frame[1].append(val)
            frame[2] = "comma_or_end"

    # 字符串字面量单独用 json.loads 解码（不递归嵌套容器），并同步推进游标 pos
    def parse_and_advance_string() -> str:
        nonlocal pos
        val, end = _json_string_token(text, pos)
        pos = end
        return val

    while True:
        if stack and stack[-1][2] in ("value", "value_or_end"):
            skip_ws()
            frame = stack[-1]
            if frame[2] == "value_or_end" and pos < n and text[pos] == "]":
                pos += 1
                cont = frame[1]
                stack.pop()
                deliver(cont)
                continue
            if pos >= n:
                raise ValueError("unexpected end of JSON input")
            ch = text[pos]
            if ch == "{":
                pos += 1
                stack.append(["obj", {}, "key_or_end", None])
                continue
            if ch == "[":
                pos += 1
                stack.append(["arr", [], "value_or_end", None])
                continue
            if ch == '"':
                deliver(parse_and_advance_string())
                continue
            m = _NUM_RE.match(text, pos)
            if m is not None:
                pos = m.end()
                deliver(float(m.group(0)))
            elif text.startswith("true", pos):
                pos += 4
                deliver(True)
            elif text.startswith("false", pos):
                pos += 5
                deliver(False)
            elif text.startswith("null", pos):
                pos += 4
                deliver(None)
            else:
                raise ValueError("invalid JSON value")
            continue

        if not stack:
            skip_ws()
            if root_holder:
                if pos != n:
                    raise ValueError("trailing data after JSON value")
                return root_holder[0]
            if pos >= n:
                raise ValueError("empty JSON input")
            ch = text[pos]
            if ch == "{":
                pos += 1
                stack.append(["obj", {}, "key_or_end", None])
                continue
            if ch == "[":
                pos += 1
                stack.append(["arr", [], "value_or_end", None])
                continue
            if ch == '"':
                deliver(parse_and_advance_string())
                continue
            m = _NUM_RE.match(text, pos)
            if m is not None:
                pos = m.end()
                deliver(float(m.group(0)))
                continue
            if text.startswith("true", pos):
                pos += 4
                deliver(True)
                continue
            if text.startswith("false", pos):
                pos += 5
                deliver(False)
                continue
            if text.startswith("null", pos):
                pos += 4
                deliver(None)
                continue
            raise ValueError("invalid root JSON value")

        frame = stack[-1]
        state = frame[2]
        skip_ws()
        if pos >= n:
            raise ValueError("unexpected end inside JSON container")
        ch = text[pos]
        if frame[0] == "obj":
            if state in ("key_or_end", "key"):
                if state == "key_or_end" and ch == "}":
                    pos += 1
                    cont = frame[1]
                    stack.pop()
                    deliver(cont)
                    continue
                if ch != '"':
                    raise ValueError("expected JSON object string key")
                frame[3] = parse_and_advance_string()
                frame[2] = "colon"
            elif state == "colon":
                if ch != ":":
                    raise ValueError("expected colon")
                pos += 1
                frame[2] = "value"
            elif state == "comma_or_end":
                if ch == ",":
                    pos += 1
                    frame[2] = "key"
                elif ch == "}":
                    pos += 1
                    cont = frame[1]
                    stack.pop()
                    deliver(cont)
                else:
                    raise ValueError("expected ',' or '}'")
            else:  # pragma: no cover - state machine exhaustive
                raise ValueError(f"bad object state {state}")
        else:
            if ch == ",":
                pos += 1
                frame[2] = "value"
            elif ch == "]":
                pos += 1
                cont = frame[1]
                stack.pop()
                deliver(cont)
            else:
                raise ValueError("expected ',' or ']'")


def parse_json_text(source: str):
    try:
        # parse_int=float / parse_float=float：JS number 为 binary64（避免 Python 任意精度 int 与 int 位数上限差异）；
        # 默认 strict=True 拒绝字符串内裸控制字符；重复键由 dict 后值覆盖前值且保持首次插入位置（与 JS JSON.parse 一致）。
        return json.loads(
            source,
            parse_int=float,
            parse_float=float,
            parse_constant=_reject_constant,
            strict=True,
        )
    except RecursionError:
        # C 扫描器在超深合法 JSON（如深度 20000）触发 RecursionError，而 V8 JSON.parse 可正常解析后由 snapshot 以深度超限判 SIZE；
        # 使用非递归解析器还原同一语义（若文法本身非法仍抛 ValueError -> INVALID）。
        return _iterative_json_loads(source)


def json_stringify_safe(value, level: int = 0) -> str:
    """对 ``snapshot`` 结果序列化为 ``JSON.stringify(safe, null, 2)`` 精确文本（不含末尾换行）。

    ``safe`` 深度 <= 64（``snapshot`` 已保证），此处递归深度有限，无栈溢出风险。
    """
    if value is None:
        return "null"
    if type(value) is bool:
        return "true" if value else "false"
    if is_js_number(value):
        return js_number_to_string(value)  # type: ignore[arg-type]
    if is_type_instance(value, str):
        return json_quote(value)  # type: ignore[arg-type]
    pad = "  " * level
    child_pad = "  " * (level + 1)
    if is_type_instance(value, list):
        if len(value) == 0:  # type: ignore[arg-type]
            return "[]"
        items = [child_pad + json_stringify_safe(item, level + 1) for item in value]  # type: ignore[union-attr]
        return "[\n" + ",\n".join(items) + "\n" + pad + "]"
    keys = list(value.keys())  # type: ignore[union-attr]
    if not keys:
        return "{}"
    items = [
        child_pad + json_quote(k) + ": " + json_stringify_safe(value[k], level + 1)  # type: ignore[index]
        for k in js_object_keys(keys)
    ]
    return "{\n" + ",\n".join(items) + "\n" + pad + "}"


def parse_json_source(source: object):
    """``standard-files.ts:89-107`` ``parse(source, 'json')``。"""
    if not is_type_instance(source, str):
        return unknown_outcome()
    if utf8_byte_length(source) > LIMIT:  # type: ignore[arg-type]
        return invalid_outcome(True)
    try:
        data = parse_json_text(source)  # type: ignore[arg-type]
        return ok_outcome(snapshot(data))
    except LimitExceeded:
        return invalid_outcome(True)
    except Exception:
        return invalid_outcome(False)


def serialize_json(value: object):
    """``standard-files.ts:109-121`` ``serialize(value, 'json')``。"""
    if is_undefined(value):
        return unknown_outcome()
    try:
        safe = snapshot(value)
        text = json_stringify_safe(safe) + "\n"
        if utf8_byte_length(text) > LIMIT:
            return invalid_outcome(True)
        return ok_outcome(text)
    except LimitExceeded:
        return invalid_outcome(True)
    except Exception:
        return invalid_outcome(False)
