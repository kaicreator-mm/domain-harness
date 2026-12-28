"""WHATWG 主机解析与 special-scheme 路径序列化的单一事实源（CTRL-OBS-9 第 (2) 项；RV-B07-4）。

移植 Node v22.23.3（内置 ada URL 解析器）的实测口径：percent-decoding、IPv4 number /
IPv4 / IPv6 解析与压缩序列化、UTS46 非过渡映射近似、ContextJ / RFC 5893 Bidi（ada 版）、
RFC 3492 punycode 解码与 ACE 标签校验、domain-to-ASCII 主干，以及 ada
`parse_prepared_path` 路径序列化（C2 差分证据后随迁，供 B07 请求目标与 M01 href 共用）。
原先只存在于 ``domain_harness.model._wire``（M01 endpoint 规范化），现整体迁入 http 供
B07 的 ``parse_endpoint`` 共用同一实现（``model/_wire.py`` 经本模块再导入既有名字）；
函数体与生成表 ``_uts46_table.py`` 逐字未改（函数级 AST 相等 + blob 相同，见 HYG3b C1
证据）。差异穷举差分验证见 ``tests/model/host_diff/``（三方穷举 0 分歧）。
"""
from __future__ import annotations

import unicodedata
from bisect import bisect_right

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


def _parse_embedded_ipv4(parts: tuple[str, str, str, str]) -> tuple[int, int, int, int] | None:
    """IPv6 内嵌 IPv4 的严格文法（HYG3b R2-1，Node v22.23.3 实测）：恰好 4 段、每段 1–3 位
    ASCII 十进制、无前导零（``0`` 本身可以）、≤ 255。不是主机解析那套 radix 形式——
    ``0x7f.1`` / ``022.1.2.3`` / ``01.2.3.4`` / 3 段 / 尾点 / 首点在这里全部拒绝。
    第一段（十六进制循环已读出的数字串）也按同一文法校验（``255`` 合法、``1234`` /
    ``256`` / ``01`` / ``00`` / ``a`` 非法）。
    """
    values: list[int] = []
    for part in parts:
        if part == "" or len(part) > 3 or any(c not in _ASCII_DIGITS for c in part):
            return None
        if len(part) > 1 and part[0] == "0":
            return None
        n = int(part, 10)
        if n > 255:
            return None
        values.append(n)
    return values[0], values[1], values[2], values[3]


def _parse_ipv6(text: str) -> str | None:
    """WHATWG IPv6 解析与压缩序列化（Node 实测：IPv4 映射段仍以十六进制组输出，无点分）。

    按 URL Standard §"IPv6 parser" 的指针算法逐条实现（HYG3b R2-1 重写；序列化部分未动）：

    - ``::`` 至多一次且**占一个槽**（compress 记在 pieceIndex 越过它的位置，填充时回移）；
    - 读到内嵌 IPv4（``.`` 跟在数字片后）时要求 **pieceIndex ≤ 6**（IPv4 占两片），且此后
      必须到串尾——``[1:2:3:4:5:6:1.2.3.4]`` 接受而 ``[1:2:3:4:5:6::1.2.3.4]`` 拒绝；
    - 内嵌 IPv4 的文法是严格 4 段十进制（``_parse_embedded_ipv4``），不是主机的 radix 形式。
    """
    if "%" in text:
        return None
    if text.count("::") > 1:
        return None
    n = len(text)
    if text.startswith(":") and not text.startswith("::"):
        return None
    address = [0] * 8
    piece_index = 0
    compress: int | None = None
    pointer = 0
    while pointer < n:
        if piece_index == 8:
            return None
        if text[pointer] == ":":
            if text[pointer:pointer + 2] != "::":
                return None
            pointer += 2
            piece_index += 1
            compress = piece_index
            continue
        value = 0
        length = 0
        while pointer < n and length < 4 and text[pointer] in _HEX_DIGITS:
            value = value * 16 + int(text[pointer], 16)
            pointer += 1
            length += 1
        if pointer < n and text[pointer] == ".":
            if length == 0:
                return None
            if piece_index > 6:
                return None
            # '.' 前已按十六进制读出的数字串就是内嵌 IPv4 的第一段——连同其后三段按
            # 严格十进制文法整体验证（'255.255.255.255' 合法；'1234' / '256' / '01' /
            # 'a' 开头 / 少段 / 尾点全部拒绝）。严格解析消费到串尾，其后不允许任何字符。
            rest_parts = text[pointer + 1:].split(".")
            if len(rest_parts) != 3:
                return None
            ipv4 = _parse_embedded_ipv4((text[pointer - length:pointer], rest_parts[0], rest_parts[1], rest_parts[2]))
            if ipv4 is None:
                return None
            address[piece_index] = (ipv4[0] << 8) | ipv4[1]
            address[piece_index + 1] = (ipv4[2] << 8) | ipv4[3]
            piece_index += 2
            break
        address[piece_index] = value
        piece_index += 1
        if pointer < n:
            if text[pointer] != ":":
                return None
            if pointer + 1 >= n:
                # 尾部悬空 ':'（'1:' / '::1:' / '1:2:' / '1::2:'）——Node 全部拒绝。
                return None
            if text[pointer + 1] != ":":
                pointer += 1  # 单 ':' 分隔符；'::' 完整留给压缩分支消费两字符
    if compress is not None:
        # 压缩填充：'::' 之后的 tail 片（IPv4 已展开为 2 片）移到末尾（从后向前拷贝，
        # 原地重叠安全）；compress 槽（pieceIndex 越过 '::' 前的那一格）与中间全为零。
        # 对每个实测形态逐一核对（Node v22.23.3）：'::1:2:3:4:5:6:7'→[0,1,…,7]、
        # '1:2::3:4:5:6:7'→[1,2,0,3,4,5,6,7]、'1::2'→[1,0,…,0,2]、
        # '::ffff:1.2.3.4'→[0,…,0,ffff,102,304]、'1:2:3:4:5::0.0.0.0'→[1:2:3:4:5::]。
        tail = piece_index - compress
        for i in range(tail):
            address[7 - i] = address[piece_index - 1 - i]
        for i in range(compress - 1, 8 - tail):
            address[i] = 0
    elif piece_index != 8:
        return None
    groups = address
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


# ---------------------------------------------------------------- special-scheme path serialization
# ada `parse_prepared_path` 等价实现（HYG3b C2 随主机解析一并迁入：B07 请求目标与
# M01 href 共用同一 ada 口径；穷举差分下仅 ada trivial-path 捷径类与旧 B07 范围实现
# 有分歧，undici 线上按 ada 原样发送，见 http/README.md）。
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


def _next_path_separator(rest: str) -> int:
    """首个 ``/`` 或 ``\\``（special scheme 下 ada 把 ``\\`` 也当段分隔符，R2-2）。"""
    loc = rest.find("/")
    bloc = rest.find("\\")
    if loc == -1:
        return bloc
    if bloc == -1:
        return loc
    return min(loc, bloc)


def _serialize_path_slow(content: str) -> str:
    """ada `parse_prepared_path` slow 分支（路径含 % / ``\\`` / 待编码字符）：逐段先按
    path percent-encode set 序列化，再在**编码后的段**上做点段判定（``%2e`` 写法
    参与；编码不会把别的字符变成 ``%2e``）。EOF 双点段 = 缩短后补 ``/``；EOF 单点段
    = 补 ``/``。``\\`` 与 ``/`` 同为段分隔符（R2-2：入参是保留 ``\\`` 的原始路径——
    ada 的 path_signature 在原始路径上算，含 ``\\`` 就不走 trivial 捷径）。
    """
    path = ""
    rest = content
    while True:
        loc = _next_path_separator(rest)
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
    实测一致）。入参是 authority 终结 ``/`` 之后的路径内容，**保留原始 ``\\``**
    （R2-2：signature 在原始路径上算，含 ``\\`` 即不走 trivial 捷径、进 slow 分段，
    ``\\`` 与 ``/`` 同为分隔符；调用方不得预先把 ``\\`` 换成 ``/``）。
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
