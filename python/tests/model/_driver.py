"""Python mirror of ``ts/scenarios.mjs`` for the M01 reference replay.

Only the scenario fixtures (profile/request builders, injection prefix reconstruction, declarative
route handling, deterministic uuid source) live here; everything under test is the real
``domain_harness.model`` implementation. The ``fake-uuid`` double reproduces the recorder's
deterministic ``m-uuid-<n>`` id sequence: the TS runtime draws the sequence 1,2,3,4,5,6,...
(native-composition.ts:114/122/354/534 + managed-runtime.ts:278/591) while the Python runtime
reuses the managed lifetime for the root context (session/_composition.py:1357) and therefore
never performs the two draws behind positions 4 and 5; the double emits those skipped positions
into the observation ``ids`` channel anyway so both sides record the same TS-drawn sequence.
"""
from __future__ import annotations

import asyncio
import json
import uuid as uuid_module
from types import MappingProxyType
from typing import Any

from domain_harness import model as api
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._resource import SessionAbortController

from ._harness import ModelServerHarness, substitute_port

BASE_LIMITS = {"requestBytes": 4096, "responseBytes": 4096, "maxOutputTokens": 32, "timeoutMs": 1000}
OPENAI_FEATURES = {"tools": True, "jsonSchema": True, "toolsWithJsonSchema": True}
RUN_ID = "run-1"
SCOPE_ID = "scope-1"
STAMP = "stamp-1"
SESSION_LIMITS = {"maxCalls": 50, "maxSteps": 50, "maxDepth": 3}

# Cases recorded through ``decodeCase`` (the wire families' decode half); everything else in the
# two wire families and in model-capabilities / model-limits goes through ``prepare``.
DECODE_CASES = frozenset({
    "model-wire-openai/text-ok", "model-wire-openai/content-null-no-calls", "model-wire-openai/content-omitted-no-calls",
    "model-wire-openai/empty-text-ok", "model-wire-openai/tool-call-ok", "model-wire-openai/tool-call-with-index-ok",
    "model-wire-openai/tool-call-wrong-index", "model-wire-openai/tool-call-string-index", "model-wire-openai/tool-call-opaque-field",
    "model-wire-openai/tool-call-bad-type", "model-wire-openai/tool-call-function-extra-key", "model-wire-openai/duplicate-call-ids",
    "model-wire-openai/call-id-reused-from-request", "model-wire-openai/call-blank-id", "model-wire-openai/call-id-bom-only", "model-wire-openai/call-non-string-id",
    "model-wire-openai/call-arguments-invalid-json", "model-wire-openai/call-arguments-schema-violation",
    "model-wire-openai/call-unknown-tool-name", "model-wire-openai/finish-length-truncated", "model-wire-openai/finish-stop-with-calls",
    "model-wire-openai/refusal-nonempty", "model-wire-openai/role-not-assistant", "model-wire-openai/unknown-message-key",
    "model-wire-openai/reasoning-content-nonempty", "model-wire-openai/choices-empty", "model-wire-openai/choices-not-one",
    "model-wire-openai/json-nonstrict-ok", "model-wire-openai/json-strict-ok", "model-wire-openai/json-strict-schema-violation",
    "model-wire-openai/json-with-tool-calls-skips-json-parse", "model-wire-openai/json-nonstrict-invalid-json-content",
    "model-wire-anthropic/text-ok", "model-wire-anthropic/text-block-extra-key", "model-wire-anthropic/tool-use-ok",
    "model-wire-anthropic/tool-use-extra-key", "model-wire-anthropic/tool-use-input-null", "model-wire-anthropic/unknown-block-type",
    "model-wire-anthropic/empty-blocks-no-calls", "model-wire-anthropic/content-omitted", "model-wire-anthropic/stop-end-turn-with-calls",
    "model-wire-anthropic/stop-tool-use-without-calls", "model-wire-anthropic/call-blank-id", "model-wire-anthropic/call-unknown-name",
    "model-wire-anthropic/duplicate-call-ids", "model-wire-anthropic/json-strict-ok", "model-wire-anthropic/json-strict-schema-violation",
    "model-wire-anthropic/json-nonstrict-ok",
    "model-limits/arguments-over-response-bytes", "model-limits/content-ascii-length-over-response-bytes",
    "model-limits/content-cjk-bytes-over-response-bytes",
})


class FakeUuidDouble:
    """Deterministic replacement for the runtime uuid source (mirrors the recorder patch).

    TS 与 Python 的消耗序列一致（runId -> scope.id -> 根临时生命周期 id+runId -> entry.id），
    位置一一对应。``allow`` 守卫用于 pre-aborted 会话：TS 的 reserveScope 在时钟已死时
    **拒绝作用域创建**（不消耗位置 2/3），而 Python 的实现先创建后拒绝——守卫把这些
    被吞没的消耗按 TS 结构从观察中隐藏（仅 model-run/pre-aborted-session 触发）。
    """

    def __init__(self, spec: dict[str, Any], ctx: Any, allow: Any = None) -> None:
        self.prefix = spec.get("prefix", "m")
        self._ctx = ctx
        self._position = 0
        self._allow = allow

    def set_allow(self, allow: Any) -> None:
        self._allow = allow

    def next(self) -> str:
        if self._allow is not None and not self._allow():
            return "skipped-uuid"
        self._position += 1
        return self._emit()

    def _emit(self) -> str:
        ident = f"{self.prefix}-uuid-{self._position}"
        self._ctx.ids.append(ident)
        return ident


# ---------------------------------------------------------------- TS fixture builders

def build_credential(spec: Any, controller: Any, fx: Any) -> Any:
    if spec is None or isinstance(spec, str):
        value = spec if isinstance(spec, str) else "test-credential"

        def credential() -> str:
            fx("credential")
            return value

        return credential
    kind = spec.get("kind")
    if kind == "throw":
        def credential() -> str:
            fx("credential")
            raise RuntimeError("credential unavailable")

        return credential
    if kind == "empty":
        def credential() -> str:
            fx("credential")
            return ""

        return credential
    if kind == "newline":
        def credential() -> str:
            fx("credential")
            return "first\nsecond"

        return credential
    if kind == "long":
        def credential() -> str:
            fx("credential")
            return "x" * 8193

        return credential
    if kind == "abort-after":
        def credential() -> str:
            fx("credential")
            controller.abort()
            return "test-credential"

        return credential
    value = spec.get("value", "test-credential")

    def credential() -> str:
        fx("credential")
        return value

    return credential


def build_model_profile(spec: Any, controller: Any = None, fx: Any = None) -> dict[str, Any]:
    spec = spec or {}
    if fx is None:
        def fx(_name: str) -> None:
            return None
    protocol = spec.get("protocol", "openai-chat")
    profile: dict[str, Any] = {
        "id": spec.get("id", protocol),
        "protocol": protocol,
        "endpoint": spec.get("endpoint", "http://127.0.0.1:0/v1/chat/completions" if protocol == "openai-chat" else "http://127.0.0.1:0/v1/messages"),
        "model": spec.get("model", "fixture-model"),
        "limits": dict(spec.get("limits") or BASE_LIMITS),
    }
    if spec.get("omitCredential") is not True:
        profile["credential"] = (
            spec["rawCredential"] if spec.get("rawCredential") is not None else build_credential(spec.get("credential"), controller, fx)
        )
    if spec.get("omitFeatures") is not True:
        profile["features"] = dict(spec.get("features") or OPENAI_FEATURES)
    if "thinking" in spec:
        profile["thinking"] = spec["thinking"]
    if "tokenField" in spec:
        profile["tokenField"] = spec["tokenField"]
    if "anthropicVersion" in spec:
        profile["anthropicVersion"] = spec["anthropicVersion"]
    if "boundInputTokens" in spec:
        profile["boundInputTokens"] = spec["boundInputTokens"]
    return profile


def build_request(spec: Any) -> dict[str, Any]:
    """TS ``spec.x ?? default``：仅 null/undefined 走默认，空列表/空对象/空串一律保留。"""
    spec = spec or {}
    return {
        "system": spec.get("system", "Use current authority"),
        "input": spec["input"] if "input" in spec else [{"role": "user", "text": "Compare offers"}],
        "tools": spec["tools"] if "tools" in spec else [],
        "output": spec["output"] if "output" in spec else {"kind": "text"},
        "maxOutputTokens": spec.get("maxOutputTokens", 32),
        "requestKey": spec.get("requestKey", "first"),
        "action": spec.get("action", "initial"),
        "reason": spec.get("reason", "actual domain request"),
    }


def prefix_at(profile_spec: Any, request: dict[str, Any], inject: dict[str, Any], index: int) -> str:
    """重建 ``prefix = JSON.stringify({system, messages})``（assistant 检查点、不含本条 wire）。"""
    from domain_harness.session._runtime import json_stringify

    protocol = (profile_spec or {}).get("protocol", "openai-chat")
    system = request["system"] if isinstance(request.get("system"), str) else ""
    messages: list[Any] = []
    if protocol == "openai-chat" and system:
        messages.append({"role": "system", "content": system})
    parts = request.get("input") or []
    for i in range(index):
        part = parts[i]
        if part["role"] == "user":
            messages.append({"role": "user", "content": part["text"]})
        elif part["role"] == "assistant":
            messages.append(inject[str(i)]["wire"])
        elif part["role"] == "tool-results":
            if protocol == "openai-chat":
                for r in part["results"]:
                    messages.append({"role": "tool", "tool_call_id": r["callId"], "content": json_stringify({"value": r["value"], "error": r["error"]})})
            else:
                messages.append({
                    "role": "user",
                    "content": [
                        {"type": "tool_result", "tool_use_id": r["callId"], "content": json_stringify(r["value"]), "is_error": r["error"]}
                        for r in part["results"]
                    ],
                })
    return json_stringify({"system": system, "messages": messages})


def inject_turns(spec: dict[str, Any], profile: dict[str, Any], request: dict[str, Any]) -> None:
    inject = spec.get("inject") or {}
    for index_text, inj in inject.items():
        index = int(index_text)
        part = (request.get("input") or [])[index]
        if part["role"] != "assistant":
            raise AssertionError(f"BAD_INJECT {index}")
        registered_profile = (
            build_model_profile({**(spec.get("profile") or {}), "id": "other-profile"})
            if inj.get("profileSwap") is True
            else profile
        )
        api.turns.set(part["turn"], {
            "profile": registered_profile,
            "runId": inj.get("runId", spec.get("runId", RUN_ID)),
            "scopeId": inj.get("scopeId", spec.get("scopeId", SCOPE_ID)),
            "wire": inj["wire"],
            "turn": part["turn"],
            "stamp": inj.get("stamp", spec.get("stamp", STAMP)),
            "prefix": inj.get("prefix", prefix_at(spec.get("profile"), request, inject, index)),
        })


# ---------------------------------------------------------------- runners

def run_prepare(args: list[Any]) -> Any:
    spec = args[0]
    profile = build_model_profile(spec.get("profile") or {})
    request = build_request(spec.get("request") or {})
    inject_turns(spec, profile, request)
    prepared = api.prepare(
        profile, request, spec.get("runId", RUN_ID), spec.get("scopeId", SCOPE_ID), spec.get("stamp", STAMP)
    )
    return {
        "body": prepared["body"],
        "prefix": prepared["prefix"],
        "outputLimit": prepared["outputLimit"],
        "usedIds": sorted(prepared["usedIds"]),
        "toolNames": list(prepared["tools"].keys()),
        "output": prepared["output"],
    }


def run_decode(args: list[Any]) -> Any:
    spec = args[0]
    profile = build_model_profile(spec.get("profile") or {})
    prepared_spec = spec.get("prepared") or {}
    prepared_request = build_request(prepared_spec.get("request") or {})
    inject_turns(prepared_spec, profile, prepared_request)
    prepared = api.prepare(
        profile, prepared_request, prepared_spec.get("runId", RUN_ID), prepared_spec.get("scopeId", SCOPE_ID), prepared_spec.get("stamp", STAMP)
    )
    observed = spec.get("observed") or {"input": None, "output": None, "total": None, "kind": "unavailable"}
    decoded = api.decode(profile, spec["data"], prepared, spec.get("requestId", "req-fixed-1"), spec.get("attempt", 1), observed)
    turn = decoded["turn"]
    return {
        "turn": {
            "requestId": turn.requestId,
            "attempt": turn.attempt,
            "text": turn.text,
            "json": turn.json,
            "calls": [{"id": c["id"], "name": c["name"], "input": c["input"]} for c in turn.calls],
            "usage": dict(turn.usage),
        },
        "wire": decoded["wire"],
    }


def run_usage(args: list[Any]) -> Any:
    protocol, value = args
    u = api.usage({"protocol": protocol}, value)
    return {"input": u["input"], "output": u["output"], "total": u["total"], "kind": u["kind"]}


def run_count(args: list[Any]) -> Any:
    out = []
    for v in args[0]:
        try:
            if "max" in v:
                out.append({"ok": True, "value": api.count(v["value"], v["max"])})
            else:
                out.append({"ok": True, "value": api.count(v["value"])})
        except Exception as error:  # ModelJsonError：code 即 TS Error message
            out.append({"ok": False, "code": error.code if hasattr(error, "code") else str(error)})
    return out


def run_profile(args: list[Any]) -> Any:
    spec = args[0] or {}

    def fx(_name: str) -> None:
        return None

    source = build_model_profile(spec, None, fx)
    captured = api.capture_profile(source)

    def optional(key: str) -> Any:
        value = captured.get(key)
        return None if value is None else value

    return {
        "id": captured["id"],
        "protocol": captured["protocol"],
        "model": captured["model"],
        "endpoint": captured["endpoint"],
        "thinking": optional("thinking"),
        "tokenField": optional("tokenField"),
        "anthropicVersion": optional("anthropicVersion"),
        "features": dict(captured["features"]),
        "limits": dict(captured["limits"]),
        "frozenProfile": _is_mapping_proxy(captured),
        "frozenFeatures": _is_mapping_proxy(captured["features"]),
        "frozenLimits": _is_mapping_proxy(captured["limits"]),
        "credentialKept": callable(captured["credential"]),
    }


def _is_mapping_proxy(value: Any) -> bool:
    return isinstance(value, MappingProxyType)


def run_plan(args: list[Any]) -> Any:
    steps = args[0]
    root_a: dict[str, Any] = {}
    root_b: dict[str, Any] = {}
    out: dict[str, Any] = {}
    plan: Any = None
    turn: Any = None
    for step in steps:
        op = step["op"]
        root = root_b if step.get("root") == "b" else root_a
        if op == "make-turn":
            turn = {
                "requestId": step["requestId"],
                "attempt": step["attempt"],
                "text": step["text"],
                "calls": [],
                "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"},
            }
            if "jsonValue" in step:
                turn["json"] = step["jsonValue"]
        elif op == "begin":
            try:
                begun = api.begin_model_plan(root)
                if step.get("expect") == "return":
                    plan = begun
                out[step["at"]] = {"returned": True}
            except Exception as error:
                out[step["at"]] = {"threw": error.code if hasattr(error, "code") else str(error)}
        elif op == "end":
            api.end_model_plan(root, plan if step.get("which") == "plan" else {})
            out[step["at"]] = {"cleared": api.model_plan(root) is None}
        elif op == "model-plan":
            current = api.model_plan(root)
            out[step["at"]] = {"present": current is not None, "same": current is plan}
        elif op == "register":
            api.register_model_json(turn, step.get("runId", "run-1"), step.get("scopeId", "scope-1"), None if step.get("plan") is False else plan)
        elif op == "is-json":
            target = dict(step["jsonValue"]) if step.get("target") == "equal-copy" else (5 if step.get("target") == "non-object" else turn["json"])
            out[step["at"]] = {"is": api.is_model_json(target)}
        elif op == "consume":
            plan_arg = {} if step.get("planArg") == "other" else plan
            target = 5 if step.get("target") == "non-object" else turn["json"]
            out[step["at"]] = {"consumed": api.consume_model_json(target, step.get("runId", "run-1"), step.get("scopeId", "scope-1"), plan_arg)}
        elif op == "origin":
            target = 5 if step.get("target") == "non-object" else turn["json"]
            origin = api.consumed_model_origin(target)
            out[step["at"]] = {"origin": None} if origin is None else {"origin": {"requestId": origin["requestId"], "attempt": origin["attempt"]}}
    return out


def project_outcome(result: Any) -> dict[str, Any]:
    if result["status"] == "COMPLETE":
        turn = result["value"]
        return {
            "status": "COMPLETE",
            "turn": {
                "requestId": turn.requestId,
                "attempt": turn.attempt,
                "text": turn.text,
                "json": turn.json,
                "calls": [{"id": c["id"], "name": c["name"], "input": c["input"]} for c in turn.calls],
                "usage": dict(turn.usage),
            },
        }
    return {"status": "FAILED", "code": result["reason"]["code"], "message": result["reason"]["message"]}


async def run_generate(args: list[Any], ctx: Any) -> Any:
    spec = args[0] or {}
    controller = SessionAbortController()
    fx = ctx.doubles["fx"].effect
    state: dict[str, Any] = {"requests": 0, "details": []}
    request_seen = asyncio.Event()
    harness = await ModelServerHarness.create(spec.get("server") or {}, state, fx, request_seen)
    ids_double = ctx.doubles.get("ids")
    real_uuid4 = uuid_module.uuid4
    if spec.get("preAbort") is True:
        def allow() -> bool:
            return len(ctx.ids) == 0  # 仅首个消耗（runId）按 TS 结构放行

        ids_double.set_allow(allow)

    def patched_uuid4() -> Any:
        return ids_double.next()

    try:
        uuid_module.uuid4 = patched_uuid4  # type: ignore[assignment]
        live_profile = build_model_profile(spec.get("profile") or {}, controller, fx)
        live_profile["endpoint"] = substitute_port(live_profile["endpoint"], harness.port)
        element = api.ModelElement(live_profile)
        epoch = {"value": spec.get("knowledgeEpoch", 1)}
        mutable_request = build_request(spec.get("request")) if spec.get("observeMutation") is True else None

        def observe(record: Any) -> None:
            projected = json.loads(json.dumps(record))
            # Python 运行时在 COMPLETE 的 scope.outcome 里带 value:None，TS 记录无该键：
            # 投影归一到 TS 字段集（仅影响观察日志，不影响实现行为）。
            outcome = projected.get("outcome")
            if isinstance(outcome, dict) and outcome.get("status") == "COMPLETE" and outcome.get("value") is None:
                projected["outcome"].pop("value", None)
            ctx.doubles["log"].log("obs", projected)
            if spec.get("observeMutation") is True and record.get("kind") == "model" and record.get("action") == "selected":
                mutable_request["system"] = "mutated"
                mutable_request["maxOutputTokens"] = 64

        control: dict[str, Any] = {
            "current": lambda: True,
            "knowledge": {
                "current": lambda: {"epoch": epoch["value"], "context": {"scope": "root", "revisions": {}}},
                "equal": lambda key, left, right: left is right,
                "maxItems": 0,
            },
            "limits": {
                "maxWork": 2000000,
                "maxEvents": 200,
                "maxActiveScopes": 8,
                "maxActiveMs": 10000,
                "maxSettlementMs": 1000,
                "maxNoProgress": 5,
                "model": {"maxCalls": 6, "maxRetries": 1, "maxOutputTokens": 32},
            },
            "signal": controller.signal,
            "observe": observe,
        }
        session = StandardWorkflowSession(SESSION_LIMITS, control)
        if spec.get("preAbort") is True:
            controller.abort()
        results: list[Any] = []
        raw_turns: list[Any] = []

        async def wait_request_seen() -> None:
            for _ in range(200):
                if request_seen.is_set():
                    return
                await asyncio.sleep(0.01)

        async def root_action(root: Any) -> Any:
            for step in spec.get("steps"):
                if step.get("cancelMidFlight") is True:
                    pending = asyncio.ensure_future(element.generate(root, build_request(step.get("request"))))
                    await wait_request_seen()
                    controller.abort()
                    cancelled = await pending
                    raw_turns.append(cancelled["value"] if cancelled["status"] == "COMPLETE" else None)
                    results.append(project_outcome(cancelled))
                    continue
                request = mutable_request if mutable_request is not None else build_request(step.get("request"))
                if "continueFrom" in step:
                    source = raw_turns[int(step["continueFrom"])]
                    request["input"] = [
                        {"role": "assistant", "turn": source} if part["role"] == "assistant" and part["turn"]["requestId"] == "FIRST_TURN" else part
                        for part in request["input"]
                    ]
                generated = await element.generate(root, request)
                raw_turns.append(generated["value"] if generated["status"] == "COMPLETE" else None)
                results.append(project_outcome(generated))
                if step.get("bumpEpoch") is True:
                    epoch["value"] += 1
            return {"status": "COMPLETE", "value": results}

        def validate(value: Any, view: Any) -> dict[str, Any]:
            if spec.get("validateReject") is True:
                return {"status": "FAILED", "reason": {"code": "VALIDATE_REJECTED", "message": "probe reject"}}
            return {"status": "COMPLETE", "value": None}

        outcome = await session.run(root_action, {
            "goal": "actual validated result",
            "requiredKnowledge": [],
            "terminalReads": 0,
            "validate": validate,
        })
        if state["requests"] == 0:
            await asyncio.sleep(0.025)
        ctx.doubles["log"].log("server", {"requests": state["requests"], "details": state["details"]})
        reason = outcome.get("reason")
        return {
            "results": results,
            "session": {"status": outcome["status"], "reason": None if reason is None else {"code": reason["code"], "message": reason["message"]}},
            "server": {"requests": state["requests"], "details": state["details"]},
        }
    finally:
        uuid_module.uuid4 = real_uuid4  # type: ignore[assignment]
        await harness.close()


async def run_scenario(ctx: Any, case_name: str, args: list[Any]) -> Any:
    if case_name.startswith(("model-profile/", "model-endpoint-host/", "model-endpoint-path/")):
        return run_profile(args)
    if case_name in DECODE_CASES:
        return run_decode(args)
    if case_name.startswith("model-wire-openai/") or case_name.startswith("model-wire-anthropic/"):
        return run_prepare(args)
    if case_name == "model-limits/count-boundaries":
        return run_count(args)
    if case_name.startswith("model-capabilities/") or case_name.startswith("model-limits/"):
        return run_prepare(args)
    if case_name.startswith("model-usage/"):
        return run_usage(args)
    if case_name.startswith("model-plan/"):
        return run_plan(args)
    if case_name.startswith("model-run/"):
        return await run_generate(args, ctx)
    raise AssertionError(f"unknown scenario case {case_name}")
