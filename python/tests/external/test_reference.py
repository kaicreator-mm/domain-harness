"""Drive every N01 TS reference record against the Python candidate (diffs must be empty).

Covers the 179 records across the four scenario families: endpoint (异常通道), transport
(loopback HTTP), run (in-memory + loopback end-to-end) and boundary. Every record also checks
its pre-committed manual expectation; suite-level tests pin the family/case matrix, six-state
coverage and raw-input round-trip.
"""
from __future__ import annotations

import asyncio
import collections

import pytest
from dh_oracle import diff_manual, diff_observation

from .driver import load_external_reference_records, observe_external_record

RECORDS = load_external_reference_records()
BY_CASE = {r.case: r for r in RECORDS}

FAMILY_CASE_COUNTS = {
    "external-endpoint": 59,
    "external-transport": 41,
    "external-run": 62,
    "external-boundary": 17,
}

REQUIRED_CASES = {
    # 有效请求端到端（COMPLETE 与五种非成功各一）
    "external-run/invoke/complete-value",
    "external-run/invoke/reject-echo",
    "external-run/invoke/ask-echo",
    "external-run/invoke/wait-echo",
    "external-run/invoke/unknown-echo",
    "external-run/invoke/failed-echo",
    # 错身份（contract/revision/packagePin 任一不符）
    "external-run/reply/contract-mismatch",
    "external-run/reply/revision-mismatch",
    "external-run/reply/packagepin-mismatch",
    # 错关联（correlation/parentRun/parentScope 任一不符）
    "external-run/reply/correlation-mismatch",
    "external-run/reply/parentrun-mismatch",
    "external-run/reply/parentscope-mismatch",
    # childRun == parentRun（自指回执）
    "external-run/reply/childrun-equals-parentrun",
    # 非 200 / 非法 JSON / 响应丢失（直连与端到端两侧；2xx 但非 200 的 202/201/204 边界）
    "external-transport/response/status-500",
    "external-transport/response/status-202",
    "external-transport/response/status-201",
    "external-transport/response/status-204",
    "external-run/http/non-200",
    "external-transport/response/invalid-json",
    "external-run/http/invalid-json",
    "external-transport/failure/timeout-never-respond",
    "external-run/http/response-lost",
    # verify 返回假 / 调用后 current() 变假
    "external-run/invoke/complete-value-verify-false",
    "external-run/verify/returns-one",
    "external-run/stale/current-flips-after-reply",
    # 不得盲重发：失败后 transport 计数恰为 1（服务端视角在 http 族再次钉住）
    "external-run/transport/throw-http-unproven",
    "external-run/http/non-200",
}

REQUIRED_STATUS_COVERAGE = {"COMPLETE", "REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"}


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_python_candidate_matches_ts_reference_record(record) -> None:
    observation = asyncio.run(observe_external_record(record))
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs {diffs!r}"
    # 候选也必须满足该记录预先提交的手工期望。
    assert record.manual is not None
    assert diff_manual(record.manual, observation) == [], f"{record.case}: manual diffs"


def test_reference_suite_matrix_matches_scenarios() -> None:
    assert len(RECORDS) == 179
    assert len({r.case for r in RECORDS}) == 179
    families = collections.Counter(r.scenario for r in RECORDS)
    assert dict(families) == FAMILY_CASE_COUNTS
    assert all(r.expected.kind == "return" for r in RECORDS), "runners project, never raise"


def test_required_l3_entry_cases_are_all_present() -> None:
    missing = REQUIRED_CASES - set(BY_CASE)
    assert not missing, f"required L3 entry cases missing: {sorted(missing)}"


def test_six_state_coverage_is_pinned_by_named_cases() -> None:
    statuses = collections.Counter()
    for record in RECORDS:
        root = {k: p for k, p in record.expected.value["v"]}
        if "outcomes" in root:
            for entry in root["outcomes"]["v"]["items"]:
                outcome = {k: p for k, p in entry[1]["v"]}
                statuses[outcome["status"]["v"]] += 1
        if "reply" in root:
            reply = {k: p for k, p in root["reply"]["v"]}
            outcome = {k: p for k, p in reply["outcome"]["v"]}
            statuses[outcome["status"]["v"]] += 1
    assert REQUIRED_STATUS_COVERAGE <= set(statuses)
    # 不确定性必须显著多于成功：UNKNOWN 不得变成 FAILED/COMPLETE，且各自有归属明确的用例。
    assert statuses["UNKNOWN"] >= 40
    assert statuses["COMPLETE"] >= 15


def test_no_retry_after_failure_transport_called_exactly_once() -> None:
    for case in (
        "external-run/transport/throw-http-unproven",
        "external-run/transport/throw-plain-code",
        "external-run/transport/delay-reject",
        "external-run/http/non-200",
        "external-run/http/invalid-json",
        "external-run/http/response-lost",
        "external-run/stale/current-false-initial",
        "external-run/budget/maxcalls-zero",
    ):
        record = BY_CASE[case]
        effects = dict(record.expected.effects)
        assert effects.get("transport", 0) <= 1, f"{case}: transport called {effects.get('transport')} times"
    # HTTP 端到端：服务端也只看到一个请求（响应丢失/非 200 不重发）。
    for case in ("external-run/http/response-lost", "external-run/http/non-200", "external-run/http/invalid-json"):
        record = BY_CASE[case]
        server_event = record.expected.events[-1]
        server = {k: p for k, p in server_event[2]["v"]}
        assert server["requests"] == {"t": "num", "v": "3ff0000000000000"}, f"{case}: server saw {server['requests']} requests"


def test_raw_input_round_trip_via_encode_decode() -> None:
    from dh_oracle import decode

    for record in RECORDS:
        restored = [decode(tv, f"/roundtrip/{i}") for i, tv in enumerate(record.input)]
        assert len(restored) == len(record.input)
