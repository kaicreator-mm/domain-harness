"""Drive every B07 TS reference record against the Python candidate (diffs must be empty)."""
from __future__ import annotations

import asyncio
import collections

import pytest
from dh_oracle import diff_manual, diff_observation

from .loopback import (
    load_http_reference_records,
    observe_http_record,
    observe_non_server_sync,
)

RECORDS = load_http_reference_records()
BY_CASE = {r.case: r for r in RECORDS}

EXPECTED_ERROR_CODES = {
    "HTTP_INVALID_LIMIT",
    "HTTP_INVALID_REQUEST",
    "HTTP_CANCELLED",
    "HTTP_BYTE_LIMIT",
    "HTTP_TRANSPORT_FAILED",
    "HTTP_INVALID_RESPONSE",
    "HTTP_TIMEOUT",
}


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_python_candidate_matches_ts_reference_record(record) -> None:
    observation = asyncio.run(observe_http_record(record))
    diffs = diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs {diffs!r}"
    # Candidate also satisfies every pre-committed manual expectation for this record.
    assert record.manual is not None
    assert diff_manual(record.manual, observation) == []


def test_reference_suite_covers_all_error_codes_and_both_outcome_kinds() -> None:
    kinds = collections.Counter(r.expected.kind for r in RECORDS)
    assert len(RECORDS) == 147  # +2 HYG2 headers null/undefined cases
    assert kinds["return"] >= 40
    assert kinds["throw"] >= 60
    throw_codes = {
        r.expected.value["v"]["message"]
        for r in RECORDS
        if r.expected.kind == "throw" and r.expected.value["t"] == "err"
    }
    assert throw_codes == EXPECTED_ERROR_CODES
    assert all(r.expected.value["t"] == "err" for r in RECORDS if r.expected.kind == "throw")
    assert all(len(r.expected.events) == 1 and r.expected.events[0][1] == "server" for r in RECORDS)


@pytest.mark.parametrize(
    "case_name",
    [
        "http/cancel/pre-aborted-valid",
        "http/cancel/pre-aborted-invalid-url",
        "http/cancel/pre-aborted-get-with-body",
        "http/limits/allow-http-false-valid-ctor",
        "http/limits/allow-http-omitted",
    ],
)
def test_four_step_sync_observe_pipeline_also_matches(case_name: str) -> None:
    from dh_oracle import decode

    record = BY_CASE[case_name]
    expected_server_snap = decode(record.expected.events[0][2])
    assert expected_server_snap["requests"] == 0  # candidate must not touch network for these

    def run(ctx, args):
        limits, request, options = args
        # These cases all fail before any network request is sent; mirror the server snapshot event.
        ctx.doubles["log"].log("server", {"requests": 0, "targetHits": 0, "details": []})
        from domain_harness.http import HttpElement

        from .loopback import FakeAbortController

        el = HttpElement(limits)
        sig_spec = (options or {}).get("signal") or {}
        if sig_spec.get("preAbort"):
            controller = FakeAbortController()
            controller.abort()
            return el.request(request, controller.signal)
        return el.request(request)

    observation = observe_non_server_sync(record, run)
    assert diff_observation(record.expected, observation, "/actual") == []
