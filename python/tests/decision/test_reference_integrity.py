"""I01 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件在参照录制完成后即可独立运行；不导入 ``domain_harness.decision``。
"""
from __future__ import annotations

from pathlib import Path

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict, records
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
    assert "manual/expectations.json -text" in attrs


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


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    """活文件 ↔ 记录内嵌 ``manual`` 的精确交叉核对：事后改动活文件任何条目都会在此暴露。

    ``reference/`` 中内嵌的 ``manual`` 受 record ``digest`` 保护，但活文件
    ``manual/expectations.json`` 只在本测试与它逐条比对后才同样受保护。
    """
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    manifest = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    assert isinstance(live, dict), "manual expectations file must be a JSON object"
    embedded_by_case = {r.case: r.manual for r in loaded if r.manual is not None}
    without_manual = {r.case for r in loaded if r.manual is None}
    # 键集合不多不少：活文件顶层键恰为参照里带 manual 的 case 集合
    assert set(live) == set(embedded_by_case), (
        "live manual keys must equal the recorded manual cases exactly"
        f"; extra={sorted(set(live) - set(embedded_by_case))}"
        f", missing={sorted(set(embedded_by_case) - set(live))}"
    )
    # manual is None 的记录在活文件里没有对应键
    assert not set(live) & without_manual, "records without embedded manual must have no live entry"
    # 活文件条数 == manifest 的 manual_total
    assert len(live) == manifest["manual_total"] == EXPECTED_MANUAL_TOTAL, (
        "live manual entry count must equal manifest manual_total"
    )
    # 逐条结构完全相等：含 note、kind、value 等全部键，键集合与取值（含类型）逐位一致
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], (
            f"{case}: live manual entry differs from the embedded manual"
        )
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case]), (
            f"{case}: live manual entry is not canonically identical to the embedded manual"
        )
    # 用 diff_manual 逐条重算的不符清单 == manifest 的 manual_mismatch
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == manifest["manual_mismatch"], (
        "recomputed manual mismatch list must equal manifest manual_mismatch"
    )
