"""普通会话语义：预算、深度、Hook、迟到写、在途工作、路由与识别到处理（L3 验证入口的非时间项）。"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

import domain_harness.session as session_mod
from domain_harness.session import (
    NativeWorkflowContext,
    StandardWorkflowSession,
    route_workflow_outcome,
    run_recognition_handling,
)
from domain_harness.session._composition import borrow_workflow_scope

OK = {"status": "COMPLETE", "value": None}


def ok(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


def fail(code: str) -> dict:
    return {"status": "FAILED", "reason": {"code": code, "message": "Workflow could not complete"}}


def run_session(limits: dict, action: Any) -> Any:
    async def go() -> Any:
        return await StandardWorkflowSession(limits).run(action)

    return asyncio.run(go())


async def _await(value: Any) -> Any:
    import inspect as _inspect

    if _inspect.isawaitable(value):
        return await value
    return value



class _Gate:
    """惰性 Future 门闩：在事件循环内创建（asyncio.Future 需要运行中的 loop）。"""

    def __init__(self) -> None:
        self._fut: Any = None

    def future(self) -> Any:
        if self._fut is None:
            self._fut = asyncio.get_running_loop().create_future()
        return self._fut

    def release(self) -> None:
        fut = self.future()
        if not fut.done():
            fut.set_result(None)


# ---------------------------------------------------------------------------
# 预算与余额

def test_root_remaining_snapshot_after_start_is_frozen() -> None:
    captured: dict = {}

    async def action(root: NativeWorkflowContext) -> Any:
        captured["remaining"] = root.remaining()
        with pytest.raises(TypeError):
            captured["remaining"]["calls"] = 100  # type: ignore[index]
        return OK

    assert run_session({"maxCalls": 4, "maxSteps": 7, "maxDepth": 2}, action) == OK
    assert captured["remaining"] == {"calls": 4, "steps": 6, "maxDescendantDepth": 2}


def test_invoke_consumes_and_refusal_consumes_nothing() -> None:
    events: list[str] = []
    snapshots: list[dict] = []

    async def action(root: NativeWorkflowContext) -> Any:
        first = await root.invoke(lambda: events.append("a") or 1)
        assert first == ok(1)
        snapshots.append(root.remaining())
        second = await root.invoke(lambda: events.append("b") or 2)
        assert second == fail("WORKFLOW_CALL_BUDGET")
        snapshots.append(root.remaining())
        return OK

    assert run_session({"maxCalls": 1, "maxSteps": 3, "maxDepth": 0}, action) == OK
    assert events == ["a"]
    assert snapshots[0] == {"calls": 0, "steps": 1, "maxDescendantDepth": 0}
    assert snapshots[1] == snapshots[0]


def test_invoke_wraps_plain_values_and_outcome_objects_but_invoke_outcome_preserves_status() -> None:
    async def action(root: NativeWorkflowContext) -> Any:
        wrapped = await root.invoke(lambda: {"status": "FAILED", "reason": {"code": "INNER", "message": "plain"}})
        assert wrapped["status"] == "COMPLETE"
        assert wrapped["value"]["reason"]["code"] == "INNER"
        preserved = await root.invoke_outcome(
            lambda: {"status": "REJECT", "reason": {"code": "NOT_AUTHORIZED", "message": "Denied"}}
        )
        assert preserved == {"status": "REJECT", "reason": {"code": "NOT_AUTHORIZED", "message": "Denied"}}
        return OK

    assert run_session({"maxCalls": 2, "maxSteps": 4, "maxDepth": 0}, action) == OK


def test_child_shares_budget_without_reset_and_depth_takes_ancestor_minimum() -> None:
    snapshots: list[dict] = []

    async def action(root: NativeWorkflowContext) -> Any:
        nested = await root.child(1, lambda child: child.child(8, lambda grand: (snapshots.append(grand.remaining()), grand.child(0, lambda great: ok(1)))[1]))
        assert nested == fail("WORKFLOW_DEPTH_LIMIT")
        snapshots.append(root.remaining())
        return OK

    assert run_session({"maxCalls": 1, "maxSteps": 8, "maxDepth": 4}, action) == OK
    assert snapshots[-1]["maxDescendantDepth"] == 4


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), float("-inf"), -1, 0.5, 2**53])
def test_invalid_child_depth_refuses_without_entering(bad: float) -> None:
    entered = {"n": 0}

    async def action(root: NativeWorkflowContext) -> Any:
        result = await root.child(bad, lambda child: (entered.__setitem__("n", entered["n"] + 1), ok(1))[1])
        assert result == fail("WORKFLOW_INVALID_LIMIT")
        return OK

    assert run_session({"maxCalls": 3, "maxSteps": 4, "maxDepth": 2}, action) == OK
    assert entered["n"] == 0


@pytest.mark.parametrize(
    "field, bad",
    [
        ("maxCalls", float("nan")), ("maxCalls", -1), ("maxSteps", float("nan")),
        ("maxDepth", float("nan")), ("maxDepth", 0.5),
    ],
)
def test_invalid_session_limits_fail_before_any_business(field: str, bad: float) -> None:
    entered = {"n": 0}

    async def action(root: NativeWorkflowContext) -> Any:
        entered["n"] += 1
        return OK

    limits = {"maxCalls": 3, "maxSteps": 5, "maxDepth": 2, field: bad}
    assert run_session(limits, action) == fail("WORKFLOW_INVALID_LIMIT")
    assert entered["n"] == 0


def test_constructor_snapshots_limits_and_later_mutation_cannot_bypass() -> None:
    entered = {"n": 0}
    mutable = {"maxCalls": float("nan"), "maxSteps": 10, "maxDepth": 1}
    session = StandardWorkflowSession(mutable)
    mutable["maxCalls"] = 1  # 构造后把 NaN 改成 1 不能绕过

    async def action(root: NativeWorkflowContext) -> Any:
        entered["n"] += 1
        return OK

    async def go() -> Any:
        return await session.run(action)

    assert asyncio.run(go()) == fail("WORKFLOW_INVALID_LIMIT")
    assert entered["n"] == 0

    widen = {"maxCalls": 1, "maxSteps": 3, "maxDepth": 0}
    session2 = StandardWorkflowSession(widen)
    widen["maxCalls"] = 999
    widen["maxSteps"] = 999
    widen["maxDepth"] = 99

    async def action2(root: NativeWorkflowContext) -> Any:
        assert (await root.invoke(lambda: "first"))["status"] == "COMPLETE"
        second = await root.invoke(lambda: "second")
        return second

    assert asyncio.run(session2.run(action2)) == fail("WORKFLOW_CALL_BUDGET")
    shrink = {"maxCalls": 2, "maxSteps": 3, "maxDepth": 1}
    session3 = StandardWorkflowSession(shrink)
    shrink["maxCalls"] = 0
    shrink["maxSteps"] = 0
    shrink["maxDepth"] = 0

    async def action3(root: NativeWorkflowContext) -> Any:
        return await root.child(0, lambda child: child.invoke(lambda: 1))

    assert asyncio.run(session3.run(action3)) == ok(1)


def test_invalid_first_run_marks_started_then_second_run_is_already_run() -> None:
    """TS run 先置 started 再校验限额（:848-856）：首跑 INVALID_LIMIT 后，限额修复也返回 ALREADY_RUN。"""
    session = StandardWorkflowSession({"maxCalls": float("nan"), "maxSteps": 5, "maxDepth": 2})
    first = asyncio.run(session.run(lambda root: ok("first")))
    assert first == fail("WORKFLOW_INVALID_LIMIT")
    session._limits["maxCalls"] = 5  # 限额事后修复也不能重跑：started 已置位
    second = asyncio.run(session.run(lambda root: ok("second")))
    assert second == fail("WORKFLOW_ALREADY_RUN")


def test_second_run_is_already_run_even_after_first_succeeded() -> None:
    session = StandardWorkflowSession({"maxCalls": 1, "maxSteps": 3, "maxDepth": 0})
    assert asyncio.run(session.run(lambda root: ok("first"))) == ok("first")
    second = asyncio.run(session.run(lambda root: ok("second")))
    assert second == fail("WORKFLOW_ALREADY_RUN")
    third = asyncio.run(session.run(lambda root: ok("third")))
    assert third == fail("WORKFLOW_ALREADY_RUN")


# ---------------------------------------------------------------------------
# leaf Hook 合同

def test_leaf_budget_reserved_before_start_and_refusal_runs_no_hooks() -> None:
    trace: list[str] = []

    async def action(root: NativeWorkflowContext) -> Any:
        result = await root.leaf({
            "start": lambda: trace.append("start"),
            "run": lambda: (trace.append("run"), ok(1))[1],
            "end": lambda: trace.append("end"),
        })
        assert result == fail("WORKFLOW_CALL_BUDGET")
        return OK

    assert run_session({"maxCalls": 2, "maxSteps": 4, "maxDepth": 0}, action) == OK
    assert trace == []
    trace.clear()

    async def action2(root: NativeWorkflowContext) -> Any:
        result = await root.leaf({
            "start": lambda: trace.append("start"),
            "run": lambda: (trace.append("run"), ok(1))[1],
            "end": lambda: trace.append("end"),
        })
        assert result == fail("WORKFLOW_STEP_BUDGET")
        return OK

    assert run_session({"maxCalls": 3, "maxSteps": 3, "maxDepth": 0}, action2) == OK
    assert trace == []


async def _leaf_async(hooks: dict, limits: dict) -> Any:
    async def action(root: NativeWorkflowContext) -> Any:
        return await root.leaf(hooks)

    return await StandardWorkflowSession(limits).run(action)


def test_leaf_end_throws_do_not_mask_complete_but_earlier_unknown_kept() -> None:
    positive = asyncio.run(_leaf_async(
        {"run": lambda: ok(5), "end": lambda: (_ for _ in ()).throw(RuntimeError("private fault"))},
        {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0},
    ))
    assert positive == fail("WORKFLOW_HOOK_END_FAILED")
    kept = asyncio.run(_leaf_async(
        {"run": lambda: {"status": "UNKNOWN", "reason": {"code": "NO_EVIDENCE", "message": "not known"}},
         "end": lambda: (_ for _ in ()).throw(RuntimeError("secret"))},
        {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0},
    ))
    assert kept == {"status": "UNKNOWN", "reason": {"code": "NO_EVIDENCE", "message": "not known"}}


def test_leaf_start_throw_still_runs_reserved_end_and_keeps_execution_failed() -> None:
    trace: list[str] = []

    def start() -> None:
        trace.append("start")
        raise RuntimeError("start")

    def run() -> Any:
        trace.append("run")
        return ok(1)

    def end() -> None:
        trace.append("end")
        raise RuntimeError("end")

    async def action(root: NativeWorkflowContext) -> Any:
        return await root.leaf({"start": start, "run": run, "end": end})

    assert run_session({"maxCalls": 3, "maxSteps": 4, "maxDepth": 0}, action) == fail("WORKFLOW_EXECUTION_FAILED")
    assert trace == ["start", "end"]


def test_leaf_async_end_delivers_result_only_after_settlement() -> None:
    events: list[str] = []
    gate = _Gate()

    async def start() -> None:
        events.append("start")

    def run() -> Any:
        events.append("run")
        return ok(42)

    async def end() -> None:
        events.append("end:begin")
        await gate.future()
        events.append("end:finish")

    async def action(root: NativeWorkflowContext) -> Any:
        return await root.leaf({"start": start, "run": run, "end": end})

    async def go() -> Any:
        pending = asyncio.ensure_future(StandardWorkflowSession({"maxCalls": 3, "maxSteps": 4, "maxDepth": 0}).run(action))
        await asyncio.sleep(0.02)
        assert events == ["start", "run", "end:begin"]
        gate.release()
        return await pending

    assert asyncio.run(go()) == ok(42)
    assert events == ["start", "run", "end:begin", "end:finish"]


def test_async_end_throw_preserves_all_five_business_statuses() -> None:
    for status in ("REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"):
        async def run() -> Any:
            await asyncio.sleep(0)
            return {"status": status, "reason": {"code": f"BUSINESS_{status}", "message": "expected business outcome"}}

        async def end() -> None:
            await asyncio.sleep(0)
            raise RuntimeError("PRIVATE_END_FAILURE")

        outcome = asyncio.run(_leaf_async(
            {"run": run, "end": end},
            {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0},
        ))
        assert outcome == {"status": status, "reason": {"code": f"BUSINESS_{status}", "message": "expected business outcome"}}


# ---------------------------------------------------------------------------
# 迟到写（作用域关闭后调用被拒）

async def _assert_closed(context: NativeWorkflowContext) -> None:
    outcomes = await asyncio.gather(
        context.invoke(lambda: 1),
        context.invoke_outcome(lambda: ok(2)),
        context.child(0, lambda child: ok(3)),
        context.leaf({"run": lambda: ok(4)}),
    )
    for outcome in outcomes:
        assert outcome == fail("WORKFLOW_SCOPE_CLOSED")


def test_retained_child_and_root_reject_late_writes_and_live_sibling_unaffected() -> None:
    retained: dict = {}

    async def save(child: NativeWorkflowContext) -> Any:
        retained["child"] = child
        return ok(2)

    async def action(root: NativeWorkflowContext) -> Any:
        assert (await root.child(0, save)) == ok(2)
        await _assert_closed(retained["child"])
        assert (await root.invoke(lambda: 5)) == ok(5)
        return ok(7)

    assert run_session({"maxCalls": 20, "maxSteps": 30, "maxDepth": 3}, action) == ok(7)
    asyncio.run(_assert_closed(retained["child"]))


def test_ancestor_stopping_fences_descendants_but_prepaid_leaf_end_still_runs() -> None:
    run_count = {"n": 0}
    end_count = {"n": 0}
    gate = _Gate()
    holder: dict = {}

    async def action(root: NativeWorkflowContext) -> Any:
        async def child_action(child: NativeWorkflowContext) -> Any:
            async def start() -> None:
                await gate.future()

            def run() -> Any:
                run_count["n"] += 1
                return ok(1)

            def end() -> None:
                end_count["n"] += 1

            return await child.leaf({"start": start, "run": run, "end": end})

        holder["child"] = asyncio.ensure_future(root.child(0, child_action))
        await asyncio.sleep(0.02)
        return {"status": "UNKNOWN", "reason": {"code": "REMOTE_UNKNOWN", "message": "actual settlement unknown"}}

    async def go() -> Any:
        session = StandardWorkflowSession({"maxCalls": 20, "maxSteps": 30, "maxDepth": 3})
        pending = asyncio.ensure_future(session.run(action))
        await asyncio.sleep(0.05)  # 根动作已返回；close 正在等待子作用域真实结算
        gate.release()
        child_result = await holder["child"]
        return await pending, child_result

    result, child_result = asyncio.run(go())
    assert result == {"status": "UNKNOWN", "reason": {"code": "REMOTE_UNKNOWN", "message": "actual settlement unknown"}}
    assert child_result == fail("WORKFLOW_SCOPE_CLOSED")
    assert run_count["n"] == 0
    assert end_count["n"] == 1


def test_unjoined_root_and_child_work_become_unknown_unjoined() -> None:
    holder: dict = {}

    async def action(root: NativeWorkflowContext) -> Any:
        gate = _Gate()

        async def background() -> Any:
            await gate.future()
            return 1

        fired = asyncio.ensure_future(root.invoke(background))
        await asyncio.sleep(0)
        holder["gate"] = gate
        return ok(1)

    async def go() -> Any:
        session = StandardWorkflowSession({"maxCalls": 5, "maxSteps": 9, "maxDepth": 2})
        pending = asyncio.ensure_future(session.run(action))
        await asyncio.sleep(0.02)  # 根动作已返回，作用域正在 close 等待真实结算
        holder["gate"].release()
        return await pending

    assert asyncio.run(go()) == {
        "status": "UNKNOWN",
        "reason": {"code": "WORKFLOW_UNJOINED_WORK", "message": "Workflow returned with outstanding owned work"},
    }

    async def child_action(root: NativeWorkflowContext) -> Any:
        async def child_body(child_scope: NativeWorkflowContext) -> Any:
            gate = _Gate()

            async def background() -> Any:
                await gate.future()
                return 9

            fired = asyncio.ensure_future(child_scope.invoke(background))
            await asyncio.sleep(0)
            holder["gate2"] = gate
            return ok("candidate")

        holder["child2"] = asyncio.ensure_future(root.child(0, child_body))
        await asyncio.sleep(0.02)
        return ok("outer")

    async def go2() -> Any:
        session = StandardWorkflowSession({"maxCalls": 6, "maxSteps": 10, "maxDepth": 2})
        pending = asyncio.ensure_future(session.run(child_action))
        await asyncio.sleep(0.05)
        holder["gate2"].release()
        child_result = await holder["child2"]
        return await pending, child_result

    pending_result, child_result = asyncio.run(go2())
    assert pending_result == {
        "status": "UNKNOWN",
        "reason": {"code": "WORKFLOW_UNJOINED_WORK", "message": "Workflow returned with outstanding owned work"},
    }
    assert child_result == {
        "status": "UNKNOWN",
        "reason": {"code": "WORKFLOW_UNJOINED_WORK", "message": "Workflow returned with outstanding owned work"},
    }


# ---------------------------------------------------------------------------
# work()（仅受控会话）

def test_work_requires_managed_session_and_positive_units() -> None:
    entered = {"n": 0}

    async def action(root: NativeWorkflowContext) -> Any:
        result = await root.work(1, lambda: (entered.__setitem__("n", entered["n"] + 1), ok(5))[1])
        assert result == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_INVALID_LIMIT", "message": "Managed workflow did not complete"},
        }
        return OK

    assert run_session({"maxCalls": 4, "maxSteps": 7, "maxDepth": 2}, action) == OK
    assert entered["n"] == 0


# ---------------------------------------------------------------------------
# 路由

def test_route_workflow_outcome_maps_all_six_statuses() -> None:
    exits = {
        "COMPLETE": lambda outcome: "success",
        "REJECT": lambda outcome: "reject",
        "ASK": lambda outcome: "ask",
        "WAIT": lambda outcome: "wait",
        "UNKNOWN": lambda outcome: "unknown",
        "FAILED": lambda outcome: "failed",
    }
    async def go() -> list:
        return await asyncio.gather(*[
            route_workflow_outcome(
                ok(1) if status == "COMPLETE" else {"status": status, "reason": {"code": "ROUTE", "message": "explicit"}},
                exits,
            )
            for status in ("COMPLETE", "REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED")
        ])

    assert asyncio.run(go()) == ["success", "reject", "ask", "wait", "unknown", "failed"]


def test_route_missing_exit_raises_typeerror_with_v8_text_and_never_falls_back() -> None:
    async def go() -> None:
        try:
            await route_workflow_outcome(
                {"status": "UNKNOWN", "reason": {"code": "NO_EVIDENCE", "message": "unknown"}},
                {"COMPLETE": lambda outcome: "wrong-success"},
            )
        except TypeError as error:
            assert str(error) == "exits[outcome.status] is not a function"
            return
        raise AssertionError("missing exits must raise")

    asyncio.run(go())
    # 只实现用到的分支也可以：缺失键只在被查询时才抛
    assert asyncio.run(route_workflow_outcome(
        {"status": "REJECT", "reason": {"code": "NO_PATH", "message": "no path"}},
        {"REJECT": lambda outcome: "reject"},
    )) == "reject"


# ---------------------------------------------------------------------------
# run_recognition_handling

def test_recognition_shares_root_budget_and_preserves_values() -> None:
    events: list[str] = []

    def recognize() -> Any:
        events.append("recognize")
        return ok({"quantity": 2})

    async def handle(intent: Any) -> Any:
        events.append("handle")
        return ok(str(intent["quantity"] * 3))

    assert asyncio.run(run_recognition_handling(
        {"maxCalls": 2, "maxSteps": 5, "maxDepth": 1}, recognize, handle,
    )) == ok("6")
    assert events == ["recognize", "handle"]


@pytest.mark.parametrize("status", ["REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"])
def test_recognition_non_complete_never_reaches_handle_and_is_passed_through(status: str) -> None:
    refused = {"status": status, "reason": {"code": "DOMAIN_REASON", "message": "Domain reason"}}
    handled = {"n": 0}

    def recognize() -> Any:
        return refused

    def handle(intent: Any) -> Any:
        handled["n"] += 1
        return ok("incorrect")

    result = asyncio.run(run_recognition_handling(
        {"maxCalls": 2, "maxSteps": 5, "maxDepth": 1}, recognize, handle,
    ))
    assert result == refused
    assert handled["n"] == 0


def test_recognition_budget_table_refuses_before_effects() -> None:
    for limits, code, expected_events in [
        ({"maxCalls": 2, "maxSteps": 0, "maxDepth": 1}, "WORKFLOW_STEP_BUDGET", []),
        ({"maxCalls": 0, "maxSteps": 5, "maxDepth": 1}, "WORKFLOW_CALL_BUDGET", []),
        ({"maxCalls": 2, "maxSteps": 5, "maxDepth": 0}, "WORKFLOW_DEPTH_LIMIT", []),
        ({"maxCalls": 1, "maxSteps": 5, "maxDepth": 1}, "WORKFLOW_CALL_BUDGET", ["recognize"]),
        ({"maxCalls": 2, "maxSteps": 4, "maxDepth": 1}, "WORKFLOW_STEP_BUDGET", ["recognize"]),
        ({"maxCalls": -1, "maxSteps": 5, "maxDepth": 1}, "WORKFLOW_INVALID_LIMIT", []),
    ]:
        events: list[str] = []

        def recognize() -> Any:
            events.append("recognize")
            return ok(1)

        def handle(intent: Any) -> Any:
            events.append("handle")
            return ok("result")

        result = asyncio.run(run_recognition_handling(limits, recognize, handle))
        assert result["status"] == "FAILED" and result["reason"]["code"] == code, (limits, result)
        assert events == expected_events, (limits, events)


def test_recognition_throw_becomes_sanitized_execution_failed_and_handle_never_runs() -> None:
    handled = {"n": 0}
    expected = fail("WORKFLOW_EXECUTION_FAILED")

    def bad_recognize() -> Any:
        raise RuntimeError("PRIVATE_MARKER")

    def handle(intent: Any) -> Any:
        handled["n"] += 1
        return ok("wrong")

    assert asyncio.run(run_recognition_handling(
        {"maxCalls": 2, "maxSteps": 5, "maxDepth": 1}, bad_recognize, handle,
    )) == expected
    assert handled["n"] == 0

    def recognize() -> Any:
        return ok(1)

    async def bad_handle(intent: Any) -> Any:
        raise RuntimeError("PRIVATE_HANDLE")

    assert asyncio.run(run_recognition_handling(
        {"maxCalls": 2, "maxSteps": 5, "maxDepth": 1}, recognize, bad_handle,
    )) == expected


def test_recognition_independent_sessions_are_isolated() -> None:
    events: list[str] = []
    gate = _Gate()

    async def slow_recognize() -> Any:
        events.append("A:recognize")
        await gate.future()
        return ok("A")

    def slow_handle(intent: Any) -> Any:
        events.append("A:handle")
        return ok("A2")

    def b_recognize() -> Any:
        events.append("B:recognize")
        return ok("B")

    def b_handle(intent: Any) -> Any:
        events.append("B:handle")
        return ok("B2")

    async def go() -> Any:
        a = asyncio.ensure_future(run_recognition_handling(
            {"maxCalls": 1, "maxSteps": 5, "maxDepth": 1}, slow_recognize, slow_handle,
        ))
        await asyncio.sleep(0.02)
        b = await run_recognition_handling(
            {"maxCalls": 2, "maxSteps": 5, "maxDepth": 1}, b_recognize, b_handle,
        )
        gate.release()
        return b, await a

    b, a = asyncio.run(go())
    assert b == ok("B2")
    assert a == fail("WORKFLOW_CALL_BUDGET")
    assert events == ["A:recognize", "B:recognize", "B:handle"]


# ---------------------------------------------------------------------------
# 借用与父子竞争最后一份局部预算（对齐 workflow-managed-scope.test.ts）

CONTROL = {
    "limits": {
        "maxWork": 2000000, "maxEvents": 100, "maxActiveScopes": 10, "maxNoProgress": 5,
        "maxActiveMs": 10000, "maxSettlementMs": 1000,
    },
    "knowledge": {
        "maxItems": 0,
        "current": lambda: {"epoch": 0, "context": {"scope": "root", "revisions": {}}},
        "equal": lambda key, left, right: left == right,
    },
    "current": lambda: True,
}
COMPLETION = {
    "goal": "actual goal", "requiredKnowledge": [], "terminalReads": 0,
    "validate": lambda value, view: ok(None),
}
NODE_OPTS = {
    "knowledge": {
        "maxItems": 0,
        "current": lambda: {"epoch": 0, "context": {"scope": "root", "revisions": {}}},
        "equal": lambda key, left, right: left == right,
    },
    "current": lambda: True,
}
CHILD_WORK = 99080
NODE_WORK = 132187  # TS 对齐：无 cleanup 的最小节点（workflow-managed-scope.test.ts:14）


def _make_node(counter: dict, double: bool = False) -> dict:
    def run(value: Any, scope: Any, view: Any) -> Any:
        counter["run"] += 1
        return ok(value * 2 if double else value)

    return {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": run,
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "none", "detail": None},
    }


def test_parent_child_compete_for_last_local_budget_atomically() -> None:
    counter = {"run": 0}
    local = {"work": 0}

    def before(value: Any, scope: Any, view: Any) -> Any:
        local["work"] = view["remaining"]["localWork"]
        return ok(None)

    node = _make_node(counter)
    node["before"] = before

    async def action(root: NativeWorkflowContext) -> Any:
        denied = await borrow_workflow_scope(root, 2, lambda child: child.invoke(lambda: 1), CHILD_WORK - 1)
        assert denied == {
            "status": "FAILED",
            "reason": {"code": "WORKFLOW_LOCAL_WORK_BUDGET", "message": "Managed workflow did not complete"},
        }
        assert counter["run"] == 0
        def child_run(value: Any, scope: Any, view: Any) -> Any:
            counter["run"] += 1
            return ok(value)
        node_short = dict(node, run=child_run)
        denied2 = await borrow_workflow_scope(root, 2, lambda child: child.node(node_short, 1, NODE_OPTS), CHILD_WORK + NODE_WORK - 1)
        assert denied2["reason"]["code"] == "WORKFLOW_LOCAL_WORK_BUDGET"
        assert counter["run"] == 0  # 局部额度不足时节点原子拒绝
        exact = await borrow_workflow_scope(root, 2, lambda child: child.node(node, 3, NODE_OPTS), CHILD_WORK + NODE_WORK)
        assert exact == ok(3)
        assert local["work"] == 0  # before 视图可见局部余额归零
        assert (await root.invoke(lambda: 7)) == ok(7)
        return ok(7)

    async def go() -> Any:
        session = StandardWorkflowSession({"maxCalls": 10, "maxSteps": 12, "maxDepth": 3}, CONTROL)
        return await session.run(action, COMPLETION)

    assert asyncio.run(go()) == ok(7)
    assert counter["run"] == 1


def test_nested_local_cap_inherits_ancestor() -> None:
    effects = {"n": 0}

    async def action(root: NativeWorkflowContext) -> Any:
        denied = await borrow_workflow_scope(root, 3, lambda parent: borrow_workflow_scope(
            parent, 1, lambda child: (effects.__setitem__("n", effects["n"] + 1), ok(0))[1], CHILD_WORK * 2,
        ), CHILD_WORK + 5)
        assert denied["reason"]["code"] == "WORKFLOW_LOCAL_WORK_BUDGET"
        assert effects["n"] == 0
        worked = await borrow_workflow_scope(root, 3, lambda parent: parent.work(1, lambda: (effects.__setitem__("n", effects["n"] + 1), ok(5))[1]), CHILD_WORK + 5)
        assert worked == ok(5)
        return ok(5)

    async def go() -> Any:
        session = StandardWorkflowSession({"maxCalls": 10, "maxSteps": 12, "maxDepth": 3}, CONTROL)
        return await session.run(action, COMPLETION)

    assert asyncio.run(go()) == ok(5)
    assert effects["n"] == 1
