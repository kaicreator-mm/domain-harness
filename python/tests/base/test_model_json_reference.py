"""全部 171 条 ``model-json`` TS 参照记录驱动 ``parse_json`` / ``snapshot_json``，断言零差异。"""
from __future__ import annotations

import inspect

import pytest

from conftest import DOUBLES_PATH, REFERENCE_PATH, run_reference
from dh_oracle import load_records, records, specials
from domain_harness.base import parse_json, snapshot_json


def _model_json_records():
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    loaded = load_records(REFERENCE_PATH, whitelist=whitelist)
    return [r for r in loaded if r.scenario == "model-json"]


MODEL_JSON_RECORDS = _model_json_records()


def _is_special_case(record) -> bool:
    prefix = "model-json/snapshot/"
    if not record.case.startswith(prefix):
        return False
    name = record.case[len(prefix):]
    # 特殊构造记录在 TS 中以 [E(name), E(max)] 编码输入，并在运行时调用 SPECIALS[name]()。
    return name in specials.SPECIALS and record.input[0]["t"] == "str"


@pytest.mark.parametrize("record", MODEL_JSON_RECORDS, ids=lambda r: r.case)
def test_model_json_reference(record) -> None:
    if record.case.startswith("model-json/parse/"):
        def run(_ctx, args):
            return parse_json(args[0], args[1])
    else:
        assert record.case.startswith("model-json/snapshot/")
        special = _is_special_case(record)

        def run(_ctx, args):
            value = specials.build(args[0]) if special else args[0]
            try:
                return snapshot_json(value, args[1])
            finally:
                # The A01 ``promise`` double is a coroutine that the candidate must reject without
                # awaiting. Whoever built it closes it, so CPython does not report it as never awaited
                # at some later, unrelated collection (and no warning filter is needed anywhere).
                if inspect.iscoroutine(value):
                    value.close()

    run_reference(record, run)


def test_model_json_coverage_is_exactly_171_and_covers_all_specials() -> None:
    assert len(MODEL_JSON_RECORDS) == 171
    assert len({r.case for r in MODEL_JSON_RECORDS}) == 171
    special_cases = [r for r in MODEL_JSON_RECORDS if _is_special_case(r)]
    snapshot_wire_or_special = [
        r for r in MODEL_JSON_RECORDS
        if r.case.startswith("model-json/snapshot/") and r.input[0]["t"] == "str"
        and r.case[len("model-json/snapshot/"):] in specials.SPECIALS
    ]
    assert {r.case for r in special_cases} == {r.case for r in snapshot_wire_or_special}
    assert len(special_cases) == len(specials.SPECIALS)
    parse_cases = [r for r in MODEL_JSON_RECORDS if r.case.startswith("model-json/parse/")]
    snapshot_cases = [r for r in MODEL_JSON_RECORDS if r.case.startswith("model-json/snapshot/")]
    assert len(parse_cases) + len(snapshot_cases) == 171
    assert len(parse_cases) + len(snapshot_cases) == len(MODEL_JSON_RECORDS)
    # 确认参照内确实含 return 与 throw 两类观察
    kinds = {r.expected.kind for r in MODEL_JSON_RECORDS}
    assert kinds == {"return", "throw"}
