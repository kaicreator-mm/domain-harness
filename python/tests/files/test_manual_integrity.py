"""CTRL-OBS-4（#1986）：活文件 ``manual/expectations.json`` ↔ 内嵌 ``manual`` 精确交叉核对。

B02 的 246 条手工期望原先只写在 ``ts/scenarios.mjs`` 的用例定义里（录制时内嵌进参照并受
record ``digest`` 保护），pytest 不读任何活文件；本测试把按参照内嵌 ``manual`` 导出的活文件
``manual/expectations.json`` 与内嵌值逐条比对（做法同 I01
``decision/test_reference_integrity.py::test_live_manual_file_equals_embedded_manual_exactly``
与 CTRL-OBS-1 的 actor 版本），事后篡改活文件任何条目（值、note、增删键）都会在此暴露。

本文件只核对参照与手工期望文件自身，不导入候选 ``domain_harness.files`` 实现。
"""
from __future__ import annotations

import json
from typing import Any

from dh_oracle import canonical_json, diff_manual, loads_strict
from dh_oracle.manifest import verify_manifest

from . import helpers

MANUAL_PATH = helpers.FILES_TEST_DIR / "manual" / "expectations.json"
EXPECTED_MANUAL_TOTAL = 246

RECORDS = helpers.load_reference("a")


def test_live_manual_file_equals_embedded_manual_exactly() -> None:
    manifest = verify_manifest(helpers.REFERENCE_DIR, whitelist=helpers.load_doubles_whitelist())
    live = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual/expectations.json")
    assert isinstance(live, dict), "manual expectations file must be a JSON object"
    embedded_by_case = {r.case: r.manual for r in RECORDS if r.manual is not None}
    without_manual = {r.case for r in RECORDS if r.manual is None}
    # 顶层键集合不多不少：活文件键恰为参照里带 manual 的 case 集合
    assert set(live) == set(embedded_by_case), (
        "live manual keys must equal the recorded manual cases exactly"
        f"; extra={sorted(set(live) - set(embedded_by_case))}"
        f", missing={sorted(set(embedded_by_case) - set(live))}"
    )
    # manual 为 None 的记录在活文件里没有对应键
    assert not set(live) & without_manual, "records without embedded manual must have no live entry"
    # 活文件条数 == manifest 的 manual_total
    assert len(live) == manifest["manual_total"] == EXPECTED_MANUAL_TOTAL, (
        "live manual entry count must equal manifest manual_total"
    )
    # 逐条结构完全相等：含 note 在内的全部键与取值（含类型）逐位一致
    for case in sorted(embedded_by_case):
        assert live[case] == embedded_by_case[case], (
            f"{case}: live manual entry differs from the embedded manual"
        )
        assert canonical_json(live[case]) == canonical_json(embedded_by_case[case]), (
            f"{case}: live manual entry is not canonically identical to the embedded manual"
        )
    # diff_manual 重算的不符清单 == manifest 的 manual_mismatch
    recomputed = [
        {"case": record.case, "diffs": [str(d) for d in diff_manual(record.manual, record.expected)]}
        for record in RECORDS
        if record.manual is not None and diff_manual(record.manual, record.expected)
    ]
    assert recomputed == manifest["manual_mismatch"], (
        "recomputed manual mismatch list must equal manifest manual_mismatch"
    )


def test_gitattributes_protects_manual_bytes() -> None:
    attrs = (helpers.FILES_TEST_DIR / ".gitattributes").read_text(encoding="utf-8")
    assert "reference/*.jsonl -text" in attrs
    assert "reference/*.json -text" in attrs
    assert "manual/expectations.json -text" in attrs

def _families_cross_check(manifest: dict[str, Any], loaded: list[Any], label: str = "a") -> None:
    """manifest 的 ``families`` 必须与记录按 ``record.scenario`` 统计的族直方图逐项一致。

    session ``test_reference_integrity.py::_families_cross_check`` 同款断言（HYG3a K，
    HYG2 独立 Validation 负例 (p) 的同类缺口：http 无任何 ``families`` 断言，改坏 manifest
    族计数后入口仍全绿；files 此前同样没有）。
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
    assert sum(families.values()) == len(loaded) == manifest["records"][label]["cases"], (
        "manifest.families total must equal the record count and manifest cases: "
        f"sum={sum(families.values())} records={len(loaded)} "
        f"cases={manifest['records'][label]['cases']}"
    )


def test_manifest_families_equal_record_histogram_a_and_b() -> None:
    manifest = json.loads(helpers.MANIFEST_PATH.read_text(encoding="utf-8"))
    _families_cross_check(manifest, RECORDS, label="a")
    _families_cross_check(manifest, helpers.load_reference("b"), label="b")


def test_negative_stale_manifest_family_count_fails_cross_check() -> None:
    """负例自证（HYG3a K）：manifest 某族计数陈旧（files-read-yaml 少 1）必须失败。"""
    manifest = json.loads(helpers.MANIFEST_PATH.read_text(encoding="utf-8"))
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    mutated["families"]["files-read-yaml"] -= 1
    try:
        _families_cross_check(mutated, RECORDS, label="a")
    except AssertionError:
        return
    raise AssertionError("stale family count in manifest must fail the families cross check")


def test_negative_family_swap_with_equal_total_fails_cross_check() -> None:
    """负例自证（HYG3a K）：总数不变、两族互挪一条（read-yaml +1 / read-json -1）也必须失败。"""
    manifest = json.loads(helpers.MANIFEST_PATH.read_text(encoding="utf-8"))
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    mutated["families"]["files-read-yaml"] += 1
    mutated["families"]["files-read-json"] -= 1
    assert sum(mutated["families"].values()) == sum(manifest["families"].values())
    try:
        _families_cross_check(mutated, RECORDS, label="a")
    except AssertionError:
        return
    raise AssertionError("family swap with unchanged total must fail the families cross check")
