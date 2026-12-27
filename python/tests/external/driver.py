"""Python candidate driver mirroring the N01 TS scenario runners (ts/scenarios.mjs, final form).

Each function replays one reference record against ``domain_harness.external``: endpoint cases
drive ``WorkflowEndpointElement``; invoke cases drive ``ExternalWorkflowElement`` inside a W02
``StandardWorkflowSession`` with an in-memory declarative transport; transport and invoke-http
cases drive ``http_workflow_transport`` against the loopback harness. Observation payloads
(``recording-log`` events, ``effect-counter`` effects, projections) mirror the TS shapes exactly;
random values (correlation, run/scope ids) are pinned by form markers and booleans only.
"""
from __future__ import annotations

import asyncio
import inspect
import re
from typing import Any

from dh_oracle import decode, diff_observation, load_records, records
from dh_oracle.doubles import Context
from dh_oracle.observe import aobserve

from domain_harness.base import UNDEFINED
from domain_harness.external import (
    ExternalWorkflowElement,
    WorkflowEndpointElement,
    http_workflow_transport,
)
from domain_harness.http import HttpElement
from domain_harness.session import StandardWorkflowSession

from .helpers import EXTERNAL_DOUBLES_PATH, EXTERNAL_REFERENCE_A
from .loopback import ExternalHarness, sub_value, uid_form

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
PIN = "a1c3e5f7b2d4c6e8a1c3e5f7b2d4c6e8a1c3e5f7b2d4c6e8a1c3e5f7b2d4c6e8"
ID = {"contract": "contracts.n01.external", "revision": "v1.0.0", "packagePin": PIN}


class _DriverError(Exception):
    """携带错误码的普通 JS ``Error`` 等价物（name='Error'）。"""

    name = "Error"


class _DriverThrow(Exception):
    """TS ``throw <非 Error 值>``：只进 catch-all，值本身从不进入投影。"""


def err_json(error: Exception) -> dict[str, Any]:
    name = getattr(error, "name", None)
    if not isinstance(name, str):
        name = type(error).__name__
    return {"name": name, "message": str(error)}


def norm_outcome(outcome: Any) -> dict[str, Any]:
    if not isinstance(outcome, dict):
        return {"kind": "raw", "value": None if outcome is UNDEFINED else outcome}
    status = outcome.get("status")
    out: dict[str, Any] = {"kind": "outcome", "status": status if isinstance(status, str) else None}
    if "value" in outcome:
        out["value"] = outcome["value"]
    reason = outcome.get("reason")
    reason_object = isinstance(reason, dict)
    out["reasonCode"] = reason["code"] if reason_object and isinstance(reason.get("code"), str) else None
    out["reasonMessage"] = reason["message"] if reason_object and isinstance(reason.get("message"), str) else None
    return out


def norm_reply(reply: dict[str, Any]) -> dict[str, Any]:
    return {
        "contract": reply.get("contract"),
        "revision": reply.get("revision"),
        "packagePin": reply.get("packagePin"),
        "correlation": reply.get("correlation"),
        "parentRun": reply.get("parentRun"),
        "parentScope": reply.get("parentScope"),
        "childRun": uid_form(reply.get("childRun")),
        "childScope": uid_form(reply.get("childScope")),
        "childDistinct": reply.get("childRun") != reply.get("childScope"),
        "outcome": norm_outcome(reply.get("outcome")),
    }


def request_facts(q: dict[str, Any], signal: Any) -> dict[str, Any]:
    aborted = bool(signal is not None and getattr(signal, "aborted", False) is True)
    correlation = q.get("correlation")
    return {
        "contract": q.get("contract"),
        "revision": q.get("revision"),
        "packagePin": q.get("packagePin"),
        "correlation": uid_form(correlation),
        "parentRun": uid_form(q.get("parentRun")),
        "parentScope": uid_form(q.get("parentScope")),
        "parentFormsDistinct": q.get("parentRun") != q.get("parentScope"),
        "correlationIsUuid": isinstance(correlation, str) and _UUID_RE.fullmatch(correlation) is not None,
        "signalAborted": aborted,
        "input": q.get("input"),
    }


# ---------------------------------------------------------------- endpoint family


def build_endpoint_options(spec: dict[str, Any], ctx: Context) -> Any:
    if spec.get("optionsNull") is True:
        return None
    options: dict[str, Any] = {}
    raw_identity = spec.get("identity")
    if raw_identity != "absent":
        if raw_identity is None:
            options["identity"] = None
        elif isinstance(raw_identity, dict):
            options["identity"] = dict(raw_identity)
        else:
            options["identity"] = {}
    raw_limits = spec.get("limits")
    if raw_limits != "absent":
        options["limits"] = dict(raw_limits) if isinstance(raw_limits, dict) else {}
    authorize = spec.get("authorize")
    if authorize != "absent":
        if authorize == "nonfn":
            options["authorize"] = 42
        else:
            def authorize_fn(request: dict[str, Any], _ctx: Context = ctx, _spec: dict = spec) -> Any:
                _ctx.doubles["counter"].effect("authorize")
                _ctx.doubles["log"].log("authorize", {
                    "contract": request.get("contract"),
                    "revision": request.get("revision"),
                    "packagePin": request.get("packagePin"),
                    "correlation": request.get("correlation"),
                    "parentRun": request.get("parentRun"),
                    "parentScope": request.get("parentScope"),
                    "input": request.get("input"),
                    "keyCount": len(request),
                })
                if _spec["authorize"] == "throw":
                    raise _DriverError("AUTHORIZE_EXPLODED")
                return _spec["authorize"]

            options["authorize"] = authorize_fn
    handle = spec.get("handle")
    if handle != "absent":
        if handle == "nonfn":
            options["handle"] = "not-a-function"
        else:
            def handle_fn(input_value: Any, root: Any, _ctx: Context = ctx, _spec: dict = spec) -> Any:
                return _endpoint_handle_body(input_value, root, _ctx, _spec)

            options["handle"] = handle_fn
    return options


async def _endpoint_handle_body(input_value: Any, root: Any, ctx: Context, spec: dict[str, Any]) -> Any:
    ctx.doubles["counter"].effect("handle")
    ctx.doubles["log"].log("handle-input", {"input": None if input_value is UNDEFINED else input_value})
    ctx.doubles["log"].log("handle-root", {
        "runIdForm": uid_form(root.run_id),
        "scopeIdForm": uid_form(root.scope_id),
        "runNeScope": root.run_id != root.scope_id,
        "signalAborted": bool(root.signal.aborted),
    })
    mode = spec["handle"]
    if mode == "throw":
        raise _DriverError("HANDLE_EXPLODED")
    if mode == "child-invoke":
        return await root.invoke_outcome(_constant_outcome_action(spec))
    if mode == "raw":
        return spec["handleRaw"]
    return sub_value(spec["handleOutcome"], {})


def _constant_outcome_action(spec: dict[str, Any]):
    async def action() -> Any:
        return sub_value(spec["handleOutcome"], {})

    return action


async def run_endpoint_case(spec: dict[str, Any], ctx: Context) -> dict[str, Any]:
    projection: dict[str, Any] = {}
    try:
        options = build_endpoint_options(spec, ctx)
        endpoint = WorkflowEndpointElement(options)
        projection["constructed"] = True
    except Exception as error:  # 构造失败进投影（TS 同）。
        projection["constructed"] = False
        projection["ctorError"] = err_json(error)
        return projection
    try:
        projection["reply"] = norm_reply(await endpoint.handle(spec["raw"]))
    except Exception as error:
        projection["error"] = err_json(error)
    return projection


# ---------------------------------------------------------------- invoke family


def make_current(spec: dict[str, Any], ctx: Context):
    values = spec.get("currentValues") or [True]
    index = {"i": 0}

    def current() -> bool:
        ctx.doubles["counter"].effect("current")
        value = values[index["i"]] if index["i"] < len(values) else values[len(values) - 1]
        index["i"] += 1
        return value

    return current


def make_verify(spec: dict[str, Any], ctx: Context):
    def verify(value: Any, reply: dict[str, Any]) -> Any:
        ctx.doubles["counter"].effect("verify")
        outcome = reply.get("outcome")
        outcome_status = (
            outcome.get("status")
            if isinstance(outcome, dict) and isinstance(outcome.get("status"), str)
            else None
        )
        ctx.doubles["log"].log("verify", {
            "value": None if value is UNDEFINED else value,
            "replyCorrelation": uid_form(reply.get("correlation")),
            "replyChildRun": uid_form(reply.get("childRun")),
            "outcomeStatus": outcome_status,
        })
        if spec["verify"] == "throw":
            raise _DriverError("VERIFY_EXPLODED")
        return spec["verify"]

    return verify


def build_external(spec: dict[str, Any], ctx: Context, transport_override: Any = None) -> ExternalWorkflowElement:
    raw_identity = spec.get("identity")
    # TS ``spec.identity === null ? null : {...spec.identity}``：非对象展开为 {}。
    if raw_identity is None:
        identity = None
    elif isinstance(raw_identity, dict):
        identity = dict(raw_identity)
    else:
        identity = {}
    transport = spec.get("transport")
    if transport == "absent":
        return ExternalWorkflowElement(identity)
    if transport == "nonfn":
        return ExternalWorkflowElement(identity, 42)

    def raw_transport(q: dict[str, Any], signal: Any) -> Any:
        return _memory_transport_body(spec, ctx, q, signal)

    return ExternalWorkflowElement(identity, transport_override if transport_override is not None else raw_transport)


async def _memory_transport_body(spec: dict[str, Any], ctx: Context, q: dict[str, Any], signal: Any) -> Any:
    ctx.doubles["counter"].effect("transport")
    ctx.doubles["log"].log("request", request_facts(q, signal))
    # TS 的 ``await transport(...)`` 即便立即 resolve 也让出一个微任务；sleep(0) 复刻该交错，
    # 使并行用例的事件顺序（request, request, verify, verify）与 TS 一致。
    await asyncio.sleep(0)
    mode = spec["transport"]
    transport_spec = spec.get("transportSpec") or {}
    if mode == "reject":
        raise _DriverError(transport_spec.get("errorCode"))
    if mode == "reject-non-error":
        raise _DriverThrow(transport_spec.get("errorCode"))
    delay = transport_spec.get("delayMs") or 0
    if delay > 0:
        await asyncio.sleep(delay / 1000.0)
    if mode == "delay-reject":
        raise _DriverError(transport_spec.get("errorCode"))
    return sub_value(transport_spec.get("reply"), q)


async def invoke_via_session(spec: dict[str, Any], ctx: Context, external: ExternalWorkflowElement) -> list[dict[str, Any]]:
    session = StandardWorkflowSession(dict(spec["limits"]))
    invoke_input = sub_value(spec.get("input"), {})

    def single(root: Any) -> Any:
        return external.invoke(root, invoke_input, make_current(spec, ctx), make_verify(spec, ctx))

    def parallel(count: int):
        async def run(root: Any) -> list[Any]:
            invokes = [
                external.invoke(root, invoke_input, make_current(spec, ctx), make_verify(spec, ctx))
                for _ in range(count)
            ]
            return await asyncio.gather(*invokes)

        return run

    def sequential(count: int):
        async def run(root: Any) -> list[Any]:
            outcomes: list[Any] = []
            for _ in range(count):
                outcomes.append(
                    await external.invoke(root, invoke_input, make_current(spec, ctx), make_verify(spec, ctx))
                )
            return outcomes

        return run

    if spec.get("parallel"):
        action = parallel(int(spec["parallel"]))
    elif spec.get("sequential"):
        action = sequential(int(spec["sequential"]))
    else:
        action = single
    result = await session.run(action)
    items = result if (spec.get("parallel") or spec.get("sequential")) else [result]
    return [norm_outcome(item) for item in items]


async def run_invoke_case(spec: dict[str, Any], ctx: Context) -> dict[str, Any]:
    projection: dict[str, Any] = {}
    try:
        external = build_external(spec, ctx)
        projection["constructed"] = True
    except Exception as error:
        projection["constructed"] = False
        projection["ctorError"] = err_json(error)
        return projection
    projection["outcomes"] = await invoke_via_session(spec, ctx, external)
    return projection


# ---------------------------------------------------------------- loopback families


def substitute_port(url: Any, port: int) -> Any:
    if not isinstance(url, str):
        return url
    return url.replace("127.0.0.1:0", f"127.0.0.1:{port}")


async def run_transport_case(spec: dict[str, Any], ctx: Context) -> dict[str, Any]:
    spec_headers = spec.get("headers")
    harness = await ExternalHarness(spec.get("route") or {}, spec_headers if isinstance(spec_headers, dict) else None).start()
    try:
        projection: dict[str, Any] = {}
        try:
            element = HttpElement(dict(spec["httpLimits"]))
            live_url = substitute_port(spec["url"], harness.port)
            if spec_headers == "absent":
                transport = http_workflow_transport(element, live_url)
            else:
                transport = http_workflow_transport(element, live_url, spec_headers)
            projection["constructed"] = True
        except Exception as error:
            projection["constructed"] = False
            projection["ctorError"] = err_json(error)
            return projection
        q = {
            **ID,
            "correlation": "corr-direct-1",
            "parentRun": "run-direct-1",
            "parentScope": "scope-direct-1",
            "input": spec.get("input") if spec.get("input") is not UNDEFINED else None,
        }
        signal = None
        if spec.get("signal") == "preabort":
            controller = FakeAbortController()
            controller.abort()
            signal = controller.signal
        try:
            pending = transport(q, signal)
            if inspect.isawaitable(pending):
                pending = await pending
            result = {"kind": "return", "value": None if pending is UNDEFINED else pending}
        except Exception as error:
            result = {"kind": "throw", "value": err_json(error)}
        await _race_request_seen(harness)
        ctx.doubles["log"].log("server", {"requests": harness.state["requests"], "details": harness.state["details"]})
        projection["result"] = result
        return projection
    finally:
        await harness.close()


async def run_invoke_http_case(spec: dict[str, Any], ctx: Context) -> dict[str, Any]:
    spec_headers = spec.get("headers")
    harness = await ExternalHarness(spec.get("route") or {}, spec_headers if isinstance(spec_headers, dict) else None).start()
    try:
        projection: dict[str, Any] = {}
        try:
            element = HttpElement(dict(spec["httpLimits"]))
            raw = http_workflow_transport(element, substitute_port(spec["url"], harness.port), spec_headers)

            def wrapped(q: dict[str, Any], signal: Any) -> Any:
                return _logged_transport(raw, q, signal, ctx)

            outer = dict(spec)
            outer["transport"] = "reply"
            outer["transportSpec"] = {"reply": {}}
            external = build_external(outer, ctx, wrapped)
            projection["constructed"] = True
        except Exception as error:
            projection["constructed"] = False
            projection["ctorError"] = err_json(error)
            return projection
        projection["outcomes"] = await invoke_via_session(spec, ctx, external)
        await _race_request_seen(harness)
        ctx.doubles["log"].log("server", {"requests": harness.state["requests"], "details": harness.state["details"]})
        return projection
    finally:
        await harness.close()


async def _logged_transport(raw: Any, q: dict[str, Any], signal: Any, ctx: Context) -> Any:
    ctx.doubles["counter"].effect("transport")
    ctx.doubles["log"].log("request", request_facts(q, signal))
    return await raw(q, signal)


async def _race_request_seen(harness: ExternalHarness) -> None:
    """等待服务端计数事件；25 ms 宽限只服务于「请求永远不会到达」的用例（客户端校验先于
    发送、连接即被复位、预中止），这些用例的计数恒为 0，等待时长不影响结果。凡有响应的
    用例，服务端计数在写出响应前同步完成且 ``request_seen`` 先于客户端结果触发，因此该
    宽限窗口不可能造成计数偏小（与 B07 驱动的 ``sleep(25)`` 同一理由）。"""
    seen_task = asyncio.create_task(harness.request_seen.wait())
    grace_task = asyncio.create_task(asyncio.sleep(0.025))
    try:
        await asyncio.wait({seen_task, grace_task}, return_when=asyncio.FIRST_COMPLETED)
    finally:
        for t in (seen_task, grace_task):
            if not t.done():
                t.cancel()
        await asyncio.gather(seen_task, grace_task, return_exceptions=True)


class FakeAbortSignal:
    """鸭子类型 abort signal（``aborted`` 属性 + 事件式等待），对应 TS AbortController。"""

    def __init__(self) -> None:
        self._aborted = False
        self._event: asyncio.Event | None = None

    @property
    def aborted(self) -> bool:
        return self._aborted

    def abort(self) -> None:
        self._aborted = True
        if self._event is not None:
            self._event.set()

    async def wait_aborted(self) -> None:
        if self._aborted:
            return
        if self._event is None:
            self._event = asyncio.Event()
        if self._aborted:
            return
        await self._event.wait()


class FakeAbortController:
    def __init__(self) -> None:
        self.signal = FakeAbortSignal()

    def abort(self) -> None:
        self.signal.abort()


# ---------------------------------------------------------------- observation entry


_RUNNERS = {
    "endpoint": run_endpoint_case,
    "invoke": run_invoke_case,
    "invoke-http": run_invoke_http_case,
    "transport": run_transport_case,
}


async def run_case(spec: dict[str, Any], ctx: Context) -> Any:
    runner = _RUNNERS[spec["kind"]]
    return await runner(spec, ctx)


async def observe_external_record(record: Any) -> Any:
    args = [decode(tv, f"/input/{i}") for i, tv in enumerate(record.input)]
    ctx = Context(record.doubles)

    async def run(run_ctx: Context) -> Any:
        return await run_case(args[0], run_ctx)

    return await aobserve(run, ctx)


def load_external_reference_records() -> list[Any]:
    whitelist = records.load_doubles_whitelist(EXTERNAL_DOUBLES_PATH)
    return load_records(EXTERNAL_REFERENCE_A, whitelist=whitelist)


__all__ = [
    "load_external_reference_records",
    "observe_external_record",
]
