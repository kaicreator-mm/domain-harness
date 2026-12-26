"""B03 测试辅助：把 ``ts/scenarios.mjs`` 的声明式 ``$special`` / ``$cb`` 描述符在 Python 侧等价构造。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``effect-counter``），不执行输入代码，
也不从候选输出反推预期。导入本模块不会导入 ``domain_harness.query``（候选在测试函数内按需导入）。
"""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Callable, Iterator

import pytest
from dh_oracle.doubles import Context
from dh_oracle.tagged import HOLE, UNDEFINED as ORACLE_UNDEFINED, JsBigInt
from domain_harness.base import Undefined
from domain_harness.base._sentinel import is_hole, is_undefined


@contextmanager
def expect_query_error(suffix: str) -> Iterator[Any]:
    """断言抛出 ``QueryError``，且精确对应 TS ``new TypeError('DH_STD_QUERY_<suffix>')`` 的全部可观察属性。"""
    import domain_harness.query as qmod

    with pytest.raises(qmod.QueryError) as excinfo:
        yield excinfo
    exc = excinfo.value
    assert isinstance(exc, TypeError)
    assert exc.name == "TypeError"
    assert str(exc) == "DH_STD_QUERY_" + suffix
    assert exc.message == "DH_STD_QUERY_" + suffix
    assert vars(exc) == {}


def _to_oracle_wireable(value: Any) -> Any:
    """仅用于 oracle 观察编码：把 ``base.UNDEFINED`` 映射为 ``dh_oracle.tagged.UNDEFINED`` 单例（值语义相同）。"""
    if isinstance(value, Undefined) or is_undefined(value):
        return ORACLE_UNDEFINED
    if isinstance(value, list):
        return [_to_oracle_wireable(item) for item in value]
    if isinstance(value, dict):
        return {k: _to_oracle_wireable(v) for k, v in value.items()}
    return value


class _JsDomainError(Exception):
    """与 JS ``new Error(message)`` 在 TV ``err`` 编码上等价：``name='Error'``、``message``、``fields=[]``。"""

    name = "Error"

    def __init__(self, message: str) -> None:
        super().__init__(message)


def _is_js_number(value: Any) -> bool:
    """JS ``typeof x === 'number'``（排除 bool 与 bigint/JsBigInt）。"""
    return isinstance(value, float) or type(value) is int


def _js_strict_eq(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a is b
    if isinstance(a, JsBigInt) or isinstance(b, JsBigInt):
        return isinstance(a, JsBigInt) and isinstance(b, JsBigInt) and int(a) == int(b)
    if _is_js_number(a) and _is_js_number(b):
        return a == b
    if is_undefined(a) or is_undefined(b):
        return is_undefined(a) and is_undefined(b)
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return a is b


def _get_field(obj: Any, key: str) -> Any:
    if isinstance(obj, dict):
        return obj[key] if key in obj else ORACLE_UNDEFINED
    return getattr(obj, key, ORACLE_UNDEFINED)


class _GetterObj:
    """对应 TS ``getter-object``：属性读取触发 ``fx.effect('get:' + key)``，缺失键返回 undefined 且不计数。"""

    def __init__(self, props: dict[str, Any], ctx: Context, refs: dict[str, Any]) -> None:
        self._props = props
        self._ctx = ctx
        self._refs = refs

    def __getattr__(self, key: str) -> Any:
        if key.startswith("_"):
            raise AttributeError(key)
        props = object.__getattribute__(self, "_props")
        if key not in props:
            raise AttributeError(key)
        ctx = object.__getattribute__(self, "_ctx")
        refs = object.__getattribute__(self, "_refs")
        ctx.doubles["fx"].effect("get:" + key)
        return materialize(props[key], ctx, refs)


class _ChangingCandidate:
    """对应 TS ``changing-getter-candidate``：``id``/``vector`` 第 1 次返回指定值、后续读返回 later 值并计数。"""

    def __init__(self, marker: dict[str, Any], ctx: Context, refs: dict[str, Any]) -> None:
        self._marker = marker
        self._ctx = ctx
        self._refs = refs
        self._id_reads = 0
        self._vector_reads = 0
        self.item = marker["item"]

    @property
    def id(self) -> Any:
        self._id_reads += 1
        self._ctx.doubles["fx"].effect("id-read")
        key = "id" if self._id_reads == 1 else "laterId"
        return materialize(self._marker[key], self._ctx, self._refs)

    @property
    def vector(self) -> Any:
        self._vector_reads += 1
        self._ctx.doubles["fx"].effect("vector-read")
        key = "vector" if self._vector_reads == 1 else "laterVector"
        return materialize(self._marker[key], self._ctx, self._refs)


class _Thenable:
    """普通带 ``then`` getter 的对象（非 Promise/Awaitable）；读取 ``then`` 会记 ``then-read`` 副作用并抛错。"""

    def __init__(self, ctx: Context) -> None:
        self._ctx = ctx

    @property
    def then(self) -> Any:
        self._ctx.doubles["fx"].effect("then-read")
        raise _JsDomainError("must not read then")


def _build_special(marker: dict[str, Any], ctx: Context, refs: dict[str, Any]) -> Any:
    name = marker["$special"]
    if name == "async-fn":
        async def _afn(*_args: Any) -> bool:
            return True

        return _afn
    if name == "gen-fn":
        def _gen(*_args: Any) -> Any:
            yield True

        return _gen
    if name == "getter-object":
        return _GetterObj(marker["props"], ctx, refs)
    if name == "changing-getter-candidate":
        return _ChangingCandidate(marker, ctx, refs)
    raise AssertionError(f"UNKNOWN_SPECIAL {name}")


async def _coro_reject(message: str) -> Any:
    raise _JsDomainError(message)


async def _coro_resolve(value: Any) -> Any:
    return value


def _build_callback(spec: dict[str, Any], ctx: Context, refs: dict[str, Any]) -> Callable[..., Any]:
    effect_name = spec["effect"]

    def hit() -> None:
        ctx.doubles["fx"].effect(effect_name)

    kind = spec["$cb"]
    if kind == "const":
        def cb_const(_item: Any) -> Any:
            hit()
            return materialize(spec.get("result", ORACLE_UNDEFINED), ctx, refs)

        return cb_const
    if kind == "identity":
        def cb_identity(item: Any) -> Any:
            hit()
            return item

        return cb_identity
    if kind == "item-gt":
        def cb_item_gt(item: Any) -> bool:
            hit()
            return _is_js_number(item) and item > spec["value"]

        return cb_item_gt
    if kind == "item-lt":
        def cb_item_lt(item: Any) -> bool:
            hit()
            return _is_js_number(item) and item < spec["value"]

        return cb_item_lt
    if kind == "item-eq":
        def cb_item_eq(item: Any) -> bool:
            hit()
            return _js_strict_eq(item, spec["value"])

        return cb_item_eq
    if kind == "field-eq":
        def cb_field_eq(item: Any) -> bool:
            hit()
            return _js_strict_eq(_get_field(item, spec["field"]), spec["value"])

        return cb_field_eq
    if kind == "field-gt":
        def cb_field_gt(item: Any) -> bool:
            hit()
            v = _get_field(item, spec["field"])
            return _is_js_number(v) and v > spec["value"]

        return cb_field_gt
    if kind == "field-gte":
        def cb_field_gte(item: Any) -> bool:
            hit()
            v = _get_field(item, spec["field"])
            return _is_js_number(v) and v >= spec["value"]

        return cb_field_gte
    if kind == "throw-error":
        def cb_throw(_item: Any) -> Any:
            hit()
            raise _JsDomainError(spec["message"])

        return cb_throw
    if kind == "promise-reject":
        def cb_reject(_item: Any) -> Any:
            hit()
            return _coro_reject(spec["message"])

        return cb_reject
    if kind == "promise-resolve":
        def cb_resolve(_item: Any) -> Any:
            hit()
            return _coro_resolve(materialize(spec["value"], ctx, refs))

        return cb_resolve
    if kind == "thenable-getter":
        def cb_thenable(_item: Any) -> Any:
            hit()
            return _Thenable(ctx)

        return cb_thenable
    if kind == "mutate-limits":
        def cb_mut_limits(_item: Any) -> Any:
            hit()
            if "maxVisited" in spec:
                refs["limits"]["maxVisited"] = spec["maxVisited"]
            if "maxReturned" in spec:
                refs["limits"]["maxReturned"] = spec["maxReturned"]
            return spec["result"]

        return cb_mut_limits
    if kind == "mutate-source-pop":
        def cb_pop(_item: Any) -> Any:
            hit()
            if len(refs["source"]) > 0:
                refs["source"].pop()
            return spec["result"]

        return cb_pop
    if kind == "mutate-source-push":
        def cb_push(_item: Any) -> Any:
            hit()
            refs["source"].append(materialize(spec["item"], ctx, refs))
            return spec["result"]

        return cb_push
    if kind == "scope-mutate-query":
        def cb_mut_query(item: Any) -> Any:
            hit()
            if "mutateOnItem" not in spec or _js_strict_eq(item, spec["mutateOnItem"]):
                refs["query"][:] = list(spec["replacement"])
            return spec["result"]

        return cb_mut_query
    if kind == "scope-mutate-alias-item":
        def cb_mut_alias(item: Any) -> bool:
            hit()
            refs["source"][int(spec["index"])]["item"] = materialize(spec["newItem"], ctx, refs)
            return _js_strict_eq(_get_field(item, spec["field"]), spec["value"])

        return cb_mut_alias
    raise AssertionError(f"UNKNOWN_CB {kind}")


def materialize(value: Any, ctx: Context, refs: dict[str, Any]) -> Any:
    """与 ``ts/scenarios.mjs`` 的 ``materialize`` 镜像：保留数组空洞、构造 ``$special``/``$cb``、递归普通值。"""
    if isinstance(value, list):
        out: list[Any] = []
        for item in value:
            if is_hole(item):
                out.append(item)  # 保留空洞哨兵，让候选自身的 ``array_at`` 处理 hole -> undefined
            else:
                out.append(materialize(item, ctx, refs))
        return out
    if isinstance(value, dict):
        if "$special" in value:
            return _build_special(value, ctx, refs)
        if "$cb" in value:
            return _build_callback(value, ctx, refs)
        return {k: materialize(v, ctx, refs) for k, v in value.items()}
    return value


def run_python_candidate(scenario: str, ctx: Context, decoded_args: list[Any]) -> Any:
    """按场景族在 Python 候选上执行与 ``scenarios.mjs`` 对应 ``run`` 完全相同的调用。"""
    import domain_harness.query as qmod

    if scenario == "standard-query":
        refs: dict[str, Any] = {}
        source = materialize(decoded_args[0], ctx, refs)
        refs["source"] = source
        limits = materialize(decoded_args[2], ctx, refs)
        refs["limits"] = limits
        predicate = materialize(decoded_args[1], ctx, refs)
        return _to_oracle_wireable(qmod.BoundedQueryElement().select(source, predicate, limits))

    if scenario == "standard-vector":
        refs = {}
        source = materialize(decoded_args[0], ctx, refs)
        refs["source"] = source
        query = materialize(decoded_args[1], ctx, refs)
        refs["query"] = query
        options = materialize(decoded_args[3], ctx, refs)
        in_scope = materialize(decoded_args[2], ctx, refs)
        return _to_oracle_wireable(qmod.VectorQueryElement().search(source, query, in_scope, options))

    if scenario == "standard-graph":
        edges = materialize(decoded_args[0], ctx, {})
        options = materialize(decoded_args[1], ctx, {})
        return _to_oracle_wireable(qmod.GraphQueryElement().search(edges, options))

    raise AssertionError(f"UNKNOWN_SCENARIO {scenario}")


__all__ = [
    "HOLE",
    "materialize",
    "run_python_candidate",
]
