"""RV2-W02-3（显式 null 与「键缺失」不得混同）的「改回原样即失败」测试。

TS `=== undefined` 只豁免缺失，显式 null 一律按「已提供」处理并拒绝/计入
（node.ts:95/:99/:100/:271、runtime.ts:115/:119/:127/:556/:799/:806/:348-364、
composition.ts:657、resource-control.ts:154-157/:164/:171）。每个断言都先在 TS 基线
dist（TS_BASELINE_SHA 7775242a，Node v22.23.3）实测后照抄，不是仅按源码推断。
键序类的修正见 test_rv2_key_order.py（RV2-W02-5）。
"""
from __future__ import annotations

import asyncio
from typing import Any

import pytest

from domain_harness.base import UNDEFINED
from domain_harness.session._composition import (
    StandardWorkflowSession,
    borrow_declared_child_scope,
    scope_lifetimes,
)
from domain_harness.session._node import admit_node
from domain_harness.session._resource import WorkflowResourceLedger
from domain_harness.session._runtime import (
    ManagedRuntime,
    valid_managed_completion,
)

from .test_semantics_session import COMPLETION, CONTROL, NODE_OPTS, ok
from .test_r2_fixes import _make_runtime, _profile_registry

MANAGED_LIMITS = {"maxCalls": 10, "maxSteps": 12, "maxDepth": 3}


def _control(**extra: Any) -> dict:
    return {
        "limits": dict(CONTROL["limits"]),
        "knowledge": dict(CONTROL["knowledge"]),
        "current": CONTROL["current"],
        **extra,
    }


def _minimal_runtime(control: dict | None = None) -> ManagedRuntime:
    control = control if control is not None else _control()
    return ManagedRuntime(control, WorkflowResourceLedger(100, 100, control["limits"]))


def _flow_runtime() -> ManagedRuntime:
    return _minimal_runtime(_control(executionFlow={"maxRecords": 50}))


def _ok_action() -> Any:
    async def action(root: Any) -> Any:
        return ok(1)

    return action


# ---------------------------------------------------------------------------
# RV2-W02-3 · admitNode（node.ts:95/:99/:100）：显式 null 的回调/rank/replay/planRevision
# 必须拒绝；只有缺失（undefined）豁免。TS 实测：六种 null 均为 WORKFLOW_NODE_INVALID。

def _plain_node() -> dict:
    return {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": lambda value, scope, view: ok(value),
        "after": lambda value, actual, terminal: ok(None),
        "project": lambda actual: {"effect": "none", "detail": None},
    }


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda d, o: d.update(knowledge=None), id="knowledge-null"),
        pytest.param(lambda d, o: d.update(cleanup=None), id="cleanup-null"),
        pytest.param(lambda d, o: d.update(context=None), id="context-null"),
        pytest.param(lambda d, o: o["knowledge"].update(rank=None), id="rank-null"),
        pytest.param(lambda d, o: d.update(replay=None), id="replay-null"),
        pytest.param(lambda d, o: o.update(planRevision=None), id="planRevision-null"),
    ],
)
def test_admit_node_rejects_explicit_null_optional_fields(mutate: Any) -> None:
    runtime = _minimal_runtime()
    node, options = _plain_node(), {**NODE_OPTS, "knowledge": dict(NODE_OPTS["knowledge"])}
    mutate(node, options)
    assert admit_node(runtime, object(), node, options) == {"code": "WORKFLOW_NODE_INVALID"}


def test_admit_node_still_admits_when_optional_fields_absent() -> None:
    runtime = _minimal_runtime()
    admitted = runtime.reserve_scope(UNDEFINED, COMPLETION)
    assert "scope" in admitted
    raw = admit_node(runtime, admitted["scope"], _plain_node(), NODE_OPTS)
    assert "scope" in raw, raw


# ---------------------------------------------------------------------------
# RV2-W02-3 · validManagedControl（runtime.ts:115/:119）：knowledge.rank / control.observe
# 显式 null → 构造抛错；经 session.run 即 WORKFLOW_INVALID_LIMIT（TS 实测）。

@pytest.mark.parametrize("mutate", ["rank-null", "observe-null"])
def test_managed_runtime_construction_rejects_null_rank_and_observe(mutate: str) -> None:
    control = _control()
    if mutate == "rank-null":
        control["knowledge"]["rank"] = None
    else:
        control["observe"] = None
    with pytest.raises(ValueError):
        _minimal_runtime(control)


@pytest.mark.parametrize("mutate", ["rank-null", "observe-null"])
def test_session_run_returns_invalid_limit_for_null_control_fields(mutate: str) -> None:
    control = _control()
    if mutate == "rank-null":
        control["knowledge"]["rank"] = None
    else:
        control["observe"] = None
    session = StandardWorkflowSession(MANAGED_LIMITS, control)
    result = asyncio.run(session.run(_ok_action(), COMPLETION))
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_INVALID_LIMIT", "message": "Managed workflow did not complete"},
    }


# ---------------------------------------------------------------------------
# RV2-W02-3 · validManagedCompletion（runtime.ts:127）：observe 显式 null → 非法；
# 经 session.run 即 WORKFLOW_COMPLETION_REQUIRED（TS 实测）。

def test_valid_managed_completion_rejects_null_observe() -> None:
    assert valid_managed_completion({**COMPLETION, "observe": None}, 8) is False
    assert valid_managed_completion(dict(COMPLETION), 8) is True


def test_session_run_rejects_null_observe_completion() -> None:
    session = StandardWorkflowSession(MANAGED_LIMITS, _control())
    result = asyncio.run(session.run(_ok_action(), {**COMPLETION, "observe": None}))
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_COMPLETION_REQUIRED", "message": "Managed workflow did not complete"},
    }


# ---------------------------------------------------------------------------
# RV2-W02-3 · WorkflowResourceLedger（resource-control.ts:154-157/:164/:171）：
# `?? 0` 把显式 null 与缺失同样归零；maxOutputTokens 无 `??`，显式 null 令账本非法；
# maxReservedTokens 显式 null（`!== undefined`）令账本非法。TS 实测：ok / INVALID_LIMIT。

@pytest.mark.parametrize(
    "limits,expect",
    [
        pytest.param({"maxWork": 400000, "maxEvents": 100, "maxActiveScopes": 4, "model": {"maxCalls": None, "maxRetries": None}}, "ok", id="model-maxCalls-null"),
        pytest.param({"maxWork": None, "maxEvents": 100, "maxActiveScopes": 4}, "ok", id="maxWork-null"),
        pytest.param({"maxWork": 400000, "maxEvents": None, "maxActiveScopes": 4}, "ok", id="maxEvents-null"),
        pytest.param({"maxWork": 400000, "maxEvents": 100, "maxActiveScopes": 4, "model": {}}, "ok", id="model-fields-absent"),
        pytest.param({"maxWork": 400000, "maxEvents": 100, "maxActiveScopes": 4}, "ok", id="model-absent"),
        pytest.param({"maxWork": 400000, "maxEvents": 100, "maxActiveScopes": 4, "model": {"maxOutputTokens": None}}, "WORKFLOW_INVALID_LIMIT", id="maxOutputTokens-null"),
        pytest.param({"maxWork": 400000, "maxEvents": 100, "maxActiveScopes": 4, "model": {"maxReservedTokens": None}}, "WORKFLOW_INVALID_LIMIT", id="maxReservedTokens-null"),
    ],
)
def test_ledger_null_vs_missing_model_fields(limits: dict, expect: str) -> None:
    ledger = WorkflowResourceLedger(10, 10, limits)
    admission = ledger.reserve(object(), {"calls": 1, "steps": 1})
    if expect == "ok":
        assert admission["ok"] is True, admission
    else:
        assert admission["ok"] is False and admission["code"] == expect, admission


# ---------------------------------------------------------------------------
# RV2-W02-3 · captureDecision（runtime.ts:348-364）：verification/phase/planRevision/可选
# 字符串键显式 null 都丢弃该条记录并置 flowDropped（第二条干净捕获也不再入账）；缺失照常
# 记录。TS 实测：null → first=undefined、second=undefined、records 0→0。

class _FakeBound:
    locals: list = [{"frame": {"epoch": 3}}]
    root: dict = {"epoch": 1}


class _FakeScope:
    id = "s-decision"
    parent_id = None
    bound = _FakeBound()
    policy = None


_BASE_INPUT = {"rule": "r", "version": "v", "applicability": "a", "selected": "s", "reason": "x"}


@pytest.mark.parametrize(
    "extra,recorded",
    [
        pytest.param({"verification": None}, False, id="verification-null"),
        # 非字面量 verification：texts 检查放行（TS texts 不含 verification），由
        # `verification !== undefined && !includes` 检查丢弃（runtime.ts:356）。
        pytest.param({"verification": "bogus"}, False, id="verification-bogus"),
        pytest.param({"phase": None}, False, id="phase-null"),
        pytest.param({"domain": None}, False, id="domain-null"),
        pytest.param({"planRevision": None}, False, id="planRevision-null"),
        pytest.param({}, True, id="absent"),
        pytest.param({"planRevision": 2}, True, id="planRevision-2"),
    ],
)
def test_capture_decision_null_fields_drop_flow(extra: dict, recorded: bool) -> None:
    runtime = _flow_runtime()
    scope = _FakeScope()
    first = runtime.capture_decision(scope, {**_BASE_INPUT, **extra})
    count_first = len(runtime.execution_flow()["records"])
    second = runtime.capture_decision(scope, dict(_BASE_INPUT))
    count_second = len(runtime.execution_flow()["records"])
    if recorded:
        assert first["value"] == 1 and count_first == 1, (first, count_first)
        assert second["value"] == 2 and count_second == 2, (second, count_second)
    else:
        # null 被丢弃且 flowDropped：第二条干净捕获也不再入账（TS 实测行为）。
        assert first["value"] is None and count_first == 0, (first, count_first)
        assert second["value"] is None and count_second == 0, (second, count_second)


# ---------------------------------------------------------------------------
# RV2-W02-3 · complete 局部完成（runtime.ts:799）与 borrow 子完成（composition.ts:657）：
# observe 显式 null 即已提供 → WORKFLOW_DURABLE_ADMISSION；缺失放行。

def _durable_root_scope() -> tuple[ManagedRuntime, Any]:
    runtime = _make_runtime()
    admitted = runtime.reserve_scope(UNDEFINED, COMPLETION)
    assert "scope" in admitted
    return runtime, admitted["scope"]


def test_complete_local_rejects_null_observe_child_completion() -> None:
    runtime, root = _durable_root_scope()
    admitted = runtime.reserve_scope(
        "occ-null-observe", UNDEFINED, root, 200000, UNDEFINED,
        {"knowledge": dict(NODE_OPTS["knowledge"]), "current": NODE_OPTS["current"]},
        False, "occ-null-observe", True,
    )
    assert "scope" in admitted, admitted
    child = admitted["scope"]
    frame = runtime.frames(child)
    assert frame is not None and runtime.open(child) is True
    final = asyncio.run(runtime.complete(child, ok(None), {**COMPLETION, "observe": None}, [], 1, local=True))
    assert final["result"] == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_DURABLE_ADMISSION", "message": "Managed workflow did not complete"},
    }


def test_complete_local_still_admits_absent_observe_child_completion() -> None:
    runtime, root = _durable_root_scope()
    admitted = runtime.reserve_scope(
        "occ-absent-observe", UNDEFINED, root, 200000, UNDEFINED,
        {"knowledge": dict(NODE_OPTS["knowledge"]), "current": NODE_OPTS["current"]},
        False, "occ-absent-observe", True,
    )
    assert "scope" in admitted, admitted
    child = admitted["scope"]
    frame = runtime.frames(child)
    assert frame is not None and runtime.open(child) is True
    final = asyncio.run(runtime.complete(child, ok(None), dict(COMPLETION), [], 1, local=True))
    code = final["result"]["reason"]["code"] if final["result"]["status"] != "COMPLETE" else None
    assert code != "WORKFLOW_DURABLE_ADMISSION", final


def _admission_bound_session() -> Any:
    """D03 接缝：持久运行时挂到 session 上（declared-child 借用只在持久根下可放行）。

    TS runtime.ts:545 `declaredChild&&…||!this.#durableRoot` → 非持久根一律
    WORKFLOW_DURABLE_ADMISSION，与 observe 无关；因此必须用持久运行时驱动本组用例。
    durable 字段带已登记的 finishRoot/finishChild（truthy），否则 runtime.ts:759 的
    未登记 finisher（RV-W02-1）会在 close 处先一步拒绝，掩盖 borrow 检查的差异。
    """
    from domain_harness.session._composition import _issue_admission_bound_session
    from .test_r2_fixes import DURABLE_CONTROL, MANAGED_LIMITS as D_LIMITS, _reset_state

    _reset_state()
    ledger = WorkflowResourceLedger(D_LIMITS["maxCalls"], D_LIMITS["maxSteps"], dict(DURABLE_CONTROL["limits"]))
    durable = {
        "runId": "11111111-2222-4333-8444-555555555555",
        "reserve": lambda kind, charge, local, spec, occurrence_id, region_spec: {"settle": lambda: True},
        "finishRoot": lambda result, check: True,
        "finishChild": lambda scope_id, result, check: True,
    }
    runtime = ManagedRuntime(DURABLE_CONTROL, ledger, durable)
    return _issue_admission_bound_session(MANAGED_LIMITS, runtime, allow_complete=True)


def test_borrow_declared_child_rejects_null_observe_completion() -> None:
    async def go() -> Any:
        session = _admission_bound_session()

        async def action(root: Any) -> Any:
            runtime = scope_lifetimes[root].managed
            before = runtime.ledger.remaining()
            async def child_action(child: Any) -> Any:
                return ok(None)

            result = await borrow_declared_child_scope(
                root, "declared-null-observe", 1, 200000,
                {"knowledge": dict(NODE_OPTS["knowledge"]), "current": NODE_OPTS["current"]},
                {**COMPLETION, "observe": None}, child_action,
            )
            # TS composition.ts:657 在 reserveScope 之前拒绝：null observe 不消耗任何额度。
            assert runtime.ledger.remaining() == before, (before, runtime.ledger.remaining())
            return result

        return await session.run(action, COMPLETION)

    result = asyncio.run(go())
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_DURABLE_ADMISSION", "message": "Managed workflow did not complete"},
    }


def test_borrow_declared_child_still_admits_absent_observe_completion() -> None:
    async def go() -> Any:
        session = _admission_bound_session()

        async def action(root: Any) -> Any:
            async def child_action(child: Any) -> Any:
                return ok(None)

            return await borrow_declared_child_scope(
                root, "declared-absent-observe", 1, 200000,
                {"knowledge": dict(NODE_OPTS["knowledge"]), "current": NODE_OPTS["current"]},
                dict(COMPLETION), child_action,
            )

        return await session.run(action, COMPLETION)

    result = asyncio.run(go())
    code = result["reason"]["code"] if result["status"] != "COMPLETE" else None
    assert code != "WORKFLOW_DURABLE_ADMISSION", result


# ---------------------------------------------------------------------------
# RV2-W02-3 · 根完成计费（runtime.ts:556-558）与观察分支（runtime.ts:806）：
# observe 显式 null 计入观察者（finalCalls+1、hasObserver）并进入观察分支（调用抛错
# → WORKFLOW_COMPLETION_OBSERVATION）；缺失两者皆不触发。

def test_reserve_scope_root_charge_counts_null_observe() -> None:
    runtime = _minimal_runtime()
    admitted = runtime.reserve_scope(UNDEFINED, {**COMPLETION, "observe": None})
    assert "scope" in admitted, admitted
    remaining = runtime.ledger.remaining()
    # TS 实测：finalCalls = 1 + Number(observe !== undefined) + reads = 2；根 charge
    # calls=finalCalls=2、steps=1+finalCalls=3（账本初始 calls=steps=100）。
    assert remaining["calls"] == 98 and remaining["steps"] == 97, remaining
    runtime2 = _minimal_runtime()
    admitted2 = runtime2.reserve_scope(UNDEFINED, dict(COMPLETION))
    assert "scope" in admitted2
    remaining2 = runtime2.ledger.remaining()
    assert remaining2["calls"] == 99 and remaining2["steps"] == 98, remaining2


def test_complete_non_local_null_observe_fails_as_observation() -> None:
    async def go() -> Any:
        runtime = _minimal_runtime()
        admitted = runtime.reserve_scope(UNDEFINED, {**COMPLETION, "observe": None})
        assert "scope" in admitted
        scope = admitted["scope"]
        assert runtime.open(scope) is True
        return await runtime.complete(scope, ok(1), {**COMPLETION, "observe": None}, [], 0)

    final = asyncio.run(go())
    assert final["result"] == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_COMPLETION_OBSERVATION", "message": "Managed workflow did not complete"},
    }, final


# ---------------------------------------------------------------------------
# RV2-W02-3 · 节点 project 的 receiptId（node.ts:271）：显式 null 不豁免，必须
# WORKFLOW_PROJECT_INVALID；缺失/合法值照常。

def _run_node_with_project(project: Any) -> Any:
    node = {
        "id": "calculate", "goal": "calculate", "requiredKnowledge": [],
        "before": lambda value, scope, view: ok(None),
        "run": lambda value, scope, view: ok(value),
        "after": lambda value, actual, terminal: ok(None),
        "project": project,
    }

    async def go() -> Any:
        session = StandardWorkflowSession(MANAGED_LIMITS, _control())

        async def action(root: Any) -> Any:
            return await root.node(node, 1, NODE_OPTS)

        return await session.run(action, COMPLETION)

    return asyncio.run(go())


def test_node_project_null_receipt_id_rejected() -> None:
    result = _run_node_with_project(lambda actual: {"effect": "none", "receiptId": None, "detail": None})
    assert result == {
        "status": "FAILED",
        "reason": {"code": "WORKFLOW_PROJECT_INVALID", "message": "Managed workflow did not complete"},
    }, result


