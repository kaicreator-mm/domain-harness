"""``domain_harness.actor`` 公开与原生协议类型样例（``typing.assert_type`` + 运行时结构自检）。

方法名蛇形、字段名与 TS 一致；不引入 mypy/pyright 额外依赖，pytest 同时执行函数与 AST 检查。
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Literal, TypedDict, assert_type

from domain_harness.actor import (
    AbortController,
    Actor,
    AttachedActorScope,
    CancellationSignal,
    RootWorkflowScope,
    Snapshot,
    StandardWorkflowOutcome,
    StateMachine,
    WorkflowActorOptions,
    WorkflowComplete,
    WorkflowElement,
    WorkflowNonComplete,
    WorkflowReason,
    XStateWorkflowElement,
    create_actor,
    create_machine,
)


class _MyOutcome(TypedDict):
    status: Literal["COMPLETE"]
    value: int


def check_typing_samples() -> int:
    complete: WorkflowComplete[int] = {"status": "COMPLETE", "value": 1}
    reason: WorkflowReason = {"code": "WAIT_MORE", "message": "waiting"}
    waiting: WorkflowNonComplete = {"status": "WAIT", "reason": reason}
    assert_type(complete, WorkflowComplete[int])
    assert_type(complete["status"], Literal["COMPLETE"])
    assert_type(complete["value"], int)
    assert_type(reason["code"], str)
    assert_type(waiting["status"], Literal["REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"])
    union_value: StandardWorkflowOutcome[int] = complete
    union_other: StandardWorkflowOutcome[int] = waiting
    assert_type(union_value["status"], Literal["COMPLETE"])
    assert_type(union_other["status"], Literal["REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"])

    class MyElement(WorkflowElement[str, int]):
        async def run(self, input: str) -> StandardWorkflowOutcome[int]:
            return {"status": "COMPLETE", "value": len(input)}

    elem_base: WorkflowElement[str, int] = MyElement()
    coro = elem_base.run("abcd")
    assert_type(coro, Awaitable[StandardWorkflowOutcome[int]])

    machine: StateMachine = create_machine({
        "initial": "start",
        "states": {"start": {"type": "final"}},
    })
    assert_type(machine, StateMachine)
    mapper: Callable[[int], StandardWorkflowOutcome[int]] = lambda out: {"status": "COMPLETE", "value": out}
    elem: XStateWorkflowElement[StateMachine, int] = XStateWorkflowElement(machine, mapper)
    assert_type(elem, XStateWorkflowElement[StateMachine, int])
    elem_coro = elem.run(1)
    assert_type(elem_coro, Awaitable[StandardWorkflowOutcome[int]])

    def factory(scope: Any) -> int:
        return 1

    def proj(snap: Snapshot) -> Any:
        return {"status": snap["status"]}

    options: WorkflowActorOptions = {"project": proj, "maxProjections": 4}
    assert_type(options["maxProjections"], int)
    assert_type(options["project"], Callable[[Any], Any])
    root: RootWorkflowScope | None = None
    attached: AttachedActorScope | None = None
    assert_type(root, RootWorkflowScope | None)
    assert_type(attached, AttachedActorScope | None)

    signal: CancellationSignal = AbortController().signal
    assert_type(signal.aborted, bool)
    native_actor: Actor = create_actor(machine, input=None)
    assert_type(native_actor.get_snapshot()["status"], Literal["active", "done", "error", "stopped"])

    samples = [
        complete, reason, waiting, union_value, union_other, coro, machine, elem, options,
        root, attached, signal, native_actor, _MyOutcome,
    ]
    coro.close()
    elem_coro.close()
    return len(samples)
