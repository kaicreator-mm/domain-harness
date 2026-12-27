"""M01 线协议（移植 ``packages/domain-harness/src/model-wire.ts``，行号以 TS 基线 7775242a 为准）。

全部为模块级实现细节，经包 ``__init__`` 以**非根导出**形式提供（W03 消费模型提案来源校验、
D04 读取编解码合同；见包 docstring 的内部清单）：

- ``capture_profile(profile)`` —— ``model-wire.ts:40-56``：校验并冻结 profile 副本；
  ``endpoint`` 规范化为 WHATWG ``URL.href`` 口径（小写 scheme/host、去默认端口、
  RFC 3986 去点段、空路径补 ``/``；主机解析按 Node v22.23.3 ``new URL`` 实测口径——
  本文件下半部 ``_percent_decode_host`` / ``_domain_to_ascii`` / ``_host_to_ascii`` /
  ``_normalize_url`` 及生成数据模块 ``_uts46_table.py``，差异穷举差分验证见
  ``tests/model/host_diff/``）。拒绝码 ``MODEL_INVALID_PROFILE`` /
  ``MODEL_INVALID_ENDPOINT`` / ``MODEL_INVALID_LIMIT``（经 ``base.invalid`` 抛
  ``ModelJsonError``，``name == "Error"``、自有可枚举字段为空）。
- ``count(value, max)`` —— ``:39``：安全整数边界（布尔不是数）。
- ``prepare(profile, request, run_id, scope_id, stamp)`` —— ``:61-124``：逐片段
  ``debit``（UTF-8 字节）后入列，anthropic 先扣 ``system``；返回
  ``{body, prefix, tools, output, outputLimit, usedIds[, check]}``。``body`` /
  ``prefix`` 为 JS ``JSON.stringify`` 口径的字节精确字符串（键序 = 构造顺序、
  非 ASCII 不转义）。
- ``usage(profile, value)`` —— ``:126-139``：openai 读
  ``prompt_tokens``/``completion_tokens``/``total_tokens``；anthropic 读
  ``input_tokens``/``output_tokens`` 且仅当 ``cache_creation_input_tokens`` /
  ``cache_read_input_tokens`` 三个字段都在场才相加 input；``total`` 与
  ``input+output`` 不一致 → ``MODEL_USAGE_INVALID``。
- ``decode(profile, data, prepared, request_id, attempt, observed)`` —— ``:141-178``：
  双协议响应解码；返回 ``{"turn": ModelTurn, "wire": <回放助手消息>}``。
- ``unavailable`` —— ``:6``。
- 计划租约与提案登记（``:8-36``）：``begin_model_plan`` / ``end_model_plan`` /
  ``model_plan`` / ``register_model_json`` / ``is_model_json`` / ``consume_model_json`` /
  ``consumed_model_origin``。三张登记表（TS ``WeakMap``）在 Python 里以 ``id()`` 为键、
  登记项持有被键对象的**强引用**（杜绝 id 复用），清理经由可弱引用宿主的
  ``weakref.finalize``；**绝不以值相等为键**。
- ``turns`` —— ``:8``：已接纳轮次登记表（profile/runId/scopeId/wire/stamp/prefix），
  ``prepare`` 的续接校验按对象身份 + 五字段全等判定（``:97-98``）。
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_right
from collections.abc import Callable
from types import MappingProxyType
from typing import Any
from urllib.parse import urlsplit
from weakref import finalize, ref as ref_of

from domain_harness.base import (
    ModelJsonError,
    array,
    invalid,
    is_safe_integer,
    object as as_object,
    parse_json,
    schema as make_schema,
    snapshot_json,
    str_value,
)
from domain_harness.base._sentinel import UNDEFINED, is_undefined
from domain_harness.session._runtime import json_stringify

from ._contract import ModelTurn

MAX_SAFE_INTEGER = 2**53 - 1
_TOOL_NAME_PATTERN = re.compile(r"[a-zA-Z0-9_-]+")
_LOOPBACK_HOSTS = ("127.0.0.1", "[::1]", "localhost")
_HTTP_DEFAULT_PORTS = {("http", 80), ("https", 443)}
# ECMAScript WhiteSpace + LineTerminator（ECMA-262）：与 Python str.strip() 默认集合不同——
# JS 不去 U+0085（NEL）与 U+001C-U+001F，但去 U+FEFF。各模块私有，不跨模块导入。
JS_TRIM_CHARS = (
    chr(0x0009) + chr(0x000A) + chr(0x000B) + chr(0x000C) + chr(0x000D) + chr(0x0020) + chr(0x00A0) + chr(0x1680)
    + chr(0x2000) + chr(0x2001) + chr(0x2002) + chr(0x2003) + chr(0x2004) + chr(0x2005) + chr(0x2006)
    + chr(0x2007) + chr(0x2008) + chr(0x2009) + chr(0x200A) + chr(0x2028) + chr(0x2029) + chr(0x202F)
    + chr(0x205F) + chr(0x3000) + chr(0xFEFF)
)

unavailable: MappingProxyType = MappingProxyType({"input": None, "output": None, "total": None, "kind": "unavailable"})
"""TS ``Object.freeze``：调用方不可原地改动全局 ``unavailable``。"""


def _text(v: object, max: int = 1024) -> str:
    """``model-wire.ts:38``：``str`` 通过后再要求非空白，否则 ``MODEL_INVALID_REQUEST``。

    TS ``s.trim()`` 的空白集合是 ECMAScript 定义（见 ``JS_TRIM_CHARS``），不能用
    ``str.strip()`` 默认集合替代：U+FEFF 在 JS 里是空白（BOM-only 文本判空），而
    U+0085 与 U+001C-U+001F 在 JS 里**不是**空白（NEL-only 文本非空）。
    长度上限由 ``str_value`` 按 UTF-16 码元计量（``base.utf16_length``）。
    """
    s = str_value(v, max)
    if not s.strip(JS_TRIM_CHARS):
        invalid("MODEL_INVALID_REQUEST")
    return s


def count(v: object, max: int = 2147483647) -> Any:
    """``model-wire.ts:39``：``typeof v === 'number' && Number.isSafeInteger && 0<=v<=max``。

    TV 线码把数还原为 float；JS 的 ``typeof 0.0 === 'number'`` 且 ``0.0 === 0``，
    所以整数性交由 ``is_safe_integer``（base 的 ``Number.isSafeInteger`` 等价物）判定，
    布尔仍被排除。返回值按 JS 语义保持原值（int/float 在 TV 编码下不可区分）。
    """
    if isinstance(v, bool) or not is_safe_integer(v):
        invalid("MODEL_INVALID_LIMIT")
    if v < 0 or v > max:
        invalid("MODEL_INVALID_LIMIT")
    return v


# ---------------------------------------------------------------- WHATWG URL href 口径

# WHATWG basic URL parser 第一步（URL Standard §"basic URL parser"）：去除整串首尾的
# C0 控制字符与空格（U+0000–U+0020，两端）。CPython 的 urlsplit 只 lstrip 尾部不剥
# （源码注释 "Only lstrip url as some applications rely on preserving trailing space"），
# 必须显式处理（先于 TAB/LF/CR 的整串删除；那三个本就在此集合内）。
_C0_SPACE_ENDS = re.compile(r"^[\x00-\x20]+|[\x00-\x20]+$")


def _strip_c0_space_ends(text: str) -> str:
    return _C0_SPACE_ENDS.sub("", text)


def _percent_encode_query(value: str, special: bool) -> str:
    """URL Standard §"percent-encode by serialization point" 的 query percent-encode set：
    C0 集合（U+0000–U+001F 与 > U+007E）+ U+0020 + ``" # < >``，special scheme 额外编码
    ``'``；已有 ``%`` 序列原样保留；孤立代理码点以 U+FFFD 编码。
    """
    extra = "'#" if special else "#"
    out: list[str] = []
    for ch in value:
        cp = ord(ch)
        if cp <= 0x20 or cp >= 0x7F or ch in '"<>' or ch in extra:
            out.extend(f"%{b:02X}" for b in _utf8_percent_bytes(ch))
        else:
            out.append(ch)
    return "".join(out)


def _percent_encode_fragment(value: str) -> str:
    """URL Standard §"percent-encode by serialization point" 的 fragment percent-encode
    set：C0 集合 + U+0020 + ``" < > ` ``；已有 ``%`` 序列原样保留；孤立代理码点以
    U+FFFD 编码。
    """
    out: list[str] = []
    for ch in value:
        cp = ord(ch)
        if cp <= 0x20 or cp >= 0x7F or ch in '"<>`':
            out.extend(f"%{b:02X}" for b in _utf8_percent_bytes(ch))
        else:
            out.append(ch)
    return "".join(out)


def _is_single_dot(buffer: str) -> bool:
    """URL Standard §"path state"：单点段 = ``.`` 或 ``%2e``（大小写不敏感）。"""
    return buffer.lower() in (".", "%2e")


def _is_double_dot(buffer: str) -> bool:
    """URL Standard §"path state"：双点段 = ``..`` / ``.%2e`` / ``%2e.`` / ``%2e%2e``
    （大小写不敏感）。``%2e%2e%2e``、``%252e``、``%2e%2F`` 不在集合内（Node 实测一致）。
    """
    return buffer.lower() in ("..", ".%2e", "%2e.", "%2e%2e")


def _shorten_path(segments: list[str]) -> None:
    """URL Standard §"shorten a url's path"（Node v22.23.3 实测口径）：弹掉最后一段；
    空段列表不动（``/..//v1/…`` → ``//v1/…``、``//../v1/…`` → ``/v1/…`` 均由此得到）。
    """
    if segments:
        segments.pop()


def _utf8_percent_bytes(s: str) -> bytes:
    """UTF-8 字节（WHATWG 序列化语义）：孤立代理码点替换为 U+FFFD 再编码（Python 的
    ``errors="replace"`` 会给出 ``?``，与 Node 的 ``%EF%BF%BD`` 不同，须显式处理）。"""
    try:
        return s.encode("utf-8")
    except UnicodeEncodeError:
        out = bytearray()
        for ch in s:
            try:
                out += ch.encode("utf-8")
            except UnicodeEncodeError:
                out += "�".encode("utf-8")
        return out


def _percent_encode_path_segment(segment: str) -> str:
    """URL Standard §"percent-encode by serialization point" 的 path percent-encode set
    （Node v22.23.3 实测）：编码 U+0000–U+0020、U+007F 及以上（非 ASCII 按 UTF-8、
    大写十六进制）与 ``"`` ``<`` ``>`` `` ` `` ``{`` ``}``；``^ | ' [ ]`` 与已有 ``%``
    序列（合法或非法）原样保留；孤立代理码点按 WHATWG 以 U+FFFD 编码。
    """
    out: list[str] = []
    for ch in segment:
        cp = ord(ch)
        if cp <= 0x20 or cp >= 0x7F or ch in '"<>`{}':
            out.extend(f"%{b:02X}" for b in _utf8_percent_bytes(ch))
        else:
            out.append(ch)
    return "".join(out)


# path_signature 位（ada `path_signature_table`，Node v22.23.3 vendored，逐字节一致）：
# 1 = 需要按 path percent-encode set 编码；2 = 反斜杠；4 = '.'；8 = '%'。
_PATH_SIG_ENCODE = 1
_PATH_SIG_BACKSLASH = 2
_PATH_SIG_DOT = 4
_PATH_SIG_PERCENT = 8
_PATH_SIG_NEEDS_ENCODE_EXTRA = frozenset('"#<>?`{}')


def _path_signature(content: str) -> int:
    """ada `path_signature`：路径内容中出现过的特征位（非 ASCII 按 UTF-8 字节 ≥ 0x80，
    等价于 > U+007E → 需要编码）。"""
    acc = 0
    for ch in content:
        cp = ord(ch)
        if cp <= 0x20 or cp > 0x7E or chr(cp) in _PATH_SIG_NEEDS_ENCODE_EXTRA:
            acc |= _PATH_SIG_ENCODE
        elif cp == 0x25:
            acc |= _PATH_SIG_PERCENT
        elif cp == 0x2E:
            acc |= _PATH_SIG_DOT
        elif cp == 0x5C:
            acc |= _PATH_SIG_BACKSLASH
    return acc


def _serialize_path_fast(content: str) -> str:
    """ada `parse_prepared_path` fast 分支（路径只含 '.'、无 % / 反斜杠 / 待编码字符）：
    字面 ``.`` / ``..`` 段处理。注意两处 Node 实测怪癖都按源码保真：EOF 双点段且
    path 以 ``/`` 结尾时直接返回（不再缩短）；EOF 双点段且 path 为空时返回 ``/``。
    """
    path = ""
    prev = 0
    while True:
        loc = content.find("/", prev)
        if loc == -1:
            view = content[prev:]
            if view == "..":
                if path == "":
                    return "/"
                if path.endswith("/"):
                    return path
                return path[: path.rfind("/") + 1]
            path += "/"
            if view != ".":
                path += view
            return path
        view = content[prev:loc]
        prev = loc + 1
        if view == "..":
            slash = path.rfind("/")
            if slash != -1:
                path = path[:slash]
        elif view != ".":
            path += "/"
            path += view


def _serialize_path_slow(content: str) -> str:
    """ada `parse_prepared_path` slow 分支（路径含 % 或待编码字符）：逐段先按
    path percent-encode set 序列化，再在**编码后的段**上做点段判定（``%2e`` 写法
    参与；编码不会把别的字符变成 ``%2e``）。EOF 双点段 = 缩短后补 ``/``；EOF 单点段
    = 补 ``/``。
    """
    path = ""
    rest = content
    while True:
        loc = rest.find("/")
        if loc == -1:
            view, final = rest, True
        else:
            view, rest, final = rest[:loc], rest[loc + 1:], False
        buf = _percent_encode_path_segment(view)
        if _is_double_dot(buf):
            slash = path.rfind("/")
            if slash != -1:
                path = path[:slash]
            if final:  # special scheme：shorten 结果为真或 special 恒为真 → 补 '/'
                path += "/"
        elif _is_single_dot(buf) and final:
            path += "/"
        elif not _is_single_dot(buf):
            path += "/"
            path += buf
        if final:
            return path


def _serialize_path(path: str) -> str:
    """special scheme 的 path 序列化 = Node v22.23.3 内置 ada `parse_prepared_path` 的
    等价实现（按其源码逐行移植，含 **trivial path 捷径** 这个 Node 特有怪癖：路径含
    '.' 但首个 ``/.`` 后面既不是串尾也不是 ``.``/``/`` 时，整条路径**原样保留**、完全
    不做点段处理——``//.|/a/.`` → ``//.|/a/.``、``/0/.a2[/v1/..`` → 原样，与 Node
    实测一致）。入参是 authority 终结 ``/`` 之后的路径内容。
    """
    acc = _path_signature(path)
    if acc == 0:
        return "/" + path
    if acc == _PATH_SIG_DOT and not path.startswith("."):
        slashdot = path.find("/.")
        if slashdot == -1:
            return "/" + path
        nxt = slashdot + 2
        if not (nxt == len(path) or path[nxt] == "." or path[nxt] == "/"):
            return "/" + path
    if acc & (_PATH_SIG_ENCODE | _PATH_SIG_BACKSLASH | _PATH_SIG_PERCENT) == 0:
        return _serialize_path_fast(path)
    return _serialize_path_slow(path)


# WHATWG「禁止的域名码点」（URL spec §forbidden domain code point）：C0 控制字符 + 空格、
# `#` `/` `:` `<` `>` `?` `@` `[` `\` `]` `^` `|`、`%`、U+007F。注意 `"` 不在表内
# （WHATWG 允许 `https://a"b/`，实测 Node 一致）。
_FORBIDDEN_DOMAIN_CPS = frozenset(chr(c) for c in range(0x21)) | frozenset('#/:<>?@[\\]^|%') | frozenset(chr(0x7F))
_HEX_DIGITS = frozenset("0123456789ABCDEFabcdef")
_OCTAL_DIGITS = frozenset("01234567")
_ASCII_DIGITS = frozenset("0123456789")


def _percent_decode_host(host: str) -> str | None:
    """WHATWG host percent-decoding：严格 UTF-8 + 禁止字符集，失败返回 ``None``。

    WHATWG 对非法 ``%`` 序列按字面保留再由禁止码点检查拒绝（含字面 ``%``），与本实现
    「解码即失败」的结果相同（``a%25b`` / ``a%zz`` 两端都拒绝）。
    """
    out = bytearray()
    index = 0
    while index < len(host):
        ch = host[index]
        if ch == "%":
            hexpart = host[index + 1:index + 3]
            if len(hexpart) != 2 or any(c not in _HEX_DIGITS for c in hexpart):
                return None
            out.append(int(hexpart, 16))
            index += 3
        else:
            try:
                out.extend(ch.encode("utf-8"))
            except UnicodeEncodeError:
                return None
            index += 1
    try:
        decoded = out.decode("utf-8")
    except UnicodeDecodeError:
        return None
    if any(c in _FORBIDDEN_DOMAIN_CPS for c in decoded):
        return None
    return decoded


def _ipv4_number(piece: str) -> int | None:
    """WHATWG IPv4 number 解析（URL spec §2.4.4 现行文本）：空 → 失败；``0x``/``0X`` →
    十六进制（去前缀后为空 → 0）；否则以 ``0`` 开头 → 八进制（``09`` 非八进制 → 失败）；
    其余按十进制。非法返回 ``None``。
    """
    if piece == "":
        return None
    if piece.startswith("0x") or piece.startswith("0X"):
        body = piece[2:]
        if any(c not in _HEX_DIGITS for c in body):
            return None
        return int(body, 16) if body else 0
    if piece.startswith("0") and len(piece) > 1:
        if any(c not in _OCTAL_DIGITS for c in piece):
            return None
        return int(piece, 8)
    if any(c not in _ASCII_DIGITS for c in piece):
        return None
    return int(piece, 10)


def _ends_in_number(host: str) -> bool:
    """WHATWG ends-in-number 检查（domain-to-ASCII 之后）：末段全 ASCII 数字，或末段
    是一个合法 IPv4 number（``0x`` 属后者）。``09`` 走前一条 → IPv4 解析失败 → 主机失败。
    """
    parts = host.split(".")
    if parts and parts[-1] == "" and len(parts) > 1:
        parts.pop()
    if not parts:
        return False
    last = parts[-1]
    if last and all(c in _ASCII_DIGITS for c in last):
        return True
    return _ipv4_number(last) is not None


def _parse_ipv4(host: str) -> str | None:
    """WHATWG IPv4 解析（URL spec §3.5）；失败返回 ``None``。"""
    parts = host.split(".")
    if parts and parts[-1] == "" and len(parts) > 1:
        parts.pop()
    if len(parts) > 4:
        return None
    numbers: list[int] = []
    for piece in parts:
        n = _ipv4_number(piece)
        if n is None:
            return None
        numbers.append(n)
    if any(n > 255 for n in numbers[:-1]):
        return None
    last = numbers[-1]
    if last >= 256 ** (5 - len(numbers)):
        return None
    if len(numbers) == 1:
        # n=1：piece 本身就是 32 位地址，不乘幂
        value = last
    else:
        value = numbers[0]
        for n in numbers[1:-1]:
            value = value * 256 + n
        value = value * (256 ** (5 - len(numbers))) + last
    if value > 0xFFFFFFFF:
        return None
    return ".".join(str((value >> shift) & 0xFF) for shift in (24, 16, 8, 0))


def _parse_ipv6(text: str) -> str | None:
    """WHATWG IPv6 解析与压缩序列化（Node 实测：IPv4 映射段仍以十六进制组输出，无点分）。"""
    if "%" in text:
        return None
    if text.count("::") > 1:
        return None
    left_text, sep, right_text = text.partition("::")
    has_compression = sep == "::"
    left = left_text.split(":") if left_text != "" else []
    right = right_text.split(":") if right_text != "" else []
    if not has_compression and len(left) != 8:
        return None
    if has_compression and len(left) + len(right) > 7:
        return None
    tail_groups: list[int] = []
    if right and "." in right[-1]:
        ipv4 = _parse_ipv4(right[-1])
        if ipv4 is None:
            return None
        octets = [int(x) for x in ipv4.split(".")]
        right = right[:-1] + [f"{octets[0] * 256 + octets[1]:x}", f"{octets[2] * 256 + octets[3]:x}"]
    for pieces in (left, right):
        for piece in pieces:
            if piece == "" or len(piece) > 4 or any(c not in _HEX_DIGITS for c in piece):
                return None
    groups: list[int] = [int(piece, 16) for piece in left]
    for piece in right:
        tail_groups.append(int(piece, 16))
    if has_compression:
        groups.extend([0] * (8 - len(groups) - len(tail_groups)))
    groups.extend(tail_groups)
    if len(groups) != 8:
        return None
    # 序列化：小写十六进制去前导零；最长零段（>= 2）压缩为 ::
    best_start, best_len = -1, 0
    run_start, run_len = -1, 0
    for i, g in enumerate(groups):
        if g == 0:
            if run_start == -1:
                run_start = i
            run_len = i - run_start + 1
            if run_len > best_len:
                best_start, best_len = run_start, run_len
        else:
            run_start, run_len = -1, 0
    if best_len >= 2:
        head = ":".join(f"{g:x}" for g in groups[:best_start])
        tail_part = ":".join(f"{g:x}" for g in groups[best_start + best_len:])
        if tail_part:
            return head + "::" + tail_part
        return head + "::"
    return ":".join(f"{g:x}" for g in groups)


# ---------------------------------------------------------------- domain-to-ASCII（Node v22.23.3 实测口径）

from ._uts46_table import (
    _ADA_BIDI_CLASS_OVERRIDES,
    _ADA_BIDI_NONE_RANGES,
    _ADA_COMBINING_FIRST_RANGES,
    _ADA_JOINING_D_RANGES,
    _ADA_JOINING_L_RANGES,
    _ADA_JOINING_R_RANGES,
    _ADA_VIRAMA_RANGES,
    _UTS46_DISALLOWED_RANGES,
    _UTS46_IGNORE_RANGES,
)

_JOINER_ZWNJ = 0x200C
_JOINER_ZWJ = 0x200D
_JOINER_CPS = frozenset({_JOINER_ZWNJ, _JOINER_ZWJ})
# UTS46 非过渡处理与「NFKC+casefold+NFC」近似之间的固定偏差（对照 Node v22.23.3 实测，
# generate_tables.py 已对全部 1,112,024 个探针码点逐一验证映射一致）：
#   ß 保持 ß（casefold 会折成 ss；只有 ẞ U+1E9E 经 casefold 自然映射为 ss）
#   ς 保持 ς（非过渡模式保留词尾 σ；过渡模式才折成 σ）
#   。 U+3002 与 ｡ U+FF61 映射为标签分隔符 '.'（U+FF0E 由 NFKC 自然得到）
_UTS46_MAP_OVERRIDES = {0x00DF: "\u00DF", 0x03C2: "\u03C2", 0x3002: ".", 0xFF61: "."}


def _range_lookup(ranges: tuple) -> tuple[list[int], list[int]]:
    starts = [lo for lo, _ in ranges]
    ends = [hi for _, hi in ranges]
    return starts, ends


def _contains(ranges_lookup: tuple[list[int], list[int]], cp: int) -> bool:
    starts, ends = ranges_lookup
    index = bisect_right(starts, cp) - 1
    return index >= 0 and cp <= ends[index]


_UTS46_IGNORE = _range_lookup(_UTS46_IGNORE_RANGES)
_UTS46_DISALLOWED = _range_lookup(_UTS46_DISALLOWED_RANGES)
_ADA_COMBINING_FIRST = _range_lookup(_ADA_COMBINING_FIRST_RANGES)
_ADA_VIRAMA = _range_lookup(_ADA_VIRAMA_RANGES)
_ADA_BIDI_NONE = _range_lookup(_ADA_BIDI_NONE_RANGES)


def _joining_set(*range_tables: tuple) -> frozenset[int]:
    out: set[int] = set()
    for ranges in range_tables:
        for lo, hi in ranges:
            out.update(range(lo, hi + 1))
    return frozenset(out)


# RFC 5892 Appendix A 的 Joining_Type 数据取 Node v22.23.3 内置 ada 原表（D 与 L 可前接
# ZWNJ，R 与 D 可后接；ZWJ 仅在 virama 前缀下接受）。
_JOINING_LD = _joining_set(_ADA_JOINING_L_RANGES, _ADA_JOINING_D_RANGES)
_JOINING_RD = _joining_set(_ADA_JOINING_R_RANGES, _ADA_JOINING_D_RANGES)

_LTR_ALLOWED = frozenset({"L", "EN", "ES", "CS", "ET", "ON", "BN", "NSM"})
_RTL_STRONG = frozenset({"R", "AL", "AN"})  # ada 的 is_rtl_label：标签含 R/AL/AN 即 RTL 标签
_RTL_ALLOWED = frozenset({"R", "AL", "AN", "EN", "ES", "CS", "ET", "ON", "BN", "NSM"})
_RTL_END = frozenset({"R", "AL", "AN", "EN"})


def _uts46_map(text: str) -> str | None:
    """UTS46 map 步骤的近似实现；出现 disallowed 码点返回 ``None``。

    逐码点：ignored → 删除（生成的 ``_UTS46_IGNORE_RANGES``）；disallowed 残余表或
    C*/Z* 通用类（ZWJ/ZWNJ 除外，交给 ContextJ 检查）→ 失败；其余按覆盖表 /
    ``NFC(NFKC(c).casefold())`` 映射。之后调用方再对整个域做一次 NFC。
    """
    out: list[str] = []
    for ch in text:
        cp = ord(ch)
        if _contains(_UTS46_IGNORE, cp):
            continue
        if _contains(_UTS46_DISALLOWED, cp):
            return None
        if cp not in _JOINER_CPS:
            category = unicodedata.category(ch)
            if category[0] in ("C", "Z"):
                return None
        mapped = _UTS46_MAP_OVERRIDES.get(cp)
        if mapped is None:
            mapped = unicodedata.normalize("NFC", unicodedata.normalize("NFKC", ch).casefold())
        out.append(mapped)
    return "".join(out)


def _uts46_label_valid(label: str) -> bool:
    """Node v22.23.3 内置 ada ``is_label_valid`` 的等价实现（按其源码逐行移植）。

    步骤（顺序即 ada 的失败/短路顺序）：首字符不得为组合标记（ada 的 combining 表）；
    ContextJ（U+200C/U+200D，virama 前缀短路返回 True）；最后是 RFC 5893 Bidi 规则的
    ada 版本——注意两处与 RFC 原文不同且按 Node 实测保真的怪癖：(1) LTR 分支的循环
    **不含**最后一个非 NSM 字符，其行内的「结尾必须是 L/EN」检查为死代码，等效于
    「R/AL/AN 只允许出现在标签末尾」；(2) 含 R/AL/AN 的标签在首字符不是 L 时一律按
    RTL 规则评估（AN/ON 等开头的标签也走 RTL 分支）。
    """
    if label == "":
        return True
    if _contains(_ADA_COMBINING_FIRST, ord(label[0])):
        return False
    # ContextJ（Node deps/ada validity.cpp：首个 joiner 命中即返回整标签的结论）
    for i, ch in enumerate(label):
        cp = ord(ch)
        if cp == _JOINER_ZWNJ:
            if i > 0 and _contains(_ADA_VIRAMA, ord(label[i - 1])):
                return True
            if i == 0 or i + 1 >= len(label):
                return False
            before = any(ord(c) in _JOINING_LD for c in label[:i])
            after = any(ord(c) in _JOINING_RD for c in label[i + 1:])
            return before and after
        if cp == _JOINER_ZWJ:
            if i > 0 and _contains(_ADA_VIRAMA, ord(label[i - 1])):
                return True
            return False
    # Bidi（RFC 5893 的 ada 版本；只对含 R/AL/AN 的标签生效）
    classes = [_bidi_class(c) for c in label]
    if not (set(classes) & _RTL_STRONG):
        return True
    last_non_nsm = None
    for i, d in enumerate(classes):
        if d != "NSM":
            last_non_nsm = i
    if last_non_nsm is None:
        return False
    if classes[0] == "L":
        # LTR：循环 [0, last_non_nsm)，不含末位——ada 源码如此（行内的末位检查永假）。
        for d in classes[:last_non_nsm]:
            if d not in _LTR_ALLOWED:
                return False
        return True
    for i in range(last_non_nsm + 1):
        d = classes[i]
        if d == "EN":
            if _has_an(classes, i):
                return False
        elif d == "AN":
            if _has_en(classes, i):
                return False
        if d not in _RTL_ALLOWED:
            return False
        if i == last_non_nsm and d not in _RTL_END:
            return False
    return True


_BIDI_NONE = "NONE"


def _bidi_class(ch: str) -> str:
    """ada 的 Bidi 方向查询：内置表（Unicode 13.0 快照）优先——表外的已赋值码点按
    ``direction::NONE`` 处理（RTL/LTR 允许集都不含 NONE，标签在该处被拒），七个覆盖项
    以 ada 为准；其余码点用 ``unicodedata.bidirectional``。
    """
    cp = ord(ch)
    ada = _ADA_BIDI_CLASS_OVERRIDES.get(cp)
    if ada is not None:
        return ada
    if _contains(_ADA_BIDI_NONE, cp):
        return _BIDI_NONE
    return unicodedata.bidirectional(ch)


def _has_an(classes: list[str], upto: int) -> bool:
    return any(d == "AN" for d in classes[:upto])


def _has_en(classes: list[str], upto: int) -> bool:
    return any(d == "EN" for d in classes[:upto])


_PUNY_DIGITS = {c: i for i, c in enumerate("abcdefghijklmnopqrstuvwxyz0123456789")}
_PUNY_BASE = 36
_PUNY_TMIN = 1
_PUNY_TMAX = 26
_PUNY_SKEW = 38
_PUNY_DAMP = 700
_PUNY_INITIAL_BIAS = 72
_PUNY_INITIAL_N = 128
_INT32_MAX = 0x7FFFFFFF


def _puny_adapt(delta: int, count: int, firsttime: bool) -> int:
    delta = delta // _PUNY_DAMP if firsttime else delta // 2
    delta += delta // count
    k = 0
    while delta > ((_PUNY_BASE - _PUNY_TMIN) * _PUNY_TMAX) // 2:
        delta //= _PUNY_BASE - _PUNY_TMIN
        k += _PUNY_BASE
    return k + (((_PUNY_BASE - _PUNY_TMIN + 1) * delta) // (delta + _PUNY_SKEW))


def _punycode_decode(segment: str) -> str | None:
    """Node v22.23.3 内置 ada ``punycode_to_utf32`` 的等价实现（RFC 3492 严格解码）。

    基本部分为最后一个 ``-`` 之前的内容；溢出、非法数字或解码出 < U+0080 的扩展字符
    （ada 的 ``n < 0x80`` 检查）均返回 ``None``。
    """
    out: list[int] = []
    pos = segment.rfind("-")
    if pos != -1:
        for ch in segment[:pos]:
            if ord(ch) >= 0x80:
                return None
            out.append(ord(ch))
        segment = segment[pos + 1:]
    n = _PUNY_INITIAL_N
    i = 0
    bias = _PUNY_INITIAL_BIAS
    written = len(out)
    index = 0
    while index < len(segment):
        oldi = i
        w = 1
        k = _PUNY_BASE
        while True:
            if index >= len(segment):
                return None
            digit = _PUNY_DIGITS.get(segment[index], -1)
            index += 1
            if digit < 0:
                return None
            if digit > (_INT32_MAX - i) // w:
                return None
            i += digit * w
            if k <= bias:
                t = _PUNY_TMIN
            elif k >= bias + _PUNY_TMAX:
                t = _PUNY_TMAX
            else:
                t = k - bias
            if digit < t:
                break
            if w > _INT32_MAX // (_PUNY_BASE - t):
                return None
            w *= _PUNY_BASE - t
            k += _PUNY_BASE
        bias = _puny_adapt(i - oldi, written + 1, oldi == 0)
        if i // (written + 1) > _INT32_MAX - n:
            return None
        n += i // (written + 1)
        i %= written + 1
        if n < 0x80:
            return None
        out.insert(i, n)
        written += 1
        i += 1
    return "".join(chr(c) for c in out)


def _validate_ace_label(label: str) -> bool:
    """``xn--`` 标签校验（ada 的 ACE 分支）：punycode 解码 → 映射稳定性 → NFC 稳定性 →
    非空 → 对解码结果做与普通标签相同的有效性检查。任何一步失败即 ``False``。
    """
    decoded = _punycode_decode(label[4:])
    if decoded is None:
        return False
    mapped = _uts46_map(decoded)
    if mapped is None or mapped != decoded:
        return False
    if unicodedata.normalize("NFC", mapped) != decoded:
        return False
    if decoded == "":
        return False
    return _uts46_label_valid(decoded)


def _domain_to_ascii(decoded: str) -> str | None:
    """WHATWG domain-to-ASCII（Node v22.23.3 内置 ada ``to_ascii`` 的等价实现）。

    纯 ASCII 域只做小写化与 ``xn--`` 校验（ada 的 ASCII 快路径）；非 ASCII 域先整域
    UTS46 映射 + NFC，再逐标签处理：``xn--`` 标签走 ACE 校验，纯 ASCII 标签原样保留
    （不校验），其余标签先过 ``_uts46_label_valid`` 再 punycode 编码。
    """
    out_labels: list[str] = []
    if decoded.isascii():
        mapped_domain = decoded.lower()
        for label in mapped_domain.split("."):
            if label.startswith("xn--") and not _validate_ace_label(label):
                return None
            out_labels.append(label)
        return ".".join(out_labels)
    mapped_domain = _uts46_map(decoded)
    if mapped_domain is None:
        return None
    mapped_domain = unicodedata.normalize("NFC", mapped_domain)
    for label in mapped_domain.split("."):
        if label == "":
            out_labels.append("")
        elif label.startswith("xn--"):
            if not label.isascii() or not _validate_ace_label(label):
                return None
            out_labels.append(label)
        elif label.isascii():
            out_labels.append(label)
        else:
            if not _uts46_label_valid(label):
                return None
            try:
                out_labels.append("xn--" + label.encode("punycode").decode("ascii"))
            except (UnicodeError, ValueError):
                return None
    return ".".join(out_labels)


def _host_to_ascii(host: str, is_ipv6: bool) -> str | None:
    """WHATWG host 解析主干：IPv6 / 百分号解码 → domain-to-ASCII → ends-in-number →
    IPv4；任何一步失败都返回 ``None``（不存在「保留原样」兜底）。
    """
    if is_ipv6:
        return _parse_ipv6(host)
    decoded = _percent_decode_host(host)
    if decoded is None or decoded == "":
        return None
    ascii_domain = _domain_to_ascii(decoded)
    if ascii_domain is None or ascii_domain == "":
        # 整域映射为空（如仅含软连字符）：special scheme 的空主机按 Node 失败处理。
        return None
    if _ends_in_number(ascii_domain):
        return _parse_ipv4(ascii_domain)
    return ascii_domain


_SPECIAL_SCHEMES = frozenset({"ftp", "file", "http", "https", "ws", "wss"})
_SCHEME_PREFIX = re.compile(r"[A-Za-z][A-Za-z0-9+\-.]*:")


def _normalize_url(text: str) -> dict[str, Any] | None:
    """复现 ``new URL(input)`` 的全部规范化；解析失败返回 ``None``。

    步骤：整串首尾 C0/空格剥离（WHATWG basic URL parser 第一步；urlsplit 只 lstrip）→
    删除 TAB / LF / CR → special scheme（http / https 等）下 ``\\`` 等同 ``/`` →
    scheme 之后的 ``/`` ``\\`` 连串按 special-authority-ignore-slashes 折叠为 ``//``
    （``https:///x`` → 主机 ``x``；无 ``//`` 的 ``https:x`` Node 同样把 ``x`` 当主机）。
    主机名取自原始 ``netloc``（大小写保留）—— ``urlsplit`` 的 ``hostname`` 属性会先
    做 Unicode 小写化，会把 ``ς`` 错误折叠成 ``σ``（Node 的 UTS46 非过渡映射保留
    ``ς``），因此不能使用。path 按 ``_serialize_path`` 处理（点段 + percent-encode）；
    query / fragment 按出现与否原样保留空标记（``…completions?`` 的 href 带 ``?``，
    Node 实测一致——``u.search === ''`` 在 captureProfile 的门里为假值可通过）。
    """
    try:
        stripped = _strip_c0_space_ends(text)
        stripped = stripped.replace("\t", "").replace("\n", "").replace("\r", "")
        scheme_match = _SCHEME_PREFIX.match(stripped)
        scheme = scheme_match.group(0)[:-1].lower() if scheme_match else ""
        is_special = scheme in _SPECIAL_SCHEMES
        if scheme_match and is_special:
            stripped = stripped.replace("\\", "/")
            rest = stripped[scheme_match.end():].lstrip("/")
            stripped = stripped[:scheme_match.end()] + "//" + rest
        if scheme_match:
            # query / fragment 的「空标记是否存在」要从原串判断（urlsplit 的空 query 与
            # 无 query 都是 ''，但 href 必须区分：Node 对 '…?' 保留 '?'）。
            after_scheme = stripped[scheme_match.end() + (2 if is_special else 0):]
            question = after_scheme.find("?")
            hash_pos = after_scheme.find("#")
            has_query = question != -1 and (hash_pos == -1 or question < hash_pos)
            has_fragment = hash_pos != -1
        else:
            has_query = has_fragment = False
        parts = urlsplit(stripped)
        scheme = parts.scheme.lower()
        if scheme == "" or not parts.netloc:
            return None
        port = parts.port  # 端口越界/非法在 WHATWG 构造即抛错
        hostinfo = parts.netloc.rpartition("@")[2]
        if hostinfo.startswith("["):
            is_ipv6 = True
            host_raw = hostinfo[1:].partition("]")[0]
        else:
            is_ipv6 = False
            host_raw = hostinfo.partition(":")[0]
        if is_ipv6:
            host = _parse_ipv6(host_raw)
            if host is None:
                return None
            host_display = "[" + host + "]"
        else:
            host = _host_to_ascii(host_raw, False)
            if host is None:
                return None
            host_display = host
        netloc = host_display if port is None or (scheme, port) in _HTTP_DEFAULT_PORTS else f"{host_display}:{port}"
        if is_special:
            # ada `parse_prepared_path` 的入参是 authority 终结 '/' 之后的路径内容。
            path = _serialize_path(parts.path[1:] if parts.path.startswith("/") else parts.path)
        else:
            # 非 special scheme（captureProfile 一律拒绝， href 不可达）：opaque path 不做
            # 点段处理，按 WHATWG 原样保留。
            path = parts.path
        href = f"{scheme}://{netloc}{path}"
        if has_query:
            href += "?" + _percent_encode_query(parts.query, is_special)
        if has_fragment:
            href += "#" + _percent_encode_fragment(parts.fragment)
        return {"scheme": scheme, "host_display": host_display, "port": port, "path": path, "href": href}
    except ValueError:
        return None


def _href_or_none(text: str) -> str | None:
    """复现 ``new URL(input).href`` 在本合同子集上的输出；等价于 TS 构造抛错时返回 ``None``。"""
    normalized = _normalize_url(text)
    return None if normalized is None else normalized["href"]


def capture_profile(p: Any) -> MappingProxyType:
    """``model-wire.ts:40-56``：校验并返回冻结副本（``endpoint`` 为规范化 href）。"""
    if not isinstance(p, dict) or not callable(p.get("credential")):
        invalid("MODEL_INVALID_PROFILE")
    if "boundInputTokens" in p and not is_undefined(p["boundInputTokens"]):
        invalid("MODEL_INVALID_PROFILE")
    _text(p.get("id"), 128)
    _text(p.get("model"), 256)
    thinking = p.get("thinking", UNDEFINED)
    if not is_undefined(thinking) and thinking != "disabled":
        invalid("MODEL_INVALID_PROFILE")
    endpoint_value = p.get("endpoint")
    if not isinstance(endpoint_value, str):
        invalid("MODEL_INVALID_ENDPOINT")
    # TS:44 new URL(input) 构造失败 -> MODEL_INVALID_ENDPOINT
    normalized = _normalize_url(endpoint_value)
    if normalized is None:
        invalid("MODEL_INVALID_ENDPOINT")
    href = normalized["href"]
    scheme = normalized["scheme"]
    host_display = normalized["host_display"]
    # TS:46 用户名/密码/fragment/query（urlsplit 的 username/password 为空串/None 时均不触发）
    if urlsplit(endpoint_value).username or urlsplit(endpoint_value).password or urlsplit(endpoint_value).fragment or urlsplit(endpoint_value).query:
        invalid("MODEL_INVALID_ENDPOINT")
    if scheme == "https":
        pass
    elif scheme == "http":
        if host_display not in _LOOPBACK_HOSTS:
            invalid("MODEL_INVALID_ENDPOINT")
    else:
        invalid("MODEL_INVALID_ENDPOINT")
    protocol = p.get("protocol")
    # TS:48 `u.pathname.endsWith(...)` 在规范化后的 pathname 上判断（不是原始串）：
    # 尾随空格/C0 已剥离、点段已折叠，且不包含空 query/fragment 的 ``?``/``#`` 标记。
    if protocol == "openai-chat":
        # TS:48 path 后缀 + tokenField 二选一 + 禁 anthropicVersion
        if not normalized["path"].endswith("/chat/completions"):
            invalid("MODEL_INVALID_PROFILE")
        token_field = p.get("tokenField", UNDEFINED)
        if is_undefined(token_field) or token_field not in ("max_tokens", "max_completion_tokens"):
            invalid("MODEL_INVALID_PROFILE")
        if "anthropicVersion" in p and not is_undefined(p["anthropicVersion"]):
            invalid("MODEL_INVALID_PROFILE")
    elif protocol == "anthropic-messages":
        # TS:50 path 后缀 + 日期形 anthropicVersion 必填 + 禁 tokenField
        if not normalized["path"].endswith("/messages"):
            invalid("MODEL_INVALID_PROFILE")
        version = p.get("anthropicVersion")
        if is_undefined(version) or not isinstance(version, str) or re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", version) is None:
            invalid("MODEL_INVALID_PROFILE")
        if "tokenField" in p and not is_undefined(p["tokenField"]):
            invalid("MODEL_INVALID_PROFILE")
    else:
        invalid("MODEL_INVALID_PROFILE")
    features = p.get("features")
    limits = p.get("limits")
    if not isinstance(features, dict):
        invalid("MODEL_INVALID_PROFILE")
    flags = (features.get("tools"), features.get("jsonSchema"), features.get("toolsWithJsonSchema"))
    if any(isinstance(flag, bool) is False for flag in flags):
        invalid("MODEL_INVALID_PROFILE")
    if flags[2] and (not flags[0] or not flags[1]):
        invalid("MODEL_INVALID_PROFILE")
    if not isinstance(limits, dict):
        # TS:52 ``l.requestBytes`` on undefined -> TypeError V8 message
        raise TypeError("Cannot read properties of undefined (reading requestBytes)")
    for checked in (
        count(limits.get("requestBytes"), 1048576),
        count(limits.get("responseBytes"), 1048576),
        count(limits.get("maxOutputTokens")),
        count(limits.get("timeoutMs")),
    ):
        if checked < 1:
            invalid("MODEL_INVALID_LIMIT")
    frozen = dict(p)
    frozen["endpoint"] = href
    return MappingProxyType({
        **frozen,
        "features": MappingProxyType(dict(features)),
        "limits": MappingProxyType(dict(limits)),
    })


# ---------------------------------------------------------------- 登记：turns / planning / proposals

class _TurnRegistry:
    """TS ``const turns = new WeakMap<ModelTurn, AcceptedTurn>()``（model-wire.ts:8）。

    以 ``id(turn)`` 为键；可弱引用的 ``ModelTurn`` dataclass 通过 ``weakref.finalize``
    在轮次对象被回收时自动弹出条目（与 TS WeakMap 语义一致）。不可弱引用的对象（如
    测试里的普通 dict）沿用强引用 + 进程级存活的保守策略。
    """

    def __init__(self) -> None:
        self._entries: dict[int, tuple[Any, dict[str, Any]]] = {}

    def set(self, turn: Any, accepted: dict[str, Any]) -> None:
        stored = dict(accepted)
        stored.pop("turn", None)  # 去掉对键对象的强引用（弱引用生命线由 finalize 管理）
        try:
            ref = ref_of(turn)
            self._entries[id(turn)] = (ref, stored)
            finalize(turn, self._entries.pop, id(turn))
        except TypeError:
            # 不可弱引用（如测试里的普通 dict）：持强引用 + 进程级存活
            self._entries[id(turn)] = (turn, stored)

    def get(self, turn: Any) -> dict[str, Any] | None:
        entry = self._entries.get(id(turn))
        return None if entry is None else entry[1]

    def __len__(self) -> int:
        return len(self._entries)


turns = _TurnRegistry()


class _Plan:
    """TS ``Object.freeze({})`` 计划租约对象：仅以身份参与比较。"""


_planning: dict[int, tuple[_Plan, Any]] = {}


def begin_model_plan(root: Any) -> _Plan:
    """``model-wire.ts:12-15``：每根一个计划租约；重复 begin 抛 ``MODEL_PLAN_REENTRY``。"""
    key = id(root)
    if key in _planning:
        invalid("MODEL_PLAN_REENTRY")
    plan = _Plan()
    _planning[key] = (plan, root)
    try:
        finalize(root, _planning.pop, key)
    except TypeError:
        pass  # 不可弱引用的宿主（如测试里的空 dict）：条目随进程存活，强引用防 id 复用
    return plan


def end_model_plan(root: Any, plan: Any) -> None:
    """``model-wire.ts:16-18``：仅当给定 plan 就是该根的租约时才清除。"""
    key = id(root)
    entry = _planning.get(key)
    if entry is not None and entry[0] is plan:
        _planning.pop(key, None)


def model_plan(root: Any) -> Any:
    """``model-wire.ts:19``：当前租约（无则 ``undefined`` → ``None``）。"""
    entry = _planning.get(id(root))
    return None if entry is None else entry[0]


def _turn_field(turn: Any, name: str) -> Any:
    if isinstance(turn, dict):
        value = turn.get(name, UNDEFINED)
    else:
        value = getattr(turn, name, UNDEFINED)
    return None if is_undefined(value) else value


def _turn_calls(turn: Any) -> tuple:
    calls = _turn_field(turn, "calls")
    if is_undefined(calls) or calls is None:
        return ()
    return tuple(calls)


_proposals: dict[int, dict[str, Any]] = {}


def register_model_json(turn: Any, run_id: str, scope_id: str, plan: Any) -> None:
    """``model-wire.ts:20-22``：仅当 ``turn.json`` 是对象（dict/list）时登记提案。"""
    json_value = _turn_field(turn, "json")
    if not isinstance(json_value, (dict, list)):
        return
    _proposals[id(json_value)] = {
        "runId": run_id,
        "scopeId": scope_id,
        "plan": plan,
        "requestId": _turn_field(turn, "requestId"),
        "attempt": _turn_field(turn, "attempt"),
        "consumed": False,
        "_key": json_value,
    }
    try:
        finalize(turn, _proposals.pop, id(json_value))
    except TypeError:
        pass  # 不可弱引用的宿主：与 TS WeakMap 的生命周期差异已在 README 声明


def is_model_json(value: Any) -> bool:
    """``model-wire.ts:23-25``：对象身份判定；结构相等的副本不是已登记提案。"""
    return isinstance(value, (dict, list)) and id(value) in _proposals


def consume_model_json(value: Any, run_id: str, scope_id: str, plan: Any) -> bool:
    """``model-wire.ts:26-31``：runId/scopeId/plan 身份全部匹配且未消费才接纳一次。"""
    if not isinstance(value, (dict, list)):
        return False
    proof = _proposals.get(id(value))
    if proof is None or proof["consumed"] or proof["runId"] != run_id or proof["scopeId"] != scope_id or proof["plan"] is not plan:
        return False
    proof["consumed"] = True
    return True


def consumed_model_origin(value: Any) -> Any:
    """``model-wire.ts:32-36``：已消费提案的来源 {requestId, attempt}，否则 ``None``。"""
    if not isinstance(value, (dict, list)):
        return None
    proof = _proposals.get(id(value))
    if proof is None or not proof["consumed"]:
        return None
    return {"requestId": proof["requestId"], "attempt": proof["attempt"]}


# ---------------------------------------------------------------- prepare

def _debit_state(max: int) -> tuple[list[int], Callable[[Any], Any]]:
    """``model-wire.ts:65-67``：``left`` 与 ``debit``；先扣 UTF-8 字节再放行。"""
    left = [max]

    def debit(v: Any) -> Any:
        left[0] -= len(json_stringify(v).encode("utf-8"))
        if left[0] < 0:
            invalid("MODEL_BYTE_LIMIT")
        return v

    return left, debit


def prepare(p: Any, r: Any, run_id: str, scope_id: str, stamp: str) -> dict[str, Any]:
    """``model-wire.ts:61-124``：编码请求体并返回续接所需的 prepared 视图。"""
    max = p["limits"]["requestBytes"]
    if not isinstance(r, dict):
        invalid("MODEL_STRUCTURE_LIMIT")
    request_tools = r.get("tools")
    request_input = r.get("input")
    if not isinstance(request_tools, list) or not isinstance(request_input, list) or len(request_tools) > 256 or len(request_input) > 256:
        invalid("MODEL_STRUCTURE_LIMIT")
    left, debit = _debit_state(max)
    tools: dict[str, Callable[[Any], bool]] = {}
    descriptors: list[Any] = []
    system = str_value(r.get("system"), max)
    # 每个独立片段先扣累计字节，再放入请求数组，避免先构造巨大组合。
    if p["protocol"] == "anthropic-messages":
        debit(system)
    for t in request_tools:
        if not isinstance(t, dict):
            # TS:71-72 ``t.name`` on 非 dict -> str(undefined) -> MODEL_INVALID_JSON
            invalid("MODEL_INVALID_JSON")
        name = _text(t.get("name"), 64)
        if _TOOL_NAME_PATTERN.fullmatch(name) is None or name in tools:
            invalid("MODEL_INVALID_TOOL")
        s = snapshot_json(t.get("inputSchema"), left[0])
        tools[name] = make_schema(s, False)
        descriptor = (
            {"type": "function", "function": {"name": name, "description": _text(t.get("description"), max), "parameters": s}}
            if p["protocol"] == "openai-chat"
            else {"name": name, "description": _text(t.get("description"), max), "input_schema": s}
        )
        descriptors.append(debit(descriptor))
    if tools and not p["features"]["tools"]:
        invalid("MODEL_UNSUPPORTED_FEATURE")
    output = dict(r.get("output", UNDEFINED)) if isinstance(r.get("output", UNDEFINED), dict) else None
    if output is None or output.get("kind") not in ("text", "json"):
        invalid("MODEL_INVALID_REQUEST")
    check: Callable[[Any], bool] | None = None
    fmt: Any = None
    if output["kind"] == "json":
        strict = output.get("strict", UNDEFINED)
        if not isinstance(strict, bool):
            invalid("MODEL_INVALID_REQUEST")
        if strict:
            if not p["features"]["jsonSchema"] or (tools and not p["features"]["toolsWithJsonSchema"]):
                invalid("MODEL_UNSUPPORTED_FEATURE")
            s = snapshot_json(output.get("schema"), left[0])
            check = make_schema(s, True)
            fmt = (
                {"type": "json_schema", "json_schema": {"name": "result", "strict": True, "schema": s}}
                if p["protocol"] == "openai-chat"
                else {"format": {"type": "json_schema", "schema": s}}
            )
        elif p["protocol"] == "openai-chat":
            fmt = {"type": "json_object"}
        if fmt is not None:
            debit(fmt)
    messages: list[Any] = []
    used: set[str] = set()
    pending: list[Any] | None = None
    if p["protocol"] == "openai-chat" and system:
        messages.append(debit({"role": "system", "content": system}))
    for part in request_input:
        if not isinstance(part, dict):
            # TS:93 ``part.role`` on null/undefined -> TypeError V8 message
            raise TypeError(
                "Cannot read properties of " + ("null" if part is None else "undefined") + " (reading role)"
            )
        role = part.get("role")
        if role == "user":
            if pending is not None:
                invalid("MODEL_TOOL_CORRELATION")
            messages.append(debit({"role": "user", "content": str_value(part.get("text"), left[0])}))
        elif role == "assistant":
            if pending is not None:
                invalid("MODEL_TOOL_CORRELATION")
            turn = part.get("turn")
            accepted = turns.get(turn)
            if (
                accepted is None
                or accepted["profile"] is not p
                or accepted["runId"] != run_id
                or accepted["scopeId"] != scope_id
                or accepted["stamp"] != stamp
                or accepted["prefix"] != json_stringify({"system": system, "messages": messages})
            ):
                invalid("MODEL_FOREIGN_TURN")
            accepted_calls = _turn_calls(part["turn"])  # turn 即 WeakMap 键，同一对象
            for call in accepted_calls:
                call_id = call["id"]
                checker = tools.get(call["name"])
                if call_id in used or checker is None or checker(call.get("input")) is not True:
                    invalid("MODEL_TOOL_CORRELATION")
                used.add(call_id)
            messages.append(debit(accepted["wire"]))
            if accepted_calls:
                pending = list(accepted_calls)
        elif role == "tool-results":
            results_spec = part.get("results")
            if pending is None or not isinstance(results_spec, list) or len(results_spec) != len(pending):
                invalid("MODEL_TOOL_CORRELATION")
            results: list[Any] = []
            for index in range(len(pending)):
                result = results_spec[index]
                call = pending[index]
                if not isinstance(result, dict):
                    # TS:106 ``result.callId`` on null/非 dict -> TypeError V8 message
                    raise TypeError(
                        "Cannot read properties of " + ("null" if result is None else type(result).__name__) + " (reading callId)"
                    )
                if result.get("callId") != call["id"] or not isinstance(result.get("error"), bool):
                    invalid("MODEL_TOOL_CORRELATION")
                # TS:107 ``snapshotJson(result.value, left)``：缺 value 键读出 undefined，
                # ``snapshotJson(undefined)`` 抛 ``MODEL_INVALID_JSON``；显式 null 是合法
                # JSON 值被接受（CTRL-OBS-10，RV-M01-9）。``base.snapshot_json`` 对
                # ``UNDEFINED`` 哨兵走「非 list/dict → invalid()」同一路径，无需在调用点再判。
                value = snapshot_json(result.get("value", UNDEFINED), left[0])
                if p["protocol"] == "openai-chat":
                    messages.append(debit({"role": "tool", "tool_call_id": call["id"], "content": json_stringify({"value": value, "error": result["error"]})}))
                else:
                    results.append(debit({"type": "tool_result", "tool_use_id": call["id"], "content": json_stringify(value), "is_error": result["error"]}))
            if p["protocol"] == "anthropic-messages":
                messages.append({"role": "user", "content": results})
            pending = None
        else:
            invalid("MODEL_INVALID_REQUEST")
    if pending is not None or not request_input or (r.get("action") == "continue" and not any(x.get("role") == "assistant" for x in request_input)):
        invalid("MODEL_TOOL_CORRELATION")
    token_limit = count(r.get("maxOutputTokens"))
    if token_limit < 1 or token_limit > p["limits"]["maxOutputTokens"]:
        invalid("MODEL_OUTPUT_LIMIT")
    wire: dict[str, Any] = {"model": p["model"], "messages": messages}
    if descriptors:
        wire["tools"] = descriptors
    if p.get("thinking") == "disabled":
        wire["thinking"] = {"type": "disabled"}
    if p["protocol"] == "openai-chat":
        wire[p["tokenField"]] = token_limit
        if fmt is not None:
            wire["response_format"] = fmt
    else:
        wire["max_tokens"] = token_limit
        if system:
            wire["system"] = system
        if fmt is not None:
            wire["output_config"] = fmt
    body = json_stringify(snapshot_json(wire, max))
    if len(body.encode("utf-8")) > max:
        invalid("MODEL_BYTE_LIMIT")
    prepared: dict[str, Any] = {
        "body": body,
        "prefix": json_stringify({"system": system, "messages": messages}),
        "tools": tools,
        "output": output,
        "outputLimit": token_limit,
        "usedIds": used,
    }
    if check is not None:
        prepared["check"] = check
    return prepared


# ---------------------------------------------------------------- usage

def usage(p: Any, v: Any) -> dict[str, Any]:
    """``model-wire.ts:126-139``：协议化字段读取、cache 三字段全在才相加、总量一致性。"""
    if v is None or is_undefined(v):
        return dict(unavailable)
    u = as_object(v)

    def n(key: str) -> Any:
        raw = u.get(key, UNDEFINED)
        if is_undefined(raw):
            return None
        return count(raw, MAX_SAFE_INTEGER)

    protocol = p["protocol"]
    input_value = n("prompt_tokens" if protocol == "openai-chat" else "input_tokens")
    output_value = n("completion_tokens" if protocol == "openai-chat" else "output_tokens")
    total = n("total_tokens") if protocol == "openai-chat" else None
    if protocol == "anthropic-messages":
        cache_created = n("cache_creation_input_tokens")
        cache_read = n("cache_read_input_tokens")
        # 未确认缺失 cache 字段语义时不把部分输入报告冒充完整总量。
        if input_value is not None and cache_created is not None and cache_read is not None:
            input_value = count(input_value + cache_created + cache_read, MAX_SAFE_INTEGER)
        else:
            input_value = None
    if total is not None and ((input_value is not None and total < input_value) or (output_value is not None and total < output_value)):
        invalid("MODEL_USAGE_INVALID")
    if input_value is not None and output_value is not None:
        summed = count(input_value + output_value, MAX_SAFE_INTEGER)
        if total is not None and total != summed:
            invalid("MODEL_USAGE_INVALID")
        total = summed
    kind = "unavailable" if input_value is None and output_value is None and total is None else "observed"
    return {"input": input_value, "output": output_value, "total": total, "kind": kind}


# ---------------------------------------------------------------- decode

def decode(p: Any, data: Any, prepared: dict[str, Any], request_id: str, attempt: int, observed: Any) -> dict[str, Any]:
    """``model-wire.ts:141-178``：响应解码为 ``{"turn": ModelTurn, "wire": <回放消息>}``。"""
    o = as_object(data)
    calls: list[dict[str, Any]] = []
    ids: set[str] = set()
    content = ""
    used_ids = prepared["usedIds"]
    tool_checkers = prepared["tools"]

    def add(call_id: Any, name: Any, call_input: Any) -> None:
        i = _text(call_id, 128)
        n = _text(name, 64)
        checker = tool_checkers.get(n)
        if i in ids or i in used_ids or checker is None or checker(call_input) is not True or len(calls) >= 256:
            invalid("MODEL_TOOL_CORRELATION")
        ids.add(i)
        calls.append({"id": i, "name": n, "input": call_input})

    if p["protocol"] == "openai-chat":
        choices = array(o.get("choices", UNDEFINED))
        if len(choices) != 1:
            invalid("MODEL_INVALID_RESPONSE")
        choice = as_object(choices[0])
        message = as_object(choice.get("message", UNDEFINED))
        refusal = message.get("refusal", UNDEFINED)
        if not is_undefined(refusal) and refusal is not None and refusal != "":
            invalid("MODEL_REFUSED")
        role = message.get("role", UNDEFINED)
        if not is_undefined(role) and role != "assistant":
            invalid("MODEL_INVALID_RESPONSE")
        allowed = ("role", "content", "tool_calls", "refusal", "reasoning_content")
        if any(key not in allowed for key in message.keys()):
            invalid("MODEL_UNSUPPORTED_BLOCK")
        reasoning = message.get("reasoning_content", UNDEFINED)
        if not is_undefined(reasoning) and reasoning is not None and reasoning != "":
            invalid("MODEL_UNSUPPORTED_BLOCK")
        raw_content = message.get("content", UNDEFINED)
        content = "" if is_undefined(raw_content) or raw_content is None else str_value(raw_content)
        raw_calls = message.get("tool_calls", UNDEFINED)
        normalized: list[Any] = []
        if not is_undefined(raw_calls):
            tool_calls = array(raw_calls)
            for index, t in enumerate(tool_calls):
                c = as_object(t)
                f = as_object(c.get("function", UNDEFINED))
                # 某些兼容非流式响应携带序号；只接受与实际数组顺序一致的整数。
                c_type = c.get("type", UNDEFINED)
                c_index = c.get("index", UNDEFINED)
                if (
                    c_type != "function"
                    or any(key not in ("type", "id", "function", "index") for key in c.keys())
                    or (not is_undefined(c_index) and c_index != index)
                    or any(key not in ("name", "arguments") for key in f.keys())
                ):
                    invalid("MODEL_UNSUPPORTED_BLOCK")
                arguments = str_value(f.get("arguments", UNDEFINED))
                add(c.get("id", UNDEFINED), f.get("name", UNDEFINED), parse_json(arguments, p["limits"]["responseBytes"]))
                normalized.append({"id": c.get("id", UNDEFINED), "type": "function", "function": {"name": f.get("name", UNDEFINED), "arguments": arguments}})
        if not calls and not isinstance(message.get("content", UNDEFINED), str):
            invalid("MODEL_CONTENT_MISSING")
        finish_reason = choice.get("finish_reason", UNDEFINED)
        if finish_reason != ("tool_calls" if calls else "stop"):
            invalid("MODEL_FINISH_REJECTED")
        wire: Any = {"role": "assistant", "content": None if is_undefined(raw_content) or raw_content is None else raw_content}
        if normalized:
            wire["tool_calls"] = normalized
    else:
        blocks = array(o.get("content", UNDEFINED))
        for b in blocks:
            c = as_object(b)
            block_type = c.get("type", UNDEFINED)
            if block_type == "text":
                if any(key not in ("type", "text") for key in c.keys()):
                    invalid("MODEL_UNSUPPORTED_BLOCK")
                content += str_value(c.get("text", UNDEFINED))
            elif block_type == "tool_use":
                if any(key not in ("type", "id", "name", "input") for key in c.keys()):
                    invalid("MODEL_UNSUPPORTED_BLOCK")
                block_input = c.get("input", UNDEFINED)
                if is_undefined(block_input) or block_input is None:
                    invalid()
                add(c.get("id", UNDEFINED), c.get("name", UNDEFINED), block_input)
            else:
                invalid("MODEL_UNSUPPORTED_BLOCK")
        if not calls and not any(as_object(b).get("type") == "text" for b in blocks):
            invalid("MODEL_CONTENT_MISSING")
        stop_reason = o.get("stop_reason", UNDEFINED)
        if stop_reason != ("tool_use" if calls else "end_turn"):
            invalid("MODEL_FINISH_REJECTED")
        wire = {"role": "assistant", "content": blocks}
    output = prepared["output"]
    value: Any = UNDEFINED
    if output["kind"] == "json" and not calls:
        value = parse_json(content, p["limits"]["responseBytes"])
    if not is_undefined(value) and prepared.get("check") is not None and prepared["check"](value) is not True:
        invalid("MODEL_SCHEMA_MISMATCH")
    turn = ModelTurn(
        requestId=request_id,
        attempt=attempt,
        text=content,
        calls=tuple(calls),
        usage=observed,
        **({} if is_undefined(value) else {"json": value}),
    )
    return {"turn": turn, "wire": snapshot_json(wire, p["limits"]["responseBytes"])}
