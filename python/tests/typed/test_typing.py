"""``domain_harness.typed`` 公开类型的类型样例（标准库 ``typing.assert_type``）。

未引入 mypy/pyright 额外依赖；本文件以 ``assert_type`` 与 ``get_type_hints`` 双通道核对
五个声明与伴生类型的注解形态，并验证类型模块没有把注解字符串化（未用未来注解导入）。
"""
from __future__ import annotations

import inspect
from typing import Any, NotRequired, assert_type, get_args, get_origin, get_type_hints

from domain_harness.typed import (
    TypedDecisionAbstain,
    TypedDecisionAdapter,
    TypedDecisionChoice,
    TypedDecisionElement,
    TypedDecisionProjection,
    TypedDecisionRequest,
    TypedDecisionResult,
)


def test_decide_annotations_resolve() -> None:
    hints = get_type_hints(TypedDecisionElement.decide)
    assert set(hints) == {"root", "request", "current", "return"}
    assert hints["return"] is not None
    assert inspect.iscoroutinefunction(TypedDecisionElement.decide)


def test_typeddict_annotations_are_runtime_types_not_strings() -> None:
    """含 TypedDict 的模块不得写未来注解导入：注解必须保持运行时类型标记。"""
    assert TypedDecisionProjection.__annotations__["decisionId"] is str
    hints = get_type_hints(TypedDecisionProjection, include_extras=True)
    assert set(hints) == {"decisionId", "goal", "context", "candidates"}
    assert TypedDecisionRequest.__required_keys__ == frozenset({
        "decisionId", "goal", "context", "candidates", "revision", "factsRef", "planRef", "assetRefs",
    })
    assert TypedDecisionRequest.__optional_keys__ == frozenset()
    assert TypedDecisionChoice.__optional_keys__ == frozenset({"score"})
    assert get_origin(TypedDecisionChoice.__annotations__["score"]) is NotRequired


def test_result_union_and_variant_key_sets() -> None:
    variants = get_args(TypedDecisionResult)
    assert {variant.__name__ for variant in variants} == {"TypedDecisionChoice", "TypedDecisionAbstain"}
    assert TypedDecisionAbstain.__required_keys__ == frozenset({"kind"})


def test_assert_type_samples() -> None:
    choice: TypedDecisionChoice = {"kind": "choice", "candidateId": "read"}
    assert_type(choice["candidateId"], str)
    abstain: TypedDecisionAbstain = {"kind": "abstain"}
    assert_type(abstain["kind"], str)
    result: TypedDecisionResult = choice
    if result["kind"] == "abstain":
        assert_type(result["kind"], str)
    else:
        assert_type(result["candidateId"], str)
    projection: TypedDecisionProjection = {
        "decisionId": "d", "goal": "g", "context": {"stock": 1},
        "candidates": [{"id": "read", "definition": "read only"}],
    }
    assert_type(projection["decisionId"], str)
    request: TypedDecisionRequest = {**projection, "revision": "v1", "factsRef": "f",
                                     "planRef": "p", "assetRefs": ["a"]}
    assert_type(request["factsRef"], str)


def test_adapter_and_host_protocol_conformance_at_runtime() -> None:
    class ConformingAdapter:
        id = "adapter-1"
        revision = "r7"
        limits = {"requestBytes": 8, "responseBytes": 8, "timeoutMs": 8}
        scoreSemantics = None

        def infer(self, projection: Any, signal: Any) -> Any:
            return {"kind": "abstain"}

    assert isinstance(ConformingAdapter(), TypedDecisionAdapter)

    class MissingInfer:
        id = "adapter-1"
        revision = "r7"
        limits = {"requestBytes": 8, "responseBytes": 8, "timeoutMs": 8}

    assert not isinstance(MissingInfer(), TypedDecisionAdapter)

    class ConformingHost:
        signal = None

        def invoke_outcome(self, action: Any) -> Any:
            return action()

        def record_decision(self, decision_input: Any) -> Any:
            return {"status": "COMPLETE", "value": 1}

    from domain_harness.typed import DecisionHost

    assert isinstance(ConformingHost(), DecisionHost)

    class HostWithoutRecord:
        signal = None

        def invoke_outcome(self, action: Any) -> Any:
            return action()

    assert not isinstance(HostWithoutRecord(), DecisionHost)
