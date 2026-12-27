"""M02 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

含活文件 ``manual/expectations.json`` ↔ 记录内嵌 ``manual`` 的精确交叉核对与四种负例自证
（改 value、改 note、删顶层键、多顶层键都必须失败）。本文件在参照录制完成后即可独立运行；
不导入 ``domain_harness.typed``。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict, records
from dh_oracle.manifest import compare_record_files, verify_manifest

TYPED_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = TYPED_TESTS_DIR / "reference"
DOUBLES_PATH = TYPED_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = TYPED_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {
    "typed-decision-valid": 10,
    "typed-decision-unknown": 12,
    "typed-decision-adapter": 21,
    "typed-decision-id": 17,  # +1 HYG2 scoreSemantics-null case
    "typed-decision-semantics": 9,
    "typed-decision-effects": 6,
    "typed-decision-request": 19,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = 94  # 93 + 1 HYG2 scoreSemantics-null expectation


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def _loaded() -> list[Any]:
    return load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())


def _cross_check_problems(live: dict[str, Any], loaded: list[Any], manual_total: int) -> list[str]:
    """活文件 ↔ 内嵌 manual 的交叉核对（与专项测试同一判定逻辑，供负例自证复用）。"""
    problems: list[str] = []
    embedded_by_case = {record.case: record.manual for record in loaded if record.manual is not None}
    without_manual = {record.case for record in loaded if record.manual is None}
    if set(live) != set(embedded_by_case):
        problems.append(
            "keys: extra=" + ",".join(sorted(set(live) - set(embedded_by_case)))
            + " missing=" + ",".join(sorted(set(embedded_by_case) - set(live))))
    if set(live) & without_manual:
        problems.append("records without embedded manual must have no live entry")
    if len(live) != manual_total:
        problems.append(f"count: {len(live)} != manual_total {manual_total}")
    for case in sorted(set(live) & set(embedded_by_case)):
        if live[case] != embedded_by_case[case]:
            problems.append(f"structure: {case}")
        elif canonical_json(live[case]) != canonical_json(embedded_by_case[case]):
            problems.append(f"canonical: {case}")
    return problems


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
    loaded = _loaded()
    assert len(loaded) == EXPECTED_CASES
    assert len({record.case for record in loaded}) == EXPECTED_CASES
    for record in loaded:
        assert record.ts_sha == TS_SHA
        assert record.scenario in EXPECTED_FAMILIES
        assert record.env == {"node": "v22.23.3", "platform": "win32", "arch": "x64"}
    by_family = {name: sum(1 for record in loaded if record.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_every_manual_expectation_matches_ts_reference() -> None:
    covered = 0
    for record in _loaded():
        if record.manual is None:
            continue
        covered += 1
        assert record.manual.get("note"), f"{record.case} manual expectation needs a note"
        assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"
    assert covered == EXPECTED_MANUAL_TOTAL


def test_throw_records_are_plain_errors_with_contract_code() -> None:
    throws = {record.case: record.expected.value for record in _loaded() if record.expected.kind == "throw"}
    assert len(throws) == 12  # +1 HYG2 scoreSemantics-null ctor throw
    for case, value in throws.items():
        assert value["t"] == "err", case
        assert value["v"]["name"] == "Error", case
        assert value["v"]["message"] == "TYPED_DECISION_ADAPTER_INVALID", case
        assert value["v"]["fields"] == [], case


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (TYPED_TESTS_DIR / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs
    assert "manual/expectations.json -text" in attrs


def test_scenario_cases_are_globally_unique_and_whitelisted() -> None:
    loaded = _loaded()
    doubles_used: set[str] = set()
    for record in loaded:
        for spec in record.doubles.values():
            doubles_used.add(spec["name"])
    assert doubles_used <= set(_whitelist()), "only whitelisted doubles may appear"
    manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    assert set(manual) <= {record.case for record in loaded}, "manual expectations may only pin recorded cases"
    assert len(manual) == EXPECTED_MANUAL_TOTAL


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    """活文件 ↔ 记录内嵌 ``manual`` 的精确交叉核对：事后改动活文件任何条目都会在此暴露。

    ``reference/`` 中内嵌的 ``manual`` 受 record ``digest`` 保护，但活文件
    ``manual/expectations.json`` 只在本测试与它逐条比对后才同样受保护。
    """
    loaded = _loaded()
    manifest = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    assert isinstance(live, dict), "manual expectations file must be a JSON object"
    assert _cross_check_problems(live, loaded, manifest["manual_total"]) == []
    embedded_by_case = {record.case: record.manual for record in loaded if record.manual is not None}
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], f"{case}: live manual entry differs from embedded"
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case]), (
            f"{case}: live manual entry is not canonically identical to the embedded manual")
    recomputed = [
        {"case": record.case, "diffs": [str(diff) for diff in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == manifest["manual_mismatch"], (
        "recomputed manual mismatch list must equal manifest manual_mismatch")


def test_cross_check_rejects_value_mutation() -> None:
    """负例自证一：改任一条目内嵌 ``value`` 的 TV → 交叉核对必须报出差异。"""
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    case = "typed-decision-valid/choice-without-score"
    mutated = json.loads(json.dumps(live))
    mutated[case]["value"] = {"t": "str", "v": "tampered"}
    problems = _cross_check_problems(mutated, _loaded(), EXPECTED_MANUAL_TOTAL)
    assert any(problem == f"structure: {case}" for problem in problems), problems


def test_cross_check_rejects_note_mutation() -> None:
    """负例自证二：改任一条目的 ``note``（依据行号）→ 交叉核对必须报出差异。"""
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    case = sorted(live)[0]
    mutated = json.loads(json.dumps(live))
    mutated[case]["note"] = mutated[case]["note"] + "（被篡改）"
    problems = _cross_check_problems(mutated, _loaded(), EXPECTED_MANUAL_TOTAL)
    assert any(problem == f"structure: {case}" for problem in problems), problems


def test_cross_check_rejects_missing_top_level_key() -> None:
    """负例自证三：删掉一个顶层 case 键 → 交叉核对必须报出键缺失与条数不符。"""
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    mutated = dict(live)
    removed = sorted(mutated)[0]
    del mutated[removed]
    problems = _cross_check_problems(mutated, _loaded(), EXPECTED_MANUAL_TOTAL)
    assert any(problem.startswith("keys:") and removed in problem for problem in problems), problems
    assert any(problem.startswith("count:") for problem in problems), problems


def test_cross_check_rejects_extra_top_level_key() -> None:
    """负例自证四：多出一个未知顶层 case 键 → 交叉核对必须报出键多余。"""
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    mutated = dict(live)
    mutated["typed-decision-valid/not-a-recorded-case"] = {"note": "ghost", "kind": "return"}
    problems = _cross_check_problems(mutated, _loaded(), EXPECTED_MANUAL_TOTAL)
    assert any(problem.startswith("keys:") and "not-a-recorded-case" in problem for problem in problems), problems
