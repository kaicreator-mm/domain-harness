"""Strict reference-record loader tests (PROTOCOL.md §4)."""
from __future__ import annotations

from dataclasses import replace

import pytest

from dh_oracle import compare, records, tagged
from dh_oracle.tagged import ProtocolError

from oracle_helpers import compact_line, make_observation_wire, make_record_dict, redigest


def test_parse_valid_record_variants(whitelist):
    wl = dict(whitelist)
    # extend registered test whitelist entry check via scenarios/doubles.json names
    for name in ("fake-clock", "fake-ids", "recording-log", "effect-counter", "cost-meter", "authz-table", "fault-at"):
        assert name in wl
    # 1. plain minimal record with positional input list of one TV
    d1 = make_record_dict("t/one")
    d1["input"] = [{"t": "str", "v": "x"}]
    d1["manual"] = None
    d1["digest"] = redigest(d1)
    r1 = records.parse_record(compact_line(d1), 7, whitelist=whitelist)
    assert r1.line == 7 and r1.case == "t/one" and r1.manual is None
    assert r1.input == [{"t": "str", "v": "x"}] and len(r1.input) == 1

    # 2. record with registered doubles, events, effects, cost, clock, ids, authz, partial manual
    doubles = {
        "clk": {"name": "fake-clock", "ticks": [1, 2]},
        "ids": {"name": "fake-ids", "sequence": ["a"]},
        "log": {"name": "recording-log"},
        "eff": {"name": "effect-counter"},
        "cost": {"name": "cost-meter"},
        "auth": {"name": "authz-table", "grants": [["s", True]], "default": False},
        "fault": {"name": "fault-at", "step": 1, "message": "boom"},
    }
    expected = make_observation_wire(
        kind="throw",
        value=tagged.encode("err-value"),
        events=[[0, "enter", {"t": "null", "v": None}], [1, "exit", {"t": "bool", "v": True}]],
        effects=[["exit", 1]], cost={"calls": 2}, clock=[1, 2], ids=["a"],
        authz=[["s", True]],
    )
    d2 = make_record_dict("t/two", doubles=doubles, expected=expected,
                          manual={"note": "partial manual only pins cost", "cost": {"calls": 2}})
    d2["input"] = [{"t": "num", "v": "3ff0000000000000"}, {"t": "null", "v": None}]
    d2["digest"] = redigest(d2)
    r2 = records.parse_record(compact_line(d2), 1, whitelist=whitelist)
    assert r2.doubles == doubles and r2.expected.events[0][1] == "enter"
    assert r2.expected.authz == [("s", True)] and r2.manual == d2["manual"]
    w = r2.expected.to_wire()
    w["cost"]["calls"] = 999
    assert r2.expected.cost["calls"] == 2, "to_wire must return a detached copy"


def test_parse_jsonl_multiple_and_lf_trailing(whitelist):
    d1, d2 = make_record_dict("t/a"), make_record_dict("t/b")
    text = compact_line(d1) + "\n" + compact_line(d2) + "\n"
    recs = records.parse_jsonl(text, whitelist=whitelist)
    assert [r.case for r in recs] == ["t/a", "t/b"] and [r.line for r in recs] == [1, 2]


def test_reject_cr_and_blank_lines():
    line = compact_line(make_record_dict("t/cr"))
    for text, expected_code in [
        (line + "\r\n", "BAD_JSONL"),
        (line[:40] + "\r" + line[40:] + "\n", "BAD_JSONL"),
        (line + "\n\n", "BAD_JSONL"),
        ("\n" + line + "\n", "BAD_JSONL"),
        ("   \n" + line + "\n", "BAD_JSONL"),
    ]:
        with pytest.raises(ProtocolError) as exc_info:
            records.parse_jsonl(text)
        assert exc_info.value.code == expected_code


def test_reject_duplicate_case_across_lines():
    line = compact_line(make_record_dict("t/dup"))
    with pytest.raises(ProtocolError) as exc_info:
        records.parse_jsonl(line + "\n" + line + "\n")
    assert exc_info.value.code == "DUPLICATE_CASE"
    assert exc_info.value.path == "/line/2/case"


def test_reject_missing_and_extra_record_keys():
    d_missing = make_record_dict("t/missing")
    del d_missing["env"]
    with pytest.raises(ProtocolError) as e1:
        records.parse_record(compact_line(d_missing), 1)
    assert e1.value.code == "BAD_RECORD"

    d_extra = make_record_dict("t/extra")
    d_extra["extra"] = True
    with pytest.raises(ProtocolError) as e2:
        records.parse_record(compact_line(d_extra), 1)
    assert e2.value.code == "BAD_RECORD"

    # duplicate JSON key inside a record line must also fail closed
    raw = compact_line(make_record_dict("t/dkey"))
    doubled = raw.replace('"case":"t/dkey"', '"case":"t/dkey","case":"t/other"', 1)
    with pytest.raises(ProtocolError) as e3:
        records.parse_record(doubled, 1)
    assert e3.value.code == "DUPLICATE_KEY"


@pytest.mark.parametrize("bad_sha", ["", "abc", "g" * 40, "A" * 40, "0" * 39, "0" * 41])
def test_reject_bad_ts_sha(bad_sha):
    d = make_record_dict("t/sha", ts_sha=bad_sha)
    with pytest.raises(ProtocolError) as exc_info:
        records.parse_record(compact_line(d), 1)
    assert exc_info.value.code == "BAD_RECORD"
    assert exc_info.value.path == "/line/1/ts_sha"


def test_reject_unregistered_double_and_extra_params(whitelist):
    for spec, expected_code in [
        ({"clk": {"name": "evil-eval", "ticks": [1]}}, "UNREGISTERED_DOUBLE"),
        ({"clk": {"name": "fake-clock", "ticks": [1], "hack": 1}}, "BAD_RECORD"),
    ]:
        d = make_record_dict("t/double", doubles=spec)
        with pytest.raises(ProtocolError) as exc_info:
            records.parse_record(compact_line(d), 1, whitelist=whitelist)
        assert exc_info.value.code == expected_code


def test_reject_digest_mismatch():
    d = make_record_dict("t/digest")
    d["expected"]["value"] = {"t": "num", "v": "4000000000000000"}  # tamper without redigesting
    with pytest.raises(ProtocolError) as exc_info:
        records.parse_record(compact_line(d), 3)
    assert exc_info.value.code == "DIGEST_MISMATCH"
    assert exc_info.value.path == "/line/3/digest"

    # digest computed by JS canonicalJson matches Python tagged.digest_of
    ok = make_record_dict("t/digest-ok")
    r = records.parse_record(compact_line(ok), 1)
    assert r.digest == tagged.digest_of(r.digest_payload())


def test_reject_unknown_manual_keys():
    for bad_manual in [
        {"note": "n", "unexpected": 1},
        {"kind": "maybe"},
        {},  # empty manual object disallowed (must be null or non-empty)
        "manual",
    ]:
        d = make_record_dict("t/manual", manual=bad_manual)
        with pytest.raises(ProtocolError) as exc_info:
            records.parse_record(compact_line(d), 1)
        assert exc_info.value.code == "BAD_RECORD"
        assert "/manual" in exc_info.value.path


def test_reject_event_seq_out_of_position():
    expected = make_observation_wire(events=[[1, "wrong-seq", {"t": "null", "v": None}]])
    d = make_record_dict("t/seq", expected=expected)
    with pytest.raises(ProtocolError) as exc_info:
        records.parse_record(compact_line(d), 2)
    assert exc_info.value.code == "BAD_RECORD"
    assert exc_info.value.path == "/line/2/expected/events/0"

    expected2 = make_observation_wire(events=[
        [0, "ok", {"t": "null", "v": None}], [2, "skip-1", {"t": "null", "v": None}]])
    d2 = make_record_dict("t/seq2", expected=expected2)
    with pytest.raises(ProtocolError):
        records.parse_record(compact_line(d2), 1)


@pytest.mark.parametrize("bad_env", [
    {"ratio": 1.5}, {"node": None}, {"list": [1]}, {"中": "non-ascii-key"}, ["not", "dict"],
])
def test_reject_env_float_or_nonconforming(bad_env):
    d = make_record_dict("t/env", env=bad_env)
    with pytest.raises(ProtocolError) as exc_info:
        records.parse_record(compact_line(d), 1)
    assert exc_info.value.code == "BAD_RECORD"
    assert exc_info.value.path.startswith("/line/1/env")


def test_load_doubles_whitelist_and_file_loader(tmp_path, whitelist):
    path = tmp_path / "doubles.json"
    path.write_text('{"doubles":[{"name":"a","params":["p"]},{"name":"a","params":[]}]}', encoding="utf-8")
    with pytest.raises(ProtocolError) as exc_info:
        records.load_doubles_whitelist(path)
    assert exc_info.value.code == "BAD_WHITELIST"

    jsonl = tmp_path / "r.jsonl"
    jsonl.write_bytes((compact_line(make_record_dict("t/file")) + "\n").encode("utf-8"))
    loaded = records.load_records(jsonl, whitelist=whitelist)
    assert len(loaded) == 1 and loaded[0].case == "t/file"


def test_observation_validation_and_manual_helper():
    obs_wire = make_observation_wire(kind="return", cost={"calls": 1})
    # observation_from_wire enforces full key set unless partial
    with pytest.raises(ProtocolError):
        records.observation_from_wire({"kind": "return"}, "/o")
    obs = records.observation_from_wire(obs_wire, "/o")
    assert obs.cost == {"calls": 1}
    rec = records.parse_record(compact_line(make_record_dict("t/h", expected=obs_wire,
                                                             manual={"note": "n", "cost": {"calls": 2}})), 1)
    mismatches = records.manual_mismatches(rec, compare.diff_manual)
    assert len(mismatches) == 1 and mismatches[0].path == "/expected/cost/calls"
    assert records.manual_mismatches(replace(rec, manual=None), compare.diff_manual) == []
