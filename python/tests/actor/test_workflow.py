"""Source-derived branch, race, cancellation, scope, and hygiene tests for XStateWorkflowElement.

Expected outcomes in this file come from ``standard-workflow.ts`` and L2/brief rules (not from
running the Python candidate).
"""
from __future__ import annotations

import ast
import asyncio
import functools
import inspect
import json
import re
import tomllib
import uuid
from pathlib import Path
from typing import Any

import pytest
from dh_oracle.doubles import Context

from domain_harness.actor import (
    AbortController,
    AttachedActorScope,
    CancellationSignal,
    RootWorkflowScope,
    StandardWorkflowOutcome,
    XStateWorkflowElement,
    create_machine,
)
from domain_harness.base import UNDEFINED

EXEC = {"status": "FAILED", "reason": {"code": "WORKFLOW_EXECUTION_FAILED", "message": "Workflow execution failed"}}
STOP = {"status": "FAILED", "reason": {"code": "WORKFLOW_STOPPED", "message": "Workflow stopped before completion"}}


def run_coro(coro: Any) -> Any:
    return asyncio.run(asyncio.wait_for(coro, timeout=10.0))


class FakeSub:
    def __init__(self, owner: "ScriptedActor") -> None:
        self._owner = owner

    def unsubscribe(self) -> None:
        self._owner.unsubscribe_calls += 1


class ScriptedActor:
    """Scripted native ``Actor`` handle implementing start/stop/get_snapshot/subscribe."""

    def __init__(
        self,
        snapshot: dict[str, Any] | None = None,
        on_subscribe: Any = None,
        start_raises: bool = False,
        get_snapshot_raises: bool = False,
    ) -> None:
        self._snapshot = snapshot if snapshot is not None else {"status": "active"}
        self._on_subscribe = on_subscribe
        self._start_raises = start_raises
        self._get_snapshot_raises = get_snapshot_raises
        self.subscribe_calls = 0
        self.start_calls = 0
        self.stop_calls = 0
        self.unsubscribe_calls = 0
        self.observers: list[Any] = []

    def subscribe(self, observer: Any) -> FakeSub:
        self.subscribe_calls += 1
        if self._on_subscribe is not None:
            self._on_subscribe(observer)
        self.observers.append(observer)
        return FakeSub(self)

    def start(self) -> "ScriptedActor":
        self.start_calls += 1
        if self._start_raises:
            raise RuntimeError("start secret failure")
        return self

    def stop(self) -> None:
        self.stop_calls += 1

    def get_snapshot(self) -> dict[str, Any]:
        if self._get_snapshot_raises:
            raise RuntimeError("get_snapshot failure")
        return self._snapshot


class SimpleAttached:
    def __init__(self, signal: Any = None) -> None:
        self.signal = signal if signal is not None else AbortController().signal
        self.stop_calls: list[bool] = []
        self.project_ids: list[str] = []
        self.map_calls = 0
        self.project_budget = 100

    def input(self, factory: Any) -> Any:
        return factory()

    def project(self, definition_id: str, callback: Any) -> bool:
        self.project_ids.append(definition_id)
        if self.project_budget <= 0:
            return False
        self.project_budget -= 1
        callback()
        return True

    def map(self, callback: Any) -> Any:
        self.map_calls += 1
        return callback()

    def stop(self, cancel: bool) -> None:
        self.stop_calls.append(cancel)


async def _drain(turns: int = 5) -> None:
    for _ in range(turns):
        await asyncio.sleep(0)


def test_run_returns_awaitable_synchronously_and_factory_throw_resolves_failed() -> None:
    def bad_factory(inp: Any) -> Any:
        raise RuntimeError("secret factory boom")

    elem = XStateWorkflowElement(bad_factory, lambda out: {"status": "COMPLETE", "value": out})
    aw = elem.run(1)
    assert inspect.isawaitable(aw)
    result = run_coro(aw)
    assert result == EXEC
    assert "secret" not in json.dumps(result)


def test_outer_create_actor_catch_produces_failed_without_actor_side_effects() -> None:
    # standard-workflow.ts:81-82,169-171 外层 try 捕获 createActor 抛错 -> Promise.resolve(failed)，不进入 finish 清理
    created: list[Any] = []

    def factory(inp: Any) -> Any:
        raise RuntimeError("cannot construct")

    elem = XStateWorkflowElement(factory, lambda out: {"status": "COMPLETE", "value": out})
    result = run_coro(elem.run("in"))
    assert result == EXEC
    assert created == []


def test_start_throw_fails_and_unsubscribes_and_stops_once() -> None:
    actor = ScriptedActor(start_raises=True)
    mapped: list[Any] = []
    elem = XStateWorkflowElement(actor, lambda out: mapped.append(out) or {"status": "COMPLETE", "value": out})
    result = run_coro(elem.run("x"))
    assert result == EXEC
    assert actor.subscribe_calls == 1
    assert actor.start_calls == 1
    assert actor.unsubscribe_calls == 1  # standard-workflow.ts:96,166
    assert actor.stop_calls == 1         # finish 内 actor.stop()
    assert mapped == []


def test_get_snapshot_after_start_throw_is_caught_and_cleans_once() -> None:
    actor = ScriptedActor(snapshot={"status": "active"}, get_snapshot_raises=True)
    elem = XStateWorkflowElement(actor, lambda out: {"status": "COMPLETE", "value": out})
    result = run_coro(elem.run(1))
    assert result == EXEC
    assert actor.start_calls == 1
    assert actor.unsubscribe_calls == 1
    assert actor.stop_calls == 1


def test_settle_during_subscribe_skips_start_and_unsubscribes_once() -> None:
    # standard-workflow.ts:149-164 subscription 赋值前就同步 next(done) 结算时：
    # finish 中 subscription 尚未赋值，随后 if (settled) subscription.unsubscribe() 只退订一次且不 start。
    def sync_done(observer: Any) -> None:
        observer.next({"status": "done", "output": 6})

    actor = ScriptedActor(snapshot={"status": "done"}, on_subscribe=sync_done)
    elem = XStateWorkflowElement(actor, lambda out: {"status": "COMPLETE", "value": out})
    result = run_coro(elem.run(1))
    assert result == {"status": "COMPLETE", "value": 6}
    assert actor.unsubscribe_calls == 1
    assert actor.stop_calls == 1
    assert actor.start_calls == 0


def test_complete_during_subscribe_with_non_done_snapshot_finishes_stopped_once() -> None:
    # standard-workflow.ts:156-159 complete 回调 observe(getSnapshot()) 未结算则 finish(WORKFLOW_STOPPED)
    def sync_complete_active(observer: Any) -> None:
        observer.complete()

    actor = ScriptedActor(snapshot={"status": "active"}, on_subscribe=sync_complete_active)
    elem = XStateWorkflowElement(actor, lambda out: {"status": "COMPLETE", "value": out})
    result = run_coro(elem.run(1))
    assert result == STOP
    assert actor.unsubscribe_calls == 1
    assert actor.start_calls == 0
    assert actor.stop_calls == 1


def test_custom_awaitable_from_mapper_rejected_without_warning_leak(recwarn: Any) -> None:
    class CustomAwaitable:
        def __await__(self) -> Any:
            async def inner() -> Any:
                await asyncio.sleep(0)
                raise RuntimeError("custom awaitable secret rejection")
            return inner().__await__()

    machine = create_machine({"initial": "d", "states": {"d": {"type": "final"}}, "output": lambda info: 5})
    elem = XStateWorkflowElement(machine, lambda out: CustomAwaitable())

    async def go() -> Any:
        res = await elem.run(1)
        await _drain(10)
        return res

    result = asyncio.run(go())
    assert result == EXEC
    assert len(recwarn) == 0, f"unexpected warnings: {[str(w.message) for w in recwarn]}"


def test_partial_async_mapper_is_treated_as_async_and_never_called() -> None:
    calls: list[Any] = []

    async def base_mapper(out: Any) -> Any:
        calls.append(out)
        return {"status": "COMPLETE", "value": out}

    machine = create_machine({"initial": "d", "states": {"d": {"type": "final"}}, "output": lambda info: 7})
    elem = XStateWorkflowElement(machine, functools.partial(base_mapper))
    result = run_coro(elem.run(1))
    assert result == EXEC
    assert calls == []


def test_done_can_map_to_all_five_non_complete_states_without_value_key() -> None:
    machine = create_machine({"initial": "d", "states": {"d": {"type": "final", "output": 9}}, "output": lambda info: info.event["output"]})
    for status in ("REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"):
        reason = {"code": f"BIZ_{status}", "message": f"mapped {status}"}
        expected: StandardWorkflowOutcome[int] = {"status": status, "reason": reason}  # type: ignore[typeddict-item]
        elem = XStateWorkflowElement(machine, lambda out, s=status, r=reason: {"status": s, "reason": r})
        result = run_coro(elem.run(1))
        assert result == expected
        assert "value" not in result
        assert result["status"] != "COMPLETE"


@pytest.mark.parametrize("status,expected", [
    ("active", None),
    ("stopped", STOP),
    ("error", EXEC),
])
def test_non_done_snapshots_never_call_mapper_or_return_complete(status: str, expected: Any) -> None:
    if expected is None:
        # active 状态保持挂起，后续通过真实 done 完成
        actor = ScriptedActor(snapshot={"status": status})
        calls: list[Any] = []
        elem = XStateWorkflowElement(actor, lambda out: calls.append(out) or {"status": "COMPLETE", "value": out})

        async def go() -> Any:
            task = asyncio.ensure_future(elem.run(1))
            await _drain(3)
            assert not task.done()
            actor._snapshot = {"status": "done", "output": 3}
            for obs in list(actor.observers):
                obs.next(actor._snapshot)
            out = await asyncio.wait_for(task, timeout=2)
            assert calls == [3]
            assert out == {"status": "COMPLETE", "value": 3}

        asyncio.run(go())
        return

    actor = ScriptedActor(snapshot={"status": status})
    calls: list[Any] = []
    elem = XStateWorkflowElement(actor, lambda out: calls.append(out) or {"status": "COMPLETE", "value": out})
    result = run_coro(elem.run(1))
    assert result == expected
    assert result != {"status": "COMPLETE", "value": 1}
    assert calls == []


def test_abort_signal_listener_removed_once_and_cancel_causes_stop_not_complete() -> None:
    controller = AbortController()
    attached = SimpleAttached(controller.signal)
    gate: asyncio.Future[int] = None  # type: ignore[assignment]

    async def scenario() -> Any:
        nonlocal gate
        loop = asyncio.get_running_loop()
        gate = loop.create_future()

        class GateLogic:
            def get_initial_snapshot(self, actor_scope: Any, input: Any) -> dict[str, Any]:
                return {"status": "active", "input": input}

            def start(self, state: dict[str, Any], scope: Any) -> None:
                actor = scope.self
                async def wait_gate() -> None:
                    v = await gate
                    if actor.get_snapshot()["status"] == "active":
                        actor.send({"type": "done", "value": v})
                loop.create_task(wait_gate())

            def transition(self, state: dict[str, Any], event: dict[str, Any], scope: Any) -> dict[str, Any]:
                if event["type"] == "done":
                    return {**state, "status": "done", "output": event["value"]}
                if event["type"] == "xstate.stop":
                    return {**state, "status": "stopped"}
                return state

        mapper_calls: list[Any] = []
        elem = XStateWorkflowElement(
            GateLogic(),
            lambda out: mapper_calls.append(out) or {"status": "COMPLETE", "value": out},
        )
        task = asyncio.ensure_future(elem.run_actor("input", attached, lambda snap: {"status": snap["status"]}))
        await _drain(3)
        assert not task.done()

        # 先 abort 取消：立即以 WORKFLOW_STOPPED 结算
        controller.abort()
        result = await asyncio.wait_for(task, timeout=2)
        assert result == STOP
        assert result["status"] != "COMPLETE"
        assert mapper_calls == []
        assert attached.stop_calls == [True]  # finish 中 attached.stop(result.status !== 'COMPLETE') 仅一次

        # 信号监听已移除：之后完成 gate、重复 abort 都不再触发回调或改变结果
        gate.set_result(42)
        await _drain(8)
        controller.abort()
        assert task.result() == STOP
        assert mapper_calls == []
        assert attached.stop_calls == [True]
        assert attached.project_ids  # 至少投影过一次快照
        assert len(set(attached.project_ids)) == 1  # 同一元素每次投影都用同一个 definitionId
        return result

    outcome = asyncio.run(scenario())
    assert outcome == STOP


def test_completion_wins_before_cancel_and_same_turn_resolve_then_abort_stops() -> None:
    # 1) 完成先发生并结算后，再 abort 不改写 COMPLETE
    controller1 = AbortController()
    attached1 = SimpleAttached(controller1.signal)
    gate_holder: list[asyncio.Future[Any]] = []

    class GateLogic:
        def __init__(self) -> None:
            self.fut: asyncio.Future[Any] | None = None

        def get_initial_snapshot(self, actor_scope: Any, input: Any) -> dict[str, Any]:
            return {"status": "active", "input": input}

        def start(self, state: dict[str, Any], scope: Any) -> None:
            loop = asyncio.get_running_loop()
            self.fut = loop.create_future()
            gate_holder.append(self.fut)
            actor = scope.self
            async def wait_gate() -> None:
                v = await self.fut  # type: ignore[union-attr]
                if actor.get_snapshot()["status"] == "active":
                    actor.send({"type": "done", "value": v})
            loop.create_task(wait_gate())

        def transition(self, state: dict[str, Any], event: dict[str, Any], scope: Any) -> dict[str, Any]:
            if event["type"] == "done":
                return {**state, "status": "done", "output": event["value"]}
            if event["type"] == "xstate.stop":
                return {**state, "status": "stopped"}
            return state

    logic1 = GateLogic()
    calls1: list[Any] = []
    elem1 = XStateWorkflowElement(logic1, lambda out: calls1.append(out) or {"status": "COMPLETE", "value": out})

    async def complete_then_cancel() -> Any:
        task = asyncio.ensure_future(elem1.run_actor(1, attached1, lambda s: {"status": s["status"]}))
        await _drain(3)
        gate_holder[0].set_result("done-value")
        result = await asyncio.wait_for(task, timeout=2)
        controller1.abort()
        await _drain(5)
        assert task.result() == result
        assert attached1.stop_calls == [False]  # COMPLETE -> cancel=False 只调一次
        return result

    r1 = asyncio.run(complete_then_cancel())
    assert r1 == {"status": "COMPLETE", "value": "done-value"}
    assert calls1 == ["done-value"]

    # 2) 同一同步 turn 内先 resolve 后 abort：Promise/Future 完成是微任务，abort 同步监听先结算 STOP
    controller2 = AbortController()
    attached2 = SimpleAttached(controller2.signal)
    logic2 = GateLogic()
    gate_holder.clear()
    calls2: list[Any] = []
    elem2 = XStateWorkflowElement(logic2, lambda out: calls2.append(out) or {"status": "COMPLETE", "value": out})

    async def same_turn_resolve_then_abort() -> Any:
        task = asyncio.ensure_future(elem2.run_actor(1, attached2, lambda s: {"status": s["status"]}))
        await _drain(3)
        gate_holder[0].set_result("should-not-win")
        controller2.abort()  # 同步触发 abort 监听 -> finish(WORKFLOW_STOPPED) 先于任务微步
        result = await asyncio.wait_for(task, timeout=2)
        await _drain(8)
        assert task.result() == result
        assert attached2.stop_calls == [True]
        return result

    r2 = asyncio.run(same_turn_resolve_then_abort())
    assert r2 == STOP
    assert calls2 == []


class RootStub:
    """Structural RootWorkflowScope double (no inheritance from domain_harness classes)."""

    def __init__(self, behavior: str = "return-custom", custom_result: Any = None) -> None:
        self.behavior = behavior
        self.custom_result = custom_result
        self.borrow_calls: list[Any] = []
        self.child_scope = SimpleScope("child")
        self.attached = SimpleAttached(AbortController().signal)

    def borrow_actor_scope(self, max_projections: Any, action: Any) -> Any:
        self.borrow_calls.append(max_projections)
        if self.behavior == "raise-sync":
            raise ValueError("borrow sync secret")
        if self.behavior == "return-custom":
            async def ret_custom() -> Any:
                return self.custom_result
            return ret_custom()
        if self.behavior == "raise-async":
            async def raise_async() -> Any:
                raise KeyError("borrow async secret")
            return raise_async()
        if self.behavior == "run-action":
            return action(self.child_scope, self.attached)
        raise AssertionError(f"unknown behavior {self.behavior}")


class SimpleScope:
    def __init__(self, tag: str) -> None:
        self.tag = tag


class TypedDictOptionsLike:
    """Attribute-style options object (WorkflowActorOptions also supports mapping dict)."""

    def __init__(self, project: Any, maxProjections: int) -> None:
        self.project = project
        self.maxProjections = maxProjections


def test_root_scope_structural_protocol_checks() -> None:
    root = RootStub()
    assert isinstance(root, RootWorkflowScope)
    assert isinstance(root.attached, AttachedActorScope)
    assert isinstance(root.attached.signal, CancellationSignal)


@pytest.mark.parametrize("mp", [0, -3, 65537, None, "non-int"])
def test_run_in_does_not_precheck_max_projections_and_passes_borrow_result_through(mp: Any) -> None:
    # standard-workflow.ts:68-76 runIn 不校验 maxProjections，仅解构传给 borrow 并原样返回其结果
    custom = {"status": "WAIT", "reason": {"code": "ROOT_DECIDED", "message": "borrow chose this"}}
    root = RootStub("return-custom", custom_result=custom)
    called_input: list[Any] = []
    elem = XStateWorkflowElement({}, lambda out: {"status": "COMPLETE", "value": out})

    async def go() -> Any:
        opts = {"project": lambda snap: {"status": snap["status"]}, "maxProjections": mp}
        return await elem.run_in(lambda scope: called_input.append(scope) or 5, root, opts)

    result = run_coro(go())
    assert result is custom  # 透传借用入口结果（同一对象，不改写为 COMPLETE / FAILED）
    assert root.borrow_calls == [mp]
    assert called_input == []  # 借用入口未执行 action，因此 input 工厂未调用


def test_run_in_passes_through_root_exceptions_without_wrapping() -> None:
    elem = XStateWorkflowElement({}, lambda out: {"status": "COMPLETE", "value": out})
    opts = {"project": lambda s: {"status": s["status"]}, "maxProjections": 2}

    async def case1() -> Any:
        await elem.run_in(lambda s: 1, RootStub("raise-sync"), opts)

    with pytest.raises(ValueError, match="borrow sync secret"):
        run_coro(case1())

    async def case2() -> Any:
        await elem.run_in(lambda s: 1, RootStub("raise-async"), opts)

    with pytest.raises(KeyError, match="borrow async secret"):
        run_coro(case2())


def test_input_factory_exception_channel_not_wrapped_by_run_in() -> None:
    # 借用入口原样传播 action 异常时，input(scope) 工厂抛出的异常保持原异常通道（L2 §2）
    root = RootStub("run-action")
    machine = create_machine({"initial": "d", "states": {"d": {"type": "final"}}, "output": lambda info: 1})
    elem = XStateWorkflowElement(machine, lambda out: {"status": "COMPLETE", "value": out})

    def input_factory(scope: Any) -> Any:
        raise RuntimeError("domain input secret")

    async def go() -> Any:
        await elem.run_in(input_factory, root, {"project": lambda s: {"status": s["status"]}, "maxProjections": 2})

    with pytest.raises(RuntimeError, match="domain input secret"):
        run_coro(go())


def test_run_in_passes_child_scope_to_input_factory_and_uuid_definition_id() -> None:
    root = RootStub("run-action")

    def send_go(info: Any) -> None:
        info.actor.send({"type": "GO"})

    machine = create_machine({
        "initial": "s",
        "context": lambda inp: {"v": inp},
        "output": lambda info: info.context["v"] * 2,
        "states": {
            "s": {"entry": [send_go], "on": {"GO": [{"target": "done"}]}},
            "done": {"type": "final"},
        },
    })
    elem = XStateWorkflowElement(machine, lambda out: {"status": "COMPLETE", "value": out})

    assert re.match(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$", elem.definitionId)
    assert uuid.UUID(elem.definitionId).version == 4
    elem_other = XStateWorkflowElement(machine, lambda out: {"status": "COMPLETE", "value": out})
    assert elem.definitionId != elem_other.definitionId

    seen_scope: list[Any] = []

    def input_factory(scope: Any) -> Any:
        seen_scope.append(scope)
        return 10

    opts = TypedDictOptionsLike(lambda snap: {"status": snap["status"]}, maxProjections=4)
    result = run_coro(elem.run_in(input_factory, root, opts))
    assert seen_scope == [root.child_scope]  # 传给 input 工厂的是借用子作用域而非 root
    assert result == {"status": "COMPLETE", "value": 20}
    assert len(root.attached.project_ids) == 2  # active 与 done 两个不同快照各投影一次
    assert set(root.attached.project_ids) == {elem.definitionId}  # 同一元素所有投影使用同一 definitionId
    assert root.attached.stop_calls == [False]


def test_run_in_invalid_options_and_input_short_circuit_before_root_borrow() -> None:
    machine = create_machine({"initial": "d", "states": {"d": {"type": "final"}}})
    elem = XStateWorkflowElement(machine, lambda out: {"status": "COMPLETE", "value": out})
    proj = lambda s: {"status": s["status"]}
    async def aproj(s: Any) -> Any:
        return {"status": s["status"]}
    async def ainput(s: Any) -> int:
        return 1

    async def run_cases() -> None:
        for options in (None, UNDEFINED, {}, {"maxProjections": 2}, {"project": None, "maxProjections": 2},
                        {"project": "not-callable", "maxProjections": 2}, {"project": aproj, "maxProjections": 2},
                        0, False, float("nan")):
            root = RootStub("return-custom", custom_result={"status": "COMPLETE", "value": "should-not-run"})
            result = await elem.run_in(lambda s: 1, root, options)
            assert result == EXEC, options
            assert root.borrow_calls == []

        # options 省略（默认 UNDEFINED）
        root_missing = RootStub("return-custom")
        assert await elem.run_in(lambda s: 1, root_missing) == EXEC
        assert root_missing.borrow_calls == []

        for bad_input in (None, 123, "x", ainput, functools.partial(ainput)):
            root = RootStub("return-custom")
            result = await elem.run_in(bad_input, root, {"project": proj, "maxProjections": 2})
            assert result == EXEC
            assert root.borrow_calls == []

    run_coro(run_cases())


def test_fault_at_double_and_fake_clock_prove_causal_event_and_error_channel() -> None:
    # fault-at 在触发步记录 fault 事件再抛 Error；mapOutput 同步异常 -> EXEC，不泄漏内部消息
    ctx = Context({
        "fault": {"name": "fault-at", "step": "map", "message": "fault secret detail"},
        "clock": {"name": "fake-clock", "ticks": [100, 200]},
    })
    machine = create_machine({"initial": "d", "states": {"d": {"type": "final"}}, "output": lambda info: 11})

    def mapper(out: Any) -> Any:
        tick = ctx.doubles["clock"].now()
        ctx.doubles["fault"].fault("map")
        return {"status": "COMPLETE", "value": (out, tick)}

    elem = XStateWorkflowElement(machine, mapper)
    result = run_coro(elem.run(1))
    assert result == EXEC
    assert ctx.clock == [100]  # 假钟恰消费 1 个滴答（异常后不重试 mapper）
    # 核对双端可观察的因果事件：fault 事件先于一切完成，错误详情不进入结果
    assert len(ctx.events) == 1
    seq, name, payload = ctx.events[0]
    assert seq == 0 and name == "fault"
    assert payload == {"t": "str", "v": "map"}
    assert "fault secret detail" not in json.dumps(result)


def test_module_ast_has_no_session_reverse_import_or_subprocess_or_node() -> None:
    pkg_dir = Path(__file__).resolve().parents[3] / "python" / "src" / "domain_harness" / "actor"
    py_files = sorted(pkg_dir.glob("*.py"))
    assert len(py_files) >= 4
    forbidden = ("subprocess", "xstate", "dh_oracle", "native_workflow_composition", "native_workflow_session", "node")
    for path in py_files:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                names = [node.module or ""]
            for name in names:
                assert not any(f in name for f in forbidden), f"{path.name} forbidden import {name}"
                if isinstance(node, ast.ImportFrom) and node.level:
                    assert node.level == 1, f"{path.name} must not relative-import outside actor package: level={node.level}"


def test_project_config_has_no_warning_filters() -> None:
    pyproject = Path(__file__).resolve().parents[3] / "python" / "pyproject.toml"
    with pyproject.open("rb") as fh:
        data = tomllib.load(fh)
    ini_options = data.get("tool", {}).get("pytest", {}).get("ini_options", {})
    offenders = [key for key in ini_options if "filter" in key.lower() and "warnings" in key.lower()]
    assert not offenders, f"warning filter settings found in pytest ini_options: {offenders}"


def test_array_snapshot_projects_once_before_completion() -> None:
    snapshot = []
    seen = []

    def emit(observer):
        observer.next(snapshot)
        observer.next(snapshot)
        observer.next({"status": "done", "output": 42})

    element = XStateWorkflowElement(ScriptedActor(on_subscribe=emit), lambda out: {"status": "COMPLETE", "value": out})
    result = run_coro(element.run_actor(1, SimpleAttached(), lambda item: seen.append(item) or {}))
    assert result == {"status": "COMPLETE", "value": 42}
    assert seen == [[], {"status": "done", "output": 42}]
