"""受限 YAML core 1.2 读取器：基于 PyYAML 6.0.5 ``SafeLoader`` 子类的扫描/解析事件流 + 自研受限组合与 ``toJS``。

与 TS ``standard-files.ts:95-103`` 对应：
``parseDocument(source, { schema: 'core', strict: true, uniqueKeys: true, version: '1.2', logLevel: 'silent', intAsBigInt: false })``
- ``document.errors.length || document.warnings.length`` 非空 -> ``Unsafe YAML`` -> ``FAILED / DH_STD_FILE_INVALID``；
- ``document.toJS({ maxAliasCount: 32 })``：复刻 ``yaml/dist/nodes/Alias.js`` 的 ``resolve`` / ``toJSON`` / ``getAliasCount``
  及 ``addPairToJSMap.js`` 的键字符串化（``stringifyKey``）与 ``!!merge`` 显式键 ``addToJSMap``；
- 结果再过 ``snapshot()`` 做值域/预算/循环检查。

为什么只消费 ``SafeLoader`` 子类的 **解析器事件** 而不用 ``yaml.load``：
1. PyYAML 默认构造器是 YAML 1.1 语义（``yes/no/on/off`` 布尔、``012`` 八进制、``<<`` 合并扁平化、时间戳、六十进制）；
2. PyYAML ``SafeConstructor`` 对非 hashable 键报错、在 Composer 阶段拒绝同名重复锚点、按对象引用缓存构造结果，
   与 npm ``yaml`` 的 ``stringifyKey`` / ``Alias.resolve``（文档序最近前锚点）/ ``maxAliasCount`` 计数不同；
3. 只消费扫描/解析事件（字符串、整数偏移、样式标志等纯数据），**从不调用任何 YAML 标签的 Python 对象构造器**，
   从根上杜绝 ``!!python/...``、``!!js/...`` 等标签的对象构造副作用。同时覆盖 ``yaml_implicit_resolvers`` /
   ``yaml_constructors`` 为受限 core 1.2 表（防御性配置）。
"""
from __future__ import annotations

import math
import re
import sys
import urllib.parse
from contextlib import contextmanager

import yaml
import yaml.composer
import yaml.constructor
import yaml.reader
import yaml.resolver
from yaml.events import MappingStartEvent, ScalarEvent, SequenceEndEvent, SequenceStartEvent
from yaml.parser import ParserError
from yaml.scanner import ScannerError
from yaml.tokens import (
    AliasToken,
    AnchorToken,
    BlockMappingStartToken,
    BlockSequenceStartToken,
    DirectiveToken,
    DocumentEndToken,
    FlowEntryToken,
    FlowMappingStartToken,
    FlowSequenceEndToken,
    FlowSequenceStartToken,
    KeyToken,
    ScalarToken,
    StreamEndToken,
    TagToken,
    ValueToken,
)

from domain_harness.base._numbers import is_js_number, js_number_to_string
from domain_harness.base._pytypes import is_type_instance
from domain_harness.base._utf import utf8_byte_length, utf16_length

from ._json_io import invalid_outcome, ok_outcome, unknown_outcome
from ._snapshot import LIMIT, LimitExceeded, snapshot
from ._yaml_block import continue_scalar as _continue_scalar_text
from ._yaml_block import is_js_empty as _is_js_empty_char
from ._yaml_block import scan_block_scalar as _scan_block_scalar_impl
from ._yaml_emit import (
    BOOL_RE,
    FLOAT_EXP_RE,
    FLOAT_NAN_RE,
    FLOAT_RE,
    INT_HEX_RE,
    INT_OCT_RE,
    INT_RE,
    NULL_RE,
    stringify_number,
    stringify_string,
)

_UNSET = object()
INDENT_STEP = "  "


class _Unsafe(Exception):
    """对应 ``Unsafe YAML`` 或 ``toJS`` 阶段的非 LimitExceeded 错误（统一映射为 ``DH_STD_FILE_INVALID``）。"""


class _NonPlain:
    """模拟 ``toJS`` 产出的非普通 JS 对象（``Buffer``/``Date`` 等），``snapshot`` 必以 ``Not a plain object`` 拒绝。"""

    def __init__(self, label: str = "non-plain"):
        self.label = label


class _MergeVal:
    """``!!merge`` 标签解析产生的 ``Symbol('<<')`` 占位（非 JSON 标量值）。"""


def _is_scanner_empty(c: str) -> bool:
    """扫描器 ``peek`` 的 EOF 哨兵 ``'\\0'`` 与 YAML 空白字符集合（不含 ``\\x85``/``\\u2028``/``\\u2029``）。"""
    return c in ("", "\0", " ", "\n", "\r", "\t")


def js_parse_int(s: str, radix: int) -> float:
    """JS ``parseInt``（十/八/十六进制整数转 binary64；保留 ``-0`` 负零；溢出为 ``Infinity``）。"""
    neg = False
    t = s
    if t.startswith(("+", "-")):
        neg = t[0] == "-"
        t = t[1:]
    mag = int(t, radix)
    try:
        f = float(mag)
    except OverflowError:
        f = math.inf
    return -f if neg else f


def js_parse_float(s: str) -> float:
    try:
        return float(s)
    except OverflowError:
        return math.inf if not s.startswith("-") else -math.inf


def _resolve_int_oct(s: str) -> float:
    return js_parse_int(s[2:], 8)


def _resolve_int(s: str) -> float:
    return js_parse_int(s, 10)


def _resolve_int_hex(s: str) -> float:
    return js_parse_int(s[2:], 16)


def _resolve_float_nan(s: str) -> float:
    if s[-3:].lower() == "nan":
        return float("nan")
    return float("-inf") if s[0] == "-" else float("inf")


# core schema 顺序（yaml/dist/schema/core/schema.js）：null, bool, intOct, int, intHex, floatNaN, floatExp, float
# 注意顺序差异：schema.js 中 nullTag 在 bool 前，而 bool 在 int 前（schema.js: [map, seq, string, nullTag, boolTag, intOct, int, intHex, ...]）
CORE_SCALAR_TAGS = [
    (NULL_RE, lambda s: None, "tag:yaml.org,2002:null", None, "null"),
    (BOOL_RE, lambda s: s[0] in ("t", "T"), "tag:yaml.org,2002:bool", None, "bool"),
    (INT_OCT_RE, _resolve_int_oct, "tag:yaml.org,2002:int", "OCT", "intOct"),
    (INT_RE, _resolve_int, "tag:yaml.org,2002:int", None, "int"),
    (INT_HEX_RE, _resolve_int_hex, "tag:yaml.org,2002:int", "HEX", "intHex"),
    (FLOAT_NAN_RE, _resolve_float_nan, "tag:yaml.org,2002:float", None, "floatNaN"),
    (FLOAT_EXP_RE, js_parse_float, "tag:yaml.org,2002:float", "EXP", "floatExp"),
    (FLOAT_RE, js_parse_float, "tag:yaml.org,2002:float", None, "float"),
]


def tag_name_from_raw(raw: str, tags_map: dict[str, str]) -> str:
    """``yaml/dist/doc/directives.js`` ``Directives.tagName``（含 ``decodeURIComponent`` 严格 UTF-8 校验）。"""
    if raw == "!":
        return "!"
    if raw.startswith("!<"):
        if not raw.endswith(">"):
            raise _Unsafe("Verbatim tags must end with a >")
        verbatim = raw[2:-1]
        if verbatim in ("!", "!!"):
            raise _Unsafe("Verbatim tags invalid")
        return verbatim
    if not raw.startswith("!"):
        raise _Unsafe("Not a valid tag")
    last_bang = raw.rfind("!")
    handle = raw[: last_bang + 1]
    suffix = raw[last_bang + 1 :]
    if not suffix:
        raise _Unsafe("Tag has no suffix")
    prefix = tags_map.get(handle)
    if prefix:
        try:
            decoded = urllib.parse.unquote(suffix, encoding="utf-8", errors="strict")
        except Exception as e:
            raise _Unsafe(str(e)) from None
        return prefix + decoded
    if handle == "!":
        return raw
    raise _Unsafe("Could not resolve tag handle")


def resolve_scalar_value(raw_tag: str | None, tags_map: dict, style: str | None, value: str, resolve_known: bool) -> tuple:
    """``composeScalar`` 的 ``findScalarTagByName`` / ``findScalarTagByTest`` 与 ``tag.resolve``。

    返回 ``(js_value, node_tag_or_None, tag_fmt_or_None, is_merge_scalar_bool)``；
    凡在 TS 中进入 ``document.errors`` 或 ``document.warnings`` 的情况抛 ``_Unsafe``。
    """
    if raw_tag is None:
        if style is None:
            for rx, fn, _turi, fmt, _name in CORE_SCALAR_TAGS:
                if rx.search(value):
                    # fmt 对应 npm compose-scalar.js:250-251 写入的 scalar.format（OCT/HEX/EXP），
                    # 供键字符串化 getTagObject（stringify.js:50-68）按 format 选 tag 使用
                    return fn(value), None, fmt, False
            return value, None, None, False
        return value, None, None, False

    tag_name = tag_name_from_raw(raw_tag, tags_map)
    if tag_name == "!":
        return value, tag_name, None, False
    # ``string`` 标签无 ``test``，在 ``schema.tags`` 循环中直接命中返回（``!!str`` 任意内容都合法）
    if tag_name == "tag:yaml.org,2002:str":
        return value, tag_name, None, False

    matches = [t for t in CORE_SCALAR_TAGS if t[2] == tag_name]
    for rx, fn, _turi, fmt, _name in matches:
        if rx.search(value):
            return fn(value), tag_name, fmt, False

    # ``schema.knownTags``（``resolveKnownTags`` 在 core 1.2 默认 true；``%YAML 1.1`` 显式指令时为 false）
    if resolve_known:
        if tag_name in ("tag:yaml.org,2002:binary", "tag:yaml.org,2002:timestamp"):
            # binary -> Buffer 或 timestamp -> Date（或解析异常入 errors）：最终 readYaml 一律为 INVALID
            return _NonPlain(tag_name), tag_name, None, False
        if tag_name == "tag:yaml.org,2002:merge":
            return _MergeVal(), tag_name, None, True
    # 未解析标签产生 TAG_RESOLVE_FAILED warning（warning = tagName !== str，此处 str 已提前返回）
    raise _Unsafe(f"Unresolved tag: {tag_name}")


# ---------------------------------------------------------------- 扫描器


def _unfold_lines(source: str) -> str:
    """``yaml/dist/compose/resolve-flow-scalar.js`` ``plainValue`` 中的 ``unfoldLines`` 精确移植。"""
    line_re = re.compile(r"(.*?)\r?\n", re.S)
    m = line_re.match(source, 0)
    if m is None:
        return source
    res = re.sub(r"[ \t]+\Z", "", m.group(1))
    sep = " "
    pos = m.end()
    while True:
        m = line_re.match(source, pos)
        if m is None:
            break
        lm = m.group(1).strip(" \t")
        if lm == "":
            if sep == "\n":
                res += sep
            else:
                sep = "\n"
        else:
            res += sep + lm
            sep = " "
        pos = m.end()
    m2 = re.compile(r"[ \t]*(.*)", re.S).match(source, pos)
    last = m2.group(1) if m2 is not None else ""
    return res + sep + last


# npm yaml lexer.js:85 tagChars（shorthand tag 合法字符；'%' 转义按 :671-684 仅在跟随两个十六进制位时入 tag）
_TAG_CHARS = frozenset("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-#;/?:@&=+$_.!~*'()")
_HEX_DIGITS = frozenset("0123456789ABCDEFabcdef")

# ECMAScript WhiteSpace（TAB/VT/FF/SP/NBSP/ZWNBSP + Zs 类）与 LineTerminator（LF/CR/LS/PS）全集
# （ES2024 §27.1.24；含 U+FEFF、不含 U+0085——与 Python ``str.strip()`` 缺省集合不同，须显式给出）。
_ECMA_TRIM_CHARS = (
    "\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006\u2007\u2008\u2009\u200a"
    "\u2028\u2029\u202f\u205f\u3000\ufeff"
)


def _ecma_trim(value: str) -> str:
    """``yaml/dist/doc/directives.js:63`` 的 ``line.trim()``：集合必须显式给出。"""
    return value.strip(_ECMA_TRIM_CHARS)


class _CoreScanner(yaml.scanner.Scanner):
    """PyYAML Scanner 子类：覆盖 plain 标量边界/展开、块标量、注释空白分隔与 core 1.2 指示符/制表符规则。"""

    # 指令行只允许出现在「流首」或「显式 '...' 文档结束之后」（TS lexer.js:245-278 parseStream
    # 只在 'stream' 态处理行首 '%'；:292-307 parseLineStart 的 '...' 分支回到 'stream' 态）。
    # 文档内容一旦出现（或 '---' 之后）即关闭，直到显式 '...' 才重新打开；类属性为流首初值，
    # 实例级状态由 fetch_more_tokens 按 token 类型维护。
    _directive_position_ok = True

    def check_directive(self):
        """round 8（RV 第二轮 #1）：内容之后的行首 '%' 不是指令。

        TS：隐式文档内或 '---' 之后的行首 '%' 走 plain scalar 路径，compose 期被
        ``resolve-flow-scalar.js:43-68`` plainValue 拒绝（:54 case '%'、:68 onError
        ``BAD_SCALAR_START`` "Plain value cannot start with directive indicator character %"），
        经 ``standard-files.ts:101`` errors 非空收敛为 FAILED / DH_STD_FILE_INVALID。
        PyYAML 原生 ``check_directive``（scanner.py:683-688）对任意列 0 '%' 返回 True，而
        ``_build_ast`` 对第二个 DocumentStartEvent 直接 break（:1002-1003，只取首个文档）——
        内容后的 '%YAML/%TAG' 行因此被当作下一文档的指令而放行。此处关闭指令分发后，
        '%' 落入 check_plain 的保留字符拒绝（"found character '%' that cannot start any
        token"），与 TS 同为「指令样行不能出现在文档中间」的失败。块标量与注释里的 '%'
        行不经过 token 分发，不受影响。
        """
        if not self._directive_position_ok:
            return False
        return super().check_directive()

    def fetch_more_tokens(self):
        token = super().fetch_more_tokens()
        last = self.tokens[-1] if self.tokens else None
        if isinstance(last, DocumentEndToken):
            self._directive_position_ok = True
        elif not isinstance(last, (DirectiveToken, StreamEndToken)):
            self._directive_position_ok = False
        return token

    def scan_to_next_token(self):
        if self.index == 0 and self.peek() == "\uFEFF":
            self.forward()
        at_line_indent = (self.column == 0)
        has_ws = at_line_indent
        while True:
            while self.peek() == " ":
                self.forward()
                has_ws = True
            if self.peek() == "\t":
                if self.flow_level > 0 or not at_line_indent:
                    while self.peek() == "\t":
                        self.forward()
                    has_ws = True
                    # tab 后紧跟的空格也要继续消费（npm pushSpaces(true) 一并消费 [' \t']*），否则残留空格会被当成新 token 报错
                    continue
                else:
                    k = 0
                    while self.peek(k) in (" ", "\t"):
                        k += 1
                    after = self.peek(k)
                    if after in ("#", "\0", "\r", "\n"):
                        # 仅含空白或注释的行允许前导制表符（npm atLineEnd/pushSpaces 行为）
                        for _i in range(k):
                            self.forward()
                        has_ws = True
                    elif self.column > 0 and not self._line_has_block_mapping_colon(k):
                        for _i in range(k):
                            self.forward()
                        has_ws = True
                    elif (
                        self.column == 0
                        and self.indent == -1
                        and self.flow_level == 0
                        and (after in ("[", "{") or self._doc_root_flow_after_ws(k))
                        and not self._line_has_block_mapping_colon(k)
                    ):
                        # 文档根（npm compose-doc.js:18-25 唯一 indicator='doc-start' 的 resolveProps，
                        # next=文档值 token）：行首 tab 后接流集合（可隔 anchor/tag props，token 顺序
                        # 按 lexer.js:319-345 parseDocument + :635-663 pushIndicators 判定）时
                        # resolve-props.js:37-39 豁免 doc-start+flow-collection，tab 不记录为 tab，
                        # TAB_AS_INDENT（:26-31、:129-133）全部不触发；按行首前导空白消费
                        # （与 npm pushSpaces(true) 合并语义一致，props 由后续 fetch_anchor/fetch_tag 正常扫描）。
                        for _i in range(k):
                            self.forward()
                        has_ws = True
            if self.peek() == "#":
                if not has_ws:
                    raise ScannerError(
                        None, None,
                        "Comments must be separated from other tokens by white space characters",
                        self.get_mark(),
                    )
                while self.peek() not in "\0\r\n":
                    self.forward()
                has_ws = True
            if self.scan_line_break():
                at_line_indent = True
                has_ws = True
                if not self.flow_level:
                    self.allow_simple_key = True
            else:
                break

    def scan_directive(self):
        """指令 token 按整行切片（JS ``lexer.js:253-271``）：source 从 ``%`` 到 dirEnd。

        JS lexer 的指令行以 ``\\n`` 分行（紧邻 ``\\n`` 的 ``\\r`` 从行尾去掉，孤 ``\\r`` 在行内）；
        '# ' 须前邻 ' '/'\\t' 才截断（``lexer.js:257-263``）、行尾 ' '/'\\t' 不进 token
        （``:265-270``）；其余字符（U+FEFF、Zs、U+0085、U+2028/U+2029）原样留在 source，
        名字/值的裁决交给 ``process_directives`` 的 ECMAScript trim + ``[ \\t]+`` split
        （``directives.js:63``）。PyYAML 原生 ``scan_directive`` 的名字/值子扫描边界
        （post-name 只认 ``'\\0 \\r\\n\\x85\\u2028\\u2029'``、post-prefix 只认 ``'\\0 \\r\\n…'``）
        会提前拒绝 ``%YAML\\t1.2``、``%TAG …:\\u00A0`` 等 TS 可解析的形态（#1986 CTRL-OBS-7
        探针实测），故整体替换；DirectiveToken.name 置空、value 携带整段 source。
        """
        start_mark = self.get_mark()
        # 行 = 到第一个 '\n'（或 EOF）为止；'\0' 只在 EOF 由 Reader 追加（流内 '\0' 已被
        # check_printable 拒绝），故 piece 以 '\0' 结尾即 EOF。
        look = 256
        piece = self.prefix(look)
        while piece.find("\n") == -1 and not piece.endswith("\0"):
            look *= 2
            piece = self.prefix(look)
        nl = piece.find("\n")
        if nl != -1:
            # JS getLine（lexer.js:208-209）：仅当 '\r' 紧邻 '\n' 时从行尾去掉。
            line = piece[:nl - 1] if nl > 0 and piece[nl - 1] == "\r" else piece[:nl]
        else:
            line = piece[:-1] if piece.endswith("\0") else piece
        dir_end = len(line)
        cs = line.find("#")
        while cs != -1:
            if cs > 0 and line[cs - 1] in " \t":
                dir_end = cs - 1
                break
            cs = line.find("#", cs + 1)
        while dir_end > 0 and line[dir_end - 1] in " \t":
            dir_end -= 1
        self.forward(dir_end)
        end_mark = self.get_mark()
        source = line[:dir_end]
        # token 之外的行尾残余（被 dirEnd 裁掉的 ' '/'\t'、'# ' 注释）与换行不产出 token
        # （JS lexer.js:267-272 pushSpaces(true) / pushCount(comment) / pushNewline）。
        self.forward(len(line) - dir_end)
        if nl != -1:
            self.scan_line_break()
        return DirectiveToken("", source, start_mark, end_mark)

    def _line_has_block_mapping_colon(self, start_off: int) -> bool:
        line_chars: list[str] = []
        j = 0
        while True:
            c = self.peek(start_off + j)
            if c in ("\0", "\n", "\r"):
                break
            line_chars.append(c)
            j += 1
        s = "".join(line_chars)
        in_s = in_d = False
        depth = 0
        i = 0
        while i < len(s):
            ch = s[i]
            if in_s:
                if ch == "'":
                    if i + 1 < len(s) and s[i + 1] == "'":
                        i += 2
                        continue
                    in_s = False
                i += 1
                continue
            if in_d:
                if ch == "\\":
                    i += 2
                    continue
                if ch == '"':
                    in_d = False
                i += 1
                continue
            if ch == "'":
                in_s = True
            elif ch == '"':
                in_d = True
            elif ch in "[{":
                depth += 1
            elif ch in "]}":
                if depth > 0:
                    depth -= 1
            elif ch == "#" and i > 0 and s[i - 1] in " \t":
                break
            elif ch == ":" and depth == 0 and (i + 1 == len(s) or s[i + 1] in " \t"):
                return True
            i += 1
        return False

    def _doc_root_flow_after_ws(self, ws_len: int) -> bool:
        """文档根第 0 列行首空白串之后是否为「props（anchor/tag）+ 流集合」形态。

        对应 npm lexer.js parseDocument（:319-345）：pushSpaces(true) 把行首 ``[' \\t']*`` 合并为单个
        space token 后，pushIndicators（:635-663）按 ``&`` -> pushUntil(isNotAnchorChar)（:87-88
        invalidAnchorChars ``' ,[]{}\\n\\r\\t'``）+pushSpaces(true)、``!`` -> pushTag（:667-685，
        tagChars :85、verbatim ``!<...>`` 读完 ``>``）交错消费 props，随后 ``[``/``{``（:332-345）
        成为文档值 token，即 resolve-props.js:37-39 的 doc-start+flow-collection 豁免成立（tab 不
        记录）。props 约束与 resolve-props.js 一致：anchor/tag 至多一个（:71-73 MULTIPLE_ANCHORS、
        :82-84 MULTIPLE_TAGS，多 prop 形态 TS 亦报错故不消费）；prop 之后必须 whitespace（:19-25
        reqSpace in-loop；prop 直接接 ``[`` 时 TS 由 :121-128 尾查报 MISSING_CHAR，故同样不消费）；
        prop 后换行时跨行判定（newline token 仍满足 reqSpace，文档值 token 须为流集合）。
        """
        j = ws_len
        anchor_seen = tag_seen = False
        while True:
            ch = self.peek(j)
            if ch == "&" and not anchor_seen:
                anchor_seen = True
                j += 1
                k = 0
                while self.peek(j + k) not in (" ", "\t", ",", "[", "]", "{", "}", "\n", "\r", "\0"):
                    k += 1
                if k == 0:
                    # 空锚名：TS BAD_ALIAS 'Anchor cannot be an empty string'（compose-node.js:53-54）、
                    # PyYAML ScannerError，两端皆拒，tab 不消费。
                    return False
                j += k
                nxt = self.peek(j)
                if nxt in (" ", "\t"):
                    while self.peek(j) in (" ", "\t"):
                        j += 1
                    continue
                if nxt in ("\r", "\n"):
                    return self._doc_root_flow_next_line(j)
                return False
            if ch == "!" and not tag_seen:
                tag_seen = True
                j += 1
                if self.peek(j) == "<":
                    j += 1
                    while self.peek(j) not in (">", "\r", "\n", "\0"):
                        j += 1
                    if self.peek(j) != ">":
                        # verbatim 未闭合：TS 'Verbatim tags must end with a >' -> FAILED，tab 不消费。
                        return False
                    j += 1
                else:
                    k = 0
                    while True:
                        c = self.peek(j + k)
                        if c in _TAG_CHARS:
                            k += 1
                        elif (
                            c == "%"
                            and self.peek(j + k + 1) in _HEX_DIGITS
                            and self.peek(j + k + 2) in _HEX_DIGITS
                        ):
                            k += 3
                        else:
                            break
                    j += k  # k 允许为 0：裸 '!' 为非特定标签（directives.js:105-106 tagName '!' -> 纯流集合，两端一致成功）
                nxt = self.peek(j)
                if nxt in (" ", "\t"):
                    while self.peek(j) in (" ", "\t"):
                        j += 1
                    continue
                if nxt in ("\r", "\n"):
                    return self._doc_root_flow_next_line(j)
                return False
            if ch in ("[", "{"):
                return True
            return False

    def _doc_root_flow_next_line(self, j: int) -> bool:
        """props 后换行：跳过后续空白/注释行，行首内容仍须为 ``[``/``{`` 流集合（跨行 props 形态）。"""
        if self.peek(j) == "\r":
            j += 2 if self.peek(j + 1) == "\n" else 1
        elif self.peek(j) == "\n":
            j += 1
        else:
            return False
        while True:
            while self.peek(j) in (" ", "\t"):
                j += 1
            ch = self.peek(j)
            if ch == "#":
                while self.peek(j) not in ("\0", "\r", "\n"):
                    j += 1
                if self.peek(j) == "\r":
                    j += 2 if self.peek(j + 1) == "\n" else 1
                elif self.peek(j) == "\n":
                    j += 1
                else:
                    return False
                continue
            if ch in ("\r", "\n"):
                if ch == "\r":
                    j += 2 if self.peek(j + 1) == "\n" else 1
                else:
                    j += 1
                continue
            return ch in ("[", "{")

    def check_block_entry(self):
        nxt = self.peek(1)
        return _is_scanner_empty(nxt) or (self.flow_level > 0 and nxt in ",[]{}")

    def check_key(self):
        nxt = self.peek(1)
        return _is_scanner_empty(nxt) or (self.flow_level > 0 and nxt in ",[]{}")

    def check_value(self):
        if self.flow_level:
            nxt = self.peek(1)
            # flow 中 ':' 后随空白或流指示符 ,[]{} 即为值指示符（npm lexer.js:652 pushIndicators 与 :580 parsePlainScalar 一致），
            # 与 scan_plain 在 flow 中的 ':' 截断条件对齐；后随普通字符时仅在已有待决简单键时才算值指示符
            return _is_scanner_empty(nxt) or nxt in ",[]{}" or (self.flow_level in self.possible_simple_keys)
        return self.peek(1) in "\0 \t\r\n"

    def check_plain(self):
        ch = self.peek()
        nxt = self.peek(1)
        if ch in "\0 \t\r\n":
            return False
        if self.flow_level and ch in ",[]{}":
            return False
        if ch in ("@", "`"):
            return False
        if self.flow_level and ch in "|>":
            return False
        if ch in ("-", "?", ":"):
            if _is_scanner_empty(nxt):
                return False
            if self.flow_level and nxt in ",[]{}":
                return False
        return True

    def scan_plain(self):
        text = self.buffer
        pos = self.pointer
        n = len(text) - 1  # 真实源字符数（不含 Reader 末尾附加哨兵）
        start_mark = self.get_mark()
        in_flow = self.flow_level > 0
        indent_next = self.indent + 1

        end = pos - 1
        i = pos - 1
        while True:
            i += 1
            ch = text[i] if i < n else ""
            if ch == "" or ch == "\0":
                break
            if ch == ":":
                nxt = text[i + 1] if i + 1 < n else ""
                if _is_scanner_empty(nxt) or (in_flow and nxt in ",[]{}"):
                    break
                end = i
            elif ch in (" ", "\t", "\r", "\n"):
                nxt = text[i + 1] if i + 1 < n else ""
                if ch == "\r":
                    if nxt == "\n":
                        i += 1
                        ch = "\n"
                        nxt = text[i + 1] if i + 1 < n else ""
                    else:
                        end = i
                if nxt == "#" or (in_flow and nxt in ",[]{}"):
                    break
                if ch == "\n":
                    cs = _continue_scalar_text(text, n, i + 1, indent_next)
                    if cs == -1:
                        break
                    i = max(i, cs - 2)
            else:
                if in_flow and ch in ",[]{}":
                    break
                end = i

        source_slice = text[pos : end + 1]
        self.forward(end + 1 - pos)
        self.allow_simple_key = False
        # plainValue 的 BAD_SCALAR_START（这些字符均产生 parser/lexer 错误 -> INVALID）
        if not source_slice or source_slice[0] in ("\t", ",", "%", "|", ">", "@", "`"):
            raise ScannerError(None, None, "BAD_SCALAR_START", start_mark)
        value = _unfold_lines(source_slice)
        return ScalarToken(value, True, start_mark, self.get_mark(), style=None)

    def scan_block_scalar(self, style: str):
        return _scan_block_scalar_impl(self, style)


# ---------------------------------------------------------------- 解析器


class _ValuelessScalarEvent(yaml.events.ScalarEvent):
    """既无值 token 也无 ``:`` 值指示符的空标量事件。

    对应 npm yaml 组合层的 ``valueNode = null``（``resolve-flow-collection.js:144-148`` 的第三分支
    与 ``resolveBlockMap.js:105`` 的 ``new Pair(keyNode)``）：该空标量只出现在 ``Pair`` 的值位置，
    用于键字符串化时复刻 ``stringifyPair.js:195-200`` 的提前返回；解析、``toJS`` 与值域不受影响
    （空标量照常解析为 JS null）。
    """

    __slots__ = ()


class _CoreParser(yaml.parser.Parser):
    """PyYAML Parser 子类：core 1.2 指令规则、原样标签源码传递与空隐式键支持。"""

    def process_directives(self):
        ts_tags: dict[str, str] = {"!!": "tag:yaml.org,2002:"}
        yaml_version = None
        while self.check_token(DirectiveToken):
            token = self.get_token()
            # ``directives.js:63``：``line.trim().split(/[ \t]+/)`` —— trim 用 ECMAScript
            # 空白集合（含 U+FEFF、不含 U+0085），不是 Python ``str.strip()`` 缺省集合；
            # token.value 由 ``_CoreScanner.scan_directive`` 按 JS lexer 的整行切片给出。
            line = _ecma_trim(token.value)
            parts = re.split(r"[ \t]+", line)
            name = parts[0]
            rest = parts[1:]
            if name == "%TAG":
                if len(rest) != 2:
                    raise ParserError(None, None, "%TAG directive should contain exactly two parts", token.start_mark)
                # Directives.add 对重复 handle 直接覆盖，不报错
                ts_tags[rest[0]] = rest[1]
            elif name == "%YAML":
                if len(rest) != 1 or rest[0] not in ("1.1", "1.2"):
                    # 非 1.1/1.2 版本在 TS 中必产生 error 或 warning -> Unsafe YAML
                    raise ParserError(None, None, "Unsupported YAML version directive", token.start_mark)
                yaml_version = (1, int(rest[0][2]))
            else:
                # 未知指令在 Directives.add 中产生 BAD_DIRECTIVE warning（warning=true）-> warnings 非空
                raise ParserError(None, None, "Unknown directive " + name, token.start_mark)
        self._ts_tags = ts_tags
        self.tag_handles = dict(self.DEFAULT_TAGS)
        self.tag_handles.update(ts_tags)
        self.yaml_version = yaml_version
        return yaml_version, (ts_tags if ts_tags != self.DEFAULT_TAGS else None)

    def parse_implicit_document_start(self):
        if self.check_token(DocumentEndToken):
            # 前导 ``...``（无前置文档）在 yaml composer forceDoc 下产生空文档（contents = null）
            token = self.get_token()
            self._leading_end_mark = token.end_mark
            self.state = self._leading_empty_scalar
            return yaml.events.DocumentStartEvent(token.start_mark, token.end_mark, explicit=False)
        return super().parse_implicit_document_start()

    def _leading_empty_scalar(self):
        m = self._leading_end_mark
        self.state = self._leading_empty_end
        return ScalarEvent(None, None, (True, True), "", m, m, style=None)

    def _leading_empty_end(self):
        m = self._leading_end_mark
        self.state = None
        return yaml.events.DocumentEndEvent(m, m, explicit=False)

    def parse_node(self, block=False, indentless_sequence=False):
        if self.check_token(AliasToken):
            token = self.get_token()
            event = yaml.events.AliasEvent(token.value, token.start_mark, token.end_mark)
            self.state = self.states.pop()
            return event
        anchor = None
        tag = None
        start_mark = end_mark = None
        if self.check_token(AnchorToken):
            token = self.get_token()
            start_mark = token.start_mark
            end_mark = token.end_mark
            anchor = token.value
            if self.check_token(TagToken):
                token = self.get_token()
                end_mark = token.end_mark
                tag = self.buffer[token.start_mark.index : token.end_mark.index]
        elif self.check_token(TagToken):
            token = self.get_token()
            start_mark = token.start_mark
            end_mark = token.end_mark
            tag = self.buffer[token.start_mark.index : token.end_mark.index]
            if self.check_token(AnchorToken):
                token = self.get_token()
                end_mark = token.end_mark
                anchor = token.value
        # event.tag 直接保存原始标签源码字符串（如 '!', '!!int', '!foo', '!<tag:...>'），由 tag_name_from_raw 按 TS 规则解析
        implicit = (tag is None, False)
        if start_mark is None:
            start_mark = end_mark = self.peek_token().start_mark
        if indentless_sequence and self.check_token(yaml.tokens.BlockEntryToken):
            end_mark = self.peek_token().end_mark
            event = SequenceStartEvent(anchor, tag, implicit, start_mark, end_mark, flow_style=False)
            self.state = self.parse_indentless_sequence_entry
            return event
        if self.check_token(ScalarToken):
            token = self.get_token()
            end_mark = token.end_mark
            event = ScalarEvent(anchor, tag, implicit, token.value, start_mark, end_mark, style=token.style)
            self.state = self.states.pop()
        elif self.check_token(FlowSequenceStartToken):
            end_mark = self.peek_token().end_mark
            event = SequenceStartEvent(anchor, tag, implicit, start_mark, end_mark, flow_style=True)
            self.state = self.parse_flow_sequence_first_entry
        elif self.check_token(FlowMappingStartToken):
            end_mark = self.peek_token().end_mark
            event = MappingStartEvent(anchor, tag, implicit, start_mark, end_mark, flow_style=True)
            self.state = self.parse_flow_mapping_first_key
        elif block and self.check_token(BlockSequenceStartToken):
            end_mark = self.peek_token().start_mark
            event = SequenceStartEvent(anchor, tag, implicit, start_mark, end_mark, flow_style=False)
            self.state = self.parse_block_sequence_first_entry
        elif block and self.check_token(BlockMappingStartToken):
            end_mark = self.peek_token().start_mark
            event = MappingStartEvent(anchor, tag, implicit, start_mark, end_mark, flow_style=False)
            self.state = self.parse_block_mapping_first_key
        elif anchor is not None or tag is not None:
            event = ScalarEvent(anchor, tag, (tag is None, False), "", start_mark, end_mark, style=None)
            self.state = self.states.pop()
        else:
            token = self.peek_token()
            raise ParserError(
                "while parsing a node", start_mark,
                "expected the node content, but found %r" % token.id, token.start_mark,
            )
        return event

    def parse_block_mapping_key(self):
        if self.check_token(ValueToken):
            # 空隐式键（如 ``: 1`` 或 ``a: 1\n: 2``）：对应 KeyToken 紧邻 ValueToken 的情形，不消费 ValueToken
            token = self.peek_token()
            self.state = self.parse_block_mapping_value
            return self.process_empty_scalar(token.start_mark)
        return super().parse_block_mapping_key()

    def parse_flow_mapping_key(self, first=False):
        if self.check_token(ValueToken):
            token = self.peek_token()
            self.state = self.parse_flow_mapping_value
            return self.process_empty_scalar(token.start_mark)
        return super().parse_flow_mapping_key(first)

    def parse_flow_sequence_entry(self, first=False):
        # 与 PyYAML parse_flow_sequence_entry 相同的状态与 marks 维护，额外支持流序列内的空隐式键单对映射缩写
        # （``[:]`` / ``[: 1]`` / ``[a, : 1]``：token 流为 FlowSequenceStart/FlowEntry 后直接跟 ValueToken，无前置 KeyToken；
        # 对应 npm resolve-flow-collection.js:90,101-108 有 sep 无 key 时走单对映射分支并以 composeEmptyNode 补空键）
        if not self.check_token(FlowSequenceEndToken):
            if not first:
                if self.check_token(FlowEntryToken):
                    self.get_token()
                else:
                    token = self.peek_token()
                    raise ParserError(
                        "while parsing a flow sequence", self.marks[-1],
                        "expected ',' or ']', but got %r" % token.id, token.start_mark,
                    )
            if self.check_token(KeyToken):
                token = self.peek_token()
                event = MappingStartEvent(None, None, (True, True),
                        token.start_mark, token.end_mark, flow_style=True)
                self.state = self.parse_flow_sequence_entry_mapping_key
                return event
            elif self.check_token(ValueToken):
                token = self.peek_token()
                event = MappingStartEvent(None, None, (True, True),
                        token.start_mark, token.end_mark, flow_style=True)
                self.state = self.parse_flow_sequence_empty_key
                return event
            elif not self.check_token(FlowSequenceEndToken):
                self.states.append(self.parse_flow_sequence_entry)
                return self.parse_flow_node()
        token = self.get_token()
        event = SequenceEndEvent(token.start_mark, token.end_mark)
        self.state = self.states.pop()
        self.marks.pop()
        return event

    def parse_flow_sequence_empty_key(self):
        # 不消费 ValueToken（由随后的 parse_flow_sequence_entry_mapping_value 消费），先补空隐式键标量
        token = self.peek_token()
        self.state = self.parse_flow_sequence_entry_mapping_value
        return self.process_empty_scalar(token.start_mark)

    # ---- TS Pair 值节点为 null 的标记（仅影响集合键字符串化，见 _ValuelessScalarEvent）----

    def _mark_valueless(self, event):
        if isinstance(event, yaml.events.ScalarEvent) and not isinstance(event, _ValuelessScalarEvent):
            return _ValuelessScalarEvent(
                event.anchor, event.tag, event.implicit, event.value, event.start_mark, event.end_mark,
                style=event.style,
            )
        return event

    def parse_block_mapping_value(self):
        # 块映射无 ':'（仅显式键无值）时 npm 为 new Pair(keyNode)（resolveBlockMap.js:95-108）
        had_value_token = self.check_token(ValueToken)
        event = super().parse_block_mapping_value()
        if not had_value_token:
            return self._mark_valueless(event)
        return event

    def parse_flow_mapping_value(self):
        # 流映射有键但无 ':' 时 npm 为 Pair(keyNode, null)（resolve-flow-collection.js:144-148,159）
        had_value_token = self.check_token(ValueToken)
        event = super().parse_flow_mapping_value()
        if not had_value_token:
            return self._mark_valueless(event)
        return event

    def parse_flow_mapping_empty_value(self):
        # 流映射隐式键后无任何 value/sep token（parse_flow_mapping_key 安排的状态，同样无 ':'）
        return self._mark_valueless(super().parse_flow_mapping_empty_value())

    def parse_flow_sequence_entry_mapping_value(self):
        # 流序列单对映射无 ':' 时 npm 为 Pair(keyNode, null)（resolve-flow-collection.js:144-148,159）
        had_value_token = self.check_token(ValueToken)
        event = super().parse_flow_sequence_entry_mapping_value()
        if not had_value_token:
            return self._mark_valueless(event)
        return event


def _build_core_implicit_resolvers() -> dict:
    out: dict = {}
    for rx, tag in (
        (NULL_RE, "tag:yaml.org,2002:null"),
        (BOOL_RE, "tag:yaml.org,2002:bool"),
        (INT_RE, "tag:yaml.org,2002:int"),
        (INT_OCT_RE, "tag:yaml.org,2002:int"),
        (INT_HEX_RE, "tag:yaml.org,2002:int"),
        (FLOAT_RE, "tag:yaml.org,2002:float"),
        (FLOAT_EXP_RE, "tag:yaml.org,2002:float"),
        (FLOAT_NAN_RE, "tag:yaml.org,2002:float"),
    ):
        for ch in "0123456789-+.:~tTfFnN":
            out.setdefault(ch, []).append((tag, rx))
    return out


class _RestrictedCoreLoader(_CoreScanner, _CoreParser, yaml.SafeLoader):
    """受限 ``SafeLoader`` 子类（core 1.2 resolver/构造表 + TS 对齐的 Scanner/Parser；不执行构造器）。"""

    yaml_implicit_resolvers = _build_core_implicit_resolvers()
    yaml_constructors = {}
    yaml_multi_constructors = {}

    def __init__(self, stream):
        yaml.reader.Reader.__init__(self, stream)
        yaml.scanner.Scanner.__init__(self)
        yaml.parser.Parser.__init__(self)
        yaml.composer.Composer.__init__(self)
        yaml.constructor.SafeConstructor.__init__(self)
        yaml.resolver.Resolver.__init__(self)
        self._ts_tags = {"!!": "tag:yaml.org,2002:"}

    def check_printable(self, data):
        # npm yaml 接受字符串中的代理项、U+FFFE/U+FFFF 等码元（由后续解析/strict 规则决定合法性）
        return


@contextmanager
def _recursion_headroom(limit: int = 12000):
    old = sys.getrecursionlimit()
    if old < limit:
        sys.setrecursionlimit(limit)
    try:
        yield
    finally:
        sys.setrecursionlimit(old)


# ---------------------------------------------------------------- AST 与事件构建


class _Node:
    __slots__ = (
        "kind", "anchor", "raw_tag", "node_tag", "tag_fmt", "style", "value", "source", "items", "flow",
        "alias_name", "tags_map", "resolve_known", "is_merge_key", "pairs_mode", "pairs_items",
        "resolved_scalar", "collection_tag_uri", "start_idx", "end_idx", "ts_valueless",
    )

    def __init__(self, kind: str):
        self.kind = kind  # 'scalar' | 'seq' | 'map' | 'alias'
        self.anchor: str | None = None
        self.raw_tag: str | None = None
        self.node_tag: str | None = None
        self.tag_fmt: str | None = None
        self.style: str | None = None
        self.value: str | None = None
        self.source: str | None = None
        self.items: list = []
        self.flow = False
        self.alias_name: str | None = None
        self.tags_map: dict = {}
        self.resolve_known = True
        self.is_merge_key = False
        self.pairs_mode = False
        self.pairs_items: list = []
        self.resolved_scalar: object = _UNSET
        self.collection_tag_uri: str | None = None
        self.start_idx = 0
        self.end_idx = 0
        # Pair 值位置的无值空标量（源中无 ':' 值指示符）：npm 组合层的 valueNode=null
        self.ts_valueless = False


def _build_ast(source: str) -> _Node | None:
    """用受限 loader 的解析事件构建首个文档的轻量 AST（迭代实现，不触发对象构造）。"""
    loader = _RestrictedCoreLoader(source)
    stack: list[list] = []
    root_node: _Node | None = None
    doc_started = False
    expecting_boundary = False
    tags_map: dict[str, str] = {"!!": "tag:yaml.org,2002:"}
    resolve_known = True

    def add_node(n: _Node) -> None:
        nonlocal root_node
        if not stack:
            root_node = n
        else:
            frame = stack[-1]
            if frame[0] == "seq":
                frame[1].items.append(n)
            else:
                if frame[2] is None:
                    frame[2] = n
                else:
                    frame[1].items.append((frame[2], n))
                    frame[2] = None

    try:
        while loader.check_event():
            ev = loader.get_event()
            tname = type(ev).__name__
            if tname == "StreamStartEvent":
                continue
            if tname == "StreamEndEvent":
                break
            if tname == "DocumentStartEvent":
                if doc_started and root_node is not None:
                    # 第二个文档开始：忽略后续文档（与 TS logLevel: 'silent' 下 parseDocument 只返回首个 doc 一致）
                    break
                doc_started = True
                expecting_boundary = False
                if ev.explicit:
                    tags_map = dict(getattr(loader, "_ts_tags", {"!!": "tag:yaml.org,2002:"}))
                else:
                    tags_map = {"!!": "tag:yaml.org,2002:"}
                resolve_known = (ev.version != (1, 1))
                continue
            if expecting_boundary:
                raise _Unsafe("Unexpected content after implicit document end")
            if tname == "DocumentEndEvent":
                if ev.explicit:
                    break  # 显式 '...' 结束首文档
                expecting_boundary = True
                continue
            if tname == "ScalarEvent" or isinstance(ev, _ValuelessScalarEvent):
                n = _Node("scalar")
                n.anchor = ev.anchor
                n.raw_tag = ev.tag
                n.style = ev.style
                n.value = ev.value
                n.start_idx = ev.start_mark.index
                n.end_idx = ev.end_mark.index
                n.tags_map = tags_map
                n.resolve_known = resolve_known
                n.ts_valueless = isinstance(ev, _ValuelessScalarEvent)
                add_node(n)
            elif tname == "AliasEvent":
                n = _Node("alias")
                n.alias_name = ev.anchor
                n.start_idx = ev.start_mark.index
                n.end_idx = ev.end_mark.index
                n.tags_map = tags_map
                n.resolve_known = resolve_known
                add_node(n)
            elif tname == "SequenceStartEvent":
                n = _Node("seq")
                n.anchor = ev.anchor
                n.raw_tag = ev.tag
                n.flow = bool(ev.flow_style)
                n.start_idx = ev.start_mark.index
                n.end_idx = ev.end_mark.index
                n.tags_map = tags_map
                n.resolve_known = resolve_known
                add_node(n)
                stack.append(["seq", n, None])
            elif tname == "MappingStartEvent":
                n = _Node("map")
                n.anchor = ev.anchor
                n.raw_tag = ev.tag
                n.flow = bool(ev.flow_style)
                n.start_idx = ev.start_mark.index
                n.end_idx = ev.end_mark.index
                n.tags_map = tags_map
                n.resolve_known = resolve_known
                add_node(n)
                stack.append(["map", n, None])
            elif tname in ("SequenceEndEvent", "MappingEndEvent"):
                if stack:
                    frame = stack.pop()
                    frame[1].end_idx = ev.end_mark.index
        return root_node
    except Exception as e:
        if isinstance(e, _Unsafe):
            raise
        raise _Unsafe(str(e)) from None
    finally:
        loader.dispose()


def _line_of_offset(source: str, idx: int) -> int:
    return source.count("\n", 0, max(0, min(idx, len(source))))


def _line_indent_of(source: str, idx: int) -> int:
    ls = source.rfind("\n", 0, idx) + 1
    k = ls
    n = len(source)
    while k < n and source[k] == " ":
        k += 1
    return k - ls


def _js_strict_eq(a, b) -> bool:
    """JS ``===`` 用于 ``mapIncludes`` 的 ``a.value === b.value``（``NaN !== NaN``，``-0 === 0``）。"""
    if isinstance(a, (_NonPlain, _MergeVal)) or isinstance(b, (_NonPlain, _MergeVal)):
        return a is b
    if a is None or b is None:
        return a is None and b is None
    if type(a) is bool or type(b) is bool:
        return type(a) is bool and type(b) is bool and a == b
    if is_js_number(a) and is_js_number(b):
        fa, fb = float(a), float(b)
        if math.isnan(fa) or math.isnan(fb):
            return False
        return fa == fb
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return False


def _validate_ast(root: _Node, source: str) -> None:
    """执行 ``parseDocument`` 阶段的标量/集合标签解析、``uniqueKeys``、``resolvePairs`` 及缩进检查。

    全部错误对应 TS ``document.errors`` 或 ``document.warnings`` -> ``Unsafe YAML``（INVALID）。
    """
    all_nodes: list[_Node] = []
    st = [root]
    while st:
        n = st.pop()
        all_nodes.append(n)
        if n.kind == "seq":
            for ch in reversed(n.items):
                st.append(ch)
        elif n.kind == "map":
            for k, v in reversed(n.items):
                if v is not None:
                    st.append(v)
                st.append(k)

    # 第一遍：标量标签解析（为 uniqueKeys 提供标量 JS 值）
    for n in all_nodes:
        if n.kind == "scalar":
            val, node_tag, fmt, is_merge = resolve_scalar_value(
                n.raw_tag, n.tags_map, n.style, n.value or "", n.resolve_known
            )
            n.resolved_scalar = val
            n.node_tag = node_tag
            n.tag_fmt = fmt
            n.is_merge_key = is_merge
            n.source = n.value

    # 第二遍：集合标签与重复键
    for n in all_nodes:
        if n.kind not in ("seq", "map"):
            continue
        tag_name = tag_name_from_raw(n.raw_tag, n.tags_map) if n.raw_tag is not None else None
        exp_type = n.kind
        tag_uri = "tag:yaml.org,2002:" + exp_type
        if tag_name in (None, "!") or tag_name == tag_uri:
            n.collection_tag_uri = tag_uri
            n.node_tag = tag_uri if tag_name in ("!", tag_uri) else None
        elif tag_name == "tag:yaml.org,2002:pairs" and exp_type == "seq" and n.resolve_known:
            # ``!!pairs``：resolvePairs 产出 Pair 列表，Pair.toJSON -> addPairToJSMap 产出单键普通对象
            n.pairs_mode = True
            n.node_tag = tag_name
            pair_items = []
            for item in n.items:
                if item.kind == "map":
                    if len(item.items) > 1:
                        raise _Unsafe("Each pair must have its own sequence indicator")
                    if item.items:
                        k0, v0 = item.items[0]
                        pair_items.append((k0, v0))
                    else:
                        null_node = _Node("scalar")
                        null_node.value = ""
                        null_node.style = None
                        null_node.tags_map = item.tags_map
                        null_node.resolve_known = item.resolve_known
                        val, nt, fmt, _im = resolve_scalar_value(None, item.tags_map, None, "", item.resolve_known)
                        null_node.resolved_scalar = val
                        null_node.node_tag = nt
                        null_node.tag_fmt = fmt
                        null_node.source = ""
                        pair_items.append((null_node, None))
                else:
                    pair_items.append((item, None))
            n.pairs_items = pair_items
        else:
            # !!omap -> JS Map 被 snapshot 拒绝（或 resolve 报错）；!!set -> JS Set 被拒；类型不匹配/未知标签 -> error/warning
            raise _Unsafe("Unsafe or unsupported collection tag")

        if n.kind == "map":
            keys = [k for k, _v in n.items]
            for i, a in enumerate(keys):
                for b in keys[:i]:
                    if a is b:
                        raise _Unsafe("Duplicate key")
                    # util-map-includes: isScalar(a) && isScalar(b) && a.value === b.value
                    if a.kind == "scalar" and b.kind == "scalar" and _js_strict_eq(a.resolved_scalar, b.resolved_scalar):
                        raise _Unsafe("Map keys must be unique")

    # 流集合在块上下文中的缩进检查（对应 npm lexer FLOW_END -> resolve-flow-collection BAD_INDENT / MISSING_CHAR）
    n_src = len(source)
    fst = [(root, None, 0)]
    while fst:
        n, block_indent, parent_flow_level = fst.pop()
        child_block_indent = block_indent
        child_flow_level = parent_flow_level
        if n.kind in ("seq", "map"):
            if not n.flow:
                child_block_indent = _line_indent_of(source, n.start_idx)
                child_flow_level = parent_flow_level
            else:
                my_flow_level = parent_flow_level + 1
                child_flow_level = my_flow_level
                indent_next = (block_indent + 1) if block_indent is not None else 0
                ls = source.find("\n", n.start_idx)
                ls = (ls + 1) if ls != -1 else (n_src + 1)
                while ls < n.end_idx and ls < n_src:
                    le = source.find("\n", ls)
                    if le == -1 or le > n.end_idx:
                        le = min(n.end_idx, n_src)
                    line_text = source[ls:le]
                    k = 0
                    while k < len(line_text) and line_text[k] == " ":
                        k += 1
                    ind = k
                    fc = line_text[k] if k < len(line_text) else ""
                    if fc and fc != "#":
                        if ind == 0 and (line_text.startswith("---") or line_text.startswith("...")) and (
                            len(line_text) <= 3 or _is_js_empty_char(line_text[3])
                        ):
                            raise _Unsafe("Document marker inside flow collection")
                        if ind < indent_next:
                            at_flow_end_marker = (ind == indent_next - 1 and my_flow_level == 1 and fc in "]}")
                            if not at_flow_end_marker:
                                raise _Unsafe("Flow collection in block collection insufficiently indented")
                    if le >= n.end_idx or le >= n_src or source[le] != "\n":
                        break
                    ls = le + 1
        if n.kind == "seq":
            for ch in reversed(n.items):
                fst.append((ch, child_block_indent, child_flow_level))
        elif n.kind == "map":
            for k, v in reversed(n.items):
                if v is not None:
                    fst.append((v, child_block_indent, child_flow_level))
                fst.append((k, child_block_indent, child_flow_level))

    # 紧凑映射中隐式键后同行嵌套块集合（resolve-block-map BLOCK_AS_IMPLICIT_KEY）
    cst = [root]
    while cst:
        n = cst.pop()
        if n.kind == "map" and not n.flow:
            for k_node, v_node in n.items:
                if v_node is not None and v_node.kind in ("seq", "map") and not v_node.flow:
                    if v_node.items:
                        v_first_idx = v_node.items[0][0].start_idx if v_node.kind == "map" else v_node.items[0].start_idx
                    else:
                        v_first_idx = v_node.start_idx
                    if _line_of_offset(source, k_node.end_idx) == _line_of_offset(source, v_first_idx):
                        raise _Unsafe("Nested block collection on same line as implicit map value")
        if n.kind == "seq":
            cst.extend(n.items)
        elif n.kind == "map":
            for k_node, v_node in n.items:
                cst.append(k_node)
                if v_node is not None:
                    cst.append(v_node)


def _preorder(root: _Node) -> list[_Node]:
    out: list[_Node] = []
    st = [root]
    while st:
        n = st.pop()
        out.append(n)
        if n.kind == "seq":
            for ch in reversed(n.items):
                st.append(ch)
        elif n.kind == "map":
            for k, v in reversed(n.items):
                if v is not None:
                    st.append(v)
                st.append(k)
    return out


# ---------------------------------------------------------------- 集合键 flow 字符串化（stringifyKey 用）


def _escape_tag_name(tn: str) -> str:
    for ch, rep in (("!", "%21"), (",", "%2C"), ("[", "%5B"), ("]", "%5D"), ("{", "%7B"), ("}", "%7D")):
        tn = tn.replace(ch, rep)
    return tn


def _tag_string(tag: str, tags_map: dict) -> str:
    for handle, prefix in tags_map.items():
        if prefix and tag.startswith(prefix):
            return handle + _escape_tag_name(tag[len(prefix) :])
    return tag if tag.startswith("!") else f"!<{tag}>"


def _to_base(value: int, radix: int) -> str:
    digits = "0123456789abcdef"
    if value == 0:
        return "0"
    out = []
    while value:
        out.append(digits[value % radix])
        value //= radix
    return "".join(reversed(out))


def _int_stringify_radix(val, radix: int, prefix: str) -> str:
    if is_js_number(val):
        f = float(val)
        if math.isfinite(f) and f.is_integer() and f >= 0:
            return prefix + _to_base(int(f), radix)
    return stringify_number(val)


def _number_to_exponential(val) -> str:
    f = float(val)
    if f == 0:
        return "0e+0"
    neg = f < 0
    ax = abs(f)
    s = repr(ax)
    if "e" in s or "E" in s:
        mant, exp_p = s.lower().split("e")
        exp10 = int(exp_p)
    else:
        mant, exp10 = s, 0
    digits = mant.replace(".", "")
    first = 0
    while first < len(digits) and digits[first] == "0":
        first += 1
    dot_pos = (mant.index(".") if "." in mant else len(mant))
    dp = dot_pos + exp10 - first
    sig = digits[first:].rstrip("0") or "0"
    e = dp - 1
    m = sig if len(sig) == 1 else sig[0] + "." + sig[1:]
    return ("-" if neg else "") + m + "e" + ("+" if e >= 0 else "-") + str(abs(e))


def _style_type(style: str | None) -> str:
    return {
        None: "PLAIN", "": "PLAIN", "'": "QUOTE_SINGLE", '"': "QUOTE_DOUBLE",
        "|": "BLOCK_LITERAL", ">": "BLOCK_FOLDED",
    }.get(style, "PLAIN")


def _float_min_fraction_digits(source: object, node_tag: str | None) -> int:
    """core float.resolve（yaml 2.9.1 dist/schema/float.js:35-41）写入的 ``minFractionDigits``。

    源含 ``.`` 且末字符为 ``0`` 时为 ``len(source) - dot - 1``；仅在 float 标签（隐式 float 或
    显式 ``!!float``）下生效。
    """
    if not isinstance(source, str):
        return 0
    dot = source.find(".")
    if dot == -1 or not source.endswith("0"):
        return 0
    if node_tag is not None and node_tag != "tag:yaml.org,2002:float":
        return 0
    return len(source) - dot - 1


def _pad_fraction(s: str, min_fraction_digits: int) -> str:
    """``stringifyNumber.js:10-23`` 的补尾零（``/^-?\\d/`` 且不含 ``e`` 才应用）。"""
    if "e" in s or "E" in s or not re.match(r"^-?\d", s):
        return s
    i = s.find(".")
    if i == -1:
        i = len(s)
        s += "."
    pad = min_fraction_digits - (len(s) - i - 1)
    return s + ("0" * pad) if pad > 0 else s


class _FlowCtx:
    __slots__ = (
        "indent", "implicit_key", "in_flow", "indent_at_start", "line_width",
        "flow_collection_padding", "indent_step", "anchors_str",
    )

    def __init__(self):
        self.indent = ""
        self.implicit_key = False
        self.in_flow = True
        self.indent_at_start: int | None = None
        self.line_width = 80
        self.flow_collection_padding = " "
        self.indent_step = "  "
        self.anchors_str: set[str] = set()

    def copy(self) -> "_FlowCtx":
        c = _FlowCtx()
        c.indent = self.indent
        c.implicit_key = self.implicit_key
        c.in_flow = self.in_flow
        c.indent_at_start = self.indent_at_start
        c.line_width = self.line_width
        c.flow_collection_padding = self.flow_collection_padding
        c.indent_step = self.indent_step
        c.anchors_str = self.anchors_str
        return c


def _ast_child_stringify(n: _Node, ctx: _FlowCtx) -> str:
    if n.kind == "alias":
        src = "*" + str(n.alias_name)
        if n.alias_name not in ctx.anchors_str:
            raise _Unsafe("Unresolved alias in key stringify")
        return (src + " ") if ctx.implicit_key else src

    str_val = _ast_node_str(n, ctx)
    props = []
    if n.anchor:
        props.append("&" + n.anchor)
    tag = n.node_tag
    if tag:
        props.append(_tag_string(tag, n.tags_map))
    if not props:
        return str_val
    p = " ".join(props)
    if n.kind == "scalar" or (str_val and str_val[0] in "{["):
        return p + " " + str_val
    return p + "\n" + ctx.indent + str_val


def _ast_node_str(n: _Node, ctx: _FlowCtx) -> str:
    if n.kind == "scalar":
        val = n.resolved_scalar
        if isinstance(val, (_NonPlain, _MergeVal)):
            raise _Unsafe("Non-scalar tag value inside collection key")
        source = n.source
        tag = n.node_tag
        use_string = use_bool = use_null = False
        num_mode = None
        if tag is None or tag == "!":
            if val is None:
                use_null = True
            elif type(val) is bool:
                use_bool = True
            elif is_js_number(val):
                # getTagObject（stringify.js:50-68）按 scalar.format 优先匹配 tag（compose-scalar.js:250-251
                # 在隐式解析命中 test 时同样写入 format），故 OCT/HEX/EXP 对隐式标量同样生效
                num_mode = {"OCT": "oct", "HEX": "hex", "EXP": "exp"}.get(n.tag_fmt, "num")
            else:
                use_string = True
        elif tag == "tag:yaml.org,2002:str":
            use_string = True
        elif tag == "tag:yaml.org,2002:bool":
            use_bool = True
        elif tag == "tag:yaml.org,2002:null":
            use_null = True
        elif tag == "tag:yaml.org,2002:int":
            num_mode = "oct" if n.tag_fmt == "OCT" else ("hex" if n.tag_fmt == "HEX" else "num")
        elif tag == "tag:yaml.org,2002:float":
            num_mode = "exp" if n.tag_fmt == "EXP" else "num"
        else:
            use_string = True

        if use_string:
            return stringify_string(
                str(val), ctx.implicit_key, ctx.in_flow, ctx.indent,
                typ=_style_type(n.style), indent_at_start=ctx.indent_at_start, line_width=ctx.line_width,
            )
        if use_null:
            if isinstance(source, str) and NULL_RE.search(source):
                return source
            return "null"
        if use_bool:
            if isinstance(source, str) and BOOL_RE.search(source):
                sv = source[0] in ("t", "T")
                if bool(val) == sv:
                    return source
            return "true" if val else "false"
        if num_mode == "oct":
            return _int_stringify_radix(val, 8, "0o")
        if num_mode == "hex":
            return _int_stringify_radix(val, 16, "0x")
        if num_mode == "exp":
            f = float(val)  # type: ignore[arg-type]
            return _number_to_exponential(f) if math.isfinite(f) else stringify_number(val)
        s = stringify_number(val)
        mfd = _float_min_fraction_digits(n.source, n.node_tag)
        if mfd > 0:
            s = _pad_fraction(s, mfd)
        return s

    if n.kind == "alias":
        return _ast_child_stringify(n, ctx)

    # 集合以 flow 模式输出（``key.toString(strCtx)`` 中 ``strCtx.inFlow = true``）
    is_seq = (n.kind == "seq")
    flow_chars = ("[", "]") if is_seq else ("{", "}")
    item_indent = ((ctx.indent or "") + "  ") if is_seq else (ctx.indent or "")
    item_indent += ctx.indent_step
    item_ctx = ctx.copy()
    item_ctx.indent = item_indent
    item_ctx.in_flow = True
    item_ctx.indent_at_start = None

    items_ast = n.items
    lines: list[str] = []
    req_newline = False
    lines_at_value = 0
    for i in range(len(items_ast)):
        if is_seq:
            s = _ast_child_stringify(items_ast[i], item_ctx)
        else:
            k, v = items_ast[i]
            s = _ast_pair_stringify(k, v, item_ctx)
        if "\n" in s or len(lines) > lines_at_value:
            req_newline = True
        if i < len(items_ast) - 1:
            s += ","
        lines.append(s)
        lines_at_value = len(lines)

    start, end = flow_chars
    if not lines:
        return start + end
    fc_padding = ctx.flow_collection_padding
    if not req_newline:
        length = sum(utf16_length(line) + 2 for line in lines) + 2
        req_newline = ctx.line_width > 0 and length > ctx.line_width
    if req_newline:
        out = start
        for line in lines:
            out += ("\n" + ctx.indent_step + ctx.indent + line) if line else "\n"
        return out + "\n" + ctx.indent + end
    return start + fc_padding + " ".join(lines) + fc_padding + end


def _ast_pair_stringify(k: _Node, v: _Node, ctx: _FlowCtx) -> str:
    explicit_key = (k.kind in ("seq", "map")) or (k.kind == "scalar" and _style_type(k.style) in ("BLOCK_FOLDED", "BLOCK_LITERAL"))
    pctx = ctx.copy()
    pctx.indent = ctx.indent + ctx.indent_step
    pctx.implicit_key = not explicit_key

    key_str = _ast_child_stringify(k, pctx)
    if not explicit_key and not ctx.in_flow and utf16_length(key_str) > 1024:
        explicit_key = True

    # stringifyPair.js:195-200：流上下文中值节点为 null 的 Pair（resolve-flow-collection.js:144-148 /
    # resolveBlockMap.js:105，见 _ValuelessScalarEvent）提前返回键串，不输出 ': ' 与值。
    if ctx.in_flow and v is not None and v.ts_valueless:
        if key_str == "":
            return "?"
        return f"? {key_str}" if explicit_key else key_str

    vctx = pctx.copy()
    vctx.implicit_key = False
    if not explicit_key:
        vctx.indent_at_start = utf16_length(key_str) + 1

    str_k = f"? {key_str}\n{ctx.indent}:" if explicit_key else f"{key_str}:"
    value_str = _ast_child_stringify(v, vctx)
    ws = "" if (value_str == "" or value_str.startswith("\n")) else " "
    return str_k + ws + value_str


# ---------------------------------------------------------------- toJS 与别名预算


class _JsCtx:
    def __init__(self, alias_targets: dict[_Node, _Node | None]):
        self.anchors: dict[_Node, dict] = {}
        self.alias_targets = alias_targets


def _get_alias_count(node: _Node, ctx: _JsCtx) -> int:
    """``yaml/dist/nodes/Alias.js`` ``getAliasCount``（集合取子项最大值而非求和）。"""
    if node.kind == "alias":
        src = ctx.alias_targets.get(node)
        entry = ctx.anchors.get(src) if src is not None else None
        return (entry["count"] * entry["aliasCount"]) if entry is not None else 0
    if node.kind == "seq":
        count = 0
        for item in node.items:
            c = _get_alias_count(item, ctx)
            if c > count:
                count = c
        return count
    if node.kind == "map":
        count = 0
        for k, v in node.items:
            kc = _get_alias_count(k, ctx)
            vc = _get_alias_count(v, ctx) if v is not None else 0
            c = max(kc, vc)
            if c > count:
                count = c
        return count
    return 1


def _to_js(n: _Node | None, ctx: _JsCtx):
    if n is None:
        return None
    if n.kind == "scalar":
        if n.anchor:
            data = {"aliasCount": 0, "count": 1, "res": _UNSET}
            ctx.anchors[n] = data
            val = n.resolved_scalar
            data["res"] = val
            return val
        return n.resolved_scalar

    if n.kind == "alias":
        found = ctx.alias_targets.get(n)
        if found is None:
            raise _Unsafe(f"Unresolved alias: {n.alias_name}")
        if found not in ctx.anchors:
            _to_js(found, ctx)
        data = ctx.anchors.get(found)
        if data is None or data["res"] is _UNSET:
            raise _Unsafe("Alias anchor was not resolved")
        data["count"] += 1
        if data["aliasCount"] == 0:
            data["aliasCount"] = _get_alias_count(found, ctx)
        if data["count"] * data["aliasCount"] > 32:
            raise _Unsafe("Excessive alias count indicates a resource exhaustion attack")
        return data["res"]

    if n.kind == "seq":
        data = None
        if n.anchor:
            data = {"aliasCount": 0, "count": 1, "res": _UNSET}
            ctx.anchors[n] = data
        arr: list = []
        if data is not None:
            data["res"] = arr
        if n.pairs_mode:
            for k_node, v_node in n.pairs_items:
                d: dict = {}
                _add_pair_to_js_map(ctx, d, k_node, v_node)
                arr.append(d)
        else:
            for item in n.items:
                arr.append(_to_js(item, ctx))
        return arr

    data = None
    if n.anchor:
        data = {"aliasCount": 0, "count": 1, "res": _UNSET}
        ctx.anchors[n] = data
    d = {}
    if data is not None:
        data["res"] = d
    for k_node, v_node in n.items:
        _add_pair_to_js_map(ctx, d, k_node, v_node)
    return d


def _js_to_property_key(js_k) -> str:
    if isinstance(js_k, str):
        return js_k
    if js_k is None:
        return "null"
    if type(js_k) is bool:
        return "true" if js_k else "false"
    if is_js_number(js_k):
        return js_number_to_string(js_k)
    if isinstance(js_k, list):
        return ",".join("" if x is None else _js_to_property_key(x) for x in js_k)
    return "[object Object]"


def _merge_value_into(ctx: _JsCtx, out_map: dict, value_node) -> None:
    src_node = value_node
    if src_node is not None and src_node.kind == "alias":
        src_node = ctx.alias_targets.get(src_node)
    if src_node is None:
        raise _Unsafe("Merge sources must be maps or map aliases")
    if src_node.kind == "map":
        pairs = src_node.items
    elif src_node.kind == "seq":
        for item in src_node.items:
            it = item
            if it.kind == "alias":
                it = ctx.alias_targets.get(it)
            if it is None or it.kind != "map":
                raise _Unsafe("Merge sources must be maps or map aliases")
            _merge_value_into(ctx, out_map, it)
        return
    else:
        raise _Unsafe("Merge sources must be maps or map aliases")
    for k_node, v_node in pairs:
        js_k = _to_js(k_node, ctx)
        val = _to_js(v_node, ctx) if v_node is not None else None
        prop_key = _js_to_property_key(js_k)
        if prop_key not in out_map:
            out_map[prop_key] = val


def _stringify_key(key_node: _Node, js_key, ctx: _JsCtx) -> str:
    """``addPairToJSMap.js`` ``stringifyKey``。"""
    if js_key is None:
        return ""
    if type(js_key) is bool:
        return "true" if js_key else "false"
    if is_js_number(js_key):
        return js_number_to_string(js_key)
    if isinstance(js_key, str):
        return js_key
    str_ctx = _FlowCtx()
    str_ctx.in_flow = True
    str_ctx.indent = ""
    str_ctx.implicit_key = False
    str_ctx.line_width = 80
    str_ctx.anchors_str = {n.anchor for n in ctx.anchors if n.anchor}
    if key_node.kind == "alias":
        if key_node.alias_name not in str_ctx.anchors_str:
            raise _Unsafe("Unresolved alias in stringifyKey")
        return "*" + str(key_node.alias_name)
    if key_node.kind in ("seq", "map"):
        return _ast_node_str(key_node, str_ctx)
    raise _Unsafe("Non-stringifiable key object")


def _add_pair_to_js_map(ctx: _JsCtx, out_map: dict, k_node: _Node, v_node) -> None:
    if k_node.kind == "scalar" and k_node.is_merge_key:
        _merge_value_into(ctx, out_map, v_node)
        return
    js_key = _to_js(k_node, ctx)
    string_key = _stringify_key(k_node, js_key, ctx)
    js_value = _to_js(v_node, ctx) if v_node is not None else None
    # Python dict 赋值覆盖已有键值且保持首次插入位置（与 JS defineProperty/map[k]=v 一致）；
    # '__proto__' 等键后续由 snapshot 的 DISALLOWED 拒绝（安全，无原型污染）。
    out_map[string_key] = js_value


def _is_implicit_empty_scalar(n: _Node) -> bool:
    """``process_empty_scalar`` 产出的隐式空标量：不对应源码中的独立非空节点内容。"""
    return n.kind == "scalar" and (n.value or "") == "" and n.start_idx == n.end_idx


def _line_leading_tab_spaces(source: str, pos: int) -> int | None:
    """``pos`` 紧前的行首空白全为 ``' '``/``'\\t'`` 且含 tab 时返回首个 tab 前的空格数（``tab.indent``），否则返回 ``None``。"""
    ls = max(source.rfind("\n", 0, pos), source.rfind("\r", 0, pos)) + 1
    seg = source[ls:pos]
    if seg and "\t" in seg and all(c in " \t" for c in seg):
        return len(seg) - len(seg.lstrip(" "))
    return None


def _node_indent_column(source: str, idx: int) -> int:
    ls = max(source.rfind("\n", 0, idx), source.rfind("\r", 0, idx)) + 1
    return idx - ls


def _prev_ws_has_tab(source: str, idx: int) -> bool:
    """``idx`` 紧前的同行空白串是否含 tab（npm pushSpaces(true) 把 ``[' \\t']*`` 合并为单个 space token，
    该 token 直接位于首个 props token 之前）。"""
    k = idx - 1
    has_tab = False
    while k >= 0 and source[k] in " \t":
        if source[k] == "\t":
            has_tab = True
        k -= 1
    return has_tab


def _validate_tab_indent(root: _Node, source: str) -> None:
    """``yaml/dist/compose/resolve-props.js`` 的行首 tab 缩进守卫（对应 ``TAB_AS_INDENT`` 进入 ``document.errors`` -> ``standard-files.ts:100`` INVALID）。

    只作用于首个文档 AST 的节点，且**只拒绝、不放宽**任何既有守卫：
    - ``resolve-props.js:129-133`` 末段检查：块映射值/块序列项/文档根的 ``next`` 为 ``block-map``/``block-seq`` 时行首 tab 报错；
      否则在换行后 ``tab.indent <= parentIndent``（首个 tab 前空格数不大于所在块集合缩进列）时报错；
    - ``resolve-props.js:129-133`` 末段的块序列项同行形态：``-`` 之后同行 tab 空白串后跟嵌套的
      ``block-seq``/``block-map`` 值 token（``next?.type`` 条件不依赖 atNewline 与 tab.indent）；
    - ``resolve-props.js:26-31,33-41``：行首 tab 后同行直接跟 anchor/tag props 时报错（文档根 ``next`` 为 flow collection 时按
      ``resolve-props.js:37-39`` ``indicator !== 'doc-start' || next?.type !== 'flow-collection'`` 条件豁免）；
    - ``resolve-props.js:26-31`` in-loop 的块序列项形态：``-`` 同行后的 tab 空白串紧邻 anchor/tag props
      （``seq-item-ind`` 使 ``atNewline`` 恒为真，props 即为 start tokens 内 tab 之后的首个 token）；
    - ``resolve-props.js:26-31`` in-loop 的显式键形态：``?`` 同行后的 tab 空白串紧邻 anchor/tag props
      （``explicit-key-ind`` 同使 ``atNewline`` 恒为真；``?`` 后空键的 key 为隐式空标量，此检查须先于
      隐式空标量跳过执行，因为报错点只取决于 props token 与 tab 的相邻性）。
    """
    stack = [(root, "doc", 0)]
    while stack:
        n, role, pind = stack.pop()
        # resolve-props.js:26-31 in-loop TAB_AS_INDENT 的显式键形态（'? \t&x [1]'、'? \t&x'）。
        # explicit-key-ind 与 seq-item-ind 同使 atNewline 恒为真（resolve-props.js:99-100），anchor/tag
        # 进入 item.start（parser.js blockMap :558-566；标量/流集合/alias 经 startBlockValue/pop 成为
        # it.key，不入 start），tab 记录后 start 内首个后随 token 为 props 即报错。'? \t&x' 的 key 为
        # process_empty_scalar 隐式空标量，但 PyYAML 事件 start_mark 仍取首个 props token 位置，
        # 与 in-loop 报错点（props token 相邻性）一致，故先于隐式空标量跳过执行。alias 节点无 props
        # token（'*' 经 startBlockValue 入 it.key，resolve-props 的 start 内无 tab 后随 token），排除。
        if (
            role == "map-key"
            and n is not None
            and n.kind != "alias"
            and (n.anchor is not None or n.raw_tag is not None)
            and _prev_ws_has_tab(source, n.start_idx)
        ):
            raise _Unsafe("TAB_AS_INDENT")
        if n is None or _is_implicit_empty_scalar(n):
            continue
        tcol = _line_leading_tab_spaces(source, n.start_idx)
        if tcol is not None and n.kind != "alias":
            is_block_coll = n.kind in ("map", "seq") and not n.flow
            # resolve-props.js:37-39：文档根（role=='doc'）且 next 为 flow-collection 时 tab 不记录，
            # :129-133 的 tab.indent<=parentIndent 检查对该 token 永不触发（仅块集合/标量 next 报错）。
            if (
                role in ("doc", "map-value", "seq-item")
                and not (role == "doc" and n.flow)
                and (is_block_coll or tcol <= pind)
            ):
                raise _Unsafe("TAB_AS_INDENT")
            if (n.anchor is not None or n.raw_tag is not None) and not (role == "doc" and n.flow):
                raise _Unsafe("TAB_AS_INDENT")
        # resolve-props.js:26-31 in-loop TAB_AS_INDENT 的块序列项形态：'-' 之后同行 tab 空白串
        # 紧邻 anchor/tag props（如 '- \t&x [1]'、'- \t!!seq [1]'）。seq-item-ind 使 atNewline 恒为真
        # （resolve-props.js:98 与 startOnNewline），故 tab 记录后 start tokens 内首个后随 token 为
        # props 即报错；map-value 同行形态 atNewline 为假（'a: \t&x [1]' 两端一致 SUCCEEDED），
        # 换行后 props 落行首的形态由上方 tcol 检查覆盖，均不入此分支。文档根流集合形态由
        # :37-39 豁免（tab 不记录），被 `role == "seq-item"` 与流集合豁免双重限定排除。
        # props 起点即节点 start_idx（PyYAML 事件 start_mark 取首个 anchor/tag token 位置）。
        if (
            role == "seq-item"
            and n.kind != "alias"
            and (n.anchor is not None or n.raw_tag is not None)
            and _prev_ws_has_tab(source, n.start_idx)
        ):
            raise _Unsafe("TAB_AS_INDENT")
        # resolve-props.js:129-133 尾查的块序列项同行形态（'- \t- a'、'- \t- &x a'、'- \tb: c'）：
        # item 值为嵌套块集合时嵌套 block-seq/block-map token 成为该 item resolveProps 的 next
        # （parser.js blockSequence :748-758 以 this.indent!==seq.indent 分流进 startBlockValue，
        # pop 时成为 item value），尾查 next?.type==='block-seq'/'block-map' 条件无条件成立，
        # 不依赖 atNewline 与 tab.indent。嵌套块集合节点（PyYAML 事件 start_mark 取首个 '-'/'?'/
        # 键 token 位置）之前的同行空白串即 pushSpaces(true) 合并的单个 space token（'-' 后
        # [' \t']*，lexer.js parseBlockStart :310-317）。流集合 next（'- \t[b]'，TS :129-133 不触发）
        # 与标量 next（'- \ta'）保持 SUCCEEDED；tab 串在换行前结束的形态（'- \t\n  - a'）由
        # :26-31 的 newline 清空语义覆盖，_prev_ws_has_tab 不跨行（'\n' 非 ' \t'）。
        if (
            role == "seq-item"
            and n.kind in ("seq", "map")
            and not n.flow
            and _prev_ws_has_tab(source, n.start_idx)
        ):
            raise _Unsafe("TAB_AS_INDENT")

        if n.kind == "map" and not n.flow:
            fk_pos = next(
                (k.start_idx for k, _ in n.items if (k.value or "") != "" or k.start_idx != k.end_idx),
                n.start_idx,
            )
            col = _node_indent_column(source, fk_pos)
            for k_node, v_node in reversed(n.items):
                stack.append((k_node, "map-key", col))
                if v_node is not None:
                    stack.append((v_node, "map-value", col))
        elif n.kind == "seq" and not n.flow:
            col = _node_indent_column(source, n.start_idx)
            for ch in reversed(n.items):
                stack.append((ch, "seq-item", col))


def parse_yaml_value(source: str):
    """解析 + ``toJS`` + ``snapshot``（对应 ``standard-files.ts:95-103`` 的 ``try`` 内逻辑）。"""
    with _recursion_headroom(12000):
        root = _build_ast(source)
        if root is None:
            # 空流（如 '' 或无文档的空白流）：composer forceDoc 产出 contents=null 的空文档
            return snapshot(None)
        _validate_ast(root, source)
        _validate_tab_indent(root, source)
        order = _preorder(root)
        alias_targets: dict[_Node, _Node | None] = {}
        last_anchor: dict[str, _Node] = {}
        for n in order:
            if n.kind == "alias":
                alias_targets[n] = last_anchor.get(n.alias_name)
            if n.anchor:
                last_anchor[n.anchor] = n
        data = _to_js(root, _JsCtx(alias_targets))
        return snapshot(data)


def parse_yaml_source(source: object):
    """``standard-files.ts`` ``readYaml``：非字符串或超 UTF-8 字节先判 UNKNOWN / SIZE，其余解析错误为 INVALID。"""
    if not is_type_instance(source, str):
        return unknown_outcome()
    if utf8_byte_length(source) > LIMIT:  # type: ignore[arg-type]
        return invalid_outcome(True)
    try:
        return ok_outcome(parse_yaml_value(source))  # type: ignore[arg-type]
    except LimitExceeded:
        return invalid_outcome(True)
    except Exception:
        return invalid_outcome(False)
