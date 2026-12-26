"""原生最小状态表执行器与 Actor 运行时（Python 原生，不依赖 XState / Node）。

通知时序对齐 XState v5（``5.33.2-dh.1`` ``Actor`` 实现核对）：
- ``create_actor`` 时即计算初始快照（``get_initial_snapshot`` 在构造期执行，异常收敛为 ``status='error'``），
  但 inline 动作（非 ``assign``/``raise_event`` 内建动作）在未 ``start`` 前进入延迟队列。
- ``subscribe(observer)`` 只登记观察者，立即返回 ``unsubscribe()`` 句柄；``start()`` 时先执行初始延迟动作，
  再按 ``status`` 通知：``active``/``done`` 发 ``next(snapshot)``（``done`` 随后 ``_stop_procedure`` 再 ``complete()``），
  ``error`` 只走 ``error`` 通道（不发 ``next``），然后停止并清理观察者。
- ``start()`` 立即发出初始快照（若在 ``start`` 内已完成则发 ``done`` 快照）；``self.stop()`` / ``actor.stop()`` 排入
  ``xstate.stop`` 邮箱事件：``xstate.stop`` 本身走 ``complete()``（``complete`` 回调里 ``get_snapshot().status`` 为 ``'stopped'``
  或当前快照状态），随后 ``_stop_procedure`` + ``_complete`` 清理所有观察者。``stop()`` 后再 ``stop()`` 无副作用。
- ``_process`` 中 ``logic.transition`` 抛错转为 ``status='error'`` 快照并走 ``_error``（``error`` 通道）。
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from domain_harness.base import UNDEFINED

from ._protocol import Snapshot


class _Assign:
    """``assign`` 内建动作标记：在宏步 resolve 阶段立即合并 context（不延迟）。"""

    __slots__ = ("fn",)

    def __init__(self, fn: Callable[[ActionInfo], Mapping[str, Any]]) -> None:
        self.fn = fn


class _Raise:
    """``raise_event`` 内建动作标记：立即把事件推入内部队列，在同一宏步内消化。"""

    __slots__ = ("event",)

    def __init__(self, event: Any) -> None:
        self.event = event


def assign(spec: Mapping[str, Any] | Callable[[ActionInfo], Mapping[str, Any]]) -> _Assign:
    """声明立即生效的 context 赋值（等价 XState ``assign`` 的子集）。

    ``spec`` 可以是返回部分 context 字典的 ``ActionInfo -> Mapping`` 函数，也可以是
    ``{key: value_or_callable}`` 字典（值为 ``callable(info)`` 时按当前 ``ActionInfo`` 求值）。
    """
    if callable(spec):
        return _Assign(spec)
    entries = dict(spec)

    def compute(info: ActionInfo) -> dict[str, Any]:
        return {k: (v(info) if callable(v) else v) for k, v in entries.items()}

    return _Assign(compute)


def raise_event(event: Mapping[str, Any] | Callable[[ActionInfo], Mapping[str, Any]]) -> _Raise:
    """声明宏步内立即排入内部队列的事件（等价 XState ``raise`` 的无延迟子集）。"""
    return _Raise(event)


@dataclass(frozen=True)
class ActionInfo:
    """传给状态表动作的上下文：当前 ``context``、触发 ``event`` 与 actor 句柄 ``actor``。"""

    context: Mapping[str, Any]
    event: Any
    actor: Any


class _MailboxNode:
    __slots__ = ("value", "next")

    def __init__(self, value: Any) -> None:
        self.value = value
        self.next: _MailboxNode | None = None


class _Mailbox:
    """XState v5 ``Mailbox`` 链表语义的直接等价物（支持处理中 clear + enqueue 不递归重入）。"""

    __slots__ = ("_process", "_active", "_current", "_last")

    def __init__(self, process: Callable[[Any], None]) -> None:
        self._process = process
        self._active = False
        self._current: _MailboxNode | None = None
        self._last: _MailboxNode | None = None

    def start(self) -> None:
        self._active = True
        self._flush()

    def clear(self) -> None:
        if self._current is not None:
            self._current.next = None
            self._last = self._current

    def enqueue(self, event: Any) -> None:
        node = _MailboxNode(event)
        if self._current is not None:
            assert self._last is not None
            self._last.next = node
            self._last = node
            return
        self._current = node
        self._last = node
        if self._active:
            self._flush()

    def _flush(self) -> None:
        while self._current is not None:
            consumed = self._current
            self._process(consumed.value)
            self._current = consumed.next
        self._last = None


class _ObsEntry:
    __slots__ = ("key", "next", "error", "complete")

    def __init__(self, key: Any, next_fn: Any, error_fn: Any, complete_fn: Any) -> None:
        self.key = key
        self.next = next_fn
        self.error = error_fn
        self.complete = complete_fn


def _normalize_observer(observer: Any) -> _ObsEntry:
    if isinstance(observer, Mapping):
        return _ObsEntry(observer, observer.get("next"), observer.get("error"), observer.get("complete"))
    next_fn = getattr(observer, "next", None)
    error_fn = getattr(observer, "error", None)
    complete_fn = getattr(observer, "complete", None)
    if next_fn is None and error_fn is None and complete_fn is None and callable(observer):
        next_fn = observer
    return _ObsEntry(observer, next_fn, error_fn, complete_fn)


class _Subscription:
    __slots__ = ("_actor", "_key")

    def __init__(self, actor: NativeActor, key: Any) -> None:
        self._actor = actor
        self._key = key

    def unsubscribe(self) -> None:
        key = self._key
        self._actor._observers = [e for e in self._actor._observers if e.key is not key]


class _NativeActorScope:
    """传给 ``ActorLogic`` 的作用域实现（``self`` 属性指向底层 actor）。"""

    def __init__(self, actor: NativeActor) -> None:
        self._actor = actor

    @property
    def self(self) -> NativeActor:
        return self._actor

    def defer(self, action: Callable[[], None]) -> None:
        self._actor._deferred.append(action)

    def action_executor(self, action: Callable[[ActionInfo], Any], info: ActionInfo) -> None:
        """XState ``actionExecutor``：Running 时立即执行，否则进入延迟队列在 update 中执行。"""

        def exec_action() -> None:
            action(info)

        if self._actor._processing_status == "running":
            exec_action()
        else:
            self._actor._deferred.append(exec_action)


class NativeActor:
    """Python 原生 Actor：包装 ``ActorLogic``（``get_initial_snapshot`` / ``transition`` / 可选 ``start``）。"""

    def __init__(self, logic: Any, input: Any = UNDEFINED) -> None:
        self.logic = logic
        self._input = input
        self._snapshot: Snapshot = {"status": "active"}
        self._observers: list[_ObsEntry] = []
        self._deferred: list[Callable[[], None]] = []
        self._processing_status = "not_started"
        self._mailbox = _Mailbox(self._process)
        self._actor_scope = _NativeActorScope(self)
        self._init_state()

    def _init_state(self) -> None:
        try:
            getter = getattr(self.logic, "get_initial_snapshot", None) or getattr(self.logic, "getInitialSnapshot", None)
            if not callable(getter):
                raise TypeError(f"{type(self.logic).__name__} logic has no get_initial_snapshot")
            self._snapshot = getter(self._actor_scope, self._input)
        except Exception as exc:  # noqa: BLE001 - 对齐 XState Actor._initState 捕获全部逻辑异常
            self._snapshot = {"status": "error", "output": UNDEFINED, "error": exc}

    def subscribe(self, observer: Any) -> _Subscription:
        entry = _normalize_observer(observer)
        if self._processing_status != "stopped":
            if not any(e.key is entry.key for e in self._observers):
                self._observers.append(entry)
        else:
            st = self._snapshot.get("status")
            if st == "done" and entry.complete is not None:
                try:
                    entry.complete()
                except Exception:  # noqa: BLE001 - 观察者回调异常不外溢到 actor
                    pass
            elif st == "error" and entry.error is not None:
                try:
                    entry.error(self._snapshot.get("error"))
                except Exception:  # noqa: BLE001
                    pass
        return _Subscription(self, entry.key)

    def start(self) -> NativeActor:
        if self._processing_status == "running":
            return self
        self._processing_status = "running"
        init_event = {"type": "xstate.init", "input": self._input}
        status = self._snapshot.get("status")
        if status == "done":
            self._update(self._snapshot, init_event)
            return self
        if status == "error":
            self._error(self._snapshot.get("error"))
            return self
        start_fn = getattr(self.logic, "start", None)
        if callable(start_fn):
            try:
                start_fn(self._snapshot, self._actor_scope)
            except Exception as exc:  # noqa: BLE001 - 对齐 Actor.start 捕获 logic.start 异常
                self._snapshot = {**self._snapshot, "status": "error", "error": exc}
                self._error(exc)
                return self
        self._update(self._snapshot, init_event)
        self._mailbox.start()
        return self

    def _update(self, snapshot: Snapshot, event: Any) -> None:
        self._snapshot = snapshot
        while self._deferred:
            fn = self._deferred.pop(0)
            try:
                fn()
            except Exception as exc:  # noqa: BLE001 - 对齐 XState update 延迟动作异常转 error 快照
                self._deferred.clear()
                self._snapshot = {**snapshot, "status": "error", "error": exc}
        st = self._snapshot.get("status")
        if st in ("active", "done"):
            for entry in self._live_entries():
                if entry.next is not None:
                    try:
                        entry.next(snapshot)
                    except Exception:  # noqa: BLE001 - 对齐 XState observer.next try/catch
                        pass
            if st == "done":
                self._stop_procedure()
                self._complete()
        elif st == "error":
            self._error(self._snapshot.get("error"))

    def _live_entries(self) -> list[_ObsEntry]:
        # 模拟 JS Set 在迭代过程中删除项的语义：已被退订的 entry 跳过。
        return [e for e in list(self._observers) if any(cur is e for cur in self._observers)]

    def _process(self, event: Any) -> None:
        try:
            next_state = self.logic.transition(self._snapshot, event, self._actor_scope)
        except Exception as exc:  # noqa: BLE001 - 对齐 Actor._process 捕获 transition 异常
            self._snapshot = {**self._snapshot, "status": "error", "error": exc}
            self._error(exc)
            return
        self._update(next_state, event)
        ev_type = event.get("type") if isinstance(event, Mapping) else getattr(event, "type", None)
        if ev_type == "xstate.stop":
            self._stop_procedure()
            self._complete()

    def _complete(self) -> None:
        for entry in self._live_entries():
            if entry.complete is not None:
                try:
                    entry.complete()
                except Exception:  # noqa: BLE001
                    pass
        self._observers.clear()

    def _report_error(self, err: Any) -> None:
        for entry in self._live_entries():
            if entry.error is not None:
                try:
                    entry.error(err)
                except Exception:  # noqa: BLE001
                    pass
        self._observers.clear()

    def _error(self, err: Any) -> None:
        self._stop_procedure()
        self._report_error(err)

    def _stop_procedure(self) -> NativeActor:
        if self._processing_status != "running":
            return self
        self._mailbox.clear()
        self._mailbox = _Mailbox(self._process)
        self._processing_status = "stopped"
        return self

    def stop(self) -> NativeActor:
        return self._stop()

    def _stop(self) -> NativeActor:
        if self._processing_status == "stopped":
            return self
        self._mailbox.clear()
        if self._processing_status == "not_started":
            self._processing_status = "stopped"
            return self
        self._mailbox.enqueue({"type": "xstate.stop"})
        return self

    def send(self, event: Any) -> None:
        """向运行中的 actor 投递事件对象（对齐 XState ``send`` -> ``_send`` -> 邮箱入队）。"""
        if self._processing_status == "stopped":
            return
        self._mailbox.enqueue(event)

    def get_snapshot(self) -> Snapshot:
        return self._snapshot


def _as_transition_list(raw: Any) -> list[dict[str, Any]]:
    if raw is None:
        return []
    items = raw if isinstance(raw, list) else [raw]
    out: list[dict[str, Any]] = []
    for item in items:
        if isinstance(item, str):
            out.append({"target": item, "guard": None, "actions": []})
        elif isinstance(item, Mapping):
            target = item.get("target")
            out.append({
                "target": target if isinstance(target, str) and target else None,
                "guard": item.get("guard"),
                "actions": list(item.get("actions") or []),
            })
        else:
            raise TypeError(f"Invalid transition spec: {type(item).__name__}")
    return out


class StateMachine:
    """最小原生状态表逻辑（扁平状态、事件迁移、entry/exit、always、内部 raise、done 输出、error、stop）。"""

    def __init__(self, config: Mapping[str, Any]) -> None:
        self.config = dict(config)
        self.id = str(config.get("id") or "(machine)")
        self.initial = str(config["initial"])
        raw_states = config.get("states") or {}
        if self.initial not in raw_states:
            raise ValueError(f"Initial state {self.initial!r} not found in machine states")
        self._states: dict[str, dict[str, Any]] = {}
        for name, raw in raw_states.items():
            node = dict(raw)
            node["entry"] = list(node.get("entry") or [])
            node["exit"] = list(node.get("exit") or [])
            on_map = node.get("on") or {}
            node["on"] = {str(k): _as_transition_list(v) for k, v in on_map.items()}
            node["always"] = _as_transition_list(node.get("always"))
            self._states[str(name)] = node
        self._context_spec = config.get("context")
        self._has_machine_output = "output" in config
        self._output_spec = config.get("output")

    def _eval_output(self, spec: Any, info: ActionInfo) -> Any:
        return spec(info) if callable(spec) else spec

    def _run_actions(
        self,
        actions: list[Any],
        cur_context: dict[str, Any],
        event: Any,
        actor_scope: Any,
        internal_queue: list[Any],
    ) -> dict[str, Any]:
        actor = actor_scope.self
        for action in actions:
            if isinstance(action, _Assign):
                updates = action.fn(ActionInfo(cur_context, event, actor))
                cur_context = {**cur_context, **dict(updates)}
            elif isinstance(action, _Raise):
                ev = action.event(ActionInfo(cur_context, event, actor)) if callable(action.event) else action.event
                internal_queue.append(ev)
            elif callable(action):
                info = ActionInfo(cur_context, event, actor)
                if hasattr(actor_scope, "action_executor"):
                    actor_scope.action_executor(action, info)
                elif actor is not None and getattr(actor, "_processing_status", None) == "running":
                    action(info)
                else:
                    actor_scope.defer(lambda a=action, i=info: a(i))
            else:
                raise TypeError(f"Machine action must be callable or assign/raise_event, got {type(action).__name__}")
        return cur_context

    def _guard_ok(self, tr: dict[str, Any], snap: Mapping[str, Any], event: Any, actor: Any) -> bool:
        guard = tr.get("guard")
        if guard is None:
            return True
        return bool(guard(ActionInfo(snap.get("context", {}), event, actor)))

    def _select_transitions(self, state: str, event: Any, snap: Mapping[str, Any], actor_scope: Any) -> list[dict[str, Any]]:
        ev_type = event.get("type") if isinstance(event, Mapping) else getattr(event, "type", None)
        candidates = self._states[state]["on"].get(ev_type) or self._states[state]["on"].get("*") or []
        actor = actor_scope.self
        for tr in candidates:
            if self._guard_ok(tr, snap, event, actor):
                return [tr]
        return []

    def _microstep(
        self,
        snap: Snapshot,
        trs: list[dict[str, Any]],
        event: Any,
        actor_scope: Any,
        internal_queue: list[Any],
        *,
        is_initial: bool,
    ) -> Snapshot:
        if not trs and not is_initial:
            return snap
        actor = actor_scope.self
        cur_context = dict(snap.get("context") or {})
        tr = trs[0] if trs else {"target": self.initial, "actions": []}
        cur_state = str(snap["value"])
        target = tr.get("target")
        if is_initial and not target:
            target = self.initial
        has_target = isinstance(target, str) and target != ""
        if has_target and not is_initial:
            cur_context = self._run_actions(self._states[cur_state]["exit"], cur_context, event, actor_scope, internal_queue)
        cur_context = self._run_actions(tr.get("actions") or [], cur_context, event, actor_scope, internal_queue)
        next_state_name = target if has_target else cur_state
        if has_target:
            cur_context = self._run_actions(self._states[next_state_name]["entry"], cur_context, event, actor_scope, internal_queue)
        node = self._states.get(next_state_name, {})
        if has_target and node.get("type") == "final":
            final_out = self._eval_output(node["output"], ActionInfo(cur_context, event, actor)) if "output" in node else UNDEFINED
            done_event = {"type": f"xstate.done.state.{self.id}.{next_state_name}", "output": final_out}
            out = self._eval_output(self._output_spec, ActionInfo(cur_context, done_event, actor)) if self._has_machine_output else UNDEFINED
            status = "done"
        else:
            status = snap.get("status", "active") if is_initial else "active"
            out = snap.get("output", UNDEFINED)
        return {
            **snap,
            "value": next_state_name,
            "context": cur_context,
            "status": status,
            "output": out,
        }

    def _macrostep_loop(
        self,
        next_snap: Snapshot,
        event: Any,
        actor_scope: Any,
        internal_queue: list[Any],
    ) -> Snapshot:
        should_select_eventless = True
        iterations = 0
        while next_snap.get("status") == "active":
            iterations += 1
            if iterations > 10000:
                raise RuntimeError("Infinite loop detected: machine exceeded macrostep maxIterations")
            cur_state = str(next_snap["value"])
            enabled: list[dict[str, Any]] = []
            if should_select_eventless:
                for tr in self._states[cur_state]["always"]:
                    if self._guard_ok(tr, next_snap, event, actor_scope.self):
                        enabled = [tr]
                        break
            previous_snapshot = next_snap if enabled else None
            step_event = event
            if not enabled:
                if not internal_queue:
                    break
                next_event = internal_queue.pop(0)
                step_event = next_event
                enabled = self._select_transitions(cur_state, next_event, next_snap, actor_scope)
            next_snap = self._microstep(next_snap, enabled, step_event, actor_scope, internal_queue, is_initial=False)
            should_select_eventless = next_snap is not previous_snapshot
        return next_snap

    def get_initial_snapshot(self, actor_scope: Any, input: Any) -> Snapshot:
        init_event = {"type": "xstate.init", "input": input}
        context = self._context_spec(input) if callable(self._context_spec) else copy.deepcopy(self._context_spec or {})
        internal_queue: list[Any] = []
        snapshot: Snapshot = {
            "status": "active",
            "value": self.initial,
            "context": context,
            "input": input,
            "output": UNDEFINED,
            "error": None,
        }
        try:
            # 初始迁移直接进入 initial 状态并执行其 entry（与 XState initialMicrostep 顺序一致）。
            cur_context = self._run_actions(self._states[self.initial]["entry"], dict(context), init_event, actor_scope, internal_queue)
            snap = {**snapshot, "context": cur_context}
            node = self._states[self.initial]
            if node.get("type") == "final":
                actor = actor_scope.self
                final_out = self._eval_output(node["output"], ActionInfo(cur_context, init_event, actor)) if "output" in node else UNDEFINED
                done_event = {"type": f"xstate.done.state.{self.id}.{self.initial}", "output": final_out}
                out = self._eval_output(self._output_spec, ActionInfo(cur_context, done_event, actor)) if self._has_machine_output else UNDEFINED
                snap = {**snap, "status": "done", "output": out}
            return self._macrostep_loop(snap, init_event, actor_scope, internal_queue)
        except Exception as exc:  # noqa: BLE001 - 对齐 StateMachine.getInitialSnapshot 内部捕获
            return {**snapshot, "status": "error", "error": exc}

    def start(self, snapshot: Snapshot, actor_scope: Any) -> None:
        """扁平状态表无子 actor 需要启动（对齐 XState ``StateMachine.start`` 只启动 children）。"""
        return None

    def transition(self, snapshot: Snapshot, event: Any, actor_scope: Any) -> Snapshot:
        ev_type = event.get("type") if isinstance(event, Mapping) else getattr(event, "type", None)
        if ev_type == "xstate.stop":
            return {**snapshot, "status": "stopped"}
        if snapshot.get("status") != "active":
            return snapshot
        internal_queue: list[Any] = []
        cur_state = str(snapshot["value"])
        trs = self._select_transitions(cur_state, event, snapshot, actor_scope)
        next_snap = self._microstep(snapshot, trs, event, actor_scope, internal_queue, is_initial=False)
        return self._macrostep_loop(next_snap, event, actor_scope, internal_queue)


def create_machine(config: Mapping[str, Any]) -> StateMachine:
    """从状态表配置创建原生状态机逻辑（交给 ``create_actor`` 或 ``XStateWorkflowElement`` 消费）。

    配置键：``id``（可选）、``initial``、``states``（每状态可含 ``type='final'``、``entry``、``exit``、``on``、
    ``always``、``output``）、可选 ``context``（dict 或 ``input -> dict``）与 ``output``（值或 ``ActionInfo -> value``）。
    动作为 ``Callable[[ActionInfo], None]``、``assign(...)`` 或 ``raise_event(...)``；迁移可写目标字符串或
    ``{"target": ..., "guard": ..., "actions": [...]}``，``target`` 为空表示不离开当前状态的内部迁移。
    """
    return StateMachine(config)


def _is_actor_handle(obj: Any) -> bool:
    return all(callable(getattr(obj, m, None)) for m in ("start", "stop", "get_snapshot", "subscribe"))


def create_actor(logic: Any, input: Any = UNDEFINED) -> Any:
    """创建原生 actor（对应 XState ``createActor(logic, { input })``）。

    - ``logic`` 为 ``ActorLogic``（含 ``get_initial_snapshot`` / ``getInitialSnapshot``）时包装为 :class:`NativeActor`；
      ``get_initial_snapshot`` 的同步抛错与 XState 一样收敛为 ``status='error'`` 初始快照（不会从构造器抛出）。
    - ``logic`` 已是原生 ``Actor`` 句柄（有 ``start``/``stop``/``get_snapshot``/``subscribe``）时直接使用。
    - ``logic`` 为可调用工厂时以 ``input`` 调用取得 actor 句柄或 ActorLogic；工厂同步抛错向外传播，
      由 ``XStateWorkflowElement`` 外层 ``try`` 收敛为 ``FAILED``（``WORKFLOW_EXECUTION_FAILED``）。
    """
    getter = getattr(logic, "get_initial_snapshot", None) or getattr(logic, "getInitialSnapshot", None)
    if callable(getter):
        return NativeActor(logic, input=input)
    if _is_actor_handle(logic):
        return logic
    if callable(logic):
        produced = logic(input)
        if _is_actor_handle(produced):
            return produced
        return NativeActor(produced, input=input)
    return NativeActor(logic, input=input)


__all__ = [
    "ActionInfo",
    "NativeActor",
    "StateMachine",
    "assign",
    "create_actor",
    "create_machine",
    "raise_event",
]
