"""``domain_harness.decision`` 公开函数的类型样例（标准库 ``typing.assert_type``，mypy/pyright 可直接检查）。

未引入 mypy/pyright 额外依赖（dev 依赖保持 ``pytest>=8``）；本文件以 ``assert_type`` 与
``get_type_hints`` 双通道核对四个函数与核心类型的注解形态。
"""
from __future__ import annotations

from typing import Any, assert_type, get_type_hints

from domain_harness.decision import (
    CandidateAssessment,
    CandidateEntry,
    CandidatePreparation,
    CandidateProjection,
    CandidateSource,
    DecisionCondition,
    DecisionDescription,
    DecisionSelection,
    EvidenceContext,
    EvidenceDependency,
    EvidenceInvalidation,
    EvidenceObservation,
    EvidenceOrigin,
    EvidenceRequirement,
    EvidenceResolution,
    InteractionCandidate,
    InteractionField,
    invalidate_evidence,
    prepare_candidates,
    resolve_evidence,
    select_next_decision,
)


def test_function_type_hints_resolve_and_name_return_shapes() -> None:
    hints = get_type_hints(resolve_evidence)
    assert hints["return"] is not None
    assert get_type_hints(invalidate_evidence)["return"] is not None
    assert get_type_hints(select_next_decision)["return"] is not None
    assert get_type_hints(prepare_candidates)["return"] is not None
    for function in (resolve_evidence, invalidate_evidence, select_next_decision, prepare_candidates):
        parameter_names = set(get_type_hints(function))
        assert {"return"} <= parameter_names


def test_assert_type_samples() -> None:
    equal_policy: Any = {"equal": lambda _key, left, right: left == right}
    assert_type(
        resolve_evidence([], [], {"scope": "s", "revisions": {}}, equal_policy, 8),
        (EvidenceResolution[str, Any], dict),
    )
    assert_type(
        invalidate_evidence(["a"], [], [], {"maxItems": 8, "maxDependencies": 8}),
        (EvidenceInvalidation[str], dict),
    )
    decisions: list[DecisionDescription[str]] = [
        {"key": "a", "dependsOn": [], "applicable": "yes", "required": "yes", "satisfied": "no", "priority": 1},
    ]
    assert_type(select_next_decision(decisions, {"maxItems": 8, "maxDependencies": 8}), (DecisionSelection[str], dict))
    entries: list[CandidateEntry[int]] = [{"id": "one", "scope": "s", "revision": "r", "value": 1}]
    assert_type(
        prepare_candidates(
            {"scope": "s", "revision": "r", "status": "complete", "entries": entries},
            {"scope": "s", "revision": "r"},
            {
                "assess": lambda _entry: {"status": "eligible"},
                "project": lambda entry: {"label": entry["id"], "priority": 1, "cells": ["1"]},
                "comparisonLabels": ["L"],
            },
            {"maxVisited": 8, "maxReturned": 8},
        ),
        (CandidatePreparation[int], dict),
    )


def test_type_alias_members_and_literals() -> None:
    hints = get_type_hints(EvidenceObservation)
    assert set(hints) == {"key", "origin", "source", "state", "value"}
    assert set(get_type_hints(EvidenceRequirement)) == {"key", "accepts"}
    assert set(get_type_hints(EvidenceContext)) == {"scope", "revisions", "asOf"}
    assert set(get_type_hints(EvidenceDependency)) == {"key", "dependsOn"}
    assert set(get_type_hints(CandidateEntry)) == {"id", "scope", "revision", "value"}
    assert set(get_type_hints(CandidateSource)) == {"scope", "revision", "status", "entries"}
    assert set(get_type_hints(CandidateAssessment)) == {"status", "reason"}
    assert set(get_type_hints(CandidateProjection)) == {"label", "reason", "scope", "priority", "recommended", "cells"}
    assert set(get_type_hints(InteractionCandidate)) == {"id", "label", "reason", "scope", "recommended"}
    assert set(get_type_hints(InteractionField)) == {
        "id", "label", "kind", "required", "prefill",
        "minLength", "maxLength", "min", "max", "options", "completeness", "comparison",
    }

    conditions: DecisionCondition = "unknown"
    origins: EvidenceOrigin = "recommendation"
    assert conditions in ("yes", "no", "unknown", "conflict")
    assert origins in ("authority", "user", "derived", "default", "recommendation")
