"""D04 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件在参照录制完成后即可独立运行；不导入 ``domain_harness.memory``。
含 families 直方图三方交叉核对（manifest.families ↔ 逐条重算 ↔ 冻结期望）、两条变异自证
（改动记录期望 / 改动 manifest 汇总字段必须被检出），以及活文件
``manual/expectations.json`` ↔ 记录内嵌 ``manual`` 的精确交叉核对与四种负例自证。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict, records
from dh_oracle.manifest import compare_record_files, verify_manifest

MEMORY_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = MEMORY_TESTS_DIR / "reference"
DOUBLES_PATH = MEMORY_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = MEMORY_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {
    "memory-select": 36,
    "memory-required-fail": 9,
    "memory-optional-fail": 10,
    "memory-compact": 9,
    "memory-current": 10,
    "memory-artifact": 8,
    "memory-request": 14,
    "memory-scope": 9,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = 105


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def test_reference_a_and_b_exist_and_are_byte_identical() -> None:
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REFERENCE_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a
    assert raw_a.endswith(b"\n")
    compared = compare_record_files(REFERENCE_DIR / "ts-record-a.jsonl",
                                    REFERENCE_DIR / "ts-record-b.jsonl")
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
    # families 直方图三方交叉：逐条重算 == manifest.families == 冻结期望
    by_family = {name: sum(1 for r in loaded if r.scenario == name) for name in EXPECTED_FAMILIES}
    manifest = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    assert by_family == manifest["families"] == EXPECTED_FAMILIES
    assert sum(by_family.values()) == len(loaded)


def _mutation_a_detected(tmp_path: Path) -> bool:
    """变异自证 1：改动某条记录 expected 的一个叶子值后，严格加载器必须以 DIGEST_MISMATCH 拒绝。"""

    def mutate_first_str(node: Any) -> bool:
        if isinstance(node, dict):
            if node.get("t") == "str" and isinstance(node.get("v"), str) and node["v"]:
                node["v"] = node["v"] + " (tampered)"
                return True
            for child in node.values():
                if isinstance(child, (dict, list)) and mutate_first_str(child):
                    return True
        if isinstance(node, list):
            for child in node:
                if isinstance(child, (dict, list)) and mutate_first_str(child):
                    return True
        return False

    source = (REFERENCE_DIR / "ts-record-a.jsonl").read_text(encoding="utf-8").split("\n")
    lines = [line for line in source if line]
    mutated: list[str] = []
    for index, line in enumerate(lines):
        node = json.loads(line)
        if index == 0 and node.get("case") == "memory-select/required-only-accepted":
            assert mutate_first_str(node["expected"]["value"]) is True
        mutated.append(json.dumps(node, ensure_ascii=True, separators=(",", ":")))
    target = tmp_path / "mutated-a.jsonl"
    target.write_text("\n".join(mutated) + "\n", encoding="utf-8", newline="\n")
    try:
        load_records(target, whitelist=_whitelist())
    except records.ProtocolError as error:
        return error.code == "DIGEST_MISMATCH"
    return False


def _mutation_b_detected(tmp_path: Path) -> bool:
    """变异自证 2：改动 manifest 的 manual_total 后，verify_manifest 必须拒绝。"""
    import shutil

    sandbox = tmp_path / "ref"
    sandbox.mkdir()
    for name in ("ts-record-a.jsonl", "ts-record-b.jsonl", "manifest.json", "inventory.json"):
        shutil.copy(REFERENCE_DIR / name, sandbox / name)
    manifest = json.loads((sandbox / "manifest.json").read_text(encoding="utf-8"))
    manifest["manual_total"] = manifest["manual_total"] + 1
    (sandbox / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    try:
        verify_manifest(sandbox, DOUBLES_PATH)
    except records.ProtocolError as error:
        return error.code == "MANIFEST_SUMMARY_MISMATCH"
    return False


def test_reference_mutation_self_checks(tmp_path: Path) -> None:
    """两条变异自证：改动记录期望或 manifest 汇总必须被检出。"""
    assert _mutation_a_detected(tmp_path), "tampered expected must be rejected as DIGEST_MISMATCH"
    assert _mutation_b_detected(tmp_path), "tampered manual_total must be rejected by verify_manifest"


def test_every_manual_expectation_matches_ts_reference() -> None:
    covered = 0
    for record in load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist()):
        if record.manual is None:
            continue
        covered += 1
        assert record.manual.get("note"), f"{record.case} manual expectation needs a note"
        assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"
    assert covered == EXPECTED_MANUAL_TOTAL


def test_correction_notes_are_present_and_accounted() -> None:
    """修正协议：6 条带 CORRECTION: 记号（原值与依据），其余 99 条不得含该记号。"""
    manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    corrections = [case for case, entry in manual.items() if "CORRECTION:" in str(entry.get("note", ""))]
    assert sorted(corrections) == [
        "memory-artifact/artifact-no-runner-control-stopped",
        "memory-artifact/artifact-stale-before-call-no-verify",
        "memory-artifact/artifact-stale-in-callback-runner-mutates-before",
        "memory-artifact/artifact-unbound-root-artifact-stale-first",
        "memory-request/generate-stale-context-failed",
        "memory-request/generate-token-mismatch-failed",
    ]


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (MEMORY_TESTS_DIR / ".gitattributes").read_text(encoding="utf-8")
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


# ---------------------------------------------------------------- live manual cross-check


def _live_manual_problems(live_node: Any) -> list[str]:
    """活文件 ↔ 记录内嵌 ``manual`` 的精确交叉核对，返回问题清单。"""
    problems: list[str] = []
    loaded = load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())
    embedded_by_case = {r.case: r.manual for r in loaded if r.manual is not None}
    without_manual = {r.case for r in loaded if r.manual is None}
    if not isinstance(live_node, dict):
        return ["manual expectations file must be a JSON object"]
    if set(live_node) != set(embedded_by_case):
        extra = sorted(set(live_node) - set(embedded_by_case))
        missing = sorted(set(embedded_by_case) - set(live_node))
        problems.append(f"key sets differ; extra={extra[:3]} missing={missing[:3]}")
    if set(live_node) & without_manual:
        problems.append("records without embedded manual must have no live entry")
    if len(live_node) != EXPECTED_MANUAL_TOTAL:
        problems.append(f"live entry count {len(live_node)} != {EXPECTED_MANUAL_TOTAL}")
    for case in sorted(set(live_node) & set(embedded_by_case)):
        if live_node[case] != embedded_by_case[case]:
            problems.append(f"{case}: live manual entry differs from the embedded manual")
        elif canonical_json(live_node[case]) != canonical_json(embedded_by_case[case]):
            problems.append(f"{case}: live manual entry is not canonically identical")
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    manifest = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    if recomputed != manifest["manual_mismatch"]:
        problems.append("recomputed manual mismatch list must equal manifest manual_mismatch")
    return problems


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    assert _live_manual_problems(live) == []


def _mutated_live_manual(tmp_path: Path, mutate: Any) -> list[str]:
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    mutate(live)
    target = tmp_path / "expectations.json"
    target.write_text(json.dumps(live, ensure_ascii=True, separators=(",", ":")) + "\n",
                      encoding="utf-8", newline="\n")
    node = loads_strict(target.read_bytes().decode("utf-8"), "/manual/expectations.json")
    return _live_manual_problems(node)


def test_live_manual_negative_self_checks(tmp_path: Path) -> None:
    """四种负例自证：改 value、改 note、删顶层键、多顶层键都必须在交叉核对中失败。"""

    def change_value(live: dict[str, Any]) -> None:
        live["memory-select/required-only-accepted"]["value"] = {"t": "str", "v": "tampered"}

    def change_note(live: dict[str, Any]) -> None:
        live["memory-select/required-only-accepted"]["note"] = "tampered note"

    def drop_top_level_key(live: dict[str, Any]) -> None:
        live.pop("memory-select/required-only-accepted")

    def add_top_level_key(live: dict[str, Any]) -> None:
        live["memory-select/not-a-recorded-case"] = {"note": "extra", "kind": "return",
                                                     "value": {"t": "null", "v": None}}

    for mutate in (change_value, change_note, drop_top_level_key, add_top_level_key):
        problems = _mutated_live_manual(tmp_path, mutate)
        assert problems, f"mutation {mutate.__name__} must be detected"
