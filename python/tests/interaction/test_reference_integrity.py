"""I02 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件不导入 ``domain_harness.interaction``；另含活文件 ``manual/expectations.json`` 与
记录内嵌 ``manual`` 的精确交叉核对及四种负例自证（改 value、改 note、删顶层键、多顶层键）。
"""
from __future__ import annotations

import json
from pathlib import Path

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict, records
from dh_oracle.manifest import compare_record_files, verify_manifest

INTERACTION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = INTERACTION_TESTS_DIR / "reference"
DOUBLES_PATH = INTERACTION_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = INTERACTION_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {
    "protocol-boundary": 77,
    "clarification-fields": 60,
    "clarification-validate": 18,
    "interaction-submit": 40,
    "interactive-recognition": 22,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = 217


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
        assert record.manual is not None, f"{record.case} must carry a manual expectation"
        covered += 1
        assert record.manual.get("note"), f"{record.case} manual expectation needs a note"
        assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"
    assert covered == EXPECTED_MANUAL_TOTAL


def test_throw_records_are_interaction_invalid_data_errors() -> None:
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    throws = {r.case: r.expected.value for r in loaded if r.expected.kind == "throw"}
    assert len(throws) == 58
    for case, value in throws.items():
        assert value["t"] == "err", case
        assert value["v"]["name"] == "Error", case
        assert value["v"]["fields"] == [], case
        assert value["v"]["message"] == "INTERACTION_INVALID_DATA", case


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (INTERACTION_TESTS_DIR / ".gitattributes").read_text(encoding="utf-8")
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
    assert set(live) == set(embedded_by_case), (
        "live manual keys must equal the recorded manual cases exactly"
        f"; extra={sorted(set(live) - set(embedded_by_case))}"
        f", missing={sorted(set(embedded_by_case) - set(live))}"
    )
    assert not set(live) & without_manual, "records without embedded manual must have no live entry"
    assert len(live) == manifest["manual_total"] == EXPECTED_MANUAL_TOTAL, (
        "live manual entry count must equal manifest manual_total"
    )
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], f"{case}: live manual entry differs from the embedded manual"
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case]), (
            f"{case}: live manual entry is not canonically identical to the embedded manual"
        )
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == manifest["manual_mismatch"], (
        "recomputed manual mismatch list must equal manifest manual_mismatch"
    )


# ---------------------------------------------------------------------------
# 四种负例自证：交叉核对必须对任何手工期望漂移失败。

def _cross_check(live_text: str) -> None:
    """复刻 test_live_manual_file_equals_embedded_manual_exactly 的核心断言（用于负例自证）。"""
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    live = loads_strict(live_text, "/manual/expectations.json")
    embedded_by_case = {r.case: r.manual for r in loaded if r.manual is not None}
    assert isinstance(live, dict)
    assert set(live) == set(embedded_by_case)
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], f"{case} differs"
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case])


def test_negative_mutation_of_value_fails_cross_check() -> None:
    mutated = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    case = sorted(mutated)[0]
    mutated[case]["value"] = {"t": "str", "v": "tampered"}
    try:
        _cross_check(json.dumps(mutated, ensure_ascii=True))
    except AssertionError:
        return
    raise AssertionError(f"mutating {case}.value must fail the live/embedded cross check")


def test_negative_mutation_of_note_fails_cross_check() -> None:
    mutated = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    case = sorted(mutated)[1]
    mutated[case]["note"] = mutated[case]["note"] + " tampered"
    try:
        _cross_check(json.dumps(mutated, ensure_ascii=True))
    except AssertionError:
        return
    raise AssertionError(f"mutating {case}.note must fail the live/embedded cross check")


def test_negative_removed_top_level_key_fails_cross_check() -> None:
    mutated = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    case = sorted(mutated)[2]
    del mutated[case]
    try:
        _cross_check(json.dumps(mutated, ensure_ascii=True))
    except AssertionError:
        return
    raise AssertionError(f"removing {case} must fail the live/embedded cross check")


def test_negative_added_top_level_key_fails_cross_check() -> None:
    mutated = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    mutated["protocol-boundary/does-not-exist"] = dict(sorted(mutated.items())[0][1])
    try:
        _cross_check(json.dumps(mutated, ensure_ascii=True))
    except AssertionError:
        return
    raise AssertionError("adding an unknown top-level key must fail the live/embedded cross check")
