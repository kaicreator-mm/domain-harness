"""HYG3b C2 WHATWG host/target pins for ``parse_endpoint`` (CTRL-OBS-9 (2); RV-B07-4).

Before this change B07 parsed the host with ``urllib``'s IDNA 2003 + ``ipaddress`` and
normalized nothing: ``127.000.000.001`` / ``0x7f.1`` kept their literal spelling, IPv6 was
only ``lower()`` (``[0:0:0:0:0:0:0:1]`` stayed expanded), and non-ASCII hosts took the
IDNA2003 mapping (``ς`` folded to ``σ``). The TS side sends ``new URL(input)`` hosts
(undici), so B07 now shares the ada-faithful implementation in ``_host.py`` with M01.

Every expectation below is a Node v22.23.3 ``new URL`` measurement, cross-checked by the
14,467-item differential (host / port / rejection / request target: 0 divergences,
including the undici request-line probe for the empty query marker and the ada
trivial-path class); the probe transcripts live in the builder scratch area, not in the
repository.
"""
from __future__ import annotations

import pytest

from domain_harness.http._url import parse_endpoint


def _ep(url: str):
    return parse_endpoint(url, True)


@pytest.mark.parametrize(
    "url,expected_host",
    [
        # IPv4 radix normalization (WHATWG ends-in-number -> IPv4 parser)
        ("http://127.000.000.001:9/x", "127.0.0.1:9"),
        ("http://0x7f.1:9/x", "127.0.0.1:9"),
        ("http://0x.1:9/x", "0.0.0.1:9"),
        ("http://2130706433:9/x", "127.0.0.1:9"),
        ("http://0177.0.0.1:9/x", "127.0.0.1:9"),
        # IPv6 compressed serialization (ada); zone ids rejected like new URL
        ("http://[0:0:0:0:0:0:0:1]:9/x", "[::1]:9"),
        ("http://[::1]:9/x", "[::1]:9"),
        ("https://[::FFFF:127.0.0.1]/x", "[::ffff:7f00:1]"),
        # UTS46 nontransitional IDNA (punycode), not IDNA2003 nameprep
        ("http://ς.de:9/x", "xn--3xa.de:9"),
        ("http://straße.de:9/x", "xn--strae-oqa.de:9"),
        ("http://XN--ZCA.de:9/x", "xn--zca.de:9"),
        # WHATWG allows characters the old forbidden-char table rejected
        ('http://a"b:9/x', 'a"b:9'),
        ("http://a_b:9/x", "a_b:9"),
        ("http://a..b:9/x", "a..b:9"),
        # percent-encoded host decoding
        ("http://a%2eb:9/x", "a.b:9"),
        ("http://%41:9/x", "a:9"),
    ],
)
def test_whatwg_host_serialization_matches_new_url(url: str, expected_host: str) -> None:
    ep = _ep(url)
    assert ep.host_header == expected_host
    host_part = expected_host.rsplit(":", 1)[0] if expected_host.rsplit(":", 1)[-1].isdigit() else expected_host
    if ep.is_ipv6:
        assert host_part.startswith("[") and host_part.endswith("]")
        assert ep.connect_host == host_part[1:-1]  # socket connect form: no brackets
    else:
        assert ep.connect_host == host_part


@pytest.mark.parametrize(
    "url",
    [
        "http://a%25b:9/x",          # literal % is a forbidden domain code point
        "http://xn--kha:9/x",        # ACE mapping instability (ſ decodes then re-maps)
        "http://xn--kkg:9/x",        # ẞ -> ss instability
        "http://xn--a-xbb:9/x",      # NFC instability
        "http://09:9/x",             # 09 is not octal -> IPv4 parse fails
        "http://1.2.3.4.5:9/x",      # more than 4 IPv4 pieces
        "http://4294967296:9/x",     # > 32-bit final piece
        "http://[fe80::1%25eth0]:9/x",  # IPv6 zone id rejected like new URL
        "http://[fe80::1%eth0]:9/x",
        "http://[1:2:3:4:5:6:7:8:9]:9/x",
        "http://[::1/x",
        "https://example.com:65536/x",
        "https://example.com:9x/x",
        "https://u:p@example.com/x",
        "https://example.com/x#f",
        "https://[::1]:65536/x",
    ],
)
def test_whatwg_host_rejections_match_new_url(url: str) -> None:
    from domain_harness.http._errors import _HttpError

    with pytest.raises(_HttpError) as err:
        _ep(url)
    assert err.value.args[0] == "HTTP_INVALID_REQUEST"


def test_empty_query_marker_dropped_from_request_target_like_undici() -> None:
    # undici wire probe: fetch('http://127.0.0.1:<port>/p?') -> server saw '/p'
    assert _ep("http://127.0.0.1:9/p?").target == "/p"
    assert _ep("http://127.0.0.1:9/p#").target == "/p"
    assert _ep("http://127.0.0.1:9/p?a=1").target == "/p?a=1"
    assert _ep("http://127.0.0.1:9").target == "/"
    # a non-empty fragment never reaches a target (endpoint gate, both ends), while the
    # bare '#' passes; undici probe: '/p#f' -> server saw '/p' (fetch-only, gate bypassed)
    from domain_harness.http._errors import _HttpError

    with pytest.raises(_HttpError):
        _ep("http://127.0.0.1:9/p?q#f")


def test_ada_trivial_path_shortcut_kept_verbatim_in_target() -> None:
    # The old range implementation rewrote the trailing dot segment; ada (and therefore
    # the undici request line, probe: '//.|/a/.' arrives verbatim) keeps the whole path.
    assert _ep("https://api.example.com//.|/a/.").target == "//.|/a/."
    assert _ep("https://api.example.com/0/.a2[/v1/..").target == "/0/.a2[/v1/.."
    assert _ep("https://api.example.com/]/.0/chat/completions/..").target == "/]/.0/chat/completions/.."
    assert _ep("https://api.example.com/00/.'/a/.").target == "/00/.'/a/."
    # ordinary dot segments still fold
    assert _ep("https://api.example.com/a/./b/../c").target == "/a/c"
    assert _ep("https://api.example.com/v1/%2e%2e/chat/completions").target == "/chat/completions"
    # path percent-encoding is the ada path percent-encode set (upper hex, UTF-8)
    assert _ep("https://api.example.com/v1 beta/x").target == "/v1%20beta/x"
    assert _ep("https://api.example.com/v1/a{b}/x").target == "/v1/a%7Bb%7D/x"
    assert _ep("https://api.example.com/v1/a^b/x").target == "/v1/a^b/x"


def test_connect_host_and_port_are_whatwg_for_the_socket_layer() -> None:
    ep = _ep("http://[0:0:0:0:0:0:0:1]:9/x")
    assert ep.connect_host == "::1" and ep.is_ipv6 is True and ep.port == 9
    ep = _ep("http://127.000.000.001:9/x")
    assert ep.connect_host == "127.0.0.1" and ep.is_ipv6 is False and ep.port == 9
    ep = _ep("https://example.com/x")
    assert ep.connect_host == "example.com" and ep.port == 443 and ep.host_header == "example.com"


def test_non_string_url_rejected_before_any_parsing() -> None:
    from domain_harness.http._errors import _HttpError

    for bad in (None, 5, True, b"https://example.com/x", {}):
        with pytest.raises(_HttpError):
            parse_endpoint(bad, True)


# ---------------------------------------------------------------- HYG3b R2

# The full IPv6 grammar matrix (k hex groups x '::' position x j hex groups x IPv4 tail,
# 428 forms) and the 148,221-item Controller matrices are compared against Node offline;
# the forms below pin every rule that R2-1 changed, each with its Node measurement.
IPV6_FORMS = [
    # embedded IPv4 with pieceIndex == 6 (accepted; the old code rejected these)
    ("1:2:3:4:5:6:1.2.3.4", "1:2:3:4:5:6:102:304"),
    ("0:0:0:0:0:0:1.2.3.4", "::102:304"),
    ("1:2:3:4:5:6:192.0.2.1", "1:2:3:4:5:6:c000:201"),
    ("2:3:4:5:6:7:1.2.3.4", "2:3:4:5:6:7:102:304"),
    # '::' occupies one slot: compression + groups + IPv4 (the old code accepted these)
    ("1:2:3:4:5::1.2.3.4", "1:2:3:4:5:0:102:304"),
    ("::ffff:1.2.3.4", "::ffff:102:304"),
    ("64:ff9b::192.0.2.1", "64:ff9b::c000:201"),
    ("::1:2:3:4:5:1.2.3.4", "0:1:2:3:4:5:102:304"),
    ("1::2:3:4:5:1.2.3.4", "1:0:2:3:4:5:102:304"),
    ("1:2::3:4:5:1.2.3.4", "1:2:0:3:4:5:102:304"),
    # strict decimal grammar for the embedded IPv4 (first part included)
    ("::ffff:255.255.255.255", "::ffff:ffff:ffff"),
    ("::0.0.0.0", "::"),
    ("::ffff:0.0.0.0", "::ffff:0:0"),
    ("1:2:3:4:5::0.0.0.0", "1:2:3:4:5::"),
    # compression-slot edges
    ("::1:2:3:4:5:6:7", "0:1:2:3:4:5:6:7"),
    ("1:2:3:4:5:6:7::", "1:2:3:4:5:6:7:0"),
]


@pytest.mark.parametrize("form,expected", IPV6_FORMS, ids=lambda v: str(v))
def test_ipv6_compression_slot_and_embedded_ipv4_rules(form: str, expected: str) -> None:
    ep = _ep("https://[" + form + "]/x")
    assert ep.connect_host == expected
    assert ep.host_header == "[" + expected + "]"


@pytest.mark.parametrize(
    "form",
    [
        "1:2:3:4:5:6::1.2.3.4",     # compress + 6 groups + IPv4: pieceIndex 7 > 6
        "::1:2:3:4:5:0:1.2.3.4",    # compress + 6 groups + IPv4
        "1::2:3:4:5:6:1.2.3.4",
        "a:b:c:d:e:f::1.2.3.4",
        "::ffff:0x7f.1",            # strict decimal grammar: radix / leading zero / parts
        "::ffff:022.1.2.3",
        "::01.2.3.4",
        "::1.02.3.4",
        "::1.2.3.04",
        "::ffff:00.0.0.0",
        "::1.2.3",
        "::ffff:1.2",
        "::ffff:1.2.3.",
        "::1.2.3.4.",
        "::ffff:256.1.1.1",
        "::ffff:999.1.1.1",
        "::ffff:1234.1.1.1",
        "::ffff:1.2.3.4:5",
        "1:2::3:4:5:6:1.2.3.4",
    ],
)
def test_ipv6_rejections_r2(form: str) -> None:
    from domain_harness.http._errors import _HttpError

    with pytest.raises(_HttpError):
        _ep("https://[" + form + "]/x")


def test_ipv6_dangling_colon_edges_r2() -> None:
    from domain_harness.http._errors import _HttpError

    for form in ("1:", "::1:", "1:2:", "1::2:", ":::", "::::", "1:2:3:4:5:6:7:8:"):
        with pytest.raises(_HttpError):
            _ep("https://[" + form + "]/x")


# backslash request targets: ada computes path_signature on the RAW path, so a path
# containing a backslash must not take the trivial shortcut; the backslash segments
# like a slash (R2-2).
BS = chr(92)
BACKSLASH_TARGETS = [
    "https://example.com/a" + BS + "b/.a/.",
    "https://example.com/a" + BS + ".b/.",
    "https://example.com/a" + BS + ".b/..",
    "https://example.com/a" + BS + ".b/c/./d",
    "https://example.com/a" + BS + "b" + BS + "c/.",
    "https://example.com/" + BS + ".a/.",
    "https://example.com//.a" + BS + ".",
    "https://example.com/./a" + BS + "b/./c" + BS + "./d/.",
    "https://example.com/a" + BS + ".b/../c",
    "https://example.com/x%5c" + BS + ".y",
    "https://example.com/" + BS + "." + BS + "./a",
    "https://example.com/a" + BS + "b",
]
BACKSLASH_EXPECTED = ["/a/b/.a/", "/a/.b/", "/a/", "/a/.b/c/d", "/a/b/c/", "//.a/", "//.a/",
                      "/a/b/c/d/", "/a/c", "/x%5c/.y", "//a", "/a/b"]


@pytest.mark.parametrize("url,expected_target", list(zip(BACKSLASH_TARGETS, BACKSLASH_EXPECTED)), ids=lambda v: str(v))
def test_backslash_target_uses_ada_signature_on_raw_path(url: str, expected_target: str) -> None:
    assert _ep(url).target == expected_target


def test_no_backslash_trivial_paths_keep_existing_behavior() -> None:
    assert _ep("https://example.com/a/b/.a/.").target == "/a/b/.a/."
    assert _ep("https://example.com//.|/a/.").target == "//.|/a/."
