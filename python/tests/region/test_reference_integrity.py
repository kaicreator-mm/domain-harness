"""W03 TS 参照文件自身的完整性与双录一致性核对（不依赖 Python 候选实现）。

本文件在参照录制完成后即可独立运行；不导入 ``domain_harness.region``。
含 #1986 CTRL-OBS-15 要求的 ``families`` 直方图交叉核对与两条注入负例自证
（某族计数 −1、总数不变的两族互挪）。
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dh_oracle import canonical_json, diff_manual, load_records, loads_strict, records
from dh_oracle.manifest import compare_record_files, verify_manifest

REGION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_DIR = REGION_TESTS_DIR / "reference"
DOUBLES_PATH = REGION_TESTS_DIR / "ts" / "doubles.json"
MANUAL_PATH = REGION_TESTS_DIR / "manual" / "expectations.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_FAMILIES = {
    "region-slot": 23,
    "region-slot-write": 16,
    "region-slot-read": 35,
    "region-bind": 17,
    "region-run": 18,
    "region-proposal": 47,
    "region-model": 8,
    "region-failure-channels": 6,
}
EXPECTED_CASES = sum(EXPECTED_FAMILIES.values())
EXPECTED_MANUAL_TOTAL = 170


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


def _loaded(path: Path = REFERENCE_DIR / "ts-record-a.jsonl") -> list[Any]:
    return load_records(path, whitelist=_whitelist())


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


def _families_cross_check(manifest: dict[str, Any], loaded: list[Any]) -> None:
    """manifest 的 ``families`` 必须与 a（及 b）记录按 ``record.scenario`` 统计的直方图一致。

    #1986 CTRL-OBS-15：manifest 族计数、记录直方图、cases 总数三方逐项钉死。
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
    assert sum(families.values()) == len(loaded) == manifest["records"]["a"]["cases"], (
        "manifest.families total must equal the record count and the manifest cases entry: "
        f"sum={sum(families.values())} records={len(loaded)}"
    )
    assert EXPECTED_FAMILIES == histogram, (
        f"EXPECTED_FAMILIES constant must equal the recorded histogram: constant={EXPECTED_FAMILIES}"
        f" records={histogram}"
    )


def test_manifest_families_equal_record_histogram_for_a_and_b() -> None:
    manifest = json.loads((REFERENCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    loaded_a = _loaded(REFERENCE_DIR / "ts-record-a.jsonl")
    loaded_b = _loaded(REFERENCE_DIR / "ts-record-b.jsonl")
    _families_cross_check(manifest, loaded_a)
    # b 录与 a 录逐字节一致已单独断言；直方图按 b 自身再核一遍。
    histogram_b: dict[str, int] = {}
    for record in loaded_b:
        histogram_b[record.scenario] = histogram_b.get(record.scenario, 0) + 1
    assert manifest["families"] == histogram_b


def test_negative_family_count_minus_one_fails_cross_check() -> None:
    """注入负例 (h)：某族计数 −1 必须失败（CTRL-OBS-15）。"""
    manifest = json.loads((REFERENCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    mutated["families"]["region-slot"] = manifest["families"]["region-slot"] - 1
    try:
        _families_cross_check(mutated, _loaded())
    except AssertionError:
        return
    raise AssertionError("family count minus one in manifest must fail the families cross check")


def test_negative_family_swap_preserving_total_fails_cross_check() -> None:
    """注入负例 (i)：总数不变地把一条从 region-slot 挪到 region-proposal 必须失败。"""
    manifest = json.loads((REFERENCE_DIR / "manifest.json").read_text(encoding="utf-8"))
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    mutated["families"]["region-slot"] = manifest["families"]["region-slot"] - 1
    mutated["families"]["region-proposal"] = manifest["families"]["region-proposal"] + 1
    try:
        _families_cross_check(mutated, _loaded())
    except AssertionError:
        return
    raise AssertionError("total-preserving family swap in manifest must fail the families cross check")


def test_records_load_strictly_with_expected_families_and_sha() -> None:
    loaded = _loaded()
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
    for record in _loaded():
        if record.manual is None:
            continue
        covered += 1
        assert record.manual.get("note"), f"{record.case} manual expectation needs a note"
        assert diff_manual(record.manual, record.expected) == [], f"{record.case} manual mismatch"
    assert covered == EXPECTED_MANUAL_TOTAL


def test_every_note_carries_source_line_basis_and_corrections_marked() -> None:
    """逐条 note 带 ``file:line`` 依据；26 条修正条目带 ``CORRECTION:`` 说明。"""
    import re

    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    corrections = [case for case, entry in live.items() if "CORRECTION:" in entry.get("note", "")]
    # 26 条来自第一轮的 outcome 投影形状修正；1 条来自第二轮 twice note 机制归因更正。
    assert len(corrections) == 27
    basis = re.compile(r"workflow-[a-z-]+\.ts:[0-9]|managed-runtime\.ts:[0-9]|scenarios\.mjs:[0-9]")
    missing = [case for case, entry in live.items() if not basis.search(entry.get("note", ""))]
    assert missing == [], f"notes without file:line basis: {missing}"


def test_gitattributes_protects_reference_bytes() -> None:
    attrs = (REGION_TESTS_DIR / ".gitattributes").read_text(encoding="utf-8")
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
    assert set(manual) <= {r.case for r in loaded}, "manual expectations may only pin recorded cases"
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


def test_negative_live_manual_value_change_fails_cross_check() -> None:
    """负例自证：改 value 必须失败。"""
    import copy

    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    mutated = copy.deepcopy(live)
    mutated["region-slot/create-and-identity"]["value"]["v"][0][1]["v"] = True
    try:
        embedded = {r.case: r.manual for r in _loaded() if r.manual is not None}
        assert mutated["region-slot/create-and-identity"] == embedded["region-slot/create-and-identity"]
    except AssertionError:
        return
    raise AssertionError("changed value in live manual must fail the exact cross check")


def test_negative_live_manual_note_change_fails_cross_check() -> None:
    """负例自证：改 note 必须失败。"""
    import copy

    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    mutated = copy.deepcopy(live)
    mutated["region-slot/create-and-identity"]["note"] = "tampered note"
    try:
        embedded = {r.case: r.manual for r in _loaded() if r.manual is not None}
        assert mutated["region-slot/create-and-identity"] == embedded["region-slot/create-and-identity"]
    except AssertionError:
        return
    raise AssertionError("changed note in live manual must fail the exact cross check")


def test_negative_live_manual_missing_top_key_fails_cross_check() -> None:
    """负例自证：删顶层键必须失败。"""
    import copy

    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    mutated = copy.deepcopy(live)
    del mutated["region-slot/create-and-identity"]
    try:
        embedded = {r.case: r.manual for r in _loaded() if r.manual is not None}
        assert set(mutated) == set(embedded)
    except AssertionError:
        return
    raise AssertionError("missing top-level key in live manual must fail the exact cross check")


def test_negative_live_manual_extra_top_key_fails_cross_check() -> None:
    """负例自证：多顶层键必须失败。"""
    import copy

    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    mutated = copy.deepcopy(live)
    mutated["region-slot/not-recorded"] = {"note": "bogus", "kind": "return", "value": None}
    try:
        embedded = {r.case: r.manual for r in _loaded() if r.manual is not None}
        assert set(mutated) <= set(embedded)
    except AssertionError:
        return
    raise AssertionError("extra top-level key in live manual must fail the exact cross check")
