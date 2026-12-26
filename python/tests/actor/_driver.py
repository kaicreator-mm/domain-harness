"""Python mirror of ``ts/scenarios.mjs`` for W01 reference replay.

Only test double / fake scope construction lives here; the code under test is always the real
``domain_harness.actor.XStateWorkflowElement`` and ``create_machine`` / ``create_actor`` runtime.
The serialized ``plan`` inside ``ctx.doubles['plan'].plan`` is the single source of scenario data on both ends.
"""
from __future__ import annotations

import asyncio
import inspect
import json
import math
import re
from collections.abc import Mapping
from types import SimpleNamespace
from typing import Any

from dh_oracle.tagged import UNDEFINED as WIRE_UNDEFINED
from domain_harness.actor import (
    ActionInfo,
    AbortController,
    XStateWorkflowElement,
    assign,
    create_machine,
    raise_event,
)
from domain_harness.base._sentinel import is_undefined

BUILTIN_DOUBLE_NAMES = frozenset({
    "fake-clock", "fake-ids", "recording-log", "effect-counter", "cost-meter", "authz-table", "fault-at",
})

UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")


def is_uuid_v4(value: Any) -> bool:
    return isinstance(value, str) and UUID_V4.match(value) is not None


def norm_val(value: Any) -> Any:
    return None if (value is None or is_undefined(value)) else value


class ScriptError(Exception):
    """JS ``Error`` 的可编码等价物：``name='Error'``、``message=str(exc)``、无可枚举自有字段。"""

    def __init__(self, message: str, name: str = "Error") -> None:
        super().__init__(message)
        self.name = name


def make_error(message: str, name: str = "Error") -> ScriptError:
    return ScriptError(message, name)


def is_safe_int(value: Any) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return abs(value) <= 2**53 - 1
    if isinstance(value, float):
        return math.isfinite(value) and value.is_integer() and abs(value) <= 2**53 - 1
    return False


def _js_str(value: Any) -> str:
    if is_undefined(value):
        return "undefined"
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def eval_val(spec: Any, env: dict[str, Any]) -> Any:
    if spec is None or isinstance(spec, (bool, int, float, str)):
        return spec
    if isinstance(spec, list):
        return [eval_val(s, env) for s in spec]
    if not isinstance(spec, dict):
        return WIRE_UNDEFINED
    if len(spec) == 1:
        k = next(iter(spec))
        v = spec[k]
        if k == "$undef":
            return WIRE_UNDEFINED
        if k == "$input":
            return env.get("input")
        if k == "$arg":
            return env["args"][v]
        if k == "$ctx":
            ctx = env.get("context")
            if isinstance(ctx, Mapping):
                return ctx.get(v, WIRE_UNDEFINED)
            return WIRE_UNDEFINED
        if k == "$event":
            cur = env.get("event")
            for part in str(v).split("."):
                if not isinstance(cur, Mapping):
                    cur = WIRE_UNDEFINED
                    break
                cur = cur.get(part, WIRE_UNDEFINED)
            return cur
        if k in ("$lit", "$const"):
            return v
        if k == "$add":
            return eval_val(v[0], env) + eval_val(v[1], env)
        if k == "$sub":
            return eval_val(v[0], env) - eval_val(v[1], env)
        if k == "$mul":
            return eval_val(v[0], env) * eval_val(v[1], env)
        if k == "$concat":
            return "".join(_js_str(eval_val(s, env)) for s in v)
        if k == "$arr":
            return [eval_val(s, env) for s in v]
        if k == "$obj":
            return {key: eval_val(sub, env) for key, sub in v.items()}
    return {key: eval_val(sub, env) for key, sub in spec.items()}


def is_truthy(value: Any) -> bool:
    if value is None or is_undefined(value) or value is False:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0 and not (isinstance(value, float) and math.isnan(value))
    if isinstance(value, str):
        return len(value) > 0
    return True


def _swallow_future(fut: asyncio.Future[Any]) -> None:
    if fut.cancelled():
        return
    try:
        fut.exception()
    except BaseException:  # noqa: BLE001
        pass


def observe_rejection_only(value: Any) -> None:
    """Consume a coroutine/Future rejection safely (mirrors JS Promise rejection observer)."""
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        if inspect.iscoroutine(value):
            value.close()
        return
    if asyncio.isfuture(value):
        value.add_done_callback(_swallow_future)
        return

    async def _drain() -> None:
        try:
            await value
        except BaseException:  # noqa: BLE001
            pass

    task = loop.create_task(_drain())
    task.add_done_callback(_swallow_future)


def mg_fail(code: str) -> dict[str, Any]:
    return {"status": "FAILED", "reason": {"code": code, "message": "Managed workflow did not complete"}}


def fail_exec() -> dict[str, Any]:
    return {"status": "FAILED", "reason": {"code": "WORKFLOW_EXECUTION_FAILED", "message": "Workflow execution failed"}}


class _TracedSignal:
    def __init__(self, inner: Any, log: Any, fx: Any) -> None:
        self._inner = inner
        self._log = log
        self._fx = fx

    @property
    def aborted(self) -> bool:
        return bool(self._inner.aborted)

    def add_event_listener(self, event: str, listener: Any, *, once: bool = False) -> None:
        self._fx.effect("signal.add")
        self._log.log("signal.add", {"type": str(event)})
        self._inner.add_event_listener(event, listener, once=bool(once))

    def remove_event_listener(self, event: str, listener: Any) -> None:
        self._fx.effect("signal.remove")
        self._log.log("signal.remove", {"type": str(event)})
        self._inner.remove_event_listener(event, listener)


class _FakeAttached:
    def __init__(self, cfg: dict[str, Any], controller: Any, budget: Any, env: dict[str, Any]) -> None:
        self._cfg = cfg
        self._controller = controller
        self._log = log = env["log"]
        self._fx = fx = env["fx"]
        self._uuid_map = env["uuid_map"]
        self._signal_inner = controller.signal
        self.signal = _TracedSignal(self._signal_inner, log, fx)
        self.state = {
            "admissible": cfg.get("admissibleInitially") is not False,
            "remaining": budget,
        }

    def input(self, factory: Any) -> Any:
        cfg, log, fx = self._cfg, self._log, self._fx
        fx.effect("scope.input")
        log.log("scope.input.begin", {})
        if cfg.get("inputCheckAdmission") is not False and not self.state["admissible"]:
            raise make_error("WORKFLOW_SCOPE_CLOSED")
        value = factory()
        if cfg.get("guardAsyncInput") is not False and inspect.isawaitable(value):
            observe_rejection_only(value)
            raise make_error("WORKFLOW_ASYNC_POLICY")
        log.log("scope.input.end", {"value": norm_val(value)})
        return value

    def project(self, definition_id: str, callback: Any) -> bool:
        cfg, log, fx = self._cfg, self._log, self._fx
        fx.effect("scope.project")
        token = self._uuid_map.get(definition_id)
        if token is None:
            token = f"def-{len(self._uuid_map)}"
            self._uuid_map[definition_id] = token
        log.log("scope.project", {
            "definitionId": token,
            "uuidOk": is_uuid_v4(definition_id),
            "remaining": self.state["remaining"],
        })
        if ((cfg.get("projectCheckAdmission") is not False and not self.state["admissible"])
                or self.state["remaining"] <= 0 or cfg.get("projectForceFalse") is True):
            fx.effect("project.reject")
            return False
        self.state["remaining"] -= 1
        try:
            detail = callback()
        except Exception as err:  # noqa: BLE001 - 镜像假 project 捕获回调异常返回 false
            fx.effect("project.error")
            log.log("scope.project.error", {"message": str(err)})
            return False
        if inspect.isawaitable(detail):
            observe_rejection_only(detail)
            fx.effect("project.async")
            log.log("scope.project.async", {})
            return False
        limit = cfg.get("projectSizeLimit", 64512)
        if limit != -1:
            payload = detail if detail is not None and not is_undefined(detail) else None
            text = json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            if len(text) > limit:
                fx.effect("project.oversize")
                log.log("scope.project.oversize", {"length": len(text)})
                return False
        fx.effect("project.ok")
        log.log("scope.project.ok", {"detail": norm_val(detail)})
        return True

    def map(self, callback: Any) -> Any:
        cfg, log, fx = self._cfg, self._log, self._fx
        fx.effect("scope.map")
        log.log("scope.map.begin", {})
        if cfg.get("mapCheckAdmission") is not False and not self.state["admissible"]:
            log.log("scope.map.closed", {})
            return mg_fail("WORKFLOW_SCOPE_CLOSED")
        value = callback()
        if cfg.get("mapGuardAsync") is True and inspect.isawaitable(value):
            observe_rejection_only(value)
            raise make_error("WORKFLOW_ASYNC_POLICY")
        if cfg.get("mapValidateOutcome") is True:
            valid = False
            if isinstance(value, Mapping):
                st = value.get("status")
                if st == "COMPLETE" and "value" in value:
                    valid = True
                elif st in ("REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED") and isinstance(st, str):
                    reason = value.get("reason")
                    if (isinstance(reason, Mapping) and isinstance(reason.get("code"), str)
                            and isinstance(reason.get("message"), str)):
                        valid = True
            if not valid:
                return mg_fail("WORKFLOW_INVALID_OUTCOME")
            if value.get("status") == "COMPLETE":
                return {"status": "COMPLETE", "value": value.get("value")}
            reason = value["reason"]
            return {"status": value["status"], "reason": {"code": reason["code"], "message": reason["message"]}}
        if isinstance(value, Mapping):
            st_val = value.get("status", WIRE_UNDEFINED)
        elif isinstance(value, list) or inspect.isawaitable(value):
            # JS typeof []/Promise === 'object' and .status is undefined -> String(undefined)
            st_val = WIRE_UNDEFINED
        else:
            st_val = None
        st_str = "non-object" if st_val is None else _js_str(st_val)
        log.log("scope.map.end", {"status": st_str})
        return value

    def stop(self, cancel: Any) -> None:
        cfg, log, fx = self._cfg, self._log, self._fx
        fx.effect("attached.stop")
        log.log("attached.stop", {"cancel": bool(cancel), "aborted": bool(self._signal_inner.aborted)})
        if cfg.get("closeAdmissionOnStop") is not False:
            self.state["admissible"] = False
        if cancel and cfg.get("stopAbortsSignal") is not False and not self._signal_inner.aborted:
            self._controller.abort()


class _FakeRoot:
    def __init__(self, scope_cfg: dict[str, Any], controller: Any, env: dict[str, Any], scope_kind: str = "borrow") -> None:
        self._cfg = scope_cfg
        self._controller = controller
        self._env = env
        self._kind = scope_kind

    async def borrow_actor_scope(self, max_projections: Any, action: Any) -> Any:
        if self._kind == "plain":
            # Mirrors module-level borrowActorScope on an unregistered root {}: resolves
            # managedFailure('WORKFLOW_INVALID_LIMIT') without touching root or emitting traces.
            return mg_fail("WORKFLOW_INVALID_LIMIT")
        cfg, log, fx, ctx = self._cfg, self._env["log"], self._env["fx"], self._env["ctx"]
        fx.effect("borrow")
        log.log("borrow.begin", {"maxProjections": norm_val(max_projections)})
        behavior = cfg.get("borrowBehavior")
        if behavior == "invalid-limit" or not is_safe_int(max_projections) or max_projections < 1 or max_projections > 65536:
            log.log("borrow.invalid-limit", {})
            return mg_fail("WORKFLOW_INVALID_LIMIT")
        if behavior == "admission-fail":
            log.log("borrow.admission-fail", {})
            return mg_fail("WORKFLOW_ACTOR_ADMISSION")
        scope_label = ctx.doubles["ids"].next()
        log.log("borrow.child", {"scopeId": scope_label})
        attached = _FakeAttached(cfg, self._controller, max_projections, self._env)
        child_scope = SimpleNamespace(tag="fake-child-scope", label=scope_label)
        try:
            result = await action(child_scope, attached)
        except Exception:  # noqa: BLE001 - 按借用配置透传或收敛 action 异常
            if behavior == "propagate":
                log.log("borrow.propagate", {})
                raise
            log.log("borrow.action-error", {})
            result = {"status": "FAILED", "reason": {"code": "WORKFLOW_EXECUTION_FAILED", "message": "Workflow could not complete"}}
        log.log("borrow.close", {"admissibleBefore": attached.state["admissible"]})
        attached.state["admissible"] = False
        return result


class _WrappedObserver:
    def __init__(self, observer: Any, log: Any, fx: Any) -> None:
        self._observer = observer
        self._log = log
        self._fx = fx

    def next(self, s: Any) -> None:
        self._fx.effect("notify.next")
        if isinstance(s, Mapping) and "status" in s and not is_undefined(s.get("status")):
            st = _js_str(s.get("status"))
        else:
            st = "non-object"
        self._log.log("notify.next", {"status": st})
        cb = getattr(self._observer, "next", None)
        if callable(cb):
            cb(s)

    def error(self, err: Any) -> None:
        self._fx.effect("notify.error")
        self._log.log("notify.error", {})
        cb = getattr(self._observer, "error", None)
        if callable(cb):
            cb(err)

    def complete(self) -> None:
        self._fx.effect("notify.complete")
        self._log.log("notify.complete", {})
        cb = getattr(self._observer, "complete", None)
        if callable(cb):
            cb()


class _WrappedSubscription:
    def __init__(self, sub: Any, log: Any, fx: Any) -> None:
        self._sub = sub
        self._log = log
        self._fx = fx

    def unsubscribe(self) -> None:
        self._fx.effect("unsubscribe")
        self._log.log("actor.unsubscribe", {})
        self._sub.unsubscribe()


def instrument_actor(raw_self: Any, plan: dict[str, Any], env: dict[str, Any], captured: dict[str, Any]) -> None:
    if captured.get("instrumented"):
        return
    captured["instrumented"] = True
    captured["actor"] = raw_self
    log, fx = env["log"], env["fx"]
    orig_stop = raw_self.stop
    orig_subscribe = raw_self.subscribe

    def wrapped_stop() -> Any:
        snap = raw_self.get_snapshot()
        st = snap.get("status") if isinstance(snap, Mapping) else None
        st_str = str(st) if st is not None and not is_undefined(st) else "unknown"
        fx.effect("actor.stop")
        log.log("actor.stop", {"status": st_str})
        if plan["actor"]["stopThrows"]:
            raise make_error(plan["actor"]["stopMessage"])
        return orig_stop()

    def wrapped_subscribe(observer: Any) -> Any:
        fx.effect("subscribe")
        log.log("actor.subscribe", {})
        if plan["actor"]["subscribeThrows"]:
            raise make_error("injected subscribe failure")
        captured["observer"] = observer
        wrapped = _WrappedObserver(observer, log, fx)
        sub = orig_subscribe(wrapped)
        return _WrappedSubscription(sub, log, fx)

    raw_self.stop = wrapped_stop
    raw_self.subscribe = wrapped_subscribe


class _WrappedLogic:
    def __init__(self, base: Any, plan: dict[str, Any], env: dict[str, Any], captured: dict[str, Any]) -> None:
        self._base = base
        self._plan = plan
        self._env = env
        self._captured = captured

    def get_initial_snapshot(self, actor_scope: Any, input: Any) -> Any:
        instrument_actor(actor_scope.self, self._plan, self._env, self._captured)
        return self._base.get_initial_snapshot(actor_scope, input)

    def start(self, state: Any, actor_scope: Any) -> Any:
        start_fn = getattr(self._base, "start", None)
        if callable(start_fn):
            return start_fn(state, actor_scope)
        return None

    def transition(self, state: Any, event: Any, actor_scope: Any) -> Any:
        return self._base.transition(state, event, actor_scope)


def _exec_inline_op(a: dict[str, Any], env: dict[str, Any]) -> None:
    actor, context, event, inp = env["actor"], env["context"], env["event"], env["input"]
    args, log, fx, callbacks = env["args"], env["log"], env["fx"], env["callbacks"]
    op = a["op"]
    if op == "log":
        detail_spec = a["detail"] if "detail" in a else {"$lit": None}
        log.log(a["name"], eval_val(detail_spec, {"context": context, "event": event, "input": inp, "args": args}))
    elif op == "effect":
        fx.effect(a["name"])
    elif op == "stop":
        actor.stop()
    elif op == "throw":
        raise make_error(a.get("message") or "scripted throw", a.get("errorName") or "Error")
    elif op == "send":
        actor.send(eval_val(a["event"], {"context": context, "event": event, "input": inp, "args": args}))
    elif op == "microtask":
        loop = asyncio.get_running_loop()
        sub_actions = list(a.get("actions") or [])
        sub_env = dict(env)

        def run_sub() -> None:
            for sub in sub_actions:
                _exec_inline_op(sub, sub_env)

        loop.call_soon(run_sub)
    elif op == "callback":
        cb = callbacks.get(a["name"])
        if cb is not None:
            cb(env)
    else:
        raise ValueError(f"unknown inline op {op}")


def _build_machine_config(spec: dict[str, Any], ref: dict[str, Any], args: list[Any], log: Any, fx: Any, callbacks: dict[str, Any]) -> dict[str, Any]:
    def eval_env(context: Any, event: Any) -> dict[str, Any]:
        return {"context": context, "event": event, "input": ref["value"], "args": args}

    def compile_action(a: dict[str, Any]) -> Any:
        if a["op"] == "assign":
            return assign(lambda info, _a=a: {_a["key"]: eval_val(_a["value"], eval_env(info.context, info.event))})
        if a["op"] == "raise":
            return raise_event(lambda info, _a=a: eval_val(_a["event"], eval_env(info.context, info.event)))

        def action(info: ActionInfo, _a: dict[str, Any] = a) -> None:
            _exec_inline_op(_a, {
                "actor": info.actor, "context": info.context, "event": info.event,
                "input": ref["value"], "args": args, "log": log, "fx": fx, "callbacks": callbacks,
            })

        return action

    def compile_actions(lst: Any) -> list[Any]:
        return [compile_action(a) for a in (lst or [])]

    def compile_transition(t: dict[str, Any]) -> dict[str, Any]:
        tr: dict[str, Any] = {"target": t.get("target") if t.get("target") else None}
        if "guard" in t and t["guard"] is not None:
            tr["guard"] = lambda info, _g=t["guard"]: is_truthy(eval_val(_g, eval_env(info.context, info.event)))
        else:
            tr["guard"] = None
        tr["actions"] = compile_actions(t.get("actions"))
        return tr

    states: dict[str, Any] = {}
    for name, s in spec["states"].items():
        node: dict[str, Any] = {}
        if "type" in s and s["type"] is not None:
            node["type"] = s["type"]
        if s.get("entry"):
            node["entry"] = compile_actions(s["entry"])
        if s.get("exit"):
            node["exit"] = compile_actions(s["exit"])
        if "output" in s and s["output"] is not None:
            node["output"] = lambda info, _o=s["output"]: eval_val(_o, eval_env(info.context, info.event))
        if "on" in s and s["on"] is not None:
            node["on"] = {ev_type: [compile_transition(t) for t in (trs if isinstance(trs, list) else [trs])]
                          for ev_type, trs in s["on"].items()}
        if s.get("always"):
            node["always"] = [compile_transition(t) for t in s["always"]]
        states[name] = node

    cfg: dict[str, Any] = {
        "id": spec.get("id") or "w01-machine",
        "initial": spec["initial"],
        "states": states,
    }
    if "context" in spec and spec["context"] is not None:
        def context_fn(inp: Any, _c=spec["context"]) -> Any:
            ref["value"] = inp
            return eval_val(_c, {"context": {}, "event": {"type": "xstate.init", "input": inp}, "input": inp, "args": args})

        cfg["context"] = context_fn
    if "output" in spec and spec["output"] is not None:
        cfg["output"] = lambda info: eval_val(spec["output"], eval_env(info.context, info.event))
    return cfg


class _ScriptedLogic:
    def __init__(self, sc: dict[str, Any], args: list[Any], log: Any, fx: Any, callbacks: dict[str, Any]) -> None:
        self._sc = sc
        self._args = args
        self._log = log
        self._fx = fx
        self._callbacks = callbacks

    def get_initial_snapshot(self, actor_scope: Any, input: Any) -> dict[str, Any]:
        sc = self._sc
        return {
            "status": sc["initialStatus"],
            "output": eval_val(sc["initialOutput"], {"context": {}, "event": None, "input": input, "args": self._args}),
            "error": WIRE_UNDEFINED,
            "input": input,
        }

    def start(self, state: dict[str, Any], actor_scope: Any) -> None:
        for a in self._sc.get("startActions") or []:
            _exec_inline_op(a, {
                "actor": actor_scope.self, "context": {}, "event": {"type": "script.start"},
                "input": state.get("input"), "args": self._args,
                "log": self._log, "fx": self._fx, "callbacks": self._callbacks,
            })

    def transition(self, state: dict[str, Any], event: Any, actor_scope: Any) -> dict[str, Any]:
        ev_type = event.get("type") if isinstance(event, Mapping) else None
        tr = self._sc["transitions"].get(ev_type)
        if tr is None:
            return state
        next_s = dict(state)
        for key in ("status", "value", "output"):
            if key in tr:
                next_s[key] = eval_val(tr[key], {"context": state, "event": event, "input": state.get("input"), "args": self._args})
        return next_s


def _to_js_number(value: Any) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        s = value.strip()
        if s == "":
            return 0.0
        try:
            return float(s)
        except ValueError:
            return float("nan")
    return float("nan")


class _PromiseLogic:
    """Mirror of XState ``fromPromise`` actor logic subset used by ``promise`` plans."""

    def __init__(self, pc: dict[str, Any], gate_future: asyncio.Future[Any], args: list[Any]) -> None:
        self._pc = pc
        self._gate_future = gate_future
        self._args = args

    def get_initial_snapshot(self, actor_scope: Any, input: Any) -> dict[str, Any]:
        return {"status": "active", "output": WIRE_UNDEFINED, "error": WIRE_UNDEFINED, "input": input}

    def start(self, state: dict[str, Any], actor_scope: Any) -> None:
        if state.get("status") != "active":
            return
        actor = actor_scope.self
        inp = state.get("input")
        pc, gate_future, args = self._pc, self._gate_future, self._args

        async def run_creator() -> None:
            mode = pc["mode"]
            try:
                if mode == "input-times":
                    val: Any = _to_js_number(inp) * pc["factor"]
                elif mode == "echo-input":
                    val = inp
                elif mode == "reject":
                    raise make_error(pc["message"])
                elif mode == "resolve-value":
                    val = eval_val(pc["value"], {"context": {}, "event": None, "input": inp, "args": args})
                elif mode == "gate-resolve":
                    await gate_future
                    val = eval_val(pc["value"], {"context": {}, "event": None, "input": inp, "args": args})
                elif mode == "gate-reject":
                    await gate_future
                    raise make_error(pc["message"])
                else:
                    raise RuntimeError(f"unknown promise mode {mode}")
            except Exception as err:  # noqa: BLE001 - 对齐 fromPromise rejection 分支
                if actor.get_snapshot().get("status") != "active":
                    return
                actor.send({"type": "xstate.promise.reject", "data": err})
                return
            if actor.get_snapshot().get("status") != "active":
                return
            actor.send({"type": "xstate.promise.resolve", "data": val})

        asyncio.get_running_loop().create_task(run_creator())

    def transition(self, state: dict[str, Any], event: Any, actor_scope: Any) -> dict[str, Any]:
        if state.get("status") != "active":
            return state
        t = event.get("type") if isinstance(event, Mapping) else None
        if t == "xstate.promise.resolve":
            return {**state, "status": "done", "output": event.get("data"), "input": WIRE_UNDEFINED}
        if t == "xstate.promise.reject":
            return {**state, "status": "error", "error": event.get("data"), "input": WIRE_UNDEFINED}
        if t == "xstate.stop":
            return {**state, "status": "stopped", "input": WIRE_UNDEFINED}
        return state


def _build_logic(plan: dict[str, Any], args: list[Any], log: Any, fx: Any, callbacks: dict[str, Any], captured: dict[str, Any]) -> Any:
    ref: dict[str, Any] = {"value": None}
    kind = plan["logicKind"]
    if kind == "machine":
        base: Any = create_machine(_build_machine_config(plan["machine"], ref, args, log, fx, callbacks))
    elif kind == "scripted":
        base = _ScriptedLogic(plan["scripted"], args, log, fx, callbacks)
    elif kind == "promise":
        base = _PromiseLogic(plan["promise"], callbacks["gate_future"], args)
    elif kind == "null":
        return None
    elif kind == "empty":
        return {}
    else:
        raise ValueError(f"unknown logicKind {kind}")
    return _WrappedLogic(base, plan, {"log": log, "fx": fx}, captured)


def _make_mapper(mapper_plan: dict[str, Any], fx: Any) -> Any:
    kind = mapper_plan["kind"]
    if kind == "async":
        async def async_mapper(out: Any) -> Any:
            fx.effect("map")
            return {"status": "COMPLETE", "value": out}

        return async_mapper

    def mapper(out: Any) -> Any:
        fx.effect("map")
        if kind == "complete-output":
            return {"status": "COMPLETE", "value": norm_val(out)}
        if kind == "complete-raw":
            return {"status": "COMPLETE", "value": out}
        if kind == "complete-const":
            return {"status": "COMPLETE", "value": mapper_plan["value"]}
        if kind == "outcome":
            return mapper_plan["outcome"]
        if kind == "wait-input":
            return {"status": "WAIT", "reason": {"code": "WAIT_APPROVAL", "message": _js_str(out)}}
        if kind == "typed-or-unknown":
            if isinstance(out, (int, float)) and not isinstance(out, bool):
                return {"status": "COMPLETE", "value": out}
            return {"status": "UNKNOWN", "reason": {"code": mapper_plan["code"], "message": mapper_plan["message"]}}
        if kind == "reject-promise":
            async def reject_it() -> Any:
                fx.effect("map_promise_body")
                raise make_error("synthetic mapper rejection")

            return reject_it()
        if kind == "resolve-promise":
            async def resolve_it() -> Any:
                fx.effect("map_promise_body")
                return {"status": "COMPLETE", "value": 99}

            return resolve_it()
        if kind == "throw":
            raise make_error(mapper_plan["throwMessage"])
        raise ValueError(f"unknown mapper kind {kind}")

    return mapper


def _make_project(project_mode: str, plan: dict[str, Any]) -> Any:
    if project_mode == "not-fn":
        return "not-a-function"
    if project_mode == "async-fn":
        async def async_proj(snap: Mapping[str, Any]) -> dict[str, Any]:
            return {"status": snap.get("status")}

        return async_proj

    def project(snap: Mapping[str, Any]) -> Any:
        if project_mode == "status":
            return {"status": snap.get("status")}
        if project_mode == "status-value":
            return {"status": snap.get("status"), "value": norm_val(snap.get("value"))}
        if project_mode == "status-output":
            return {"status": snap.get("status"), "output": norm_val(snap.get("output"))}
        if project_mode == "throw":
            raise make_error(plan["runIn"]["projectThrowMessage"])
        if project_mode == "promise":
            async def p_detail() -> dict[str, Any]:
                return {"status": snap.get("status")}

            return p_detail()
        raise ValueError(f"unknown projectMode {project_mode}")

    return project


def _build_run_in_options(plan: dict[str, Any], args: list[Any], project_fn: Any) -> Any:
    ri = plan["runIn"]
    mode = ri["optionsMode"]
    if mode in ("missing", "undef"):
        return WIRE_UNDEFINED
    if mode == "null":
        return None
    if mode == "empty":
        return {}
    if mode == "no-project":
        return {"maxProjections": ri["maxProjections"]}
    if mode == "noncallable-project":
        return {"project": "nope", "maxProjections": ri["maxProjections"]}
    return {
        "project": project_fn,
        "maxProjections": args[0] if ri["maxProjectionsArg"] else ri["maxProjections"],
    }


def _build_run_in_input_arg(plan: dict[str, Any], base_input: Any, args: list[Any], env: dict[str, Any]) -> Any:
    ri = plan["runIn"]
    fx, log = env["fx"], env["log"]
    mode = ri["inputMode"]
    if mode == "not-fn":
        return 123
    if mode == "async-fn":
        async def async_input(scope: Any = None) -> Any:
            fx.effect("input.called")
            return eval_val(ri["inputValueSpec"], {"context": {}, "event": None, "input": base_input, "args": args})

        return async_input
    if mode == "throw":
        def throw_input(scope: Any = None) -> Any:
            fx.effect("input.called")
            raise make_error(ri["inputError"])

        return throw_input
    if ri.get("inputFactoryPromise") is True:
        def promise_input(scope: Any = None) -> Any:
            fx.effect("input.called")
            fut = asyncio.get_running_loop().create_future()
            fut.set_result("async-input-value")
            return fut

        return promise_input

    def input_factory(scope: Any = None) -> Any:
        fx.effect("input.called")
        tag = getattr(scope, "tag", None) if scope is not None else None
        log.log("input.factory", {"scopeTag": str(tag) if tag else "unknown"})
        return eval_val(ri["inputValueSpec"], {"context": {}, "event": None, "input": base_input, "args": args})

    return input_factory


async def _drain(turns: int) -> None:
    n = max(1, turns or 8)
    for _ in range(n):
        await asyncio.sleep(0)


async def _exec_step(step: dict[str, Any], i: int, senv: dict[str, Any]) -> None:
    log, captured, controller, gate_future = senv["log"], senv["captured"], senv["controller"], senv["gate_future"]
    has_observer = captured.get("observer") is not None
    log.log("step", {"i": i, "kind": step["kind"], "hasObserver": has_observer})
    kind = step["kind"]
    if kind == "abort":
        controller.abort()
    elif kind == "resolveGate":
        val = eval_val(step["value"], {"context": {}, "event": None, "input": None, "args": []}) if "value" in step else True
        if not gate_future.done():
            gate_future.set_result(val)
    elif kind == "actorStop":
        if captured.get("actor") is not None:
            captured["actor"].stop()
    elif kind == "send":
        if captured.get("actor") is not None:
            captured["actor"].send(step["event"])
    elif kind == "rawNext":
        if captured.get("observer") is not None:
            val = eval_val(step["value"], {"context": {}, "event": None, "input": None, "args": []})
            captured["observer"].next(val)
    elif kind == "rawComplete":
        if captured.get("observer") is not None:
            captured["observer"].complete()
    elif kind == "rawError":
        if captured.get("observer") is not None:
            captured["observer"].error(make_error(step.get("message") or "late error"))
    elif kind == "closeAdmission":
        if senv["attachedHolder"].get("state") is not None:
            senv["attachedHolder"]["state"]["admissible"] = False
    elif kind == "drain":
        await _drain(senv["turns"])
    else:
        raise ValueError(f"unknown step kind {kind}")


async def run_scenario(ctx: Any, args: list[Any]) -> Any:
    """Run one recorded W01 scenario on the Python candidate and return its outcome dict."""
    plan = ctx.doubles["plan"].plan
    log, fx = ctx.doubles["log"], ctx.doubles["fx"]
    controller = AbortController()
    loop = asyncio.get_running_loop()
    gate_future: asyncio.Future[Any] = loop.create_future()
    captured: dict[str, Any] = {}
    callbacks: dict[str, Any] = {"gate_future": gate_future}

    env = {"log": log, "fx": fx, "ctx": ctx, "uuid_map": {}}
    mapper = _make_mapper(plan["mapper"], fx)
    element = XStateWorkflowElement(_build_logic(plan, args, log, fx, callbacks, captured), mapper)
    base_input = eval_val(plan["inputSpec"], {"context": {}, "event": None, "input": None, "args": args})
    attached_holder: dict[str, Any] = {}

    exec_kind = plan["exec"]
    if exec_kind == "run":
        task = asyncio.ensure_future(element.run(base_input))
    elif exec_kind == "attached":
        attached = _FakeAttached(plan["scope"], controller, plan["scope"]["remaining"], env)
        attached_holder["state"] = attached.state
        if plan["scope"]["preAborted"]:
            controller.abort()
        project_fn = _make_project(plan["runIn"]["projectMode"], plan)
        task = asyncio.ensure_future(element.run_actor(base_input, attached, project_fn))
    elif exec_kind == "run_in":
        ri = plan["runIn"]
        project_fn = _make_project(ri["projectMode"], plan)
        options = _build_run_in_options(plan, args, project_fn)
        input_arg = _build_run_in_input_arg(plan, base_input, args, env)
        if plan["scope"]["preAborted"]:
            controller.abort()
        if ri["usePublic"]:
            # Public run_in with a plain fake root (borrow_actor_scope returns WORKFLOW_INVALID_LIMIT).
            plain_root = _FakeRoot(plan["scope"], controller, env, "plain")
            task = asyncio.ensure_future(element.run_in(input_arg, plain_root, options))
        else:
            fake_root = _FakeRoot(plan["scope"], controller, env, "borrow")
            task = asyncio.ensure_future(element.run_in(input_arg, fake_root, options))
    else:
        raise ValueError(f"unknown exec {exec_kind}")

    senv = {
        "log": log, "captured": captured, "controller": controller,
        "gate_future": gate_future, "attachedHolder": attached_holder, "turns": plan["drainTurns"],
    }
    await _drain(plan["drainTurns"])
    for i, step in enumerate(plan["steps"]):
        await _exec_step(step, i, senv)
        await _drain(plan["drainTurns"])
    await _drain(plan["drainTurns"])
    return await task
