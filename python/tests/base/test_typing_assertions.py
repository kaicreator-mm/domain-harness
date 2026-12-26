"""类型样例 ``typing_assertions.py`` 的执行与覆盖检查。"""
from __future__ import annotations

import ast
from pathlib import Path

import domain_harness.base as base
from . import typing_assertions

TYPING_SAMPLE_PATH = Path(typing_assertions.__file__).resolve()

#: brief §4.2 要求的全部函数名 + 时钟/哨兵/错误类必须在类型样例中被断言。
REQUIRED_TYPE_COVERED = {
    "utf16_length",
    "utf8_byte_length",
    "to_well_formed",
    "is_safe_integer",
    "is_integer",
    "is_finite",
    "valid_number",
    "decode_utf8",
    "parse_json",
    "snapshot_json",
    "object",
    "array",
    "str_value",
    "schema",
    "invalid",
    "Clock",
    "SystemClock",
    "FakeClock",
    "UNDEFINED",
    "ModelJsonError",
}


def test_typing_sample_executes_and_uses_assert_type_for_public_surface() -> None:
    typing_assertions.check_callable_types()
    source = TYPING_SAMPLE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(TYPING_SAMPLE_PATH))

    assert_type_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "assert_type"
    ]
    assert len(assert_type_calls) >= 20, f"expected >=20 assert_type calls, got {len(assert_type_calls)}"

    referenced_names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    missing = REQUIRED_TYPE_COVERED - referenced_names
    assert not missing, f"type sample missing required names: {sorted(missing)}"

    # 公开 __all__ 中的函数确实存在于 base 模块
    for name in REQUIRED_TYPE_COVERED:
        assert hasattr(base, name), f"base missing {name}"
