"""``json_stringify`` 与 JS ``JSON.stringify`` 的逐字节一致性（RV-M01-2 上游根因，第四轮）。

所有期望值取自 Node v22.23.3 的 ``JSON.stringify`` 实测（W02-fix-r4-addendum 第 2 点）。
TS 侧没有独立的 ``json_stringify`` 函数，对应物是散布在 W02 文件里的 ``JSON.stringify``
调用点：模型 stamp（native-workflow-composition.ts:375-377）、safeDetail 的字节核算
（workflow-managed-node.ts:31/:55/:63/:188/:213/:275）、交付字节上限
（workflow-managed-runtime.ts:702）。Python 实现在 ``_runtime.py`` 的 ``json_stringify``/
``_json_object``，全仓唯一曾用 ``repr`` 的序列化点（A02-fix 的
``base._numbers.js_number_to_string`` 之前一直未被 session 使用）。
"""
from __future__ import annotations

import pytest

from domain_harness.session._runtime import json_stringify


@pytest.mark.parametrize(
    "value,expected",
    [
        pytest.param(1e-7, "1e-7", id="float-1e-7"),
        pytest.param(1e-6, "0.000001", id="float-1e-6"),
        pytest.param(1.5e-7, "1.5e-7", id="float-1.5e-7"),
        pytest.param(2e-7, "2e-7", id="float-2e-7"),
        pytest.param(-0.0, "0", id="neg-zero"),
        pytest.param(1e21, "1e+21", id="float-1e21"),
        pytest.param(1e20, "100000000000000000000", id="float-1e20"),
        pytest.param(1e-5, "0.00001", id="float-1e-5"),
        pytest.param(0.1, "0.1", id="float-0.1"),
        pytest.param(2.0, "2", id="float-2.0"),
        pytest.param(float("nan"), "null", id="nan"),
        pytest.param(float("inf"), "null", id="inf"),
        pytest.param(float("-inf"), "null", id="neg-inf"),
    ],
)
def test_json_stringify_float_semantics(value: float, expected: str) -> None:
    assert json_stringify(value) == expected


@pytest.mark.parametrize(
    "value,expected",
    [
        # JS number 是 binary64：超出安全整数范围的整数先舍入再输出（Node 实测
        # JSON.stringify(2**53+1) → 9007199254740992）。
        pytest.param(2**53 + 1, "9007199254740992", id="int-past-safe-range"),
        pytest.param(-(2**53) - 1, "-9007199254740992", id="int-past-safe-range-negative"),
        pytest.param(2**53, "9007199254740992", id="int-at-safe-edge"),
        pytest.param(-(2**53), "-9007199254740992", id="int-at-safe-edge-negative"),
        # 溢出到 ±Infinity 的超大 int 按 JSON 规则输出 null（Number(10**400) = Infinity）。
        pytest.param(10**400, "null", id="int-overflow"),
        pytest.param(-(10**400), "null", id="int-overflow-negative"),
        pytest.param(0, "0", id="int-zero"),
        pytest.param(-1, "-1", id="int-negative"),
    ],
)
def test_json_stringify_int_semantics(value: int, expected: str) -> None:
    assert json_stringify(value) == expected


def test_json_stringify_object_key_rules() -> None:
    # 规范数组索引键升序在前、其余按插入序（Node 实测 {2,1,x,10} → {"1","2","10","x"}）。
    assert json_stringify({2: "a", 1: "b", "x": "c", 10: "d"}) == '{"1":"b","2":"a","10":"d","x":"c"}'
    # ToString 后重名只保留后写入的值（JS 对象不可能同时拥有 1 与 "1" 两个键）。
    assert json_stringify({1: "a", "1": "b"}) == '{"1":"b"}'
    assert json_stringify({"1": "a", 1: "b"}) == '{"1":"b"}'
    # 规范数组索引边界：4294967294 是数组索引（升序在前），4294967295 不是（按插入序）。
    assert json_stringify({4294967294: "a", 4294967295: "b", "x": "c"}) == '{"4294967294":"a","4294967295":"b","x":"c"}'
    assert json_stringify({"4294967294": "a", "4294967295": "b", "x": "c"}) == '{"4294967294":"a","4294967295":"b","x":"c"}'
    # 前导零不是规范数组索引（保持插入序）。
    assert json_stringify({"01": "a", 1: "b"}) == '{"1":"b","01":"a"}'
    # True/False/None 键按 JS ToString → "true"/"false"/"null"。
    assert json_stringify({True: "a", None: "b", False: "c"}) == '{"true":"a","null":"b","false":"c"}'
    # 浮点键：2.0 → "2"（进数组索引组），2.5 → "2.5"；负数键非数组索引。
    assert json_stringify({2.5: "a", 2.0: "b"}) == '{"2":"b","2.5":"a"}'
    assert json_stringify({-1: "a"}) == '{"-1":"a"}'
    # 数值键经 binary64：2**53+1 → "9007199254740992"；1e21 → "1e+21"。
    assert json_stringify({2**53 + 1: "a"}) == '{"9007199254740992":"a"}'
    assert json_stringify({1e21: "a"}) == '{"1e+21":"a"}'


def test_json_stringify_nested_numbers_and_key_order() -> None:
    # Node 实测：{"a":[1,2e-7,{"b":-0}],"2":"x","z":null} → {"2":"x","a":[1,2e-7,{"b":0}],"z":null}
    assert json_stringify({"a": [1, 2e-7, {"b": -0.0}], "2": "x", "z": None}) == '{"2":"x","a":[1,2e-7,{"b":0}],"z":null}'


def test_json_object_via_node_source_bytes_matches_json_stringify() -> None:
    """safeDetail 的 source 字节核算走同一条对象口径（_node.py 的 _json_object 接线）。"""
    from domain_harness.session._node import _json_object

    source = {
        "key": "k", "id": "i", "scope": "s", "revision": "r", "status": "resolved",
    }
    assert _json_object(list(source.items())) == json_stringify(source)
    # 数字/布尔/重名键的口径也一致（同一 helper）。
    assert _json_object([(2, "a"), (1, "b"), (1, "c")]) == json_stringify({2: "a", 1: "c"})
