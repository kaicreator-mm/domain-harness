"""B05 TS reference replay: dual-record byte identity and field-for-field observation parity."""
from __future__ import annotations

import gc
import warnings
from pathlib import Path
from typing import Any

import dh_oracle
import pytest
from dh_oracle import records
from dh_oracle.doubles import Context

from . import reference_runners
from .reference_runners import RUNNERS, kind_for_case

DB_TESTS_DIR = Path(__file__).resolve().parent
REF_DIR = DB_TESTS_DIR / "reference"
WHITELIST_PATH = DB_TESTS_DIR / "ts" / "doubles.json"
EXPECTED_TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
EXPECTED_RECORD_COUNT = 242

WHITELIST = records.load_doubles_whitelist(WHITELIST_PATH)
RECORDS_A = dh_oracle.load_records(REF_DIR / "ts-record-a.jsonl", whitelist=WHITELIST)


def _all_keys_of_type(node: Any, key: str) -> list[Any]:
    found: list[Any] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key and isinstance(v, str):
                found.append(v)
            found.extend(_all_keys_of_type(v, key))
    elif isinstance(node, list):
        for item in node:
            found.extend(_all_keys_of_type(item, key))
    return found


def test_reference_files_are_byte_identical_and_lf_ascii_exact() -> None:
    raw_a = (REF_DIR / "ts-record-a.jsonl").read_bytes()
    raw_b = (REF_DIR / "ts-record-b.jsonl").read_bytes()
    assert raw_a == raw_b
    assert raw_a.endswith(b"\n") and b"\r" not in raw_a
    assert all(byte < 128 for byte in raw_a), "reference lines must be ASCII-escaped"


def test_reference_metadata_and_runner_coverage_complete() -> None:
    assert len(RECORDS_A) == EXPECTED_RECORD_COUNT
    assert {r.ts_sha for r in RECORDS_A} == {EXPECTED_TS_SHA}
    assert {r.scenario for r in RECORDS_A} == {"database"}
    assert {r.expected.kind for r in RECORDS_A} == {"return"}
    assert all(r.manual is None for r in RECORDS_A)
    kinds_used = [kind_for_case(r.case) for r in RECORDS_A]
    assert len(kinds_used) == EXPECTED_RECORD_COUNT
    assert set(kinds_used) == set(RUNNERS), "every registered runner must be exercised and mapped"

    # Non-vacuous behavior coverage: all 16 SQLiteErrorCode values and all key stages appear in expected.
    codes: set[str] = set()
    stages: set[str] = set()
    for r in RECORDS_A:
        decoded = dh_oracle.decode(r.expected.value)
        codes.update(_all_keys_of_type(decoded, "code"))
        stages.update(_all_keys_of_type(decoded, "stage"))
    from domain_harness.database import SQLiteErrorCode
    from typing import get_args

    expected_codes = set(get_args(SQLiteErrorCode))
    assert expected_codes <= codes, f"missing error codes in reference: {sorted(expected_codes - codes)}"
    expected_stages = {
        "open", "connection", "statement", "select", "transaction", "callback", "read", "write",
        "BEGIN IMMEDIATE", "COMMIT",
    }
    assert expected_stages <= stages


@pytest.mark.parametrize("record", RECORDS_A, ids=lambda r: r.case)
def test_candidate_matches_ts_reference_record(record: Any) -> None:
    kind = kind_for_case(record.case)
    runner = RUNNERS[kind]
    args = [dh_oracle.decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    with warnings.catch_warnings(record=True) as caught_warnings:
        warnings.simplefilter("always")
        ctx = Context(record.doubles)
        observation = dh_oracle.observe.observe(lambda run_ctx: runner(args, run_ctx), ctx)
        gc.collect()  # surface any unclosed/unawaited coroutine or resource finalizer warnings

    diffs = dh_oracle.diff_observation(record.expected, observation, "/actual")
    assert diffs == [], f"{record.case}: observation diffs = {diffs!r}"
    assert observation.kind == "return"
    unexpected = [w for w in caught_warnings if issubclass(w.category, RuntimeWarning)]
    assert unexpected == [], f"{record.case}: RuntimeWarnings emitted: {unexpected!r}"


def test_leak_scanner_is_not_blind(tmp_path: Path) -> None:
    """Self-test the sentinel leak detector used by reference runners (mirrors TS probe self-check)."""
    env = reference_runners._Env(["SECRET_CANARY_TOKEN"])
    try:
        clean_err = reference_runners.SQLiteDatabaseError("IO", "read")

        def raise_clean() -> Any:
            raise clean_err

        clean_out = env.attempt(raise_clean)
        assert clean_out["leaks"] == []

        poisoned_err = reference_runners.SQLiteDatabaseError("SQL", "callback")
        poisoned_err.__cause__ = RuntimeError(
            f"driver failed at {env.path('SECRET_SENTINEL_PATH')} for SECRET_SQL_B05 (SECRET_CANARY_TOKEN)"
        )

        def raise_poisoned() -> Any:
            raise poisoned_err

        poisoned_out = env.attempt(raise_poisoned)
        assert set(poisoned_out["leaks"]) == {"cause"}

        msg_leak_err = reference_runners.SQLiteDatabaseError("SQL", "open")
        msg_leak_err.message = f"failed to open {env.path('x.sqlite')}"

        def raise_msg_leak() -> Any:
            raise msg_leak_err

        msg_out = env.attempt(raise_msg_leak)
        assert "str" in msg_out["leaks"] and "message" in msg_out["leaks"]
    finally:
        env.cleanup()


def test_handwritten_terminal_and_guard_expectations_from_source() -> None:
    """Independent hand expectations derived directly from TS source (not from Python output)."""
    by_case = {r.case: r for r in RECORDS_A}

    # standard-sqlite.ts:359-360 (ROLLBACK_FAILED) and terminalError -> code/stage/primaryCode/rollbackCode/cause
    v = dh_oracle.decode(by_case["database/fault/rollback-failed-sdk-constraint"].expected.value)
    err = v["outcome"]["err"]
    assert v["outcome"]["ok"] is False and err["code"] == "ROLLBACK_FAILED" and err["stage"] == "transaction"
    assert err["message"] == "DH_STD_SQLITE_ROLLBACK_FAILED (transaction)"
    assert err["primaryCode"] == "CONSTRAINT" and err["rollbackCode"] == "LOCKED"
    assert err["hasPrimaryOwn"] is True and err["hasRollbackOwn"] is True
    assert err["ownKeysNoName"] == ["code", "stage", "primaryCode", "rollbackCode"]
    assert err["cause"] == {
        "isSqlite": True, "name": "SQLiteDatabaseError",
        "message": "DH_STD_SQLITE_CONSTRAINT (write)", "code": "CONSTRAINT", "stage": "write",
        "innerCauseUndef": True,
    }
    assert v["outcome"]["leaks"] == [] and v["diskVersion"] == 0 and v["rollbackCalls"] == 1

    # standard-sqlite.ts:305-308 (async callback rejected before entry)
    v2 = dh_oracle.decode(by_case["database/tx-async/async-fn"].expected.value)
    assert v2["entered"] == 0 and v2["outcome"]["err"]["code"] == "ASYNC_TX" and v2["outcome"]["err"]["stage"] == "callback"

    # standard-sqlite.ts:293 (limit+1 row -> LIMIT/select, no partial results)
    v3 = dh_oracle.decode(by_case["database/literal/limit-1-of-2"].expected.value)
    assert v3["result"]["err"]["code"] == "LIMIT" and v3["result"]["err"]["stage"] == "select"
