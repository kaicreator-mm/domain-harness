"""I01 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件在参照录制完成后即可独立运行；不导入 ``domain_harness.decision``。
"""
from __future__ import annotations

from pathlib import Path

from dh_oracle import diff_manual, load_records, records
from dh_oracle.manifest import compare_record_files, verify_manifest

DECISION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = DECISION_TESTS_DIR / "reference"
DOUBLES_PATH = DECISION_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = DECISION_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {
    "standard-evidence": 66,
    "standard-evidence-invalidate": 24,
    "standard-decision": 39,
    "standard-candidates": 59,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = 161


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def test_reference_a_and_b_exist_and_are_byte_identical() -> None:
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REFERENCE_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a
    assert raw_a.endswith(b"\n")
    compared = compare_record_files(REFERENCE_DIR / "ts-record-a.jsonl", REFERENCE_DIR / "ts-record-b.jsonl")
    assert compared == {"equal": True, "env_only": False, "diff_cases": []}


def test_manifest_verifies_hashes_and_recomputed_summary() -> None:
    manifest = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    assert manifest["protocol"] == "dh-oracle/manifest/v1"
    assert manifest["ts_sha"] == TS_SHA
    assert manifest["equal"] is True
    assert manifest["manual_total"] == EXPECTED_MANUAL_TOTAL
    assert manifest["families"] == EXPECTED_FAMILIES
    assert manifest["manual_mismatch"] == []


def test_records_load_strictly_with_expected_families_and_sha() -> None:
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    assert len(loaded) == EXPECTED_CASES
    assert len({r.case for r in loaded}) == EXPECTED_CASES
    for record in loaded:
        assert record.ts_sha == TS_SHA
        assert record.scenario in EXPECTED_FAMILIES
        assert record.env == {"node": "v22.23.3", "platform": "win32", "arch": "x64"}
    by_family = {name: sum(1 for r in loaded if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_every_manual_expectation_matches_ts_reference() -> None:
    covered = 0
    for record in load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist()):
        if record.manual is None:
            continue
        covered += 1
        assert record.manual.get("note"), f"{record.case} manual expectation needs a note"
        assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"
    assert covered == EXPECTED_MANUAL_TOTAL


def test_throw_records_are_v8_typeerrors_with_exact_messages() -> None:
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    throws = {r.case: r.expected.value for r in loaded if r.expected.kind == "throw"}
    assert len(throws) == 7
    for case, value in throws.items():
        assert value["t"] == "err", case
        assert value["v"]["name"] == "TypeError", case
        assert value["v"]["fields"] == [], case
        assert value["v"]["message"].startswith("Cannot read properties of "), case


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (DECISION_TESTS_DIR / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs


def test_scenario_cases_are_globally_unique_and_whitelisted() -> None:
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    doubles_used: set[str] = set()
    for record in loaded:
        for spec in record.doubles.values():
            doubles_used.add(spec["name"])
    assert doubles_used <= set(_whitelist()), "only whitelisted doubles may appear"
    import json

    manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    assert set(manual) <= {r.case for r in loaded}, "manual expectations may only pin recorded cases"
    assert len(manual) == EXPECTED_MANUAL_TOTAL
