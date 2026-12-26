"""Endpoint URL policy mirroring ``standard-http.ts`` ``endpoint`` (WHATWG ``new URL`` semantics)."""
from dataclasses import dataclass
import ipaddress
import re
from urllib.parse import unquote

from domain_harness.base import to_well_formed

from ._errors import _HttpError

_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
_BAD_PCT_RE = re.compile(r"%(?![0-9A-Fa-f]{2})")
_TAB_NEWLINE_TABLE = str.maketrans({"\t": None, "\n": None, "\r": None})
_FORBIDDEN_DOMAIN_CHARS = set(" #%/:<>?@[\\]^|\x7f")


@dataclass(frozen=True)
class _Endpoint:
    is_https: bool
    connect_host: str
    port: int
    target: str
    host_header: str
    is_ipv6: bool


def _invalid() -> _HttpError:
    return _HttpError("HTTP_INVALID_REQUEST")


def _has_forbidden_domain_char(host: str) -> bool:
    for ch in host:
        if ord(ch) < 0x20 or ch in _FORBIDDEN_DOMAIN_CHARS:
            return True
    return False


def _encode_component(text: str, forbidden: str) -> str:
    out: list[str] = []
    for ch in text:
        code = ord(ch)
        if 0x21 <= code <= 0x7E and ch not in forbidden:
            out.append(ch)
        else:
            for byte in to_well_formed(ch).encode("utf-8"):
                out.append(f"%{byte:02X}")
    return "".join(out)


def _normalize_path(path_part: str) -> str:
    p = path_part.replace("\\", "/")
    if not p.startswith("/"):
        p = "/" + p
    segments = p.split("/")[1:]
    stack: list[str] = []
    last_index = len(segments) - 1
    for i, seg in enumerate(segments):
        low = seg.lower()
        is_dot = low == "." or low == "%2e"
        is_dotdot = low in ("..", ".%2e", "%2e.", "%2e%2e")
        if is_dot or is_dotdot:
            if is_dotdot and stack:
                stack.pop()
            if i == last_index and (not stack or stack[-1] != ""):
                stack.append("")
        else:
            stack.append(seg)
    return "/" + "/".join(stack)


def parse_endpoint(raw_url: object, allow_http: bool) -> _Endpoint:
    """Validate URL per ``endpoint`` (TS lines 32-38) and extract request target.

    Raises ``_HttpError('HTTP_INVALID_REQUEST')`` on URL parse failure, non-empty username or
    password, non-empty fragment, or disallowed scheme.
    """
    if not isinstance(raw_url, str):
        raise _invalid()
    # WHATWG basic URL parser: strip leading/trailing C0 control or space, remove tabs/newlines.
    s = raw_url.strip("".join(chr(c) for c in range(0x21))).translate(_TAB_NEWLINE_TABLE)
    m = _SCHEME_RE.match(s)
    if not m:
        raise _invalid()
    protocol = m.group(1).lower() + ":"
    is_https = protocol == "https:"
    if not (is_https or (allow_http and protocol == "http:")):
        raise _invalid()

    rest = s[m.end():]
    i = 0
    while i < len(rest) and rest[i] in "/\\":
        i += 1
    after_slashes = rest[i:]

    sep_match = re.search(r"[/?\\#]", after_slashes)
    if sep_match:
        end_auth = sep_match.start()
        authority = after_slashes[:end_auth]
        tail = after_slashes[end_auth:]
    else:
        authority = after_slashes
        tail = ""

    if "@" in authority:
        userinfo, hostport = authority.rsplit("@", 1)
        if ":" in userinfo:
            user_part, pass_part = userinfo.split(":", 1)
        else:
            user_part, pass_part = userinfo, ""
    else:
        hostport = authority
        user_part, pass_part = "", ""
    if user_part or pass_part:
        raise _invalid()

    default_port = 443 if is_https else 80
    is_ipv6 = False
    if hostport.startswith("["):
        close_idx = hostport.find("]")
        if close_idx == -1:
            raise _invalid()
        ipv6_text = hostport[1:close_idx]
        try:
            ipaddress.IPv6Address(ipv6_text)
        except ValueError:
            raise _invalid() from None
        after_bracket = hostport[close_idx + 1:]
        if after_bracket == "":
            port_digits = None
        elif after_bracket.startswith(":"):
            port_digits = after_bracket[1:]
        else:
            raise _invalid()
        connect_host = ipv6_text.lower()
        host_display = f"[{connect_host}]"
        is_ipv6 = True
    else:
        if ":" in hostport:
            raw_host, port_digits = hostport.split(":", 1)
        else:
            raw_host, port_digits = hostport, None
        if raw_host == "":
            raise _invalid()
        if _BAD_PCT_RE.search(raw_host):
            raise _invalid()
        try:
            unquoted_host = unquote(raw_host, encoding="utf-8", errors="strict")
        except UnicodeDecodeError:
            raise _invalid() from None
        if not unquoted_host or _has_forbidden_domain_char(unquoted_host):
            raise _invalid()
        try:
            connect_host = unquoted_host.encode("idna").decode("ascii").lower()
        except UnicodeError:
            raise _invalid() from None
        if not connect_host or _has_forbidden_domain_char(connect_host):
            raise _invalid()
        host_display = connect_host

    if port_digits is None or port_digits == "":
        port = default_port
    else:
        if not all("0" <= ch <= "9" for ch in port_digits):
            raise _invalid()
        port = int(port_digits)
        if port > 65535:
            raise _invalid()

    if "#" in tail:
        before_frag, frag = tail.split("#", 1)
    else:
        before_frag, frag = tail, ""
    # WHATWG URL.hash is '' for an empty fragment, otherwise '#'+fragment.
    if frag != "":
        raise _invalid()

    if "?" in before_frag:
        path_part, query_part = before_frag.split("?", 1)
    else:
        path_part, query_part = before_frag, None
    path_norm = _normalize_path(path_part)
    target = _encode_component(path_norm, '"<>`{}')
    if query_part is not None:
        target += "?" + _encode_component(query_part, '"<>\'')

    host_header = host_display if port == default_port else f"{host_display}:{port}"
    return _Endpoint(
        is_https=is_https,
        connect_host=connect_host,
        port=port,
        target=target,
        host_header=host_header,
        is_ipv6=is_ipv6,
    )
