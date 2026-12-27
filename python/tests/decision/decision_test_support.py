"""I01 测试辅助：把 ``ts/scenarios.mjs`` 的声明式 ``$special`` / ``$cb`` 描述符在 Python 侧等价构造。

与 TS 端共享同一份 ``record.input``（TV）与 ``record.doubles``（``effect-counter``/``recording-log``），
不执行输入代码，也不从候选输出反推预期。``equal``/``rank``/``assess``/``project`` 的调用计数走
内建 ``effect-counter`` 替身，回调顺序证据走内建 ``recording-log`` 替身。导入本模块不会导入
``domain_harness.decision``（候选在测试函数内按需导入）。
"""
from __future__ import annotations

import json
from typing import Any, Callable

from dh_oracle.doubles import Context
from dh_oracle.tagged import UNDEFINED as ORACLE_UNDEFINED, JsBigInt
from domain_harness.base import Undefined
from domain_harness.base._sentinel import is_hole, is_undefined


class _DomainError(Exception):
    """与 JS ``new Error(message)`` 等价的业务异常（只被候选捕获为失败对象，从不外泄）。"""


def _to_oracle_wireable(value: Any) -> Any:
    """仅用于 oracle 观察编码：把 ``base.UNDEFINED`` 映射为 ``dh_oracle.tagged.UNDEFINED`` 单例（值语义相同）。"""
    if isinstance(value, Undefined) or is_undefined(value):
        return ORACLE_UNDEFINED
    if isinstance(value, list):
        return [_to_oracle_wireable(item) for item in value]
    if isinstance(value, dict):
        return {k: _to_oracle_wireable(v) for k, v in value.items()}
    return value


def _pad(args: list[Any], count: int) -> list[Any]:
    """TS 侧缺省实参即 ``undefined``：右侧以 ``UNDEFINED`` 哨兵补齐到函数元数。"""
    return list(args) + [ORACLE_UNDEFINED] * (count - len(args))


def _build_special(marker: dict[str, Any], ctx: Context) -> Any:
    name = marker["$special"]
    if name == "async-fn":
        async def _afn() -> bool:
            return True

        return _afn
    if name == "promise-reject":
        message = marker["message"]

        async def _reject() -> Any:
            raise _DomainError(message)

        return _reject
    if name == "promise-resolve":
        value = marker["value"]

        async def _resolve() -> Any:
            return materialize(value, ctx)

        return _resolve
    raise AssertionError(f"UNKNOWN_SPECIAL {name}")


def _build_callback(spec: dict[str, Any], ctx: Context) -> Callable[..., Any]:
    effect_name = spec["effect"]

    def hit() -> None:
        ctx.doubles["fx"].effect(effect_name)

    def log(name: str, payload: Any) -> None:
        if "log" in ctx.doubles:
            ctx.doubles["log"].log(name, payload)

    kind = spec["$cb"]
    if kind == "equal-scalar":
        def eq_scalar(_key: Any, left: Any, right: Any) -> bool:
            hit()
            return _js_strict_eq(left, right)

        return eq_scalar
    if kind == "equal-json":
        def eq_json(_key: Any, left: Any, right: Any) -> bool:
            hit()
            return _json_text(left) == _json_text(right)

        return eq_json
    if kind == "equal-async":
        async def eq_async(_key: Any, _left: Any, _right: Any) -> bool:
            hit()
            raise _DomainError("PRIVATE")

        return eq_async
    if kind == "equal-return":
        def eq_return(_key: Any, _left: Any, _right: Any) -> Any:
            hit()
            return materialize(spec.get("value"), ctx)

        return eq_return
    if kind == "equal-throw":
        message = spec["message"]

        def eq_throw(_key: Any, _left: Any, _right: Any) -> Any:
            hit()
            raise _DomainError(message)

        return eq_throw
    if kind == "rank-const":
        value = spec["value"]

        def rank_const(_item: Any) -> Any:
            hit()
            return value

        return rank_const
    if kind == "rank-by-source-id":
        ranks = spec["ranks"]

        def rank_by_id(item: Any) -> Any:
            hit()
            source_id = item["source"]["id"]
            if isinstance(source_id, str) and source_id in ranks:
                return ranks[source_id]
            return 0

        return rank_by_id
    if kind == "rank-async":
        async def rank_async(_item: Any) -> Any:
            hit()
            raise _DomainError("PRIVATE")

        return rank_async
    if kind == "rank-return":
        def rank_return(_item: Any) -> Any:
            hit()
            return materialize(spec.get("value"), ctx)

        return rank_return
    if kind == "rank-throw":
        message = spec["message"]

        def rank_throw(_item: Any) -> Any:
            hit()
            raise _DomainError(message)

        return rank_throw
    if kind == "assess-const":
        status = spec["status"]
        reason = spec.get("reason")

        def assess_const(_item: Any) -> dict[str, Any]:
            hit()
            return {"status": status} if reason is None else {"status": status, "reason": reason}

        return assess_const
    if kind == "assess-by-value":
        rules = spec["rules"]
        fallback = spec["default"]

        def assess_by_value(item: Any) -> dict[str, Any]:
            hit()
            for match, status, *reason in rules:
                if _js_strict_eq(item["value"], match):
                    return {"status": status, "reason": reason[0]} if reason else {"status": status}
            return {"status": fallback[0], "reason": fallback[1]} if len(fallback) > 1 else {"status": fallback[0]}

        return assess_by_value
    if kind == "assess-async":
        async def assess_async(_item: Any) -> dict[str, Any]:
            hit()
            return {"status": "eligible"}

        return assess_async
    if kind == "assess-return":
        def assess_return(_item: Any) -> Any:
            hit()
            return materialize(spec.get("value"), ctx)

        return assess_return
    if kind == "assess-throw":
        message = spec["message"]

        def assess_throw(_item: Any) -> Any:
            hit()
            raise _DomainError(message)

        return assess_throw
    if kind == "project-const":
        marker = spec.get("marker", "const")
        projection_spec = spec["projection"]

        def project_const(_item: Any) -> Any:
            hit()
            log("project", marker)
            return materialize(projection_spec, ctx)

        return project_const
    if kind == "project-by-id":
        projections = spec["projections"]

        def project_by_id(item: Any) -> Any:
            hit()
            item_id = item["id"]
            log("project", item_id)
            own = isinstance(item_id, str) and item_id in projections
            template = projections[item_id] if own else spec.get("default")
            return materialize(template, ctx)

        return project_by_id
    if kind == "project-throw-on":
        throw_id = spec["id"]
        message = spec["message"]
        projections = spec["projections"]

        def project_throw_on(item: Any) -> Any:
            hit()
            item_id = item["id"]
            log("project", item_id)
            if _js_strict_eq(item_id, throw_id):
                raise _DomainError(message)
            return materialize(projections[item_id], ctx)

        return project_throw_on
    if kind == "project-async":
        async def project_async(item: Any) -> dict[str, Any]:
            hit()
            return {"label": item["id"], "priority": 1, "cells": ["x"]}

        return project_async
    if kind == "project-return":
        def project_return(_item: Any) -> Any:
            hit()
            return materialize(spec.get("value"), ctx)

        return project_return
    raise AssertionError(f"UNKNOWN_CB {kind}")


def _js_strict_eq(a: Any, b: Any) -> bool:
    """JS ``===``（与 ``dh_oracle`` 语义一致：布尔不与数字相等、NaN 不等自身）。"""
    if isinstance(a, bool) or isinstance(b, bool):
        return isinstance(a, bool) and isinstance(b, bool) and a is b
    if isinstance(a, JsBigInt) or isinstance(b, JsBigInt):
        return isinstance(a, JsBigInt) and isinstance(b, JsBigInt) and int(a) == int(b)
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    if is_undefined(a) or is_undefined(b):
        return is_undefined(a) and is_undefined(b)
    if a is None or b is None:
        return a is None and b is None
    if isinstance(a, str) and isinstance(b, str):
        return a == b
    return a is b


def _json_text(value: Any) -> str:
    """JS ``JSON.stringify`` 的等价紧凑文本（本场景值域只含 dict/list/str/int/bool/None）。"""
    return json.dumps(_plain(value), ensure_ascii=False, separators=(",", ":"))


def _plain(value: Any) -> Any:
    if is_undefined(value):
        return None
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_plain(v) for v in value]
    return value


def materialize(value: Any, ctx: Context) -> Any:
    """与 ``ts/scenarios.mjs`` 的 ``materialize`` 镜像：保留数组空洞、构造 ``$special``/``$cb``、递归普通值。"""
    if isinstance(value, list):
        out: list[Any] = []
        for item in value:
            if is_hole(item):
                out.append(item)
            else:
                out.append(materialize(item, ctx))
        return out
    if isinstance(value, dict):
        if "$special" in value:
            return _build_special(value, ctx)
        if "$cb" in value:
            return _build_callback(value, ctx)
        return {k: materialize(v, ctx) for k, v in value.items()}
    return value


def run_python_candidate(scenario: str, ctx: Context, decoded_args: list[Any]) -> Any:
    """按场景族在 Python 候选上执行与 ``scenarios.mjs`` 对应 ``run`` 完全相同的调用。"""
    import domain_harness.decision as dmod

    if scenario == "standard-evidence":
        args = _pad(decoded_args, 5)
        requirements = materialize(args[0], ctx)
        observations = materialize(args[1], ctx)
        context = materialize(args[2], ctx)
        policy = materialize(args[3], ctx)
        return _to_oracle_wireable(dmod.resolve_evidence(requirements, observations, context, policy, args[4]))

    if scenario == "standard-evidence-invalidate":
        args = _pad(decoded_args, 4)
        keys = materialize(args[0], ctx)
        changed = materialize(args[1], ctx)
        declarations = materialize(args[2], ctx)
        limits = materialize(args[3], ctx)
        return _to_oracle_wireable(dmod.invalidate_evidence(keys, changed, declarations, limits))

    if scenario == "standard-decision":
        args = _pad(decoded_args, 2)
        decisions = materialize(args[0], ctx)
        limits = materialize(args[1], ctx)
        return _to_oracle_wireable(dmod.select_next_decision(decisions, limits))

    if scenario == "standard-candidates":
        args = _pad(decoded_args, 4)
        source = materialize(args[0], ctx)
        current = materialize(args[1], ctx)
        policy = materialize(args[2], ctx)
        limits = materialize(args[3], ctx)
        return _to_oracle_wireable(dmod.prepare_candidates(source, current, policy, limits))

    raise AssertionError(f"UNKNOWN_SCENARIO {scenario}")


__all__ = [
    "materialize",
    "run_python_candidate",
]
