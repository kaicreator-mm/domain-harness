"""W02 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件在参照录制完成后即可独立运行；不导入 ``domain_harness.session``。
含「活文件 ↔ 记录内嵌 manual」的精确交叉核对与四种负例自证（改 value、改 note、
删顶层键、多顶层键都必须失败）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict, records
from dh_oracle.manifest import verify_manifest

SESSION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = SESSION_TESTS_DIR / "reference"
DOUBLES_PATH = SESSION_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = SESSION_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {
    "session-route": 19,
    "session-recognition": 22,
    "session-context": 40,
    "session-resource": 14,
    "session-node": 36,
    "session-runtime": 47,  # 37 + 8 HYG2 control cases + 2 HYG2-A1 maxWallMs cases
    "session-model": 12,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = EXPECTED_CASES


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def _loaded() -> list[Any]:
    return load_records(REFERENCE_DIR / "ts-record-a.jsonl", whitelist=_whitelist())


def test_reference_a_and_b_exist_and_are_byte_identical() -> None:
    raw_a = (REFERENCE_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REFERENCE_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert b"\r" not in raw_a and raw_a.endswith(b"\n")


def test_manifest_verifies_hashes_and_recomputed_summary() -> None:
    checked = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    assert checked["equal"] is True
    assert checked["manual_total"] == EXPECTED_MANUAL_TOTAL
    assert checked["manual_mismatch"] == []


def test_records_load_strictly_with_expected_families_and_sha() -> None:
    loaded = _loaded()
    assert len(loaded) == EXPECTED_CASES
    per_family: dict[str, int] = {}
    for record in loaded:
        per_family[record.scenario] = per_family.get(record.scenario, 0) + 1
    assert per_family == EXPECTED_FAMILIES
    assert all(r.ts_sha == TS_SHA for r in loaded)
    assert len({r.case for r in loaded}) == EXPECTED_CASES


def _families_cross_check(manifest: dict[str, Any], loaded: list[Any]) -> None:
    """manifest 的 ``families`` 必须与记录按 ``record.scenario`` 统计的族直方图逐项一致。

    RV2-W02-2 的核心断言：录制器旧实现「manifest 存在即跳过 families」会让重录残留上一轮
    的旧族映射（首轮 160 条的 6 族），与 176 条记录的实际直方图矛盾；此断言把 manifest 的
    族映射、记录直方图、``EXPECTED_FAMILIES`` 常量与总数四方钉死为一致。
    """
    histogram: dict[str, int] = {}
    for record in loaded:
        histogram[record.scenario] = histogram.get(record.scenario, 0) + 1
    families = manifest.get("families")
    assert isinstance(families, dict), "manifest.families must be a JSON object"
    assert families == histogram, (
        "manifest.families must equal the per-scenario histogram of the records: "
        f"manifest={families} records={histogram}"
    )
    assert sum(families.values()) == len(loaded) == EXPECTED_CASES, (
        "manifest.families total must equal the record count and EXPECTED_CASES: "
        f"sum={sum(families.values())} records={len(loaded)} expected={EXPECTED_CASES}"
    )
    assert EXPECTED_FAMILIES == histogram, (
        "EXPECTED_FAMILIES constant must equal the recorded family histogram: "
        f"constant={EXPECTED_FAMILIES} records={histogram}"
    )


def test_manifest_families_equal_record_histogram() -> None:
    manifest = json.loads((REFERENCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    _families_cross_check(manifest, _loaded())


def test_negative_stale_manifest_family_count_fails_cross_check() -> None:
    """RV2-W02-2 负例自证：把 manifest 某个族计数改回陈旧值（session-node 28）必须失败。"""
    manifest = json.loads((REFERENCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    mutated["families"]["session-node"] = 28
    try:
        _families_cross_check(mutated, _loaded())
    except AssertionError:
        return
    raise AssertionError("stale family count in manifest must fail the families cross check")


def test_every_manual_expectation_matches_ts_reference() -> None:
    for record in _loaded():
        assert record.manual is not None, record.case
        assert diff_manual(record.manual, record.expected) == [], record.case


def test_every_note_carries_source_line_basis_and_corrections_marked() -> None:
    """逐条 note 带 ``file:line`` 依据；修正条目带 ``CORRECTION:`` 前缀说明。

    note 的行号依据允许两种书写：完整 ``<file>.ts:<line>`` 或源文件别名
    （``composition:``/``runtime:``/``node:``/``resource-control:``/``contract:`` 等）；
    少数纯驱动机制条目以 ``driver-mechanics`` 标记豁免。
    """
    import re

    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    corrections = [case for case, entry in live.items() if "CORRECTION:" in entry.get("note", "")]
    # 37 条来自首轮 A′/C′ 协议；3 条来自本轮 C′（2 条 result 槽位笔误 + 1 条 fx 补录）
    assert len(corrections) == 40
    basis = re.compile(r'[A-Za-z_-]+[.]ts:[0-9]'
        r'|(composition|runtime|resource-control|node|contract|recognition|scope|remaining'
        r'|reserveCall|close|complete|deliver|admit|execute|routeWorkflow|managedRootCharge'
        r'|fixedNode|safeDetail|feedback|terminal|frame|validate|budget)[ ]*:[ ]*[0-9]')
    # 纯驱动机制/算术换算的三条 note：其值由参照观察本身交叉核对（diff_manual 全绿），不另附行号
    exempt = {
        'session-route/outcome-via-input-tv': '输入 TV 直传 outcome，无行号依据的驱动机制条目',
        'session-node/knowledge-resolves-and-runs': '镜像算术（mirror*2），值由参照观察交叉核对',
        'session-runtime/evidence-required-late-failure': 'open/candidate 事件计数语义，值由参照观察交叉核对',
        'session-model/retry-success-after-retryable-failure': '模型调用预算余额（8/9、7/8）为计费公式算术，值由参照观察交叉核对',
        'session-model/output-overrun-stops-clock': '时钟取消传播语义，值由参照观察交叉核对',
    }
    assert len(exempt) <= 5
    for case, entry in live.items():
        note = entry.get("note", "")
        assert basis.search(note) or case in exempt, (
            f"{case}: note lacks a source file:line basis and is not in the documented exempt set"
        )


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (SESSION_TESTS_DIR / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs
    assert "manual/expectations.json -text" in attrs


def test_scenario_cases_are_globally_unique_and_whitelisted() -> None:
    loaded = _loaded()
    cases = [r.case for r in loaded]
    assert len(set(cases)) == len(cases)
    whitelist = _whitelist()
    for record in loaded:
        for role, spec in record.doubles.items():
            assert spec.get("name") in whitelist or spec.get("name") == "session-plan"


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    """活文件 ↔ 记录内嵌 ``manual`` 的精确交叉核对：事后改动活文件任何条目都会在此暴露。"""
    loaded = _loaded()
    checked = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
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
    assert not set(live) & without_manual, "records without embedded manual must have no live entry"
    assert len(live) == checked["manual_total"] == EXPECTED_MANUAL_TOTAL
    # 逐条结构完全相等：含 note、kind、value 等全部键，键集合与取值（含类型）逐位一致
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], f"{case}: live manual entry differs from embedded"
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case]), (
            f"{case}: live manual entry is not canonically identical to the embedded manual"
        )
    # 用 diff_manual 逐条重算的不符清单 == manifest 的 manual_mismatch
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in loaded
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == checked["manual_mismatch"], "recomputed mismatch list must equal manifest manual_mismatch"


# ---------------------------------------------------------------------------
# 四种负例自证：交叉核对必须对任何手工期望漂移失败。

def _cross_check(live_text: str) -> None:
    """复刻 test_live_manual_file_equals_embedded_manual_exactly 的核心断言（用于负例自证）。"""
    loaded = _loaded()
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
    mutated["session-route/does-not-exist"] = dict(sorted(mutated.items())[0][1])
    try:
        _cross_check(json.dumps(mutated, ensure_ascii=True))
    except AssertionError:
        return
    raise AssertionError("adding an unknown top-level key must fail the live/embedded cross check")
