"""哨兵区分与重复规范化稳定性测试（预期依据 TS ``model-json.ts`` 语义独立写出）。"""
from __future__ import annotations

import copy

import pytest

from domain_harness.base import (
    UNDEFINED,
    ModelJsonError,
    Undefined,
    array,
    object,
    parse_json,
    snapshot_json,
    str_value,
)


def test_undefined_singleton_and_repr() -> None:
    assert repr(UNDEFINED) == "UNDEFINED"
    assert isinstance(UNDEFINED, Undefined)
    assert Undefined() is UNDEFINED
    assert copy.deepcopy(UNDEFINED) is UNDEFINED
    assert not bool(UNDEFINED)


def test_missing_null_false_zero_empty_and_non_bmp_are_distinct() -> None:
    # 身份/相等性：哨兵与 null、false、0、空串、非 BMP 字符串两两可区分。
    others = [None, False, 0, "", "\U0001d49c", "\U0001f600"]
    for value in others:
        assert UNDEFINED is not value
        assert UNDEFINED != value

    # Python 中 False == 0，故额外用类型与 identity 证明 bool 与数值通道分离。
    assert None is not False
    assert False is not True
    assert 0 is not False
    assert type(False) is bool
    assert type(0) is int

    parsed_null = parse_json("null", 100)
    parsed_false = parse_json("false", 100)
    parsed_zero = parse_json("0", 100)
    parsed_empty = parse_json('""', 100)
    parsed_non_bmp = parse_json('"\\ud835\\udc9c"', 100)
    assert parsed_null is None
    assert parsed_false is False and type(parsed_false) is bool
    assert parsed_zero == 0 and type(parsed_zero) is not bool
    assert parsed_empty == "" and type(parsed_empty) is str
    assert parsed_non_bmp == "\U0001d49c" and len(parsed_non_bmp) == 1

    snap_null = snapshot_json(None, 100)
    snap_false = snapshot_json(False, 100)
    snap_zero = snapshot_json(0, 100)
    snap_empty = snapshot_json("", 100)
    snap_non_bmp = snapshot_json("\U0001d49c", 100)
    assert snap_null is None
    assert snap_false is False and type(snap_false) is bool
    assert type(snap_zero) is int and snap_zero == 0
    assert snap_empty == ""
    assert snap_non_bmp == "\U0001d49c"

    # 缺失不会悄悄变成 null：snapshot_json 拒绝 undefined。
    for missing in (UNDEFINED,):
        with pytest.raises(ModelJsonError) as exc_info:
            snapshot_json(missing, 100)
        assert exc_info.value.code == "MODEL_INVALID_JSON"

    # dict 键存在且为哨兵 != 键缺失
    d_with_undef = {"a": UNDEFINED}
    assert "a" in d_with_undef
    assert "b" not in d_with_undef


def test_repeated_snapshot_results_stable_equal_and_non_aliased() -> None:
    source = {"b": [1.0, {"x": "中文", "y": None}], "a": "ok"}
    r1 = snapshot_json(source, 10000)
    r2 = snapshot_json(source, 10000)

    assert r1 == r2 == source
    assert r1 is not r2 and r1 is not source
    assert r1["b"] is not r2["b"] and r1["b"] is not source["b"]
    assert r1["b"][1] is not r2["b"][1]

    # 修改某一次返回值不影响输入，也不影响其他返回值。
    cast_b = r1["b"]
    assert isinstance(cast_b, list)
    cast_b.append("mutated")
    assert r2["b"] == [1.0, {"x": "中文", "y": None}]
    assert source["b"] == [1.0, {"x": "中文", "y": None}]

    # 共享子结构（DAG，非环）允许；环拒绝。
    shared = {"k": 1}
    dag = snapshot_json({"left": shared, "right": shared}, 1000)
    assert dag == {"left": {"k": 1}, "right": {"k": 1}}

    cyclic: dict = {"k": 1}
    cyclic["self"] = cyclic
    with pytest.raises(ModelJsonError) as exc_info:
        snapshot_json(cyclic, 1000)
    assert exc_info.value.code == "MODEL_INVALID_JSON"


def test_object_array_str_value_helpers() -> None:
    d = {"a": 1}
    assert object(d) is d
    a = [1, 2]
    assert array(a) is a
    s = "中"  # UTF-16 length = 1，UTF-8 bytes = 3
    assert str_value(s, 3) == "中"
    with pytest.raises(ModelJsonError) as exc_info:
        str_value(s, 2)
    assert exc_info.value.code == "MODEL_INVALID_JSON"
    with pytest.raises(ModelJsonError):
        object([])
    with pytest.raises(ModelJsonError):
        array({})
