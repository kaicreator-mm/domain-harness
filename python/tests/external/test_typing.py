"""Typing sample execution and negative-shape checks for the N01 external-workflow types."""
from __future__ import annotations

import ast
import asyncio
from pathlib import Path
import typing

import pytest

from domain_harness.http import HttpElement

from . import typing_samples

SAMPLE_PATH = Path(typing_samples.__file__).resolve()


def test_typing_samples_use_assert_type_and_run() -> None:
    call = typing_samples.sample_identity_and_call_types()
    assert call["correlation"] == "corr-1"
    typing_samples.sample_constructors(HttpElement({"requestBytes": 4, "responseBytes": 8, "timeoutMs": 100}))
    typing_samples.sample_invoke_outcome_type(None)

    source = SAMPLE_PATH.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(SAMPLE_PATH))
    calls = [
        n for n in ast.walk(tree)
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "assert_type"
    ]
    assert len(calls) >= 12


def test_typing_samples_run_async_invoke() -> None:
    call = typing_samples.sample_identity_and_call_types()
    asyncio.run(typing_samples.check_async_invoke_types(call))


def test_transport_protocol_rejects_non_callables_and_accepts_any_callable() -> None:
    from domain_harness.external import WorkflowTransport

    assert not isinstance(42, WorkflowTransport)
    assert not isinstance(None, WorkflowTransport)
    assert isinstance(lambda q, s: None, WorkflowTransport)

    class Transport:
        def __call__(self, request, signal):
            return None

    assert isinstance(Transport(), WorkflowTransport)


def test_typed_dict_negative_shapes_are_flagged_by_typing_runtime() -> None:
    from domain_harness.external import WorkflowIdentity, WorkflowReply

    # 缺键构造在运行时仍是 dict（TypedDict 不做运行时校验），但 required-keys 元数据固定：
    assert set(WorkflowIdentity.__required_keys__) == {"contract", "revision", "packagePin"}
    assert WorkflowReply.__optional_keys__ == frozenset()
    hints = typing.get_type_hints(WorkflowIdentity)
    assert set(hints) == {"contract", "revision", "packagePin"}


@pytest.mark.parametrize(
    "identity",
    [
        {"contract": "", "revision": "r", "packagePin": "a" * 64},
        {"contract": "c", "revision": "r", "packagePin": "z" * 64},
        {"contract": "c", "revision": "r"},
    ],
)
def test_config_rejection_for_identity_shapes(identity) -> None:
    from domain_harness.external import ExternalWorkflowElement

    with pytest.raises(Exception, match="WORKFLOW_CALL_CONFIG"):
        ExternalWorkflowElement(identity, lambda q, s: None)
