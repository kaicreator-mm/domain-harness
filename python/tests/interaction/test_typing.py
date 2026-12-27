"""I02 类型样例：TypedDict 必需/可选键、Protocol、运行时形状与 ``assert_type`` 正例。"""
from __future__ import annotations

import asyncio
import inspect
import typing
from types import MappingProxyType
from typing import get_type_hints, is_typeddict

import pytest
from domain_harness.base import UNDEFINED

import domain_harness.interaction as interaction


def test_typeddict_kinds_and_literal_unions() -> None:
    assert is_typeddict(interaction.InteractionPromptSpec)
    assert is_typeddict(interaction.InteractionPrompt)
    assert is_typeddict(interaction.InteractionRecord)
    assert is_typeddict(interaction.InteractionResponse)
    assert is_typeddict(interaction.InteractionSubmitResult)
    assert is_typeddict(interaction.InteractionDecision)
    assert is_typeddict(interaction.InteractionEvent)
    assert is_typeddict(interaction.ClarificationField)
    assert is_typeddict(interaction.ClarificationPreparation)
    assert is_typeddict(interaction.ClarificationResponse)
    assert not is_typeddict(interaction.InteractionScope)
    assert getattr(interaction.InteractionScope, "_is_protocol", False), "InteractionScope 是 TS interface 的 Protocol 表达"
    assert not is_typeddict(interaction.InteractionElement)
    assert not is_typeddict(interaction.ClarificationElement)


def test_interaction_prompt_extends_spec_with_identity() -> None:
    spec_keys = set(get_type_hints(interaction.InteractionPromptSpec, include_extras=True))
    prompt_keys = set(get_type_hints(interaction.InteractionPrompt, include_extras=True))
    assert {"decisionKey", "title", "fields", "actions"} <= spec_keys
    assert prompt_keys - spec_keys == {"intentId", "revision"}
    assert set(get_type_hints(interaction.InteractionRecord, include_extras=True)) == {"response", "valid"}
    assert set(get_type_hints(interaction.InteractionSubmitResult, include_extras=True)) == {"accepted", "code"}


def test_clarification_response_union_convergence_keys() -> None:
    hints = get_type_hints(interaction.ClarificationResponse, include_extras=True)
    assert set(hints) == {"status", "reason", "action", "values"}
    required = interaction.ClarificationResponse.__required_keys__
    optional = interaction.ClarificationResponse.__optional_keys__
    assert required == {"status"}
    assert optional == {"reason", "action", "values"}


def test_interaction_decision_invalidate_is_optional() -> None:
    assert "invalidate" in interaction.InteractionDecision.__optional_keys__
    assert "kind" in interaction.InteractionDecision.__required_keys__
    hints = get_type_hints(interaction.InteractionDecision, include_extras=True)
    assert "clarification" in hints and "prompt" in hints


def test_element_methods_and_signature_shapes() -> None:
    element = interaction.InteractionElement()
    for name in ("current", "cancel", "submit"):
        assert callable(getattr(element, name))
        assert not inspect.iscoroutinefunction(getattr(element, name)), f"{name} 是同步方法"
    for name in ("run", "run_in"):
        assert inspect.iscoroutinefunction(getattr(element, name)), f"{name} 是异步方法"
    assert inspect.iscoroutinefunction(interaction.run_interactive_recognition_handling)
    parameters = list(inspect.signature(interaction.run_interactive_recognition_handling).parameters)
    assert parameters == ["interaction", "limits", "initial", "decide", "handle"]
    parameters = list(inspect.signature(element.run).parameters)
    assert parameters == ["limits", "work"]
    parameters = list(inspect.signature(element.run_in).parameters)
    assert parameters == ["root", "work"]


def test_options_defaults_to_undefined_sentinel() -> None:
    element = interaction.InteractionElement()
    assert element._notify is None
    element_with_options = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
    assert callable(element_with_options._notify)
    element_undefined = interaction.InteractionElement(UNDEFINED)
    assert element_undefined._notify is None
    element_none = interaction.InteractionElement(None)
    assert element_none._notify is None


def test_submit_result_shapes_are_frozen_free_plain_dicts() -> None:
    async def scenario() -> None:
        element = interaction.InteractionElement({"onPrompt": lambda _p, _i: None})
        accepted = element.submit({})
        assert accepted == {"accepted": False, "code": "NO_PENDING"}
        assert set(accepted) == {"accepted", "code"}
        run_task = asyncio.ensure_future(element.run(
            {"maxCalls": 2, "maxSteps": 3, "maxDepth": 0},
            lambda scope: scope.resolve(0, lambda _s, _e, _r, _g: {"status": "COMPLETE", "value": {"kind": "ready", "intent": 1}}),
        ))
        result = await run_task
        assert result == {"status": "COMPLETE", "value": 1}

    asyncio.run(scenario())


def test_mappingproxy_frozen_convention_for_make_prompt() -> None:
    prompt = interaction.make_prompt(
        {"decisionKey": "goal", "title": "T", "actions": ["submit"],
         "fields": [{"id": "n", "kind": "string", "label": "N"}]},
        "intent-1", 2,
    )
    assert isinstance(prompt, MappingProxyType)
    with pytest.raises(TypeError):
        prompt["junk"] = 1  # type: ignore[index]


def test_clarification_preparation_shapes_have_no_extra_keys_on_non_prompt() -> None:
    prepared = interaction.ClarificationElement.prepare(
        {"complete": False, "reason": "LIMIT"},
        {"complete": True, "rows": [], "status": "next", "key": "choose"},
        {"decisionKey": "choose", "title": "Choose", "actions": ["submit"]},
        [],
    )
    assert set(prepared.keys()) == {"status", "reason"}
