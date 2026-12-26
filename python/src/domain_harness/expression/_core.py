"""``standard-expression.ts`` 的标量、输入校验、AST 校验与求值核心（Python 原生实现）。"""
from __future__ import annotations

from typing import NamedTuple

from domain_harness.base import utf8_byte_length, valid_number

from ._errors import (
    EXPRESSION_EVALUATION,
    EXPRESSION_INPUT,
    EXPRESSION_INVALID,
    EXPRESSION_LIMIT,
    fail,
)
from ._limits import Limits
from ._types import ExpressionScalar

#: TS ``forbidden``（``standard-expression.ts:61-63``）：仅这三个原型相关键名。
_FORBIDDEN_KEYS = frozenset({"__proto__", "prototype", "constructor"})

_BINARY_OPS = frozenset({"eq", "ne", "lt", "le", "gt", "ge", "add", "sub", "mul", "div"})
_LOGICAL_OPS = frozenset({"and", "or"})


class _Lit(NamedTuple):
    value: ExpressionScalar


class _Get(NamedTuple):
    path: tuple[str, ...]


class _Not(NamedTuple):
    arg: Expr


class _Call(NamedTuple):
    op: str
    args: tuple[Expr, ...]


Expr = _Lit | _Get | _Not | _Call


def is_js_number(value: object) -> bool:
    """JS ``typeof value === 'number'``（排除 ``bool`` 与 ``int`` 子类 ``JsBigInt``）。"""
    return type(value) is float or type(value) is int


def is_record(value: object) -> bool:
    """TS ``record``（``standard-expression.ts:46-48``）：非 null 普通对象且非 Array。"""
    return type(value) is dict


def scalar(value: object, limits: Limits, code: str) -> ExpressionScalar:
    """``scalar``（``standard-expression.ts:52-60``）。

    字符串超过 ``maxStringBytes``（按 UTF-8 字节数，孤立代理项按 U+FFFD 计 3 字节）时恒抛
    ``EXPRESSION_LIMIT``；其余非允许标量抛传入的 ``code``。
    """
    if value is None or type(value) is bool:
        return value
    if is_js_number(value) and valid_number(value):
        return value
    if type(value) is str:
        if utf8_byte_length(value) > limits.max_string_bytes:
            fail(EXPRESSION_LIMIT)
        return value
    fail(code)


def validate_input(input_value: object, limits: Limits) -> None:
    """``validateInput``（``standard-expression.ts:65-78``）：显式 LIFO 栈迭代遍历。

    - 输入 ``dict`` 由本包解析器按键的 JS 迭代序构造，因此 ``.items()`` 顺序与 ``Object.entries``
      完全一致（数组索引键数值升序在前，其余键按首次插入序）。
    - 对象键先 ``scalar(key)``（字节超限抛 ``EXPRESSION_LIMIT``），再查 ``forbidden``
      （``EXPRESSION_INPUT``），随后按正序把子值压栈；数组子值同样按正序压栈。
    - 因此 ``pop()`` 的 LIFO 顺序与 TS 逐例一致（多错误源并存时抛出的错误码也一致）。
    """
    pending: list[object] = [input_value]
    while pending:
        value = pending.pop()
        t = type(value)
        if t is list:
            for child in value:
                pending.append(child)
        elif t is dict:
            for key, child in value.items():
                scalar(key, limits, EXPRESSION_INPUT)
                if key in _FORBIDDEN_KEYS:
                    fail(EXPRESSION_INPUT)
                pending.append(child)
        else:
            scalar(value, limits, EXPRESSION_INPUT)


def _exact(value: dict[str, object], key: str) -> None:
    """``exact``（``standard-expression.ts:82-84``）。"""
    if len(value) != 2 or not dict.__contains__(value, "op") or not dict.__contains__(value, key):
        fail(EXPRESSION_INVALID)


def validate_ast(root: object, limits: Limits) -> Expr:
    """``validateAst``（``standard-expression.ts:85-117``）。

    深度口径：根节点深度为 1（``visit(root, 1)``），``not`` 的 ``arg`` 与各 ``args`` 元素深度为父深度 +1；
    每个被访问节点先 ``nodes += 1``，若 ``nodes > maxAstNodes`` 或 ``depth > maxAstDepth`` 立即抛
    ``EXPRESSION_LIMIT``（先于节点形状检查）。整棵树（含短路分支）都会被访问。
    因 ``maxAstDepth <= 16``，本递归最多 17 层栈帧。
    """
    nodes = 0

    def visit(value: object, depth: int) -> Expr:
        nonlocal nodes
        nodes += 1
        if nodes > limits.max_ast_nodes or depth > limits.max_ast_depth:
            fail(EXPRESSION_LIMIT)
        if not is_record(value):
            fail(EXPRESSION_INVALID)
        if type(value) is not dict:
            fail(EXPRESSION_INVALID)
        value_dict: dict[str, object] = value

        op = dict.__getitem__(value_dict, "op") if dict.__contains__(value_dict, "op") else None
        if type(op) is not str:
            fail(EXPRESSION_INVALID)

        if op == "literal":
            _exact(value_dict, "value")
            lit_val = scalar(dict.__getitem__(value_dict, "value"), limits, EXPRESSION_INVALID)
            return _Lit(lit_val)

        if op == "get":
            _exact(value_dict, "path")
            path_obj = dict.__getitem__(value_dict, "path")
            if type(path_obj) is not list or len(path_obj) == 0:
                fail(EXPRESSION_INVALID)
            if len(path_obj) > limits.max_path_segments:
                fail(EXPRESSION_LIMIT)
            keys: list[str] = []
            for seg in path_obj:
                if type(seg) is not str or seg in _FORBIDDEN_KEYS:
                    fail(EXPRESSION_INVALID)
                scalar(seg, limits, EXPRESSION_INVALID)
                keys.append(seg)
            return _Get(tuple(keys))

        if op == "not":
            _exact(value_dict, "arg")
            return _Not(visit(dict.__getitem__(value_dict, "arg"), depth + 1))

        if op in _LOGICAL_OPS or op in _BINARY_OPS:
            _exact(value_dict, "args")
            args_obj = dict.__getitem__(value_dict, "args")
            if type(args_obj) is not list:
                fail(EXPRESSION_INVALID)
            if op == "and" or op == "or":
                if len(args_obj) < 1 or len(args_obj) > 8:
                    fail(EXPRESSION_INVALID)
            elif len(args_obj) != 2:
                fail(EXPRESSION_INVALID)
            children = [visit(item, depth + 1) for item in args_obj]
            return _Call(op, tuple(children))

        fail(EXPRESSION_INVALID)

    return visit(root, 1)


def _boolean_of(value: ExpressionScalar) -> bool:
    """``boolean``（``standard-expression.ts:118-121``）：严格要求布尔类型。"""
    if type(value) is not bool:
        fail(EXPRESSION_EVALUATION)
    return value


def _js_typeof(value: ExpressionScalar) -> str:
    """求值期标量的 JS ``typeof``（``null`` 对应 ``'object'``）。"""
    if value is None:
        return "object"
    t = type(value)
    if t is bool:
        return "boolean"
    if t is float or t is int:
        return "number"
    if t is str:
        return "string"
    return "other"


def _numeric_result(value: float) -> float:
    """``numericResult``（``standard-expression.ts:139-142``）。"""
    if not valid_number(value):
        fail(EXPRESSION_EVALUATION)
    return value


def _binary(op: str, a: ExpressionScalar, b: ExpressionScalar) -> ExpressionScalar:
    """``binary``（``standard-expression.ts:122-138``）。"""
    if op == "eq" or op == "ne":
        if _js_typeof(a) != _js_typeof(b) or (a is None) != (b is None):
            fail(EXPRESSION_EVALUATION)
        # a、b 已通过相同 typeof/nullness 检查：bool 只与 bool 比，number 只与 number 比，str 只与 str 比。
        equal = True if a is None else (a == b)
        return equal if op == "eq" else not equal

    if not is_js_number(a) or not is_js_number(b):
        fail(EXPRESSION_EVALUATION)

    if op == "lt":
        return a < b  # type: ignore[operator]
    if op == "le":
        return a <= b  # type: ignore[operator]
    if op == "gt":
        return a > b  # type: ignore[operator]
    if op == "ge":
        return a >= b  # type: ignore[operator]
    if op == "add":
        return _numeric_result(a + b)  # type: ignore[operator]
    if op == "sub":
        return _numeric_result(a - b)  # type: ignore[operator]
    if op == "mul":
        return _numeric_result(a * b)  # type: ignore[operator]
    if op == "div":
        if b == 0:
            fail(EXPRESSION_EVALUATION)
        return _numeric_result(a / b)  # type: ignore[operator]
    fail(EXPRESSION_EVALUATION)


def run_ast(ast: Expr, input_doc: object, limits: Limits) -> ExpressionScalar:
    """``evaluate`` 内的 ``run`` 闭包（``standard-expression.ts:153-174``）。

    运算计费口径：``operations`` 初始为 0；每次 ``charge`` 先判 ``operations >= maxOperations``
    （满足即抛 ``EXPRESSION_LIMIT``），再 ``operations += 1``。
    每个实际执行到的 AST 节点进入 ``run`` 计 1 次；``get`` 的每个路径段在读取前再各计 1 次。
    ``and``/``or`` 短路时不访问也不计费未执行的分支；二元运算先算左参数再算右参数，无短路。
    求值递归深度受已通过 ``validate_ast`` 校验的 AST 深度限制（``<= maxAstDepth <= 16``）。
    """
    operations = 0

    def charge() -> None:
        nonlocal operations
        if operations >= limits.max_operations:
            fail(EXPRESSION_LIMIT)
        operations += 1

    def run(expr: Expr) -> ExpressionScalar:
        charge()
        if isinstance(expr, _Lit):
            return expr.value
        if isinstance(expr, _Get):
            value: object = input_doc
            for key in expr.path:
                charge()
                if not is_record(value) or not dict.__contains__(value, key):
                    fail(EXPRESSION_INPUT)
                value = dict.__getitem__(value, key)
            return scalar(value, limits, EXPRESSION_INPUT)
        if isinstance(expr, _Not):
            return not _boolean_of(run(expr.arg))
        # _Call
        op = expr.op
        if op == "and":
            for arg in expr.args:
                if not _boolean_of(run(arg)):
                    return False
            return True
        if op == "or":
            for arg in expr.args:
                if _boolean_of(run(arg)):
                    return True
            return False
        args = expr.args
        left = run(args[0])
        right = run(args[1])
        return _binary(op, left, right)

    return run(ast)
