"""B03 全部 301 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异（含浮点 binary64 位串、错误码、回调计数）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dh_oracle import diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .query_test_support import run_python_candidate

QUERY_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = QUERY_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = QUERY_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = QUERY_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_query_matches_ts_reference(record: Any) -> None:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    observation = observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs = {diffs!r}"


def test_reference_b_also_replayed_identically() -> None:
    # b 录与 a 录逐字节一致已由 test_reference_integrity 验证；这里再用 b 录驱动一遍候选抽查关键族。
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    for record in (records_b[0], records_b[100], records_b[200], records_b[-1]):
        decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
        ctx = Context(record.doubles)
        observation = observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)
        assert diff_observation(record.expected, observation, "/actual") == []


def test_reference_suite_covers_all_three_elements_and_expected_counts() -> None:
    assert len(RECORDS) == 301
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in
                 ("standard-query", "standard-vector", "standard-graph")}
    assert by_family == {"standard-query": 87, "standard-vector": 118, "standard-graph": 96}
