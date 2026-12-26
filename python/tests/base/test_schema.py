"""按 TS ``model-json.ts:102-125`` ``schema`` 语义独立推导的用例（含 strict/非 strict、enum、additionalProperties）。"""
from __future__ import annotations

import math

import pytest

from domain_harness.base import ModelJsonError, UNDEFINED, schema


def _code(fn, *args, **kwargs) -> str:
    with pytest.raises(ModelJsonError) as exc_info:
        fn(*args, **kwargs)
    return exc_info.value.code


def test_root_must_be_object_and_type_string_limits() -> None:
    assert _code(schema, {"type": "string"}, True) == "MODEL_SCHEMA_UNSUPPORTED"
    # root=False 时允许非 object 顶层 schema
    check_str = schema({"type": "string"}, True, False)
    assert check_str("abc") is True
    assert check_str(1) is False

    # object()/str() 自身的失败码为 MODEL_INVALID_JSON（非 MODEL_SCHEMA_UNSUPPORTED）
    assert _code(schema, None, True) == "MODEL_INVALID_JSON"
    assert _code(schema, [], True) == "MODEL_INVALID_JSON"
    assert _code(schema, {}, True) == "MODEL_INVALID_JSON"  # s.type undefined
    assert _code(schema, {"type": None}, True) == "MODEL_INVALID_JSON"
    assert _code(schema, {"type": "x" * 17}, True) == "MODEL_INVALID_JSON"
    assert _code(schema, {"type": "unknown"}, True) == "MODEL_SCHEMA_UNSUPPORTED"


def test_schema_allowed_keys_description_and_root_flag() -> None:
    base = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}
    check = schema(dict(base, description="meta"), False)
    assert check({}) is True
    # description 非字符串或存在额外未允许键
    assert _code(schema, dict(base, description=1), True) == "MODEL_SCHEMA_UNSUPPORTED"
    assert _code(schema, dict(base, enum=[{}]), True) == "MODEL_SCHEMA_UNSUPPORTED"
    assert _code(schema, dict(base, items={"type": "string"}), True) == "MODEL_SCHEMA_UNSUPPORTED"
    # description 显式 undefined 等同 JS s.description === undefined -> 允许
    assert schema(dict(base, description=UNDEFINED), False)({}) is True

    # root=False 允许 array/string/enum 顶层
    arr_check = schema({"type": "array", "items": {"type": "integer"}}, False, False)
    assert arr_check([1, 2]) is True
    assert arr_check([1.5]) is False
    assert arr_check(["1"]) is False
    assert arr_check("not array") is False
    # array 不允许 enum / additionalProperties / properties
    assert _code(schema, {"type": "array", "items": {"type": "integer"}, "enum": [[1]]}, False, False) == "MODEL_SCHEMA_UNSUPPORTED"
    assert _code(schema, {"type": "array", "additionalProperties": False, "items": {"type": "string"}}, False, False) == "MODEL_SCHEMA_UNSUPPORTED"


def test_object_additional_properties_strict_and_required_rules() -> None:
    # additionalProperties 必须严格为 False（缺失、True、None、0 全部 MODEL_SCHEMA_UNSUPPORTED）
    for bad_ap in ({}, {"additionalProperties": True}, {"additionalProperties": None}, {"additionalProperties": 0}):
        raw = {"type": "object", "properties": {}, "required": [], **bad_ap}
        assert _code(schema, raw, True) == "MODEL_SCHEMA_UNSUPPORTED"

    raw = {
        "type": "object",
        "additionalProperties": False,
        "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
        "required": ["name"],
    }
    loose = schema(raw, False)
    # 非 strict：非必需键可缺席；additionalProperties=false 意味着未声明的多余键永远拒绝
    assert loose({"name": "a"}) is True
    assert loose({"name": "a", "age": 3}) is True
    assert loose({"age": 3}) is False  # 缺 required
    assert loose({"name": "a", "extra": True}) is False  # 额外键仍拒绝
    assert loose({"name": "a", "age": 1.5}) is False  # integer 拒绝非整数
    assert loose({"name": 1}) is False
    assert loose(None) is False and loose([1]) is False and loose("x") is False and loose(1) is False

    # strict=True 构造期要求 required 数量等于 properties 键数（此处 1 != 2 -> 拒绝）
    assert _code(schema, raw, True) == "MODEL_SCHEMA_UNSUPPORTED"
    strict_raw = dict(raw, required=["name", "age"])
    strict_check = schema(strict_raw, True)
    assert strict_check({"name": "a", "age": 3}) is True
    assert strict_check({"name": "a"}) is False

    # required 重复、required 键不在 properties、required 缺失、properties 非对象
    assert _code(schema, dict(raw, required=["name", "name"]), False) == "MODEL_SCHEMA_UNSUPPORTED"
    assert _code(schema, dict(raw, required=["missing"]), False) == "MODEL_SCHEMA_UNSUPPORTED"
    assert _code(schema, dict(raw, required=[]), True) == "MODEL_SCHEMA_UNSUPPORTED"
    missing_req = {k: v for k, v in raw.items() if k != "required"}
    assert _code(schema, missing_req, False) == "MODEL_INVALID_JSON"
    assert _code(schema, dict(raw, properties=None), False) == "MODEL_INVALID_JSON"
    assert _code(schema, dict(raw, required="name"), False) == "MODEL_INVALID_JSON"
    assert _code(schema, dict(raw, required=["x" * 1025]), False) == "MODEL_INVALID_JSON"


def test_array_items_undefined_vs_null_and_enum_rules() -> None:
    assert _code(schema, {"type": "array"}, False, False) == "MODEL_SCHEMA_UNSUPPORTED"
    assert _code(schema, {"type": "array", "items": UNDEFINED}, False, False) == "MODEL_SCHEMA_UNSUPPORTED"
    # items 显式为 null（JSON null 而非 undefined）会进入递归 schema(None) -> object(None) -> MODEL_INVALID_JSON
    assert _code(schema, {"type": "array", "items": None}, False, False) == "MODEL_INVALID_JSON"

    # enum 不能出现在 object/array 之外的 allowed 限制已在上面覆盖；enum 为空或成员类型不符 -> UNSUPPORTED
    for raw, expected_code in [
        ({"type": "string", "enum": []}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "string", "enum": ["a", 1]}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "integer", "enum": [1, 1.5]}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "integer", "enum": [1, 2**53]}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "number", "enum": [1, math.nan]}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "number", "enum": [1, math.inf]}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "number", "enum": "a"}, "MODEL_INVALID_JSON"),
        ({"type": "boolean", "enum": [0, 1]}, "MODEL_SCHEMA_UNSUPPORTED"),
        ({"type": "null", "enum": [False]}, "MODEL_SCHEMA_UNSUPPORTED"),
    ]:
        assert _code(schema, raw, False, False) == expected_code

    enum_str = schema({"type": "string", "enum": ["a", "中", ""]}, False, False)
    assert enum_str("中") is True and enum_str("") is True and enum_str("b") is False and enum_str(1) is False

    enum_num = schema({"type": "number", "enum": [0, 1.5]}, False, False)
    assert enum_num(-0.0) is True  # SameValueZero: -0 与 +0 相同，且 number 标量允许 -0
    assert enum_num(1.5) is True and enum_num(True) is False and enum_num("1.5") is False

    enum_int = schema({"type": "integer", "enum": [0, -1]}, False, False)
    assert enum_int(-0.0) is True  # Number.isSafeInteger(-0) 为 True
    assert enum_int(False) is False and enum_int(0.5) is False

    enum_bool = schema({"type": "boolean", "enum": [True]}, False, False)
    assert enum_bool(True) is True and enum_bool(False) is False and enum_bool(1) is False

    enum_null = schema({"type": "null"}, False, False)
    assert enum_null(None) is True and enum_null(False) is False and enum_null(0) is False


def test_nested_recursive_schemas_and_integer_range() -> None:
    raw = {
        "type": "object",
        "additionalProperties": False,
        "properties": {
            "tags": {"type": "array", "items": {"type": "string"}},
            "nested": {
                "type": "object",
                "additionalProperties": False,
                "properties": {"v": {"type": "number"}},
                "required": ["v"],
            },
        },
        "required": ["tags"],
    }
    check = schema(raw, False)
    assert check({"tags": ["a", "b"]}) is True
    assert check({"tags": []}) is True
    assert check({"tags": ["a"], "nested": {"v": 1.25}}) is True
    assert check({"tags": [1]}) is False
    assert check({"tags": ["a"], "nested": {"v": math.inf}}) is False
    assert check({"tags": ["a"], "nested": {"v": 1, "w": 2}}) is False

    # integer 使用 Number.isSafeInteger 而非 validNumber（允许 -0、但拒绝超安全范围整数）
    int_check = schema({"type": "integer"}, True, False)
    assert int_check(9007199254740991) is True
    assert int_check(9007199254740992) is False
    assert int_check(-0.0) is True
