"""Tagged value protocol v1 tests: round trips, strict rejection, NaN/-0, UTF-16, BigInt, errors."""
from __future__ import annotations

import math
import struct
from datetime import datetime, timezone

import pytest

from dh_oracle import tagged
from dh_oracle.tagged import (
    HOLE,
    INVALID_DATE,
    NAN_BITS,
    UNDEFINED,
    JsBigInt,
    ProtocolError,
    TsError,
)


def assert_value_equal(actual, expected):
    if expected is UNDEFINED or expected is HOLE or expected is INVALID_DATE:
        assert actual is expected
    elif isinstance(expected, float) and math.isnan(expected):
        assert isinstance(actual, float) and math.isnan(actual)
    elif isinstance(expected, float) and expected == 0.0:
        assert isinstance(actual, float) and tagged.pack_double(actual) == tagged.pack_double(expected)
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected)
        for a, e in zip(actual, expected):
            assert_value_equal(a, e)
    elif isinstance(expected, dict):
        assert isinstance(actual, dict) and set(actual) == set(expected)
        for k in expected:
            assert_value_equal(actual[k], expected[k])
    elif isinstance(expected, int) and not isinstance(expected, bool) and not isinstance(expected, JsBigInt):
        # plain Python int encodes as JS number (tag num) and decodes as binary64 float
        assert isinstance(actual, float) and actual == float(expected)
    else:
        assert (type(actual) is type(expected)
                or (isinstance(expected, JsBigInt) and isinstance(actual, JsBigInt)))
        assert actual == expected


ROUNDTRIP_VALUES = [
    UNDEFINED,
    None,
    True,
    False,
    0.0,
    -0.0,
    1.5,
    -2.25,
    math.inf,
    -math.inf,
    float("nan"),
    0,
    42,
    -(2**53 - 1),
    2**53,  # exact binary64 integer, representable as JS number
    JsBigInt(0),
    JsBigInt(-1),
    JsBigInt(2**100 + 12345),
    "",
    "hello",
    "中文",
    "\U0001F600",
    "\ud800",       # lone high surrogate
    "\udc00",       # lone low surrogate
    "\uffff",
    b"",
    b"\x00\xff\xfe",
    bytes(range(256)),
    [],
    [1, "two", None, True],
    [HOLE, 1, HOLE, 3],
    [HOLE, HOLE],
    [UNDEFINED, None],
    [],
    {"a": 1, "b": UNDEFINED},
    {"": None, "x/y~z": [HOLE, -0.0]},
    INVALID_DATE,
    datetime(2023, 11, 14, 22, 13, 20, 123000, tzinfo=timezone.utc),
    datetime(1970, 1, 1, tzinfo=timezone.utc),
    TsError("TypeError", "boom", {"code": "E_X", "stage": 2, "flag": True}),
    TsError("Error", "empty", {}),
]


@pytest.mark.parametrize("value", ROUNDTRIP_VALUES, ids=lambda v: type(v).__name__ + repr(v)[:30])
def test_encode_decode_roundtrip_all_tags(value):
    wire = tagged.encode(value)
    assert isinstance(wire, dict) and list(wire) == ["t", "v"]
    assert wire["t"] in tagged.TAGS
    decoded = tagged.decode(wire)
    assert_value_equal(decoded, value)
    # wire -> python -> wire is exact structural identity
    assert tagged.encode(decoded) == wire


def test_special_encoding_bits_and_tag_order():
    # bool -> JsBigInt -> int encoding precedence (PROTOCOL §2)
    assert tagged.encode(True) == {"t": "bool", "v": True}
    assert tagged.encode(JsBigInt(5)) == {"t": "int", "v": "5"}
    assert tagged.encode(5) == {"t": "num", "v": "4014000000000000"}
    # -0 and NaN bit patterns
    assert tagged.encode(-0.0)["v"] == "8000000000000000"
    assert tagged.encode(0.0)["v"] == "0000000000000000"
    assert tagged.pack_double(float("nan")) == NAN_BITS == "7ff8000000000000"
    neg_nan = struct.unpack(">d", bytes.fromhex("fff8000000000001"))[0]
    assert tagged.pack_double(neg_nan) == NAN_BITS
    assert tagged.encode(neg_nan)["v"] == NAN_BITS
    # hole vs undefined vs null in arrays; undef-valued key vs missing key in objects
    arr_wire = tagged.encode([HOLE, UNDEFINED, None])
    assert arr_wire["v"]["n"] == 3
    assert [idx for idx, _tv in arr_wire["v"]["items"]] == [1, 2]
    assert tagged.decode(arr_wire)[0] is HOLE
    assert tagged.decode(arr_wire)[1] is UNDEFINED
    assert tagged.decode(arr_wire)[2] is None
    obj_dec = tagged.decode(tagged.encode({"a": UNDEFINED, "b": None}))
    assert "a" in obj_dec and obj_dec["a"] is UNDEFINED and obj_dec["b"] is None
    assert "c" not in obj_dec
    # invalid date round trip
    assert tagged.decode(tagged.encode(INVALID_DATE)) is INVALID_DATE


def test_utf16_length_and_units():
    assert tagged.utf16_length("abc") == 3
    assert tagged.utf16_length("中文") == 2
    assert tagged.utf16_length("\U0001D49C") == 2  # surrogate pair D835 DC9C
    assert tagged.utf16_units("\U0001D49C") == [0xD835, 0xDC9C]
    assert tagged.utf16_length("\ud800") == 1
    assert tagged.utf16_length("\U0001F468\u200d\U0001F469\u200d\U0001F467") == 8
    assert tagged.from_utf16_units([0xD835, 0xDC9C]) == "\U0001D49C"


def test_jsbigint_subclass_semantics():
    b = tagged.decode({"t": "int", "v": "-9223372036854775808"})
    assert isinstance(b, JsBigInt) and issubclass(JsBigInt, int)
    assert int(b) == -9223372036854775808
    assert tagged.encode(b) == {"t": "int", "v": "-9223372036854775808"}


def test_error_name_fields_and_decode():
    exc = RuntimeError("outer")
    exc.code = "E_OUTER"
    wire = tagged.encode(exc)
    assert wire["t"] == "err"
    assert wire["v"]["name"] == "RuntimeError" and wire["v"]["message"] == "outer"
    # own instance attributes are fields; class name used when no string `name` attribute
    assert ["code", tagged.encode("E_OUTER")] in wire["v"]["fields"]
    assert all(k != "name" for k, _ in wire["v"]["fields"])

    named = TsError("TypeError", "bad input", {"code": "E_TYPE"})
    w2 = tagged.encode(named)
    assert w2 == {"t": "err", "v": {"name": "TypeError", "message": "bad input",
                                   "fields": [["code", {"t": "str", "v": "E_TYPE"}]]}}
    back = tagged.decode(w2)
    assert isinstance(back, TsError) and back.name == "TypeError" and back.message == "bad input"
    assert back.fields == {"code": "E_TYPE"}
    assert tagged.encode(back) == w2


@pytest.mark.parametrize("tv,expected_code", [
    ({"t": "wat", "v": None}, "UNKNOWN_TAG"),
    ({"t": "null", "v": None, "extra": 1}, "BAD_TAGGED_SHAPE"),
    ({"t": "null"}, "BAD_TAGGED_SHAPE"),
    ("not-a-dict", "NOT_A_TAGGED_VALUE"),
    ({"t": "null", "v": 0}, "BAD_PAYLOAD"),
    ({"t": "undef", "v": False}, "BAD_PAYLOAD"),
    ({"t": "bool", "v": 1}, "BAD_PAYLOAD"),
    ({"t": "num", "v": "3FF0000000000000"}, "BAD_NUM_PAYLOAD"),
    ({"t": "num", "v": "3ff0"}, "BAD_NUM_PAYLOAD"),
    ({"t": "num", "v": None}, "BAD_NUM_PAYLOAD"),
    ({"t": "int", "v": "-0"}, "BAD_PAYLOAD"),
    ({"t": "int", "v": "01"}, "BAD_PAYLOAD"),
    ({"t": "int", "v": "+1"}, "BAD_PAYLOAD"),
    ({"t": "int", "v": ""}, "BAD_PAYLOAD"),
    ({"t": "int", "v": 5}, "BAD_PAYLOAD"),
    ({"t": "str", "v": 1}, "BAD_PAYLOAD"),
    ({"t": "bytes", "v": 123}, "BAD_PAYLOAD"),
    ({"t": "arr", "v": {"items": [], "n": 0}}, "BAD_PAYLOAD"),  # reversed payload key order
    ({"t": "arr", "v": {"n": -1, "items": []}}, "BAD_PAYLOAD"),
    ({"t": "arr", "v": {"n": True, "items": []}}, "BAD_PAYLOAD"),
    ({"t": "obj", "v": "abc"}, "BAD_PAYLOAD"),
    ({"t": "obj", "v": [["k"]]}, "BAD_PAYLOAD"),
    ({"t": "err", "v": {"name": "Error", "message": "m"}}, "BAD_PAYLOAD"),
])
def test_decode_rejects_unknown_tag_and_bad_shapes(tv, expected_code):
    with pytest.raises(ProtocolError) as exc_info:
        tagged.decode(tv)
    assert exc_info.value.code == expected_code


def test_reject_duplicate_keys_in_text_and_pairs():
    for text in ['{"a":1,"a":2}', '{"x":{"a":1,"a":2}}', '[{"k":1,"k":1}]']:
        with pytest.raises(ProtocolError) as exc_info:
            tagged.loads_strict(text)
        assert exc_info.value.code == "DUPLICATE_KEY"
    tv_obj = {"t": "obj", "v": [["a", {"t": "num", "v": "3ff0000000000000"}],
                                ["a", {"t": "num", "v": "4000000000000000"}]]}
    with pytest.raises(ProtocolError) as e1:
        tagged.decode(tv_obj)
    assert e1.value.code == "DUPLICATE_KEY"
    tv_err = {"t": "err", "v": {"name": "Error", "message": "m",
                               "fields": [["c", {"t": "num", "v": "3ff0000000000000"}],
                                          ["c", {"t": "num", "v": "3ff0000000000000"}]]}}
    with pytest.raises(ProtocolError) as e2:
        tagged.decode(tv_err)
    assert e2.value.code == "DUPLICATE_KEY"


@pytest.mark.parametrize("text", [
    "NaN", "Infinity", "-Infinity", '{"a":NaN}', '{"a":Infinity}', "[NaN]", "-NaN",
])
def test_reject_nonfinite_json_literals(text):
    # `-NaN` is syntax error; all must be rejected with ProtocolError regardless of specific code label.
    with pytest.raises(ProtocolError):
        tagged.loads_strict(text)


@pytest.mark.parametrize("payload", [
    {"n": 2, "items": [[1, {"t": "null", "v": None}], [0, {"t": "null", "v": None}]]},  # unsorted
    {"n": 2, "items": [[0, {"t": "null", "v": None}], [0, {"t": "null", "v": None}]]},  # duplicate index
    {"n": 2, "items": [[2, {"t": "null", "v": None}]]},   # index == n out of range
    {"n": 2, "items": [[-1, {"t": "null", "v": None}]]},  # negative index
    {"n": 2, "items": [[True, {"t": "null", "v": None}]]},  # bool is not an int index
])
def test_reject_array_index_disorder(payload):
    with pytest.raises(ProtocolError) as exc_info:
        tagged.decode({"t": "arr", "v": payload})
    assert exc_info.value.code in ("UNSORTED_INDEX", "BAD_INDEX")


@pytest.mark.parametrize("b64", ["!!!!", "AAA", "AA AA", "AAA=A", "a===", "====", "Zm9vYmFy$"])
def test_reject_bad_base64(b64):
    with pytest.raises(ProtocolError) as exc_info:
        tagged.decode({"t": "bytes", "v": b64})
    assert exc_info.value.code == "BAD_PAYLOAD"


@pytest.mark.parametrize("value", [2**53 + 1, -(2**53) - 1, 2**60 + 1, 3**40])
def test_reject_unrepresentable_plain_int(value):
    with pytest.raises(ProtocolError) as exc_info:
        tagged.encode(value)
    assert exc_info.value.code == "NOT_A_JS_NUMBER"
    # Wrapping in JsBigInt is the explicit escape hatch for exact big integers.
    assert tagged.encode(JsBigInt(value))["t"] == "int"


@pytest.mark.parametrize("value", [lambda: 1, {1, 2}, object(), 1 + 2j, {"x": lambda: 2}])
def test_reject_unsupported_values(value):
    with pytest.raises(ProtocolError) as exc_info:
        tagged.encode(value)
    assert exc_info.value.code in ("UNSUPPORTED_VALUE",)


def test_non_string_dict_key_rejected():
    with pytest.raises(ProtocolError) as exc_info:
        tagged.encode({1: "a"})
    assert exc_info.value.code == "NON_STRING_KEY"


def test_canonical_json_domain_and_digest_stability():
    a = tagged.canonical_json({"b": [1, True, None, "中"], "a": "x"})
    b = tagged.canonical_json({"a": "x", "b": [1, True, None, "中"]})
    assert a == b and "\\u4e2d" in a
    assert tagged.digest_of({"b": 1, "a": 2}) == tagged.digest_of({"a": 2, "b": 1})
    for bad in [1.5, {"k": 2.5}, {"中": 1}, 2**53, -(2**53)]:
        with pytest.raises(ProtocolError):
            tagged.canonical_json(bad)


def test_depth_limit_enforced():
    deep = "leaf"
    for _ in range(tagged.MAX_DEPTH + 5):
        deep = [deep]
    with pytest.raises(ProtocolError) as exc_info:
        tagged.encode(deep)
    assert exc_info.value.code == "DEPTH_EXCEEDED"
