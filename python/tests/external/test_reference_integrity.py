"""N01 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

含「活文件 ``manual/expectations.json`` ↔ 记录内嵌 ``manual``」的精确交叉核对与四种负例自证
（改 value、改 note、删顶层键、多顶层键都必须失败）。协议顺序见 README：提交 A（场景 + 初版
手工期望）→ 提交 B（首录，31 条不符原样保留）→ 提交 C（CORRECTION，只改手工期望）→ 提交 D
（重录，不符清零）。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict
from dh_oracle.manifest import compare_record_files, verify_manifest
from dh_oracle.records import load_doubles_whitelist

from .helpers import (
    EXTERNAL_DOUBLES_PATH,
    EXTERNAL_MANIFEST_PATH,
    EXTERNAL_MANUAL_PATH,
    EXTERNAL_REFERENCE_A,
    EXTERNAL_REFERENCE_B,
    TS_SHA,
)

REFERENCE_DIR = EXTERNAL_MANIFEST_PATH.parent
EXPECTED_FAMILIES = {
    "external-endpoint": 59,
    "external-transport": 40,
    "external-run": 62,
    "external-boundary": 17,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = 178

# 协议四步的提交（正式工位 task/python-v0.1.0-N01 分支）。
COMMIT_A_INITIAL_EXPECTATIONS = "245ce859"
COMMIT_B_FIRST_RECORDING = "59734772"
COMMIT_C_CORRECTION = "70a8c21e"
COMMIT_D_RERECORD = "24deb105"


def _whitelist() -> dict[str, set[str]]:
    return load_doubles_whitelist(EXTERNAL_DOUBLES_PATH)


def test_reference_a_and_b_exist_and_are_byte_identical() -> None:
    raw_a = Path(EXTERNAL_REFERENCE_A).read_bytes()
    raw_b = Path(EXTERNAL_REFERENCE_B).read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a
    assert raw_a.endswith(b"\n")
    compared = compare_record_files(
        Path(EXTERNAL_REFERENCE_A), Path(EXTERNAL_REFERENCE_B)
    )
    assert compared == {"equal": True, "env_only": False, "diff_cases": []}


def test_manifest_verifies_hashes_and_recomputed_summary() -> None:
    manifest = verify_manifest(REFERENCE_DIR, EXTERNAL_DOUBLES_PATH)
    assert manifest["protocol"] == "dh-oracle/manifest/v1"
    assert manifest["ts_sha"] == TS_SHA
    assert manifest["equal"] is True
    assert manifest["manual_total"] == EXPECTED_MANUAL_TOTAL
    assert manifest["families"] == EXPECTED_FAMILIES
    assert manifest["manual_mismatch"] == []


def test_records_load_strictly_with_expected_families_and_sha() -> None:
    loaded = load_records(EXTERNAL_REFERENCE_A, whitelist=_whitelist())
    assert len(loaded) == EXPECTED_CASES
    assert len({r.case for r in loaded}) == EXPECTED_CASES
    for record in loaded:
        assert record.ts_sha == TS_SHA
        assert record.scenario in EXPECTED_FAMILIES
        assert record.manual is not None
        assert record.ts_sha == TS_SHA and record.env["node"].startswith("v22")
    by_family = {name: sum(1 for r in loaded if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_every_manual_expectation_matches_ts_reference() -> None:
    loaded = load_records(EXTERNAL_REFERENCE_A, whitelist=_whitelist())
    for record in loaded:
        assert record.manual is not None, record.case
        note_sources = ("standard-external-workflow.ts", "standard-workflow-http.ts", "standard-http.ts",
                        "native-workflow-composition.ts", "model-json.ts", "workflow-resource-control.ts")
        assert any(src in record.manual["note"] for src in note_sources), record.case
        assert diff_manual(record.manual, record.expected) == [], record.case


def test_gitattributes_protects_reference_bytes() -> None:
    attr_text = (Path(EXTERNAL_REFERENCE_A).parents[1] / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attr_text
    assert "reference/*.json -text" in attr_text
    assert "manual/expectations.json -text" in attr_text


def test_scenario_cases_are_globally_unique_and_whitelisted() -> None:
    loaded = load_records(EXTERNAL_REFERENCE_A, whitelist=_whitelist())
    cases = [r.case for r in loaded]
    assert len(cases) == len(set(cases))
    whitelist = _whitelist()
    for record in loaded:
        for role, spec in record.doubles.items():
            assert spec["name"] in whitelist, (record.case, role)


def test_reference_inputs_use_placeholder_port_and_test_marker_credentials() -> None:
    loaded = load_records(EXTERNAL_REFERENCE_A, whitelist=_whitelist())
    for record in loaded:
        text = json.dumps(record.input)
        # URL 只允许端口占位 127.0.0.1:0（或合法的非法 URL 样例）；活端口绝不进记录。
        assert "127.0.0.1:" not in text.replace("127.0.0.1:0", ""), (record.case, text[:200])
        headers = _find_headers(record.input[0])
        if headers is not None and headers.get("t") == "obj":
            for name, payload in headers["v"]:
                value = payload.get("v")
                if name == "authorization" and payload.get("t") == "str":
                    # 凭据只允许明显的本地测试标记，绝无真实密钥。
                    assert "local-test" in value, (record.case, value)


def test_readme_references_protocol_commits_and_draft_recording_note() -> None:
    readme = (Path(__file__).resolve().parents[2] / "src" / "domain_harness" / "external" / "README.md").read_text(
        encoding="utf-8"
    )
    # README「参照与手工期望交叉核对」一节必须引用提交 B（首录）与提交 C（修正）的 SHA。
    assert COMMIT_B_FIRST_RECORDING in readme
    assert COMMIT_C_CORRECTION in readme
    assert COMMIT_A_INITIAL_EXPECTATIONS in readme and COMMIT_D_RERECORD in readme
    # 且写明草稿区首录没有保留、正式工位按协议顺序重走四步提交。
    assert "草稿区首录没有保留" in readme
    assert "初版手工期望" in readme
    assert "31" in readme


def _find_headers(tv: Any, depth: int = 0) -> Any:
    """在用例 spec 里找 headers 字段（endpoint 族没有，transport/run-http 族有）。"""
    if depth > 6 or not isinstance(tv, dict):
        return None
    if tv.get("t") == "obj":
        pairs = {k: p for k, p in tv["v"]}
        if "headers" in pairs:
            return pairs["headers"]
        for pair in tv["v"]:
            found = _find_headers(pair[1], depth + 1)
            if found is not None:
                return found
    if tv.get("t") == "arr":
        for item in tv["v"]["items"]:
            found = _find_headers(item[1], depth + 1)
            if found is not None:
                return found
    return None


# ---------------------------------------------------------------- 活文件交叉核对


def _live_manual_errors(live: dict[str, Any], embedded_by_case: dict[str, Any],
                        without_manual: set[str], manual_total: int) -> list[str]:
    """交叉核对规则（与 ``test_live_manual_file_equals_embedded_manual_exactly`` 相同），
    返回错误清单以便负例自证复用。"""
    errors: list[str] = []
    if set(live) != set(embedded_by_case):
        errors.append(
            "keys: extra=" + repr(sorted(set(live) - set(embedded_by_case)))
            + " missing=" + repr(sorted(set(embedded_by_case) - set(live)))
        )
    if set(live) & without_manual:
        errors.append("records without embedded manual must have no live entry")
    if len(live) != manual_total:
        errors.append(f"entry count {len(live)} != manual_total {manual_total}")
    for case in sorted(set(live) & set(embedded_by_case)):
        if live[case] != embedded_by_case[case]:
            errors.append(f"{case}: live manual entry differs from the embedded manual")
        elif canonical_json(live[case]) != canonical_json(embedded_by_case[case]):
            errors.append(f"{case}: live manual entry is not canonically identical")
    return errors


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    loaded = load_records(EXTERNAL_REFERENCE_A, whitelist=_whitelist())
    manifest = verify_manifest(REFERENCE_DIR, EXTERNAL_DOUBLES_PATH)
    live = loads_strict(EXTERNAL_MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    assert isinstance(live, dict), "manual expectations file must be a JSON object"
    embedded_by_case = {r.case: r.manual for r in loaded if r.manual is not None}
    without_manual = {r.case for r in loaded if r.manual is None}
    assert not without_manual
    errors = _live_manual_errors(live, embedded_by_case, without_manual, manifest["manual_total"])
    assert errors == []
    # 条数 = manual_total；键集合不多不少（_live_manual_errors 的键检查已覆盖）。
    assert len(live) == EXPECTED_MANUAL_TOTAL
    # 用 diff_manual 逐条重算的不符清单 == manifest 的 manual_mismatch（此处应为空）。
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == manifest["manual_mismatch"] == []
    # 修正链路的提交 SHA：首录（B，31 条不符原样保留）与修正（C，只改手工期望）。
    assert len(COMMIT_B_FIRST_RECORDING) == 8 and len(COMMIT_C_CORRECTION) == 8
    assert len(COMMIT_A_INITIAL_EXPECTATIONS) == 8 and len(COMMIT_D_RERECORD) == 8


def _assert_mutation_breaks_cross_check(mutate) -> None:
    loaded = load_records(EXTERNAL_REFERENCE_A, whitelist=_whitelist())
    manifest = verify_manifest(REFERENCE_DIR, EXTERNAL_DOUBLES_PATH)
    live = loads_strict(EXTERNAL_MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    mutated = copy.deepcopy(live)
    mutate(mutated)
    embedded_by_case = {r.case: r.manual for r in loaded if r.manual is not None}
    without_manual = {r.case for r in loaded if r.manual is None}
    errors = _live_manual_errors(mutated, embedded_by_case, without_manual, manifest["manual_total"])
    assert errors, "the mutation must break the live-manual cross-check"


def test_negative_changed_value_breaks_cross_check() -> None:
    def mutate(live: dict[str, Any]) -> None:
        case = next(iter(live))
        entry = live[case]
        if entry.get("kind") == "return":
            # 把 value 顶层 TV 的第一个键值改成不等值。
            value = entry["value"]
            first_pair = value["v"][0]
            first_pair[1] = {"t": "str", "v": "tampered-value"}

    _assert_mutation_breaks_cross_check(mutate)


def test_negative_changed_note_breaks_cross_check() -> None:
    def mutate(live: dict[str, Any]) -> None:
        case = next(iter(live))
        live[case]["note"] = live[case]["note"] + " tampered"

    _assert_mutation_breaks_cross_check(mutate)


def test_negative_removed_top_level_key_breaks_cross_check() -> None:
    def mutate(live: dict[str, Any]) -> None:
        case = next(iter(live))
        del live[case]

    _assert_mutation_breaks_cross_check(mutate)


def test_negative_extra_top_level_key_breaks_cross_check() -> None:
    def mutate(live: dict[str, Any]) -> None:
        live["external-endpoint/not-a-recorded-case"] = {"note": "extra", "kind": "return", "value": None}

    _assert_mutation_breaks_cross_check(mutate)
