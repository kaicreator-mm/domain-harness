"""D01 全部 321 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异。

含失败码（rejected/unknown）、抛错文案、回调计数（effect-counter）与因果日志（recording-log）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .codec_test_support import run_python_candidate

CODEC_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = CODEC_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = CODEC_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = CODEC_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 321
EXPECTED_FAMILIES = {
    "codec-contract": 27,
    "codec-canonical": 63,
    "codec-digest": 21,
    "codec-pin": 27,
    "codec-limits": 55,
    "codec-value": 25,
    "codec-rebind": 46,
    "codec-definition": 34,
    "codec-artifact": 23,
}


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_codec_matches_ts_reference(record: Any) -> None:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    observation = observe(lambda run_ctx: run_python_candidate(record.case, run_ctx, decoded_args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    picks = [0, 30, 70, 110, 160, 210, 260, 300, -1]
    for index in picks:
        record = records_b[index]
        decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
        ctx = Context(record.doubles)
        observation = observe(lambda run_ctx: run_python_candidate(record.case, run_ctx, decoded_args), ctx)
        assert diff_observation(record.expected, observation, "/actual") == [], record.case


def test_reference_suite_covers_all_families_and_expected_counts() -> None:
    assert len(RECORDS) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_semantic_checklist_is_represented_in_reference() -> None:
    """任务书 §D 场景清单的关键语义都必须能指到至少一条参照。"""
    cases = {r.case for r in RECORDS}

    def has(prefix: str) -> bool:
        return any(case.startswith(prefix) for case in cases)

    assert has("codec-canonical/obj-key-sort-astral"), "非 BMP 键的 UTF-16 码元排序"
    assert has("codec-canonical/nested-mixed") and has("codec-canonical/empty-object"), "嵌套键与空值"
    assert has("codec-canonical/reject-negative-zero") and has("codec-canonical/reject-nan"), "-0/非有限数"
    assert has("codec-canonical/depth-exact-two") and has("codec-canonical/depth-over-two"), "深度触限/超一"
    assert has("codec-canonical/items-object-exact") and has("codec-canonical/items-object-over"), "条目触限/超一"
    assert has("codec-value/decode-unsorted-keys") and has("codec-value/decode-spaced-object"), "非规范编码"
    assert has("codec-value/decode-float-one-point-zero") and has("codec-value/decode-exponent-one-e-two"), "1.0/1e2"
    assert has("codec-digest/policy-digest-defaults"), "策略摘要"
    assert has("codec-pin/digest-key-order-insensitive"), "pin 摘要按 pinKeys 序"
    assert has("codec-limits/defaults-frozen"), "29 字段默认限额"
    assert has("codec-rebind/inspect-mutation-and-restore"), "声明修改后 PIN_MISMATCH"
    assert has("codec-rebind/registered-memory-identity"), "同 id/pin 新对象被 identity 拒绝"
    assert has("codec-definition/bind-wrong-pin-digest"), "错 pin 不进入恢复"
    assert has("codec-definition/bind-twin-pin-identity-conflict"), "同 pin 身份不同对象"
    assert has("codec-definition/bind-self-child-cycle"), "环"
    assert has("codec-definition/bind-chain-depth-bound"), "超深"
    assert has("codec-artifact/identity-extra-field"), "多余字段拒绝"
    assert has("codec-artifact/validate-no-runner"), "未登记 CONTROL_STOPPED"
    for code in ("INVALID_DEFINITION", "PIN_MISMATCH", "CODEC_INVALID", "BOUND_EXCEEDED",
                 "STORE_CORRUPT", "ARTIFACT_STALE", "CONTROL_STOPPED"):
        assert f"codec-contract/rejected-{code.lower().replace('_', '-')}" in cases, code
