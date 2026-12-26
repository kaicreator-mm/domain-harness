"""Regression tests for kernel defects reported by the A01 Builder review (all fixed in-kernel).

Each test is the minimal reproduction from the report; together they pin the protocol rules that
the first implementation missed: digest over the raw ``input`` wire form, located-diff path
convention, canonical base64, ASCII-only decimal payloads, overflow to ``NOT_A_JS_NUMBER``, and
the distinction between duplicate keys and non-finite literals in strict JSON.
"""
import copy
from datetime import datetime, timezone

import pytest

from dh_oracle import compare, records, tagged
from dh_oracle.tagged import ProtocolError


def _core(**overrides):
    core = {
        "protocol": "dh-oracle/record/v1", "case": "kernel/single-input", "scenario": "kernel",
        "doubles": {}, "input": {"t": "null", "v": None}, "env": {}, "ts_sha": "0" * 40,
        "expected": {"kind": "return", "value": {"t": "null", "v": None}, "events": [], "effects": [],
                     "cost": {}, "clock": [], "ids": [], "authz": []},
        "manual": None,
    }
    core.update(overrides)
    core["digest"] = tagged.digest_of({k: core[k] for k in ("case", "scenario", "doubles", "input", "expected", "manual")})
    return core


def test_single_tagged_input_record_digest_round_trips():
    """A record whose ``input`` is one tagged value (not a list) must verify against its own digest."""
    record = records.parse_record(records.dumps_compact(_core()), 1)
    assert record.input == [{"t": "null", "v": None}]        # normalized positional form
    assert record.raw_input == {"t": "null", "v": None}      # digest is computed over the wire form
    assert tagged.digest_of(record.digest_payload()) == record.digest


def test_single_tagged_input_tamper_is_located_at_digest():
    core = _core()
    core["input"] = {"t": "bool", "v": True}                 # changed without recomputing the digest
    with pytest.raises(ProtocolError) as info:
        records.parse_record(records.dumps_compact(core), 1)
    assert (info.value.code, info.value.path) == ("DIGEST_MISMATCH", "/line/1/digest")


def test_located_diff_paths_follow_protocol_section_5():
    """`/v/<key>` and `/v/items/<i>` name a tagged value; a leaf difference extends it with `/v`."""
    one = tagged.encode({"x": 1, "a/b~c": [1]})
    two = tagged.encode({"x": 2, "a/b~c": [2]})
    paths = {d.path for d in compare.diff_tagged(one, two, "/value")}
    assert paths == {"/value/v/x/v", "/value/v/a~1b~0c/v/items/0/v"}
    err_a = tagged.TsError("TypeError", "m", {"code": "A"})
    err_b = tagged.TsError("TypeError", "m", {"code": "B"})
    assert [d.path for d in compare.diff_tagged(tagged.encode(err_a), tagged.encode(err_b), "/value")] == [
        "/value/v/fields/code/v"]


@pytest.mark.parametrize("payload", ["AB==", "AA===", "AA==\n", "a a=", "AA== ", "AAB="])
def test_bytes_payload_must_be_canonical_base64(payload):
    with pytest.raises(ProtocolError) as info:
        tagged.decode({"t": "bytes", "v": payload})
    assert info.value.code == "BAD_PAYLOAD"
    assert tagged.decode(tagged.encode(bytes(range(256)))) == bytes(range(256))
    assert tagged.encode(tagged.decode({"t": "bytes", "v": "AA==" })) == {"t": "bytes", "v": "AA=="}


@pytest.mark.parametrize("payload", ["١٢٣", "²", "01", "-0", "+1", " 1", "1 ", "1.0", "1e3", "", "0x10"])
def test_bigint_payload_is_ascii_decimal_without_leading_zeros(payload):
    with pytest.raises(ProtocolError) as info:
        tagged.decode({"t": "int", "v": payload})
    assert info.value.code == "BAD_PAYLOAD"
    assert tagged.decode({"t": "int", "v": "-9007199254740993"}) == tagged.JsBigInt(-9007199254740993)


def test_unrepresentable_int_raises_protocol_error_not_overflow():
    for value in (10**400, -(10**400), 2**53 + 1):
        with pytest.raises(ProtocolError) as info:
            tagged.encode(value)
        assert info.value.code == "NOT_A_JS_NUMBER"
    assert tagged.encode(2**53) == {"t": "num", "v": "4340000000000000"}
    assert tagged.encode(tagged.JsBigInt(10**400)) == {"t": "int", "v": str(10**400)}


def test_strict_json_distinguishes_duplicate_keys_from_non_finite_literals():
    with pytest.raises(ProtocolError) as info:
        tagged.loads_strict('{"a": NaN}')
    assert info.value.code == "NON_FINITE_LITERAL"
    with pytest.raises(ProtocolError) as info:
        tagged.loads_strict("[Infinity, -Infinity]")
    assert info.value.code == "NON_FINITE_LITERAL"
    with pytest.raises(ProtocolError) as info:
        tagged.loads_strict('{"a": 1, "a": 2}')
    assert info.value.code == "DUPLICATE_KEY"
    with pytest.raises(ProtocolError) as info:
        tagged.loads_strict('{"outer": {"x": 1, "x": 2}}')
    assert info.value.code == "DUPLICATE_KEY"
    assert tagged.loads_strict('{"a": 1e400}') == {"a": float("inf")}   # a number token, not a literal


@pytest.mark.parametrize("payload", ["+12", " 12", "12 ", "-0", "012", "1.5", "1e3", "", "０"])
def test_date_payload_is_decimal_epoch_milliseconds(payload):
    with pytest.raises(ProtocolError) as info:
        tagged.decode({"t": "date", "v": payload})
    assert info.value.code == "BAD_PAYLOAD"
    for good in ("0", "-1", "1700000000123"):
        assert tagged.encode(tagged.decode({"t": "date", "v": good})) == {"t": "date", "v": good}
    assert tagged.encode(tagged.decode({"t": "date", "v": None})) == {"t": "date", "v": None}


def test_date_payload_range_matches_js_time_clip_and_fails_closed_beyond_datetime():
    """|ms| beyond the JS TimeClip limit is an invalid Date on both ends; inside the JS range but
    outside Python's datetime (year > 9999) the Python decoder fails closed with a located error."""
    limit = tagged.MAX_TIME_CLIP_MS
    assert tagged.decode({"t": "date", "v": str(limit + 1)}) is tagged.INVALID_DATE
    assert tagged.decode({"t": "date", "v": str(-limit - 1)}) is tagged.INVALID_DATE
    assert tagged.encode(tagged.decode({"t": "date", "v": str(limit + 1)})) == {"t": "date", "v": None}
    with pytest.raises(ProtocolError) as info:
        tagged.decode({"t": "date", "v": "253402300800000"}, "/")   # year 10000: a valid JS Date, not a Python one
    assert (info.value.code, info.value.path) == ("DATE_OUT_OF_RANGE", "/v")
    last = datetime(9999, 12, 31, 23, 59, 59, 999000, tzinfo=timezone.utc)   # datetime.MAXYEAR
    assert tagged.encode(tagged.decode(tagged.encode(last))) == {"t": "date", "v": "253402300799999"}


def test_observation_wire_copy_is_detached():
    record = next(r for r in records.parse_jsonl(_SAMPLE) if r.case == "kernel/effects")
    wire = record.expected.to_wire()
    wire["effects"].append(["exit", 9])
    wire["value"]["v"]["fields"].append(["code", {"t": "str", "v": "X"}])
    assert record.expected.effects == [("exit", 1)] and record.expected.value["v"]["fields"] == []
    assert copy.deepcopy(record.expected.value) is not record.expected.value


_SAMPLE = records.dumps_compact(_core(
    case="kernel/effects",
    expected={"kind": "throw", "value": tagged.encode(tagged.TsError("Error", "x", {})), "events": [],
              "effects": [["exit", 1]], "cost": {}, "clock": [], "ids": [], "authz": []})) + "\n"
