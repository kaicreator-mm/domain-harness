"""D04 全部 105 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异。

含失败码（rejected/unknown）、抛错文案（``DH_CONTEXT_SCOPE``）、回调计数（effect-counter）
与因果日志（recording-log）；b 录在关键族上重放一致；原始输入往返。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .memory_test_support import run_python_candidate

MEMORY_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = MEMORY_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = MEMORY_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = MEMORY_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 105
EXPECTED_FAMILIES = {
    "memory-select": 36,
    "memory-required-fail": 9,
    "memory-optional-fail": 10,
    "memory-compact": 9,
    "memory-current": 10,
    "memory-artifact": 8,
    "memory-request": 14,
    "memory-scope": 9,
}


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_memory_matches_ts_reference(record: Any) -> None:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    observation = observe(lambda run_ctx: run_python_candidate(record.case, run_ctx, decoded_args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    picks = [0, 1, 30, 45, 55, 65, 75, 90, 104, -1]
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
    """L3 验证入口的关键语义都能指到至少一条参照。"""
    cases = {r.case for r in RECORDS}

    def has(prefix: str) -> bool:
        return any(case.startswith(prefix) for case in cases)

    # 必需/可选混合选择与顺序
    assert has("memory-select/required-then-optional-order")
    # 正好触限与超一项（maxItems / maxBytes / maxExaminedItems）
    assert has("memory-select/exact-max-items-complete")
    assert has("memory-select/over-max-items-optional-truncated")
    assert has("memory-select/bytes-exact-fit-two-items")
    assert has("memory-select/bytes-one-short-optional-dropped")
    assert has("memory-select/examined-total-over-limit-no-reads")
    # 可选项被压缩掉与压缩后完整性
    assert has("memory-compact/compact-to-required-text-complete-false")
    assert has("memory-compact/compact-generous-bytes-keeps-all")
    assert has("memory-compact/compact-original-incomplete-forces-false")
    # 必需项读取被拒 → 整体拒绝（拒绝码原样透传）
    assert has("memory-required-fail/read-denied-owner-busy-passthrough")
    assert has("memory-required-fail/required-failure-not-masked-by-optional-failure")
    # inferred 状态、引用与事实不符、去重
    assert has("memory-required-fail/status-inferred-scope-denied")
    assert has("memory-required-fail/ref-record-mismatch-scope-denied")
    assert has("memory-select/dedup-required-listing-once-read")
    assert has("memory-select/dedup-across-groups-distinct-equal-objects")
    # 拒绝通道不带事实内容（返回只含 kind/code）
    for record in RECORDS:
        if record.expected.kind != "return":
            continue
        if record.scenario not in ("memory-required-fail", "memory-optional-fail"):
            continue
        value = record.expected.value
        steps_node = next(item for key, item in value["v"] if key == "steps")
        for _, step in steps_node["v"]["items"]:
            keys = {key for key, _item in step["v"]}
            if "kind" not in keys:
                continue
            kind = next(item for key, item in step["v"] if key == "kind")["v"]
            if kind in ("rejected", "unknown"):
                assert keys == {"op", "kind", "code"}, (record.case, keys)
    # 旧投影使用被拒 / 压缩后的重签发
    assert has("memory-current/current-copy-projection-false")
    assert has("memory-compact/compact-spread-copy-denied")
    assert has("memory-compact/compact-result-reissued-current-true")
    # artifact 校验在 await 之后过期（四个 runner 变体）
    assert has("memory-artifact/artifact-stale-after-verify-demoted")
    assert has("memory-artifact/artifact-stale-final-runner-mutates-after")
    assert has("memory-artifact/artifact-stale-before-call-no-verify")
    assert has("memory-artifact/artifact-stale-in-callback-runner-mutates-before")
    # 组装后的 system 字节与 ModelRequest 结构逐字节对照
    assert has("memory-request/assemble-ok-system-append-user-turn")
    assert has("memory-request/assemble-ok-assistant-turn-carried")
    # assistant 轮来自别的运行 → INVALID_DEFINITION（MODEL_FOREIGN_TURN 只以抛错形式存在）
    assert has("memory-request/assemble-foreign-run-turn-invalid-definition")
    assert has("memory-request/assemble-unregistered-turn-invalid-definition")
    # generate_memory_model 重新核对时效
    assert has("memory-request/generate-stale-context-failed")
    assert has("memory-request/generate-token-mismatch-failed")
    # 作用域边界
    assert has("memory-scope/select-no-binding-scope-denied-reader-not-invoked")
    assert has("memory-scope/attach-duplicate-throws")
    assert has("memory-scope/detach-then-select-denied")


def test_input_round_trip_is_exact() -> None:
    """原始输入往返：record.input 的 TV 重新编码必须逐字节等于原 TV。"""
    for record in RECORDS:
        for index, tv in enumerate(record.input):
            decoded = records.tagged.decode(tv, f"/input/{index}")
            reencoded = records.tagged.encode(decoded, f"/input/{index}")
            assert reencoded == tv, f"{record.case}/input/{index}"


def test_rejected_steps_never_leak_fact_content() -> None:
    """拒绝/不确定通道不带出任何事实内容：拒绝步骤投影只含 op/kind/code，抛错步骤只含
    op/kind/name/message；两者都不得携带 text/memory 等事实投影。"""
    for record in RECORDS:
        if record.expected.kind != "return":
            continue
        value = record.expected.value
        steps_node = next(item for key, item in value["v"] if key == "steps")
        for _, step in steps_node["v"]["items"]:
            keys = {key for key, _item in step["v"]}
            if "kind" not in keys:
                continue  # current/mutate/detach 等无 kind 的步骤
            kind = next(item for key, item in step["v"] if key == "kind")["v"]
            if kind in ("rejected", "unknown"):
                assert keys == {"op", "kind", "code"}, (record.case, keys)
            elif kind == "threw":
                assert keys == {"op", "kind", "name", "message"}, (record.case, keys)
