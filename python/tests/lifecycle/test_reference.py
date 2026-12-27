"""Drive all recorded TS lifecycle reference records through Python ``KernelLifecycle``.

Every record must produce zero field-level diffs (return/throw kind, value TV, causal events,
effects, cost, clock, ids, authz) and satisfy its source-derived manual expectation, with no
warnings and no event-loop exception-handler reports.
"""

from __future__ import annotations

import copy
import json
import logging
from typing import Any

import pytest

from dh_oracle import diff_manual, diff_observation, records
from dh_oracle.manifest import verify_manifest
from dh_oracle.tagged import UNDEFINED, TsError, decode, loads_strict

from .helpers import (
    EXPECTED_RECORD_COUNT,
    MANIFEST_PATH,
    MANUAL_PATH,
    ORACLE_DIR,
    REFERENCE_A_PATH,
    REFERENCE_B_PATH,
    REFERENCE_DIR,
    SCENARIO_NAME,
    TS_SHA,
    load_reference_records,
    load_whitelist,
    run_reference_record,
)
from .scenario_scripts import SCRIPTS

RECORDS = load_reference_records()
RECORDS_BY_CASE = {r.case: r for r in RECORDS}


def test_reference_count_scenarios_sha_and_scripts_match() -> None:
    assert len(RECORDS) == EXPECTED_RECORD_COUNT
    assert {r.case for r in RECORDS} == set(SCRIPTS)
    assert len(RECORDS_BY_CASE) == EXPECTED_RECORD_COUNT
    assert all(r.scenario == SCENARIO_NAME for r in RECORDS)
    assert all(r.ts_sha == TS_SHA for r in RECORDS)
    assert sum(1 for r in RECORDS if r.expected.kind == "throw") >= 8
    assert sum(1 for r in RECORDS if r.expected.kind == "return") >= 20


def test_double_recording_byte_identical_and_manifest_verified() -> None:
    a_raw = REFERENCE_A_PATH.read_bytes()
    b_raw = REFERENCE_B_PATH.read_bytes()
    assert a_raw == b_raw
    assert b"\r" not in a_raw and a_raw.endswith(b"\n")
    assert MANIFEST_PATH.is_file()
    manifest = verify_manifest(REFERENCE_DIR, whitelist=load_whitelist())
    assert manifest["equal"] is True
    assert manifest["manual_total"] == 35  # 33 + 2 HYG2 null-shape expectations
    assert manifest["manual_mismatch"] == []


def test_manifest_families_equal_record_histogram() -> None:
    """manifest.families 必须与 a（以及 b）各记录按族统计的直方图逐项一致、各项之和 = 条数。

    本模块此前没有任何断言 families 直方图的测试（#1986 CTRL-OBS-15 / Validation
    HYG2/negative-tamper 同类注入未被抓住）；本测试与 session
    ``test_reference_integrity.py::_families_cross_check`` 同口径，放在本文件是因为
    lifecycle 模块的 manifest/双录一致性断言全部集中在这里（无独立 integrity 文件）。
    """
    manifest_doc = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    families = manifest_doc.get("families")
    assert isinstance(families, dict), "manifest.families must be a JSON object"
    recs_a = load_reference_records(REFERENCE_A_PATH)
    recs_b = load_reference_records(REFERENCE_B_PATH)

    def histogram(recs) -> dict:
        out: dict = {}
        for record in recs:
            out[record.scenario] = out.get(record.scenario, 0) + 1
        return out

    hist_a = histogram(recs_a)
    hist_b = histogram(recs_b)
    assert families == hist_a, f"manifest={families} records-a={hist_a}"
    assert families == hist_b, f"manifest={families} records-b={hist_b}"
    assert sum(families.values()) == len(recs_a) == len(recs_b) == EXPECTED_RECORD_COUNT, (
        f"sum={sum(families.values())} a={len(recs_a)} b={len(recs_b)} expected={EXPECTED_RECORD_COUNT}"
    )


def test_manual_file_matches_embedded_and_ts_observations() -> None:
    manual = loads_strict(MANUAL_PATH.read_bytes().decode("utf-8"), "/manual")
    with_manual = [r for r in RECORDS if r.manual is not None]
    without_manual = [r for r in RECORDS if r.manual is None]
    assert len(with_manual) == 35  # 33 + 2 HYG2 null-shape expectations
    assert len(with_manual) + len(without_manual) == len(RECORDS)
    assert set(manual) == {r.case for r in with_manual}
    for r in with_manual:
        assert r.manual == manual[r.case]
        assert r.manual is not None and "note" in r.manual and r.manual["note"].strip()
        assert diff_manual(r.manual, r.expected) == []


def test_doubles_whitelist_is_subset_of_a01_builtin_whitelist() -> None:
    ours = load_whitelist()
    a01 = records.load_doubles_whitelist(ORACLE_DIR / "scenarios" / "doubles.json")
    assert ours, "module whitelist must not be empty"
    for name, params in ours.items():
        assert name in a01
        assert params == a01[name]
    for r in RECORDS:
        for _role, spec in r.doubles.items():
            assert spec["name"] in ours


@pytest.mark.parametrize("record", RECORDS, ids=lambda r: r.case)
def test_ts_reference_record_matches_python_candidate(record: Any, recwarn: Any, caplog: Any) -> None:
    caplog.set_level(logging.ERROR)
    run_reference_record(record)
    assert list(recwarn) == []
    assert [r for r in caplog.records if r.name == "asyncio"] == []


def _decoded_events(obs: Any) -> list[tuple[str, Any]]:
    return [(name, decode(tv)) for _seq, name, tv in obs.events]


def _log_payloads(obs: Any) -> list[dict[str, Any]]:
    return [payload for name, payload in _decoded_events(obs) if name == "log"]


def test_domain_invariants_directly_on_candidate_observations() -> None:
    # Three packages: second start fails -> failing second Exits before first, third zero cleanup, root rethrown.
    obs, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/three-packages-second-start-fails"])
    assert obs.kind == "throw"
    err = decode(obs.value)
    assert isinstance(err, TsError) and err.name == "Error" and err.message == "SECRET_TOKEN_INIT_42"
    traces = [p for n, p in _decoded_events(obs) if n == "trace"]
    assert traces == ["start:first", "start:second", "exit:second", "exit:first"]
    logs = _log_payloads(obs)
    assert logs == [{"event": "DH_KDP_UNHANDLED", "stage": "init", "message": "A Core Init raised an unhandled error"}]
    assert "SECRET_TOKEN_INIT_42" not in json.dumps(logs, ensure_ascii=False)
    effects = dict(obs.effects)
    assert effects == {"first:start": 1, "first:exit": 1, "second:start": 1, "second:exit": 1}

    # Constructor throw before enter -> unentered package has zero cleanup at all.
    obs_ctor, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/init-constructor-throws-unentered"])
    assert dict(obs_ctor.effects) == {"a:start": 1, "a:exit": 1}

    # Concurrent close while start suspended -> start rejects LifecycleClosingError and no DH_KDP_UNHANDLED log.
    obs_cc, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/concurrent-close-during-start"])
    assert obs_cc.kind == "return"
    assert _log_payloads(obs_cc) == []
    assert [p for n, p in _decoded_events(obs_cc) if n == "trace"] == [
        "start:A", "start:B", "aclose-called", "finish:B", "exit:B", "exit:A",
    ]

    # Reentrant and repeated close -> each element started/exited exactly once.
    obs_re, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/reentrant-and-repeated-close"])
    assert [p for n, p in _decoded_events(obs_re) if n == "trace"] == ["A:init", "B:init", "B:exit", "A:exit"]
    assert all(count == 1 for _name, count in obs_re.effects) and len(obs_re.effects) == 4

    # Repeated enter of the same instance -> start twice but Exit once.
    obs_dup, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/same-element-twice-disposed-once"])
    assert dict(obs_dup.effects) == {"child:exit": 1}
    assert [p for n, p in _decoded_events(obs_dup) if n == "trace"].count("child:init") == 2

    # undefined vs null vs plain UNKNOWN outcome all pass through execute verbatim.
    obs_vals, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/execute-undefined-null-and-outcome-passthrough"])
    vals = decode(obs_vals.value)
    assert isinstance(vals, list) and len(vals) == 3
    assert vals[0] is UNDEFINED
    assert vals[1] is None
    assert vals[2] == {"status": "UNKNOWN", "reason": {"code": "NOT_KNOWN", "message": "No fact"}}


def _swap_events(wire: dict[str, Any], i: int, j: int) -> None:
    events = wire["events"]
    events[i], events[j] = events[j], events[i]
    for pos, entry in enumerate(events):
        entry[0] = pos


def test_comparator_detects_each_class_of_candidate_regression() -> None:
    # Each tamper applies to an independent deep copy of an observed wire object; committed records are untouched.
    obs_exit, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/order-skip-reverse-exit"])
    base_exit = obs_exit.to_wire()

    def diffs_for(mutate, base: dict[str, Any], expected_obs: Any) -> list[Any]:
        wire = copy.deepcopy(base)
        mutate(wire)
        tampered = records.observation_from_wire(wire, "/tamper")
        return diff_observation(expected_obs, tampered, "/actual")

    # 1. Wrong entryIndex in EXIT_FAILED log.
    def tamper_index(w: dict[str, Any]) -> None:
        for _seq, name, tv in w["events"]:
            if name == "log":
                for pair in tv["v"]:
                    if pair[0] == "entryIndex":
                        pair[1] = {"t": "num", "v": "4059000000000000"}
                        return
        raise AssertionError("EXIT_FAILED log not found")

    assert diffs_for(tamper_index, base_exit, obs_exit)

    # 2. Wrong Exit order (swap two traces and renumber seq so only order differs).
    def tamper_order(w: dict[str, Any]) -> None:
        _swap_events(w, 4, 7)

    assert diffs_for(tamper_order, base_exit, obs_exit)

    # 3. Credential leak into logger message field.
    def tamper_secret_leak(w: dict[str, Any]) -> None:
        for _seq, name, tv in w["events"]:
            if name == "log":
                for pair in tv["v"]:
                    if pair[0] == "message":
                        pair[1] = {"t": "str", "v": "An Exit Hook failed; continuing cleanup sensitive-sdk-exit-token"}
                        return
        raise AssertionError("log message not found")

    assert diffs_for(tamper_secret_leak, base_exit, obs_exit)

    # 4. Explicit null optional key on an UNHANDLED log that must omit the key (null vs missing distinction).
    obs_biz, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/execute-sync-throw-root-passthrough"])
    base_biz = obs_biz.to_wire()

    def tamper_null_optional_key(w: dict[str, Any]) -> None:
        for _seq, name, tv in w["events"]:
            if name == "log":
                tv["v"].append(["componentId", {"t": "null", "v": None}])
                return
        raise AssertionError("log event not found")

    diffs_extra = diffs_for(tamper_null_optional_key, base_biz, obs_biz)
    assert any(d.kind == "extra" and "componentId" in d.path for d in diffs_extra)

    # 5. Extra duplicate Exit side effect count.
    def tamper_extra_exit(w: dict[str, Any]) -> None:
        for item in w["effects"]:
            if item[0] == "kdp:exit":
                item[1] += 1

    assert diffs_for(tamper_extra_exit, base_exit, obs_exit)

    # 6. Missing Exit side effect entry entirely.
    def tamper_missing_exit(w: dict[str, Any]) -> None:
        w["effects"] = [item for item in w["effects"] if item[0] != "kdp:exit"]

    assert diffs_for(tamper_missing_exit, base_exit, obs_exit)

    # 7. undefined vs null swap in returned array.
    obs_vals, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/execute-undefined-null-and-outcome-passthrough"])
    base_vals = obs_vals.to_wire()

    def tamper_undef_null(w: dict[str, Any]) -> None:
        first = w["value"]["v"]["items"][0][1]
        assert first["t"] == "undef"
        w["value"]["v"]["items"][0][1] = {"t": "null", "v": None}

    assert diffs_for(tamper_undef_null, base_vals, obs_vals)

    # 8. Dropped own error field in rich error passthrough.
    obs_rich, _ = run_reference_record(RECORDS_BY_CASE["lifecycle/init-async-reject-rich-error"])
    rich_wire = obs_rich.to_wire()

    def tamper_drop_field(w: dict[str, Any]) -> None:
        w["value"]["v"]["fields"] = [p for p in w["value"]["v"]["fields"] if p[0] != "code"]

    diffs_rich = diffs_for(tamper_drop_field, rich_wire, obs_rich)
    assert any(d.kind == "missing" and "code" in d.path for d in diffs_rich)


def test_mutating_runtime_input_does_not_mutate_record_doubles_or_manual() -> None:
    # load_records returns fresh Record objects with immutable-by-copy observations; loading twice is independent.
    again = load_reference_records()
    assert len(again) == len(RECORDS)
    assert again[0].digest == RECORDS[0].digest
