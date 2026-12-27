"""自研 YAML 发射器：逐行复现 npm ``yaml@2.9.1`` ``stringify`` 在 core 1.2 选项下的输出字节。

选项来源（``standard-files.ts:115`` 与 ``yaml/dist``）：
``{ schema: 'core', version: '1.2', aliasDuplicateObjects: false, lineWidth: 0 }``，其余取 ``yaml`` 默认值：
``indentStep='  '``、``defaultStringType='PLAIN'``、``defaultKeyType=None``、``doubleQuotedAsJSON=false``、
``doubleQuotedMinMultiLineLength=40``、``singleQuote=null``、``flowCollectionPadding=' '``、``indentSeq=true``、
``blockQuote=true``、``nullStr='null'``、``trueStr='true'``、``falseStr='false'``。

``lineWidth: 0`` 使 ``foldFlowLines`` 与 ``lineLengthOverLimit`` 全部短路（输出 ``write_yaml`` 不折行、块字符串恒为 ``|``）。
本模块同时保留 ``fold_flow_lines``（``line_width=80`` 等参数）供 ``read_yaml`` 的集合键 ``stringifyKey`` 使用（与 npm ``key.toString(strCtx)`` 一致）。
不使用 ``PyYAML.dump``，避免其风格、引号与换行规则与 npm ``yaml`` 不同。
"""
from __future__ import annotations

import math
import re

from domain_harness.base._json import js_object_keys
from domain_harness.base._numbers import is_js_number, js_number_to_string
from domain_harness.base._utf import json_quote, utf16_units

NULL_RE = re.compile(r"\A(?:~|[Nn]ull|NULL)?\Z")
BOOL_RE = re.compile(r"\A(?:[Tt]rue|TRUE|[Ff]alse|FALSE)\Z")
INT_OCT_RE = re.compile(r"\A0o[0-7]+\Z")
INT_RE = re.compile(r"\A[-+]?[0-9]+\Z")
INT_HEX_RE = re.compile(r"\A0x[0-9a-fA-F]+\Z")
FLOAT_NAN_RE = re.compile(r"\A(?:[-+]?\.(?:inf|Inf|INF)|\.nan|\.NaN|\.NAN)\Z")
FLOAT_EXP_RE = re.compile(r"\A[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)[eE][-+]?[0-9]+\Z")
FLOAT_RE = re.compile(r"\A[-+]?(?:\.[0-9]+|[0-9]+\.[0-9]*)\Z")

# core schema 中非 str 且 default=true 的标量 test（``plainString`` 的 ``actualString`` 检查）
NON_STR_TEST_RES = (NULL_RE, BOOL_RE, INT_OCT_RE, INT_RE, INT_HEX_RE, FLOAT_NAN_RE, FLOAT_EXP_RE, FLOAT_RE)

PLAIN_BAD_RE = re.compile(
    r"(?:\A[\n\t ,\[\]{}#&*!|>'\"%@`]|\A[?-]\Z|\A[?-][ \t]|[\n:][ \t]|[ \t]\n|[\n\t ]#|[\n\t :]\Z)"
)
CONTROL_FORCE_DQ_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")
DOC_MARKER_RE = re.compile(r"(?:\A|[\n\r\u2028\u2029])(?:%|---|\.\.\.)")
SP_NEWLINE_RE = re.compile(r"[ \t]\n|\n[ \t]")
FLOW_PLAIN_BAD_RE = re.compile(r"[\[\]{},]")
BLOCK_END_NL_RE = re.compile(r"(^|(?<!\n))\n+(?!\n|\Z)")
NEWLINE_RUN_RE = re.compile(r"\n+")


def contains_document_marker(value: str) -> bool:
    r"""``/^(%|---|\.\.\.)/m.test(str)``（JS ``m`` 模式下 ``^`` 还在 ``\r``/``\u2028``/``\u2029`` 后匹配）。"""
    return DOC_MARKER_RE.search(value) is not None


def _u16_chars(s: str) -> list[str]:
    """展开为 JS 的 UTF-16 码元字符数组，使 ``json.length`` / ``json[i]`` 与 V8 完全一致。"""
    return [chr(u) for u in utf16_units(s)]


def _from_u16_chars(chars: list[str]) -> str:
    raw = bytearray()
    for c in chars:
        u = ord(c)
        raw.append(u & 0xFF)
        raw.append(u >> 8)
    return bytes(raw).decode("utf-16-le", "surrogatepass")


def _slice_u16(units: list[str], a: int, b: int) -> str:
    return _from_u16_chars(units[a:b])


def _consume_more_indented_lines(t: list[str], i: int, indent: int) -> int:
    n = len(t)

    def at(idx: int) -> str:
        return t[idx] if 0 <= idx < n else ""

    end = i
    start = i + 1
    ch = at(start)
    while ch in (" ", "\t"):
        if i < start + indent:
            i += 1
            ch = at(i)
        else:
            i += 1
            ch = at(i)
            while ch and ch != "\n":
                i += 1
                ch = at(i)
            end = i
            start = i + 1
            ch = at(start)
    return end


def fold_flow_lines(
    text: str,
    indent: str,
    mode: str = "flow",
    *,
    indent_at_start: int | None = None,
    line_width: int = 80,
    min_content_width: int = 20,
    on_overflow=None,
) -> str:
    """``yaml/dist/stringify/foldFlowLines.js`` 的精确移植。"""
    if not line_width or line_width < 0:
        return text
    if line_width < min_content_width:
        min_content_width = 0
    end_step = max(1 + min_content_width, 1 + line_width - len(indent))
    t = _u16_chars(text)
    t_len = len(t)
    if t_len <= end_step:
        return text
    folds: list[int] = []
    escaped_folds: set[int] = set()
    end = line_width - len(indent)
    if indent_at_start is not None:
        if indent_at_start > line_width - max(2, min_content_width):
            folds.append(0)
        else:
            end = line_width - indent_at_start
    split: int | None = None
    prev = ""
    overflow = False
    i = -1
    esc_start = -1
    esc_end = -1

    def at(idx: int) -> str:
        return t[idx] if 0 <= idx < t_len else ""

    if mode == "block":
        i = _consume_more_indented_lines(t, i, len(indent))
        if i != -1:
            end = i + end_step

    while True:
        i += 1
        ch = at(i)
        if not ch:
            break
        if mode == "quoted" and ch == "\\":
            esc_start = i
            nxt = at(i + 1)
            if nxt == "x":
                i += 3
            elif nxt == "u":
                i += 5
            elif nxt == "U":
                i += 9
            else:
                i += 1
            esc_end = i
        if ch == "\n":
            if mode == "block":
                i = _consume_more_indented_lines(t, i, len(indent))
            end = i + len(indent) + end_step
            split = None
        else:
            if ch == " " and prev and prev not in (" ", "\n", "\t"):
                nxt = at(i + 1)
                if nxt and nxt not in (" ", "\n", "\t"):
                    split = i
            if i >= end:
                if split is not None:
                    folds.append(split)
                    end = split + end_step
                    split = None
                elif mode == "quoted":
                    while prev in (" ", "\t"):
                        prev = ch
                        i += 1
                        ch = at(i)
                        overflow = True
                    j = (i - 2) if i > esc_end + 1 else (esc_start - 1)
                    if j in escaped_folds:
                        return text
                    folds.append(j)
                    escaped_folds.add(j)
                    end = j + end_step
                    split = None
                else:
                    overflow = True
        prev = ch

    if overflow and on_overflow is not None:
        on_overflow()
    if not folds:
        return text

    out = _slice_u16(t, 0, folds[0])
    for idx, fold in enumerate(folds):
        seg_end = folds[idx + 1] if idx + 1 < len(folds) else t_len
        if fold == 0:
            out += "\n" + indent + _slice_u16(t, 0, seg_end)
        else:
            if mode == "quoted" and fold in escaped_folds:
                out += at(fold) + "\\"
            out += "\n" + indent + _slice_u16(t, fold + 1, seg_end)
    return out


_DOUBLE_U_MAP = {
    "0000": "\\0",
    "0007": "\\a",
    "000b": "\\v",
    "001b": "\\e",
    "0085": "\\N",
    "00a0": "\\_",
    "2028": "\\L",
    "2029": "\\P",
}


def double_quoted_string(
    value: str,
    implicit_key: bool,
    indent_ctx: str,
    *,
    indent_at_start: int | None = None,
    line_width: int = 0,
) -> str:
    """``stringifyString.js`` 的 ``doubleQuotedString``（基于 well-formed ``JSON.stringify`` 字符串）。"""
    json_str = json_quote(value)
    min_ml = 40
    indent = indent_ctx or ("  " if contains_document_marker(value) else "")
    j = _u16_chars(json_str)
    n = len(j)
    out: list[str] = []
    start = 0
    i = 0

    while i < n:
        ch = j[i]
        if ch == " " and i + 2 < n and j[i + 1] == "\\" and j[i + 2] == "n":
            out.append(_slice_u16(j, start, i))
            out.append("\\ ")
            i += 1
            start = i
            ch = "\\"
        if ch == "\\":
            nxt = j[i + 1] if i + 1 < n else ""
            if nxt == "u":
                code = "".join(j[i + 2:i + 6])
                out.append(_slice_u16(j, start, i))
                mapped = _DOUBLE_U_MAP.get(code)
                if mapped is not None:
                    out.append(mapped)
                elif code[:2] == "00":
                    out.append("\\x" + code[2:])
                else:
                    out.append("".join(j[i:i + 6]))
                i += 6
                start = i
                continue
            if nxt == "n":
                after_n = j[i + 2] if i + 2 < n else ""
                if implicit_key or after_n == '"' or n < min_ml:
                    i += 2
                    continue
                out.append(_slice_u16(j, start, i))
                out.append("\n\n")
                cur = i
                while True:
                    c2 = j[cur + 2] if cur + 2 < n else ""
                    c3 = j[cur + 3] if cur + 3 < n else ""
                    c4 = j[cur + 4] if cur + 4 < n else ""
                    if c2 == "\\" and c3 == "n" and c4 != '"':
                        out.append("\n")
                        cur += 2
                    else:
                        break
                out.append(indent)
                if (j[cur + 2] if cur + 2 < n else "") == " ":
                    out.append("\\")
                start = cur + 2
                i = cur + 2
                continue
            i += 2
            continue
        i += 1

    if start:
        out.append(_slice_u16(j, start, n))
        res = "".join(out)
    else:
        res = json_str
    return fold_flow_lines(res, indent, "quoted", indent_at_start=indent_at_start, line_width=line_width)


def single_quoted_string(
    value: str,
    implicit_key: bool,
    indent_ctx: str,
    *,
    indent_at_start: int | None = None,
    line_width: int = 0,
) -> str:
    if (implicit_key and "\n" in value) or SP_NEWLINE_RE.search(value):
        return double_quoted_string(
            value, implicit_key, indent_ctx, indent_at_start=indent_at_start, line_width=line_width
        )
    indent = indent_ctx or ("  " if contains_document_marker(value) else "")
    body = NEWLINE_RUN_RE.sub(lambda m: m.group(0) + "\n" + indent, value.replace("'", "''"))
    res = "'" + body + "'"
    return fold_flow_lines(res, indent, "flow", indent_at_start=indent_at_start, line_width=line_width)


def quoted_string(
    value: str,
    implicit_key: bool,
    indent_ctx: str,
    *,
    indent_at_start: int | None = None,
    line_width: int = 0,
) -> str:
    """``quotedString``：``singleQuote`` 选项为 ``null``（假值），按单/双引号字符有无规则选择。"""
    has_double = '"' in value
    has_single = "'" in value
    if has_double and not has_single:
        return single_quoted_string(
            value, implicit_key, indent_ctx, indent_at_start=indent_at_start, line_width=line_width
        )
    if has_single and not has_double:
        return double_quoted_string(
            value, implicit_key, indent_ctx, indent_at_start=indent_at_start, line_width=line_width
        )
    return double_quoted_string(
        value, implicit_key, indent_ctx, indent_at_start=indent_at_start, line_width=line_width
    )


def block_string(value: str, indent_ctx: str, force_block_indent: bool) -> str:
    """``blockString``（``lineWidth: 0`` 时恒为 literal ``|``，无注释）。"""
    if re.search(r"\n[\t ]+\Z", value):
        return quoted_string(value, False, indent_ctx)
    indent = indent_ctx or ("  " if (force_block_indent or contains_document_marker(value)) else "")
    end_start = len(value)
    while end_start > 0 and value[end_start - 1] in "\n\t ":
        end_start -= 1
    end = value[end_start:]
    end_nl_pos = end.find("\n")
    if end_nl_pos == -1:
        chomp = "-"
    elif value == end or end_nl_pos != len(end) - 1:
        chomp = "+"
    else:
        chomp = ""

    if end:
        value = value[:end_start]
        if end.endswith("\n"):
            end = end[:-1]
        end = BLOCK_END_NL_RE.sub(lambda m: m.group(0) + indent, end)

    start_with_space = False
    start_end = 0
    start_nl_pos = -1
    while start_end < len(value):
        ch = value[start_end]
        if ch == " ":
            start_with_space = True
        elif ch == "\n":
            start_nl_pos = start_end
        else:
            break
        start_end += 1
    idx = start_nl_pos + 1 if start_nl_pos < start_end else start_end
    start = value[:idx] if idx > 0 else ""
    if start:
        value = value[len(start):]
        start = NEWLINE_RUN_RE.sub(lambda m: m.group(0) + indent, start)

    indent_size = "2" if indent else "1"
    header = (indent_size if start_with_space else "") + chomp
    value = NEWLINE_RUN_RE.sub(lambda m: m.group(0) + indent, value)
    return f"|{header}\n{indent}{start}{value}{end}"


def plain_string(
    value: str,
    implicit_key: bool,
    in_flow: bool,
    indent: str,
    force_block_indent: bool = False,
    *,
    typ: str | None = None,
    indent_at_start: int | None = None,
    line_width: int = 0,
) -> str:
    if (implicit_key and "\n" in value) or (in_flow and FLOW_PLAIN_BAD_RE.search(value)):
        return quoted_string(value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width)
    if PLAIN_BAD_RE.search(value):
        if implicit_key or in_flow or "\n" not in value:
            return quoted_string(value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width)
        return block_string(value, indent, force_block_indent)
    if not implicit_key and not in_flow and typ != "PLAIN" and "\n" in value:
        return block_string(value, indent, force_block_indent)
    if contains_document_marker(value):
        if indent == "":
            return block_string(value, indent, True)
        if implicit_key and indent == "  ":
            return quoted_string(value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width)
    s = NEWLINE_RUN_RE.sub(lambda m: m.group(0) + "\n" + indent, value)
    for rx in NON_STR_TEST_RES:
        if rx.search(s):
            return quoted_string(value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width)
    return fold_flow_lines(s, indent, "flow", indent_at_start=indent_at_start, line_width=line_width)


def stringify_string(
    value: str,
    implicit_key: bool,
    in_flow: bool,
    indent: str,
    force_block_indent: bool = False,
    *,
    typ: str | None = None,
    indent_at_start: int | None = None,
    line_width: int = 0,
) -> str:
    """``stringifyString``：默认字符串类型 ``PLAIN``，控制字符与孤立代理项强制双引号。"""
    t = typ
    if t != "QUOTE_DOUBLE":
        if CONTROL_FORCE_DQ_RE.search(value) or any(0xD800 <= ord(c) <= 0xDFFF for c in value):
            t = "QUOTE_DOUBLE"
    if t == "QUOTE_DOUBLE":
        return double_quoted_string(
            value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width
        )
    if t == "QUOTE_SINGLE":
        return single_quoted_string(
            value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width
        )
    if t in ("BLOCK_FOLDED", "BLOCK_LITERAL"):
        if implicit_key or in_flow:
            return quoted_string(
                value, implicit_key, indent, indent_at_start=indent_at_start, line_width=line_width
            )
        return block_string(value, indent, force_block_indent)
    if t in (None, "PLAIN"):
        return plain_string(
            value, implicit_key, in_flow, indent, force_block_indent,
            typ="PLAIN" if t == "PLAIN" else None,
            indent_at_start=indent_at_start, line_width=line_width,
        )
    return plain_string(
        value, implicit_key, in_flow, indent, force_block_indent,
        indent_at_start=indent_at_start, line_width=line_width,
    )


def stringify_number(v) -> str:
    """``stringifyNumber``（core schema 对 number 统一取 ``stringifyNumber``；``-0`` 输出 ``-0``）。"""
    if isinstance(v, float) and v == 0.0 and math.copysign(1.0, v) < 0:
        return "-0"
    return js_number_to_string(v)


def is_collection(v) -> bool:
    return issubclass(type(v), (list, dict))


def stringify_node(v, indent: str = "", implicit_key: bool = False, force_block_indent: bool = False) -> str:
    """块风格集合（空集合输出 ``[]``/``{}``）与标量的递归序列化（无注释/锚点/别名，输入为 ``snapshot`` 新副本）。"""
    if v is None:
        return "null"
    if type(v) is bool:
        return "true" if v else "false"
    if is_js_number(v):
        return stringify_number(v)
    if issubclass(type(v), str):
        return stringify_string(v, implicit_key, False, indent, force_block_indent)
    if issubclass(type(v), list):
        if len(v) == 0:
            return "[]"
        item_indent = (indent or "") + "  "
        lines = ["- " + stringify_node(item, item_indent, False) for item in v]
        return ("\n" + indent).join(lines)
    if len(v) == 0:
        return "{}"
    item_indent = indent or ""
    lines = []
    for k in js_object_keys(list(v.keys())):
        pair_ctx_indent = item_indent + "  "
        key_str = stringify_string(k, True, False, pair_ctx_indent)
        # ``stringifyPair``: 非流上下文的隐式键 stringified 长度（UTF-16）> 1024 时改显式键
        explicit_key = len(key_str.encode("utf-16-le", "surrogatepass")) // 2 > 1024
        if explicit_key:
            s = f"? {key_str}\n{item_indent}:"
        else:
            s = f"{key_str}:"
        val = v[k]
        value_str = stringify_node(val, pair_ctx_indent, False)
        ws = " "
        if not explicit_key and is_collection(val):
            flow = len(val) == 0
            if "\n" in value_str or not flow:
                ws = "\n" + pair_ctx_indent
        elif value_str == "" or value_str.startswith("\n"):
            ws = ""
        lines.append(s + ws + value_str)
    return ("\n" + indent).join(lines)


def stringify_yaml(safe) -> str:
    """``stringifyDocument`` 无指令/注释时返回 ``body + "\\n"``（库自带结尾换行属于输出字节）。"""
    return stringify_node(safe, "", False, False) + "\n"
