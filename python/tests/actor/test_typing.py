"""Typing sample execution and AST coverage checks for W01 (relative imports per package rule)."""
from __future__ import annotations

import ast
from pathlib import Path

import domain_harness.actor as actor_mod

from . import typing_assertions

TYPING_SAMPLE_PATH = Path(typing_assertions.__file__).resolve()

REQUIRED_TYPE_COVERED = {
    "StandardWorkflowOutcome",
    "WorkflowComplete",
    "WorkflowNonComplete",
    "WorkflowReason",
    "WorkflowElement",
    "XStateWorkflowElement",
    "WorkflowActorOptions",
    "AttachedActorScope",
    "RootWorkflowScope",
    "CancellationSignal",
    "Actor",
    "Snapshot",
    "create_machine",
    "create_actor",
}


def test_typing_samples_execute_and_assert_type_covers_public_surface() -> None:
    assert typing_assertions.check_typing_samples() >= 10

    source = TYPING_SAMPLE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(TYPING_SAMPLE_PATH))
    assert_type_calls = [
        node for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "assert_type"
    ]
    assert len(assert_type_calls) >= 15, f"expected >=15 assert_type calls, got {len(assert_type_calls)}"

    referenced = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    missing = REQUIRED_TYPE_COVERED - referenced
    assert not missing, f"typing sample missing names: {sorted(missing)}"
    for name in REQUIRED_TYPE_COVERED:
        assert hasattr(actor_mod, name)
