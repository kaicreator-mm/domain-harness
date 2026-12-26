"""``domain_harness.base`` 公开函数的类型样例（标准库 ``typing.assert_type``，mypy/pyright 可直接检查）。

未引入 mypy/pyright 额外依赖（dev 依赖保持 ``pytest>=8``）；本文件同时通过 pytest 执行
``check_callable_types()`` 与 AST 覆盖检查，保证类型断言与公开签名同步。
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any, NoReturn, assert_type

from domain_harness.base import (
    Clock,
    FakeClock,
    JsonValue,
    ModelJsonError,
    SystemClock,
    UNDEFINED,
    Undefined,
    array,
    decode_utf8,
    invalid,
    is_finite,
    is_integer,
    is_safe_integer,
    object,
    parse_json,
    schema,
    snapshot_json,
    str_value,
    to_well_formed,
    utf16_length,
    utf8_byte_length,
    valid_number,
)

_SCHEMA_RAW: JsonValue = {
    "type": "object",
    "properties": {"x": {"type": "integer"}},
    "required": ["x"],
    "additionalProperties": False,
}


def check_callable_types() -> None:
    """所有公开函数的入参/返回类型断言（使用合法输入，也可在运行时直接执行）。"""
    assert_type(UNDEFINED, Undefined)
    assert_type(utf16_length("\U0001d49c"), int)
    assert_type(utf8_byte_length("\U0001d49c"), int)
    assert_type(to_well_formed("x"), str)

    assert_type(is_safe_integer(1), bool)
    assert_type(is_integer(1.0), bool)
    assert_type(is_finite(0.5), bool)
    assert_type(valid_number(1.25), bool)

    assert_type(decode_utf8(b"abc"), str)
    assert_type(decode_utf8(b"abc", fatal=True), str)

    assert_type(parse_json("null", 1024), JsonValue)
    assert_type(snapshot_json({"a": [1, None]}, 1024), JsonValue)

    obj_dict = object({"a": 1})
    assert_type(obj_dict, dict[str, Any])
    arr_list = array([1])
    assert_type(arr_list, list[Any])
    assert_type(str_value("abc"), str)
    assert_type(str_value("abc", 100), str)

    check_fn = schema(_SCHEMA_RAW, True)
    assert_type(check_fn, Callable[[JsonValue], bool])
    assert_type(check_fn({"x": 1}), bool)
    assert_type(schema(_SCHEMA_RAW, False, True), Callable[[JsonValue], bool])

    sys_clock: Clock = SystemClock()
    fake_clock: Clock = FakeClock([0, 1])
    assert_type(sys_clock.now(), int)
    assert_type(fake_clock.now(), int)
    assert_type(SystemClock().now(), int)
    assert_type(FakeClock([5]).now(), int)

    err = ModelJsonError("MODEL_INVALID_JSON")
    assert_type(err.code, str)


def check_static_only_shapes() -> NoReturn:
    """静态形状断言（含 NoReturn 与结构化 Protocol 匹配），运行时不调用此函数。"""
    class CustomClock:
        def now(self) -> int:
            return 0

    custom: Clock = CustomClock()
    assert_type(custom.now(), int)
    assert_type(invalid("MODEL_INVALID_JSON"), NoReturn)
    raise AssertionError("static-only")


if __name__ == "__main__":  # pragma: no cover - 手动静态/运行自检入口
    check_callable_types()
