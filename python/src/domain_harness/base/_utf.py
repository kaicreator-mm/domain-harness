"""UTF-16 码元长度、well-formed 规范化、UTF-8 字节与 WHATWG UTF-8 解码。"""
from __future__ import annotations

from ._errors import Utf8DecodeError
from ._pytypes import is_type_instance

_JSON_SHORT_ESCAPES = {
    '"': '\\"',
    "\\": "\\\\",
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


def utf16_units(text: str) -> list[int]:
    """把 Python 字符串展开为 UTF-16 码元序列（保留未配对代理项）。"""
    raw = text.encode("utf-16-le", "surrogatepass")
    return [raw[i] | (raw[i + 1] << 8) for i in range(0, len(raw), 2)]


def utf16_length(s: str) -> int:
    """JS ``String.prototype.length``：UTF-16 码元个数（非 BMP 字符计 2）。"""
    return len(s.encode("utf-16-le", "surrogatepass")) // 2


def to_well_formed(s: str) -> str:
    """JS ``String.prototype.toWellFormed()``：未配对高/低代理项替换为 U+FFFD，合法代理对保留。"""
    units = utf16_units(s)
    out: list[str] = []
    i = 0
    n = len(units)
    while i < n:
        u = units[i]
        if 0xD800 <= u <= 0xDBFF:
            if i + 1 < n and 0xDC00 <= units[i + 1] <= 0xDFFF:
                cp = ((u - 0xD800) << 10) + (units[i + 1] - 0xDC00) + 0x10000
                out.append(chr(cp))
                i += 2
                continue
            out.append("\ufffd")
        elif 0xDC00 <= u <= 0xDFFF:
            out.append("\ufffd")
        else:
            out.append(chr(u))
        i += 1
    return "".join(out)


def utf8_bytes(s: str) -> bytes:
    """Node ``Buffer.from(s, 'utf8')`` / ``TextEncoder().encode(s)``：未配对代理项按 U+FFFD 编码为 3 字节。"""
    # Python ``s.encode('utf-8', 'replace')`` 会把代理项替换成 '?'（1 字节），因此必须先规范为 U+FFFD。
    return to_well_formed(s).encode("utf-8")


def utf8_byte_length(s: str) -> int:
    """Node ``Buffer.byteLength(s, 'utf8')``：UTF-8 字节数，未配对代理项按 U+FFFD 计 3 字节。"""
    return len(utf8_bytes(s))


def json_quote(s: str) -> str:
    """JS ``JSON.stringify(string)`` 的精确字符串结果（ES2019 well-formed 序列化）。

    未配对代理项转义为 ASCII ``\\udxxx``（6 字节），合法代理对输出实际字符（UTF-8 4 字节），
    ``U+2028``/``U+2029`` 与非 ASCII 字符原样输出。
    """
    units = utf16_units(s)
    out: list[str] = ['"']
    i = 0
    n = len(units)
    while i < n:
        u = units[i]
        if 0xD800 <= u <= 0xDBFF and i + 1 < n and 0xDC00 <= units[i + 1] <= 0xDFFF:
            cp = ((u - 0xD800) << 10) + (units[i + 1] - 0xDC00) + 0x10000
            out.append(chr(cp))
            i += 2
            continue
        if 0xD800 <= u <= 0xDFFF:
            out.append(f"\\u{u:04x}")
        else:
            ch = chr(u)
            if ch in _JSON_SHORT_ESCAPES:
                out.append(_JSON_SHORT_ESCAPES[ch])
            elif u < 0x20:
                out.append(f"\\u{u:04x}")
            else:
                out.append(ch)
        i += 1
    out.append('"')
    return "".join(out)


def decode_utf8(data: bytes, *, fatal: bool = False) -> str:
    """WHATWG Encoding Standard UTF-8 解码（Node ``new TextDecoder('utf-8', {fatal})``）。

    - 非 ``fatal``：严格按 WHATWG 状态机的最大子部分消费规则输出 U+FFFD（无效起始字节、越界续字节、
      截断序列的替换个数与位置与 Node 完全一致，不使用 Python 自带 ``errors='replace'``）。
    - ``fatal=True``：遇到无效序列抛 :class:`Utf8DecodeError`（``TypeError`` 子类，``name='TypeError'``，
      ``code='ERR_ENCODING_INVALID_ENCODED_DATA'``）。
    - 默认 ``ignoreBOM=False``：剥离开头恰好一个 UTF-8 BOM（``EF BB BF``）。
    """
    if not is_type_instance(data, (bytes, bytearray, memoryview)):
        raise TypeError("decode_utf8 data must be bytes-like")
    buf = bytes(data)
    n = len(buf)
    out: list[str] = []
    needed = 0
    seen = 0
    code_point = 0
    lower = 0x80
    upper = 0xBF
    i = 0
    while i < n:
        b = buf[i]
        if needed == 0:
            if b <= 0x7F:
                out.append(chr(b))
                i += 1
            elif 0xC2 <= b <= 0xDF:
                needed = 1
                code_point = b & 0x1F
                i += 1
            elif 0xE0 <= b <= 0xEF:
                if b == 0xE0:
                    lower = 0xA0
                elif b == 0xED:
                    upper = 0x9F
                needed = 2
                code_point = b & 0x0F
                i += 1
            elif 0xF0 <= b <= 0xF4:
                if b == 0xF0:
                    lower = 0x90
                elif b == 0xF4:
                    upper = 0x8F
                needed = 3
                code_point = b & 0x07
                i += 1
            else:
                if fatal:
                    raise Utf8DecodeError()
                out.append("\ufffd")
                i += 1
        else:
            if lower <= b <= upper:
                lower = 0x80
                upper = 0xBF
                code_point = (code_point << 6) | (b & 0x3F)
                seen += 1
                i += 1
                if seen == needed:
                    out.append(chr(code_point))
                    needed = 0
                    code_point = 0
                    seen = 0
            else:
                # 当前字节不属于续字节：报错、重置状态、不消费当前字节（下一轮重新作为起始字节处理）。
                lower = 0x80
                upper = 0xBF
                needed = 0
                code_point = 0
                seen = 0
                if fatal:
                    raise Utf8DecodeError()
                out.append("\ufffd")
    if needed != 0:
        if fatal:
            raise Utf8DecodeError()
        out.append("\ufffd")
    text = "".join(out)
    if text.startswith("\ufeff"):
        text = text[1:]
    return text
