"""PyYAML ``Scanner.scan_block_scalar`` 的替换实现：按 npm ``yaml@2.9.1`` 块标量词法跨度与 ``resolveBlockScalar`` 计算值。

依据（只读参考构建）：
- ``yaml/dist/parse/lexer.js`` ``parseBlockScalarHeader`` 与 ``parseBlockScalar``（``continueScalar`` 决定跨行范围）；
- ``yaml/dist/compose/resolve-block-scalar.js`` ``parseBlockScalarHeader`` / ``splitLines`` / ``resolveBlockScalar``。
PyYAML 自带实现强制根块标量 ``min_indent >= 1``、把 ``\\x85``/``\\u2028``/``\\u2029`` 视为换行、严格头尾空格规则不同，
与 npm ``yaml`` core 1.2 不一致，因此用本移植覆盖 Scanner 的 ``scan_block_scalar``。
"""
from __future__ import annotations

import re

from yaml.scanner import ScannerError
from yaml.tokens import ScalarToken

_WS_EMPTY = ("", " ", "\n", "\r", "\t")


def is_js_empty(c: str) -> bool:
    """npm lexer ``isEmpty``（``undefined``、``' '``、``'\\n'``、``'\\r'``、``'\\t'``；不含 NUL 字符本身）。"""
    return c in _WS_EMPTY


def continue_scalar(text: str, n_real: int, offset: int, indent_next: int) -> int:
    """npm lexer ``continueScalar`` 在完整输入（``atEnd=true``）下的行为。"""
    ch = text[offset] if offset < n_real else ""
    if indent_next > 0:
        indent = 0
        while ch == " ":
            indent += 1
            ch = text[offset + indent] if offset + indent < n_real else ""
        if ch == "\r":
            nxt = text[offset + indent + 1] if offset + indent + 1 < n_real else ""
            if nxt == "\n":
                return offset + indent + 1
        if ch == "\n" or indent >= indent_next or ch == "":
            return offset + indent
        return -1
    if ch in ("-", "."):
        dt = text[offset:offset + 3]
        nxt = text[offset + 3] if offset + 3 < n_real else ""
        if dt in ("---", "...") and is_js_empty(nxt):
            return -1
    return offset


def _split_lines(source: str) -> list[list[str]]:
    parts = re.split(r"\n( *)", source)
    first = parts[0]
    m = re.match(r"^( *)", first)
    if m and m.group(1):
        lines = [[m.group(1), first[len(m.group(1)):]]]
    else:
        lines = [["", first]]
    for i in range(1, len(parts), 2):
        lines.append([parts[i], parts[i + 1]])
    return lines


def scan_block_scalar(self, style: str) -> ScalarToken:
    text = self.buffer
    n_real = len(text) - 1  # Reader 在字符串末尾附加的一个 '\0' 哨兵
    pos = self.pointer
    start_mark = self.get_mark()
    at_root = (self.indent == -1 and self.flow_level == 0)
    scalar_indent = max(self.indent, 0)
    lexer_indent_next = (self.indent + 1) if self.indent >= 0 else 0

    # parseBlockScalarHeader: pushUntil(ch => isEmpty(ch) || ch === '#')
    h_end = pos + 1
    while h_end < n_real and not is_js_empty(text[h_end]) and text[h_end] != "#":
        h_end += 1
    header_src = text[pos:h_end]

    indent_h = 0
    chomp = ""
    err = False
    for i in range(1, len(header_src)):
        ch = header_src[i]
        if not chomp and ch in ("-", "+"):
            chomp = ch
        else:
            n = int(ch) if ch in "0123456789" else 0
            if not indent_h and n:
                indent_h = n
            else:
                err = True
    if err:
        raise ScannerError(
            "while scanning a block scalar", start_mark,
            f"Block scalar header includes extra characters: {header_src}", start_mark,
        )

    # Header props：仅允许空白与注释，注释在 strict 模式下必须与前面 token 有空白分隔
    c = h_end
    has_space = False
    while c < n_real and text[c] in " \t":
        has_space = True
        c += 1
    if c < n_real and text[c] == "#":
        if not has_space:
            raise ScannerError(
                None, None,
                "Comments must be separated from other tokens by white space characters", start_mark,
            )
        while c < n_real and text[c] not in "\r\n":
            c += 1
    if c < n_real and text[c] not in "\r\n":
        raise ScannerError(None, None, "Unexpected token in block scalar header", start_mark)
    if c < n_real:
        if text[c] == "\r" and c + 1 < n_real and text[c + 1] == "\n":
            c += 2
        elif text[c] in "\r\n":
            c += 1
    header_end_pos = c

    # lexer parseBlockScalar 内容跨度
    nl = header_end_pos - 1
    indent = 0
    i = header_end_pos
    while i < n_real:
        ch = text[i]
        if ch == " ":
            indent += 1
        elif ch == "\n":
            nl = i
            indent = 0
        elif ch == "\r":
            nxt = text[i + 1] if i + 1 < n_real else ""
            if nxt != "\n":
                break
        else:
            break
        i += 1

    block_scalar_indent = (indent_h - 1) if indent_h > 0 else -1
    block_scalar_keep = (chomp == "+")

    if indent >= lexer_indent_next:
        if block_scalar_indent == -1:
            indent_next = indent
        else:
            indent_next = block_scalar_indent + (1 if lexer_indent_next == 0 else lexer_indent_next)
        while True:
            cs = continue_scalar(text, n_real, nl + 1, indent_next)
            if cs == -1:
                break
            nl = text.find("\n", cs, n_real)
            if nl == -1:
                break
        if nl == -1:
            nl = n_real

    # 末尾缩进不足的行内制表符处理 / 非 keep 时裁掉非更缩进的尾行
    k = nl + 1
    ch = text[k] if k < n_real else ""
    while ch == " ":
        k += 1
        ch = text[k] if k < n_real else ""
    if ch == "\t":
        while ch != "" and ch in ("\t", " ", "\r", "\n"):
            k += 1
            ch = text[k] if k < n_real else ""
        nl = k - 1
    elif not block_scalar_keep:
        while True:
            j = nl - 1
            chj = text[j] if 0 <= j < n_real else ""
            if chj == "\r":
                j -= 1
                chj = text[j] if 0 <= j < n_real else ""
            last_char = j
            while chj == " ":
                j -= 1
                chj = text[j] if 0 <= j < n_real else ""
            if chj == "\n" and j >= header_end_pos and j + 1 + indent > last_char:
                nl = j
            else:
                break

    real_end = min(nl + 1, n_real)
    source_raw = text[header_end_pos:real_end]
    self.forward(real_end - pos)
    self.allow_simple_key = True

    # resolveBlockScalar 计算字符串值
    lines = _split_lines(source_raw)
    chomp_start = len(lines)
    for idx in range(len(lines) - 1, -1, -1):
        content = lines[idx][1]
        if content == "" or content == "\r":
            chomp_start = idx
        else:
            break

    if chomp_start == 0:
        value = "\n" * max(1, len(lines) - 1) if (chomp == "+" and len(lines) > 0) else ""
        return ScalarToken(value, False, start_mark, self.get_mark(), style)

    trim_indent = scalar_indent + indent_h
    content_start = 0
    for idx in range(chomp_start):
        ind_str, content = lines[idx]
        if content == "" or content == "\r":
            if indent_h == 0 and len(ind_str) > trim_indent:
                trim_indent = len(ind_str)
        else:
            if len(ind_str) < trim_indent:
                raise ScannerError(None, None, "Leading empty lines more indented than block scalar", start_mark)
            if indent_h == 0:
                trim_indent = len(ind_str)
            content_start = idx
            if trim_indent == 0 and not at_root:
                raise ScannerError(None, None, "Block scalar values in collections must be indented", start_mark)
            break

    for idx in range(len(lines) - 1, chomp_start - 1, -1):
        if len(lines[idx][0]) > trim_indent:
            chomp_start = idx + 1

    is_literal = (style == "|")
    val = ""
    sep = ""
    prev_more_indented = False
    for idx in range(0, content_start):
        val += lines[idx][0][trim_indent:] + "\n"
    for idx in range(content_start, chomp_start):
        ind_str, content = lines[idx]
        if content.endswith("\r"):
            content = content[:-1]
        if content and len(ind_str) < trim_indent:
            raise ScannerError(None, None, "Block scalar lines must not be less indented", start_mark)
        if is_literal:
            val += sep + ind_str[trim_indent:] + content
            sep = "\n"
        elif len(ind_str) > trim_indent or content.startswith("\t"):
            if sep == " ":
                sep = "\n"
            elif not prev_more_indented and sep == "\n":
                sep = "\n\n"
            val += sep + ind_str[trim_indent:] + content
            sep = "\n"
            prev_more_indented = True
        elif content == "":
            if sep == "\n":
                val += "\n"
            else:
                sep = "\n"
        else:
            val += sep + content
            sep = " "
            prev_more_indented = False

    if chomp == "-":
        pass
    elif chomp == "+":
        for idx in range(chomp_start, len(lines)):
            val += "\n" + lines[idx][0][trim_indent:]
        if not val.endswith("\n"):
            val += "\n"
    else:
        val += "\n"

    return ScalarToken(val, False, start_mark, self.get_mark(), style)
