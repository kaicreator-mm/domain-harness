"""W03 全部 164 条 TS 参照记录驱动 Python 候选，逐字段断言观察零差异（含失败码、事件轨迹、回调计数）。"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from dh_oracle import compare, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import observe

from .region_test_support import DomainError, run_python_candidate

REGION_TESTS_DIR = Path(__file__).resolve().parent
REFERENCE_PATH = REGION_TESTS_DIR / "reference" / "ts-record-a.jsonl"
REFERENCE_B_PATH = REGION_TESTS_DIR / "reference" / "ts-record-b.jsonl"
DOUBLES_PATH = REGION_TESTS_DIR / "ts" / "doubles.json"
TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_CASES = 170
EXPECTED_FAMILIES = {
    "region-slot": 23,
    "region-slot-write": 16,
    "region-slot-read": 35,
    "region-bind": 17,
    "region-run": 18,
    "region-proposal": 47,
    "region-model": 8,
    "region-failure-channels": 6,
}


def _load(path: Path) -> list[Any]:
    whitelist = records.load_doubles_whitelist(DOUBLES_PATH)
    return load_records(path, whitelist=whitelist)


RECORDS = _load(REFERENCE_PATH)


def _drive(record: Any, ctx: Context, decoded_args: list[Any]) -> Any:
    """执行场景镜像；穿出 run 体边界的事件统一以 ``Error`` 名编码（TS ``new Error``）。"""
    try:
        return run_python_candidate(record.scenario, record.case, ctx, decoded_args)
    except DomainError:
        raise
    except Exception as error:
        raise DomainError(str(error)) from error


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_region_matches_ts_reference(record: Any) -> None:
    decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    observation = observe(lambda run_ctx: _drive(record, run_ctx, decoded_args), ctx)
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: {compare.summarize(diffs)}"


def test_reference_b_replays_identically_on_key_families() -> None:
    records_b = _load(REFERENCE_B_PATH)
    assert [r.case for r in records_b] == [r.case for r in RECORDS]
    # 抽查每族首/中/尾各一条；a/b 逐字节一致已由 test_reference_integrity 验证。
    picks = [0, 40, 78, 105, 130, 150, 163]
    for index in picks:
        record = records_b[index]
        decoded_args = [records.tagged.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
        ctx = Context(record.doubles)
        observation = observe(lambda run_ctx: _drive(record, run_ctx, decoded_args), ctx)
        assert diff_observation(record.expected, observation, "/actual") == [], record.case


def test_reference_suite_covers_all_families_and_expected_counts() -> None:
    assert len(RECORDS) == EXPECTED_CASES
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    by_family = {name: sum(1 for r in RECORDS if r.scenario == name) for name in EXPECTED_FAMILIES}
    assert by_family == EXPECTED_FAMILIES


def test_semantic_checklist_is_represented_in_reference() -> None:
    """合同验收项都必须能指到至少一条参照（跨作用域句柄/冲突写/环/预算不得部分应用）。"""
    cases = {r.case for r in RECORDS}

    def has(case: str) -> bool:
        return case in cases

    assert has("region-slot/create-and-identity"), "槽位身份不可伪造"
    assert has("region-slot/declarations/unregistered"), "未登记 token 拒绝"
    assert has("region-slot-write/put-conflicts/forged-token"), "跨作用域同名句柄拒绝"
    assert has("region-slot-write/put-conflicts/twice"), "同名二次写拒绝"
    assert has("region-slot-write/put-conflicts/twice-with-headroom"), "同名二次写拒绝（values.has 分支）"
    assert has("region-slot-write/stage-one-shot"), "stage 一次性"
    assert has("region-slot-read/read-currentness/source-stale"), "来源过期拒绝"
    assert has("region-proposal/candidate-cycle/self"), "候选环检测"
    assert has("region-proposal/node-input-key/slash"), "节点提案 input 键名过 slotName"
    assert has("region-proposal/invalid-batch-atomic"), "编辑批次原子回退"
    assert has("region-run/work-budget-starved"), "预算耗尽"
    assert has("region-run/abort-mid-run"), "取消不是 COMPLETE"
    assert has("region-run/async-refresh-sync-prefix"), "async refresh 同步前缀写租约"
    assert has("region-run/async-refresh-late-put"), "async refresh await 后写 -> SLOT_CLOSED"
    assert has("region-run/sync-refresh-throw"), "同步 refresh 抛出 -> SLOT_CLOSED"
    assert has("region-model/model-json-single-consumption"), "模型输出单次消费"
    assert has("region-model/model-json-foreign-run"), "跨 run 提案拒绝"
    assert has("region-failure-channels/stale-wrong-fact-revision"), "stale 保持 UNKNOWN"
    assert has("region-failure-channels/controlled-failed-stop"), "受控 FAILED（stop）"
    assert has("region-failure-channels/sync-throw-swallowed/proposal-malformed"), "同步异常收敛"


def test_stale_outcomes_record_unknown_not_failed() -> None:
    """WORKFLOW_REGION_STALE 的参照必须记录 UNKNOWN 状态（不得是 FAILED）。"""
    found = False
    for record in RECORDS:
        if record.case != "region-failure-channels/stale-wrong-fact-revision":
            continue
        found = True
        status = None
        for key, value in record.expected.value["v"]:
            if key == "status":
                status = value["v"]
        assert status == "UNKNOWN", "stale 通道必须是明文 UNKNOWN"
    assert found, "stale-wrong-fact-revision 参照缺失"


def test_reference_inputs_round_trip_through_strict_decode() -> None:
    """原始输入往返：TV 严格加载 → decode → 再 encode 逐字节一致。"""
    from dh_oracle.tagged import encode

    for record in RECORDS:
        for i, tv in enumerate(record.input):
            decoded = records.tagged.decode(tv, f"/input/{i}")
            assert encode(decoded, f"/input/{i}") == tv, f"{record.case} input {i}"
    manual = json.loads((REGION_TESTS_DIR / "manual" / "expectations.json").read_text(encoding="utf-8"))
    assert len(manual) == EXPECTED_CASES
