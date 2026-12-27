"""W02 公开面核对：API.tsv 22 项声明精确、成员与签名、根公开面不受子模块导入影响。"""
from __future__ import annotations

import inspect
import re
from pathlib import Path
from typing import Any

import pytest

import domain_harness
import domain_harness.session as session_mod
from domain_harness.session import WorkflowTerminalContext
import dh_oracle
import dh_oracle.inventory
from dh_oracle import inventory as oracle_inventory

REPO_ROOT = Path(__file__).resolve().parents[3]
API_TSV_PATH = REPO_ROOT / "docs" / "implementation" / "python" / "0.1.0" / "API.tsv"
INVENTORY_PATH = REPO_ROOT / "python" / "validation" / "oracle" / "reference" / "inventory.json"
TS_SRC_DIR = REPO_ROOT / "packages" / "domain-harness" / "src"

EXPECTED_TS_NAMES = {
    "ExecutionFlowRecord", "ExecutionFlowSnapshot", "ModelUsage", "NativeWorkflowContext",
    "StandardWorkflowSession", "WorkflowActorOptions", "WorkflowAttempt",
    "WorkflowCompletionPolicy", "WorkflowContextView", "WorkflowControlLimits",
    "WorkflowControlOptions", "WorkflowKnowledgeFrame", "WorkflowKnowledgePolicy",
    "WorkflowLimits", "WorkflowNode", "WorkflowNodeOptions", "WorkflowObservation",
    "WorkflowOccurrence", "WorkflowRoutes", "WorkflowTerminalContext",
    "routeWorkflowOutcome", "runRecognitionHandling",
}
EXPECTED_MEMBERS = {
    "NativeWorkflowContext": {
        "signal", "runId", "scopeId", "work", "node", "recordDecision", "recordModelDecision",
        "remaining", "invoke", "invokeOutcome", "child", "leaf", "depth",
    },
    "StandardWorkflowSession": {"executionFlow", "dispositions", "run"},
}


def _to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _w02_rows() -> list[dict[str, str]]:
    return [r for r in dh_oracle.inventory.load_api_tsv(str(API_TSV_PATH)) if r["task"] == "W02"]


def test_w02_api_tsv_has_exact_22_declarations() -> None:
    rows = _w02_rows()
    assert len(rows) == 22
    assert {r["ts"] for r in rows} == EXPECTED_TS_NAMES
    values = [r for r in rows if r["kind"] != "type"]
    assert {r["python"] for r in values} == {
        "NativeWorkflowContext", "StandardWorkflowSession", "route_workflow_outcome", "run_recognition_handling",
    }
    for row in rows:
        assert row["python"] == (_to_snake(row["ts"]) if row["kind"] == "function" else row["ts"])


@pytest.mark.parametrize("row", _w02_rows(), ids=lambda r: r["ts"])
def test_w02_declared_surface_importable_callable_and_members(row: dict[str, str]) -> None:
    inv = oracle_inventory.load_inventory(str(INVENTORY_PATH))
    export = inv.by_name()[row["ts"]]
    assert export["form"] == row["kind"]
    assert oracle_inventory.verify_source_line(TS_SRC_DIR, row, export) is True

    obj = getattr(session_mod, row["python"], None)
    assert obj is not None, f"{row['python']} missing from domain_harness.session"
    namespace: dict[str, Any] = {}
    exec(f"from domain_harness.session import {row['python']} as imported", namespace)
    assert namespace["imported"] is obj
    assert row["python"] in session_mod.__all__

    if row["kind"] in ("class", "function"):
        assert callable(obj), f"{row['python']} must be callable"
    if row["kind"] == "class":
        assert isinstance(obj, type)

    declared_members = dh_oracle.inventory.api_members(row)
    inv_members = oracle_inventory.member_index(export)
    expected = EXPECTED_MEMBERS.get(row["ts"], set())
    assert {name for _scope, name in declared_members} == expected, (
        f"{row['ts']}: API.tsv members must match the frozen summary exactly"
    )
    property_names = {m_name for (_m_scope, m_name), m in inv_members.items() if m["kind"] == "property"}
    for scope, member_name in declared_members:
        py_name = _to_snake(member_name)
        if member_name in property_names or member_name == "depth":
            # TS getter/property → Python 只读 property
            assert isinstance(inspect.getattr_static(obj, py_name), (property,)), (
                f"{row['python']}.{py_name} should be a read-only property"
            )
        else:
            assert hasattr(obj, py_name), f"{row['python']} missing Python member {py_name} (from {member_name})"
            assert callable(getattr(obj, py_name)), f"{row['python']}.{py_name} must be callable"
        matching = [
            m for (m_scope, m_name), m in inv_members.items()
            if m_name == member_name and (scope is None or m_scope == scope)
        ]
        assert matching, f"TS inventory missing member {member_name} scope {scope}"
        for m in matching:
            assert m["signature"]
    if row["ts"] == "WorkflowTerminalContext":
        # TS 接口类型：成员是接口方法的形状声明，Python 以 TypedDict 键表达
        assert "read" in WorkflowTerminalContext.__annotations__
        return
    for (m_scope, m_name), m in inv_members.items():
        if m["kind"] != "method":
            continue
        py_name = _to_snake(m_name)
        assert hasattr(obj, py_name), f"inventory method {m_scope}.{m_name} unmapped"


def test_w02_exports_are_exactly_the_declared_22() -> None:
    assert len(session_mod.__all__) == 22
    assert set(session_mod.__all__) == {_to_snake(r["ts"]) if r["kind"] == "function" else r["ts"] for r in _w02_rows()}


def test_importing_session_submodules_does_not_touch_root_public_surface() -> None:
    """导入 session 子模块不触碰根包公开面：W02 名字不渗透进根包命名空间。"""
    session_names = {
        "NativeWorkflowContext", "StandardWorkflowSession", "route_workflow_outcome",
        "run_recognition_handling", "WorkflowLimits", "WorkflowRoutes",
    }
    leaked = [name for name in session_names if hasattr(domain_harness, name)]
    assert leaked == [], f"session names leaked into the root package: {sorted(leaked)}"
    import importlib

    importlib.import_module("domain_harness.session._resource")
    importlib.import_module("domain_harness.session._runtime")
    importlib.import_module("domain_harness.session._node")
    importlib.import_module("domain_harness.session._composition")
    assert [name for name in session_names if hasattr(domain_harness, name)] == []


def test_private_plumbing_is_not_reexported_from_session() -> None:
    """内部接缝（账本/运行时/节点）不进入 ``domain_harness.session.__all__``。"""
    for private in ("WorkflowResourceLedger", "ManagedRuntime", "WorkflowClock", "ResourceTicket"):
        assert private not in session_mod.__all__


def test_route_and_recognition_signatures() -> None:
    sig = inspect.signature(session_mod.route_workflow_outcome)
    assert list(sig.parameters) == ["outcome", "exits"]
    assert inspect.iscoroutinefunction(session_mod.route_workflow_outcome)
    sig = inspect.signature(session_mod.run_recognition_handling)
    assert list(sig.parameters) == ["limits", "recognize", "handle"]
    assert inspect.iscoroutinefunction(session_mod.run_recognition_handling)
    sig = inspect.signature(session_mod.StandardWorkflowSession.__init__)
    assert list(sig.parameters) == ["self", "limits", "control"]
    for method in ("executionFlow", "dispositions", "run"):
        assert callable(getattr(session_mod.StandardWorkflowSession, _to_snake(method)))
