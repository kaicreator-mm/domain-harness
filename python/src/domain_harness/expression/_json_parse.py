"""原生 ``JSON.parse`` 语法的迭代式 JSON 解析器（纯 Python，零递归、零 eval/exec）。

为什么不用标准库 ``json.loads``：
1. CPython 的 ``json.loads`` 对容器嵌套走递归，超过默认 ``sys.getrecursionlimit()``（约 1000 层）
   会抛 ``RecursionError``；而本模块输入上限为 32768 字节，JSON 文本可以合法嵌套到 16384 层
   （``'[' * 16384 + ']' * 16384``）。JS ``JSON.parse`` 原生支持这样的输入，且 TS
   ``validateInput`` 本身是显式栈迭代遍历（``standard-expression.ts:64-78``）。
2. 本解析器完全用显式容器栈迭代，不修改进程全局递归上限，也不依赖 C 栈深度。

与 ECMAScript ``JSON.parse`` 对齐的词法与值语义：
- 空白仅限 ``U+0020``、``U+0009``、``U+000A``、``U+000D``（不接受 NBSP/BOM/垂直制表符等）。
- 数字严格按 JSON 文法扫描后用 ``float(token)`` 转为 IEEE-754 binary64（与 JS ``JSON.parse``
  同为 round-to-nearest-even）：大整数令牌按 binary64 舍入，溢出得 ``±inf``，下溢得 ``±0``，
  ``-0`` 保留负号，全部由后续 ``validNumber``/``scalar`` 判定。不接受 ``NaN``/``Infinity``。
- 字符串拒绝未转义的 ``< 0x20`` 控制字符，只接受双引号、反斜杠、正斜杠与 b/f/n/r/t/u（后接 4 位十六进制）
  转义；合法高+低代理项合并为单个 Unicode 码点（等价于 JS UTF-16 字符串），孤立代理项保留。
- 对象重复键按 ``CreateDataProperty`` 规则后者覆盖前者、保留首次插入位置（键先规范化代理对再入库）；
  关闭对象时按键的 JS 迭代序排列（规范数组索引键 ``0..2^32-2`` 数值升序在前，其余键按插入序），
  与 ``Object.entries`` / ``Object.keys`` 完全一致。
"""
from __future__ import annotations

import re

from domain_harness.base._json import js_object_keys

_DIGITS = frozenset("0123456789")
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_WS = frozenset(" \t\n\r")
_LITERALS = {"true": True, "false": False, "null": None}
_SIMPLE_ESCAPES = {
    '"': '"',
    "\\": "\\",
    "/": "/",
    "b": "\b",
    "f": "\f",
    "n": "\n",
    "r": "\r",
    "t": "\t",
}
#: 字符串中下一个需要特殊处理的字符（结束引号、反斜杠或未转义控制字符）。
_STRING_SPECIAL_RE = re.compile(r'["\\\x00-\x1f]')


class JsonParseSyntaxError(ValueError):
    """内部语法错误标记：仅在 ``parse`` 内被捕获并转换为对应的 ``EXPRESSION_INVALID``/``EXPRESSION_INPUT``。"""

    __slots__ = ()


def _canonical_str(value: str) -> str:
    """把 UTF-16 代理对合并为单码点，同时原样保留孤立代理项（保持 UTF-16 码元序列不变）。"""
    return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "surrogatepass")


def parse_json_text(text: str) -> object:
    """按 ``JSON.parse`` 文法解析 ``text``；文法不合法时抛 ``JsonParseSyntaxError``。

    返回原生 ``dict`` / ``list`` / ``str`` / ``float`` / ``bool`` / ``None``。全程迭代，不递归。
    """
    n = len(text)
    i = 0
    result: object = None

    # 显式栈帧：[kind, container, state, key]
    # kind: "root" | "arr" | "obj"
    # root state: 0=待读根值, 1=待 EOF
    # arr state:  0='[' 后（可 ']' 或值）, 2=逗号后（仅值，禁尾逗号）, 1=值后（',' 或 ']'）
    # obj state:  0='{' 后（可 '}' 或键）, 2=逗号后（仅键，禁尾逗号）, 4=':' 后待值, 1=值后（',' 或 '}'）
    stack: list[list[object]] = [["root", None, 0, None]]

    def skip_ws() -> None:
        nonlocal i
        while i < n and text[i] in _WS:
            i += 1

    def read_string() -> str:
        nonlocal i
        # text[i] == '"'
        i += 1
        parts: list[str] = []
        chunk_start = i
        while True:
            m = _STRING_SPECIAL_RE.search(text, i)
            if m is None:
                raise JsonParseSyntaxError("unterminated string")
            pos = m.start()
            ch = text[pos]
            if ch == '"':
                parts.append(text[chunk_start:pos])
                i = pos + 1
                return _canonical_str("".join(parts))
            if ch != "\\":
                raise JsonParseSyntaxError("unescaped control character in string")
            parts.append(text[chunk_start:pos])
            esc_pos = pos + 1
            if esc_pos >= n:
                raise JsonParseSyntaxError("unterminated escape")
            esc = text[esc_pos]
            simple = _SIMPLE_ESCAPES.get(esc)
            if simple is not None:
                parts.append(simple)
                i = esc_pos + 1
            elif esc == "u":
                hex_end = esc_pos + 5
                if hex_end > n:
                    raise JsonParseSyntaxError("short unicode escape")
                hex_part = text[esc_pos + 1:hex_end]
                for h in hex_part:
                    if h not in _HEX_DIGITS:
                        raise JsonParseSyntaxError("bad unicode escape hex digit")
                parts.append(chr(int(hex_part, 16)))
                i = hex_end
            else:
                raise JsonParseSyntaxError("invalid escape character")
            chunk_start = i

    def read_number() -> float:
        nonlocal i
        start = i
        if text[i] == "-":
            i += 1
            if i >= n:
                raise JsonParseSyntaxError("minus without digits")
        if text[i] == "0":
            i += 1
            if i < n and text[i] in _DIGITS:
                raise JsonParseSyntaxError("leading zero followed by digit")
        elif text[i] in _DIGITS and text[i] != "0":
            while i < n and text[i] in _DIGITS:
                i += 1
        else:
            raise JsonParseSyntaxError("expected integer part")
        if i < n and text[i] == ".":
            i += 1
            if i >= n or text[i] not in _DIGITS:
                raise JsonParseSyntaxError("fraction requires digit")
            while i < n and text[i] in _DIGITS:
                i += 1
        if i < n and (text[i] == "e" or text[i] == "E"):
            i += 1
            if i < n and (text[i] == "+" or text[i] == "-"):
                i += 1
            if i >= n or text[i] not in _DIGITS:
                raise JsonParseSyntaxError("exponent requires digit")
            while i < n and text[i] in _DIGITS:
                i += 1
        return float(text[start:i])

    def finish_value(value: object) -> None:
        frame = stack[-1]
        kind = frame[0]
        if kind == "root":
            nonlocal result
            result = value
            frame[2] = 1
        elif kind == "arr":
            # frame[1] is a plain list allocated by this parser
            list.append(frame[1], value)  # type: ignore[arg-type]
            frame[2] = 1
        else:
            # frame[1] is a plain dict allocated by this parser; key already normalized str
            dict.__setitem__(frame[1], frame[3], value)  # type: ignore[arg-type]
            frame[3] = None
            frame[2] = 1

    def close_object(obj: dict[str, object]) -> dict[str, object]:
        # 重排为 JS Object.keys 顺序（数组索引键升序在前，其余按首次插入序）。
        ordered: dict[str, object] = {}
        for k in js_object_keys(obj.keys()):
            ordered[k] = dict.__getitem__(obj, k)
        return ordered

    def start_value() -> None:
        nonlocal i
        if i >= n:
            raise JsonParseSyntaxError("unexpected end of JSON input")
        ch = text[i]
        if ch == "{":
            i += 1
            stack.append(["obj", {}, 0, None])
            return
        if ch == "[":
            i += 1
            stack.append(["arr", [], 0, None])
            return
        if ch == '"':
            finish_value(read_string())
            return
        if ch == "t" or ch == "f" or ch == "n":
            for literal, val in _LITERALS.items():
                if text.startswith(literal, i):
                    i += len(literal)
                    finish_value(val)
                    return
            raise JsonParseSyntaxError("invalid literal")
        if ch == "-" or ch in _DIGITS:
            finish_value(read_number())
            return
        raise JsonParseSyntaxError("unexpected character at value start")

    def read_key() -> None:
        nonlocal i
        skip_ws()
        if i >= n or text[i] != '"':
            raise JsonParseSyntaxError("object key must be double-quoted string")
        key = read_string()
        skip_ws()
        if i >= n or text[i] != ":":
            raise JsonParseSyntaxError("missing colon after object key")
        i += 1
        frame = stack[-1]
        frame[3] = key
        frame[2] = 4

    while stack:
        frame = stack[-1]
        kind = frame[0]
        state = frame[2]
        skip_ws()

        if kind == "root":
            if state == 0:
                start_value()
            else:
                if i != n:
                    raise JsonParseSyntaxError("trailing characters after root JSON value")
                stack.pop()
            continue

        if kind == "arr":
            if state == 0 or state == 2:
                if state == 0 and i < n and text[i] == "]":
                    i += 1
                    stack.pop()
                    finish_value(frame[1])
                else:
                    start_value()
            else:  # state == 1: after value
                if i < n and text[i] == ",":
                    i += 1
                    frame[2] = 2
                elif i < n and text[i] == "]":
                    i += 1
                    stack.pop()
                    finish_value(frame[1])
                else:
                    raise JsonParseSyntaxError("expected ',' or ']' after array element")
            continue

        # kind == "obj"
        if state == 0 or state == 2:
            if state == 0 and i < n and text[i] == "}":
                i += 1
                stack.pop()
                finish_value(close_object(frame[1]))  # type: ignore[arg-type]
            else:
                read_key()
        elif state == 4:
            start_value()
        else:  # state == 1: after value
            if i < n and text[i] == ",":
                i += 1
                frame[2] = 2
            elif i < n and text[i] == "}":
                i += 1
                stack.pop()
                finish_value(close_object(frame[1]))  # type: ignore[arg-type]
            else:
                raise JsonParseSyntaxError("expected ',' or '}' after object member")

    return result
