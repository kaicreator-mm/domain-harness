"""W03 类型样例：TypedDict 必备/可选键、Protocol 结构、assert_type；定义 TypedDict 的模块不得使用
``from __future__ import annotations``（运行期字符串化会破坏 ``__required_keys__``）。

只用 3.12 与 3.13 都成立的标准库 API（无 ``typing.is_typeddict`` / ``typing.is_protocol`` /
``annotationlib``）。"""
from __future__ import annotations

import inspect
from pathlib import Path
from typing import Any, assert_type, get_args, get_type_hints

from domain_harness.region import (
    WorkflowCapability,
    WorkflowEdit,
    WorkflowFunctionBinding,
    WorkflowNodeProposal,
    WorkflowRegionDefinition,
    WorkflowRegionLimits,
    WorkflowRegionProposal,
    WorkflowRegionView,
    WorkflowSlotBinding,
)

REGION_SRC_DIR = Path(__file__).resolve().parents[2] / "src" / "domain_harness" / "region"


def _is_typeddict(cls: Any) -> bool:
    """3.12/3.13 通用判定（不用 3.13 专有的 ``typing.is_typeddict``）。"""
    return type(cls).__name__ == "_TypedDictMeta" and hasattr(cls, "__required_keys__")


def test_typeddict_types_are_typeddicts_with_declared_fields() -> None:
    assert _is_typeddict(WorkflowCapability)
    assert _is_typeddict(WorkflowRegionLimits)
    assert _is_typeddict(WorkflowRegionProposal)
    assert _is_typeddict(WorkflowFunctionBinding)
    assert _is_typeddict(WorkflowRegionDefinition)
    assert _is_typeddict(WorkflowNodeProposal)
    assert _is_typeddict(WorkflowRegionView)
    assert set(WorkflowCapability.__required_keys__) == {"id", "kind"}
    assert set(WorkflowRegionLimits.__required_keys__) == {
        "maxWork", "maxDescendantDepth", "maxCandidateBytes", "maxJsonDepth", "maxJsonItems",
        "maxNodes", "maxBindings", "maxEdits", "maxProjectionBytes",
    }
    assert set(WorkflowRegionProposal.__required_keys__) == {
        "runId", "regionId", "planRevision", "factRevision", "edits", "action",
    }
    assert set(WorkflowNodeProposal.__required_keys__) == {"alias", "capability", "input"}
    assert set(WorkflowNodeProposal.__optional_keys__) == {"initial"}
    assert "clarify" in WorkflowRegionDefinition.__optional_keys__
    assert {"refresh", "plan", "admit", "canSkip", "canRebind", "complete"} <= (
        set(WorkflowRegionDefinition.__required_keys__)
    )


def test_union_types_cover_all_variants() -> None:
    """WorkflowSlotBinding 三态与 WorkflowEdit 六种编辑是运行时可达的 union。"""
    import typing

    assert typing.get_origin(WorkflowSlotBinding) is typing.Union
    assert typing.get_origin(WorkflowEdit) is typing.Union
    hints = get_type_hints(_sample_payload_builder)
    assert hints["binding"] == WorkflowSlotBinding
    assert hints["edit"] == WorkflowEdit

    binding_kinds: set[str] = set()
    for variant in get_args(WorkflowSlotBinding):
        literal_type = get_type_hints(variant)["kind"]
        binding_kinds.update(_literal_args(literal_type))
    assert binding_kinds == {"literal", "context", "result"}

    edit_kinds: set[str] = set()
    for variant in get_args(WorkflowEdit):
        literal_type = get_type_hints(variant)["kind"]
        edit_kinds.update(_literal_args(literal_type))
    assert edit_kinds == {"insert", "reuse", "skip", "remove", "move", "rebind"}


def _literal_args(annotation: Any) -> set[str]:
    """``Required[Literal['x']]`` / ``Literal['x']`` 两种包装都取到字面量集合。"""
    inner = get_args(annotation)
    if inner and getattr(inner[0], "__origin__", None) is not None:
        return {str(v) for v in get_args(inner[0])}
    return {str(v) for v in inner} if inner else set()


def _sample_payload_builder(binding: WorkflowSlotBinding, edit: WorkflowEdit) -> dict[str, Any]:
    return {"binding": binding, "edit": edit}


def test_protocol_types_are_protocols_with_callables() -> None:
    from domain_harness.region import WorkflowSlot, WorkflowSlotReader, WorkflowSlotWriter

    for protocol in (WorkflowSlot, WorkflowSlotReader, WorkflowSlotWriter):
        assert getattr(protocol, "_is_protocol", False) is True, f"{protocol} must be a Protocol"
    assert "read" in dir(WorkflowSlotReader)
    assert "put" in dir(WorkflowSlotWriter)
    assert "accepts" in dir(WorkflowSlot)


def test_defining_modules_do_not_use_future_annotations() -> None:
    """含 TypedDict 的模块不得真的 ``import`` future annotations（docstring 提及不算）。"""
    import re

    contract = (REGION_SRC_DIR / "_contract.py").read_text(encoding="utf-8")
    assert not re.search(r"^from __future__ import annotations\b", contract, re.M), (
        "TypedDict 定义模块使用 future annotations 会让 __required_keys__ 失真"
    )
    for name in ("WorkflowCapability", "WorkflowRegionLimits", "WorkflowRegionDefinition"):
        assert name in contract


def test_assert_type_samples() -> None:
    limits: WorkflowRegionLimits = {
        "maxWork": 1000, "maxDescendantDepth": 2, "maxCandidateBytes": 512, "maxJsonDepth": 4,
        "maxJsonItems": 16, "maxNodes": 4, "maxBindings": 4, "maxEdits": 2, "maxProjectionBytes": 512,
    }
    assert_type(limits, WorkflowRegionLimits)
    capability: WorkflowCapability = {"id": "calc", "kind": "function"}
    assert_type(capability, WorkflowCapability)
    assert_type(capability["id"], str)
    proposal_typed: WorkflowRegionProposal = {
        "runId": "run-1", "regionId": "region-1", "planRevision": 0, "factRevision": 1,
        "edits": [], "action": "continue",
    }
    assert_type(proposal_typed["action"], str)
    function_binding: WorkflowFunctionBinding = {
        "id": "calc", "description": "calc", "inputs": {}, "outputs": {},
        "input": lambda reader: {"status": "COMPLETE", "value": None},
        "node": {},  # type: ignore[typeddict-item]
        "output": lambda value, writer: {"status": "COMPLETE", "value": None},
    }
    assert_type(function_binding["description"], str)
    node: WorkflowNodeProposal = {"alias": "a", "capability": "calc", "input": {}}
    assert_type(node["input"], dict)
    view_region: WorkflowRegionView = {
        "runId": "run", "scopeId": "scope", "goal": "g", "stage": "plan", "factRevision": 1,
        "capabilities": [], "constraints": [], "progress": [], "feedbackRevision": 0,
        "remaining": {}, "regionId": "region-1", "slots": [], "results": [], "reader": object(),  # type: ignore[typeddict-item]
    }
    assert_type(view_region["regionId"], str)
    binding: WorkflowSlotBinding = {"kind": "literal", "value": 5}
    assert_type(binding["kind"], str)


def test_inspect_type_hints_on_declared_functions() -> None:
    """四个运行值声明的注解可在运行期读取（不含字符串化占位）。"""
    from domain_harness.region import (
        bind_workflow_function,
        bind_workflow_region,
        create_workflow_slot,
        run_workflow_region,
    )

    for fn in (bind_workflow_function, bind_workflow_region, create_workflow_slot, run_workflow_region):
        hints = get_type_hints(fn)
        assert "binding" in hints or "id" in hints or "definition" in hints
        assert inspect.signature(fn) is not None
