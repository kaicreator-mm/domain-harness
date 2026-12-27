"""RV-W02-1/2/3 与 P3 各项修正的反例测试：每处「改回原样」都必须让本文件对应用例失败。"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.session._composition import (
    NativeWorkflowContext,
    StandardWorkflowSession,
    borrow_interaction_scope,
)
from domain_harness.session._node import NodeAdmission, admit_node, execute_node
from domain_harness.session._resource import SessionAbortController
from domain_harness.session._runtime import (
    ManagedRuntime,
    json_stringify,
    snapshot_control,
)

from .test_semantics_session import COMPLETION, CONTROL, NODE_OPTS, _Gate, ok

MANAGED_LIMITS = {"maxCalls": 10, "maxSteps": 12, "maxDepth": 3}

DURABLE_CONTROL = {
    "limits": dict(CONTROL["limits"]),
    "knowledge": {
        "maxItems": 1,
        "current": lambda: STATE["frame"](),
        "equal": lambda a, b, c: a == c,
    },
    "current": lambda: True,
}

STATE: dict = {}


def _reset_state(as_of: float = 100.0) -> None:
    STATE["asOf"] = as_of
    STATE["epoch"] = 0

    def frame() -> dict:
        return {
            "epoch": STATE["epoch"],
            "context": {"scope": "root", "revisions": {"s1": "r1"}, "asOf": STATE["asOf"]},
        }

    STATE["frame"] = frame


DURABLE = {
    "runId": "11111111-2222-4333-8444-555555555555",
    "reserve": lambda kind, charge, local, spec, occurrence_id, region_spec: {"settle": lambda: True},
}

REGION_OPTS = {
    "knowledge": {
        "maxItems": 0,
        "current": lambda: {"epoch": 0, "context": {"scope": "root", "revisions": {}}},
        "equal": lambda a, b, c: a == c,
    },
    "current": lambda: True,
}


def _make_runtime() -> ManagedRuntime:
    _reset_state()
    from domain_harness.session._resource import WorkflowResourceLedger

    ledger = WorkflowResourceLedger(
        MANAGED_LIMITS["maxCalls"], MANAGED_LIMITS["maxSteps"],
        {**DURABLE_CONTROL["limits"]},
    )
    return ManagedRuntime(DURABLE_CONTROL, ledger, DURABLE)


# ---------------------------------------------------------------------------
# RV-W02-2：durable child / actor / region 作用域在没登记 finisher 时完成 →
# WORKFLOW_DURABLE_ADMISSION，绝不是 COMPLETE（TS workflow-managed-runtime.ts:758-760）。

def _durable_root(runtime: ManagedRuntime) -> Any:
    admitted = runtime.reserve_scope(UNDEFINED, COMPLETION)
    assert "scope" in admitted
    scope = admitted["scope"]
    frame = runtime.frame()
    assert runtime.open(scope) is True
    return scope, frame


@pytest.mark.parametrize("kind", ["child", "actor", "region"])
def test_durable_scope_without_registered_finisher_completes_as_durable_admission(kind: str) -> None:
    runtime = _make_runtime()
    root, _frame = _durable_root(runtime)
    if kind == "child":
        admitted = runtime.reserve_scope(
            "occ-child", UNDEFINED, root, 200000, UNDEFINED, REGION_OPTS, False, "occ-child", True)
    elif kind == "actor":
        admitted = runtime.reserve_scope(
            "occ-actor", UNDEFINED, root, UNDEFINED, 1, UNDEFINED, False, "occ-actor")
    else:
        # TS runtime.ts:546 region+occurrenceId 路径要求 maxLocalWork 已定义
        admitted = runtime.reserve_scope(
            "occ-region", UNDEFINED, root, 200000, UNDEFINED, REGION_OPTS, False, "occ-region")
    assert "scope" in admitted, admitted
    child: Any = admitted["scope"]
    child_frame = runtime.frames(child)
    assert child_frame is not None
    assert runtime.open(child) is True
    result = runtime.close(child, ok(None), UNDEFINED, UNDEFINED, child_frame)
    # TS :758-760 `!this.#finishDurableChild?.(...)`：未登记 → undefined → 取反为真。
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_DURABLE_ADMISSION", "message": "Managed workflow did not complete"},
    }, kind


# ---------------------------------------------------------------------------
# RV-W02-1：持久根 finish 的外层守卫是 `this.check(frame)`（TS :752，不带 resolution），
# 只有 finish 回调（:753）是 `check(frame, resolution)`。构造：resolution 的观察有效窗
# (until=200) 不覆盖已推进的 asOf=300 → 外层守卫通过、回调 current() 失败 → 经
# finishRoot 返回 False → DURABLE_ADMISSION。若把外层守卫改回 `check(frame, resolution)`
# 则 finish 根本不被调用，结果保持 REJECT → 本用例失败。

def test_durable_root_finish_outer_guard_ignores_resolution() -> None:
    _reset_state(as_of=100.0)
    runtime = _make_runtime()
    root, frame = _durable_root(runtime)
    STATE["asOf"] = 300.0  # asOf 推进（同 epoch/同 revisions）：same() 仍通过，有效窗不再覆盖
    from domain_harness.decision import resolve_evidence

    observation = {
        "key": "k", "origin": "authority",
        "source": {"id": "s1", "scope": "root", "revision": "r1", "validity": {"from": 0, "until": 200}},
        "state": "known", "value": 1,
    }
    context = {"scope": "root", "revisions": {"s1": "r1"}, "asOf": 100.0}
    resolution = resolve_evidence(
        [{"key": "k", "accepts": ["authority"]}], [observation], context,
        {"equal": lambda a, b, c: a == c}, 1,
    )
    assert resolution.get("complete") is True

    finish_results: list[bool] = []

    def finish_root(result: Any, current: Any) -> bool:
        outcome = bool(current())
        finish_results.append(outcome)
        return outcome

    runtime._finish_durable_root = finish_root  # noqa: SLF001 - 直接单元装配持久回调
    reject = {"status": "REJECT", "reason": {"code": "VETOED", "message": "root vetoed"}}
    result = runtime.close(root, reject, frame, resolution)
    # 正确实现：外层守卫 check(frame) 通过 → finish 回调 current()（带 resolution）失败 →
    # finishRoot False → WORKFLOW_DURABLE_ADMISSION。外层若带 resolution 则 finish 不被
    # 调用、结果保持 REJECT —— 两种结局不同，本断言即区分点。
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_DURABLE_ADMISSION", "message": "Managed workflow did not complete"},
    }, result
    assert finish_results == [False]


# ---------------------------------------------------------------------------
# RV-W02-3：字节边界是原始 UTF-8 字节（node.ts:91 / :271、runtime.ts:671）——
# 恰好等于通过、超一字节拒绝，含多字节字符。

def _node_byte_case(node_id: str) -> Any:
    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        node = {
            "id": node_id, "goal": "calculate", "requiredKnowledge": [],
            "before": lambda value, scope, view: ok(None),
            "run": lambda value, scope, view: ok(value),
            "after": lambda value, actual, terminal: ok(None),
            "project": lambda actual: {"effect": "none", "detail": None},
        }
        async def action(root: Any) -> Any:
            return await root.node(node, 1, NODE_OPTS)
        return await session.run(action, COMPLETION)
    return asyncio.run(go())


def test_node_id_exactly_128_utf8_bytes_passes() -> None:
    node_id = "xx" + "漢" * 42  # 2 + 42*3 = 128 字节
    assert len(node_id.encode("utf-8")) == 128
    assert _node_byte_case(node_id) == ok(1)


def test_node_id_129_utf8_bytes_rejected() -> None:
    node_id = "xx" + "漢" * 42 + "y"  # 129 字节
    assert len(node_id.encode("utf-8")) == 129
    assert _node_byte_case(node_id) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_NODE_INVALID", "message": "Managed workflow did not complete"},
    }


def test_receipt_id_exactly_128_utf8_bytes_passes() -> None:
    receipt = "rr" + "漢" * 42  # 128 字节
    assert len(receipt.encode("utf-8")) == 128
    node = {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": lambda value, scope, view: ok(value * 2),
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "committed", "receiptId": receipt, "detail": None},
    }

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        async def action(root: Any) -> Any:
            return await root.node(node, 2, NODE_OPTS)
        return await session.run(action, COMPLETION)
    assert asyncio.run(go()) == ok(4)


def test_receipt_id_129_utf8_bytes_rejected() -> None:
    receipt = "rrr" + "漢" * 42  # 129 字节
    assert len(receipt.encode("utf-8")) == 129
    node = {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": lambda value, scope, view: ok(value * 2),
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "committed", "receiptId": receipt, "detail": None},
    }

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        async def action(root: Any) -> Any:
            return await root.node(node, 2, NODE_OPTS)
        return await session.run(action, COMPLETION)
    assert asyncio.run(go()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_PROJECT_INVALID", "message": "Managed workflow did not complete"},
    }


def _model_decision_reason(reason: str) -> Any:
    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        async def action(root: Any) -> Any:
            return root.record_model_decision(reason, "not-needed")
        return await session.run(action, COMPLETION)
    return asyncio.run(go())


def test_model_decision_reason_exactly_1024_utf8_bytes_passes() -> None:
    reason = "x" * 1024
    assert len(reason.encode("utf-8")) == 1024
    assert _model_decision_reason(reason) == ok(None)


def test_model_decision_reason_1025_utf8_bytes_rejected() -> None:
    reason = "x" * 1025
    assert len(reason.encode("utf-8")) == 1025
    assert _model_decision_reason(reason) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_MODEL_DECISION_INVALID", "message": "Managed workflow did not complete"},
    }


def test_model_decision_reason_multibyte_exactly_1024_utf8_bytes_passes() -> None:
    reason = "漢" * 341 + "x"  # 341*3 + 1 = 1024 字节；342 码元/码元单位
    assert len(reason.encode("utf-8")) == 1024
    assert _model_decision_reason(reason) == ok(None)


def test_model_decision_reason_multibyte_1025_utf8_bytes_rejected() -> None:
    reason = "漢" * 341 + "xx"  # 1025 字节
    assert len(reason.encode("utf-8")) == 1025
    assert _model_decision_reason(reason) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_MODEL_DECISION_INVALID", "message": "Managed workflow did not complete"},
    }


# ---------------------------------------------------------------------------
# P3-1：bounded_text 按 UTF-16 码元计数（runtime.ts:28 `s.length`）。
# node goal 只有码元上限（node.ts:91 `boundedText(definition.goal)`，无字节上限）——
# astral 字符（码元数 = 2 × 码点数）恰好区分两种计数。

def _node_goal_case(goal: str) -> Any:
    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        node = {
            "id": "calculate", "goal": goal, "requiredKnowledge": [],
            "before": lambda value, scope, view: ok(None),
            "run": lambda value, scope, view: ok(value),
            "after": lambda value, actual, terminal: ok(None),
            "project": lambda actual: {"effect": "none", "detail": None},
        }
        async def action(root: Any) -> Any:
            return await root.node(node, 1, NODE_OPTS)
        return await session.run(action, COMPLETION)
    return asyncio.run(go())


def test_node_goal_512_emoji_exactly_1024_utf16_units_passes() -> None:
    goal = "🌊" * 512  # 1024 码元（512 码点），UTF-8 1536 字节
    assert len(goal) == 512 and len(goal.encode("utf-16-le")) // 2 == 1024
    assert _node_goal_case(goal) == ok(1)


def test_node_goal_513_emoji_1026_utf16_units_rejected() -> None:
    goal = "🌊" * 513  # 1026 码元 > 1024（码点 513 ≤ 1024 —— 码点计数实现会错误放行）
    assert len(goal.encode("utf-16-le")) // 2 == 1026
    assert _node_goal_case(goal) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_NODE_INVALID", "message": "Managed workflow did not complete"},
    }


# ---------------------------------------------------------------------------
# P3-2：admit_node 对缺失的 knowledge.maxItems 照 TS 拒绝（node.ts:93 valid(undefined)）。

def test_node_options_missing_max_items_rejected_before_callbacks() -> None:
    entered = {"n": 0}
    node = {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: (entered.__setitem__("n", entered["n"] + 1), ok(None))[1],
        "run": lambda value, scope, view: (entered.__setitem__("n", entered["n"] + 1), ok(value))[1],
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "none", "detail": None},
    }
    # 缺 maxItems 但含 equal/current：隔离出「maxItems 缺失」这一条准入检查
    options = {"knowledge": {"current": lambda: {"epoch": 0, "context": {"scope": "root", "revisions": {}}},
                             "equal": lambda a, b, c: a == c},
               "current": lambda: True}

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        async def action(root: Any) -> Any:
            before_work = session._budget.ledger.remaining()["work"]
            result = await root.node(node, 1, options)
            after_work = session._budget.ledger.remaining()["work"]
            # P3-2 的危害是「先扣账后败」：admission 拒绝时账本不得扣减
            assert after_work == before_work
            return result
        return await session.run(action, COMPLETION)
    assert asyncio.run(go()) == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_NODE_INVALID", "message": "Managed workflow did not complete"},
    }
    assert entered["n"] == 0


# ---------------------------------------------------------------------------
# P3-3：非绑定 initial() 返回 awaitable → 照 TS 判非法（node.ts:173-174 accept 同步快照）。

def test_non_binding_async_initial_rejected_as_invalid_outcome() -> None:
    from domain_harness.session._composition import NativeWorkflowContext, scope_lifetimes
    from domain_harness.session._node import NodeAdmission, admit_node, execute_node

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        node = {
            "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
            "before": lambda value, scope, view: ok(None),
            "run": lambda value, scope, view: ok(value),
            "after": lambda value, actual, terminal: ok(None),
            "project": lambda actual: {"effect": "none", "detail": None},
        }
        holder: dict = {}

        async def action(root: Any) -> Any:
            holder["root"] = root
            holder["lifetime"] = scope_lifetimes[root]
            runtime = holder["lifetime"].managed
            raw = admit_node(runtime, holder["lifetime"].scope, node, NODE_OPTS)
            assert "scope" in raw, raw
            admitted = NodeAdmission(definition=raw["definition"], options=raw["options"],
                                     scope=raw["scope"], binding=raw.get("binding"))

            async def initial() -> Any:
                await asyncio.sleep(0)
                return ok(1)  # 合法 outcome：同步 accept 判非法；await 版会错误采纳

            attempt = NativeWorkflowContext(session._budget, [], 0)
            # 在同一 run 内驱动 execute_node：finish/close_attempt 均为同步完成
            return await execute_node(
                runtime, admitted, initial, attempt, lambda: False, lambda: True,
            )

        return await session.run(action, COMPLETION)

    result = asyncio.run(go())
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_INVALID_OUTCOME", "message": "Managed workflow did not complete"},
    }


# ---------------------------------------------------------------------------
# P3-4：abort 携带 reason（TS composition:119/169、resource-control:359）。

def test_scope_lifetime_stop_admission_carries_reason() -> None:
    controller = SessionAbortController()
    signal = controller.signal
    listener_state = {"aborted": False}
    signal.add_event_listener("abort", lambda: listener_state.__setitem__("aborted", True), once=True)
    controller.abort("workflow-scope-stopped")
    assert signal.aborted is True
    assert signal.reason == "workflow-scope-stopped"
    assert listener_state["aborted"] is True


def test_interaction_cancel_propagates_reason_to_child_signal() -> None:
    seen: dict = {}

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)
        async def action(root: Any) -> Any:
            async def handler(child: Any, attached: Any) -> Any:
                seen["signal"] = child.signal
                attached.cancel()
                return ok(None)
            return await borrow_interaction_scope(root, handler)
        return await session.run(action, COMPLETION)
    assert asyncio.run(go()) == ok(None)
    assert seen["signal"].aborted is True
    assert seen["signal"].reason == "workflow-scope-stopped"


def test_clock_stop_carries_reason_on_signal() -> None:
    from domain_harness.session._resource import WorkflowClock

    clock = WorkflowClock(1000, UNDEFINED, 100, now=lambda: 0.0)
    clock.stop("wall-timeout")
    assert clock.signal.reason == "wall-timeout"


# ---------------------------------------------------------------------------
# P3-6：json_stringify 非有限数 → null（含嵌套）。

def test_json_stringify_non_finite_numbers_become_null() -> None:
    assert json_stringify({"a": float("inf")}) == '{"a":null}'
    assert json_stringify({"a": [float("nan"), 1, float("-inf")]}) == '{"a":[null,1,null]}'
    assert json_stringify(float("inf")) == "null"
    assert json_stringify({"n": {"deep": float("nan")}}) == '{"n":{"deep":null}}'
    assert json_stringify({"finite": 1.5}) == '{"finite":1.5}'


# ---------------------------------------------------------------------------
# RV-W02-4（行为侧补充）：managed_model_call 重试状态机（引用身份语义）。

def _profile_registry() -> tuple[Any, Any]:
    registry: dict = {}

    def get(profile_spec: dict) -> Any:
        if profile_spec["id"] not in registry:
            registry[profile_spec["id"]] = {
                "id": profile_spec["id"], "protocol": profile_spec["protocol"],
                "endpoint": "https://example.invalid/v1", "model": profile_spec["model"],
                "credential": lambda: "test-credential",
                "features": {"tools": False, "jsonSchema": False, "toolsWithJsonSchema": False},
                "limits": {"requestBytes": profile_spec["requestBytes"],
                           "responseBytes": profile_spec["responseBytes"],
                           "maxOutputTokens": profile_spec["maxOutputTokens"], "timeoutMs": 30000},
            }
        return registry[profile_spec["id"]]

    return registry, get


def _model_case(ops: list[dict]) -> Any:
    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, DURABLE_CONTROL_NO_MODEL := {
            "limits": {**CONTROL["limits"], "model": {"maxCalls": 8, "maxRetries": 4, "maxOutputTokens": 100}},
            "knowledge": CONTROL["knowledge"], "current": CONTROL["current"],
        })
        _ = DURABLE_CONTROL_NO_MODEL
        _, get_profile = _profile_registry()
        steps: list = []

        async def action(root: Any) -> Any:
            for op in ops:
                profile = get_profile(op["profile"])
                request = {
                    "system": "test", "input": [], "tools": [], "output": {"kind": "text"},
                    "maxOutputTokens": op["request"]["maxOutputTokens"],
                    "requestKey": op["request"]["key"], "action": op["request"]["action"],
                    "reason": op["request"]["reason"],
                }
                usage = {"input": None, "output": None, "total": None, "kind": "unavailable"}

                async def action_fn(id_: str, attempt: int, check: Any, signal: Any, stamp: str,
                                    prepared: Any, verb: dict = op["actionVerbs"][0]) -> Any:
                    if verb["v"] == "ok":
                        return {"outcome": ok(verb["value"]), "usage": usage, "retryable": False}
                    return {"outcome": {"status": "FAILED", "reason": {"code": verb["code"], "message": verb["message"]}},
                            "usage": usage, "retryable": verb.get("retryable") is True}

                def prepare(stamp: str, output: int) -> Any:
                    return ok(None)

                from domain_harness.session._composition import managed_model_call

                result = await managed_model_call(root, profile, request, prepare, action_fn)
                steps.append(result)
            return ok(None)
        return await session.run(action, COMPLETION), steps
    result, steps = asyncio.run(go())
    return result, steps


def test_model_retry_same_profile_object_succeeds_after_retryable_failure() -> None:
    p1 = {"id": "p1", "protocol": "openai-chat", "model": "m1", "requestBytes": 2048, "responseBytes": 2048, "maxOutputTokens": 100}
    result, steps = _model_case([
        {"profile": p1, "request": {"key": "k1", "action": "initial", "maxOutputTokens": 16, "reason": "need"},
         "actionVerbs": [{"v": "fail", "code": "PROVIDER_5XX", "message": "down", "retryable": True}]},
        {"profile": p1, "request": {"key": "k1", "action": "retry", "maxOutputTokens": 16, "reason": "retry"},
         "actionVerbs": [{"v": "ok", "value": "v2"}]},
    ])
    assert result == ok(None)
    assert steps[0]["reason"]["code"] == "PROVIDER_5XX"
    assert steps[1] == ok("v2")


def test_model_retry_different_profile_object_rejected() -> None:
    p1 = {"id": "p1", "protocol": "openai-chat", "model": "m1", "requestBytes": 2048, "responseBytes": 2048, "maxOutputTokens": 100}
    p2 = {"id": "p2", "protocol": "anthropic-messages", "model": "m2", "requestBytes": 2048, "responseBytes": 2048, "maxOutputTokens": 100}
    result, steps = _model_case([
        {"profile": p1, "request": {"key": "k1", "action": "initial", "maxOutputTokens": 16, "reason": "need"},
         "actionVerbs": [{"v": "fail", "code": "PROVIDER_5XX", "message": "down", "retryable": True}]},
        {"profile": p2, "request": {"key": "k1", "action": "retry", "maxOutputTokens": 16, "reason": "retry"},
         "actionVerbs": [{"v": "ok", "value": "v2"}]},
    ])
    assert result == ok(None)
    assert steps[1]["reason"]["code"] == "MODEL_ATTEMPT_INVALID"


def test_model_fallback_same_profile_object_rejected() -> None:
    p1 = {"id": "p1", "protocol": "openai-chat", "model": "m1", "requestBytes": 2048, "responseBytes": 2048, "maxOutputTokens": 100}
    result, steps = _model_case([
        {"profile": p1, "request": {"key": "k1", "action": "initial", "maxOutputTokens": 16, "reason": "need"},
         "actionVerbs": [{"v": "fail", "code": "PROVIDER_5XX", "message": "down", "retryable": True}]},
        {"profile": p1, "request": {"key": "k1", "action": "fallback", "maxOutputTokens": 16, "reason": "fb"},
         "actionVerbs": [{"v": "ok", "value": "fb"}]},
    ])
    assert result == ok(None)
    assert steps[1]["reason"]["code"] == "MODEL_ATTEMPT_INVALID"


def test_snapshot_control_is_frozen_copy() -> None:
    control = dict(CONTROL)
    snap = snapshot_control(control)
    assert snap["limits"] is not control["limits"]


# ---------------------------------------------------------------------------
# VAL-W02FIX-1：execute_node 的 close_attempt outstanding 检查必须有节点级负例
# （TS workflow-managed-node.ts:250-251 `const outstanding = await closeAttempt();
# if (outstanding && result.status === 'COMPLETE') result = stale();`，stale() 定义在
# node.ts:16；Python `_node.py:556-558`）。节点 run 内留下在途 invoke 后返回 COMPLETE →
# 结果必须 stale 化为 UNKNOWN/WORKFLOW_CURRENTNESS，绝不直通 COMPLETE。
# 等价变体（ScopeLifetime.close 不等待直接放行）已由 unjoined 三条测试抓住
# （WORKFLOW_UNJOINED_WORK 通道）；本用例钉住的正是 execute_node 层的
# WORKFLOW_CURRENTNESS 通道。

def test_node_run_outstanding_invoke_staled_by_close_attempt() -> None:
    gate = _Gate()

    async def leaky_run(value: Any, context: Any, view: Any) -> Any:
        async def background() -> Any:
            await gate.future()
            return 1

        # 在途 invoke 登记进 attempt lifetime；不等待其结算即返回 COMPLETE。
        asyncio.ensure_future(context.invoke(background))
        # 恰好让位一次：invoke 任务执行到 begin() 登记并悬停于门闩。
        await asyncio.sleep(0)
        return ok(1)

    node = {
        "id": "leaky", "goal": "leaky", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": leaky_run,
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "none", "detail": None},
    }

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, CONTROL)

        async def action(root: Any) -> Any:
            # run 内的 sleep(0)：让在途 invoke 先登记；此处交给外层节拍控制。
            return await root.node(node, 1, NODE_OPTS)

        pending = asyncio.ensure_future(session.run(action, COMPLETION))
        # 节点已返回 COMPLETE 并停在 close_attempt 等待在途结算；释放门闩让 close 真实结算。
        await asyncio.sleep(0.05)
        gate.release()
        return await pending

    result = asyncio.run(go())
    assert result == {
        "status": "UNKNOWN",
        "reason": {"code": "WORKFLOW_CURRENTNESS", "message": "Managed node result not accepted"},
    }, result
