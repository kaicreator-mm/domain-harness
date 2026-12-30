"""B06 TS 参照对照：81 条 `cli/*` 记录逐条 decode -> Context -> observe -> diff_observation 核对。"""
from __future__ import annotations

import json
import time

import pytest
from dh_oracle import decode, diff_observation, load_records, records
from dh_oracle.compare import Diff, diff_manual
from dh_oracle.doubles import Context
from dh_oracle.observe import aobserve

from .helpers import (
    DOUBLES_PATH,
    EXPECTED_CASE_COUNT,
    MANIFEST_PATH,
    MANUAL_PATH,
    REFERENCE_B_PATH,
    REFERENCE_DIR,
    REFERENCE_PATH,
    TS_SHA,
    run_async,
    run_candidate_case,
)


def _whitelist() -> dict[str, set[str]]:
    return records.load_doubles_whitelist(DOUBLES_PATH)


RECORDS = load_records(REFERENCE_PATH, whitelist=_whitelist())
BY_CASE = {r.case: r for r in RECORDS}


def test_reference_double_record_byte_identical_and_manifest_verified() -> None:
    from dh_oracle.manifest import verify_manifest

    raw_a = REFERENCE_PATH.read_bytes()
    raw_b = REFERENCE_B_PATH.read_bytes()
    assert raw_a == raw_b, "reference labels a and b must be byte-identical"
    assert b"\r" not in raw_a and raw_a.endswith(b"\n"), "JSONL records must be LF-only"

    m = verify_manifest(REFERENCE_DIR, DOUBLES_PATH)
    assert m["equal"] is True
    assert m["ts_sha"] == TS_SHA
    assert m["manual_total"] == EXPECTED_CASE_COUNT
    assert m["manual_mismatch"] == []
    assert m["records"]["a"]["cases"] == EXPECTED_CASE_COUNT
    assert m["records"]["b"]["cases"] == EXPECTED_CASE_COUNT
    on_disk = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert on_disk["manual_mismatch"] == [] and on_disk["equal"] is True


def test_reference_record_count_and_metadata_and_manual_consistency() -> None:
    assert len(RECORDS) == EXPECTED_CASE_COUNT
    assert len(BY_CASE) == EXPECTED_CASE_COUNT
    assert {r.scenario for r in RECORDS} == {"cli"}
    for r in RECORDS:
        assert r.ts_sha == TS_SHA
        assert r.manual is not None, f"missing hand-written manual expectation for {r.case}"
        assert isinstance(r.manual.get("note"), str) and r.manual["note"].strip()
        assert "standard-cli.ts:" in r.manual["note"]
        assert diff_manual(r.manual, r.expected) == [], f"manual mismatch on {r.case}"
        assert r.expected.events == [] and r.expected.effects == []
        assert r.expected.cost == {} and r.expected.clock == [] and r.expected.ids == [] and r.expected.authz == []


def test_live_manual_file_equals_embedded_reference_manual() -> None:
    # Cross-check the live hand-written expectations file against the manual embedded in
    # ts-record-a.jsonl (L2 §4 / PROTOCOL §7.3: independent manual expectations are committed
    # before the reference and must stay in lockstep, so a silent edit of either side fails).
    live = json.loads(MANUAL_PATH.read_text(encoding="utf-8"))
    assert isinstance(live, dict), "manual/expectations.json must be a JSON object keyed by case"
    with_manual = {r.case for r in RECORDS if r.manual is not None}
    for r in RECORDS:
        if r.manual is None:
            assert r.case not in live, (
                f"manual/expectations.json must not contain {r.case}: record manual is null"
            )
            continue
        assert r.case in live, f"manual/expectations.json is missing case {r.case}"
        assert r.manual == live[r.case], (
            f"manual/expectations.json[{r.case}] differs from the manual embedded in "
            f"ts-record-a.jsonl (all keys compared): embedded={r.manual!r} live={live[r.case]!r}"
        )
    assert set(live) == with_manual, (
        "manual/expectations.json keys must exactly equal the reference manual cases "
        f"(no more, no less): extra={sorted(set(live) - with_manual)} "
        f"missing={sorted(with_manual - set(live))}"
    )
    stored = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    assert len(live) == stored["manual_total"] == EXPECTED_CASE_COUNT, (
        f"manual/expectations.json has {len(live)} entries, manifest manual_total="
        f"{stored['manual_total']}, expected {EXPECTED_CASE_COUNT}"
    )
    recomputed: list[dict[str, object]] = []
    for r in RECORDS:
        if r.manual is None:
            continue
        diffs = diff_manual(r.manual, r.expected)
        if diffs:
            recomputed.append({"case": r.case, "diffs": [str(d) for d in diffs]})
    assert recomputed == stored["manual_mismatch"], (
        f"recomputed manual mismatch {recomputed!r} != manifest manual_mismatch "
        f"{stored['manual_mismatch']!r}"
    )


def is_reap_grace_race(diffs: list[Diff]) -> bool:
    # 有界容差的唯一触发形态：``stop(code)`` 是所有终止路径的唯一入口，五个码调用它时
    # 子进程仍存活并挂同一个 250 ms 回收宽限——CLI_STREAM、CLI_OUTPUT_LIMIT、CLI_STDIN、
    # CLI_CANCELLED、CLI_TIMEOUT（来源：_element.py 中 stop() 的全部调用点）；宽限到期仍未
    # 观察到退出即按合同落 CLI_REAP_TIMEOUT。整机高负载下宽限可被超过，进程已终止但退出
    # 未在宽限内被观察到时，TS 参照与候选一样按合同落回 CLI_REAP_TIMEOUT，属环境竞态而非
    # 候选缺陷。仅当差异恰只有这一处、实际恰为 CLI_REAP_TIMEOUT、期望为上述五个码之一时
    # 成立；CLI_EXIT_* 与 CLI_CLEANUP_FAILED 出现时进程已退出、不挂宽限，不在容差范围内；
    # 其余任何差异同样不在容差范围内。
    return (
        len(diffs) == 1
        and diffs[0].path == "/actual/value/v/message"
        and diffs[0].kind == "unequal"
        and diffs[0].actual == repr("CLI_REAP_TIMEOUT")
        and diffs[0].expected
        in (
            repr("CLI_CANCELLED"),
            repr("CLI_TIMEOUT"),
            repr("CLI_OUTPUT_LIMIT"),
            repr("CLI_STDIN"),
            repr("CLI_STREAM"),
        )
    )


def test_reap_tolerance_is_exact():
    allowed = {"CLI_STREAM", "CLI_OUTPUT_LIMIT", "CLI_STDIN", "CLI_CANCELLED", "CLI_TIMEOUT"}
    for code in allowed | {"CLI_EXIT_1", "CLI_SPAWN", "CLI_CLEANUP_FAILED", "CLI_REAP_TIMEOUT"}:
        diff = Diff("/actual/value/v/message", "unequal", repr(code), repr("CLI_REAP_TIMEOUT"))
        assert is_reap_grace_race([diff]) == (code in allowed)
        assert not is_reap_grace_race([diff, diff])


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_candidate_matches_ts_reference_record_by_record(record) -> None:
    whitelist = _whitelist()
    assert all(spec["name"] in whitelist for spec in record.doubles.values())

    def drive():
        observation = None
        diffs: list[Diff] = []
        for attempt in range(4):  # 1 次初始执行 + 至多 3 次重试
            # 1. decode wire inputs -> Python values
            args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
            # 2. build doubles Context from recorded spec
            ctx = Context(record.doubles)
            # 3. observe candidate (awaiting async run) -> Observation
            observation = run_async(aobserve(lambda _ctx: run_candidate_case(record.case, args), ctx))
            # 4. field-by-field diff against TS expected
            diffs = diff_observation(record.expected, observation, "/actual")
            if diffs == [] or not is_reap_grace_race(diffs):
                break
            if attempt < 3:
                print(
                    f"[reap-grace-retry] case={record.case} attempt={attempt + 1}/4 "
                    f"actual=CLI_REAP_TIMEOUT, retrying",
                    flush=True,
                )
                time.sleep(0.2)
        if diffs:
            exhausted = " 已重试 3 次仍为 CLI_REAP_TIMEOUT" if is_reap_grace_race(diffs) else ""
            raise AssertionError(
                f"case={record.case} input={record.raw_input!r} "
                f"expected={record.expected.to_wire()!r} actual={observation.to_wire()!r} "
                f"diffs={diffs!r}{exhausted}"
            )
        # Independent hand-written manual expectation must also match candidate observation.
        manual_diffs = diff_manual(record.manual, observation)
        assert manual_diffs == [], f"{record.case} manual diffs={manual_diffs!r}"

        # Explicit terminal shape checks (stdout text on success, plain sanitized CLI_* Error on failure).
        if record.expected.kind == "return":
            assert observation.kind == "return"
            expected_tag = "arr" if record.case == "cli/concurrent" else ("obj" if record.case == "cli/after-failure" else "str")
            assert observation.value["t"] == expected_tag
        else:
            assert observation.kind == "throw"
            payload = observation.value["v"]
            assert observation.value["t"] == "err"
            assert payload["name"] == "Error"
            assert payload["fields"] == []
            assert payload["message"].startswith("CLI_")
            assert " " not in payload["message"] and "\n" not in payload["message"]
            assert "PRIVATE" not in payload["message"]

    # Failures preserve minimal input, expected and actual observations via assertion context above.
    drive()


def test_reference_required_terminal_categories_covered() -> None:
    def code_of(case: str) -> str | None:
        r = BY_CASE[case]
        assert r.expected.kind == "throw", case
        return r.expected.value["v"]["message"]

    assert BY_CASE["cli/ok-stdout"].expected.kind == "return"
    assert code_of("cli/stderr-exit-sanitized-7") == "CLI_EXIT_7"
    assert code_of("cli/timeout-sleep") == "CLI_TIMEOUT"
    assert code_of("cli/timeout-swallow-stdin") == "CLI_TIMEOUT"
    assert code_of("cli/limit-combined-over") == "CLI_OUTPUT_LIMIT"
    assert code_of("cli/spawn-missing-file") == "CLI_SPAWN"
    assert code_of("cli/active-abort") == "CLI_CANCELLED"
    assert code_of("cli/input-limit-over-utf8") == "CLI_INPUT_LIMIT"
    assert code_of("cli/input-null") == "CLI_INVALID_INPUT"
    assert code_of("cli/ctor-timeout-nan") == "CLI_INVALID_LIMIT"


def test_raw_input_roundtrip_and_no_hidden_rewrites() -> None:
    # Every record's raw_input decodes without error, and its digest matches recomputed digest.
    from dh_oracle.tagged import digest_of

    for r in RECORDS:
        for i, tv in enumerate(r.input):
            decode(tv, f"/input/{i}")
        assert digest_of(r.digest_payload()) == r.digest
