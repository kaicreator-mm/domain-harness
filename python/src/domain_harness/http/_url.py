"""Endpoint URL policy mirroring ``standard-http.ts`` ``endpoint`` (WHATWG ``new URL`` semantics)."""
from dataclasses import dataclass
import re

from domain_harness.base import to_well_formed

from ._errors import _HttpError
from ._host import _host_to_ascii, _parse_ipv6, _serialize_path

_SCHEME_RE = re.compile(r"^([A-Za-z][A-Za-z0-9+.-]*):")
_TAB_NEWLINE_TABLE = str.maketrans({"\t": None, "\n": None, "\r": None})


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


def _target_path(before_frag: str) -> str:
    """Request-target path: ada ``parse_prepared_path`` (shared ``_serialize_path``).

    HYG3b C2: the old range ``_normalize_path`` disagreed with ada exactly on the
    trivial-path shortcut class (``//.|/a/.`` etc. — ada keeps the whole path verbatim);
    the undici wire probe sends ada's pathname verbatim, so B07 serializes the path
    with the same shared implementation as M01's href.

    HYG3b R2-2: ``before_frag`` keeps its raw ``\\`` — ada computes ``path_signature`` on
    the original path, so any ``\\`` disables the trivial shortcut and the slow branch
    segments on ``/`` and ``\\`` alike (``a\\.b/.`` -> ``/a/.b/``). Replacing ``\\`` here
    would let the shortcut fire on a path ada would fully parse.
    """
    # The authority split leaves exactly one leading separator; ``_serialize_path`` takes the
    # path content after that authority-terminating '/' or '\\' and returns the serialized path.
    if before_frag.startswith("/"):
        content = before_frag[1:]
    elif before_frag.startswith("\\"):
        content = before_frag[1:]
    else:
        content = before_frag
    return _serialize_path(content)


def parse_endpoint(raw_url: object, allow_http: bool) -> _Endpoint:
    """Validate URL per ``endpoint`` (TS lines 32-38) and extract request target.

    The host is parsed by the shared WHATWG implementation in ``_host.py`` (HYG3b C2,
    CTRL-OBS-9 (2); RV-B07-4): IPv6 gets ada's compressed serialization (``[::1]``),
    IPv4 radix forms normalize (``127.000.000.001`` / ``0x7f.1`` -> ``127.0.0.1``) and
    non-ASCII hosts go through UTS46 domain-to-ASCII punycode (``ς.de`` ->
    ``xn--3xa.de``) exactly like Node's ``new URL``. This matches what undici sends as
    Host header / connect host in TS.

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
        # WHATWG IPv6 parser + ada compressed serialization (Node: [0:0:0:0:0:0:0:1] -> [::1]);
        # zone ids (%) are rejected exactly like new URL.
        connect_host = _parse_ipv6(ipv6_text)
        if connect_host is None:
            raise _invalid() from None
        after_bracket = hostport[close_idx + 1:]
        if after_bracket == "":
            port_digits = None
        elif after_bracket.startswith(":"):
            port_digits = after_bracket[1:]
        else:
            raise _invalid()
        host_display = f"[{connect_host}]"
        is_ipv6 = True
    else:
        if ":" in hostport:
            raw_host, port_digits = hostport.split(":", 1)
        else:
            raw_host, port_digits = hostport, None
        if raw_host == "":
            raise _invalid()
        # WHATWG host parsing (percent-decode with forbidden-code-point rejection ->
        # UTS46 domain-to-ASCII -> ends-in-number -> IPv4 normalization); any failure is
        # exactly what new URL rejects (literal %, forbidden chars, bad ACE, bad radix).
        connect_host = _host_to_ascii(raw_host, False)
        if connect_host is None:
            raise _invalid() from None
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
    target = _target_path(path_part)
    # TS sends url.pathname + url.search: WHATWG's search getter is '' for an empty query,
    # so a bare '?' marker is dropped from the request target (undici wire probe: '/p?' ->
    # server saw '/p').
    if query_part:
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
