"""D02 全部 59 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异（含失败码、错误文案、效果计数）。
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from ._support import run_python_candidate

OPERATION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = OPERATION_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = OPERATION_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = OPERATION_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 59
EXPECTED_FAMILIES = {
    "operation-intent": 26,
    "operation-classify": 20,
    "operation-route": 11,
    "operation-recovery": 2,
}


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_operation_matches_ts_reference(record: Any) -> None:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    observation = observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    # 抽查每族首/中/尾各一条（-1 = 追加在文件末尾的守卫场景），b 录与 a 录逐字节一致已由
    # test_reference_integrity 验证。
    picks = [0, 26, 33, 41, 42, 52, -1]
    for index in picks:
        record = records_b[index]
        decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
        ctx = Context(record.doubles)
        observation = observe(lambda run_ctx: run_python_candidate(record.scenario, run_ctx, decoded_args), ctx)
        assert diff_observation(record.expected, observation, "/actual") == [], record.case


def test_reference_suite_covers_all_families_and_expected_counts() -> None:
    assert len(RECORDS) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_semantic_checklist_is_represented_in_reference() -> None:
    """L3 验证入口的每一项关键语义都必须能指到至少一条参照。"""
    cases = {r.case for r in RECORDS}

    def has(case: str) -> bool:
        return case in cases

    # 正常意图：逐字节比较 operationId / inputDigest / descriptorDigest / descriptorCodec。
    assert has("operation-intent/success-full-projection")
    # 身份绑定 Run/Occurrence/Slot：三元组同则同、任一不同则不同（幂等身份）。
    assert has("operation-intent/same-triple-same-operation-id")
    assert has("operation-intent/different-slot-different-operation-id")
    assert has("operation-intent/different-root-id-different-operation-id")
    assert has("operation-intent/different-occurrence-id-different-operation-id")
    # 未登记适配器（结构相同的替身也不行——对象身份）。
    assert has("operation-intent/adapter-not-registered")
    assert has("operation-intent/manifest-without-operation-entry")
    # 非法键：blank / NUL / 超长 / 非 string / 键检查先于输入编码。
    for case in ("blank-root-id", "nul-byte-in-slot", "oversize-occurrence-id",
                 "non-string-root-id", "key-check-precedes-input-encode"):
        assert has(f"operation-intent/{case}")
    # 非法输入/描述符编码、非法资源命名空间/键、重编码不一致。
    for case in ("input-encode-throws", "input-encode-undefined-field", "input-decode-rejected",
                 "input-decode-re-encode-mismatch", "blank-resource-namespace",
                 "nul-byte-in-resource-key", "resource-namespace-throws", "make-readback-throws",
                 "unstable-re-encode-pin-mismatch", "adapter-mutated-mid-flight",
                 "descriptor-encode-throws", "descriptor-decode-rejected",
                 "input-oversize-bound-exceeded"):
        assert has(f"operation-intent/{case}")
    # 分类的每种拒绝分支：无权威读回保持 UNKNOWN，dispatch 成功不能单独产生完成。
    for case in ("committed-complete-success", "authoritative-no-effect-success",
                 "definitively-never-committed-success", "wrong-operation-id-unknown",
                 "unknown-observation-unknown", "blank-receipt-ref-unknown",
                 "nul-receipt-ref-unknown", "failed-outcome-unknown",
                 "unknown-outcome-dispatch-not-evidence", "malformed-outcome-missing-value-unknown",
                 "adapter-rejected-passthrough", "adapter-throw-unknown",
                 "output-encode-throws-codec-invalid", "output-decode-mismatch-codec-invalid",
                 "bogus-kind-passes-through", "complete-undefined-value-output-invalid",
                 "adapter-kind-unknown", "adapter-tamper-status-unknown-outcome",
                 "adapter-tamper-delete-value", "adapter-tamper-reflect-delete-value"):
        assert has(f"operation-classify/{case}")
    # 路由：无 runner → UNKNOWN；六态透传；重复登记抛错；取消挂钩后回到 UNKNOWN；runner 异常；
    # 假值 runner 与未登记一样解析为 UNKNOWN（:55 真值判断）。
    for case in ("unknown-without-runner", "operation-unknown-constant",
                 "complete-two-calls-runner-counted", "reject-passthrough", "ask-passthrough",
                 "wait-passthrough", "failed-passthrough", "attach-twice-throws-scope-error",
                 "detach-hook-restores-unknown", "runner-throw-surfaces",
                 "falsy-runner-unknown"):
        assert has(f"operation-route/{case}")
    # 已提交后回包丢失，重复恢复沿用原身份；计数捕获重复执行。
    assert has("operation-recovery/reply-lost-then-authoritative-recovery")
    assert has("operation-recovery/dispatch-alone-never-completes")


def test_recovery_reference_pins_idempotent_identity_and_call_counts() -> None:
    """核心恢复场景必须钉住：两次 intent 的 operationId/inputDigest 逐字节相同、runner 与
    dispatch 各执行两次（fx 计数）、first UNKNOWN / second COMPLETE。"""
    record = next(r for r in RECORDS if r.case == "operation-recovery/reply-lost-then-authoritative-recovery")
    value = records.tagged.decode(record.expected.value, "/expected/value")
    assert value["sameOperationId"] is True
    assert value["sameInputDigest"] is True
    assert value["first"]["status"] == "UNKNOWN"
    assert value["first"]["reason"]["code"] == "WORKFLOW_OPERATION_UNKNOWN"
    assert value["second"]["status"] == "COMPLETE"
    assert value["second"]["value"] == {"remaining": 17}
    assert value["classifications"][0] == {"kind": "unknown", "code": "PROVIDER_UNKNOWN"}
    assert value["classifications"][1]["kind"] == "accepted"
    assert value["classifications"][1]["value"]["kind"] == "committed"
    effects = {name: count for name, count in record.expected.effects}
    assert effects == {"dispatch": 2, "runner": 2}
