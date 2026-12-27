"""I02 全部 210 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异。

参照在录制完成后即可独立运行；候选实现在 :mod:`interaction_test_support` 内按需导入。
"""
from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, decode, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe
from dh_oracle.tagged import encode

from . import interaction_test_support

INTERACTION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = INTERACTION_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = INTERACTION_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = INTERACTION_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 217
EXPECTED_FAMILIES = {
    "protocol-boundary": 77,
    "clarification-fields": 60,
    "clarification-validate": 18,
    "interaction-submit": 40,
    "interactive-recognition": 22,
}


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_interaction_matches_ts_reference(record: Any) -> None:
    decoded_args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)
    observation = observe(
        lambda run_ctx: asyncio.wait_for(
            interaction_test_support.run_scenario_case(record.scenario, record.case, run_ctx, decoded_args),
            timeout=30.0,
        ),
        ctx,
    )
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    picks = [0, 70, 130, 145, 170, 185, 200, -1]
    for index in picks:
        record = records_b[index]
        decoded_args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
        ctx = Context(record.doubles)
        observation = observe(
            lambda run_ctx: asyncio.wait_for(
                interaction_test_support.run_scenario_case(record.scenario, record.case, run_ctx, decoded_args),
                timeout=30.0,
            ),
            ctx,
        )
        assert diff_observation(record.expected, observation, "/actual") == [], record.case


def test_reference_suite_covers_all_families_and_expected_counts() -> None:
    assert len(RECORDS) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES
    kinds = {r.expected.kind for r in RECORDS}
    assert kinds == {"return", "throw"}


def test_semantic_checklist_is_represented_in_reference() -> None:
    """Controller 场景清单的关键语义都必须能指到至少一条参照。"""
    cases = {r.case for r in RECORDS}

    def has(prefix: str) -> bool:
        return any(case.startswith(prefix) for case in cases)

    for reason in ("EVIDENCE_FAILED", "DECISION_FAILED", "LIMIT", "INVALID_MAPPING", "CANDIDATE_FAILED",
                   "STALE_CANDIDATES", "INVALID_PROMPT", "PREFILL_FAILED"):
        assert has(f"clarification-fields/"), reason
    for name in ("ready-no-fields", "evidence-failed", "decision-failed", "decision-unresolved",
                 "decision-conflict", "decision-blocked", "limit-fields-257", "invalid-template-decision-key",
                 "candidates-stale-revision", "no-submission-required-choice-empty-submit-only",
                 "prefill-async-function-rejected", "resolved-choice-prefill-skip", "applicable-conflict-field"):
        assert f"clarification-fields/{name}" in cases, name
    for name in ("values-submit-mapped", "values-revise-mapped", "other-text", "identity-copy-failed",
                 "bindings-count-mismatch-failed", "current-prompt-identity-mismatch-failed", "values-order-preserved"):
        assert f"clarification-validate/{name}" in cases, name
    for name in ("wrong-intent-then-valid", "stale-old-prompt-rejected", "bad-value-invalid-then-valid",
                 "sync-duplicate-already-settled", "no-pending-while-running"):
        assert f"interaction-submit/{name}" in cases, name
    for name in ("cancel-while-waiting", "cancel-during-notify-after-submit", "sync-duplicate-already-settled",
                 "response-snapshot-isolated-once", "concurrent-resolve-unjoined", "notify-throw-fails",
                 "budget-wait-short", "budget-reply-short", "budget-effect-call-short", "budget-effect-step-short",
                 "budget-exact", "repeat-decision-latest-valid", "invalidate-listed-key-only",
                 "invalidate-current-key-invalidates", "second-run-already-run-and-stale-scope",
                 "invalid-decision-both-paths", "invalid-forged-clarification-element"):
        assert f"interaction-submit/{name}" in cases, name
    for name in ("bound-clarification-values-mapped", "bound-clarification-other-revise-text",
                 "binding-failed-tampered-accessor", "checkpoint-reclarify-complete", "wait-cancel-independent-root",
                 "handle-unknown-after-cancel-kept", "signal-shared-legacy-arity", "runin-attached-complete-scope-closed",
                 "runin-unmanaged-root-denied", "runin-depth-exhausted-denied", "decide-non-complete-passthrough",
                 "handle-non-complete-passthrough"):
        assert f"interactive-recognition/{name}" in cases, name
    assert "interactive-recognition/decide-non-complete-passthrough" in cases, "decide 直通 ASK/WAIT/REJECT/UNKNOWN/FAILED"
    assert "interactive-recognition/handle-non-complete-passthrough" in cases, "handle 直通五种非 COMPLETE"


def test_original_input_round_trip_through_tagged_wire() -> None:
    """原始输入按线码往返：解码后的实参再编码回线码与记录逐字节一致。"""
    for record in RECORDS:
        for i, tv in enumerate(record.input):
            decoded = decode(tv, f"/input/{i}")
            re_encoded = encode(decoded, f"/input/{i}")
            assert re_encoded == tv, f"{record.case} input {i} round trip"


def test_published_forms_have_single_intent_and_monotonic_revisions() -> None:
    """发布过的表单序列：intentId 经双射重命名后为单一意图、revision 逐发布严格递增。"""
    checked = 0
    for record in RECORDS:
        if record.scenario not in ("interaction-submit", "interactive-recognition"):
            continue
        projection = records.tagged.decode(record.expected.value, "/expected/value")
        if "prompts" not in projection:
            continue
        prompts = projection["prompts"]
        intents = {prompt["intentId"] for prompt in prompts}
        assert len(intents) <= 1, f"{record.case}: {sorted(intents)}"
        revisions = [prompt["revision"] for prompt in prompts]
        assert len(revisions) == len(set(revisions)), record.case
        assert revisions == sorted(revisions), f"{record.case}: {revisions}"
        checked += 1
    assert checked >= 60
