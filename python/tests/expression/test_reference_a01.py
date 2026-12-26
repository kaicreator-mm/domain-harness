"""A01 已录制的 114 条 ``expression`` TS 参照记录驱动 Python ``BoundedExpressionElement``。"""
from __future__ import annotations

import pytest
from dh_oracle import diff_manual, diff_observation
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .helpers import (
    EVAL,
    INPUT,
    INVALID,
    LIMIT,
    TS_SHA,
    call_candidate,
    is_special_record,
    load_a01_expression_records,
    run_candidate_record,
    run_reference,
)

A01_RECORDS = load_a01_expression_records()
BY_CASE = {r.case: r for r in A01_RECORDS}


def test_a01_expression_reference_count_and_shape() -> None:
    assert len(A01_RECORDS) == 114
    assert len(BY_CASE) == 114
    assert all(r.scenario == "expression" for r in A01_RECORDS)
    assert all(r.ts_sha == TS_SHA for r in A01_RECORDS)
    # 18 条非线码特殊对象用例（6 种特殊值 x 3 个参数位置）。
    assert sum(1 for r in A01_RECORDS if is_special_record(r)) == 18
    assert sum(1 for r in A01_RECORDS if r.manual is not None) == 35
    kinds = {r.expected.kind for r in A01_RECORDS}
    assert kinds == {"return", "throw"}
    thrown_codes = {
        r.expected.value["v"]["message"]
        for r in A01_RECORDS
        if r.expected.kind == "throw"
    }
    assert thrown_codes == {INVALID, LIMIT, INPUT, EVAL}
    # 所有参照预期都无外部副作用轨迹。
    for r in A01_RECORDS:
        assert r.expected.events == [] and r.expected.effects == []
        assert r.expected.cost == {} and r.expected.clock == [] and r.expected.ids == [] and r.expected.authz == []


@pytest.mark.parametrize("oracle_records", ["expression"], indirect=True)
def test_shared_oracle_records_fixture_selects_same_114(oracle_records) -> None:
    assert len(oracle_records) == 114
    assert {r.case for r in oracle_records} == set(BY_CASE)


@pytest.mark.parametrize("record", A01_RECORDS, ids=lambda r: r.case)
def test_a01_expression_reference_parity(record) -> None:
    obs = run_candidate_record(record)
    if record.manual is not None:
        assert diff_manual(record.manual, obs) == [], f"manual diff on {record.case}"


def test_shared_reference_runner_fixture_still_supported(reference_runner) -> None:
    for case in [
        "expression/literal-int",
        "expression/div-by-zero",
        "expression/short-circuit-and",
        "expression/special-getter-limits-options",
        "expression/special-promise-ast",
        "expression/special-proxy-options",
    ]:
        record = BY_CASE[case]
        obs = reference_runner(record, lambda _ctx, args, rec=record: call_candidate(rec, args))
        assert obs.kind == record.expected.kind


@pytest.mark.parametrize(
    "case,bad_run,expected_locator",
    [
        ("expression/literal-int", lambda _c, _a: 0, "/actual/value/v"),
        ("expression/literal-int", lambda _c, _a: "1", "/actual/value/t"),
        ("expression/literal-int", lambda _c, _a: True, "/actual/value/t"),
        ("expression/literal-int", lambda _c, _a: (_ for _ in ()).throw(TypeError(LIMIT)), "/actual/kind"),
        ("expression/get-missing", lambda _c, _a: (_ for _ in ()).throw(TypeError(INVALID)), "/actual/value/v/message"),
        ("expression/get-missing", lambda _c, _a: None, "/actual/kind"),
    ],
)
def test_reference_comparator_detects_value_type_and_error_code_tampering(case, bad_run, expected_locator) -> None:
    with pytest.raises(AssertionError) as info:
        run_reference(BY_CASE[case], bad_run)
    assert expected_locator in str(info.value), str(info.value)


def test_reference_comparator_detects_host_side_effect_traces() -> None:
    """证明若实现产生了事件/外部效果/时钟等宿主轨迹，观察比较一定报差异（不会漏报）。"""
    record = BY_CASE["expression/literal-int"]

    def dirty_run(ctx: Context):
        ctx.events.append((len(ctx.events), "host-call", {"t": "str", "v": "x"}))
        ctx.effects["network"] = ctx.effects.get("network", 0) + 1
        ctx.clock.append(123)
        return 1.0

    ctx = Context(record.doubles)
    obs = observe(dirty_run, ctx)
    diffs = diff_observation(record.expected, obs, "/actual")
    paths = {d.path for d in diffs}
    assert any(p.startswith("/actual/events") for p in paths), paths
    assert any(p.startswith("/actual/effects") for p in paths), paths
    assert any(p.startswith("/actual/clock") for p in paths), paths
