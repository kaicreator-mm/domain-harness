"""B07 reference recording integrity: a/b byte equality, manifest, manual embedded equality, hygiene."""
from __future__ import annotations

import json
from pathlib import Path

from dh_oracle import load_records, manifest, records

from .helpers import (
    HTTP_DOUBLES_PATH,
    HTTP_MANIFEST_PATH,
    HTTP_MANUAL_PATH,
    HTTP_REFERENCE_A,
    HTTP_REFERENCE_B,
    TS_SHA,
)


def test_reference_a_and_b_are_byte_identical_and_ascii_lf() -> None:
    raw_a = Path(HTTP_REFERENCE_A).read_bytes()
    raw_b = Path(HTTP_REFERENCE_B).read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a
    assert raw_a.endswith(b"\n")
    assert all(byte < 128 for byte in raw_a)


def test_manifest_verifies_equal_and_all_manual_expectations_match() -> None:
    wl = records.load_doubles_whitelist(HTTP_DOUBLES_PATH)
    m = manifest.verify_manifest(HTTP_MANIFEST_PATH.parent, whitelist=wl)
    assert m["equal"] is True
    assert m["manual_total"] == 150  # 145 + 2 HYG2 headers cases + 3 HYG2-A4 cases
    assert m["manual_mismatch"] == []
    assert m["ts_sha"] == TS_SHA
    assert HTTP_MANIFEST_PATH.is_file()
    assert not (HTTP_MANIFEST_PATH.parent / "inventory.json").exists()


def test_records_embed_exact_manual_file_and_fixed_ts_sha() -> None:
    wl = records.load_doubles_whitelist(HTTP_DOUBLES_PATH)
    recs = load_records(HTTP_REFERENCE_A, whitelist=wl)
    manual_doc = json.loads(HTTP_MANUAL_PATH.read_text(encoding="utf-8"))
    assert len(recs) == 150  # 145 + 2 HYG2 headers cases + 3 HYG2-A4 cases
    assert len({r.case for r in recs}) == 150
    assert len(manual_doc) == 150
    assert all(r.scenario == "http" for r in recs)
    assert all(r.ts_sha == TS_SHA for r in recs)
    assert all(r.env.get("node", "").startswith("v22") for r in recs)
    for r in recs:
        assert r.manual == manual_doc[r.case], r.case
        assert r.manual is not None and "standard-http.ts" in r.manual["note"]


def test_reference_inputs_use_placeholder_port_and_no_authorization_headers() -> None:
    wl = records.load_doubles_whitelist(HTTP_DOUBLES_PATH)
    recs = load_records(HTTP_REFERENCE_A, whitelist=wl)
    for r in recs:
        request_tv = r.input[1]
        assert request_tv["t"] == "obj"
        fields = dict(request_tv["v"])
        url_tv = fields.get("url", {"t": "undef", "v": None})
        if url_tv["t"] == "str":
            url = url_tv["v"]
            if "127.0.0.1:" in url:
                assert "127.0.0.1:0" in url or ":99999" in url, (r.case, url)
        headers_tv = fields.get("headers")
        if headers_tv and headers_tv["t"] == "obj":
            keys = [k.lower() for k, _v in headers_tv["v"]]
            assert "authorization" not in keys
            assert "cookie" not in keys


def test_gitattributes_disables_text_conversion_for_reference_files() -> None:
    attr_text = (Path(HTTP_REFERENCE_A).parents[1] / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attr_text
    assert "reference/*.json -text" in attr_text
