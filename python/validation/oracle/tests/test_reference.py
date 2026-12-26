"""End-to-end checks on the committed TS reference (PROTOCOL.md §7)."""
from __future__ import annotations

import json
from pathlib import Path

from dh_oracle import compare, inventory, manifest, records, tagged
from dh_oracle.tagged import sha256_hex


def test_double_record_byte_identical_and_ascii_lf(reference_dir: Path):
    a = (reference_dir / "ts-record-a.jsonl").read_bytes()
    b = (reference_dir / "ts-record-b.jsonl").read_bytes()
    assert a == b and len(a) > 0
    assert b"\r" not in a and a.isascii() and a.endswith(b"\n")
    lines = a.decode("ascii").split("\n")
    assert lines[-1] == "" and all(lines[:-1]), "no blank lines, LF-terminated records"


def test_manifest_sha_consistent_and_verified(reference_dir: Path):
    m = tagged.loads_strict((reference_dir / "manifest.json").read_text(encoding="utf-8"))
    assert m["protocol"] == "dh-oracle/manifest/v1"
    assert m["records"]["a"]["file"] == "ts-record-a.jsonl"
    assert m["records"]["b"]["file"] == "ts-record-b.jsonl"
    for label in ("a", "b"):
        raw = (reference_dir / m["records"][label]["file"]).read_bytes()
        assert m["records"][label]["sha256"] == sha256_hex(raw)
        assert m["records"][label]["cases"] == 1267
    assert m["inventory_sha256"] == sha256_hex((reference_dir / "inventory.json").read_bytes())
    verified = manifest.verify_manifest(reference_dir)
    assert verified == m


def test_all_records_loadable_with_whitelist(reference_dir: Path, whitelist):
    recs_a = records.load_records(reference_dir / "ts-record-a.jsonl", whitelist=whitelist)
    recs_b = records.load_records(reference_dir / "ts-record-b.jsonl", whitelist=whitelist)
    assert len(recs_a) == 1267 and len(recs_b) == 1267
    assert len({r.case for r in recs_a}) == 1267
    assert [r.case for r in recs_a] == [r.case for r in recs_b]
    assert all(r.ts_sha == "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5" for r in recs_a)


def test_roundtrip_inputs_and_expected_zero_mismatches(records_a):
    mismatches = []
    checked = 0
    for r in records_a:
        tvs = [*r.input, r.expected.value, *[ev[2] for ev in r.expected.events]]
        for tv in tvs:
            checked += 1
            restored = tagged.encode(tagged.decode(tv))
            if restored != tv:
                mismatches.append((r.case, tv, restored))
    assert checked >= 1267 * 2
    assert mismatches == [] and len(mismatches) == 0


def test_inventory_counts_and_verify(inv_ref, api_rows, ts_src_dir):
    assert len(inv_ref.exports) == inventory.EXPECTED_TOTAL == 206
    assert len(inv_ref.values()) == inventory.EXPECTED_VALUES == 49
    assert len(inv_ref.types()) == inventory.EXPECTED_TYPES == 157
    assert set(inv_ref.values()).isdisjoint(inv_ref.types())
    assert inventory.verify_inventory(inv_ref, api_rows, ts_src_dir) == []


def test_manifest_equal_and_manual_mismatch_recomputed_and_printed(reference_dir: Path, records_a, capsys):
    m = tagged.loads_strict((reference_dir / "manifest.json").read_text(encoding="utf-8"))
    assert m["equal"] is True

    manual_on_records = [r for r in records_a if r.manual is not None]
    recomputed_total = len(manual_on_records)
    recomputed_mismatch = []
    for r in manual_on_records:
        diffs = compare.diff_manual(r.manual, r.expected)
        if diffs:
            recomputed_mismatch.append({"case": r.case, "diffs": [str(d) for d in diffs]})

    assert m["manual_total"] == recomputed_total >= 56
    assert m["manual_mismatch"] == recomputed_mismatch

    # committed manual/expectations.json must match what is embedded in records, byte for value
    expectations_file = tagged.loads_strict(
        (reference_dir.parent / "manual" / "expectations.json").read_text(encoding="utf-8"))
    assert set(expectations_file) == {r.case for r in manual_on_records}
    for r in manual_on_records:
        assert r.manual == expectations_file[r.case]

    summary = {
        "manual_total": recomputed_total,
        "manual_mismatch_count": len(recomputed_mismatch),
        "manual_mismatch": recomputed_mismatch,
    }
    print(json.dumps(summary, ensure_ascii=True))
    captured = capsys.readouterr()
    assert "manual_mismatch" in captured.out and str(recomputed_total) in captured.out
