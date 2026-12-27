"""Python mirror of ``ts/scenarios.mjs`` for W02 reference replay.

Only plan interpretation and deterministic projections live here; the code under test is the real
``domain_harness.session`` implementation. The serialized ``plan`` inside
``ctx.doubles['plan'].plan`` is the single source of scenario data on both ends; values that cannot
travel in canonical JSON ride as string markers (``NAN`` / ``INF`` / ``NEG_INF`` / ``NUM:x``) and
become real numbers only at run time, exactly like the TS interpreter.
"""
from __future__ import annotations

import asyncio
import inspect
import re
import uuid
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.base._sentinel import is_undefined
from domain_harness.session import (
    NativeWorkflowContext,
    StandardWorkflowSession,
    route_workflow_outcome,
    run_recognition_handling,
)
from domain_harness.session._composition import borrow_workflow_scope

BUILTIN_DOUBLE_NAMES = frozenset({
    "fake-clock", "fake-ids", "recording-log", "effect-counter", "cost-meter", "authz-table", "fault-at",
})

UUID_V4 = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")

NON_CANONICAL = {"NAN": float("nan"), "INF": float("inf"), "NEG_INF": float("-inf")}


class ScriptError(Exception):
    """JS ``Error`` 等价物：``name='Error'``、``message=str``、无可枚举自有字段（err TV 逐字段一致）。"""

    def __init__(self, message: str, name: str = "Error") -> None:
        super().__init__(message)
        self.name = name


def marker_for(value: Any) -> Any:
    if isinstance(value, float):
        if value != value:
            return "NAN"
        if value == float("inf"):
            return "INF"
        if value == float("-inf"):
            return "NEG_INF"
    return value


def from_marker(value: Any) -> Any:
    if isinstance(value, str) and value.startswith("NUM:"):
        return float(value[4:])
    return NON_CANONICAL.get(value, value)


def to_limits(raw: Any) -> dict:
    return {key: from_marker(value) for key, value in dict(raw).items()}


def substitute(value: Any, arg: Any) -> Any:
    if value == "USE_ARG":
        return marker_for(arg)
    if isinstance(value, list):
        return [substitute(item, arg) for item in value]
    if isinstance(value, dict):
        return {key: substitute(child, arg) for key, child in value.items()}
    return value


def expand_markers(value: Any) -> Any:
    if value == "GOAL_OVERSIZE":
        return "g" * 1025
    if value == "UTF8_OVERSIZE":
        return "é" * 600  # 1200 UTF-8 字节、600 个 UTF-16 单元
    if value == "DETAIL_OVERSIZE":
        return "x" * 65536
    if value == "CONSTRAINTS_OVERSIZE":
        return ["x" * 1024 for _ in range(100)]
    if isinstance(value, list):
        return [expand_markers(item) for item in value]
    if isinstance(value, dict):
        return {key: expand_markers(child) for key, child in value.items()}
    return value


def scrub(value: Any, names: dict[str, str]) -> Any:
    """随机 UUID 字符串按相遇顺序双射重命名（u1、u2、…），剔除真实时钟派生的 elapsedMs。"""
    if isinstance(value, str):
        if UUID_V4.match(value) is None:
            return value
        name = names.get(value)
        if name is None:
            name = f"u{len(names) + 1}"
            names[value] = name
        return name
    if isinstance(value, list):
        return [scrub(item, names) for item in value]
    if isinstance(value, dict):
        out = {}
        for key, child in value.items():
            if key == "elapsedMs":
                continue  # 由 performance.now() 派生，不具备确定性
            out[key] = scrub(child, names)
        return out
    return value


def proj_outcome(result: Any) -> dict:
    if result is None or not isinstance(result, dict) or "status" not in result:
        return {"status": "INVALID_OUTCOME"}
    if result["status"] == "COMPLETE":
        return {"status": "COMPLETE", "value": None if result["value"] is UNDEFINED or is_undefined(result["value"]) else result["value"]}
    return {"status": result["status"], "code": result["reason"]["code"], "message": result["reason"]["message"]}


def proj_view(view: Any) -> dict:
    return {
        "stage": view["stage"],
        "goal": view["goal"],
        "factRevision": view["factRevision"],
        "progress": [
            {"instanceId": item["instanceId"], "definitionId": item["definitionId"], "state": item["state"]}
            for item in view["progress"]
        ],
        "remaining": {
            "calls": view["remaining"]["calls"], "steps": view["remaining"]["steps"],
            "maxDescendantDepth": view["remaining"]["maxDescendantDepth"], "work": view["remaining"]["work"],
            "events": view["remaining"]["events"], "localWork": view["remaining"]["localWork"],
        },
    }


def proj_observation(record: Any) -> dict:
    base = {
        "kind": record["kind"], "seq": record["seq"], "factRevision": record["factRevision"],
        "stage": record["stage"], "reason": record.get("reason"),
    }
    if record["kind"] == "scope":
        base["phase"] = record["phase"]
        base["delivery"] = record["delivery"]
        base["localQuiescent"] = record["localQuiescent"]
        outcome = record.get("outcome")
        base["outcomeStatus"] = outcome["status"] if outcome is not None else None
        base["outcomeCode"] = (
            outcome["reason"]["code"] if outcome is not None and outcome["status"] != "COMPLETE" else None
        )
        if record.get("candidateSeq") is not None:
            base["candidateSeq"] = record["candidateSeq"]
    elif record["kind"] == "node":
        base["phase"] = record["phase"]
        base["definitionId"] = record["occurrence"]["definitionId"]
        base["attempt"] = record["occurrence"].get("attempt")
        base["entered"] = record["entered"]
        base["acceptance"] = record["acceptance"]
        base["post"] = record["post"]
        base["effect"] = record["effect"]
        base["delivery"] = record["delivery"]
        if record.get("receiptId") is not None:
            base["receiptId"] = record["receiptId"]
        base["detail"] = record.get("detail")
    return base


def proj_flow_record(record: Any) -> dict:
    out = {"kind": record["kind"], "phase": record["phase"], "seq": record["seq"], "factRevision": record["factRevision"]}
    if record.get("parentScopeId") is not None:
        out["parentScopeId"] = record["parentScopeId"]
    if record.get("planRevision") is not None:
        out["planRevision"] = record["planRevision"]
    out["metadata"] = record.get("metadata")
    return out


# ---------------------------------------------------------------------------
# 动词解释器（计划里的纯 JSON 动词对象）

def eval_verb(verb: Any, arg: Any, env: dict) -> dict:
    """同步动词求值：受围栏保护的回调（validate/project/context）绝不能返回可等待对象。"""
    if verb is None or verb == "ok":
        return ok_outcome(None)
    if isinstance(verb, str):
        raise RuntimeError(f"unknown verb {verb}")
    v = verb["v"]
    if v == "ok":
        return ok_outcome(None if "value" not in verb else verb["value"])
    if v == "value":
        return verb.get("value")
    if v == "raw":
        return verb.get("value")
    if v == "outcome":
        return stop_outcome(verb["status"], verb["code"], verb["message"])
    if v == "throw":
        raise ScriptError(verb["message"])
    if v == "plus":
        return ok_outcome(arg + verb["add"])
    if v == "bump":
        env["state"]["epoch"] += verb.get("by", 1)
        return eval_verb(verb.get("then"), arg, env)
    raise RuntimeError(f"unknown verb {verb}")


async def eval_verb_async(verb: Any, arg: Any, env: dict) -> Any:
    if isinstance(verb, dict) and verb.get("v") == "turns":
        for _ in range(verb["n"]):
            await asyncio.sleep(0)
        return await eval_verb_async(verb.get("then"), arg, env)
    return eval_verb(verb, arg, env)


async def eval_value_verb(verb: Any, arg: Any, env: dict) -> Any:
    outcome = await eval_verb_async(verb, arg, env)
    if outcome is None or not isinstance(outcome, dict) or "status" not in outcome:
        return outcome
    if outcome["status"] != "COMPLETE":
        raise RuntimeError(outcome["reason"]["code"])
    return outcome["value"]


def ok_outcome(value: Any) -> dict:
    return {"status": "COMPLETE", "value": value}


def stop_outcome(status: str, code: str, message: str) -> dict:
    return {"status": status, "reason": {"code": code, "message": message}}


def outcome_callback(verb: Any, env: dict, effect_name: str) -> Any:
    async def run(arg: Any = None) -> Any:
        env["fx"].effect(effect_name)
        env["log"].log(effect_name, {})
        return await eval_verb_async(verb, arg, env)

    return run


def _js_text(value: Any) -> str:
    """JS ``String(value)`` 的文本形式（Python 侧模板标签用）。"""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def noop_log() -> Any:
    class _Noop:
        def log(self, name: Any, payload: Any = None) -> None:
            return None

    return _Noop()


def make_fact_state(plan: dict) -> dict:
    knowledge = (plan.get("control") or {}).get("knowledge") or {}
    revisions = dict(knowledge.get("revisions") or {})
    return {
        "epoch": knowledge.get("epoch", 0),
        "scope": knowledge.get("scope", "root"),
        "revisions": revisions,
        "emitted": 0,
        "currentOk": (plan.get("control") or {}).get("current") is not False,
    }


def frame_of(state: dict) -> dict:
    return {"epoch": state["epoch"], "context": {"scope": state["scope"], "revisions": state["revisions"]}}


def make_knowledge_policy(plan: dict, state: dict) -> dict:
    knowledge = (plan.get("control") or {}).get("knowledge") or {}
    return {
        "maxItems": knowledge.get("maxItems", 0),
        "current": lambda: frame_of(state),
        "equal": lambda key, left, right: left is right,
    }


def make_control(plan: dict, state: dict, log: Any, fx: Any) -> dict:
    raw = plan.get("control") or {}
    control: dict = {
        # HYG2：limits 逐字传递（键缺失 → {}），显式 null 原样保留（快照抛 V8 同文案 TypeError）；
        # 旧实现的 ``dict(raw.get("limits") or {})`` 会把 null 掩蔽成 {}。
        "limits": raw.get("limits", {}),
        "knowledge": make_knowledge_policy(plan, state),
        "current": lambda: state["currentOk"] is not False,
    }
    observe_mode = raw.get("observe")
    if observe_mode == "log":
        def observe(record: dict) -> None:
            fx.effect("observe")
            log.log("observe", {
                "kind": record["kind"],
                "phase": record.get("phase"),
                "seq": record["seq"],
                "factRevision": record["factRevision"],
                "stage": record["stage"],
                "reason": record.get("reason"),
            })
        control["observe"] = observe
    elif observe_mode == "throw":
        def observe(record: dict) -> None:
            fx.effect("observe")
            raise ScriptError("observer secret failure")
        control["observe"] = observe
    elif observe_mode == "async":
        async def observe(record: dict) -> None:
            fx.effect("observe")
            log.log("observe", {"kind": record["kind"], "phase": record.get("phase"), "seq": record["seq"]})
        control["observe"] = observe
    elif observe_mode == "null":
        control["observe"] = None  # HYG2：显式 null 观察者（构造期校验拒绝 → run FAILED INVALID_LIMIT）
    if "evidence" not in raw:
        pass  # 键缺失：不带 evidence
    elif raw["evidence"] is None:
        control["evidence"] = None  # HYG2：显式 null（快照归一 {} → 构造期校验拒绝）
    else:
        required = raw["evidence"].get("required") is True
        mode = raw["evidence"].get("emit")

        def emit(record: dict) -> Any:
            fx.effect("evidence-emit")
            if mode == "throw-after-first":
                if state["emitted"] > 0:
                    raise ScriptError("evidence emit secret failure")
                state["emitted"] += 1
            elif mode == "throw":
                raise ScriptError("evidence emit secret failure")
            elif mode == "outcome":
                return stop_outcome("REJECT", "EVIDENCE_DECLINED", "evidence emit refused")
            log.log("evidence", {"kind": record["kind"], "phase": record.get("phase"), "seq": record["seq"]})
            return ok_outcome(None)

        control["evidence"] = {"required": required, "emit": emit}
    if "executionFlow" not in raw:
        pass  # 键缺失：不带 executionFlow
    elif raw["executionFlow"] is None:
        control["executionFlow"] = None  # HYG2：显式 null（快照归一 {}；flow 状态 incomplete）
    else:
        control["executionFlow"] = {"maxRecords": raw["executionFlow"]["maxRecords"]}
    return control


def make_completion(plan: dict, env: dict) -> dict | None:
    raw = plan.get("completion")
    if raw is None:
        return None
    policy: dict = {
        "goal": raw["goal"],
        "requiredKnowledge": raw.get("requiredKnowledge") or [],
        "terminalReads": raw.get("terminalReads", 0),
    }
    if raw.get("validateAsync") is True:
        async def validate(value: Any, view: Any) -> dict:
            return ok_outcome(None)
        policy["validate"] = validate
    else:
        def validate(value: Any, view: Any) -> dict:
            env["fx"].effect("validate")
            if raw.get("captureViews") is True:
                env["views"].append(proj_view(view))
            return eval_verb(raw.get("validate") or "ok", value, env)
        policy["validate"] = validate
    if raw.get("observeMode") is not None:
        async def observe(value: Any, terminal: Any) -> Any:
            env["fx"].effect("completion-observe")
            if raw["observeMode"] == "throw":
                raise ScriptError("completion observe secret failure")
            if raw["observeMode"] == "read-once":
                def action(signal: Any = None) -> dict:
                    env["fx"].effect("terminal-read")
                    return ok_outcome(7)
                read = await terminal["read"](action)
                env["fx"].effect("completion-read-done")
                if read["status"] != "COMPLETE":
                    return read
            return ok_outcome(raw.get("observations") or [])
        policy["observe"] = observe
    return policy


def make_node_definition(spec: dict, env: dict) -> dict:
    definition: dict = {
        # ``??`` 语义：只有键缺失/None 才取默认，空字符串原样保留
        "id": "node" if spec.get("id") is None else spec["id"],
        "goal": "node goal" if spec.get("goal") is None else spec["goal"],
        "requiredKnowledge": spec.get("requiredKnowledge") or [],
    }
    if spec.get("before") != "none":
        async def before(input_value: Any, scope: Any, view: Any) -> Any:
            env["fx"].effect("before")
            if spec.get("captureViews") is True:
                env["views"].append(proj_view(view))
            return await eval_verb_async(spec.get("before") or "ok", input_value, env)
        definition["before"] = before
    run_spec = spec.get("run")

    async def run(input_value: Any, scope: Any, view: Any) -> Any:
        env["fx"].effect("run")
        if spec.get("captureViews") is True:
            env["views"].append(proj_view(view))
        if run_spec is None or run_spec.get("v") == "mirror":
            return ok_outcome(input_value)
        if run_spec.get("v") == "mirror-times":
            return ok_outcome(input_value * run_spec["times"])
        if run_spec.get("v") == "bump-mirror":
            env["state"]["epoch"] += run_spec.get("by", 1)
            return ok_outcome(input_value * run_spec.get("times", 2))
        return await eval_verb_async(run_spec, input_value, env)

    definition["run"] = run
    if spec.get("after") != "none":
        async def after(input_value: Any, actual: Any, terminal: Any) -> Any:
            env["fx"].effect("after")
            env["fx"].effect(f"actual-{actual['kind']}")
            if (spec.get("after") or {}).get("v") == "terminal-read":
                def action(signal: Any = None) -> dict:
                    env["fx"].effect("terminal-read")
                    return ok_outcome(1)
                read = await terminal["read"](action)
                env["fx"].effect("after-read-done")
                if read["status"] != "COMPLETE":
                    return read
                return ok_outcome(None)
            return await eval_verb_async(spec.get("after") or "ok", input_value, env)
        definition["after"] = after
    if spec.get("cleanup") != "none":
        async def cleanup(input_value: Any, actual: Any) -> None:
            env["fx"].effect(f"cleanup-{actual['kind']}")
            if spec.get("cleanup") == "throw":
                raise ScriptError("cleanup secret failure")
        definition["cleanup"] = cleanup
    project_spec = spec.get("project") or {"effect": "none"}
    if project_spec == "throw":
        def project(actual: Any) -> dict:
            env["fx"].effect("project")
            raise ScriptError(f"project secret failure on {actual['kind']}")
        definition["project"] = project
    elif project_spec == "async":
        async def project(actual: Any) -> dict:
            return {"effect": "none", "detail": actual["kind"]}
        definition["project"] = project
    elif project_spec == "invalid-effect":
        def project(actual: Any) -> dict:
            return {"effect": "bogus", "detail": None}
        definition["project"] = project
    else:
        def project(actual: Any) -> dict:
            env["fx"].effect("project")
            out = {"effect": project_spec["effect"]}
            if project_spec.get("receiptId") is not None:
                out["receiptId"] = project_spec["receiptId"]
            out["detail"] = project_spec.get("detail")
            return out
        definition["project"] = project
    if spec.get("knowledgeObservations") is not None:
        async def knowledge(input_value: Any, scope: Any) -> Any:
            env["fx"].effect("knowledge")
            outcome = await eval_verb_async(spec.get("knowledgeOutcome") or "ok", input_value, env)
            if outcome["status"] != "COMPLETE":
                return outcome
            return ok_outcome(spec["knowledgeObservations"])
        definition["knowledge"] = knowledge
    if spec.get("contextSpec") is not None:
        definition["context"] = lambda input_value=None: spec["contextSpec"]
    if spec.get("terminalReads") is not None:
        definition["terminalReads"] = spec["terminalReads"]
    if spec.get("replay") is not None:
        definition["replay"] = spec["replay"]
    return definition


def make_node_options(spec: dict, state: dict) -> dict:
    raw = spec.get("options") or {}
    return {
        "knowledge": {
            "maxItems": raw.get("maxItems", 0),
            "current": lambda: frame_of(state),
            "equal": lambda key, left, right: left is right,
        },
        "current": lambda: state["currentOk"] is not False,
    }


async def run_ops(ops: Any, env: dict, steps: list) -> None:
    for op in ops or []:
        await run_op(op, env, steps)


async def run_op(op: dict, env: dict, steps: list) -> None:
    ctx = env["ctxRef"] if op.get("target") is None else env["retained"][op["target"]]
    kind = op["op"]
    if kind == "log":
        env["log"].log(op["name"], op.get("detail") or {})
        return
    if kind == "effect":
        env["fx"].effect(op["name"])
        return
    if kind == "turns":
        for _ in range(op["n"]):
            await asyncio.sleep(0)
        return
    if kind == "bump":
        env["state"]["epoch"] += op.get("by", 1)
        return
    if kind == "set-current":
        env["state"]["currentOk"] = op["value"]
        return
    if kind == "snapshot":
        steps.append({"op": "remaining", **ctx.remaining()})
        return
    if kind == "invoke":
        env["fx"].effect("invoke")
        verb = op.get("verb") or "ok"
        if isinstance(verb, dict) and verb.get("v") == "value":
            action = lambda: verb["value"]
        else:
            action = lambda: eval_value_verb(verb, UNDEFINED, env)
        result = await ctx.invoke(action)
        steps.append({"op": "invoke", **proj_outcome(result)})
        return
    if kind == "invoke-outcome":
        env["fx"].effect("invoke-outcome")
        result = await ctx.invoke_outcome(outcome_callback(op["verb"], env, "invoke-outcome-action"))
        steps.append({"op": "invoke-outcome", **proj_outcome(result)})
        return
    if kind == "child":
        parent = ctx

        async def child_action(child: Any) -> Any:
            env["fx"].effect("child-enter")
            if op.get("retain") is not None:
                env["retained"][op["retain"]] = child
            previous = env["ctxRef"]
            env["ctxRef"] = child
            await run_ops(op.get("ops"), env, steps)
            env["ctxRef"] = previous
            return await eval_verb_async(op.get("return") or "ok", None, env)

        result = await parent.child(from_marker(op["depth"]), child_action)
        steps.append({"op": "child", **proj_outcome(result)})
        return
    if kind == "leaf":
        hooks: dict = {}
        for name in ("start", "run", "end"):
            verb = (op.get("hooks") or {}).get(name)
            if verb is None or verb == "none":
                continue
            if name == "run":
                def make_run(verb: Any) -> Any:
                    async def run_hook(arg: Any = None) -> Any:
                        env["fx"].effect("run")
                        env["log"].log("run", {})
                        return await eval_verb_async(verb, arg, env)
                    return run_hook
                hooks["run"] = make_run(verb)
            else:
                def make_hook(name: str, verb: Any) -> Any:
                    async def hook(arg: Any = None) -> None:
                        env["fx"].effect(name)
                        env["log"].log(name, {})
                        await eval_value_verb(verb, arg, env)
                    return hook
                hooks[name] = make_hook(name, verb)
        result = await ctx.leaf(hooks)
        steps.append({"op": "leaf", **proj_outcome(result)})
        return
    if kind == "work":
        async def work_action() -> Any:
            env["fx"].effect("work")
            return ok_outcome(op.get("value"))
        result = await ctx.work(from_marker(op["units"]), work_action)
        steps.append({"op": "work", **proj_outcome(result)})
        return
    if kind == "node":
        definition = make_node_definition(op, env)
        options = make_node_options(op, env["state"])
        result = await ctx.node(definition, op.get("input", 1), options)
        steps.append({"op": "node", **proj_outcome(result)})
        return
    if kind == "nodes-parallel":
        results = await asyncio.gather(*[
            ctx.node(make_node_definition(item, env), item.get("input", 1), make_node_options(item, env["state"]))
            for item in op["items"]
        ])
        steps.append({"op": "nodes-parallel", "results": [proj_outcome(r) for r in results]})
        return
    if kind == "record-decision":
        result = ctx.record_decision(op["input"])
        steps.append({
            "op": "record-decision",
            "result": None if (result["status"] != "COMPLETE" or result["value"] is UNDEFINED or is_undefined(result["value"])) else result["value"],
        })
        return
    if kind == "record-model-decision":
        result = ctx.record_model_decision(op["reason"], op["action"])
        steps.append({"op": "record-model-decision", **proj_outcome(result)})
        return
    if kind == "fire":
        async def fire_action() -> Any:
            for _ in range(op.get("turns", 4)):
                await asyncio.sleep(0)
            env["fx"].effect("fired")
            return op.get("value")
        env["fired"][op["name"]] = asyncio.ensure_future(ctx.invoke(fire_action))
        await asyncio.sleep(0)  # 对齐 TS：invoke 的同步前缀（预留与 begin）在 fire 即已执行
        steps.append({"op": "fire", "name": op["name"]})
        return
    if kind == "fire-child-leaf":
        async def leaf_action(child: Any) -> Any:
            turns = op.get("turns", 6)

            async def start() -> None:
                env["fx"].effect("start")
                for _ in range(turns):
                    await asyncio.sleep(0)

            async def run() -> dict:
                env["fx"].effect("run")
                return ok_outcome(1)

            async def end() -> None:
                env["fx"].effect("end")

            return await child.leaf({"start": start, "run": run, "end": end})

        env["fired"][op["name"]] = asyncio.ensure_future(ctx.child(0, leaf_action))
        await asyncio.sleep(0)
        steps.append({"op": "fire-child-leaf", "name": op["name"]})
        return
    if kind == "await-fired":
        result = await env["fired"][op["name"]]
        steps.append({"op": "await-fired", **proj_outcome(result)})
        return
    if kind == "borrow-workflow-scope":
        async def borrow_action(child: Any) -> Any:
            env["fx"].effect("borrow-enter")
            if op.get("retain") is not None:
                env["retained"][op["retain"]] = child
            previous = env["ctxRef"]
            env["ctxRef"] = child
            await run_ops(op.get("ops"), env, steps)
            env["ctxRef"] = previous
            return await eval_verb_async(op.get("return") or "ok", None, env)

        result = await _await(borrow_workflow_scope(ctx, op["depth"], borrow_action, op.get("local")))
        steps.append({"op": "borrow-workflow-scope", **proj_outcome(result)})
        return
    if kind == "borrow-unregistered":
        async def unregistered_action() -> dict:
            env["fx"].effect("borrow-action")
            return ok_outcome(1)
        result = await _await(borrow_workflow_scope({}, op.get("depth", 0), unregistered_action))
        steps.append({"op": "borrow-unregistered", **proj_outcome(result)})
        return
    if kind == "run-again":
        async def rerun_action() -> Any:
            env["fx"].effect("rerun-root")
            return await eval_verb_async(op.get("return") or "ok", None, env)
        result = await env["session"].run(rerun_action)
        steps.append({"op": "run-again", **proj_outcome(result)})
        return
    if kind == "model":
        profile_spec = op["profile"]
        # profile 按 id 缓存（引用身份），镜像真实调用方复用同一对象
        profile = env["get_profile"](profile_spec["id"])
        profile.update({
            "id": profile_spec["id"], "protocol": profile_spec["protocol"],
            "endpoint": "https://example.invalid/v1", "model": profile_spec["model"],
            "credential": lambda: "test-credential",
            "features": {"tools": False, "jsonSchema": False, "toolsWithJsonSchema": False},
            "limits": {
                "requestBytes": profile_spec["requestBytes"], "responseBytes": profile_spec["responseBytes"],
                "maxOutputTokens": profile_spec["maxOutputTokens"], "timeoutMs": 30000,
            },
        })
        request = {
            "system": "test", "input": [], "tools": [], "output": {"kind": "text"},
            "maxOutputTokens": op["request"]["maxOutputTokens"], "requestKey": op["request"]["key"],
            "action": op["request"]["action"], "reason": op["request"]["reason"],
        }
        usage = op.get("usage") or {"input": None, "output": None, "total": None, "kind": "unavailable"}
        action_verbs = op.get("actionVerbs")

        async def action_fn(id_: str, attempt: int, check: Any, signal: Any, stamp: str, prepared: Any) -> Any:
            env["fx"].effect(f"model-action-{op['request']['action']}")
            if action_verbs:
                verb = action_verbs[min(attempt - 1, len(action_verbs) - 1)]
                if verb["v"] == "ok":
                    return {"outcome": ok_outcome(verb["value"]), "usage": usage, "retryable": False}
                if verb["v"] == "overrun":
                    return {"outcome": stop_outcome("FAILED", "MODEL_OUTPUT_OVERRUN", "Model output overrun"), "usage": usage, "retryable": False}
                return {"outcome": stop_outcome("FAILED", verb["code"], verb["message"]), "usage": usage, "retryable": verb.get("retryable") is True}
            return {"outcome": ok_outcome(None), "usage": usage, "retryable": False}

        def prepare_fn(stamp_text: str, output_tokens: int) -> Any:
            env["fx"].effect("model-prepare")
            env["log"].log("model-prepare", {"outputTokens": output_tokens})
            return ok_outcome(None)

        result = await env["api"].managed_model_call(ctx, profile, request, prepare_fn, action_fn)
        steps.append({"op": "model", **proj_outcome(result)})
        return
        return
    if kind == "scope-info":
        steps.append({
            "op": "scope-info",
            "runIdSameAsRoot": ctx.run_id == env["root"].run_id,
            "scopeIdDiffersFromRoot": ctx.scope_id != env["root"].scope_id,
            "signalAborted": ctx.signal.aborted,
        })
        return
    raise RuntimeError(f"unknown op {op['op']}")


async def _await(value: Any) -> Any:
    if inspect.isawaitable(value):
        return await value
    return value


async def exec_plain_or_managed(plan: dict, log: Any, fx: Any) -> dict:
    steps: list = []
    state = make_fact_state(plan)
    views: list = []
    from domain_harness.session import _composition as _composition_module

    model_profiles: dict = {}

    def get_profile(pid: str) -> Any:
        """profile 按 id 缓存：实现以引用相等判断「同一 profile」（composition:351）。"""
        if pid not in model_profiles:
            model_profiles[pid] = {}
        return model_profiles[pid]

    env: dict = {"api": _composition_module, "state": state, "views": views, "fx": fx, "log": log,
                 "retained": {}, "fired": {}, "session": None, "root": None, "ctxRef": None,
                 "model_profiles": model_profiles, "get_profile": get_profile}
    limits_object = to_limits(plan["limits"])
    # TS `plan.control === undefined ? undefined : plan.control === null ? null : makeControl(...)`
    # （scenarios.mjs execPlainOrManaged，HYG2）：「键缺失」传 UNDEFINED 哨兵（会话缺省即无控制），
    # 显式 JSON null 原样传入 → 快照按 TS 属性读取顺序抛 V8 同文案 TypeError。
    if "control" in plan:
        raw_control = plan["control"]
        control_arg = None if raw_control is None else make_control(plan, state, log, fx)
    else:
        control_arg = UNDEFINED
    session = StandardWorkflowSession(limits_object, control_arg)
    env["session"] = session
    # 构造期快照语义：只改写运行时副本，计划本体保持构造期种子值（与 TS 解释器一致）。
    if plan.get("mutateLimitsAfter") is not None:
        for key, value in plan["mutateLimitsAfter"].items():
            limits_object[key] = value

    async def root_action(root: NativeWorkflowContext) -> Any:
        fx.effect("root-enter")
        env["root"] = root
        env["ctxRef"] = root
        env["retained"]["root"] = root
        await run_ops(plan.get("rootOps"), env, steps)
        return await eval_verb_async(plan.get("return") or "ok", None, env)

    result = await session.run(root_action, make_completion(plan, env))
    projection: dict = {"result": proj_outcome(result), "steps": steps}
    if views:
        projection["views"] = views
    if plan.get("postOps") is not None:
        post_steps: list = []
        await run_ops(plan["postOps"], env, post_steps)
        projection["post"] = post_steps
    if plan.get("projectDispositions") is True:
        projection["dispositions"] = [proj_observation(r) for r in session.dispositions()]
    if plan.get("projectFlow") is True:
        flow = session.execution_flow()
        projection["flow"] = {"status": flow["status"], "records": [proj_flow_record(r) for r in flow["records"]]}
    return projection


async def exec_route(plan: dict, args: list, log: Any) -> dict:
    def label(name: str) -> Any:
        def handler(outcome: dict) -> Any:
            log.log("route", {
                "status": outcome["status"],
                "code": None if outcome["status"] == "COMPLETE" else outcome["reason"]["code"],
            })
            if plan.get("handlerThrows") is True:
                raise ScriptError("route handler secret failure")
            value = _js_text(outcome.get("value")) if outcome["status"] == "COMPLETE" else outcome["reason"]["code"]
            return f"{name}:{value}"
        return handler

    outcome = args[0] if args else plan.get("outcome")
    exits_variant = plan.get("exits")
    if exits_variant == "complete-only":
        exits: dict = {"COMPLETE": label("done")}
    elif exits_variant == "reject-only":
        exits = {"REJECT": label("gate")}
    elif plan.get("asyncHandler") is True:
        async def complete_handler(o: dict) -> Any:
            return label("done")(o)
        exits = {
            "COMPLETE": complete_handler,
            "REJECT": label("reject"), "ASK": label("ask"), "WAIT": label("wait"),
            "UNKNOWN": label("unknown"), "FAILED": label("failed"),
        }
    else:
        exits = {
            "COMPLETE": label("done"),
            "REJECT": label("reject"), "ASK": label("ask"), "WAIT": label("wait"),
            "UNKNOWN": label("unknown"), "FAILED": label("failed"),
        }
    routed = await route_workflow_outcome(outcome, exits)
    return {"routed": routed}


async def exec_recognition(plan: dict, fx: Any) -> dict:
    steps: list = []
    quiet = {"fx": fx, "log": noop_log()}
    recognize_fn = outcome_callback(plan["recognize"], quiet, "recognize")
    if plan.get("recognizeTurns") is not None:
        inner = recognize_fn
        turns = plan["recognizeTurns"]

        async def gated() -> Any:
            for _ in range(turns):
                await asyncio.sleep(0)
            return await inner()

        recognize_fn = gated
    handle_fn = outcome_callback(plan["handle"], quiet, "handle")
    pending_b = None
    if plan.get("parallelB") is not None:
        parallel_b = plan["parallelB"]
        pending_b = run_recognition_handling(
            to_limits(parallel_b["limits"]),
            outcome_callback(parallel_b.get("recognize") or "ok", quiet, "b-recognize"),
            outcome_callback(parallel_b.get("handle") or "ok", quiet, "b-handle"),
        )
    result_a = await run_recognition_handling(to_limits(plan["limits"]), recognize_fn, handle_fn)
    steps.append({"op": "session-a", **proj_outcome(result_a)})
    if pending_b is not None:
        steps.append({"op": "session-b", **proj_outcome(await pending_b)})
    return {"steps": steps}


async def run_scenario(ctx: Any, args: list) -> Any:
    plan = expand_markers(ctx.doubles["plan"].plan)
    fx = ctx.doubles["fx"]
    log = ctx.doubles["log"]
    exec_mode = plan.get("exec")
    if exec_mode == "route":
        projection = await exec_route(plan, args, log)
    elif exec_mode == "recognition":
        projection = await exec_recognition(plan, fx)
    else:
        projection = await exec_plain_or_managed(plan, log, fx)
    return scrub(projection, {})
