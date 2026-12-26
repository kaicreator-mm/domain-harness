"""依据 TS 源码与 ``standard-expression.test.ts`` 直接手工推导的语义与边界测试。

本模块所有预期值都直接写自源码阅读（非 Python 输出反推），与 ``reference/`` 参数化参照相互独立。
"""
from __future__ import annotations

import json

import pytest
from dh_oracle import specials

from domain_harness.base import UNDEFINED
from domain_harness.expression import (
    BoundedExpressionElement,
    ExpressionError,
    ExpressionLimits,
    ExpressionScalar,
)
from .helpers import EVAL, INPUT, INVALID, LIMIT, close_if_coroutine

LIT = '{"op":"literal","value":1}'


def lit(v):
    return {"op": "literal", "value": v}


def get(*path):
    return {"op": "get", "path": list(path)}


def op(name, *args):
    return {"op": name, "args": list(args)}


def run(el: BoundedExpressionElement, ast, input_value={}, limits=None):
    a = ast if isinstance(ast, str) else json.dumps(ast, ensure_ascii=True)
    i = input_value if isinstance(input_value, str) else json.dumps(input_value, ensure_ascii=True)
    if limits is None:
        return el.evaluate(a, i)
    return el.evaluate(a, i, limits)


def assert_code(code: str, fn, *args, **kwargs) -> ExpressionError:
    """断言抛出原生 ``TypeError`` 子类 ``ExpressionError``，消息恰为 ``code``，无 ``code`` 自有字段。"""
    with pytest.raises(TypeError) as info:
        fn(*args, **kwargs)
    exc = info.value
    assert isinstance(exc, ExpressionError)
    assert exc.name == "TypeError"
    assert str(exc) == code
    assert exc.args == (code,)
    assert vars(exc) == {}, f"unexpected own fields on error: {vars(exc)!r}"
    assert getattr(exc, "code", None) is None, "TS new TypeError(code) 没有 .code 属性"
    return exc


# ---------------------------------------------------------------------------
# standard-expression.test.ts 逐例对应（T04）
# ---------------------------------------------------------------------------


def test_t04_two_domains_reuse_one_evaluator_and_do_not_alter_input() -> None:
    el = BoundedExpressionElement()
    repair = {"approved": True, "quote": {"price": 50, "ceiling": 80}}
    snapshot = json.dumps(repair, sort_keys=True)
    assert run(el, op("and", get("approved"), op("le", get("quote", "price"), get("quote", "ceiling"))), repair) is True
    assert json.dumps(repair, sort_keys=True) == snapshot

    inventory = {"stock": 12, "reserved": 3}
    assert run(el, op("sub", get("stock"), get("reserved")), inventory) == 9
    assert run(el, op("gt", get("stock"), lit(20)), inventory) is False


def test_t04_every_allowed_operator_with_strict_scalar_results() -> None:
    el = BoundedExpressionElement()
    cases = [
        ("eq", None, None, True), ("eq", "a", "a", True), ("ne", "a", "b", True),
        ("lt", 1, 2, True), ("le", 2, 2, True), ("gt", 2, 1, True), ("ge", 2, 2, True),
        ("add", 2, 3, 5), ("sub", 2, 3, -1), ("mul", 2, 3, 6), ("div", 3, 2, 1.5),
        ("and", True, False, False), ("or", False, True, True),
    ]
    for name, a, b, expected in cases:
        res = run(el, op(name, lit(a), lit(b)))
        if isinstance(expected, bool):
            assert res is expected and type(res) is bool, (name, a, b, res)
        else:
            # JS number 在 Python 中以 float 表示（与 A02 base.parse_json 一致）。
            assert type(res) is float and res == expected, (name, a, b, res)
    assert run(el, {"op": "not", "arg": lit(False)}) is True
    assert run(el, lit("文")) == "文"
    assert run(el, lit(None)) is None


def test_t04_short_circuit_skips_runtime_lookup_but_validates_whole_ast() -> None:
    el = BoundedExpressionElement()
    assert run(el, op("and", lit(False), get("missing")), {}, {"maxOperations": 2}) is False
    assert run(el, op("or", lit(True), op("div", lit(1), lit(0))), {}, {"maxOperations": 2}) is True
    assert_code(INVALID, run, el, op("and", lit(False), op("call")))
    assert_code(INVALID, run, el, op("or", lit(True), get("constructor")))
    assert_code(INPUT, run, el, op("and", lit(True), get("missing")))


def test_t04_operation_and_path_limits_checked_at_exact_boundary() -> None:
    el = BoundedExpressionElement()
    assert run(el, get("a", "b"), {"a": {"b": 1}}, {"maxOperations": 3, "maxPathSegments": 2}) == 1
    assert_code(LIMIT, run, el, get("a", "b"), {"a": {"b": 1}}, {"maxOperations": 2})
    assert_code(LIMIT, run, el, get("a", "b"), {}, {"maxPathSegments": 1})
    assert_code(LIMIT, run, el, lit(1), {}, {"maxOperations": 0})
    assert_code(LIMIT, run, el, get(*["a"] * 9))

    # 与 TS 测试相同：8 个分支组各 8 个 8 段路径叶子；组合 73 节点与大量路径查找超硬操作上限。
    path = ["a"] * 8
    leaf = get(*path)
    tree = op("and", *[op("and", *([leaf] * 8)) for _ in range(8)])
    data: object = True
    for key in reversed(path):
        data = {key: data}
    assert_code(LIMIT, run, el, tree, data)


def test_t04_ast_nodes_depth_arity_and_unknown_properties_fail_closed() -> None:
    el = BoundedExpressionElement()
    assert run(el, lit(1), {}, {"maxAstNodes": 1, "maxAstDepth": 1}) == 1
    assert_code(LIMIT, run, el, lit(1), {}, {"maxAstNodes": 0})

    tree: object = lit(True)
    for _ in range(16):
        tree = {"op": "not", "arg": tree}
    assert_code(LIMIT, run, el, tree)

    group = op("and", *([lit(True)] * 8))
    branch = op("and", *[group for _ in range(8)])
    big = op("and", branch, branch)  # 1 + 2*(1 + 8*(1 + 8*1)) = 147 节点 > 128
    assert_code(LIMIT, run, el, big)

    for ast in [
        op("add", lit(1)), op("and"), op("or", *([lit(True)] * 9)),
        {"op": "literal", "value": 1, "extra": 2}, get(), {"op": "get", "path": [1]},
        lit({}), None,
    ]:
        assert_code(INVALID, run, el, ast)


def test_t04_raw_byte_limits_precede_parsing_and_decoded_strings_are_bounded() -> None:
    el = BoundedExpressionElement()
    assert_code(LIMIT, el.evaluate, "!" * 32769, "{}")
    assert_code(LIMIT, el.evaluate, LIT, "!" * 32769)
    assert_code(LIMIT, el.evaluate, LIT, '"文"', {"maxInputBytes": 4})
    assert el.evaluate(LIT, '"文"', {"maxInputBytes": 5}) == 1
    assert_code(LIMIT, run, el, lit("文"), {}, {"maxStringBytes": 2})
    assert_code(LIMIT, run, el, lit(1), {"x": "a" * 4097})
    assert_code(LIMIT, run, el, lit(1), {}, {"maxInputBytes": 32769})
    assert_code(LIMIT, run, el, lit(1), {}, {"maxOperations": 257})
    assert_code(INVALID, el.evaluate, "not JSON private payload", "{}")
    assert_code(INPUT, el.evaluate, LIT, "bad private payload")


def test_t04_arbitrary_objects_getter_proxy_cyclic_and_function_rejected_without_traps() -> None:
    el = BoundedExpressionElement()
    traps: list[str] = []

    class PoisonGetter:
        @property
        def op(self):
            traps.append("op")
            raise RuntimeError("getter")

    class PoisonProxy:
        def __getattribute__(self, name):
            if name.startswith("__") and name.endswith("__"):
                return object.__getattribute__(self, name)
            traps.append(name)
            raise RuntimeError("get")

        def __dir__(self):
            traps.append("dir")
            raise RuntimeError("keys")

    poison = PoisonGetter()
    proxy = PoisonProxy()
    cyclic: dict = {}
    cyclic["self"] = cyclic
    coro = specials.build("promise")
    try:
        for value in [poison, proxy, cyclic, lambda: True, coro]:
            assert_code(INVALID, el.evaluate, value, "{}")
            assert_code(INPUT, el.evaluate, LIT, value)
        assert_code(INPUT, el.evaluate, LIT, "{}", proxy)

        class GetterLimits:
            @property
            def maxOperations(self):
                traps.append("maxOperations")
                raise RuntimeError("getter")

        assert_code(INPUT, run, el, lit(True), {}, GetterLimits())
        # 普通 dict 的循环引用在 limitsOf 下不遍历值、不看非限额键（与 TS cyclic-object options 一致）。
        assert el.evaluate('{"op":"literal","value":true}', "{}", cyclic) is True
    finally:
        close_if_coroutine(coro)
    assert traps == [], f"poison traps must never run, got {traps!r}"


def test_t04_finite_numbers_strict_types_and_safe_own_scalar_paths() -> None:
    el = BoundedExpressionElement()
    for ast in [
        op("eq", lit(1), lit("1")), op("eq", lit(None), lit(False)),
        op("add", lit("1"), lit(1)), op("div", lit(1), lit(0)),
        op("add", lit(9007199254740991), lit(1)), {"op": "not", "arg": lit(1)},
        op("mul", lit(-1), lit(0)),
    ]:
        assert_code(EVAL, run, el, ast)
    assert_code(INVALID, el.evaluate, '{"op":"literal","value":1e999}', "{}")
    assert_code(INVALID, el.evaluate, '{"op":"literal","value":-0}', "{}")
    assert_code(INPUT, el.evaluate, LIT, '{"x":9007199254740992}')
    for key in ["__proto__", "prototype", "constructor"]:
        assert_code(INVALID, run, el, get(key))
    assert_code(INPUT, run, el, get("toString"))
    assert_code(INPUT, run, el, get("x"), {"x": {}})
    assert_code(INPUT, run, el, get("x", "0"), {"x": [1]})
    assert_code(INPUT, el.evaluate, LIT, '{"__proto__":{}}')


# ---------------------------------------------------------------------------
# 任务卡点名维度：优先级（树嵌套/求值顺序）、空值、除零、类型错配、深度边界、非法调用
# ---------------------------------------------------------------------------


def test_precedence_grouping_and_left_to_right_evaluation_order() -> None:
    el = BoundedExpressionElement()
    # 本语言为显式树 AST（无中缀记号），嵌套结构表达优先级与结合顺序。
    assert run(el, op("add", op("mul", lit(2), lit(3)), lit(4))) == 10
    assert run(el, op("mul", op("add", lit(2), lit(3)), lit(4))) == 20
    assert run(el, op("div", op("sub", lit(10), lit(4)), lit(2))) == 3
    assert run(el, op("sub", lit(10), op("div", lit(4), lit(2)))) == 8
    # 二元操作数严格从左到右求值（L171）。
    assert_code(INPUT, run, el, op("add", get("missingL"), op("div", lit(1), lit(0))))
    assert_code(EVAL, run, el, op("add", op("div", lit(1), lit(0)), get("missingL")))


def test_null_values_and_absent_options_semantics() -> None:
    el = BoundedExpressionElement()
    assert run(el, lit(None), "{}") is None
    assert run(el, get("x"), '{"x":null}') is None
    assert run(el, op("eq", lit(None), lit(None))) is True
    assert run(el, op("ne", lit(None), lit(None))) is False
    assert_code(EVAL, run, el, {"op": "not", "arg": lit(None)})
    assert_code(EVAL, run, el, op("add", lit(None), lit(1)))
    assert_code(INPUT, run, el, get("x", "y"), '{"x":null}')
    assert run(el, lit(1), "null") == 1  # 输入根可为 null 标量（validateInput 允许标量根）
    # options 为 UNDEFINED 或省略走默认硬限额；显式 None（JS null）被拒绝。
    assert el.evaluate(LIT, "{}") == 1
    assert el.evaluate(LIT, "{}", UNDEFINED) == 1
    assert_code(INPUT, el.evaluate, LIT, "{}", None)


def test_division_by_zero_and_numeric_overflow_underflow_classification() -> None:
    el = BoundedExpressionElement()
    assert_code(EVAL, run, el, op("div", lit(1), lit(0)))
    assert_code(EVAL, run, el, op("div", lit(-5), lit(0.0)))
    # input 中数值 0 是合法标量（validateInput 接受 0），get 成功取到 0 后除零失败属于 EVAL。
    assert_code(EVAL, run, el, op("div", lit(1), get("z")), '{"z":0}')
    # 而 get 找不到键 z 时抛 INPUT（在二元运算之前失败）。
    assert_code(INPUT, run, el, op("div", lit(1), get("z")), '{}')
    # -0 字面量或输入值在标量检查即被拒（AST -> INVALID，输入 -> INPUT），到不了除法。
    assert_code(INVALID, el.evaluate, '{"op":"div","args":[{"op":"literal","value":1},{"op":"literal","value":-0}]}', "{}")
    assert_code(INPUT, run, el, op("div", lit(1), get("z")), '{"z":-0}')
    # 非零除数下溢/上溢结果仍由 numericResult 复核：+0 合法、-0/Infinity 拒绝。
    assert run(el, '{"op":"div","args":[{"op":"literal","value":1e-320},{"op":"literal","value":10000000000}]}') == 0.0
    assert_code(EVAL, run, el, '{"op":"div","args":[{"op":"literal","value":-1e-320},{"op":"literal","value":10000000000}]}')
    assert_code(EVAL, run, el, op("div", lit(1), lit(5e-324)))


def test_type_mismatch_matrix_for_eq_ne_and_operands() -> None:
    el = BoundedExpressionElement()
    scalars = [None, True, False, 0, 1, "1", "", "a"]
    # 计算同源 JS typeof 类别（独立从源码 L124 规则推导）：None -> object, bool -> boolean, num -> number, str -> string
    def js_cat(v):
        if v is None:
            return "null-like-object"
        if isinstance(v, bool):
            return "bool"
        if isinstance(v, (int, float)):
            return "num"
        return "str"

    for a in scalars:
        for b in scalars:
            for opname in ("eq", "ne"):
                ast = op(opname, lit(a), lit(b))
                if js_cat(a) != js_cat(b):
                    assert_code(EVAL, run, el, ast)
                else:
                    res = run(el, ast)
                    expected = (a == b) if opname == "eq" else (a != b)
                    assert res is expected
    # and/or/not 的参数一律要求布尔，不接受 0/1/'' 等非布尔真值等价物。
    for non_bool in [0, 1, "", "x", None, 0.5]:
        assert_code(EVAL, run, el, op("and", lit(non_bool), lit(True)))
        assert_code(EVAL, run, el, op("or", lit(non_bool), lit(False)))
        assert_code(EVAL, run, el, {"op": "not", "arg": lit(non_bool)})


def test_depth_boundaries_exact_and_limit_precedence() -> None:
    el = BoundedExpressionElement()
    # 根深度从 1 起算（L116 visit(root, 1)）。
    assert run(el, lit(1), {}, {"maxAstDepth": 1}) == 1
    assert_code(LIMIT, run, el, lit(1), {}, {"maxAstDepth": 0})
    assert_code(LIMIT, run, el, lit(1), {}, {"maxAstDepth": 17})  # 超硬上限 maxAstDepth=16 -> limitsOf LIMIT

    # n 个 not 包裹 lit(True)：最深叶深度 n+1；布尔值取决于 n 奇偶（n 次取反）。
    for n in range(0, 16):
        tree = lit(True)
        for _ in range(n):
            tree = {"op": "not", "arg": tree}
        expected = True if n % 2 == 0 else False
        assert run(el, tree, {}, {"maxAstDepth": 16}) is expected
    tree16 = lit(True)
    for _ in range(16):
        tree16 = {"op": "not", "arg": tree16}
    assert_code(LIMIT, run, el, tree16, {}, {"maxAstDepth": 16})
    # 调大自定义 maxAstDepth 无效（硬上限 16），仍抛 LIMIT。
    assert_code(LIMIT, run, el, tree16, {}, {"maxAstDepth": 16, "maxAstNodes": 128})

    # 深度与节点数同时超限时报 LIMIT（同码）；深度超限且根非对象时也先报 LIMIT 而非 INVALID。
    assert_code(LIMIT, run, el, "123", {}, {"maxAstDepth": 0})
    # 输入嵌套深度不受 maxAstDepth 限制（只受 maxInputBytes 等约束），且输入校验为迭代不耗栈。
    deep_input = "[" * 10000 + "1" + "]" * 10000
    assert run(el, lit(7), deep_input, {"maxAstDepth": 1}) == 7


def test_input_nesting_near_32768_byte_limit_and_recursion_limit_untouched() -> None:
    import sys

    el = BoundedExpressionElement()
    before_limit = sys.getrecursionlimit()
    exact_16384 = "[" * 16384 + "]" * 16384
    assert len(exact_16384) == 32768
    assert run(el, lit(1), exact_16384) == 1

    deep_obj = '{"a":' * 4000 + "1" + "}" * 4000  # 28001 字节，4000 层对象嵌套
    assert len(deep_obj.encode("utf-8")) <= 32768
    assert run(el, lit(2), deep_obj) == 2
    assert sys.getrecursionlimit() == before_limit

    over_32768 = "[" * 16385 + "]" * 16385
    assert_code(LIMIT, run, el, lit(1), over_32768)


def test_illegal_invocations_and_code_like_strings_never_execute() -> None:
    el = BoundedExpressionElement()
    for opname in ["call", "apply", "eval", "Function", "__import__", "exec", "import", "invoke", "lambda", "run"]:
        assert_code(INVALID, run, el, op(opname, lit(1)))
        assert_code(INVALID, run, el, {"op": opname, "arg": lit(1)})

    for code_like in [
        '__import__("os").system("echo pwned")',
        'process.exit(1); (function(){})()',
        'require("child_process").execSync("id")',
        '1; throw new Error("x")',
        '__proto__.polluted = true',
    ]:
        assert_code(INVALID, el.evaluate, code_like, "{}")
        # 作为字符串字面量它只是普通数据，可原样返回而不执行。
        assert run(el, lit(code_like)) == code_like


def test_operation_step_accounting_exact_literals() -> None:
    """手算每个 AST 的计费步数 N：N 次内返回正确值，N-1 次抛 EXPRESSION_LIMIT。"""
    el = BoundedExpressionElement()
    # (case, ast, input, expected_return, exact_steps_N)
    cases = [
        ("lit", lit(1), {}, 1, 1),
        ("not-lit", {"op": "not", "arg": lit(True)}, {}, False, 2),
        ("get-1seg", get("a"), {"a": 7}, 7, 2),
        ("get-3seg", get("a", "b", "c"), {"a": {"b": {"c": 4}}}, 4, 4),
        ("add-lit-lit", op("add", lit(2), lit(3)), {}, 5, 3),
        ("and-3-bools-all-true", op("and", lit(True), lit(True), lit(True)), {}, True, 4),
        ("or-3-bools-last-true", op("or", lit(False), lit(False), lit(True)), {}, True, 4),
        # add 节点 1 + get(a) 2 + get(b,c) 3 = 6；返回 2+3=5。
        ("add-get-get", op("add", get("a"), get("b", "c")), {"a": 2, "b": {"c": 3}}, 5, 6),
        # div 节点 1 + lit 1 + get('k') 2 = 4；返回 3/2 = 1.5。
        ("div-lit-get", op("div", lit(3), get("k")), {"k": 2}, 1.5, 4),
    ]
    for name, ast, inp, expected, steps in cases:
        assert run(el, ast, inp, {"maxOperations": steps}) == expected, f"{name} at N={steps} must succeed"
        assert run(el, ast, inp, {"maxOperations": steps + 1}) == expected, f"{name} at N+1 must succeed"
        assert_code(LIMIT, run, el, ast, inp, {"maxOperations": steps - 1})

    # 短路时后续分支不计费：and(false, ...) 只需 2 步，or(true, ...) 只需 2 步。
    assert run(el, op("and", lit(False), op("add", lit(1), lit(2))), {}, {"maxOperations": 2}) is False
    assert_code(LIMIT, run, el, op("and", lit(False), lit(True)), {}, {"maxOperations": 1})
    assert run(el, op("or", lit(True), get("missing")), {}, {"maxOperations": 2}) is True
    # maxOperations 只约束求值步数，不约束输入键数量（validateInput 不计 operations）。
    big_input = {f"k{i}": i for i in range(100)}
    assert run(el, lit(9), big_input, {"maxOperations": 1}) == 9


def test_get_traverses_only_own_json_document_properties() -> None:
    el = BoundedExpressionElement()
    # 非禁用原型名键：输入 JSON 有同名自有键则按数据返回；无自有键则 INPUT，绝不触达宿主属性。
    for key in ["toString", "valueOf", "hasOwnProperty", "__defineGetter__", "__class__", "__globals__"]:
        assert_code(INPUT, run, el, get(key), "{}")
        assert run(el, get(key), json.dumps({key: "json-own"})) == "json-own"

    # 三个禁用键在 AST path 永远 INVALID（即使输入含同名键）。
    for key in ["__proto__", "prototype", "constructor"]:
        assert_code(INVALID, run, el, get(key), json.dumps({key: "v"}))
        assert_code(INPUT, el.evaluate, LIT, json.dumps({key: "v"}))

    # 数组不可作为 get 中间节点，也不可读 length；普通对象数字字符串键可以。
    assert run(el, get("o", "0"), '{"o":{"0":"zero"}}') == "zero"
    assert_code(INPUT, run, el, get("arr", "0"), '{"arr":[10]}')
    assert_code(INPUT, run, el, get("arr", "length"), '{"arr":[10]}')
    assert run(el, get("length"), '{"length":42}') == 42


def test_options_not_mutated_and_invalid_options_values_classification() -> None:
    el = BoundedExpressionElement()
    opts = {"maxOperations": 5, "maxStringBytes": 20}
    before = dict(opts)
    assert run(el, lit(1), {}, opts) == 1
    assert opts == before
    opts_bad = {"maxOperations": 0, "maxStringBytes": -5}  # maxStringBytes 在读取顺序最后，先报 maxOperations 同码
    assert_code(LIMIT, run, el, lit(1), {}, opts_bad)
    assert opts_bad == {"maxOperations": 0, "maxStringBytes": -5}

    # 值类型/范围错误抛 LIMIT；访问器/非普通对象抛 INPUT。
    for bad_val in [True, False, None, "1", 1.5, -1, float("nan"), float("inf")]:
        assert_code(LIMIT, run, el, lit(1), {}, {"maxOperations": bad_val})
    for arr_opts in ([], [1]):
        assert_code(INPUT, run, el, lit(1), {}, arr_opts)
    # Python dict 中 '__proto__' 只是普通字符串键，对应 JSON.parse 的自有数据键（非限额键 -> 忽略）。
    assert run(el, lit(1), {}, {"__proto__": None}) == 1
    # 限额读取顺序遵循 L36-38：maxAstNodes 在最前，maxStringBytes 在最后。
    assert_code(LIMIT, run, el, lit(1), {}, {"maxStringBytes": -1, "maxAstNodes": 0})
    assert run(el, lit("ab"), {}, {"maxStringBytes": 2, "maxInputBytes": 10}) == "ab"


def test_error_type_and_tv_fields_match_ts_typeerror_shape() -> None:
    from dh_oracle import encode

    el = BoundedExpressionElement()
    for fn, code in [
        (lambda: el.evaluate("bad", "{}"), INVALID),
        (lambda: el.evaluate(LIT, "{}", {"maxOperations": 0}), LIMIT),
        (lambda: el.evaluate(LIT, "bad"), INPUT),
        (lambda: el.evaluate('{"op":"div","args":[{"op":"literal","value":1},{"op":"literal","value":0}]}', "{}"), EVAL),
    ]:
        exc = assert_code(code, fn)
        assert encode(exc) == {"t": "err", "v": {"name": "TypeError", "message": code, "fields": []}}
        assert type(exc).__base__ is TypeError


def test_evaluate_emits_no_warnings_and_ignores_input_mutation_between_calls(recwarn) -> None:
    el = BoundedExpressionElement()
    recwarn.clear()
    assert run(el, op("add", lit(0.1), lit(0.2))) == 0.1 + 0.2
    for i in range(20):
        assert run(el, lit(i)) == i
        assert_code(INPUT, run, el, get("missing"), {})
        assert_code(EVAL, run, el, op("div", lit(1), lit(0)))
        coro = specials.build("promise")
        try:
            assert_code(INPUT, el.evaluate, LIT, coro)
        finally:
            close_if_coroutine(coro)
    assert len(recwarn) == 0, f"unexpected warnings emitted: {list(recwarn)!r}"
    from types import UnionType

    assert isinstance(ExpressionScalar, UnionType)  # PEP 604 联合类型对象（运行期类型别名证明之一）
