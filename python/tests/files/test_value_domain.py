"""B02 Python 值域边界与非别名/钩子安全专项测试（契约内投影差异逐类断言）。"""
from __future__ import annotations

import enum
import json
from collections import OrderedDict
from dataclasses import dataclass
from decimal import Decimal

import pytest
from dh_oracle import JsBigInt, specials

from domain_harness.files import JsonReader, YamlReader, read_json, read_yaml, write_json, write_yaml

FAIL_INVALID = {
    "kind": "FAILED",
    "failure": {"code": "DH_STD_FILE_INVALID", "message": "Invalid or unsafe file value"},
}
UNKNOWN_INPUT = {
    "kind": "UNKNOWN",
    "unknownReason": {"code": "DH_STD_FILE_INPUT", "message": "Invalid file input"},
}


def ok(value):
    return {"kind": "SUCCEEDED", "value": value}


@dataclass
class _Point:
    x: int = 1


class _Color(enum.IntEnum):
    RED = 1


class _ListSub(list):
    def __getitem__(self, idx):
        raise AssertionError("list subclass __getitem__ hook must not be called")


class _DictSub(dict):
    def __getitem__(self, key):
        raise AssertionError("dict subclass __getitem__ hook must not be called")

    def keys(self):
        raise AssertionError("dict subclass keys() hook must not be called")

    def __iter__(self):
        raise AssertionError("dict subclass __iter__ hook must not be called")


@pytest.mark.parametrize("bad_dict", [
    {1: "a"},
    {None: 1},
    {True: "bool-key"},
    {b"k": 1},
    {("tuple",): 1},
    {object(): 1},
    {"good": 1, 2: "bad"},
])
def test_non_string_dict_keys_rejected_invalid(bad_dict) -> None:
    # StandardJsonValue 的 dict 形态为 dict[str, StandardJsonValue]；非 str 键失败关闭判 INVALID（不强转/不静默丢弃）
    assert write_json(bad_dict) == FAIL_INVALID
    assert write_yaml(bad_dict) == FAIL_INVALID


@pytest.mark.parametrize("bad_value", [
    (1, 2),                     # tuple：非 list 数组域，拒绝
    _Point(),                   # dataclass 实例：非 dict 普通对象，拒绝
    Decimal("1.5"),             # Decimal：非原生 float/int，拒绝
    b"\x01\x02",                # bytes
    bytearray(b"\x01"),         # bytearray
    memoryview(b"\x01"),        # memoryview
    {1, 2},                     # set
    frozenset({1, 2}),          # frozenset
    _Color.RED,                 # IntEnum（type 非 int，按非 JS number 拒绝）
    JsBigInt(5),                # JsBigInt（对应 JS bigint）-> INVALID
    object(),                   # 非 dict 普通类实例 -> INVALID
    (lambda: 1),                # 函数 -> INVALID
])
def test_non_json_types_rejected_invalid(bad_value) -> None:
    assert write_json(bad_value) == FAIL_INVALID
    assert write_yaml(bad_value) == FAIL_INVALID


def test_generator_not_consumed_and_rejected() -> None:
    g = (x for x in [1, 2, 3])
    assert write_json(g) == FAIL_INVALID
    assert write_yaml(g) == FAIL_INVALID
    # 生成器未被迭代消费（禁止副作用）
    assert list(g) == [1, 2, 3]


def test_dict_and_list_subclasses_hooks_not_triggered_and_accepted() -> None:
    d = _DictSub({"b": 1, "a": [True, None]})
    assert write_json(d) == write_json({"b": 1, "a": [True, None]})
    assert write_yaml(d) == write_yaml({"b": 1, "a": [True, None]})

    lst = _ListSub([1, 2])
    assert write_json(lst) == ok("[\n  1,\n  2\n]\n")
    assert write_yaml(lst) == ok("- 1\n- 2\n")


def test_ordered_dict_accepted_with_js_key_order_and_yaml_quoting() -> None:
    od = OrderedDict([("b", 1), ("2", 2), ("1", 3), ("a", 4)])
    assert write_json(od) == ok('{\n  "1": 3,\n  "2": 2,\n  "b": 1,\n  "a": 4\n}\n')
    # YAML 键字符串 "1"/"2" 命中 core int 正则 -> 加双引号；键按整数索引升序在前
    assert write_yaml(od) == ok('"1": 3\n"2": 2\nb: 1\na: 4\n')


def test_bool_vs_int_and_large_int_and_float_domain() -> None:
    assert write_json(True) == ok("true\n")
    assert write_json(1) == ok("1\n")
    assert write_json(0) == ok("0\n")
    assert write_json(False) == ok("false\n")
    assert write_json(2**53 + 1) == ok("9007199254740992\n")
    assert write_json(-(2**53 + 1)) == ok("-9007199254740992\n")
    assert write_json(10**400) == FAIL_INVALID
    assert write_json(-(10**400)) == FAIL_INVALID


@pytest.mark.parametrize("bad_num", [float("nan"), float("inf"), float("-inf")])
def test_non_finite_floats_top_level_and_nested(bad_num) -> None:
    assert write_json(bad_num) == FAIL_INVALID
    assert write_yaml(bad_num) == FAIL_INVALID
    assert write_json({"n": bad_num}) == FAIL_INVALID
    assert write_yaml({"n": bad_num}) == FAIL_INVALID
    assert write_json([bad_num]) == FAIL_INVALID


def test_read_source_str_subclass_accepted_bytes_unknown() -> None:
    class MyStr(str):
        pass

    assert read_json(MyStr('{"a":1}')) == ok({"a": 1.0})
    assert read_yaml(MyStr("a: 1\n")) == ok({"a": 1.0})
    assert read_json(b'{"a":1}') == UNKNOWN_INPUT
    assert read_yaml(bytearray(b"a: 1")) == UNKNOWN_INPUT


def test_cycle_and_specials_rejected_or_accepted_without_leaks() -> None:
    cyc = {}
    cyc["self"] = cyc
    assert write_json(cyc) == FAIL_INVALID
    assert write_yaml(cyc) == FAIL_INVALID

    proxy = specials.build("proxy")
    pj = write_json(proxy)
    py = write_yaml(proxy)
    assert pj == FAIL_INVALID and py == FAIL_INVALID
    assert "keys" not in json.dumps(pj) and "get" not in json.dumps(py)

    assert write_json(specials.build("frozen-object")) == ok('{\n  "a": 1\n}\n')
    assert write_yaml(specials.build("frozen-object")) == ok("a: 1\n")
    assert write_json(specials.build("cyclic-object")) == FAIL_INVALID
    assert write_json(specials.build("map")) == FAIL_INVALID
    assert write_yaml(specials.build("set")) == FAIL_INVALID
    assert write_json(specials.build("date")) == FAIL_INVALID

    prom = specials.build("promise")
    try:
        assert write_json(prom) == FAIL_INVALID
    finally:
        prom.close()


def test_getter_and_proxy_markers_never_leak() -> None:
    class ThrowingObj:
        def __getattr__(self, name):
            raise RuntimeError("SECRET_GETTER_MARKER_123")

    out = write_json(ThrowingObj())
    out_y = write_yaml(ThrowingObj())
    assert out == FAIL_INVALID and out_y == FAIL_INVALID
    assert "SECRET_GETTER_MARKER_123" not in json.dumps(out)
    assert "SECRET_GETTER_MARKER_123" not in json.dumps(out_y)


def test_input_not_mutated_and_result_not_aliased() -> None:
    original = {"items": [1, 2, 3], "nested": {"k": "v"}}
    snapshot_copy = {"items": [1, 2, 3], "nested": {"k": "v"}}
    assert write_json(original)["kind"] == "SUCCEEDED"
    assert write_yaml(original)["kind"] == "SUCCEEDED"
    assert original == snapshot_copy
    assert original["items"] == [1, 2, 3]

    r1 = read_json('{"a":[1,2]}')
    r2 = read_json('{"a":[1,2]}')
    assert r1 == r2
    assert r1["value"] is not r2["value"]
    assert r1["value"]["a"] is not r2["value"]["a"]
    r1["value"]["a"].append(99)
    assert r2["value"]["a"] == [1.0, 2.0]


def test_readers_reusable_and_stateless() -> None:
    jr = JsonReader()
    yr = YamlReader()
    for i in range(20):
        assert jr.read('{"i":%d}' % i) == ok({"i": float(i)})
        assert yr.read("i: %d\n" % i) == ok({"i": float(i)})
        assert jr.write(i) == ok(f"{i}\n")
        assert yr.write("中") == ok("中\n")
