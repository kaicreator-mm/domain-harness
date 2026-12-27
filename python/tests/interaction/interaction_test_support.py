"""I02 测试辅助：把 ``ts/scenarios.mjs`` 的解释器在 Python 侧等价构造并驱动 Python 候选。

与 TS 端共享同一份 ``record.input``（TV 线码，``args[0]`` 即声明式计划）与
``record.doubles``（内置 ``fake-ids``/``effect-counter``）；不从候选输出反推预期。
``intentId`` 按首次出现序经 ``fake-ids`` 双射重命名，与 TS 记录逐字节对齐。
导入本模块不会导入 ``domain_harness.interaction``（候选在 :func:`build_api` 内按需导入）。
"""
from __future__ import annotations

import asyncio
import inspect
from datetime import datetime, timezone
from typing import Any, Callable

from dh_oracle.tagged import HOLE
from domain_harness.base import UNDEFINED, Undefined
from domain_harness.base._sentinel import is_hole, is_undefined

TS_SHA = "7775242a0f7fd9ddcd3a7f6b0b88f94b22b7ccd5"
RESPONSE_KEYS = ("intentId", "revision", "decisionKey", "action", "values", "text")

_BOUND_CURRENT = {"scope": "tenant-a", "revision": "r1"}


def _to_oracle_wireable(value: Any) -> Any:
    """仅用于 oracle 观察编码：把 ``base.UNDEFINED`` 映射为 oracle ``UNDEFINED`` 单例。"""
    if isinstance(value, Undefined) or is_undefined(value):
        return ORACLE_UNDEFINED
    if isinstance(value, list):
        return [_to_oracle_wireable(item) for item in value]
    if isinstance(value, dict):
        return {k: _to_oracle_wireable(v) for k, v in value.items()}
    return value


# ---------------------------------------------------------------- 投影（与 scenarios.mjs 逐行对应）

def clone_data(value: Any) -> Any:
    """TS ``cloneData``：冻结对象、null 原型对象与元组折叠为普通 JSON 数据。"""
    from types import MappingProxyType

    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, Undefined) or is_undefined(value):
        return None
    if isinstance(value, int):
        return float(value)
    if isinstance(value, float):
        return value
    if isinstance(value, str):
        return value
    if isinstance(value, MappingProxyType):
        return clone_data(dict(value))
    if isinstance(value, tuple):
        return [clone_data(item) for item in value]
    if isinstance(value, list):
        return [clone_data(item) for item in value]
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            out[key] = None if item is None and isinstance(item, type(None)) else clone_data(item)
        return out
    return value


def is_frozen(value: Any) -> bool:
    """TS ``Object.isFrozen`` 的 Python 等价判定（见模块 README 冻结约定）。"""
    from types import MappingProxyType

    from domain_harness.interaction import ClarificationElement

    if isinstance(value, (MappingProxyType, tuple)):
        return True
    return isinstance(value, ClarificationElement)


def is_response_value(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and "intentId" in value
        and "action" in value
    )


def project_response(response: Any, name_intent: Callable[[str], str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key in RESPONSE_KEYS:
        if key not in response:
            continue
        if key == "intentId":
            out["intentId"] = name_intent(response["intentId"])
        elif key == "values":
            values: dict[str, Any] = {}
            for name, item in response["values"].items():
                values[name] = None if item is None else clone_data(item)
            out["values"] = values
        else:
            out[key] = response[key]
    return out


def project_prompt(prompt: Any, name_intent: Callable[[str], str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "intentId": name_intent(prompt["intentId"]),
        "revision": prompt["revision"],
        "decisionKey": prompt["decisionKey"],
        "title": prompt["title"],
        "actions": list(prompt["actions"]),
        "fields": [],
    }
    for field in prompt["fields"]:
        slim: dict[str, Any] = {"id": field["id"]}
        if "prefill" in field:
            slim["prefill"] = {"value": field["prefill"]["value"], "source": field["prefill"]["source"]}
        out["fields"].append(slim)
    if "description" in prompt and not is_undefined(prompt["description"]):
        out["description"] = prompt["description"]
    return out


def project_clarification(mapped: Any) -> dict[str, Any]:
    if mapped["status"] == "values":
        return {
            "status": "values",
            "action": mapped["action"],
            "values": [
                {"key": item["key"], "origin": item["origin"], "value": item["value"]}
                for item in mapped["values"]
            ],
        }
    return {"status": mapped["status"], "action": mapped["action"]}


def project_event(event: Any, name_intent: Callable[[str], str]) -> dict[str, Any]:
    out: dict[str, Any] = {"kind": event["kind"]}
    if event["kind"] == "response":
        out["response"] = project_response(event["response"], name_intent)
    out["records"] = [
        {"valid": record["valid"], "response": project_response(record["response"], name_intent)}
        for record in event["records"]
    ]
    if "clarification" in event and not is_undefined(event["clarification"]):
        out["clarification"] = project_clarification(event["clarification"])
    return out


def project_outcome(result: Any, name_intent: Callable[[str], str]) -> dict[str, Any]:
    if result["status"] == "COMPLETE":
        value = project_response(result["value"], name_intent) if is_response_value(result["value"]) else clone_data(result["value"])
        return {"status": "COMPLETE", "value": value}
    return {
        "status": result["status"],
        "reason": {"code": result["reason"]["code"], "message": result["reason"]["message"]},
    }


def project_preparation(result: Any) -> dict[str, Any]:
    out = clone_data(result)
    out["frozen"] = is_frozen(result)
    if result["status"] == "prompt":
        out["frozenPrompt"] = is_frozen(result["prompt"])
        out["frozenBindings"] = is_frozen(result["bindings"])
    return out


# ---------------------------------------------------------------- 计划共享夹具（与 scenarios.mjs 一致）

CLARIFY_PROMPT = {
    "decisionKey": "goal", "title": "Choose goal",
    "actions": ["submit", "revise", "text", "no-fit", "reject", "cancel"],
    "fields": [{"id": "mode", "kind": "choice", "label": "Mode", "required": True, "completeness": "complete",
                "options": [{"id": "current", "label": "Current"}, {"id": "scenario", "label": "Scenario", "recommended": True, "reason": "Compare"}]}],
}
FOLLOW_PROMPT = {
    "decisionKey": "calendar", "title": "Calendar", "actions": ["submit", "revise"],
    "fields": [{"id": "slot", "kind": "number", "label": "Slot", "required": True, "min": 1, "max": 4}],
}


def number_prompt(key: str) -> dict[str, Any]:
    return {"decisionKey": "x", "title": key, "actions": ["submit"], "fields": [{"id": "x", "kind": "number", "label": key, "required": True}]}


def bound_inputs(evidence_key: str, option_ids: list[str], actions: list[str] | None = None) -> dict[str, Any]:
    return {
        "evidence": {"complete": True, "items": [{"key": evidence_key, "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]},
        "selection": {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"},
        "template": {"decisionKey": "choose", "title": "Choose", "actions": actions if actions is not None else ["submit"]},
        "fields": [{"field": {"kind": "choice", "id": "answer", "label": "Answer", "required": True, "options": [], "completeness": "incomplete"},
                    "evidenceKey": evidence_key, "applicable": "yes", "confirmation": "user",
                    "candidates": {"current": dict(_BOUND_CURRENT), "result": {"status": "available", "complete": True, "scope": "tenant-a", "revision": "r1",
                    "options": [{"id": option_id, "label": f"Option {option_id}"} for option_id in option_ids], "comparison": []}}}],
    }


# ---------------------------------------------------------------- decide 解释器

def make_decide(api: dict, plan: dict, name_intent: Callable[[str], str], probe: dict) -> Callable[..., Any]:
    state_box: dict[str, int] = {"index": 0}

    def decide(state: Any, event: Any, root: Any, signal: Any) -> Any:
        probe["effects"]("decide")
        probe["events"].append(project_event(event, name_intent))
        steps = plan["decide"]
        index = state_box["index"]
        if index >= len(steps):
            raise RuntimeError("PLAN decide exhausted")
        step = steps[index]
        state_box["index"] = index + 1
        op = step["op"]
        if op == "ready":
            if "invalidate" not in step:
                return {"status": "COMPLETE", "value": {"kind": "ready", "intent": step["intent"]}}
            return {"status": "COMPLETE", "value": {"kind": "ready", "intent": step["intent"], "invalidate": step["invalidate"]}}
        if op == "clarify-prompt":
            return {"status": "COMPLETE", "value": {"kind": "clarify", "state": step["state"], "prompt": step["prompt"]}}
        if op == "clarify-bound":
            prepared = api["ClarificationElement"].prepare(step["evidence"], step["selection"], step["template"], step["fields"])
            if prepared["status"] != "prompt":
                raise RuntimeError(f"PLAN prepare {prepared['status']}")
            probe["effects"]("prepare")
            return {"status": "COMPLETE", "value": {"kind": "clarify", "state": step["state"], "clarification": prepared["clarification"]}}
        if op == "invalid-both":
            prepared = api["ClarificationElement"].prepare(step["evidence"], step["selection"], step["template"], step["fields"])
            if prepared["status"] != "prompt":
                raise RuntimeError(f"PLAN prepare {prepared['status']}")
            return {"status": "COMPLETE", "value": {"kind": "clarify", "state": step["state"], "prompt": step["prompt"], "clarification": prepared["clarification"]}}
        if op == "invalid-none":
            return {"status": "COMPLETE", "value": {"kind": "clarify", "state": step["state"], "clarification": UNDEFINED}}
        if op == "invalid-prompt-undefined":
            return {"status": "COMPLETE", "value": {"kind": "clarify", "state": step["state"], "prompt": UNDEFINED}}
        if op == "invalid-forged":
            forged = object.__new__(api["ClarificationElement"])
            return {"status": "COMPLETE", "value": {"kind": "clarify", "state": step["state"], "clarification": forged}}
        if op == "outcome":
            return step["outcome"]
        if op == "throw":
            raise RuntimeError(step["message"])
        raise RuntimeError(f"PLAN unknown decide op {op}")

    return decide


class _ThenGetter:
    """TS ``{get then() { throw ... }}`` 的 Python 等价：作为可等待对象求值时抛错。"""

    def __init__(self, message: str) -> None:
        self._message = message

    def __await__(self):  # pragma: no cover - 异常路径
        raise RuntimeError(self._message)
        yield  # pragma: no cover - 使其成为生成器型可等待对象


def respond(rule: Any, element: Any, prompt: Any, probe: dict) -> None:
    if rule is None or rule["type"] == "none":
        return
    envelope = {"intentId": prompt["intentId"], "revision": prompt["revision"], "decisionKey": prompt["decisionKey"]}

    def record(result: Any) -> None:
        probe["effects"]("submit")
        probe["submits"].append({"accepted": True} if result["accepted"] else {"accepted": False, "code": result["code"]})

    def submit(raw: Any) -> None:
        probe["lastRaw"] = raw
        record(element.submit(raw))

    kind = rule["type"]
    if kind == "submit":
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        return
    if kind == "submit-twice":
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        return
    if kind == "submit-then-cancel":
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        element.cancel()
        return
    if kind == "submit-wrong-intent":
        submit({**envelope, "intentId": "other-intent", "action": "submit", "values": dict(rule["values"])})
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        return
    if kind == "submit-bad-value":
        submit({**envelope, "action": "submit", "values": dict(rule["bad"])})
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        return
    if kind == "submit-missing-values":
        submit({**envelope, "action": "submit", "values": {}})
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        return
    if kind == "submit-stale-then-submit":
        stale = probe["rawPrompts"][int(rule["staleIndex"])]
        submit({"intentId": stale["intentId"], "revision": stale["revision"], "decisionKey": stale["decisionKey"], "action": "submit", "values": dict(rule["values"])})
        submit({**envelope, "action": "submit", "values": dict(rule["values"])})
        return
    if kind == "action":
        if "text" in rule:
            submit({**envelope, "action": rule["action"], "text": rule["text"]})
        else:
            submit({**envelope, "action": rule["action"]})
        return
    raise RuntimeError(f"PLAN unknown respond type {kind}")


def make_notify(plan: dict, element_of: Callable[[], Any], name_intent: Callable[[str], str], probe: dict, holder: dict) -> Callable[..., Any]:
    state_box: dict[str, int] = {"index": 0}

    def notify(prompt: Any, actual: Any) -> Any:
        if actual is not element_of():
            raise RuntimeError("PLAN onPrompt interaction mismatch")
        probe["effects"]("notify")
        probe["rawPrompts"].append(prompt)
        probe["prompts"].append(project_prompt(prompt, name_intent))
        now = element_of().current()
        probe["currents"].append(None if now is None else project_prompt(now, name_intent))
        rule = plan.get("notify")
        overrides = plan.get("notifyOverrides")
        index = state_box["index"]
        if overrides is not None and index < len(overrides) and overrides[index] is not None:
            rule = overrides[index]
        state_box["index"] = index + 1
        respond(rule, element_of(), prompt, probe)
        mode = plan.get("notifyMode", "ok")
        if mode == "throw":
            raise RuntimeError(plan.get("notifyMessage", "notification failure"))
        if mode == "async-reject":
            async def _reject() -> Any:
                raise RuntimeError(plan.get("notifyMessage", "notification failure"))
            return _reject()
        if mode == "return-value":
            return 42
        if mode == "self":
            return holder["promise"]
        if mode == "then-getter":
            return _ThenGetter(plan.get("notifyMessage", "notification failure"))
        return UNDEFINED

    return notify


def make_handle(api: dict, plan: dict, element: Any, name_intent: Callable[[str], str], probe: dict) -> Any:
    spec = plan.get("handle")
    if spec is None:
        return None

    def handle(intent: Any, scope: Any) -> Any:
        probe["effects"]("handle")
        op = spec["op"]
        if op == "ok":
            return {"status": "COMPLETE", "value": spec["value"]}
        if op == "outcome":
            return spec["outcome"]
        if op == "throw":
            raise RuntimeError(spec["message"])
        if op == "resolve-again":
            async def _run() -> Any:
                again = await scope.resolve(0, make_decide(api, spec, name_intent, probe))
                if again["status"] != "COMPLETE":
                    return again
                return await scope.step(lambda: {"status": "COMPLETE", "value": {"receipt": spec["receipt"], "next": again["value"]}})
            return _run()
        if op == "resolve-plain":
            async def _run() -> Any:
                def legacy_decide(value: Any, _event: Any, root: Any, _signal: Any = None) -> Any:
                    probe["effects"]("legacy-decide")
                    if scope.signal is spec["signalHolder"]["signal"]:
                        probe["effects"]("signal-shared")
                    if root is not scope.root:
                        probe["effects"]("root-mismatch")
                    return {"status": "COMPLETE", "value": {"kind": "ready", "intent": value + 1}}
                again = await scope.resolve(intent, legacy_decide)
                if again["status"] != "COMPLETE":
                    return again
                return await scope.step(lambda: {"status": "COMPLETE", "value": again["value"]})
            return _run()
        if op == "cancel-then-step":
            async def _run() -> Any:
                element.cancel()
                def inner() -> Any:
                    probe["effects"]("inner-step")
                    return {"status": "COMPLETE", "value": 1}
                denied = await scope.step(inner)
                probe["extra"].append(project_outcome(denied, name_intent))
                return spec["receipt"]
            return _run()
        raise RuntimeError(f"PLAN unknown handle op {op}")

    return handle


# ---------------------------------------------------------------- 外部步骤解释器

async def run_steps(steps: list, element: Any, probe: dict, ctx: Any, holder: dict) -> None:
    for step in steps:
        op = step["op"]
        if op == "drain":
            for _ in range(int(step.get("turns", 8))):
                await asyncio.sleep(0)
            continue
        if op == "wait-effect":
            for _ in range(60):
                if ctx.effects.get(step["name"], 0) > 0:
                    break
                await asyncio.sleep(0)
            for _ in range(int(step.get("turns", 2))):
                await asyncio.sleep(0)
            continue
        if op == "cancel":
            element.cancel()
            for _ in range(int(step.get("turns", 4))):
                await asyncio.sleep(0)
            continue
        if op == "current":
            now = element.current()
            probe["currents"].append(None if now is None else project_prompt(now, holder["nameIntent"]))
            continue
        if op == "fx":
            probe["effects"](step["name"])
            continue
        if op == "release-gate":
            holder["gate"].set()
            for _ in range(step.get("turns", 4)):
                await asyncio.sleep(0)
            continue
        if op == "abort-controller":
            holder["controller"].abort()
            for _ in range(step.get("turns", 4)):
                await asyncio.sleep(0)
            continue
        if op in ("submit-current", "submit-prompt-index"):
            source = element.current() if op == "submit-current" else probe["rawPrompts"][step["index"]]
            if source is None:
                raw = {"intentId": "none", "revision": 0, "decisionKey": "none", "action": "submit", "values": {}}
            else:
                raw = {"intentId": source["intentId"], "revision": source["revision"], "decisionKey": source["decisionKey"], "action": step.get("action", "submit")}
                if "text" in step:
                    raw["text"] = step["text"]
                else:
                    raw["values"] = dict(step.get("values") or {})
            probe["effects"]("submit")
            result = element.submit(raw)
            probe["submits"].append({"accepted": True} if result["accepted"] else {"accepted": False, "code": result["code"]})
            for _ in range(int(step.get("turns", 8))):
                await asyncio.sleep(0)
            continue
        if op == "resubmit-last":
            probe["effects"]("submit")
            result = element.submit(probe["lastRaw"])
            probe["submits"].append({"accepted": True} if result["accepted"] else {"accepted": False, "code": result["code"]})
            for _ in range(int(step.get("turns", 8))):
                await asyncio.sleep(0)
            continue
        raise RuntimeError(f"PLAN unknown step op {op}")


async def finish_run(api: dict, plan: dict, probe: dict, holder: dict, saved_scope: Any, decide_fn: Any) -> None:
    await run_steps(plan.get("postAfterSettle") or [], holder["element"], probe, holder["ctx"], holder)
    if plan.get("savedStep") and saved_scope is not None:
        result = await saved_scope.step(lambda: {"status": "COMPLETE", "value": 1})
        probe["saved"].append(project_outcome(result, holder["nameIntent"]))
    if plan.get("savedResolve") and saved_scope is not None:
        result = await saved_scope.resolve(0, decide_fn)
        probe["saved"].append(project_outcome(result, holder["nameIntent"]))
    if "secondRun" in plan:
        second_plan = plan["secondRun"]
        result = await holder["element"].run(second_plan["limits"], lambda scope: _resolve_only(api, second_plan, scope, probe))
        probe["second"] = project_outcome(result, holder["nameIntent"])


async def _resolve_only(api: dict, plan: dict, scope: Any, probe: dict) -> Any:
    return await scope.resolve(0, make_decide(api, plan, lambda _id: "", probe))


def projection(probe: dict, result: Any, name_intent: Callable[[str], str]) -> dict[str, Any]:
    out: dict[str, Any] = {
        "outcome": project_outcome(result, name_intent),
        "prompts": probe["prompts"],
        "events": probe["events"],
        "submits": probe["submits"],
        "currents": probe["currents"],
    }
    if probe["saved"]:
        out["saved"] = probe["saved"]
    if "second" in probe:
        out["second"] = probe["second"]
    if probe["extra"]:
        out["extra"] = probe["extra"]
    return out


# ---------------------------------------------------------------- 端到端运行器

async def run_interaction_case(api: dict, plan: dict, ctx: Any) -> dict[str, Any]:
    name_intent = _intent_namer(ctx)
    probe: dict[str, Any] = {
        "prompts": [], "events": [], "submits": [], "currents": [], "saved": [], "extra": [],
        "rawPrompts": [], "lastRaw": None,
        "effects": lambda name: ctx.doubles["fx"].effect(name),
    }
    holder: dict[str, Any] = {"nameIntent": name_intent, "ctx": ctx}
    if plan.get("gate"):
        holder["gate"] = asyncio.Event()
    if plan.get("abortSignal"):
        holder["controller"] = _make_abort_controller(api)
    element_box: dict[str, Any] = {}

    def element_of() -> Any:
        return element_box["element"]

    notify = make_notify(plan, element_of, name_intent, probe, holder)
    element = api["InteractionElement"]({"onPrompt": notify})
    element_box["element"] = element
    holder["element"] = element
    if plan.get("preCancelled"):
        element.cancel()
    base_decide = make_decide(api, plan, name_intent, probe)
    if plan.get("gate") and plan.get("gateDecide") is True:
        async def gated_decide(state: Any, event: Any, root: Any, signal: Any) -> Any:
            await holder["gate"].wait()
            return base_decide(state, event, root, signal)
        decide_fn: Callable[..., Any] = gated_decide
    else:
        decide_fn = base_decide
    handle_fn = make_handle(api, plan, element, name_intent, probe)
    saved: dict[str, Any] = {}

    async def work(scope: Any) -> Any:
        saved["scope"] = scope
        if plan.get("parallelResolve") is True:
            scope.resolve(0, decide_fn)
            denied = await scope.resolve(0, decide_fn)
            await asyncio.sleep(0)
            probe["extra"].append(project_outcome(denied, name_intent))
            return denied
        if plan.get("gate") and plan.get("gateStep") is True:
            async def gated_action() -> Any:
                probe["effects"]("step-entered")
                await holder["gate"].wait()
                return plan["stepOutcome"]
            result = await scope.step(gated_action)

            def denied_action() -> Any:
                probe["effects"]("inner-step")
                return {"status": "COMPLETE", "value": 1}
            denied = await scope.step(denied_action)
            await asyncio.sleep(0)
            probe["extra"].append(project_outcome(denied, name_intent))
            return result
        recognized = await scope.resolve(plan.get("initial", 0), decide_fn)
        await asyncio.sleep(0)
        if recognized["status"] != "COMPLETE":
            return recognized
        if "secondResolve" in plan:
            again = await scope.resolve(0, make_decide(api, plan["secondResolve"], name_intent, probe))
            await asyncio.sleep(0)
            if again["status"] != "COMPLETE":
                return again
            return await scope.step(lambda: handle_fn(again["value"], scope))
        return await scope.step(lambda: handle_fn(recognized["value"], scope))

    exec_mode = plan.get("exec", "run")
    if exec_mode == "runIn":
        control = {
            "limits": {"maxWork": 2000000, "maxEvents": 50, "maxActiveScopes": 8, "maxNoProgress": 5, "maxActiveMs": 10000, "maxSettlementMs": 1000},
            "knowledge": {"maxItems": 0, "current": lambda: {"epoch": plan.get("epoch", 1), "context": {"scope": "root", "revisions": {}}}, "equal": lambda key, left, right: left is right},
            "current": lambda: True,
        }
        if holder.get("controller") is not None:
            control["signal"] = holder["controller"].signal
        completion = {"goal": "interaction-reference", "requiredKnowledge": [], "terminalReads": 0, "validate": _validate_ok}
        session = api["StandardWorkflowSession"](plan["limits"], control)

        async def root_callback(root: Any) -> Any:
            attached = await element.run_in(root, work)
            for op in plan.get("afterAttach") or []:
                if op == "invoke-closed":
                    late = await saved["scope"].root.invoke(lambda: "late")
                    probe["extra"].append(project_outcome(late, name_intent))
                elif op == "invoke-ok":
                    late = await root.invoke(lambda: 9)
                    probe["extra"].append(project_outcome(late, name_intent))
            return attached

        run_task = asyncio.ensure_future(session.run(root_callback, completion))
    elif exec_mode == "runIn-unmanaged":
        session = api["StandardWorkflowSession"](plan["limits"])
        run_task = asyncio.ensure_future(session.run(lambda root: element.run_in(root, work)))
    else:
        run_task = asyncio.ensure_future(element.run(plan["limits"], work))
    holder["promise"] = run_task
    for _ in range(int(plan.get("startDrain", 8))):
        await asyncio.sleep(0)
    await run_steps(plan.get("outer") or [], element, probe, ctx, holder)
    result = await run_task
    await finish_run(api, plan, probe, holder, saved.get("scope"), decide_fn)
    return projection(probe, result, name_intent)


def _validate_ok(_value: Any, _view: Any) -> dict[str, Any]:
    """TS ``validate: () => ok(undefined)``（同步可信回调）。"""
    return {"status": "COMPLETE", "value": None}


def _make_abort_controller(api: dict) -> Any:
    return api["AbortController"]()


async def run_status_matrix(api: dict, plan: dict, ctx: Any) -> dict[str, Any]:
    """TS ``matrixCase``：五个非 COMPLETE 决策直通状态逐一跑独立交互，handle 不进。"""
    name_intent = _intent_namer(ctx)
    outcomes: list[dict[str, Any]] = []
    for status in plan["statuses"]:
        element = api["InteractionElement"]({"onPrompt": lambda _prompt, _interaction: None})
        fixed = {"status": status, "reason": {"code": "DOMAIN", "message": "DOMAIN"}}

        def decide(_state: Any, _event: Any, _root: Any, _signal: Any) -> dict[str, Any]:
            ctx.doubles["fx"].effect("decide")
            return fixed

        def handle(_intent: Any, _scope: Any) -> dict[str, Any]:
            ctx.doubles["fx"].effect("handle")
            return {"status": "COMPLETE", "value": 1}

        result = await api["runInteractiveRecognitionHandling"](element, plan["limits"], 0, decide, handle)
        outcomes.append(project_outcome(result, name_intent))
    return {"outcomes": outcomes}


async def run_handle_matrix(api: dict, plan: dict, ctx: Any) -> dict[str, Any]:
    """TS ``handleMatrixCase``：ready 识别后 handle 返回非 COMPLETE，原样直通。"""
    name_intent = _intent_namer(ctx)
    outcomes: list[dict[str, Any]] = []
    for status in plan["handleStatuses"]:
        element = api["InteractionElement"]({"onPrompt": lambda _prompt, _interaction: None})
        fixed = {"status": status, "reason": {"code": "DOMAIN", "message": "DOMAIN"}}

        def decide(_state: Any, _event: Any, _root: Any, _signal: Any) -> dict[str, Any]:
            ctx.doubles["fx"].effect("decide")
            return {"status": "COMPLETE", "value": {"kind": "ready", "intent": 1}}

        def handle(_intent: Any, _scope: Any) -> dict[str, Any]:
            ctx.doubles["fx"].effect("handle")
            return fixed

        result = await api["runInteractiveRecognitionHandling"](element, plan["limits"], 0, decide, handle)
        outcomes.append(project_outcome(result, name_intent))
    return {"outcomes": outcomes}


async def run_recognition_case(api: dict, plan: dict, ctx: Any) -> dict[str, Any]:
    if plan.get("exec") in ("runIn", "runIn-unmanaged"):
        return await run_interaction_case(api, plan, ctx)
    if plan.get("statuses") is not None:
        return await run_status_matrix(api, plan, ctx)
    if plan.get("handleStatuses") is not None:
        return await run_handle_matrix(api, plan, ctx)
    name_intent = _intent_namer(ctx)
    probe: dict[str, Any] = {
        "prompts": [], "events": [], "submits": [], "currents": [], "saved": [], "extra": [],
        "rawPrompts": [], "lastRaw": None,
        "effects": lambda name: ctx.doubles["fx"].effect(name),
    }
    holder: dict[str, Any] = {"nameIntent": name_intent, "ctx": ctx}
    element_box: dict[str, Any] = {}

    def element_of() -> Any:
        return element_box["element"]

    notify = make_notify(plan, element_of, name_intent, probe, holder)
    element = api["InteractionElement"]({"onPrompt": notify})
    element_box["element"] = element
    holder["element"] = element
    decide_fn = make_decide(api, plan, name_intent, probe)
    handle_fn = make_handle(api, plan, element, name_intent, probe)
    decide_with_signal = decide_fn
    if plan.get("signalHolder") is True:
        plan["handle"]["signalHolder"] = holder["signalHolder"] = {"signal": None}

        def decide_with_signal(state: Any, event: Any, root: Any, signal: Any) -> Any:
            holder["signalHolder"]["signal"] = signal
            return decide_fn(state, event, root, signal)

    original_binding: Any = None
    if plan.get("tamperBindings") is True:
        original_binding = api["ClarificationElement"]._read_binding
        api["ClarificationElement"]._read_binding = lambda value: {**original_binding(value), "bindings": []}
    try:
        run_task = asyncio.ensure_future(
            api["runInteractiveRecognitionHandling"](element, plan["limits"], plan.get("initial", 0), decide_with_signal, handle_fn)
        )
        holder["promise"] = run_task
        for _ in range(int(plan.get("startDrain", 8))):
            await asyncio.sleep(0)
        await run_steps(plan.get("outer") or [], element, probe, ctx, holder)
        result = await run_task
    finally:
        if original_binding is not None:
            api["ClarificationElement"]._read_binding = original_binding
    await finish_run(api, plan, probe, holder, None, decide_fn)
    if "secondInteraction" in plan:
        second_plan = plan["secondInteraction"]
        second = api["InteractionElement"]({"onPrompt": lambda _p, _i: UNDEFINED})
        second_result = await api["runInteractiveRecognitionHandling"](
            second, second_plan["limits"], second_plan.get("initial", 0),
            make_decide(api, second_plan, name_intent, probe),
            lambda intent, _scope: {"status": "COMPLETE", "value": intent},
        )
        probe["second"] = project_outcome(second_result, name_intent)
    return projection(probe, result, name_intent)


def _intent_namer(ctx: Any) -> Callable[[str], str]:
    seen: dict[str, str] = {}

    def name_intent(intent_id: str) -> str:
        if intent_id not in seen:
            seen[intent_id] = ctx.doubles["ids"].next()
        return seen[intent_id]

    return name_intent


# ---------------------------------------------------------------- 直调族运行器

def _projection_prompt(api: dict, prompt: Any) -> dict[str, Any]:
    return {"prompt": clone_data(prompt), "keyOrder": list(dict(prompt).keys()), "frozen": is_frozen(prompt)}


def _projection_prepare(api: dict, prepared: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "status": prepared["status"],
        "keys": list(dict(prepared).keys()),
        "frozen": is_frozen(prepared),
    }
    if prepared["status"] == "prompt":
        element = prepared["clarification"]
        # TS ``Object.keys(element)`` 为空：``#private`` 字段不是自有属性；Python 以下划线私有
        # 属性承载绑定数据（README 差异说明），公开自有键集合等价映射为过滤下划线后的键。
        out["elementKeys"] = [key for key in (vars(element).keys() if hasattr(element, "__dict__") else []) if not key.startswith("_")]
        out["elementFrozen"] = is_frozen(element)
        out["instance"] = isinstance(element, api["ClarificationElement"])
    return out


def _select_next() -> dict[str, Any]:
    return {"complete": True, "rows": [{"key": "choose", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []}], "status": "next", "key": "choose"}


def _select_ready() -> dict[str, Any]:
    return {"complete": True, "rows": [{"key": "choose", "disposition": "satisfied", "reason": "SATISFIED", "blockedBy": []}], "status": "ready", "key": "choose"}


def _select_status(status: str) -> dict[str, Any]:
    return {"complete": True, "rows": [{"key": "choose", "disposition": status, "reason": "SATISFACTION", "blockedBy": []}], "status": status, "key": "choose"}


def _missing_evidence() -> dict[str, Any]:
    return {"complete": True, "items": [{"key": "x", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]}


def _failed_evidence() -> dict[str, Any]:
    return {"complete": False, "reason": "LIMIT"}


def _template(overrides: dict | None = None) -> dict[str, Any]:
    out = {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]}
    out.update(overrides or {})
    return out


def _string_field(field_id: str) -> dict[str, Any]:
    return {"field": {"kind": "string", "id": field_id, "label": field_id, "required": True}, "evidenceKey": field_id, "applicable": "yes", "confirmation": "accepted"}


def _empty_choice_field(field_id: str, overrides: dict | None = None) -> dict[str, Any]:
    binding = {
        "field": {"kind": "choice", "id": field_id, "label": field_id, "required": True, "options": [], "completeness": "incomplete"},
        "evidenceKey": field_id, "applicable": "yes", "confirmation": "user",
        "candidates": {"current": dict(_BOUND_CURRENT), "result": {"status": "available", "complete": True, "scope": "tenant-a", "revision": "r1", "options": [{"id": "a", "label": "A"}], "comparison": []}},
    }
    binding.update(overrides or {})
    return binding


def _known(origin: str, value: Any) -> dict[str, Any]:
    return {"origin": origin, "state": "known", "value": value}


def _resolved_item(key: str, value: Any, origin: str) -> dict[str, Any]:
    return {"key": key, "status": "resolved", "value": value, "evidence": [_known(origin, value)], "proposals": []}


def _unknown_item(key: str, reason: str, proposals: list | None = None) -> dict[str, Any]:
    return {"key": key, "status": "unknown", "reason": reason, "evidence": [], "proposals": proposals or []}


def _projection_prefill(observation: Any) -> dict[str, Any]:
    return {"value": observation["value"], "source": "display"}


def _string_spec() -> dict[str, Any]:
    return {
        "decisionKey": "fields", "title": "Fields", "actions": ["submit", "revise", "text", "no-fit"],
        "fields": [
            {"id": "text", "kind": "text", "label": "Text", "required": True, "minLength": 2, "maxLength": 4},
            {"id": "file", "kind": "file", "label": "File", "required": True},
            {"id": "flag", "kind": "boolean", "label": "Flag", "required": True},
            {"id": "count", "kind": "number", "label": "Count", "required": True, "min": 1, "max": 4},
            {"id": "single", "kind": "choice", "label": "Single", "required": True, "completeness": "complete", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]},
            {"id": "multi", "kind": "multi-choice", "label": "Multi", "required": True, "completeness": "incomplete", "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}]},
            {"id": "free", "kind": "string", "label": "Free"},
        ],
    }


def _exit_spec() -> dict[str, Any]:
    return {"decisionKey": "fields", "title": "F", "actions": ["submit", "reject", "cancel"], "fields": []}


_VALIDATE_OPTIONS: dict[str, dict[str, Any]] = {
    "clarification-validate/initial-event-failed": {"initial": True},
    "clarification-validate/empty-records-failed": {"records": "none"},
    "clarification-validate/invalid-record-failed": {"valid": False},
    "clarification-validate/identity-copy-failed": {"records": "copy"},
    "clarification-validate/current-prompt-identity-mismatch-failed": {
        "currentSpec": {"decisionKey": "choose", "title": "Different", "actions": ["submit", "revise", "text", "no-fit"],
                        "fields": [{"id": "answer", "kind": "string", "label": "Answer", "required": True}]},
    },
}


def _deep_nesting() -> dict[str, Any]:
    node: dict[str, Any] = {"leaf": True}
    for _ in range(20):
        node = {"nest": node}
    return node


class _WithGetter:
    """TS 访问器负例的 Python 等价：非普通对象的实例在原型检查处被拒。"""

    intentId = "i"
    action = "no-fit"

    @property
    def values(self) -> dict[str, Any]:
        return {}


def _protocol_fixture(case: str) -> Any:
    """TS 侧在 run 闭包内构造的夹具（按 case 名镜像）。"""
    if case == "protocol-boundary/make-prompt-oversize-title":
        return {"decisionKey": "goal", "title": "x" * 70000, "actions": ["submit"], "fields": []}
    if case == "protocol-boundary/response-data-accessor-rejected":
        return _WithGetter()
    if case == "protocol-boundary/response-data-cycle-rejected":
        raw: dict[str, Any] = {"intentId": "i", "action": "submit", "values": {}}
        raw["values"]["self"] = raw["values"]
        return raw
    if case == "protocol-boundary/response-data-nan-value-rejected":
        return {"intentId": "i", "action": "submit", "values": {"n": float("nan")}}
    if case == "protocol-boundary/response-data-extra-array-property-rejected":
        return {"intentId": "i", "action": "submit", "values": ("a", HOLE, "b")}
    if case == "protocol-boundary/response-data-sparse-array-rejected":
        return {"intentId": "i", "action": "submit", "values": ["a", HOLE, "c"]}
    if case == "protocol-boundary/response-data-symbol-key-rejected":
        raw_dict: dict[Any, Any] = {"intentId": "i", "action": "no-fit"}
        raw_dict[7] = 1
        return raw_dict
    if case == "protocol-boundary/response-data-date-instance-rejected":
        return {"intentId": "i", "action": "submit", "values": {"d": datetime(1970, 1, 1, tzinfo=timezone.utc)}}
    if case == "protocol-boundary/response-data-oversize-string-rejected":
        return {"intentId": "i", "action": "no-fit", "text": "x" * 70000}
    if case == "protocol-boundary/response-data-deep-nesting-rejected":
        return {"intentId": "i", "action": "submit", "values": {"deep": _deep_nesting()}}
    raise AssertionError(f"UNEXPECTED_PROTOCOL_FIXTURE {case}")


def run_protocol_case(api: dict, case: str, args: list) -> Any:
    if case.startswith("protocol-boundary/make-prompt-") and case != "protocol-boundary/make-prompt-oversize-title":
        prompt = api["makePrompt"](args[0], args[1], args[2])
        return _projection_prompt(api, prompt)
    if case == "protocol-boundary/make-prompt-oversize-title":
        prompt = api["makePrompt"](_protocol_fixture(case), "intent-1", 1)
        return _projection_prompt(api, prompt)
    if case.startswith("protocol-boundary/read-response-"):
        return api["readResponse"](args[0], api["makePrompt"](args[1], "intent-1", 2))
    if case.startswith("protocol-boundary/response-data-") and case in (
        "protocol-boundary/response-data-plain-passthrough",
        "protocol-boundary/response-data-extra-key",
        "protocol-boundary/response-data-negative-zero-kept",
        "protocol-boundary/response-data-frozen-input-ok",
    ):
        return clone_data(api["responseData"](args[0]))
    return api["responseData"](_protocol_fixture(case))


def _clarification_fixture(case: str) -> tuple:
    """TS 侧 buildCodeCase/prepareCase 闭包内构造的夹具（按 case 名镜像）。"""
    if case == "clarification-fields/limit-fields-257":
        return (_missing_evidence(), _select_next(), _template(), [_string_field(f"f{i}") for i in range(257)])
    if case == "clarification-fields/limit-evidence-items-4097":
        items = [{"key": f"k{i}", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []} for i in range(4097)]
        return ({"complete": True, "items": items}, _select_next(), _template(), [])
    if case == "clarification-fields/limit-selection-rows-4097":
        rows = [{"key": f"r{i}", "disposition": "eligible", "reason": "NEEDS_DECISION", "blockedBy": []} for i in range(4097)]
        return (_missing_evidence(), {"complete": True, "rows": rows, "status": "next", "key": "choose"}, _template(), [])
    if case == "clarification-fields/invalid-sparse-fields":
        sparse: list[Any] = [HOLE]
        return (_missing_evidence(), _select_next(), _template(), sparse)
    if case == "clarification-fields/invalid-prompt-oversize-title":
        return (_missing_evidence(), _select_next(), _template({"title": "x" * 65536}), [_string_field("x")])
    if case == "clarification-fields/resolved-choice-prefill-skip":
        return (
            {"complete": True, "items": [_resolved_item("x", "a", "user"), {"key": "w", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]},
            _select_next(), _template(), [_empty_choice_field("x", {"projectPrefill": _projection_prefill}), _string_field("w")],
        )
    if case == "clarification-fields/resolved-choice-stale-prefill-active":
        return ({ "complete": True, "items": [_resolved_item("x", "stale", "user")] }, _select_next(), _template(), [_empty_choice_field("x", {"projectPrefill": _projection_prefill})])
    if case == "clarification-fields/prefill-from-single-proposal":
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "proposal")])] }, _select_next(), _template(), [{**_string_field("x"), "confirmation": "user", "projectPrefill": _projection_prefill}])
    if case == "clarification-fields/prefill-from-recommendation-proposal":
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("recommendation", "proposed")])] }, _select_next(), _template(), [{**_string_field("x"), "confirmation": "user", "projectPrefill": _projection_prefill}])
    if case == "clarification-fields/resolved-user-choice-prefill-skip":
        return (
            {"complete": True, "items": [_resolved_item("x", "a", "user"), {"key": "w", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]},
            _select_next(), _template(), [_empty_choice_field("x", {"projectPrefill": _projection_prefill}), _string_field("w")],
        )
    if case == "clarification-fields/resolved-accepted-choice-prefill-skip":
        return (
            {"complete": True, "items": [{"key": "x", "status": "resolved", "value": "a", "evidence": [_known("authority", "a"), _known("derived", "a2")], "proposals": []},
             {"key": "w", "status": "missing", "reason": "NO_OBSERVATION", "evidence": [], "proposals": []}]},
            _select_next(), _template(), [_empty_choice_field("x", {"confirmation": "accepted", "projectPrefill": _projection_prefill}), _string_field("w")],
        )
    if case == "clarification-fields/prefill-two-proposals-dropped":
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("recommendation", "a"), _known("recommendation", "b")])] }, _select_next(), _template(), [{**_string_field("x"), "projectPrefill": _projection_prefill}])
    if case == "clarification-fields/prefill-choice-stale-value-dropped":
        return (_missing_evidence(), _select_next(), _template(), [_empty_choice_field("x", {"projectPrefill": lambda _observation: {"value": "stale", "source": "display"}})])
    if case == "clarification-fields/prefill-multi-choice-valid":
        return (
            {"complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", ["a", "b"])])]},
            _select_next(), _template(), [_multi_binding(["a", "b"])],
        )
    if case == "clarification-fields/prefill-multi-choice-dup-dropped":
        return (
            {"complete": True, "items": [{"key": "x", "status": "resolved", "value": ["a", "a"], "evidence": [_known("user", ["a", "a"])], "proposals": []}]},
            _select_next(), _template(), [_multi_binding(["a", "a"])],
        )
    if case == "clarification-fields/prefill-multi-choice-stale-dropped":
        return (
            {"complete": True, "items": [{"key": "x", "status": "resolved", "value": ["a", "old"], "evidence": [_known("user", ["a", "old"])], "proposals": []}]},
            _select_next(), _template(), [_multi_binding(["a", "old"])],
        )
    if case == "clarification-fields/prefill-multi-choice-empty-required-dropped":
        return (
            {"complete": True, "items": [{"key": "x", "status": "resolved", "value": [], "evidence": [_known("user", [])], "proposals": []}]},
            _select_next(), _template(), [_multi_binding([])],
        )
    if case == "clarification-fields/prefill-async-function-rejected":
        async def async_project(observation: Any) -> dict[str, Any]:
            return {"value": observation["value"], "source": "s"}
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])] }, _select_next(), _template(), [{**_string_field("x"), "projectPrefill": async_project}])
    if case == "clarification-fields/prefill-promise-return-rejected":
        def promise_project(_observation: Any) -> Any:
            async def _reject() -> dict[str, Any]:
                raise RuntimeError("secret")
            return _reject()
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])] }, _select_next(), _template(), [{**_string_field("x"), "projectPrefill": promise_project}])
    if case == "clarification-fields/prefill-throws-rejected":
        def throwing_project(_observation: Any) -> dict[str, Any]:
            raise RuntimeError("secret")
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])] }, _select_next(), _template(), [{**_string_field("x"), "projectPrefill": throwing_project}])
    if case == "clarification-fields/build-choice-comparison-null-invalid-mapping":
        return (
            _missing_evidence(), _select_next(), _template(),
            [_empty_choice_field("x", {"candidates": {"current": {"scope": "tenant-a", "revision": "r1"},
              "result": {"status": "available", "complete": True, "scope": "tenant-a", "revision": "r1",
              "options": [{"id": "a", "label": "A"}], "comparison": None}}})],
        )
    if case == "clarification-fields/prefill-projectprefill-null-failed":
        return (
            {"complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])]},
            _select_next(), _template(),
            [{**_string_field("x"), "projectPrefill": None}],
        )
    if case == "clarification-fields/prefill-projected-null-failed":
        return (
            {"complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])]},
            _select_next(), _template(),
            [{**_string_field("x"), "projectPrefill": lambda _observation: None}],
        )
    if case == "clarification-fields/prefill-source-bom-only-failed":
        return (
            {"complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])]},
            _select_next(), _template(),
            [{**_string_field("x"), "projectPrefill": lambda _observation: {"value": "v", "source": "\uFEFF"}}],
        )
    if case == "clarification-fields/prefill-blank-source-rejected":
        return ({ "complete": True, "items": [_unknown_item("x", "NO_ACCEPTED_ORIGIN", [_known("default", "v")])] }, _select_next(), _template(), [{**_string_field("x"), "projectPrefill": lambda _observation: {"value": "v", "source": "  "}}])
    raise AssertionError(f"UNEXPECTED_CLARIFICATION_FIXTURE {case}")


def _multi_binding(value: list) -> dict[str, Any]:
    return {
        "field": {"kind": "multi-choice", "id": "x", "label": "X", "required": True, "options": [], "completeness": "incomplete"},
        "evidenceKey": "x", "applicable": "yes", "confirmation": "user",
        "candidates": {"current": dict(_BOUND_CURRENT), "result": {"status": "available", "complete": True, "scope": "tenant-a", "revision": "r1",
         "options": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"}], "comparison": []}},
        "projectPrefill": lambda _observation: {"value": value, "source": "display"},
    }


def run_clarification_case(api: dict, case: str, args: list) -> Any:
    if case.endswith("prepare-prompt-shape"):
        prepared = api["ClarificationElement"].prepare(args[0], args[1], args[2], args[3])
        return _projection_prepare(api, prepared)
    if case == "clarification-fields/prepare-failed-passthrough":
        prepared = api["ClarificationElement"].prepare(args[0], args[1], args[2], args[3])
        return _projection_prepare(api, prepared)
    if case == "clarification-fields/prepare-ready-passthrough":
        prepared = api["ClarificationElement"].prepare(args[0], args[1], args[2], args[3])
        return _projection_prepare(api, prepared)
    if case.startswith("clarification-fields/prefill-") or case.startswith("clarification-fields/limit-") \
            or case.startswith("clarification-fields/invalid-sparse") or case.startswith("clarification-fields/invalid-prompt-oversize") \
            or case.startswith("clarification-fields/resolved-choice-") or case.startswith("clarification-fields/resolved-user-") \
            or case.startswith("clarification-fields/resolved-accepted-") or case.startswith("clarification-fields/build-choice-comparison-null"):
        evidence, selection, template, fields = _clarification_fixture(case)
        return project_preparation(api["buildClarification"](evidence, selection, template, fields))
    return project_preparation(api["buildClarification"](args[0], args[1], args[2], args[3]))


def run_validate_case(api: dict, case: str, args: list) -> Any:
    prepared, intent_id, revision, raw_response = args[0], args[1], args[2], args[3]
    options = _VALIDATE_OPTIONS.get(case, {})
    current_spec = options.get("currentSpec") if options.get("currentSpec") is not None else prepared["prompt"]
    current = api["makePrompt"](current_spec, intent_id, revision)
    records: list[dict[str, Any]] = []
    if options.get("records", "same") != "none":
        record_response = dict(raw_response) if options.get("records") == "copy" else raw_response
        records.append({"response": record_response, "valid": options.get("valid", True)})
    if options.get("initial") is True:
        event: dict[str, Any] = {"kind": "initial", "records": records}
    else:
        event = {"kind": "response", "response": raw_response, "records": records}
    mapped = api["mapClarificationResponse"](prepared, current, event)
    return clone_data(mapped)


# ---------------------------------------------------------------- api 构造与入口

def build_api() -> dict[str, Any]:
    """构造与 TS 录制器 ``api`` 等价的 Python 候选面（根导出 + 内部接缝 + W02 会话）。"""
    import domain_harness.interaction as interaction
    from domain_harness.session import StandardWorkflowSession
    from domain_harness.session._resource import SessionAbortController

    return {
        "makePrompt": interaction.make_prompt,
        "readResponse": interaction.read_response,
        "responseData": interaction.response_data,
        "buildClarification": interaction.build_clarification,
        "mapClarificationResponse": interaction.map_clarification_response,
        "ClarificationElement": interaction.ClarificationElement,
        "InteractionElement": interaction.InteractionElement,
        "runInteractiveRecognitionHandling": interaction.run_interactive_recognition_handling,
        "StandardWorkflowSession": StandardWorkflowSession,
        "AbortController": SessionAbortController,
        "clarificationData": "_read_binding",
    }


async def run_scenario_case(scenario: str, case: str, ctx: Any, decoded_args: list) -> Any:
    """按场景族在 Python 候选上执行与 ``scenarios.mjs`` 对应 ``run`` 完全相同的调用。"""
    api = build_api()
    if scenario == "protocol-boundary":
        return _to_oracle_wireable(run_protocol_case(api, case, decoded_args))
    if scenario == "clarification-fields":
        return _to_oracle_wireable(run_clarification_case(api, case, decoded_args))
    if scenario == "clarification-validate":
        return _to_oracle_wireable(run_validate_case(api, case, decoded_args))
    if scenario == "interaction-submit":
        plan = _to_implementation(decoded_args[0])
        return _to_oracle_wireable(await run_interaction_case(api, plan, ctx))
    if scenario == "interactive-recognition":
        plan = _to_implementation(decoded_args[0])
        return _to_oracle_wireable(await run_recognition_case(api, plan, ctx))
    raise AssertionError(f"UNKNOWN_SCENARIO {scenario}")


def _to_implementation(value: Any) -> Any:
    """解码计划中的 oracle ``UNDEFINED`` 哨兵映射为 ``base.UNDEFINED``（值语义相同）。"""
    if isinstance(value, Undefined) or is_undefined(value):
        return UNDEFINED
    if isinstance(value, list):
        return [_to_implementation(item) for item in value]
    if isinstance(value, dict):
        return {k: _to_implementation(v) for k, v in value.items()}
    return value
