"""原生 Actor、observer、取消信号与借用作用域协议（本模块定义，非根导出）。

依据 L2 §2 与 W01 任务补充说明：JS 机器对象不移植，以 Python 原生协议承接启动、输入、快照、
终止、错误与取消语义。方法名蛇形，快照形状对齐 XState v5。
"""
from __future__ import annotations

from typing import Any, Awaitable, Callable, Literal, Mapping, Protocol, Required, TypedDict, runtime_checkable

from ._outcome import StandardWorkflowOutcome

SnapshotStatus = Literal["active", "done", "error", "stopped"]


class Snapshot(TypedDict, total=False):
    """XState v5 形状的快照：必有 ``status``，按需带 ``output`` / ``error`` / ``value`` / ``context`` / ``input``。"""

    status: Required[SnapshotStatus]
    output: Any
    error: Any
    value: Any
    context: Any
    input: Any


@runtime_checkable
class Observer(Protocol):
    """actor ``subscribe`` 接收的观察者协议（回调原样接收通知）。"""

    def next(self, snapshot: Snapshot) -> None: ...

    def error(self, error: Any) -> None: ...

    def complete(self) -> None: ...


@runtime_checkable
class Subscription(Protocol):
    """``subscribe`` 返回的可退订句柄；``unsubscribe`` 幂等。"""

    def unsubscribe(self) -> None: ...


@runtime_checkable
class Actor(Protocol):
    """``XStateWorkflowElement`` 消费的 actor 最小协议。"""

    def start(self) -> Any: ...

    def stop(self) -> Any: ...

    def get_snapshot(self) -> Snapshot: ...

    def subscribe(self, observer: Any) -> Subscription: ...


class ActorScope(Protocol):
    """actor 传给 ``ActorLogic`` 的作用域（至少提供 ``self`` 与动作执行器）。"""

    self: Any

    def defer(self, action: Callable[[], None]) -> None: ...


@runtime_checkable
class ActorLogic(Protocol):
    """可交给 ``create_actor`` 包装的原生 ActorLogic 协议（可选 ``start(snapshot, actor_scope)``）。"""

    def get_initial_snapshot(self, actor_scope: ActorScope, input: Any) -> Snapshot: ...

    def transition(self, snapshot: Snapshot, event: Mapping[str, Any], actor_scope: ActorScope) -> Snapshot: ...


@runtime_checkable
class CancellationSignal(Protocol):
    """最小取消信号协议（对齐 DOM ``AbortSignal`` 的 ``aborted`` 与一次性 abort 监听）。"""

    @property
    def aborted(self) -> bool: ...

    def add_event_listener(self, event: str, listener: Callable[[], None], *, once: bool = False) -> None: ...

    def remove_event_listener(self, event: str, listener: Callable[[], None]) -> None: ...


class AbortSignal:
    """同步派发 ``abort`` 事件的原生信号：once 监听先移除再回调，重复 abort 无副作用。"""

    def __init__(self) -> None:
        self._aborted = False
        self._listeners: dict[str, list[tuple[Callable[[], None], bool]]] = {}

    @property
    def aborted(self) -> bool:
        return self._aborted

    def add_event_listener(self, event: str, listener: Callable[[], None], *, once: bool = False) -> None:
        entries = self._listeners.setdefault(event, [])
        if any(cb is listener for cb, _ in entries):
            return
        entries.append((listener, bool(once)))

    def remove_event_listener(self, event: str, listener: Callable[[], None]) -> None:
        entries = self._listeners.get(event)
        if not entries:
            return
        self._listeners[event] = [(cb, once) for cb, once in entries if cb is not listener]

    def _abort(self) -> None:
        if self._aborted:
            return
        self._aborted = True
        for cb, once in list(self._listeners.get("abort", ())):
            current = self._listeners.get("abort", [])
            if not any(existing is cb for existing, _ in current):
                continue  # DOM EventTarget: 在派发过程中已被移除的监听不再触发
            if once:
                self.remove_event_listener("abort", cb)
            cb()


class AbortController:
    """与 ``AbortSignal`` 配套的取消控制器（对齐 DOM ``AbortController``）。"""

    def __init__(self) -> None:
        self.signal = AbortSignal()

    def abort(self) -> None:
        self.signal._abort()


class WorkflowActorOptions(TypedDict):
    """``run_in`` 的 options（字段名保持 TS 的 ``project`` / ``maxProjections``，见 workflow-managed-contract.ts:209-212）。"""

    project: Callable[[Any], Any]
    maxProjections: int


@runtime_checkable
class AttachedActorScope(Protocol):
    """``run_in`` 借用来的窄 actor 作用域（对齐 native-workflow-composition.ts:469-475 ``AttachedActorScope``）。"""

    signal: CancellationSignal

    def input(self, factory: Callable[[], Any]) -> Any: ...

    def project(self, definition_id: str, callback: Callable[[], Any]) -> bool: ...

    def map(self, callback: Callable[[], StandardWorkflowOutcome[Any]]) -> StandardWorkflowOutcome[Any]: ...

    def stop(self, cancel: bool) -> None: ...


@runtime_checkable
class RootWorkflowScope(Protocol):
    """``run_in`` 依赖的根作用域最小结构协议；W02 的 ``NativeWorkflowContext`` 以结构类型满足它。

    W02 需要在该对象上提供 ``borrow_actor_scope(max_projections, action)``（或 camelCase
    ``borrowActorScope``），语义对应 TS 模块级函数 ``borrowActorScope(root, maxProjections, action)``
    （native-workflow-composition.ts:477-521）与 ``NativeWorkflowContext.borrow``：

    - 校验 ``max_projections`` 为 JS 安全整数且 ``1 <= max_projections <= 65536``，否则 resolve
      ``{status: 'FAILED', reason: {code: 'WORKFLOW_INVALID_LIMIT', message: 'Managed workflow did not complete'}}``，
      且不调用 ``action``；借用准入失败同理返回 managedFailure（如 ``WORKFLOW_ACTOR_ADMISSION``）。
    - 以 ``max(0, root.remaining().maxDescendantDepth - 1)`` 借用子作用域，向 ``action(child_scope, attached)``
      传入子上下文与 ``AttachedActorScope``，await 其结果并原样返回；``action`` 抛出的异常按借用合同收敛
      （TS ``borrow`` 转为 ``WORKFLOW_EXECUTION_FAILED`` / ``Workflow could not complete``）或向外传播，
      ``run_in`` 本身不捕获、不改写这些结果或异常。
    - ``attached.signal``：子作用域取消信号（满足 :class:`CancellationSignal`）。
    - ``attached.input(factory)``：准入检查失败抛 ``WORKFLOW_SCOPE_CLOSED``；在重入/同步围栏内执行 ``factory``
      （禁止 async 函数与 Promise 返回值 ``WORKFLOW_ASYNC_POLICY``），失败抛 ``WORKFLOW_CURRENTNESS``。
    - ``attached.project(definition_id, callback)``：准入、投影额度与事件票据耗尽时返回 ``False`` 且不执行回调；
      扣除额度后在同步围栏内执行 ``callback`` 并做 JSON 投影（上限 ``65536 - 1024``）与 actor 观察投递；回调抛错、
      返回 Promise 或投递失败时捕获并返回 ``False``，成功投递返回 ``True``。
    - ``attached.map(callback)``：准入关闭返回 managedFailure ``WORKFLOW_SCOPE_CLOSED``；否则同步执行 ``callback``
      并用 ``snapshotOutcome`` 复制/校验六态结果外壳（非法结果转 ``WORKFLOW_INVALID_OUTCOME``），回调异常原样抛出。
    - ``attached.stop(cancel: bool)``：关闭本地准入（``stopAdmission(cancel)``），``cancel=True`` 同时中止子信号。
    """

    def borrow_actor_scope(
        self,
        max_projections: int,
        action: Callable[[Any, AttachedActorScope], Awaitable[StandardWorkflowOutcome[Any]]],
    ) -> Awaitable[StandardWorkflowOutcome[Any]]: ...


__all__ = [
    "AbortController",
    "AbortSignal",
    "Actor",
    "ActorLogic",
    "ActorScope",
    "AttachedActorScope",
    "CancellationSignal",
    "Observer",
    "RootWorkflowScope",
    "Snapshot",
    "SnapshotStatus",
    "Subscription",
    "WorkflowActorOptions",
]
