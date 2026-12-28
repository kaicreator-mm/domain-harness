"""Endpoint-host differential pins (RV-M01-1): the exception tables and the algorithm in
``_wire.py`` against Node v22.23.3 measured values.

Three layers:

1. Table integrity — every generated range table is ascending, disjoint and in-range; code
   point counts and the canonical payload SHA-256 match the provenance header written by
   ``tests/model/host_diff/generate_tables.py`` (the header is regenerated with the tables, so
   any hand edit of a table breaks the hash).
2. Sampling pins — for every ``_UTS46_IGNORE_RANGES`` / ``_UTS46_DISALLOWED_RANGES`` range the
   first / last / first-1 / last+1 code point, with the Node-measured hostname for
   ``https://a<cp>/x`` and ``https://<cp>/x`` (``pins_data.py``, generated from the probe
   outputs; ``!`` = Node rejected, ``<unprobed>`` = code point the probe skips).
3. Key cases — NFD, eszett family, Bidi rules (including the ada quirks), ContextJ, ACE,
   IPv4 radix forms, forbidden code points and URL structure, all with Node-measured
   expectations (single-code-point / two-base / corpus / bidi / joiner probes and the
   deterministic punycode literals for the 63/64/100 ``ü`` labels).

The pins prove what the exhaustive differential proves in bulk (tools in ``host_diff/``) at
review time: the tables were derived from, and the algorithm is pinned to, Node v22.23.3.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest

from domain_harness.http import _host
from domain_harness.http._uts46_table import (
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
from domain_harness.model import _wire

from .host_diff import pins_data

PATH_PINS = getattr(pins_data, "PATH_PINS", [])

HERE = Path(__file__).resolve().parent

GENERATED_TABLES = {
    "_UTS46_IGNORE_RANGES": _UTS46_IGNORE_RANGES,
    "_UTS46_DISALLOWED_RANGES": _UTS46_DISALLOWED_RANGES,
    "_ADA_COMBINING_FIRST_RANGES": _ADA_COMBINING_FIRST_RANGES,
    "_ADA_VIRAMA_RANGES": _ADA_VIRAMA_RANGES,
    "_ADA_JOINING_R_RANGES": _ADA_JOINING_R_RANGES,
    "_ADA_JOINING_L_RANGES": _ADA_JOINING_L_RANGES,
    "_ADA_JOINING_D_RANGES": _ADA_JOINING_D_RANGES,
    "_ADA_BIDI_NONE_RANGES": _ADA_BIDI_NONE_RANGES,
}


def _hostname(label: str) -> str | None:
    """``https://<label>/x`` through the real pipeline; ``None`` when Node would fail."""
    normalized = _wire._normalize_url("https://" + label + "/x")
    return None if normalized is None else normalized["host_display"]


def _probe_cell(label: str) -> str:
    """Node probe cell semantics: ``!`` covers both a parse failure and a hostname of ``!``."""
    host = _hostname(label)
    return "!" if host is None else host


# ---------------------------------------------------------------- table integrity

def test_generated_ranges_sorted_disjoint_and_in_range() -> None:
    for name, ranges in GENERATED_TABLES.items():
        for start, end in ranges:
            assert 0 <= start <= end <= 0x10FFFF, name
        assert all(ranges[i][1] < ranges[i + 1][0] for i in range(len(ranges) - 1)), name


def test_uts46_range_code_point_counts() -> None:
    ignore_cps = sum(end - start + 1 for start, end in _UTS46_IGNORE_RANGES)
    disallowed_cps = sum(end - start + 1 for start, end in _UTS46_DISALLOWED_RANGES)
    assert (len(_UTS46_IGNORE_RANGES), ignore_cps) == (11, 270)
    assert (len(_UTS46_DISALLOWED_RANGES), disallowed_cps) == (79, 816)


def test_ada_bidi_delta_counts() -> None:
    none_cps = sum(end - start + 1 for start, end in _ADA_BIDI_NONE_RANGES)
    assert none_cps == 11139
    assert _ADA_BIDI_CLASS_OVERRIDES == {
        0x1734: "NSM", 0x1171E: "NSM",
        0x1D6C1: "L", 0x1D6FB: "L", 0x1D735: "L", 0x1D76F: "L", 0x1D7A9: "L",
    }


def test_table_payload_sha_matches_provenance_header() -> None:
    payload = "\n".join(f"{name} = {ranges!r}" for name, ranges in GENERATED_TABLES.items())
    computed = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    header = Path(_host.__file__).with_name("_uts46_table.py").read_text(encoding="utf-8")
    match = re.search(r"Canonical table payload SHA-256: ([0-9a-f]{64})", header)
    assert match is not None
    assert computed == match.group(1)
    assert computed == "a618214633b39c1832f2bd4194c122e94b1ecdbf3aff0fe2ccd87773cc112c2f"


def test_probe_input_sha_in_provenance_header() -> None:
    header = Path(_host.__file__).with_name("_uts46_table.py").read_text(encoding="utf-8")
    assert "85d505b2ca19f874461a54425a181a9572d54b8406d6a45c74d401c08adfc5c2" in header  # cp2-node.tsv
    assert "93161a702516046e1d855843e994551e5509d988a2fbc21b2032c11361ae8de7" in header  # cp-node.tsv
    assert "Node v22.23.3 (ICU 78.3)" in header
    assert "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5" in header


def test_pins_data_self_hash_matches_header() -> None:
    computed = hashlib.sha256(repr(pins_data.PINS).encode("utf-8")).hexdigest()
    header = (HERE / "host_diff" / "pins_data.py").read_text(encoding="utf-8")
    match = re.search(r"\nPATH_PINS rows sha256", header) is not None
    first = re.search(r"(?<!PATH_PINS )rows sha256 ([0-9a-f]{64})", header)
    assert first is not None
    assert computed == first.group(1)
    assert match  # the path pins section exists with its own hash line


def test_path_pins_self_hash_matches_header() -> None:
    computed = hashlib.sha256(repr(pins_data.PATH_PINS).encode("utf-8")).hexdigest()
    header = (HERE / "host_diff" / "pins_data.py").read_text(encoding="utf-8")
    match = re.search(r"PATH_PINS rows sha256 ([0-9a-f]{64})", header)
    assert match is not None
    assert computed == match.group(1)


# ---------------------------------------------------------------- sampling pins (Node measured)

@pytest.mark.parametrize("table_name,cp,a_cell,single_cell", pins_data.PINS, ids=lambda v: str(v))
def test_node_measured_range_edge_pins(table_name: str, cp: int, a_cell: str, single_cell: str) -> None:
    ch = chr(cp)
    assert _probe_cell("a" + ch) == a_cell
    if single_cell != "<unprobed>":
        assert _probe_cell(ch) == single_cell


# ---------------------------------------------------------------- path pins (Node measured)

def _href(url: str) -> str | None:
    normalized = _wire._normalize_url(url)
    return None if normalized is None else normalized["href"]


@pytest.mark.parametrize("cp,middle,end", pins_data.PATH_PINS, ids=lambda v: str(v))
def test_node_measured_path_pins(cp: int, middle: str, end: str) -> None:
    ch = chr(cp)
    for url, expected in (
        ("https://a.example/v1/" + ch + "/chat/completions", middle),
        ("https://api.example.com/v1/chat/completions" + ch, end),
    ):
        got = _href(url)
        got_cell = "!" if got is None else got
        assert got_cell == expected, url


# ---------------------------------------------------------------- key cases (Node measured)

KEY_CASES = [
    # mapping: NFD must be accepted, eszett family, mapped dots, superscript digits
    ("e\u0301", "xn--9ca"),
    ("a\u0301bc", "xn--bc-lia"),
    ("\u0301abc", "!"),
    ("\u0301", "!"),
    ("e\u0301.com", "xn--9ca.com"),
    ("stra\u00dfe", "xn--strae-oqa"),
    ("stra\u00df", "xn--stra-yna"),
    ("\u00df", "xn--zca"),
    ("\u03c2", "xn--3xa"),
    ("\u1e9e", "ss"),
    ("\u03a3\u03c2", "xn--3xab"),
    ("a\u3002b", "a.b"),
    ("a\uff0eb", "a.b"),
    ("a\uff61b", "a.b"),
    ("\u3002", "."),
    ("\u00b2", "0.0.0.2"),
    ("x\u00b2", "x2"),
    ("\u00b2x", "2x"),
    ("\uff10", "0.0.0.0"),
    ("\u0661", "xn--9hb"),
    ("\u0662", "xn--bib"),
    ("\u06f1", "xn--emb"),
    ("a\u06f1", "xn--a-jyc"),
    ("\u00bd", "xn--12-c6t"),
    ("\u2167", "viii"),
    ("\u0f2b", "xn--kcd"),
    # mapping deletions (ignored code points)
    ("a\u00adb", "ab"),
    ("\u00ad", "!"),
    ("a\u200bb", "ab"),
    ("\u200b", "!"),
    ("a\ufe0fb", "ab"),
    ("a\U000e0041b", "!"),  # tag characters are UTS46-disallowed in Node
    # Bidi: ada implementation quirks, exactly as Node enforces them
    ("a\u0627", "xn--a-zmc"),        # AL allowed only in final position of an LTR label
    ("aa\u0627", "xn--aa-dtd"),
    ("a\u0627a", "!"),               # AL before the last non-NSM character rejects
    ("\u0627a", "!"),                # L is not allowed in the RTL set
    ("\u0627+", "!"),                # RTL label must end with R/AL/EN/AN
    ("\u0627a+", "!"),               # L is not allowed in the RTL set (before the final ES)
    ("\u0627+\u0627", "xn--+-ymcb"),  # ... but an ES before the final AL is fine
    ("\u06612", "!"),                # EN after AN rejects (RTL EN/AN mutual exclusion)
    ("a2\u0661", "xn--a2-cyd"),      # LTR branch: EN then AN is fine (no mutual-exclusion check)
    ("\u0661\u0627", "xn--mgb9i"),
    ("\u05d0\u0661", "xn--4db40a"),
    ("\u05d0\u06612", "!"),
    ("\u0661", "xn--9hb"),           # AN-first labels take the RTL branch and are accepted
    ("!a", "!a"),                    # labels without R/AL/AN skip the Bidi rules entirely
    ("a", "a"),
    ("\u0870", "xn--cxb"),           # ada's UTS46 table keeps it; no RTL chars -> accepted
    ("a\u0870", "xn--a-fld"),        # ... at the unchecked final position an LTR label passes
    ("\u0627\u0870", "!"),           # assigned after ada's Bidi-table snapshot -> direction NONE
    ("a\u1734", "xn--a-frj"),        # ada combines 0x1734 into the leading-combining table
    ("\u0627\u1734", "xn--mgb448f"), # ada Bidi override: 0x1734 is NSM (not L) in Node
    # ContextJ (CheckJoiners), Node vendored rules
    ("a\u200db", "!"),
    ("a\u200cb", "!"),
    ("\u0627\u200c\u0627", "!"),     # alef is Joining_Type R, ZWNJ needs L/D before
    ("\u0628\u200c\u062a", "xn--ngbe199q"),   # D before, D after -> accepted
    ("\u0628\u200d\u062a", "!"),     # ZWJ needs a virama before it
    ("\u0915\u094d\u200d\u0937", "xn--11b2ezcw70k"),  # virama + ZWJ accepted
    ("\u0915\u200d\u0937", "!"),
    ("\u0915\u094d\u0937", "xn--11b2ezc"),
    # ACE labels
    ("xn--", "!"),
    ("xn--a", "!"),
    ("xn--a-", "xn--a-"),
    ("xn--abc-", "xn--abc-"),
    ("XN--ZCA", "xn--zca"),
    ("xn--strae-oqa", "xn--strae-oqa"),
    ("xn--i-9bb", "xn--i-9bb"),
    ("xn--zzzzzzzzzzzzzzz", "!"),
    # mapping stability inside _validate_ace_label (RV-M01-10): decoding these labels yields
    # text whose UTS46 re-mapping (or NFC) differs from the decoded form, so Node rejects them
    # (probe: new URL('https://<label>/x') throws Invalid URL on Node v22.23.3). Removing the
    # mapped != decoded / NFC subcheck in _validate_ace_label makes exactly these three fail.
    ("xn--kha", "!"),
    ("xn--kkg", "!"),
    ("xn--a-xbb", "!"),
    # forbidden domain code points (percent-decoded)
    ("a%25b", "!"),
    ("a%2fb", "!"),
    ("a%00b", "!"),
    ("a%20b", "!"),
    ("a%zz", "!"),
    ("a%ff", "!"),
    ("%41", "a"),
    ('a"b', 'a"b'),  # WHATWG allows '"' in hosts
    # C*/Z* general category rejections
    ("\u0080", "!"),
    ("\u2003", "!"),
    ("\u200e", "!"),
    ("\u0600", "!"),
    ("\ue000", "!"),
    ("\u0378", "!"),
    # UTS46 disallowed residual
    ("\u10a0", "!"),
    ("a\u10a0b", "!"),
    ("\u115f", "!"),
    ("\u3164", "!"),
    ("\uffa0", "!"),
    ("\u17b4", "!"),
    ("\u4dc0", "xn--bfq"),
    # IPv4 radix forms (after domain-to-ASCII)
    ("0x", "0.0.0.0"),
    ("09", "!"),
    ("08", "!"),
    ("00", "0.0.0.0"),
    ("0177.0.0.1", "127.0.0.1"),
    ("027.0.0.1", "23.0.0.1"),
    ("0x7f.1", "127.0.0.1"),
    ("2130706433", "127.0.0.1"),
    ("4294967295", "255.255.255.255"),
    ("4294967296", "!"),
    ("99999999999999999999", "!"),
    ("1.2.3.4.5", "!"),
    ("999.999.999.999", "!"),
    ("0x7fffffffffffffff", "!"),
    ("1.2.3.-4", "1.2.3.-4"),
    ("256", "0.0.1.0"),
    ("1.2.3.0x", "1.2.3.0"),
    ("127.1", "127.0.0.1"),
    ("1.2.3.4.", "1.2.3.4"),
    # no DNS length limit
    ("ü" * 63, "xn--tdaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
    ("ü" * 64, "xn--tdaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
    ("ü" * 100, "xn--tdaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
]


@pytest.mark.parametrize("label,expected", KEY_CASES, ids=[c[0] for c in KEY_CASES])
def test_node_measured_key_cases(label: str, expected: str) -> None:
    if expected == "!":
        assert _hostname(label) is None
    else:
        assert _hostname(label) == expected


URL_CASES = [
    # special-scheme preprocessing: backslash as separator, TAB/LF/CR removal
    ("https://a\\b/x", "https://a/b/x"),
    ("https://a\x08b/x", None),
    ("https://exa\tmple.com/x", "https://example.com/x"),
    ("https://a\"b/x", 'https://a"b/x'),
    ("https://\u0627.\u05d0/x", "https://xn--mgb.xn--4db/x"),
    # empty labels kept (VerifyDnsLength=false)
    ("https://a..b/x", "https://a..b/x"),
    ("https://.a/x", "https://.a/x"),
    ("https://a./x", "https://a./x"),
    ("https://ex..ample.com/v1/../v1/x", "https://ex..ample.com/v1/x"),
    # (T) whole-URL leading/trailing C0+space strip (trailing is NOT stripped by urlsplit)
    ("https://api.example.com/v1/chat/completions ", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1/chat/completions\u0000", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1/chat/completions\u000b", "https://api.example.com/v1/chat/completions"),
    (" \u001fhttps://api.example.com/v1/chat/completions\u001f ", "https://api.example.com/v1/chat/completions"),
    ("\u007fhttps://api.example.com/v1/chat/completions", None),  # 0x7F is not stripped -> no scheme
    ("https://api.example.com/v1/chat/completions\u00a0", "https://api.example.com/v1/chat/completions%C2%A0"),
    # (P) path percent-encode set (uppercase hex, UTF-8, " < > ` { }; ^ | ' [ ] and % stay raw)
    ("https://api.example.com/v1 beta/chat/completions", "https://api.example.com/v1%20beta/chat/completions"),
    ("https://api.example.com/v1/\u00e9/chat/completions", "https://api.example.com/v1/%C3%A9/chat/completions"),
    ("https://api.example.com/v1/a{b}/chat/completions", "https://api.example.com/v1/a%7Bb%7D/chat/completions"),
    ("https://api.example.com/v1/a\u0001b/chat/completions", "https://api.example.com/v1/a%01b/chat/completions"),
    ("https://api.example.com/v1/a\u007fb/chat/completions", "https://api.example.com/v1/a%7Fb/chat/completions"),
    ("https://api.example.com/v1/chat/completions/\U0001F600", "https://api.example.com/v1/chat/completions/%F0%9F%98%80"),
    ("https://api.example.com/v1/chat/completions/\U0001F600", "https://api.example.com/v1/chat/completions/%F0%9F%98%80"),
    ("https://api.example.com/v1/a^b/chat/completions", "https://api.example.com/v1/a^b/chat/completions"),
    # ^ in a slow-branch segment (the path contains % so the trivial shortcut does not fire)
    ("https://api.example.com/v1/%2e%2e/a^b/chat/completions", "https://api.example.com/a^b/chat/completions"),
    ("https://api.example.com/v1/%2e/../a%2eb/chat/completions", "https://api.example.com/a%2eb/chat/completions"),
    ("https://api.example.com/v1/a|b/chat/completions", "https://api.example.com/v1/a|b/chat/completions"),
    ("https://api.example.com/v1/a'b/chat/completions", "https://api.example.com/v1/a'b/chat/completions"),
    ("https://api.example.com/v1/a[b]/chat/completions", "https://api.example.com/v1/a[b]/chat/completions"),
    ("https://api.example.com/v1/a%2fb/chat/completions", "https://api.example.com/v1/a%2fb/chat/completions"),
    ("https://api.example.com/v1/a%zz/chat/completions", "https://api.example.com/v1/a%zz/chat/completions"),
    ("https://api.example.com/v1/chat/completions/\u000b", "https://api.example.com/v1/chat/completions/"),
    # lone surrogates encode as U+FFFD, not '?'; a real non-BMP scalar encodes as its own UTF-8
    ("https://api.example.com/v1/chat/completions\ud800", "https://api.example.com/v1/chat/completions%EF%BF%BD"),
    ("https://api.example.com/v1/\U0010FFFD/chat/completions", "https://api.example.com/v1/%F4%8F%BF%BD/chat/completions"),
    # (D) dot segments incl. %-encoded writings; ada trivial-path shortcut
    ("https://api.example.com/v1/%2e%2e/chat/completions", "https://api.example.com/chat/completions"),
    ("https://api.example.com/v1/%2E%2E/chat/completions", "https://api.example.com/chat/completions"),
    ("https://api.example.com/v1/.%2e/chat/completions", "https://api.example.com/chat/completions"),
    ("https://api.example.com/v1/%2e./chat/completions", "https://api.example.com/chat/completions"),
    ("https://api.example.com/v1/%2e/chat/completions", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1/a/%2e%2E/b/../chat/completions", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/%2e%2e%2e/chat/completions", "https://api.example.com/%2e%2e%2e/chat/completions"),
    ("https://api.example.com/v1/%252e/chat/completions", "https://api.example.com/v1/%252e/chat/completions"),
    ("https://api.example.com/v1/a%2f..%2fb/chat/completions", "https://api.example.com/v1/a%2f..%2fb/chat/completions"),
    ("https://api.example.com/..//v1/chat/completions", "https://api.example.com//v1/chat/completions"),
    ("https://api.example.com/v1/..//chat/completions", "https://api.example.com//chat/completions"),
    ("https://api.example.com//../v1/chat/completions", "https://api.example.com/v1/chat/completions"),
    ("https://api.example.com/v1/a/.", "https://api.example.com/v1/a/"),
    ("https://api.example.com/v1/a/..", "https://api.example.com/v1/"),
    ("https://api.example.com/v1/a/.%2e", "https://api.example.com/v1/"),
    ("https://api.example.com/..%2Fv1/chat/completions", "https://api.example.com/..%2Fv1/chat/completions"),
    # ada trivial-path shortcut: first "/." not followed by end/'.'/ '/' keeps the path verbatim
    ("https://api.example.com//.|/a/.", "https://api.example.com//.|/a/."),
    ("https://api.example.com/0/.a2[/v1/..", "https://api.example.com/0/.a2[/v1/.."),
    ("https://api.example.com/]/.0/chat/completions/..", "https://api.example.com/]/.0/chat/completions/.."),
    ("https://api.example.com/00/.'/a/.", "https://api.example.com/00/.'/a/."),
    # empty query / fragment markers survive into the href (u.search === '' passes the gate)
    ("https://api.example.com/v1/chat/completions?", "https://api.example.com/v1/chat/completions?"),
    ("https://api.example.com/v1/chat/completions#", "https://api.example.com/v1/chat/completions#"),
    ("https://api.example.com/v1/chat/completions?x", "https://api.example.com/v1/chat/completions?x"),
    ("https://api.example.com/v1/chat/completions#x", "https://api.example.com/v1/chat/completions#x"),
    # backslash paths (HYG3b R2-2): ada's path_signature sees the raw '\' -> no trivial
    # shortcut, the slow branch segments on '\' like '/'; a '\' in the query/fragment is
    # NOT converted (WHATWG query/fragment states keep it). All Node v22.23.3 measured.
    ("https://example.com/a\\b/.a/.", "https://example.com/a/b/.a/"),
    ("https://example.com/a\\.b/.", "https://example.com/a/.b/"),
    ("https://example.com/a\\.b/..", "https://example.com/a/"),
    ("https://example.com/a\\.b/c/./d", "https://example.com/a/.b/c/d"),
    ("https://h/\\x", "https://h//x"),
    ("https://h\\\\x", "https://h//x"),
    ("https://h//\\x", "https://h///x"),
    ("https://a\\b/x", "https://a/b/x"),
    ("https://h?\\q", "https://h/?\\q"),
    ("https://h#\\f", "https://h/#\\f"),
    ("https://h/p\\", "https://h/p/"),
    ("https://h/\\", "https://h//"),
    ("https://example.com/x%5c\\.y", "https://example.com/x%5c/.y"),
]


@pytest.mark.parametrize("url,expected", URL_CASES, ids=[u[:24] for u, _ in URL_CASES])
def test_node_measured_url_structure(url: str, expected: str | None) -> None:
    normalized = _wire._normalize_url(url)
    href = None if normalized is None else normalized["href"]
    assert href == expected


def test_empty_domain_rejected_like_node() -> None:
    assert _wire._normalize_url("https://\u00ad/x") is None
    # special-authority-ignore-slashes: the authority is 'x', not an empty host
    normalized = _wire._normalize_url("https:///x")
    assert normalized is not None and normalized["href"] == "https://x/"
