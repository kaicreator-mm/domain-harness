"""标准工作流终态与 Actor 元素（W01 · Issue #1966 · 移植 ``standard-workflow.ts``）。

公开 API（API.tsv W01 三项）：
- ``StandardWorkflowOutcome``：六态判别联合（``TypedDict`` 联合，字段名 ``status``/``value``/``reason`` 保持原样）。
- ``WorkflowElement``：抽象基类（``abc.ABC`` + ``abstract async def run(input)``，不可直接实例化）。
- ``XStateWorkflowElement(logic, map_output)``：``run(input)`` 与 ``run_in(input, root, options)`` 均返回 awaitable；
  所有执行/停止/取消失败都以 resolve 出的 ``FAILED`` 结果表达，不抛异常（``run_in`` 的借用入口自身异常除外，
  借用入口结果与异常按源码原样透传）。

本模块定义的非根导出原生协议与工具（供 W02 及后续任务复用）：
- ``Actor`` / ``Observer`` / ``Subscription`` / ``ActorLogic`` / ``Snapshot``：actor 协议。
  ``actor`` 至少有 ``start()``、``stop()``、``get_snapshot()``、``subscribe(observer) -> 句柄(unsubscribe())``；
  observer 提供 ``next(snapshot)`` / ``error(error)`` / ``complete()``；快照为含 ``status`` 的 dict。
- ``create_machine`` / ``StateMachine`` / ``create_actor`` / ``NativeActor``：最小原生状态表与 actor 执行器，
  通知时序对齐 XState v5（先订阅后启动；初始快照立即发出；``done`` 先发 ``next`` 再 ``complete``；``error`` 快照
  只经 ``error`` 通道；``stop`` 经 ``complete`` 且快照为 ``stopped``；重复 ``stop`` 无副作用）。
- ``CancellationSignal``（``aborted``、``add_event_listener`` / ``remove_event_listener``）与原生 ``AbortController`` / ``AbortSignal``。
- ``WorkflowActorOptions``（``project``、``maxProjections`` 字段名保持 TS 原样）、``AttachedActorScope``、``RootWorkflowScope``。

W02 对接说明（``run_in`` 不反向导入会话 / ``native_workflow_composition``）：
W02 的 ``NativeWorkflowContext`` 以结构类型满足 :class:`~domain_harness.actor.RootWorkflowScope` 即可：
在对象上实现 ``borrow_actor_scope(max_projections, action)``（也接受 ``borrowActorScope`` 别名），完整行为合同见
``RootWorkflowScope`` docstring 与 ``AttachedActorScope``（``signal`` / ``input(factory)`` / ``project(definition_id, callback)``
/ ``map(callback)`` / ``stop(cancel)``）。``run_in`` 自己只做源码 ``standard-workflow.ts:68-70`` 的检查（``options``
缺失/假值、``input`` 或 ``project`` 非可调用、二者任一为 async 函数 -> resolve ``FAILED`` / ``WORKFLOW_EXECUTION_FAILED``），
其余 ``maxProjections`` 1..65536 校验（``WORKFLOW_INVALID_LIMIT`` / ``Managed workflow did not complete``）、借用准入、
预算/事件票据与关闭均由根作用域的借用入口实现，``run_in`` 透传其结果与异常，不把这些通道包装成六态。
"""
from __future__ import annotations

import abc
import asyncio
import inspect
import math
import uuid
from collections.abc import Mapping
from typing import Any, Awaitable, Callable, Generic, TypeVar

from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_undefined

from ._machine import create_actor
from ._outcome import (
    WORKFLOW_EXECUTION_FAILED,
    WORKFLOW_STOPPED,
    StandardWorkflowOutcome,
    workflow_failure,
)

InputT = TypeVar("InputT")
OutputT = TypeVar("OutputT")
LogicT = TypeVar("LogicT")


class WorkflowElement(abc.ABC, Generic[InputT, OutputT]):
    """应用级可复用 Workflow Element 抽象基类（不可直接实例化）。"""

    @abc.abstractmethod
    async def run(self, input: InputT) -> StandardWorkflowOutcome[OutputT]:
        """执行业务逻辑并 resolve 出六态结果。"""
        ...


def _is_async_fn(fn: Any) -> bool:
    return inspect.iscoroutinefunction(fn)


def _js_falsy(value: Any) -> bool:
    """与 JS ``!value`` 对 options 的真值判定一致（空 dict / 空 list 在 JS 中为真值）。"""
    if value is None or is_undefined(value):
        return True
    if isinstance(value, bool):
        return not value
    if isinstance(value, (int, float)):
        return value == 0 or (isinstance(value, float) and math.isnan(value))
    if isinstance(value, str):
        return len(value) == 0
    return False


def _opt_get(options: Any, key: str) -> Any:
    if isinstance(options, Mapping):
        return options.get(key)
    try:
        return getattr(options, key, None)
    except Exception:  # noqa: BLE001
        return None


def _swallow_future_exception(fut: asyncio.Future[Any]) -> None:
    if fut.cancelled():
        return
    try:
        fut.exception()
    except BaseException:  # noqa: BLE001 - 仅消费异常避免未检索告警
        pass


def _observe_rejection_only(value: Any) -> None:
    """只观察 awaitable 的拒绝/异常（对应 ``Promise.prototype.then.call(p, undefined, () => undefined)``）。"""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        if inspect.iscoroutine(value):
            value.close()
        return
    if asyncio.isfuture(value):
        value.add_done_callback(_swallow_future_exception)
        return

    async def _drain() -> None:
        try:
            await value
        except BaseException:  # noqa: BLE001 - 异步 mapper 的拒绝不影响已结算结果
            pass

    task = loop.create_task(_drain())
    task.add_done_callback(_swallow_future_exception)


def _signal_aborted(signal: Any) -> bool:
    return bool(getattr(signal, "aborted", False))


def _add_abort_listener(signal: Any, listener: Callable[..., None]) -> None:
    add = getattr(signal, "add_event_listener", None)
    if callable(add):
        add("abort", listener, once=True)
    else:
        signal.addEventListener("abort", listener, {"once": True})


def _remove_abort_listener(signal: Any, listener: Callable[..., None]) -> None:
    remove = getattr(signal, "remove_event_listener", None)
    if callable(remove):
        remove("abort", listener)
    else:
        signal.removeEventListener("abort", listener)


class _WorkflowObserver:
    __slots__ = ("_next_fn", "_error_fn", "_complete_fn")

    def __init__(self, next_fn: Callable[[Any], None], error_fn: Callable[[Any], None], complete_fn: Callable[[], None]) -> None:
        self._next_fn = next_fn
        self._error_fn = error_fn
        self._complete_fn = complete_fn

    def next(self, snapshot: Any) -> None:
        self._next_fn(snapshot)

    def error(self, error: Any = None) -> None:
        self._error_fn(error)

    def complete(self) -> None:
        self._complete_fn()


class XStateWorkflowElement(WorkflowElement[Any, OutputT], Generic[LogicT, OutputT]):
    """原生 Actor 协议的 ``WorkflowElement`` 实现（构造签名 ``(logic, map_output)``，保留映射名）。"""

    def __init__(
        self,
        logic: LogicT,
        map_output: Callable[[Any], StandardWorkflowOutcome[OutputT]],
    ) -> None:
        self._logic = logic
        self._map_output = map_output
        self.definitionId = str(uuid.uuid4())

    def _failed(self, code: str) -> Any:
        return workflow_failure(code)  # type: ignore[arg-type]

    async def run(self, input: Any) -> StandardWorkflowOutcome[OutputT]:
        return await self._run_actor(input)

    async def run_in(
        self,
        input: Any,
        root: Any,
        options: Any = UNDEFINED,
    ) -> StandardWorkflowOutcome[OutputT]:
        """使用既有根任务借用作用域执行（合同见模块 docstring 与 :class:`RootWorkflowScope`）。"""
        project_fn = _opt_get(options, "project") if options is not None and not is_undefined(options) else None
        max_projections = _opt_get(options, "maxProjections") if options is not None and not is_undefined(options) else None
        if (
            _js_falsy(options)
            or not callable(input)
            or project_fn is None
            or not callable(project_fn)
            or _is_async_fn(input)
            or _is_async_fn(project_fn)
        ):
            return self._failed(WORKFLOW_EXECUTION_FAILED)

        async def action(scope: Any, attached: Any) -> StandardWorkflowOutcome[OutputT]:
            actual_input = attached.input(lambda: input(scope))
            return await self._run_actor(actual_input, attached, project_fn)

        borrow = getattr(root, "borrow_actor_scope", None)
        if not callable(borrow):
            borrow = getattr(root, "borrowActorScope", None)
        result = borrow(max_projections, action)
        if inspect.isawaitable(result):
            return await result
        return result

    async def run_actor(
        self,
        input: Any,
        attached: Any = None,
        project: Callable[[Any], Any] | None = None,
    ) -> StandardWorkflowOutcome[OutputT]:
        """``_run_actor`` 的非下划线入口（便于测试与借用层内部调用；非 API.tsv 导出成员）。"""
        return await self._run_actor(input, attached, project)

    async def _run_actor(
        self,
        input: Any,
        attached: Any = None,
        project: Callable[[Any], Any] | None = None,
    ) -> StandardWorkflowOutcome[OutputT]:
        try:
            actor = create_actor(self._logic, input=input)
        except Exception:  # noqa: BLE001 - 对应 TS 外层 createActor try/catch
            return self._failed(WORKFLOW_EXECUTION_FAILED)

        loop = asyncio.get_running_loop()
        done_future: asyncio.Future[Any] = loop.create_future()
        state: dict[str, Any] = {
            "settled": False,
            "subscription": None,
            "last_snapshot": None,
            "has_snapshot": False,
        }

        def finish(result: Any) -> None:
            if state["settled"]:
                return
            state["settled"] = True
            if attached is not None:
                signal = attached.signal
                _remove_abort_listener(signal, aborted)
                status = result.get("status") if isinstance(result, Mapping) else getattr(result, "status", None)
                attached.stop(status != "COMPLETE")
            subscription = state["subscription"]
            if subscription is not None:
                subscription.unsubscribe()
            try:
                actor.stop()
            except Exception:  # noqa: BLE001 - 受控成功不掩盖 stop 故障；非成功终态保持
                if attached is not None:
                    cur_status = result.get("status") if isinstance(result, Mapping) else getattr(result, "status", None)
                    if cur_status == "COMPLETE":
                        result = self._failed(WORKFLOW_EXECUTION_FAILED)
            if not done_future.done():
                done_future.set_result(result)

        def observe(snapshot: Any) -> None:
            if state["settled"] or not isinstance(snapshot, (Mapping, list)):
                return
            if attached is not None and project is not None:
                if state["has_snapshot"] and snapshot is state["last_snapshot"]:
                    return
                state["has_snapshot"] = True
                state["last_snapshot"] = snapshot
                if not attached.project(self.definitionId, lambda: project(snapshot)):
                    finish(self._failed(WORKFLOW_EXECUTION_FAILED))
                    return
            if not isinstance(snapshot, Mapping):
                return
            status = snapshot.get("status")
            if status == "done":
                try:
                    if _is_async_fn(self._map_output):
                        finish(self._failed(WORKFLOW_EXECUTION_FAILED))
                        return
                    if attached is not None:
                        mapped = attached.map(lambda: self._map_output(snapshot.get("output", UNDEFINED)))
                    else:
                        mapped = self._map_output(snapshot.get("output", UNDEFINED))
                    if inspect.isawaitable(mapped):
                        _observe_rejection_only(mapped)
                        finish(self._failed(WORKFLOW_EXECUTION_FAILED))
                        return
                    finish(mapped)
                except Exception:  # noqa: BLE001 - 对齐 observe 内 try/catch
                    finish(self._failed(WORKFLOW_EXECUTION_FAILED))
            elif status == "error":
                finish(self._failed(WORKFLOW_EXECUTION_FAILED))
            elif status == "stopped":
                finish(self._failed(WORKFLOW_STOPPED))

        def aborted(*_args: Any) -> None:
            finish(self._failed(WORKFLOW_STOPPED))

        def on_error(_error: Any = None) -> None:
            if attached is not None:
                observe(actor.get_snapshot())
            finish(self._failed(WORKFLOW_EXECUTION_FAILED))

        def on_complete() -> None:
            observe(actor.get_snapshot())
            if not state["settled"]:
                finish(self._failed(WORKFLOW_STOPPED))

        try:
            signal = attached.signal if attached is not None else None
            if signal is not None and _signal_aborted(signal):
                aborted()
            else:
                if signal is not None:
                    _add_abort_listener(signal, aborted)
                subscription = actor.subscribe(_WorkflowObserver(observe, on_error, on_complete))
                state["subscription"] = subscription
                if state["settled"]:
                    subscription.unsubscribe()
                else:
                    actor.start()
                    observe(actor.get_snapshot())
        except Exception:  # noqa: BLE001 - 对应 standard-workflow.ts:165-167 catch
            finish(self._failed(WORKFLOW_EXECUTION_FAILED))

        return await done_future


__all__ = ["WorkflowElement", "XStateWorkflowElement"]
