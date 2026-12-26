"""Native Actor protocol, state-table executor, and XState v5 notification timing tests.

Expectations here are derived from ``standard-workflow.ts`` and custom XState v5 source
(verified by direct TS probes of custom XState ``5.33.2-dh.1`` and recorded traces), never
from Python candidate output.
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.actor import (
    AbortController,
    ActionInfo,
    CancellationSignal,
    NativeActor,
    Subscription,
    assign,
    create_actor,
    create_machine,
    raise_event,
)


class Recorder:
    def __init__(self) -> None:
        self.events: list[Any] = []

    def next(self, snapshot: dict[str, Any]) -> None:
        self.events.append(("next", snapshot["status"], snapshot.get("value")))

    def error(self, error: Any) -> None:
        self.events.append(("error", type(error).__name__))

    def complete(self) -> None:
        self.events.append(("complete",))


def test_done_notifies_next_then_complete_and_clears_observers() -> None:
    machine = create_machine({
        "initial": "done",
        "output": lambda info: info.event["output"],
        "states": {"done": {"type": "final", "output": "ready"}},
    })
    actor = create_actor(machine)
    rec = Recorder()
    sub = actor.subscribe(rec)
    assert isinstance(sub, Subscription)
    assert rec.events == []  # subscribe alone emits nothing before start

    actor.start()
    assert rec.events == [("next", "done", "done"), ("complete",)]
    assert actor.get_snapshot()["status"] == "done"

    # 自动退订 + 重复 stop 无副作用
    actor.stop()
    actor.stop()
    assert rec.events == [("next", "done", "done"), ("complete",)]

    # 已停止且快照为 done 的 actor 上再次 subscribe：XState 立即补发 complete，不发 next
    late = Recorder()
    actor.subscribe(late)
    assert late.events == [("complete",)]


def test_active_snapshot_emitted_immediately_on_start_and_start_idempotent() -> None:
    machine = create_machine({"initial": "idle", "states": {"idle": {"on": {"GO": "done"}}}})
    actor = create_actor(machine)
    rec = Recorder()
    actor.subscribe(rec)
    actor.start()
    actor.start()  # 已 Running 时 start 不重启、不重复发快照
    assert rec.events == [("next", "active", "idle")]
    assert actor.get_snapshot()["context"] == {}


def test_error_snapshot_uses_error_channel_only_not_next() -> None:
    trace: list[str] = []

    def boom(info: ActionInfo) -> None:
        raise RuntimeError("entry secret failure")

    machine = create_machine({
        "initial": "bad",
        "states": {"bad": {"entry": [boom]}},
    })
    actor = create_actor(machine)
    assert actor.get_snapshot()["status"] == "active"  # inline entry 延迟到 start 执行

    events: list[Any] = []
    actor.subscribe({
        "next": lambda s: events.append(("next", s["status"])),
        "error": lambda e: events.append(("error", str(e))),
        "complete": lambda: events.append(("complete",)),
    })
    actor.start()
    assert events == [("error", "entry secret failure")]
    assert actor.get_snapshot()["status"] == "error"

    # error 终止后 subscribe：XState Stopped 分支对 status='error' 立即回调 error
    late_errors: list[str] = []
    actor.subscribe({"error": lambda e: late_errors.append(str(e)), "next": lambda s: late_errors.append("NEXT")})
    assert late_errors == ["entry secret failure"]


def test_transition_throw_goes_to_error_and_subscription_unsubscribe_once() -> None:
    def bad_trans(info: ActionInfo) -> None:
        raise ValueError("transition failure")

    machine = create_machine({
        "initial": "s",
        "states": {"s": {"on": {"X": {"actions": [bad_trans]}}}},
    })
    actor = create_actor(machine)
    seen: list[str] = []
    sub = actor.subscribe({"next": lambda s: seen.append(f"next:{s['status']}"), "error": lambda e: seen.append(f"err:{e}")})
    actor.start()
    assert seen == ["next:active"]
    actor.send({"type": "X"})
    assert seen == ["next:active", "err:transition failure"]
    # 退订幂等
    sub.unsubscribe()
    sub.unsubscribe()
    assert seen == ["next:active", "err:transition failure"]


def test_stop_before_start_has_no_notifications_and_keeps_active_snapshot() -> None:
    trace: list[str] = []
    machine = create_machine({"initial": "a", "states": {"a": {"entry": [lambda info: trace.append("entry")]}}})
    actor = create_actor(machine)
    actor.subscribe({"next": lambda s: trace.append("next"), "complete": lambda: trace.append("complete")})
    actor.stop()
    actor.stop()
    assert trace == []
    assert actor.get_snapshot()["status"] == "active"
    actor.subscribe({"next": lambda s: trace.append("next2"), "complete": lambda: trace.append("complete2")})
    assert trace == []  # TS 探针确认：NotStarted stop 后 status 仍为 active，subscribe Stopped 分支不补发


def test_running_stop_emits_complete_without_stopped_next_and_is_idempotent() -> None:
    actor = create_actor(create_machine({"initial": "idle", "states": {"idle": {}}}))
    events: list[Any] = []
    actor.subscribe({
        "next": lambda s: events.append(("next", s["status"])),
        "complete": lambda: events.append(("complete", actor.get_snapshot()["status"])),
        "error": lambda e: events.append(("error", str(e))),
    })
    actor.start()
    actor.stop()
    actor.stop()
    assert events == [("next", "active"), ("complete", "stopped")]


def test_self_stop_in_entry_matches_xstate_order_active_next_then_complete() -> None:
    trace: list[str] = []

    def stop_self(info: ActionInfo) -> None:
        trace.append("entry")
        info.actor.stop()

    machine = create_machine({"initial": "active", "states": {"active": {"entry": [stop_self]}}})
    actor = create_actor(machine)
    actor.subscribe({
        "next": lambda s: trace.append(f"next:{s['status']}"),
        "complete": lambda: trace.append(f"complete:{actor.get_snapshot()['status']}"),
    })
    actor.start()
    assert trace == ["entry", "next:active", "complete:stopped"]


def test_reentrant_stop_and_action_order_in_transition_matches_xstate_mailbox() -> None:
    trace: list[str] = []

    def first(info: ActionInfo) -> None:
        trace.append("stop-action")
        info.actor.stop()

    def second(info: ActionInfo) -> None:
        trace.append("after-stop-action")

    machine = create_machine({
        "initial": "idle",
        "states": {"idle": {"entry": [lambda info: trace.append("entry:idle")], "on": {"STOP_NOW": {"actions": [first, second]}}}},
    })
    actor = create_actor(machine)
    actor.subscribe({
        "next": lambda s: trace.append(f"next:{s['status']}"),
        "complete": lambda: trace.append(f"complete:{actor.get_snapshot()['status']}"),
    })
    trace.append("after-subscribe")
    actor.start()
    trace.append("after-start")
    actor.send({"type": "STOP_NOW"})
    trace.append("after-send")
    actor.stop()
    trace.append("after-external-stop")
    # 与 TS createActor 探针逐项一致（含 once 订阅处理与 Mailbox 链表重入语义）
    assert trace == [
        "after-subscribe", "entry:idle", "next:active", "after-start",
        "stop-action", "after-stop-action", "next:active", "complete:stopped",
        "after-send", "after-external-stop",
    ]


def test_assign_runs_immediately_but_inline_entry_deferred_to_start() -> None:
    trace: list[str] = []
    machine = create_machine({
        "initial": "s0",
        "context": {"n": 1},
        "output": lambda info: info.context["n"],
        "states": {
            "s0": {
                "entry": [assign({"n": lambda info: info.context["n"] + 4}), lambda info: trace.append("inline-entry")],
                "on": {"GO": {"target": "fin", "actions": [assign({"n": lambda info: info.context["n"] + 10})]}},
            },
            "fin": {"type": "final"},
        },
    })
    actor = create_actor(machine, input="abc")
    assert actor.get_snapshot()["context"] == {"n": 5}
    assert trace == []

    seen: list[Any] = []
    from domain_harness.base._sentinel import is_undefined

    def out_val(s: dict[str, Any]) -> Any:
        o = s.get("output")
        return None if is_undefined(o) else o

    actor.subscribe({
        "next": lambda s: seen.append(("next", s["status"], out_val(s))),
        "complete": lambda: seen.append(("complete", actor.get_snapshot()["status"])),
    })
    actor.start()
    assert trace == ["inline-entry"]
    assert seen == [("next", "active", None)]
    actor.send({"type": "GO"})
    assert seen == [("next", "active", None), ("next", "done", 15), ("complete", "done")]


def test_macrostep_internal_raise_chain_emits_single_next_per_event() -> None:
    machine = create_machine({
        "initial": "A",
        "context": {"x": 1},
        "output": lambda info: info.context["x"],
        "states": {
            "A": {"on": {"E1": {"target": "B", "actions": [
                assign({"x": lambda info: info.context["x"] + 1}),
                raise_event({"type": "E2"}),
            ]}}},
            "B": {"on": {"E2": {"target": "C", "actions": [
                assign({"x": lambda info: info.context["x"] + 10}),
            ]}}},
            "C": {"type": "final"},
        },
    })
    actor = create_actor(machine)
    seen: list[Any] = []
    from domain_harness.base._sentinel import is_undefined

    def output_or_none(s: dict[str, Any]) -> Any:
        o = s.get("output")
        return None if is_undefined(o) else o

    actor.subscribe({
        "next": lambda s: seen.append(("next", s["status"], s.get("value"), output_or_none(s))),
        "complete": lambda: seen.append(("complete", actor.get_snapshot()["status"])),
    })
    actor.start()
    actor.send({"type": "E1"})
    assert seen == [("next", "active", "A", None), ("next", "done", "C", 12), ("complete", "done")]


def test_guards_and_targetless_internal_transition_keep_state() -> None:
    machine = create_machine({
        "initial": "s",
        "context": {"count": 0},
        "states": {
            "s": {
                "on": {
                    "INC": [
                        {"guard": lambda info: info.context["count"] >= 2, "actions": [lambda info: info.actor.get_snapshot()]},
                        {"target": "", "actions": [assign({"count": lambda info: info.context["count"] + 1})]},
                    ],
                },
            },
        },
    })
    actor = create_actor(machine)
    seen: list[str] = []
    actor.subscribe({"next": lambda s: seen.append(f"{s['value']}:{s['context']['count']}")})
    actor.start()
    actor.send({"type": "INC"})
    actor.send({"type": "INC"})
    assert actor.get_snapshot()["context"]["count"] == 2
    assert seen == ["s:0", "s:1", "s:2"]


def test_subscribe_accepts_protocol_object_and_dict_and_callable() -> None:
    actor = create_actor(create_machine({"initial": "a", "states": {"a": {}}}))
    got: list[str] = []
    sub = actor.subscribe(lambda s: got.append("fn"))  # callable -> next
    assert sub.unsubscribe() is None
    actor.subscribe({"next": lambda s: got.append("dict")})
    actor.subscribe({"next": lambda s: got.append("dict")})  # 不同 dict 对象 -> 两个观察者
    actor.start()
    assert got == ["dict", "dict"]


def test_create_actor_polymorphism_and_initial_logic_error_capture() -> None:
    # None / {} 逻辑在构造期捕获为 status='error'（与 TS createActor 探针一致），start 时走 error 通道
    for bad_logic in (None, {}):
        actor = create_actor(bad_logic, input=1)
        assert isinstance(actor, NativeActor)
        assert actor.get_snapshot()["status"] == "error"
        errs: list[Any] = []
        actor.subscribe({"error": lambda e: errs.append(e)})
        actor.start()
        assert len(errs) == 1

    machine = create_machine({"initial": "x", "states": {"x": {"type": "final"}}})
    n1 = create_actor(machine, input=10)
    assert create_actor(n1) is n1  # 已是 Actor 句柄直接返回
    n2 = create_actor(lambda inp: machine, input=11)  # 工厂形式
    assert isinstance(n2, NativeActor) and n2.get_snapshot()["input"] == 11

    def exploding_factory(inp: Any) -> Any:
        raise RuntimeError("factory exploded")

    with pytest.raises(RuntimeError, match="factory exploded"):
        create_actor(exploding_factory, input=1)


def test_abort_controller_signal_dom_semantics() -> None:
    controller = AbortController()
    signal = controller.signal
    assert isinstance(signal, CancellationSignal)
    calls: list[str] = []

    def b() -> None:
        calls.append("b")

    def a() -> None:
        calls.append("a")
        signal.remove_event_listener("abort", b)  # 派发期间移除 b -> b 不触发

    signal.add_event_listener("abort", a, once=True)
    signal.add_event_listener("abort", b, once=True)
    controller.abort()
    assert signal.aborted is True
    assert calls == ["a"]
    controller.abort()  # 重复 abort 无副作用
    assert calls == ["a"]

    # once 监听器重入 abort 也只调用一次
    once_calls: list[int] = []
    sig2 = AbortController()
    def reentrant() -> None:
        once_calls.append(1)
        sig2.abort()
    sig2.signal.add_event_listener("abort", reentrant, once=True)
    sig2.abort()
    assert once_calls == [1]


def test_asyncio_event_loop_clean_shutdown_after_native_actor_runs() -> None:
    # 非墙钟 sleep 竞态：用 asyncio 屏障驱动异步 actor 完成，确认事件循环干净退出、无未消费异常。
    loop = asyncio.new_event_loop()
    try:
        asyncio.set_event_loop(loop)
        gate: asyncio.Future[int] = loop.create_future()

        class GateLogic:
            def get_initial_snapshot(self, actor_scope: Any, input: Any) -> dict[str, Any]:
                return {"status": "active", "input": input}

            def start(self, state: dict[str, Any], scope: Any) -> None:
                actor = scope.self
                async def wait_gate() -> None:
                    val = await gate
                    if actor.get_snapshot()["status"] == "active":
                        actor.send({"type": "resolve", "value": val})
                loop.create_task(wait_gate())

            def transition(self, state: dict[str, Any], event: dict[str, Any], scope: Any) -> dict[str, Any]:
                if event["type"] == "resolve":
                    return {**state, "status": "done", "output": event["value"]}
                if event["type"] == "xstate.stop":
                    return {**state, "status": "stopped"}
                return state

        async def drive() -> dict[str, Any]:
            from domain_harness.actor import XStateWorkflowElement
            el = XStateWorkflowElement(GateLogic(), lambda out: {"status": "COMPLETE", "value": out * 2})
            task = asyncio.ensure_future(el.run(21))
            await asyncio.sleep(0)
            gate.set_result(21)
            return await asyncio.wait_for(task, timeout=5)

        result = loop.run_until_complete(drive())
        assert result == {"status": "COMPLETE", "value": 42}
        # 确认无遗留未回收异常日志任务：短暂排空回调
        loop.run_until_complete(asyncio.sleep(0))
        assert loop.is_closed() is False
    finally:
        loop.close()
