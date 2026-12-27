"""M02 全部 94 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异。

含失败码、回调计数、记录序列与事件载荷；终态类别全覆盖与原始输入往返另有专项断言。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .typed_test_support import run_python_candidate

TYPED_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = TYPED_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = TYPED_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = TYPED_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 94  # 93 + 1 HYG2 scoreSemantics-null case
EXPECTED_FAMILIES = {
    "typed-decision-valid": 10,
    "typed-decision-unknown": 12,
    "typed-decision-adapter": 21,
    "typed-decision-id": 17,  # +1 HYG2 scoreSemantics-null case
    "typed-decision-semantics": 9,
    "typed-decision-effects": 6,
    "typed-decision-request": 19,
}


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


def _replay(record: Any) -> Any:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    return observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_typed_decision_matches_ts_reference(record: Any) -> None:
    observation = _replay(record)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    # 抽查每族首/中/尾各一条；b 录与 a 录逐字节一致由 test_reference_integrity 验证。
    picks = [0, 9, 14, 24, 33, 41, 55, 60, 66, -1]
    for index in picks:
        record = records_b[index]
        assert diff_observation(record.expected, _replay(record), "/actual") == [], record.case


def test_reference_suite_covers_all_families_and_expected_counts() -> None:
    assert len(RECORDS) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_semantic_checklist_is_represented_in_reference() -> None:
    """L3 验证入口的每一项都必须能指到至少一条参照。"""
    cases = {r.case for r in RECORDS}

    def has(prefix: str) -> bool:
        return any(case.startswith(prefix) for case in cases)

    assert has("typed-decision-valid/choice-without-score"), "有效选择"
    assert has("typed-decision-valid/abstain-single-key"), "弃权是 COMPLETE(abstain)"
    assert has("typed-decision-valid/choice-negative-finite-score-with-semantics"), "声明语义的有限负分"
    assert has("typed-decision-valid/choice-with-score-and-semantics"), "带分选择（有 scoreSemantics）"
    assert has("typed-decision-semantics/undeclared-positive-score"), "带分选择（无 scoreSemantics）"
    assert has("typed-decision-adapter/stale-current-initial-false"), "适配器过期（调用前）"
    assert has("typed-decision-adapter/stale-current-after-inference"), "适配器过期（推理后）"
    assert has("typed-decision-unknown/unknown-candidate-id"), "未知候选"
    assert has("typed-decision-unknown/score-nan-with-semantics"), "非有限分值"
    assert has("typed-decision-adapter/infer-sync-throw"), "推理抛错"
    assert has("typed-decision-adapter/timeout-resolves-after-timer"), "超时"
    assert has("typed-decision-adapter/root-aborted-before-call"), "根取消"
    assert has("typed-decision-adapter/recorddecision-rejected-control-required"), "recordDecision 非 COMPLETE"
    assert has("typed-decision-request/candidates-empty"), "请求非法分支"
    assert has("typed-decision-request/request-bytes-overflow"), "snapshot_json 请求侧超限"
    assert has("typed-decision-unknown/response-bytes-overflow-inference-failed"), "snapshot_json 响应侧超限"
    assert has("typed-decision-effects/reject-unknown-no-actions"), "拒绝结果不触发动作"
    assert has("typed-decision-effects/record-sequence-complete-choice"), "recordDecision 调用序列"
    assert has("typed-decision-id/adapter-id-512-emoji-ok"), "id 长度按 UTF-16 码元（原串）"
    assert has("typed-decision-id/adapter-id-513-emoji-invalid"), "UTF-16 上限越界"
    assert has("typed-decision-id/adapter-id-bom-only-invalid"), "ECMAScript trim 去 U+FEFF"
    assert has("typed-decision-id/adapter-id-nel-only-ok"), "ECMAScript trim 不去 U+0085/U+001C–U+001F"
    assert has("typed-decision-id/adapter-revision-trailing-spaces-1025-invalid"), "上限量未裁剪原串"
    assert has("typed-decision-adapter/timeout-then-root-cancel-returns-cancelled"), "超时后根取消（两者都已发生）"


def test_outcome_status_coverage_over_reference() -> None:
    """六态里本元素可产生的每一种终态在参照中都有归属明确的用例。"""
    status_of_case = {
        "typed-decision-valid/choice-without-score": "COMPLETE",
        "typed-decision-valid/abstain-single-key": "COMPLETE",
        "typed-decision-unknown/unknown-candidate-id": "UNKNOWN",
        "typed-decision-adapter/stale-current-initial-false": "UNKNOWN",
        "typed-decision-adapter/root-aborted-before-call": "FAILED",
        "typed-decision-adapter/timeout-resolves-after-timer": "FAILED",
        "typed-decision-adapter/recorddecision-rejected-control-required": "FAILED",
        "typed-decision-request/candidates-empty": "FAILED",
        "typed-decision-unknown/null-result-inference-failed": "FAILED",
    }

    def _outcome_status(expected: Any) -> str:
        projected = {pair[0]: pair[1] for pair in expected.value["v"]}
        outcome = {pair[0]: pair[1] for pair in projected["outcome"]["v"]}
        return outcome["status"]["v"]

    by_case = {r.case: r.expected for r in RECORDS}
    for case, status in status_of_case.items():
        expected = by_case[case]
        assert expected.kind == "return", case
        assert _outcome_status(expected) == status, f"{case}: {_outcome_status(expected)} != {status}"
    throw_cases = [r.case for r in RECORDS if r.expected.kind == "throw"]
    assert len(throw_cases) == 12, throw_cases  # +1 HYG2 scoreSemantics-null ctor throw
    assert all(case.startswith(("typed-decision-adapter/ctor-", "typed-decision-id/"))
               for case in throw_cases), throw_cases


def test_decoded_input_round_trips_to_same_wire() -> None:
    """原始输入往返：decode → encode 必须逐位还原 TV（replay 与录制端读同一 wire）。"""
    for record in RECORDS:
        for index, tv in enumerate(record.input):
            decoded = records.tagged.decode(tv, f"/roundtrip/{record.case}/{index}")
            assert records.tagged.encode(decoded, f"/roundtrip/{record.case}/{index}") == tv, (
                f"{record.case} input[{index}] does not round-trip"
            )
