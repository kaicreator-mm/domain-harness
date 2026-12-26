"""类型样例执行与 ``typing.get_type_hints`` / ``__annotations__`` / TypedDict 元数据核对。"""
from __future__ import annotations

import ast
import typing
from pathlib import Path

import domain_harness.expression as ex
from domain_harness.base import UNDEFINED

from .helpers import INVALID, INPUT
from .typing_sample import check_surface_types


def test_typing_sample_executes_and_has_sufficient_assert_type_calls() -> None:
    sample_path = Path(__file__).resolve().with_name("typing_sample.py")
    assert sample_path.is_file(), sample_path
    source = sample_path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(sample_path))
    assert_type_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "assert_type"
    ]
    assert len(assert_type_calls) >= 25, f"expected >=25 assert_type calls, got {len(assert_type_calls)}"

    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    required = {"BoundedExpressionElement", "ExpressionLimits", "ExpressionScalar", "ExpressionError", "UNDEFINED"}
    assert required <= names, required - names

    count = check_surface_types()
    assert count == len(assert_type_calls), (count, len(assert_type_calls))


def test_public_annotations_are_runtime_types_not_strings() -> None:
    hints_eval = typing.get_type_hints(ex.BoundedExpressionElement.evaluate)
    assert hints_eval["ast_json"] is str
    assert hints_eval["input_json"] is str
    assert hints_eval["return"] == ex.ExpressionScalar
    for k, v in hints_eval.items():
        assert not isinstance(v, str), f"stringified annotation {k}={v!r}"
    for k, v in ex.BoundedExpressionElement.evaluate.__annotations__.items():
        assert not isinstance(v, str), f"raw __annotations__ must not be stringified: {k}={v!r}"

    hints_limits = typing.get_type_hints(ex.ExpressionLimits)
    assert set(hints_limits) == {
        "maxAstNodes", "maxAstDepth", "maxInputBytes",
        "maxOperations", "maxPathSegments", "maxStringBytes",
    }
    assert ex.ExpressionLimits.__required_keys__ == frozenset(hints_limits)
    assert ex.ExpressionLimits.__optional_keys__ == frozenset()
    for k, tp in hints_limits.items():
        assert tp is int
        assert ex.ExpressionLimits.__annotations__[k] is int


def test_typed_dict_instantiates_mapping_usable_as_options() -> None:
    lim = ex.ExpressionLimits(
        maxAstNodes=8,
        maxAstDepth=4,
        maxInputBytes=128,
        maxOperations=4,
        maxPathSegments=2,
        maxStringBytes=16,
    )
    assert type(lim) is dict
    el = ex.BoundedExpressionElement()
    assert el.evaluate('{"op":"literal","value":"ok"}', "{}", lim) == "ok"
    assert el.evaluate('{"op":"literal","value":7}', "{}", UNDEFINED) == 7


def test_runtime_type_negative_samples_reject_non_contract_inputs() -> None:
    el = ex.BoundedExpressionElement()
    for bad_ast in [123, None, True, ["x"], {"op": "literal"}, 1.5]:
        try:
            el.evaluate(bad_ast, "{}")  # type: ignore[arg-type]
        except ex.ExpressionError as e:
            assert isinstance(e, TypeError) and str(e) == INVALID
        else:
            raise AssertionError(f"non-string ast_json {bad_ast!r} must fail")

    for bad_input in [b"{}", {}, 0, False]:
        try:
            el.evaluate('{"op":"literal","value":1}', bad_input)  # type: ignore[arg-type]
        except ex.ExpressionError as e:
            assert isinstance(e, TypeError) and str(e) == INPUT
        else:
            raise AssertionError(f"non-string input_json {bad_input!r} must fail")

    assert not isinstance([1, 2], ex.ExpressionScalar)
    assert not isinstance({"a": 1}, ex.ExpressionScalar)
