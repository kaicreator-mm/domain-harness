"""I01 全部 188 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异（含失败码、错误文案、回调计数）。"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .decision_test_support import run_python_candidate

DECISION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = DECISION_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = DECISION_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = DECISION_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 188


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_decision_matches_ts_reference(record: Any) -> None:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    observation = observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    # 抽查每族首/中/尾各一条，b 录与 a 录逐字节一致已由 test_reference_integrity 验证。
    picks = [0, 60, 95, 130, 165, -1]
    for index in picks:
        record = records_b[index]
        decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
        ctx = Context(record.doubles)
        observation = observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)
        assert diff_observation(record.expected, observation, "/actual") == [], record.case


def test_reference_suite_covers_all_families_and_expected_counts() -> None:
    assert len(RECORDS) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in
                 ("standard-evidence", "standard-evidence-invalidate", "standard-decision", "standard-candidates")}
    assert by_family == {
        "standard-evidence": 66,
        "standard-evidence-invalidate": 24,
        "standard-decision": 39,
        "standard-candidates": 59,
    }


def test_semantic_checklist_is_represented_in_reference() -> None:
    """Controller 场景清单的关键语义都必须能指到至少一条参照。"""
    cases = {r.case for r in RECORDS}

    def has(prefix: str) -> bool:
        return any(case.startswith(prefix) for case in cases)

    assert has("standard-evidence/stale-revision"), "同一键的过期修订"
    assert has("standard-evidence/conflicting-known"), "相互矛盾"
    assert has("standard-evidence/unknown-and-known"), "未知"
    assert has("standard-evidence/not-applicable-with-known"), "明确否定（not-applicable）"
    assert has("standard-evidence/validity-without-asof"), "有 validity 无 as_of"
    assert has("standard-evidence/recommendation-in-proposals"), "recommendation 只进 proposals"
    assert has("standard-evidence/limit-maxitems"), "max_items 触限"
    assert has("standard-candidates/limit-labels"), "标签触限"
    assert has("standard-candidates/json-bytes-exact"), "65536 字节边界"
    assert has("standard-candidates/maxvisited-exact"), "max_visited 触限"
    assert has("standard-candidates/maxreturned-exact"), "max_returned 触限"
    assert has("standard-evidence/invalidate-cycle"), "依赖环"
    assert has("standard-evidence/invalidate-empty-changed"), "changed 为空"
    assert has("standard-evidence/invalidate-explicit-chain"), "changed 非空时未声明键失效"
    for status in ("next", "ready", "blocked", "unresolved", "conflict"):
        assert any(case.startswith("standard-decision/") and f"-{status}" in case for case in cases), status
    assert has("standard-decision/same-priority-input-order"), "同优先级取输入顺序第一个"
