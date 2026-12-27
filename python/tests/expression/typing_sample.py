"""B04 公开表面的类型样例（``typing.assert_type`` 静态与运行期双重可执行）。

不使用 ``from __future__ import annotations``，所有类型表达式在运行时即为真实对象。
避免局部变量字面量窄化带来的静态类型偏差，``assert_type`` 直接作用于调用表达式。
"""
from typing import assert_type

from domain_harness.base import UNDEFINED, Undefined
from domain_harness.expression import (
    BoundedExpressionElement,
    ExpressionError,
    ExpressionLimits,
    ExpressionScalar,
)


def _identity_scalar(value: ExpressionScalar) -> ExpressionScalar:
    return value


def _identity_limits(value: ExpressionLimits) -> ExpressionLimits:
    return value


def _as_type_error(exc: ExpressionError) -> TypeError:
    return exc


def check_evaluate_types(el: BoundedExpressionElement) -> int:
    a1 = assert_type(el.evaluate('{"op":"literal","value":1}', "{}"), ExpressionScalar)
    a2 = assert_type(el.evaluate('{"op":"literal","value":"s"}', "{}", {}), ExpressionScalar)
    a3 = assert_type(el.evaluate(ast_json='{"op":"literal","value":true}', input_json="{}"), ExpressionScalar)
    a4 = assert_type(el.evaluate('{"op":"literal","value":null}', "{}", {"maxOperations": 10}), ExpressionScalar)
    a5 = assert_type(el.evaluate('{"op":"literal","value":1.5}', "{}", {"maxAstDepth": 3}), ExpressionScalar)
    a6 = assert_type(el.evaluate('{"op":"literal","value":2}', "{}", UNDEFINED), ExpressionScalar)
    u1 = assert_type(UNDEFINED, Undefined)
    assert u1 is UNDEFINED
    return len([a1, a2, a3, a4, a5, a6]) + 1


def check_limits_types(limits: ExpressionLimits) -> int:
    k1 = assert_type(limits["maxAstNodes"], int)
    k2 = assert_type(limits["maxAstDepth"], int)
    k3 = assert_type(limits["maxInputBytes"], int)
    k4 = assert_type(limits["maxOperations"], int)
    k5 = assert_type(limits["maxPathSegments"], int)
    k6 = assert_type(limits["maxStringBytes"], int)
    assert all(isinstance(v, int) and not isinstance(v, bool) for v in (k1, k2, k3, k4, k5, k6))
    return 6


def check_surface_types() -> int:
    el = assert_type(BoundedExpressionElement(), BoundedExpressionElement)
    n = check_evaluate_types(el)

    lim: ExpressionLimits = {
        "maxAstNodes": 16,
        "maxAstDepth": 8,
        "maxInputBytes": 1024,
        "maxOperations": 64,
        "maxPathSegments": 4,
        "maxStringBytes": 128,
    }
    lim2 = assert_type(_identity_limits(lim), ExpressionLimits)
    assert lim2 is lim
    n += check_limits_types(lim)
    n += 2

    v1 = assert_type(_identity_scalar("文"), ExpressionScalar)
    v2 = assert_type(_identity_scalar(1.25), ExpressionScalar)
    v3 = assert_type(_identity_scalar(False), ExpressionScalar)
    v4 = assert_type(_identity_scalar(None), ExpressionScalar)
    assert v1 == "文" and v2 == 1.25 and v3 is False and v4 is None
    n += 4

    # 基础标量构造器表达式的精确类型断言（对应 ExpressionScalar 的各组成类型）。
    assert_type(str("文"), str)
    assert_type(int(7), int)
    assert_type(float(1.5), float)
    assert_type(bool(True), bool)
    n += 4

    err = assert_type(ExpressionError("EXPRESSION_INVALID"), ExpressionError)
    assert isinstance(err, TypeError)
    err_t = assert_type(_as_type_error(err), TypeError)
    assert str(err_t) == "EXPRESSION_INVALID"
    n += 2
    return n
