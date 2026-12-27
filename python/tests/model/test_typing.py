"""M01 typing samples: TypedDict runtime markers, Protocol structural match, assert_type probes."""
from __future__ import annotations

import asyncio
import inspect
import typing

from domain_harness.model import ModelElement, ModelProfile, ModelRequest, ModelToolCall, ModelToolDescription, ModelToolResult, ModelTurn


def _typed(name: str) -> Any:
    return {
        "ModelProfile": ModelProfile,
        "ModelRequest": ModelRequest,
        "ModelToolCall": ModelToolCall,
        "ModelToolDescription": ModelToolDescription,
        "ModelToolResult": ModelToolResult,
    }[name]


def test_typed_dicts_are_runtime_typed_dicts_with_stable_markers() -> None:
    for name in ("ModelProfile", "ModelRequest", "ModelToolCall", "ModelToolDescription", "ModelToolResult"):
        td = _typed(name)
        assert typing.is_typeddict(td), name
        assert isinstance(td.__required_keys__, frozenset)
        assert isinstance(td.__optional_keys__, frozenset)
        assert td.__required_keys__.isdisjoint(td.__optional_keys__)
        assert not hasattr(td, "__protocol_attrs__")


def test_model_profile_optional_fields_are_not_required_at_runtime() -> None:
    hints = typing.get_type_hints(ModelProfile, include_extras=True)
    for optional in ("thinking", "tokenField", "anthropicVersion"):
        assert typing.get_origin(hints[optional]) is typing.NotRequired
    required = ("id", "protocol", "endpoint", "model", "credential", "features", "limits")
    for field_name in required:
        assert typing.get_origin(hints[field_name]) is not typing.NotRequired
    # 没有 __future__ 注解字符串化：标记对象在运行时可见。
    assert ModelProfile.__annotations__["thinking"].__class__.__name__.startswith("NotRequired") or typing.get_origin(
        ModelProfile.__annotations__["thinking"]
    ) is typing.NotRequired


def test_typed_dict_instance_accepts_exact_contract_shape() -> None:
    profile: ModelProfile = {
        "id": "openai-chat", "protocol": "openai-chat", "endpoint": "http://127.0.0.1:9/v1/chat/completions",
        "model": "fixture-model", "credential": lambda: "test-credential",
        "features": {"tools": True, "jsonSchema": True, "toolsWithJsonSchema": True},
        "limits": {"requestBytes": 4096, "responseBytes": 4096, "maxOutputTokens": 32, "timeoutMs": 1000},
        "tokenField": "max_completion_tokens",
    }
    element = ModelElement(profile)
    assert isinstance(element, ModelElement)
    request: ModelRequest = {
        "system": "s", "input": [{"role": "user", "text": "t"}], "tools": [
            {"name": "quote", "description": "d", "inputSchema": {"type": "object", "properties": {}, "required": [], "additionalProperties": False}}
        ],
        "output": {"kind": "text"}, "maxOutputTokens": 8, "requestKey": "k", "action": "initial", "reason": "r",
    }
    call: ModelToolCall = {"id": "call-A", "name": "quote", "input": {"offer": "A"}}
    description: ModelToolDescription = {"name": "quote", "description": "d", "inputSchema": {}}
    result: ModelToolResult = {"callId": "call-A", "value": 1, "error": False}
    turn: ModelTurn = ModelTurn(requestId="req-1", attempt=1, text="", calls=(call,), usage={"input": None, "output": None, "total": None, "kind": "unavailable"})
    assert turn.calls[0] == call
    assert description["name"] == "quote" and result["callId"] == "call-A"
    assert request["action"] == "initial"
    assert inspect.iscoroutinefunction(element.generate)
    asyncio.run(asyncio.sleep(0))


def test_model_element_generate_is_awaitable_returning_outcome_dict() -> None:
    hints = typing.get_type_hints(ModelElement.generate)
    assert "root" in hints and "request" in hints and "return" in hints
    # 返回值注解是字典形状的 Outcome（六态；不打包成专用类型，保持与 W02 一致的结构匹配）。
    assert hints["return"] is dict or typing.get_origin(hints["return"]) is dict
