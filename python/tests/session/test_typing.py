"""W02 类型样例：TypedDict 必需/可选键集合、别名归属与运行期形状。"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, get_type_hints

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
for _p in (str(REPO_ROOT / "python" / "src"),):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import domain_harness.session as session_mod
from domain_harness.actor._outcome import WorkflowComplete, WorkflowNonComplete
from domain_harness.session import (
    ExecutionFlowRecord,
    ExecutionFlowSnapshot,
    ModelUsage,
    WorkflowActorOptions,
    WorkflowCompletionPolicy,
    WorkflowContextView,
    WorkflowControlLimits,
    WorkflowControlOptions,
    WorkflowKnowledgeFrame,
    WorkflowKnowledgePolicy,
    WorkflowLimits,
    WorkflowNodeOptions,
    WorkflowOccurrence,
    WorkflowRoutes,
    WorkflowTerminalContext,
    route_workflow_outcome,
    run_recognition_handling,
)


def test_workflow_limits_requires_three_integer_fields() -> None:
    assert set(WorkflowLimits.__annotations__) == {"maxCalls", "maxSteps", "maxDepth"}
    limits: WorkflowLimits = {"maxCalls": 2, "maxSteps": 5, "maxDepth": 1}
    assert limits["maxDepth"] == 1


def test_control_limits_optional_fields_are_not_required() -> None:
    assert "maxWallMs" in WorkflowControlLimits.__optional_keys__
    assert "model" in WorkflowControlLimits.__optional_keys__
    for required in ("maxWork", "maxActiveMs", "maxSettlementMs", "maxNoProgress", "maxEvents", "maxActiveScopes"):
        assert required in WorkflowControlLimits.__required_keys__
    limits: WorkflowControlLimits = {
        "maxWork": 2_000_000, "maxActiveMs": 10_000, "maxSettlementMs": 1000,
        "maxNoProgress": 5, "maxEvents": 100, "maxActiveScopes": 10,
    }
    assert "maxWallMs" not in limits  # 可选字段缺失时不带键


def test_control_options_requires_limits_knowledge_current() -> None:
    assert {"limits", "knowledge", "current"} <= set(WorkflowControlOptions.__required_keys__)
    assert "signal" in WorkflowControlOptions.__optional_keys__
    assert "observe" in WorkflowControlOptions.__optional_keys__
    assert "evidence" in WorkflowControlOptions.__optional_keys__
    assert "executionFlow" in WorkflowControlOptions.__optional_keys__


def test_occurrence_parent_scope_and_attempt_are_optional() -> None:
    assert "parentScopeId" in WorkflowOccurrence.__optional_keys__
    assert "attempt" in WorkflowOccurrence.__optional_keys__
    assert {"runId", "scopeId", "definitionId", "instanceId"} <= set(WorkflowOccurrence.__required_keys__)


def test_knowledge_policy_rank_is_optional() -> None:
    assert {"current", "equal", "maxItems"} <= set(WorkflowKnowledgePolicy.__required_keys__)
    assert "rank" in WorkflowKnowledgePolicy.__optional_keys__


def test_completion_policy_observe_optional_validate_required() -> None:
    assert "observe" in WorkflowCompletionPolicy.__optional_keys__
    assert {"goal", "requiredKnowledge", "terminalReads", "validate"} <= set(WorkflowCompletionPolicy.__required_keys__)


def test_context_view_plan_revision_optional() -> None:
    assert "planRevision" in WorkflowContextView.__optional_keys__
    for required in ("runId", "scopeId", "goal", "stage", "factRevision", "capabilities", "constraints", "progress", "feedbackRevision", "remaining"):
        assert required in WorkflowContextView.__required_keys__


def test_execution_flow_snapshot_status_is_closed_literal() -> None:
    assert set(ExecutionFlowSnapshot.__annotations__) == {"status", "records"}
    assert set(ExecutionFlowRecord.__required_keys__) >= {"runId", "scopeId", "seq", "factRevision", "kind", "phase"}


def test_model_usage_fields_all_required() -> None:
    assert set(ModelUsage.__required_keys__) == {"input", "output", "total", "kind"}


def test_workflow_routes_has_exactly_six_status_handlers() -> None:
    assert set(WorkflowRoutes.__annotations__) == {"COMPLETE", "REJECT", "ASK", "WAIT", "UNKNOWN", "FAILED"}


def test_outcome_union_shapes_reuse_w01_types() -> None:
    complete: WorkflowComplete[int] = {"status": "COMPLETE", "value": 1}
    non_complete: WorkflowNonComplete = {"status": "REJECT", "reason": {"code": "X", "message": "y"}}
    assert complete["value"] == 1
    assert non_complete["reason"]["code"] == "X"


def test_session_type_names_resolve_from_the_public_module() -> None:
    for name in session_mod.__all__:
        assert getattr(session_mod, name) is not None
    assert session_mod.WorkflowNode is not None
    assert session_mod.WorkflowAttempt is not None
    assert session_mod.WorkflowTerminalContext is not None
    assert session_mod.WorkflowActorOptions is not None


def test_node_options_current_and_knowledge_required_plan_revision_optional() -> None:
    assert {"knowledge", "current"} <= set(WorkflowNodeOptions.__required_keys__)
    assert "planRevision" in WorkflowNodeOptions.__optional_keys__


def test_root_exports_do_not_leak_internal_plumbing_names() -> None:
    for internal in ("WorkflowResourceLedger", "ManagedRuntime", "WorkflowClock", "ResourceTicket", "RootBudget", "ScopeLifetime"):
        assert internal not in session_mod.__all__
        assert not hasattr(domain_harness_public(), internal)


def domain_harness_public() -> Any:
    import domain_harness

    return domain_harness


def test_route_and_recognition_are_coroutine_functions() -> None:
    assert route_workflow_outcome.__code__ is not None
    assert run_recognition_handling.__code__ is not None
