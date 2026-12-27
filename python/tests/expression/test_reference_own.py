"""本任务自有录制的 364 条 B04 边界 TS 参照、双录一致性、清单与手工期望核对。"""
from __future__ import annotations

import json
from typing import Any

import pytest
from dh_oracle import decode, diff_manual, manifest as oracle_manifest
from dh_oracle.doubles import Context
from dh_oracle.observe import observe
from dh_oracle.tagged import loads_strict

from .helpers import (
    EVAL,
    INPUT,
    INVALID,
    LIMIT,
    MANUAL_PATH,
    OWN_DOUBLES_PATH,
    OWN_MANIFEST_PATH,
    OWN_REFERENCE_A,
    OWN_REFERENCE_B,
    OWN_REFERENCE_DIR,
    TS_SHA,
    call_candidate,
    is_special_record,
    load_own_records,
    run_candidate_record,
)

OWN_A = load_own_records("a")
BY_CASE = {r.case: r for r in OWN_A}


def test_own_reference_has_364_unique_expression_records() -> None:
    assert len(OWN_A) == 364
    assert len(BY_CASE) == 364
    assert all(r.scenario == "expression" for r in OWN_A)
    assert all(r.ts_sha == TS_SHA for r in OWN_A)
    assert OWN_REFERENCE_A.name == "ts-record-a.jsonl"
    assert OWN_REFERENCE_B.name == "ts-record-b.jsonl"
    # 按任务书约定不重复提交 A01 的 inventory.json。
    assert not (OWN_REFERENCE_DIR / "inventory.json").exists()


def test_own_reference_double_record_byte_identical_and_manifest_verified() -> None:
    raw_a = OWN_REFERENCE_A.read_bytes()
    raw_b = OWN_REFERENCE_B.read_bytes()
    assert raw_a == raw_b, "a/b 两次独立录制必须逐字节相同"
    assert b"\r" not in raw_a, "参照记录必须严格 LF 行尾"
    assert raw_a.endswith(b"\n")
    assert all(b < 128 for b in raw_a), "线码文本必须为 ASCII（非 ASCII 以转义表示）"

    verified = oracle_manifest.verify_manifest(str(OWN_REFERENCE_DIR), whitelist=str(OWN_DOUBLES_PATH))
    assert verified["equal"] is True
    assert verified["manual_total"] == 304
    assert verified["manual_mismatch"] == []
    assert verified["records"]["a"]["cases"] == 364
    assert verified["records"]["b"]["cases"] == 364
    assert verified["records"]["a"]["sha256"] == verified["records"]["b"]["sha256"]


def test_own_reference_embedded_manual_matches_committed_manual_file() -> None:
    manual_disk = loads_strict(MANUAL_PATH.read_text(encoding="utf-8"), "/manual")
    assert len(manual_disk) == 304
    records_with_manual = {r.case for r in OWN_A if r.manual is not None}
    assert set(manual_disk) == records_with_manual
    for r in OWN_A:
        assert r.manual == manual_disk.get(r.case), r.case

    throw_codes = {
        m["value"]["v"]["message"]
        for m in manual_disk.values()
        if m["kind"] == "throw"
    }
    assert throw_codes == {INVALID, LIMIT, INPUT, EVAL}
    kinds = {m["kind"] for m in manual_disk.values()}
    assert kinds == {"return", "throw"}
    for case, m in manual_disk.items():
        assert isinstance(m["note"], str) and "standard-expression.ts" in m["note"], case
    # 手工期望先于首录提交；唯一一处初稿算术笔误按协议在独立后续提交修正并留痕，TS expected 未改。
    corrected = manual_disk["expression-b04/ast-nodes-exact-count"]
    assert "CORRECTION:" in corrected["note"]


def test_own_reference_manual_driven_against_python_candidate_directly() -> None:
    """额外核对：手工期望（独立手写依据源码推导）与候选直接比较也全部满足。"""
    manual_records = [r for r in OWN_A if r.manual is not None]
    assert len(manual_records) == 304
    for r in manual_records:
        args = [decode(tv, f"/input/{i}") for i, tv in enumerate(r.input)]
        obs = observe(lambda _ctx, rr=r, a=args: call_candidate(rr, a), Context(r.doubles))
        # observation 的值与 expected 已一致（参数化测试保证），此处复核 manual 的子集字段。
        diffs = diff_manual(r.manual, obs)
        assert diffs == [], f"{r.case}: manual vs candidate diffs = {diffs!r}"


@pytest.mark.parametrize("record", OWN_A, ids=lambda r: r.case)
def test_own_reference_b04_parity(record) -> None:
    obs = run_candidate_record(record)
    if record.manual is not None:
        assert diff_manual(record.manual, obs) == [], f"manual mismatch on {record.case}"


def test_candidate_dispatch_branches_partition_all_364_records() -> None:
    """确保每条记录都走与 TS ``run`` 对应的调用方式，没有漏分流或错分流。"""
    buckets = {"err_shape": [], "multi_call": [], "special": [], "two_arg": [], "three_arg": []}
    for r in OWN_A:
        if r.case.startswith("expression-b04/err-shape-"):
            buckets["err_shape"].append(r)
        elif r.case.startswith("expression-b04/multi-call-"):
            buckets["multi_call"].append(r)
        elif is_special_record(r):
            buckets["special"].append(r)
        elif len(r.input) == 2:
            buckets["two_arg"].append(r)
        elif len(r.input) == 3:
            buckets["three_arg"].append(r)
        else:
            raise AssertionError(f"unclassified record {r.case}")

    assert len(buckets["err_shape"]) == 4
    assert len(buckets["multi_call"]) == 1
    # 16 个 A01 SPECIALS x 3 位置 + 3 个 EXTRA_OPTIONS x options 位置 = 51。
    assert len(buckets["special"]) == 51
    assert len(buckets["two_arg"]) == 1
    assert buckets["two_arg"][0].case == "expression-b04/options-omitted-two-args"
    assert len(buckets["three_arg"]) == 364 - 4 - 1 - 51 - 1
    total = sum(len(v) for v in buckets.values())
    assert total == 364


def test_expected_and_manual_observations_carry_zero_traces() -> None:
    for r in OWN_A:
        e = r.expected
        assert e.events == [] and e.effects == [] and e.cost == {}
        assert e.clock == [] and e.ids == [] and e.authz == []

def _families_cross_check(manifest: dict[str, Any], loaded: list[Any], label: str = "a") -> None:
    """manifest 的 ``families`` 必须与记录按 ``record.scenario`` 统计的族直方图逐项一致。

    session ``test_reference_integrity.py::_families_cross_check`` 同款断言（HYG3a K，
    HYG2 独立 Validation 负例 (p) 的同类缺口：expression 此前没有 ``families`` 断言，
    改坏 manifest 族计数后入口仍全绿）。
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


def test_own_manifest_families_equal_record_histogram_a_and_b() -> None:
    manifest = json.loads(OWN_MANIFEST_PATH.read_text(encoding="utf-8"))
    _families_cross_check(manifest, OWN_A, label="a")
    _families_cross_check(manifest, load_own_records("b"), label="b")


def test_own_negative_stale_manifest_family_count_fails_cross_check() -> None:
    """负例自证（HYG3a K）：manifest 族计数陈旧（expression 少 1）必须失败。"""
    manifest = json.loads(OWN_MANIFEST_PATH.read_text(encoding="utf-8"))
    mutated = dict(manifest)
    mutated["families"] = dict(manifest["families"])
    mutated["families"]["expression"] -= 1
    try:
        _families_cross_check(mutated, OWN_A, label="a")
    except AssertionError:
        return
    raise AssertionError("stale family count in manifest must fail the families cross check")
