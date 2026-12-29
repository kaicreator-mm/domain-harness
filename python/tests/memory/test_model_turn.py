"""HYG6 用实际 M01 回环轮验证 D04 组装、身份、字节和预算边界。"""
import asyncio
import json
import weakref

import pytest
from domain_harness import memory, model
from domain_harness.base import snapshot_json
from domain_harness.codec._js import is_plain_mapping
from domain_harness.session import StandardWorkflowSession
from domain_harness.session._resource import SessionAbortController

from ..model._driver import SESSION_LIMITS
from ..model._harness import ModelServerHarness
from ..model.test_semantics import OPENAI_PROFILE, TOOL_SPEC
from .test_semantics import Fixture, _user_request, base_entries


def test_turn_two_views_and_optional_json() -> None:
    one = model.ModelTurn("same", 1, "")
    two = model.ModelTurn("same", 1, "")
    explicit = model.ModelTurn("same", 1, "", json=None)
    assert is_plain_mapping(one)
    assert one != two and len({one, two}) == 2
    assert weakref.ref(one)() is one
    assert "json" not in one and one.json is None
    assert "json" in explicit and explicit["json"] is None
    assert snapshot_json(one, 4096)["calls"] == []
    assert isinstance(one["calls"], list) and one.calls == ()
    with pytest.raises(TypeError):
        one["attempt"] = 2
    with pytest.raises(TypeError):
        one["calls"].append({})
    with pytest.raises(TypeError):
        one["calls"].__init__([])
    with pytest.raises(TypeError):
        one.usage.__init__({"input": 5})
    with pytest.raises(TypeError):
        one["usage"].update({"kind": "observed"})


def test_real_model_turn_is_accepted_by_memory_only_with_original_identity() -> None:
    async def run():
        state = {"requests": 0, "details": []}
        route = {"body": json.dumps({
            "choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
                {"id": "call-A", "type": "function",
                 "function": {"name": "quote", "arguments": '{"offer":"A"}'}}
            ]}, "finish_reason": "tool_calls"}],
            "usage": {"prompt_tokens": 9, "completion_tokens": 3, "total_tokens": 12},
        })}
        service = await ModelServerHarness.create({"route": route}, state, lambda _: None, asyncio.Event())
        events = []
        session = StandardWorkflowSession(SESSION_LIMITS, {
            "current": lambda: True,
            "knowledge": {
                "current": lambda: {"epoch": 1, "context": {"scope": "root", "revisions": {}}},
                "equal": lambda key, left, right: left is right, "maxItems": 0,
            },
            "limits": {
                "maxWork": 2000000, "maxEvents": 200, "maxActiveScopes": 8, "maxActiveMs": 10000,
                "maxSettlementMs": 1000, "maxNoProgress": 5,
                "model": {"maxCalls": 1, "maxRetries": 0, "maxOutputTokens": 32},
            },
            "signal": SessionAbortController().signal, "observe": events.append,
        })
        profile = {**OPENAI_PROFILE, "endpoint": f"http://127.0.0.1:{service.port}/v1/chat/completions"}
        element = model.ModelElement(profile)
        captured = {}

        async def action(root):
            fx = Fixture(base_entries())
            fx.view.update(runId=root.run_id, scopeId=root.scope_id)
            owner = object()
            detach = memory.attach_memory_context(root, owner, fx.reader(), 4096)
            try:
                selection = {"required": [fx.registry.by_id["b1"]["ref"]], "optional": []}
                proj = memory.select_memory_context(root, owner, 2, 4096, selection)["value"]
                request = {**_user_request(), "tools": [TOOL_SPEC]}
                initial = memory.assemble_memory_model_request(root, owner, request, proj)
                first = await memory.generate_memory_model(root, element, initial["value"])
                captured["first"] = first
                turn = first["value"]
                def assemble(candidate):
                    follow = {**request, "input": [*request["input"], {"role": "assistant", "turn": candidate}]}
                    return memory.assemble_memory_model_request(root, owner, follow, proj)
                captured["copy"] = assemble(dict(turn))
                captured["large"] = memory.assemble_memory_model_request(
                    root, owner, {**request, "system": "x" * 4100}, proj)
                reply = assemble(turn)
                captured["reply"] = reply
                captured["prepared"] = memory.read_prepared_memory_request(root, reply["value"])
                second = memory.assemble_memory_model_request(
                    root, owner, {**request, "requestKey": "new-request"}, proj)
                captured["second"] = await memory.generate_memory_model(root, element, second["value"])
            finally:
                detach()
            return {"status": "COMPLETE", "value": None}

        try:
            result = await session.run(action, {
                "goal": "verify real model turn", "requiredKnowledge": [], "terminalReads": 0,
                "validate": lambda value, view: {"status": "COMPLETE", "value": None},
            })
        finally:
            await service.close()
        return result, captured, state, events

    result, data, state, events = asyncio.run(run())
    assert data.get("first", {}).get("status") == "COMPLETE", (result, data)
    turn = data["first"]["value"]
    assert isinstance(turn, model.ModelTurn)
    assert data.get("reply", {}).get("kind") == "accepted", (result, data)
    assert data["prepared"].request["input"][1]["turn"] is turn
    assert data["copy"] == data["large"] == {"kind": "rejected", "code": "INVALID_DEFINITION"}
    assert turn["calls"][0]["input"] == {"offer": "A"}
    assert turn.usage["total"] == 12
    with pytest.raises(TypeError):
        turn["calls"][0]["input"]["offer"] = "B"
    assert state["requests"] == 1
    assert data["second"]["status"] == "FAILED"
    assert data["second"]["reason"]["code"] == "WORKFLOW_MODEL_CALL_BUDGET"
    assert "test-credential" not in json.dumps(events)


def test_decode_preserves_identity_of_frozen_json_proposal() -> None:
    profile = model.capture_profile(OPENAI_PROFILE)
    request = {**_user_request(), "output": {"kind": "json", "strict": False}}
    prepared = model.prepare(profile, request, "r", "s", "initial")
    response = {"choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": '{"nested":[{"value":1}]}',
    }}]}
    turn = model.decode(profile, response, prepared, "r1", 1, model.unavailable)["turn"]
    assert turn.json is turn["json"]
    assert snapshot_json(turn, 4096)["json"] == {"nested": [{"value": 1}]}
    with pytest.raises(TypeError):
        turn.json["nested"][0]["value"] = 2
    binding = object()
    model.register_model_json(turn, "r", "s", binding)
    assert not model.consume_model_json(dict(turn.json), "r", "s", binding)
    assert model.consume_model_json(turn.json, "r", "s", binding)
    assert not model.consume_model_json(turn.json, "r", "s", binding)


def test_model_proposal_reaches_region_with_original_identity() -> None:
    from domain_harness.region._proposal import proposal

    profile = model.capture_profile(OPENAI_PROFILE)
    request = {**_user_request(), "output": {"kind": "json", "strict": False}}
    wire = model.prepare(profile, request, "r", "s", "initial")
    data = dict(runId="r", regionId="s", planRevision=1, factRevision=1, edits=[], action="finish")
    response = {"choices": [{"finish_reason": "stop", "message": {
        "role": "assistant", "content": json.dumps(data)}}]}
    turn = model.decode(profile, response, wire, "r1", 1, model.unavailable)["turn"]
    limits = dict(maxCandidateBytes=1000, maxJsonItems=100, maxJsonDepth=5, maxEdits=10)
    binding = object()
    model.register_model_json(turn, "r", "s", binding)
    assert proposal(turn.json, limits) == proposal(data, limits)
    assert model.consume_model_json(turn.json, "r", "s", binding)
    assert not model.consume_model_json(turn.json, "r", "s", binding)
