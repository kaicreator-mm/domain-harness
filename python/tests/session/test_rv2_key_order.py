"""RV2-W02-5（可观察记录的键序按 TS 对象字面量顺序）的「改回原样即失败」测试。

TS 对象字面量的键序即 JSON 序列化的键序；对照点：node.ts:147-153（节点观察记录）、
runtime.ts:320（captureFlow 元数据）、:363（决策流记录）、:369-370（区域结构流记录）、
:681-683（model decision 观察记录）、:692-698（scope 观察记录）、:826-834（完成视图）、
composition.ts:369-373（model 观察记录）。RV2-W02-3 的语义修正见 test_rv2_fixes.py。
"""
from __future__ import annotations

import asyncio
from typing import Any

from domain_harness.base import UNDEFINED
from domain_harness.session._composition import (
    StandardWorkflowSession,
    borrow_workflow_scope,
)

from .test_semantics_session import COMPLETION, CONTROL, NODE_OPTS, ok
from .test_r2_fixes import _profile_registry
from .test_rv2_fixes import (
    MANAGED_LIMITS,
    _BASE_INPUT,
    _FakeScope,
    _control,
    _flow_runtime,
    _minimal_runtime,
    _ok_action,
)

# ---------------------------------------------------------------------------
# RV2-W02-5 · 节点观察记录键序（node.ts:147-153）与 model 记录键序（composition.ts:369-373）：
# planRevision 在 stage 后、receiptId 在 effect 后、detail/sources 在 reason/delivery 前、
# outcome/candidateSeq 最后；model 记录 parentScopeId 在 scopeId 后、seq 前。

def test_node_observation_record_key_order() -> None:
    node = {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": lambda value, scope, view: ok(value * 2),
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "none", "detail": None},
    }

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, _control())

        async def action(root: Any) -> Any:
            return await root.node(node, 1, NODE_OPTS)

        result = await session.run(action, COMPLETION)
        # 处置记录进 dispositions()（node.ts:661 note_node），不经 deliver/observe。
        return result, [r for r in session.dispositions() if r["kind"] == "node" and r["phase"] == "disposition"]

    result, dispositions = asyncio.run(go())
    assert result == ok(2), result
    assert len(dispositions) == 1, dispositions
    assert list(dispositions[0].keys()) == [
        "kind", "phase", "occurrence", "runId", "scopeId", "parentScopeId", "seq",
        "factRevision", "stage", "entered", "acceptance", "post", "effect",
        "detail", "sources", "reason", "delivery", "outcome", "candidateSeq",
    ], list(dispositions[0].keys())


def test_model_emit_observation_record_key_order_with_parent_scope() -> None:
    seen: list = []
    p1 = {"id": "p1", "protocol": "openai-chat", "model": "m1", "requestBytes": 2048,
          "responseBytes": 2048, "maxOutputTokens": 100}

    async def go() -> Any:
        control = {
            "limits": {**CONTROL["limits"], "model": {"maxCalls": 8, "maxRetries": 4, "maxOutputTokens": 100}},
            "knowledge": CONTROL["knowledge"], "current": CONTROL["current"],
            "observe": seen.append,
        }
        session = StandardWorkflowSession(MANAGED_LIMITS, control)
        _, get_profile = _profile_registry()

        async def action(root: Any) -> Any:
            async def child_action(child: Any) -> Any:
                profile = get_profile(p1)
                request = {
                    "system": "test", "input": [], "tools": [], "output": {"kind": "text"},
                    "maxOutputTokens": 16, "requestKey": "k1", "action": "initial", "reason": "need",
                }
                usage = {"input": None, "output": None, "total": None, "kind": "unavailable"}

                async def action_fn(id_: str, attempt: int, check: Any, signal: Any,
                                    stamp: str, prepared: Any) -> Any:
                    return {"outcome": ok("v1"), "usage": usage, "retryable": False}

                def prepare(stamp: str, output: int) -> Any:
                    return ok(None)

                from domain_harness.session._composition import managed_model_call

                return await managed_model_call(child, profile, request, prepare, action_fn)

            return await borrow_workflow_scope(root, 1, child_action)

        return await session.run(action, COMPLETION)

    result = asyncio.run(go())
    assert result == ok("v1"), result
    model_records = [r for r in seen if r["kind"] == "model" and "requestId" in r]
    assert model_records, seen
    for record in model_records:
        keys = list(record.keys())
        assert keys.index("parentScopeId") == keys.index("scopeId") + 1, keys
        assert keys.index("seq") == keys.index("parentScopeId") + 1, keys
        assert keys == [
            "kind", "action", "requestId", "attempt", "profileId", "model", "protocol",
            "reason", "usage", "detail", "runId", "scopeId", "parentScopeId",
            "seq", "factRevision", "stage",
        ], keys


# ---------------------------------------------------------------------------
# RV2-W02-5 · 决策/区域结构流记录键序（runtime.ts:363/:370）与决策 metadata 键序
# （runtime.ts:362）：parentScopeId 在 seq 前、planRevision 在 kind 前；metadata 内
# verification 在 strategy 与 feedback 之间。

def test_decision_flow_record_and_metadata_key_order() -> None:
    runtime = _flow_runtime()
    runtime.capture_decision(_FakeScope(), {
        **_BASE_INPUT,
        "domain": "d", "package": "p", "strategy": "st", "verification": "app-assertion",
        "feedback": "fb", "hostCostRef": "h", "planRevision": 4,
    })
    records = runtime.execution_flow()["records"]
    assert len(records) == 1
    record = records[0]
    assert list(record.keys()) == [
        "runId", "scopeId", "seq", "factRevision", "planRevision", "kind", "phase", "metadata",
    ]
    assert list(record["metadata"].keys()) == [
        "rule", "version", "applicability", "selected", "reason",
        "domain", "package", "strategy", "verification", "feedback", "hostCostRef",
    ]


class _ParentedScope(_FakeScope):
    parent_id = "root-scope"


def test_region_structure_flow_record_key_order() -> None:
    runtime = _flow_runtime()
    runtime.capture_region_structure(_ParentedScope(), "region-1", "initial", 7, 3, lambda: {"plan": ["a"]})
    records = runtime.execution_flow()["records"]
    assert len(records) == 1
    # TS runtime.ts:370：parentScopeId 在 seq 前、planRevision 在 kind 前。
    assert list(records[0].keys()) == [
        "runId", "scopeId", "parentScopeId", "seq", "factRevision", "planRevision", "kind", "phase", "metadata",
    ], list(records[0].keys())
    assert list(records[0]["metadata"].keys()) == ["regionId", "structure"]


# ---------------------------------------------------------------------------
# RV2-W02-5 · captureFlow 元数据键序（runtime.ts:320）：model result 的 result 槽位在
# protocol 后、usage 前；scope/node 元数据按 TS 字面量顺序。

def _model_record(action: str, seq: int) -> dict:
    return {
        "kind": "model", "action": action, "requestId": "req-1", "attempt": 1,
        "profileId": "p1", "model": "m1", "protocol": "test",
        "reason": "MODEL_RESULT" if action == "result" else "MODEL_SELECTED",
        "usage": {"input": None, "output": None, "total": None, "kind": "unavailable"},
        "detail": {"status": "COMPLETE", "code": "MODEL_COMPLETE"},
        "runId": "run-1", "scopeId": "s1", "seq": seq, "factRevision": 1, "stage": "model",
    }


def test_model_flow_metadata_key_order_result_slot_before_usage() -> None:
    runtime = _flow_runtime()
    runtime.capture_flow(_model_record("selected", 1))
    runtime.capture_flow(_model_record("result", 2))
    records = runtime.execution_flow()["records"]
    assert len(records) == 2
    assert list(records[0]["metadata"].keys()) == [
        "requestId", "attempt", "profileId", "model", "protocol", "usage", "reason",
    ]
    # result 记录在 selected 已计时后弹出 elapsedMs，展开在 TS 也位于末尾（runtime.ts:330-336）。
    assert list(records[1]["metadata"].keys()) == [
        "requestId", "attempt", "profileId", "model", "protocol", "result", "usage", "reason", "elapsedMs",
    ]


def test_scope_flow_metadata_key_order() -> None:
    runtime = _flow_runtime()
    runtime.capture_flow({
        "kind": "scope", "phase": "closed", "runId": "run-1", "scopeId": "s1", "seq": 1,
        "factRevision": 1, "stage": "root", "reason": "WORKFLOW_COMPLETED", "localQuiescent": True,
        "delivery": "satisfied", "outcome": ok(None),
    })
    records = runtime.execution_flow()["records"]
    assert len(records) == 1
    assert list(records[0]["metadata"].keys()) == [
        "status", "outcomeCode", "delivery", "reason", "candidateSeq",
    ]


def test_node_flow_metadata_key_order() -> None:
    runtime = _flow_runtime()
    runtime.capture_flow({
        "kind": "node", "phase": "disposition",
        "occurrence": {"definitionId": "d1", "instanceId": "i1", "attempt": 1},
        "runId": "run-1", "scopeId": "s1", "seq": 1, "factRevision": 1, "stage": "d1",
        "entered": True, "acceptance": "accepted", "post": "settled", "effect": "committed",
        "reason": "WORKFLOW_NODE_CANDIDATE", "delivery": "satisfied",
        "sources": [{"key": "k", "id": "i", "scope": "s", "revision": "r", "status": "resolved"}],
    })
    records = runtime.execution_flow()["records"]
    assert len(records) == 1
    assert list(records[0]["metadata"].keys()) == [
        "definitionId", "instanceId", "attempt", "entered", "acceptance", "effect", "post",
        "status", "outcomeCode", "reason", "candidateSeq", "receiptId", "sources",
    ]


# ---------------------------------------------------------------------------
# RV2-W02-5 · 观察记录键序（经 control.observe 捕获）：scope 记录 parentScopeId 在
# scopeId 后、seq 前（runtime.ts:692-698）；model decision 记录 parentScopeId 在
# scopeId 后（runtime.ts:681-683）。

def _observe_control(records: list) -> dict:
    return _control(observe=records.append)


_SCOPE_RECORD_PREFIX = [
    "kind", "phase", "runId", "scopeId", "seq", "factRevision", "stage",
    "reason", "localQuiescent", "delivery",
]


def test_root_scope_observation_record_key_order() -> None:
    seen: list = []
    session = StandardWorkflowSession(MANAGED_LIMITS, _observe_control(seen))
    assert asyncio.run(session.run(_ok_action(), COMPLETION)) == ok(1)
    scope_records = [r for r in seen if r["kind"] == "scope" and "parentScopeId" not in r]
    assert scope_records, seen
    for record in scope_records:
        keys = list(record.keys())
        assert keys[:len(_SCOPE_RECORD_PREFIX)] == _SCOPE_RECORD_PREFIX, keys
        # TS 尾部可变键只有 outcome、candidateSeq 且按此顺序（runtime.ts:695-697）。
        assert keys[len(_SCOPE_RECORD_PREFIX):] in ([], ["outcome"], ["outcome", "candidateSeq"], ["candidateSeq"]), keys


def test_child_scope_observation_record_key_order() -> None:
    seen: list = []

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, _observe_control(seen))

        async def action(root: Any) -> Any:
            async def child_action(child: Any) -> Any:
                return ok(7)

            return await borrow_workflow_scope(root, 1, child_action)

        return await session.run(action, COMPLETION)

    assert asyncio.run(go()) == ok(7)
    child_records = [r for r in seen if r["kind"] == "scope" and "parentScopeId" in r]
    assert child_records, seen
    for record in child_records:
        keys = list(record.keys())
        assert keys.index("parentScopeId") == keys.index("scopeId") + 1, keys
        assert keys.index("seq") == keys.index("parentScopeId") + 1, keys
        assert keys[:len(_SCOPE_RECORD_PREFIX)] == [
            "kind", "phase", "runId", "scopeId", "parentScopeId", "seq", "factRevision", "stage",
            "reason", "localQuiescent",
        ], keys


def test_model_decision_observation_record_key_order() -> None:
    seen: list = []

    async def go() -> Any:
        runtime = _minimal_runtime(_observe_control(seen))
        admitted = runtime.reserve_scope(UNDEFINED, COMPLETION)
        assert "scope" in admitted
        scope = admitted["scope"]
        assert runtime.open(scope) is True
        outcome = runtime.model_decision(scope, "no model needed", "not-needed")
        assert outcome["status"] == "COMPLETE", outcome
        runtime.close(scope, ok(None))
        return True

    assert asyncio.run(go()) is True
    decision_records = [r for r in seen if r["kind"] == "model" and "decisionId" in r]
    assert len(decision_records) == 1, seen
    assert list(decision_records[0].keys()) == [
        "kind", "action", "decisionId", "reason", "usage", "detail",
        "runId", "scopeId", "seq", "factRevision", "stage",
    ]


# ---------------------------------------------------------------------------
# RV2-W02-5 · 完成视图键序（runtime.ts:826-834）：remaining 内 clock 键（activeMs…）
# 在 localWork 之前。

def test_completion_view_key_order() -> None:
    views: list = []

    async def go() -> Any:
        runtime = _minimal_runtime()
        policy = {
            **COMPLETION,
            "validate": lambda value, view: (views.append(view), ok(None))[1],
        }
        admitted = runtime.reserve_scope(UNDEFINED, policy)
        assert "scope" in admitted
        scope = admitted["scope"]
        assert runtime.open(scope) is True
        final = await runtime.complete(scope, ok(1), policy, [], 0)
        assert final["result"] == ok(1), final
        return True

    assert asyncio.run(go()) is True
    assert len(views) == 1
    view = views[0]
    assert list(view.keys()) == [
        "runId", "scopeId", "goal", "stage", "factRevision", "knowledge",
        "capabilities", "constraints", "progress", "feedbackRevision", "remaining",
    ], list(view.keys())
    assert list(view["remaining"].keys()) == [
        "calls", "steps", "maxDescendantDepth", "work", "events", "activeMs", "localWork",
    ], list(view["remaining"].keys())
